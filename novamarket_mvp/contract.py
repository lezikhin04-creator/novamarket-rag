"""Convert a trusted local scenario to the minimum browser representation."""
from dataclasses import dataclass, asdict, field
from datetime import datetime, timezone
from typing import Literal, TypedDict



def utc(value: str) -> str:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone")
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class Request:
    customer_id: str
    order_id: str
    as_of: str
    question: str

    @classmethod
    def parse(cls, data):
        if not isinstance(data, dict):
            raise ValueError("request")
        fields = {}
        for key, limit in (("customer_id", 64), ("order_id", 64), ("as_of", 48), ("question", 2000)):
            v = data.get(key)
            if not isinstance(v, str) or not v.strip() or len(v) > limit:
                raise ValueError(key)
            fields[key] = v.strip()
        fields["as_of"] = utc(fields["as_of"])
        return cls(**fields)


class Evidence(TypedDict):
    title: str
    source_id: str
    revision: str
    section_title: str
    start_line: int
    end_line: int
    quote: str
    published_at: str
    effective_from: str
    effective_to: str | None
    lines: list[str]
    review_only: bool


class Money(TypedDict):
    requested_quantity: int
    paid_kop: int
    bonus_points: int
    refund_money_kop: int
    refund_bonus_points: int


class Deadline(TypedDict):
    days: int
    calendar: str
    start_event: str | None
    due_at: str | None


@dataclass
class Step:
    number: int
    item_id: str | None
    product: str
    facts: dict
    state: Literal["review", "confirmed", "clarify", "gap", "conflict", "escalate"] = "review"
    title: str = "Нужна проверка специалиста"
    owner: str = ""
    detail: str = ""
    notes: list[str] = field(default_factory=list)
    grounds: list[Evidence] = field(default_factory=list)
    money: Money | None = None
    deadlines: list[Deadline] = field(default_factory=list)
    history: str = ""
    phrase: str = ""


class Result(TypedDict, total=False):
    status: Literal["ok", "denied", "error", "unavailable"]
    context: dict
    steps: list[dict]
    other: list[dict]
    mode: str
    version: str
    explanation: str


def pick(obj, keys):
    return {k: obj[k] for k in keys.split() if isinstance(obj.get(k), str)}


def rows(data):
    group = list(data.get("recommendations") or [])
    single = data.get("recommendation")
    if single and single not in group and (not group or single.get("missing")
                                          or single.get("missing_rules")):
        group.append(single)
    for key in ("missing", "missing_rules"):
        missing = [v for v in data.get(key, []) if not any(v in a.get(key, []) for a in group)]
        if missing:
            group.append({key: missing})
    if data.get("status") == "partial" and all(
        a.get("status") == "answered" and not (a.get("missing_rules") or a.get("missing"))
        for a in group
    ):
        group.append({"missing_rules": ["Часть обращения требует проверки"]})
    return group or [{}]



def deadlines(row, names):
    output=[]
    for d in row.get("deadlines") or []:
        if (d.get("source_id") not in names or type(d.get("days")) is not int or d["days"]<=0
            or d.get("calendar") not in ("business","calendar")):
            continue
        # This demo has neither a verified calendar nor a trusted starting event.
        output.append(dict(days=d["days"],calendar=d["calendar"],start_event=None,due_at=None))
    return output

"""Use only verified values from the saved line. Never distribute charges here."""
from decimal import Decimal, InvalidOperation

HISTORY = {
    "inform_refund_pending": "В обработке. Зачисление не подтверждено.",
    "inform_refund_done": "Возврат выполнен по данным системы.",
    "already_refunded": "Возврат уже проведён. Повтор не требуется.",
}


def checked(calculation, receipt):
    keys = ("requested_quantity", "price_kop", "discount_kop", "paid_kop", "bonus_points",
            "refund_money_kop", "refund_bonus_points")
    if not isinstance(calculation,dict) or not isinstance(receipt,dict):
        return None
    if any(type(calculation.get(k)) is not int or not 0 <= calculation[k] <= 10**12 for k in keys):
        return None
    if any(type(receipt.get(k)) is not int or receipt[k] < 0 for k in
           ("remaining", "charged_kop", "money_limit", "bonus_limit")):
        return None
    c=calculation
    try:
        rub=Decimal(c["refund_money_rub"])
    except (InvalidOperation, KeyError, TypeError):
        return None
    if not rub.is_finite() or rub != Decimal(c["refund_money_kop"])/100:
        return None
    if (not 1 <= c["requested_quantity"] <= receipt["remaining"]
        or c["paid_kop"] > receipt["charged_kop"]
        or c["refund_money_kop"] > min(c["paid_kop"], receipt["money_limit"])
        or c["refund_bonus_points"] > min(c["bonus_points"], receipt["bonus_limit"])
        or c.get("refund_status") or c["discount_kop"]>c["price_kop"]):
        return None
    return {key:c[key] for key in keys}

# Independently specified limits of synthetic scenarios, never reconstructed from a reply.
