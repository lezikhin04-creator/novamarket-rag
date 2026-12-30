"""NM-17. Public-input-only retrieval. No answers, program decisions or evaluation labels."""
from collections import Counter, defaultdict
from functools import lru_cache
from time import perf_counter
import math
import re

from . import applicability, kb, policy, retrieval
from .money import summary_payments


def terms(text):
    return [word[:5] for word in re.findall("[а-яёa-z]{3,}",text.casefold())
            if word not in {"заказ","заказу","заказа","номер","покупка","строка","ord"}]


class Sections:
    """A document-level BM25 index and links back to actual Chroma chunk IDs."""
    def __init__(self, profile, docs=None):
        self.catalog = kb.load_catalog(profile)
        self.action = {}
        self.grouped = defaultdict(dict)
        self.postings = defaultdict(list)
        for chunk in retrieval.all_chunks(profile, docs):
            if chunk["section_id"] == "действие":
                self.action[chunk["source_id"]] = {**chunk,**chunk["metadata"]}
        rows = {}
        for sid,e in self.catalog.items():
            if sid not in self.action:
                continue
            self.grouped[e["rule_key"]][sid] = e
            rows[sid] = terms(" ".join((e["title"], e["title"], e["condition"], e["action"])))
        avg = sum(map(len,rows.values())) / max(len(rows),1)
        for sid,row in rows.items():
            for word,n in Counter(row).items():
                self.postings[word].append((sid,n*2.2/(n+1.2*(0.25+0.75*len(row)/max(avg,1)))))
        self.n = len(rows)

    def lexical(self, question):
        scores = Counter()
        for word in sorted(set(terms(question))):
            posting = self.postings.get(word,())
            idf = math.log((self.n+1)/(len(posting)+0.5))
            for sid,tf in posting:
                scores[sid] += idf*tf
        return sorted(scores,key=lambda x:(-scores[x],x))[:80]

    def rank(self, profile, question, dense, contexts, k=5, *, timings=None):
        """Paired ablations with the same candidate pool and the same output budget."""
        tick = perf_counter()
        variants = {"dense":dense[:k]}
        if not self.n:
            return variants
        first = list(dict.fromkeys(h["source_id"] for h in dense if h["source_id"] in self.action))
        ranks = Counter({sid:1/(60+i) for i,sid in enumerate(first,1)})

        def take(scores):
            winners = sorted(scores,key=lambda s:(-scores[s],s))[:k]
            return [{**self.action[s],"rank":i,"score":round(scores[s],6)}
                    for i,s in enumerate(winners,1)]

        variants["action"] = take(ranks)
        if timings is not None:
            timings["action_ms"].append((perf_counter()-tick)*1000)
        tick = perf_counter()
        for i,sid in enumerate(self.lexical(question),1):
            ranks[sid] += 1/(60+i)
        variants["hybrid"] = take(ranks)
        if timings is not None:
            timings["bm25_fusion_ms"].append((perf_counter()-tick)*1000)
        tick = perf_counter()
        allowed, weighted, facts_only = {}, {}, {}
        for facts, processes, predicates in contexts:
            for key,editions in self.grouped.items():
                sample = next(iter(editions.values()))
                if sample["process"] not in processes:
                    continue
                selection = applicability.select(profile,key,facts,facts["request_date"],
                                                   catalog=editions,with_citation=False)
                if selection["status"]=="missing":
                    continue
                selected = selection["conflict_entries"] or [selection["entry"]]
                for entry in selected:
                    sid = entry["source_id"]
                    base = ranks[sid]
                    allowed[sid] = max(base,allowed.get(sid,0))
                    conditions = entry.get("condition_facts",{})
                    # Only evidence present on the card can boost a regulation.
                    matched = sum(1 for f,v in conditions.items()
                                  if f in predicates and predicates[f]==v)
                    # Safety limits are relevant whenever quoting a refund, even
                    # when no overpayment has occurred.
                    safety = ("refund_candidate" in conditions and predicates.get("calculate_refund"))
                    contradiction = any(f in predicates and predicates[f]!=v
                                        for f,v in conditions.items())
                    score = 0.5 if matched or safety else 0
                    # Within the seller's window prefer the partner's actual
                    # return procedure to the general platform window.
                    if (predicates.get("seller_type") == "partner"
                            and conditions.get("days_since_delivery") == "<=14"):
                        score -= 0.1
                    if selection["status"]=="conflict":
                        score += 1
                        contradiction = False
                    if not contradiction:
                        weighted[sid] = max(base+score,weighted.get(sid,0))
                        facts_only[sid] = max(score,facts_only.get(sid,0))
        variants["scope"] = take(allowed)
        variants["facts"] = take(weighted)
        for hit in variants["facts"]:
            if self.catalog[hit["source_id"]].get("conflict_group"):
                hit["review_only"] = True
        if timings is not None:
            variants["facts_only"] = take(facts_only)
        if timings is not None:
            timings["scope_and_facts_ms"].append((perf_counter()-tick)*1000)
        return variants


@lru_cache(maxsize=2)
def sections(profile, version):
    return Sections(profile)


