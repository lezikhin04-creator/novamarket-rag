"""Runtime checks on already visible facts. No access to labels or generation."""
import re

from . import policy
from .money import summary_payments


def conflict_warning(entry, facts):
    """Never treat an exact-day clause as a general eligibility rule."""
    if not entry.get("conflict_group") or entry["rule_key"]!="RETURN-STANDARD":
        return None
    exact = re.search(r"получен\s+(\d+)\s+(?:день|дня|дней)\s+назад",entry["condition"],re.I)
    if not exact:
        return None
    days=(policy.parse_day(facts["request_date"])-policy.parse_day(facts["event_date"])).days
    if days!=int(exact[1]):
        return f"По карточке прошло {days} кал. дн., в тексте условия указано {exact[1]}. Не применять автоматически."
    return None


def quantity(text):
    """Return None for an unspecified count and zero for a count needing clarification."""
    words = {"один":1,"одна":1,"одну":1,"одни":1,"одно":1,"две":2,"два":2,"три":3}
    token = r"(?<![\w-])(\d+|"+"|".join(words)+r")(?![\w-])"
    unit = r"(?:шт\w*|единиц\w*|экземпляр\w*|из\s+(?:\d+|двух|тр[её]х))"
    hits = re.findall(token+r"\s*"+unit,text.casefold())
    hits += re.findall(r"(?:вернуть|возврат|отменить|отмена|сдать|верните|отмените)\s+(?:только\s+)?"+token,text.casefold())
    values = {int(n) if n.isdecimal() else words[n] for n in hits}
    if len(values)==1:
        return values.pop()
    if values or re.search(r"часть|частичн|одн[ауио] из|несколько|половин",text,re.I):
        return 0
    return None


def clarify(item, field, title="Сверить данные позиции", owner="Оператор поддержки"):
    return dict(item_id=item["item_id"],product=item["product_name"],action="clarify_request",
                status="clarification_required",action_title=title,responsible=owner,
                missing=[field],notes=[],grounds=[],calculation=None)


def payment_issue(card, item):
    b = item.get("breakdown")
    if not b or not b.get("confirmed"):
        return "сохранённая разбивка по позиции"
    if "unit_price_kop" in item and b["price_kop"]!=item["unit_price_kop"]*item["quantity"]:
        return "стоимость и количество в чеке"
    if "payments" in card:
        total = summary_payments(card["payments"])["charged_kop"]
        confirmed = sum(i["breakdown"]["paid_kop"] for i in card["items"]
                        if i.get("breakdown") and i["breakdown"]["confirmed"])
        if confirmed>total:
            return "списания и суммы по позициям"
    allocated = [r for r in item["refunds"] if r["status"] in ("initiated","expected","done")]
    if (sum(r["money_kop"] for r in allocated)>b["paid_kop"] or
            sum(r["bonus_points"] for r in allocated)>b["bonus_points"]):
        return "остаток возврата по чеку"
    return None


def record_fact(item, action, title, evidence, calculation):
    """Observed transaction, not a policy decision or a new payment request."""
    return dict(item_id=item["item_id"],product=item["product_name"],action=action,
                action_title=title,status="answered",responsible="Оператор поддержки",
                missing=[],grounds=[],transaction_evidence=evidence,
                notes=["История операции. Повторное перечисление не назначать."],
                calculation=calculation)


def refund_history(item, action):
    rows = [r for r in item["refunds"] if r["status"]=="done"]
    evidence = [{k:r.get(k) for k in ("refund_id","status","money_kop","bonus_points")} for r in rows]
    return record_fact(item,action,"Возврат исполнен по данным операций",evidence,
                       dict(money_kop=sum(r["money_kop"] for r in rows),
                            bonus_points=sum(r["bonus_points"] for r in rows),refund_status="done"))
