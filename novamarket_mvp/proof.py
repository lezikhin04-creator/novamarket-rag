"""Fail-closed checks on action evidence, monetary limits and optional wording."""
from . import kb
from .money import kop_to_rub
from .client import LabError


def require(ok):
    if not ok:
        raise LabError("Не подтверждены основания или расчёт. Требуется проверка оператором.")


def verify_source(profile, card, src):
    entry = kb._citation_catalog(profile)[src["source_id"]]
    require(src["published_at"] == entry["published_at"] <= card["as_of"][:10])
    require(src["section_id"] == "действие")
    require(src["revision"] == entry["revision"] and src["rule_key"] == entry["rule_key"])
    path = profile.docs/src["source_id"]
    require(path.resolve().is_relative_to(profile.docs.resolve()))
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    a,b = src["start_line"],src["end_line"]
    require(1 <= a <= b <= len(lines))
    require("\n".join(lines[a-1:b]).strip() == src["quote"].strip()
            and entry["action"].strip() == src["quote"].strip())


def verify_step(profile, card, item, step, required_keys):
    sources = step["grounds"]
    require(step["action"] and step["responsible"])
    if step["status"]=="no_rule":
        require(not sources and not step.get("calculation"))
        return
    if step["status"]=="clarification_required":
        require(step["missing"] and not step.get("calculation"))
    if step.get("transaction_evidence"):
        require(not required_keys and not sources and step["status"]=="answered")
        calc=step["calculation"]
        evidence=step["transaction_evidence"]
        if step["action"]=="inform_hold_released":
            ops=[p for p in card["payments"] if p["status"]=="executed"]
            holds=[p for p in ops if p["kind"]=="hold"]
            releases=[p for p in ops if p["kind"]=="release"]
            require(len(holds)==len(releases)==1 and calc["hold_kop"]==0)
            require(holds[0]["amount_kop"]==releases[0]["amount_kop"]==calc["released_kop"])
            require([p["operation_id"] for p in holds+releases]==[r["operation_id"] for r in evidence])
        else:
            require(step["action"] in ("inform_refund_done","already_refunded"))
            done=[r for r in item["refunds"] if r["status"]=="done"]
            require(done and calc["refund_status"]=="done")
            require(evidence==[{k:r.get(k) for k in ("refund_id","status","money_kop","bonus_points")} for r in done])
            for key in ("money_kop","bonus_points"):
                require(calc[key]==sum(r[key] for r in done))
        return
    if step["status"]=="answered" or step["status"]=="escalation":
        require(sources)
    if step["action"]=="escalate_rule_conflict":
        require(len({s["source_id"] for s in sources})>=2 and not step.get("calculation"))
    else:
        require({s["rule_key"] for s in sources} == set(required_keys))
    for src in sources:
        verify_source(profile, card, src)
    calc = step.get("calculation")
    if step["action"] in ("accept_return","confirm_bonus_allocation","report_zero_bonus"):
        saved = item.get("breakdown")
        require(saved and saved["confirmed"] and calc)
        require(calc["bonus_points"]==saved["bonus_points"] and calc["paid_kop"]==saved["paid_kop"])
        require(saved["paid_kop"]+100*saved["bonus_points"]+saved["discount_kop"]==saved["price_kop"])
        require(min(saved["paid_kop"],saved["bonus_points"],saved["discount_kop"])>=0)
    if step["action"]=="accept_return":
        require(calc["price_kop"] == saved["price_kop"] and calc["discount_kop"] == saved["discount_kop"])
        refunds = item["refunds"]
        require(not any(r["status"] in ("initiated","expected") for r in refunds))
        done = [r for r in refunds if r["status"]=="done"]
        amount = saved["paid_kop"]-sum(r["money_kop"] for r in done)
        points = saved["bonus_points"]-sum(r["bonus_points"] for r in done)
        units=calc["requested_quantity"]
        quantity=item["quantity"]
        require(0 < units <= quantity)
        if units<quantity:
            require(not done)
            amount=amount*units//quantity
            points=points*units//quantity
        require(min(amount,points)>=0 and calc["refund_money_kop"]==amount
                and calc["refund_money_rub"]==kop_to_rub(amount)
                and calc["refund_bonus_points"]==points)
    if calc and "charged_kop" in calc:
        charges = {x["operation_id"]:x["amount_kop"] for x in card["payments"]
                   if x["kind"]=="charge" and x["status"]=="executed"}
        require(sum(charges.values())==calc["charged_kop"])
        require({x["operation_id"]:x["amount_kop"] for x in calc["charge_operations"]}==charges)
    if step["action"]=="inform_refund_pending":
        require(calc["money_rub"] == kop_to_rub(calc["money_kop"]))
        require(calc["refund_status"] in ("expected","initiated"))
        require(any((r["status"],r["money_kop"],r["bonus_points"])==
                    (calc["refund_status"],calc["money_kop"],calc["bonus_points"]) for r in item["refunds"]))
    if step["action"]=="inform_return_in_progress":
        require(calc["money_kop"] == calc["bonus_points"] == 0 and calc["money_rub"] == kop_to_rub(0))
        require(calc["refund_status"] in ("expected", "initiated"))
        require(any((r["status"], r["money_kop"], r["bonus_points"]) ==
                    (calc["refund_status"], calc["expected_money_kop"], calc["expected_bonus_points"])
                    for r in item["refunds"]))


def summaries(result):
    """Only complete, safe renderings can leave the local generator."""
    steps = result["recommendations"] or [result.get("recommendation")]
    variants = []
    for step in steps:
        if not step:
            return []
        label = step.get("item_id") or "Заказ"
        title = step["action_title"]
        detail = [step["responsible"]]
        if step.get("missing"):
            detail.append("Уточнить " + ", ".join(step["missing"]))
        c = step.get("calculation") or {}
        if "refund_money_kop" in c:
            detail.append(f"К возврату после проверки {c['refund_money_rub']} ₽ и {c['refund_bonus_points']} баллов")
        variants.append((label,title,". ".join(detail)))
    return ["\n".join(f"{line} — {title}. {detail}." for line,title,detail in variants),
            "\n".join(f"{title} ({line}). {detail}." for line,title,detail in variants)]
