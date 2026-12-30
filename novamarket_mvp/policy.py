"""Shared policy parameters read from applicable regulation editions."""
import calendar
import re
from datetime import date

from . import applicability


def parse_day(value):
    return date.fromisoformat(str(value)[:10])


def rule_facts(card, item=None, as_of=None, *, event_date=None, channel=None):
    """Applicability facts derived only from the visible card at T."""
    order = card.get("order") or {}
    customer = card.get("customer") or {}
    facts = {
        "seller_type": "own", "category": "any", "region": customer.get("region"),
        "loyalty": customer.get("loyalty_tier"), "seller_id": None,
        "purchase_date": str(order.get("created_at", ""))[:10],
        "request_date": str(as_of or card.get("as_of", ""))[:10],
        "event_date": str(event_date or as_of or card.get("as_of", ""))[:10],
        "payment_method": order.get("payment_method"),
    }
    if channel:
        facts["channel"] = channel
    if item:
        seller = item.get("seller") or {}
        facts.update({
            "seller_type": seller.get("seller_type", "own"),
            "seller_id": item.get("seller_id"),
            "category": item.get("category"),
            "region": order.get("region") or customer.get("region"),
            "loyalty": customer.get("loyalty_tier"),
            "delivery_executor": item.get("delivery_executor"),
            "carrier": (item.get("shipment") or {}).get("carrier"),
            "event_date": str(event_date or item.get("delivered_at") or as_of
                              or card.get("as_of", ""))[:10],
        })
    return facts


def add_months(value, months):
    start = parse_day(value)
    month_index = start.month - 1 + int(months)
    year = start.year + month_index // 12
    month = month_index % 12 + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def warranty_valid(delivered_at, as_of, months):
    if not delivered_at or not as_of:
        return False
    return parse_day(as_of) <= add_months(delivered_at, months)


def _first_int(pattern, text, default=None):
    match = re.search(pattern, text or "", flags=re.I)
    return int(match.group(1)) if match else default


def return_window_days(profile, facts, as_of, fallback_days=14, catalog=None):
    """Return window in calendar days from the applicable RETURN-STANDARD edition."""
    result = applicability.select(profile, "RETURN-STANDARD", facts, as_of,
                                  catalog=catalog, with_citation=False)
    entry = result.get("entry")
    if not entry:
        return int(fallback_days)
    text = entry.get("condition", "") + " " + entry.get("action", "")
    value = _first_int(r"не более\s+(\d+)\s+календарных", text)
    if value is None:
        value = _first_int(r"окно возврата\s+(\d+)", text)
    return value if value is not None else int(fallback_days)


def warranty_months(profile, facts, as_of, fallback_months=12, catalog=None):
    """Warranty length from the applicable own/partner warranty edition."""
    if facts.get("seller_type") == "partner":
        result = applicability.select(profile, "WARRANTY-PARTNER", facts, as_of,
                                      catalog=catalog, with_citation=False)
    else:
        result = applicability.select(profile, "WARRANTY-OWN", facts, as_of,
                                      catalog=catalog, with_citation=False)
    entry = result.get("entry")
    if not entry:
        return int(fallback_months)
    text = entry.get("condition", "") + " " + entry.get("action", "")
    value = _first_int(r"(\d+)\s*мес", text)
    return value if value is not None else int(fallback_months)
