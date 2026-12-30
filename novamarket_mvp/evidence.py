"""Final assertions shared by the HTTP and CLI entry points."""
from . import applicability,kb
from .proof import require
from .scope import permits,extract,payment_matches
from .snapshot import document
from .language import parse
import re


def check_ground(p,profile,at,ground,key,filters):
    sid=ground["source_id"]
    entry=kb._citation_catalog(p)[sid]
    require(entry["rule_key"]==key and permits(entry["scope"],filters))
    require(payment_matches(entry,filters))
    require(applicability._active_for_date(entry,{},at))
    expected=document(profile,{"as_of":at},dict(kb.citation(p,sid),review_only=bool(entry.get("conflict_group"))))
    require(expected==ground)


def verify_guide(p,at,steps):
    for step in steps:
        filters=extract(step["question"])
        require(bool(step["grounds"]) and bool(step["summary"].strip()))
        for g in step["grounds"]:
            check_ground(p,"full",at,g,step["key"],filters)
        if step["grounds"][0]["review_only"]:
            require(step["conflict"] and len(step["grounds"])>=2)
        require(step["owner"]==step["grounds"][0]["owner"])


def verify_order(result,card,text):
    if result["status"]!="ok":
        return
    items={it["item_id"]:it for it in card["items"]}
    blocked={verb for part in parse(text) for verb in part.blocked}
    for s in result["steps"]:
        item=items.get(s.get("item_id"))
        require(item is not None or not s.get("item_id"))
        if item:
            require(s["product"]==item["product_name"])
            if s.get("facts",{}).get("status"):
                require(s["facts"]["status"]==item["status"])
        if s.get("money"):
            b=item["breakdown"] if item else None
            m=s["money"]
            require("return" not in blocked and s["state"]=="confirmed")
            require(any(g["rule_key"] in {"RETURN-STANDARD","RETURN-PARTNER-POLICY"} for g in s["grounds"]))
            require(b and b["confirmed"] and not item.get("refunds"))
            require(all(b[k]==m[k] for k in ("price_kop","paid_kop","discount_kop","bonus_points")))
            require(b["paid_kop"]+100*b["bonus_points"]+b["discount_kop"]==b["price_kop"])
            n=m["requested_quantity"]
            require(type(n) is int and 0<n<=item["quantity"])
            require(m["refund_money_kop"]==b["paid_kop"]*n//item["quantity"])
            require(m["refund_bonus_points"]==b["bonus_points"]*n//item["quantity"])
        if s["state"]!="confirmed":
            require(not s.get("money"))
        if s["title"]=="Оплата баллами":
            require(item and item["breakdown"]["confirmed"])
            require(re.findall(r"\d+",s["detail"])==[str(item["breakdown"]["bonus_points"])])
        if "return" in blocked:
            require(not any(g["rule_key"].startswith("RETURN-") for g in s["grounds"]))
        if "cancel" in blocked:
            # A separate item may explicitly be cancelled while another must stay untouched.
            from .engine import matched_items
            ignored=[it for part in parse(text) if "cancel" in part.blocked
                     for it in matched_items(part.original,card["items"])]
            if not ignored or item in ignored:
                require(not any(g["rule_key"].startswith("CANCEL-") for g in s["grounds"]))
        if s["state"]=="confirmed":
            require(bool(s["owner"]) and not any(g.get("review_only") for g in s["grounds"]))