def contexts(card, plan, identity=False, ambiguous=False, *, profile=None):
    """Query expansion from observed events, before the recommendation stage."""
    at = card["as_of"]
    if card["status"]!="ok" or identity or ambiguous:
        facts = policy.rule_facts(card,channel="chat")
        flags = {"matching_items":">1"} if ambiguous else {"owned":card["status"]=="ok"}
        yield facts, {"identification"}, flags
    if card["status"]!="ok" or identity:
        return
    order = card["order"]
    items = card["items"]
    for item in items:
        for intent in plan.get(item["item_id"],()):
            facts = policy.rule_facts(card,item,at,channel="chat")
            flags = {}
            domains = {intent}
            partner = facts["seller_type"]=="partner"
            delivered = bool(item.get("delivered_at"))
            status = item["status"]
            saved = item.get("breakdown") or {}
            pending = any(r["status"] in ("expected","initiated") for r in item["refunds"])
            if intent=="cancel":
                domains = {"cancellation"}
                if status=="cancelled":
                    flags["cancellation_executed"] = True
                elif delivered:
                    flags["order_status"] = "delivered"
                elif status in ("in_transit","handed_to_carrier","shipped"):
                    flags["order_status"] = "in_transit"
                    if partner:
                        domains.add("delivery")
                        flags["delivery_executor"] = item["delivery_executor"]
                else:
                    flags["order_status"] = "before_handover"
                    flags["seller_type"] = facts["seller_type"]
            elif intent=="return":
                if status=="cancelled":
                    domains = {"cancellation"}
                    flags["cancellation_executed"] = True
                elif pending:
                    flags["return_in_progress"] = True
                elif not item["returnable"] or item["digital"]:
                    flags["returnable"] = False
                elif delivered:
                    days = (policy.parse_day(at)-policy.parse_day(item["delivered_at"])).days
                    window = policy.return_window_days(profile,facts,at,
                        item["seller"].get("return_days",14),catalog=kb._citation_catalog(profile))
                    # The registry uses the legacy <=14 / >14 predicate names
                    # even where a newer edition changes the actual window.
                    flags.update(delivered=True,returnable=True,
                                 days_since_delivery=">14" if days>window else "<=14")
                    if days<=window:
                        if partner:
                            flags["seller_type"] = "partner"
                        domains.add("bonus")
                        if not saved.get("confirmed"):
                            flags.update(saved_breakdown=False,payment_breakdown_confirmed=False)
                            domains.add("payment")
                        else:
                            flags["calculate_refund"] = True
                            if len(items)>1:
                                flags["partial_return"] = True
                            if saved["bonus_points"]:
                                flags["item_paid_with_bonus"] = True
                            else:
                                flags["item_bonus"] = 0
                            if saved["discount_kop"]:
                                domains.add("promo")
                                flags["saved_discount_breakdown"] = True
                else:
                    domains.add("cancellation")
                    flags["order_status"] = "in_transit"
                    flags["missing"] = ["reason","delivery_date"]
            elif intent=="payment":
                payments = card["payments"]
                facts["event_date"] = max((p["occurred_at"] for p in payments if p["kind"]=="charge"),
                                          default=at)[:10]
                history = summary_payments(payments)
                if pending:
                    flags["refund_status"]="expected|initiated"
                if history["duplicate_charge_suspected"]:
                    flags["distinct_charge_operations"]=">1"
                if history["duplicate_notifications"]:
                    flags["same_operation_id"]=True
                if history["hold_kop"]:
                    flags["operation_status"]="hold"
            elif intent=="claim":
                claims = [c for c in card["claims"] if c["item_id"] in (None,item["item_id"])]
                active = [c for c in claims if c["status"]!="closed"]
                if claims and not active:
                    flags["claim_status"]="closed"
                else:
                    flags["open_claim"]=bool(active)
                    if active and active[-1]["missing_materials"]:
                        flags["missing_materials"]=">0"
            elif intent=="warranty":
                domains.add("return")
                confirmed = status in ("defect_confirmed","warranty_approved")
                flags.update(defect_claimed=True,defect_confirmed=confirmed,seller_type=facts["seller_type"])
                if delivered:
                    months=policy.warranty_months(profile,facts,at,catalog=kb._citation_catalog(profile))
                    flags["warranty_valid"]=policy.warranty_valid(item["delivered_at"],at,months)
            elif intent=="delivery":
                if partner:
                    flags["delivery_executor"]=item["delivery_executor"]
                if len(card["shipments"])>1:
                    flags["shipments"]=">1"
                ship=item.get("shipment") or {}
                if (ship.get("planned_delivery_at") and ship["planned_delivery_at"]<at
                        and ship.get("status") not in ("delivered","cancelled")):
                    flags["planned_date_passed"]=True
            elif intent=="escalate":
                domains={"dispute"}
                flags["operator_authorized"]=False
            elif intent=="dispute":
                domains.add("return")
                if delivered:
                    days = (policy.parse_day(at)-policy.parse_day(item["delivered_at"])).days
                    window = policy.return_window_days(profile,facts,at,
                        item["seller"].get("return_days",14),catalog=kb._citation_catalog(profile))
                    flags["partner_refusal_grounded"]=days>window
                    if partner and days<=window:
                        flags["seller_type"]="partner"
            elif intent=="bonus":
                if saved.get("confirmed"):
                    flags["paid"]=True
                else:
                    domains.add("payment")
                    flags["payment_breakdown_confirmed"]=False
            elif intent=="promo" and order.get("promo"):
                promo=order["promo"]
                valid=promo["valid_from"]<=facts["purchase_date"]<=promo["valid_to"]
                flags["promo_valid_on_purchase"]=valid
                flags["bonus_compatible"]=bool(promo.get("bonus_compatible",True))
                if valid and any(promo["category"] not in (None,"any",i["category"]) or
                                 promo["seller_type"] not in (None,"any",i["seller"]["seller_type"])
                                 for i in items):
                    flags["ineligible_items"]=">0"
            yield facts, domains, flags
