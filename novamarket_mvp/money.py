"""Money and bonus arithmetic for NovaMarket (NM-04).

All money is stored in kopecks (int), bonus points are integers.
No floating point is used for payouts or point allocation.
"""
from fractions import Fraction


def rubles_to_kop(value):
    return int(round(Fraction(str(value)) * 100))


def kop_to_rub(kop):
    sign = "-" if kop < 0 else ""
    kop = abs(int(kop))
    return f"{sign}{kop // 100}.{kop % 100:02d}"


def allocate_points(total_points, items, *, cap_total=None):
    """Allocate integer bonus points proportionally with per-item caps.

    items: iterable of {"item_id", "weight_kop", "cap_points" (optional int or None)}.
    Excluded items should simply be omitted. If cap_total is given, the total
    allocation never exceeds it (and never exceeds sum of finite caps).
    Rounding: floor + largest fractional remainder; ties by item_id ascending.
    Redistribution: water-filling among items with free cap.
    Returns (allocation dict item_id -> points, info dict).
    """
    total = max(0, int(total_points))
    if cap_total is not None:
        total = min(total, max(0, int(cap_total)))
    entries = []
    for raw in items:
        item_id = raw["item_id"]
        weight = int(raw.get("weight_kop", 0))
        cap = raw.get("cap_points")
        if cap is not None:
            cap = max(0, int(cap))
        entries.append({"item_id": item_id, "weight": weight, "cap": cap})
    entries.sort(key=lambda e: e["item_id"])
    eligible = [e for e in entries if e["weight"] > 0 and (e["cap"] is None or e["cap"] > 0)]
    if not eligible or total == 0:
        return {e["item_id"]: 0 for e in entries}, {"total_requested": int(total_points),
                                                    "total_allocated": 0, "limited": total < int(total_points)}

    sum_caps = sum(e["cap"] for e in eligible if e["cap"] is not None)
    unlimited = any(e["cap"] is None for e in eligible)
    if not unlimited:
        if total > sum_caps:
            total = sum_caps
        # Remove zero-cap entries from allocation consideration, but keep keys.
    # Water-filling on exact Fractions.
    fixed = {}
    remaining = Fraction(total)
    active = list(eligible)
    while active:
        weight_sum = sum(e["weight"] for e in active)
        if weight_sum == 0:
            break
        overflow = []
        shares = {}
        for e in active:
            shares[e["item_id"]] = remaining * Fraction(e["weight"], weight_sum)
        for e in active:
            if e["cap"] is not None and shares[e["item_id"]] >= e["cap"]:
                overflow.append(e)
        if not overflow:
            break
        for e in overflow:
            fixed[e["item_id"]] = Fraction(e["cap"])
            remaining -= e["cap"]
            active.remove(e)
    continuous = {}
    for e in entries:
        if e["item_id"] in fixed:
            continuous[e["item_id"]] = fixed[e["item_id"]]
        elif e in active:
            weight_sum = sum(x["weight"] for x in active)
            continuous[e["item_id"]] = (remaining * Fraction(e["weight"], weight_sum)
                                        if weight_sum else Fraction(0))
        else:
            continuous[e["item_id"]] = Fraction(0)

    allocation = {e["item_id"]: int(continuous[e["item_id"]]) for e in entries}
    allocated = sum(allocation.values())
    remainder = total - allocated
    ranked = []
    for e in entries:
        if e["item_id"] not in {x["item_id"] for x in active} and e["cap"] is not None \
                and continuous[e["item_id"]] >= e["cap"]:
            continue  # capped item cannot exceed its cap
        frac = continuous[e["item_id"]] - int(continuous[e["item_id"]])
        ranked.append((-frac, e["item_id"]))
    ranked.sort()
    idx = 0
    while remainder > 0 and ranked:
        _, item_id = ranked[idx % len(ranked)]
        idx += 1
        if len(ranked) == 0:
            break
        allocation[item_id] += 1
        remainder -= 1
        # If all free items got one extra and remainder still >0 (should not happen),
        # loop continues; capped items are filtered above.
        if idx >= len(ranked) and remainder > 0:
            # Filter out capped items, allow another pass only if no caps block.
            ranked = [r for r in ranked if True]
            if all(e["cap"] is not None and allocation[e["item_id"]] >= e["cap"]
                   for e in entries if e["item_id"] in allocation):
                break
    return allocation, {"total_requested": int(total_points), "total_allocated": sum(allocation.values()),
                        "limited": sum(allocation.values()) < int(total_points)}


def distribute_discount(discount_kop, eligible_items):
    """Distribute a discount in kopecks proportionally by price with largest remainder."""
    discount_kop = max(0, int(discount_kop))
    items = sorted(eligible_items, key=lambda x: x["item_id"])
    weights = {i["item_id"]: int(i["amount_kop"]) for i in items if i["amount_kop"] > 0}
    total_weight = sum(weights.values())
    if not weights or discount_kop == 0:
        return {i["item_id"]: 0 for i in items}
    shares = {k: Fraction(discount_kop * w, total_weight) for k, w in weights.items()}
    result = {k: int(v) for k, v in shares.items()}
    rem = discount_kop - sum(result.values())
    order = sorted(weights, key=lambda k: (-(shares[k] - int(shares[k])), k))
    for k in order[:rem]:
        result[k] += 1
    for i in items:
        result.setdefault(i["item_id"], 0)
    return result


def summary_payments(operations):
    """Group payment operations, deduplicating repeated notifications.

    operations: list of dicts with operation_id, kind, status, amount_kop.
    Returns a structured summary; repeated operation_id is counted once.
    Distinct executed 'charge' operations are returned separately for escalation.
    """
    by_op = {}
    notifications = 0
    for op in operations:
        # order_card already coalesces repeated notifications by operation_id.
        count = int(op.get("notification_count", 1))
        notifications += count
        by_op.setdefault(op["operation_id"], {
            "operation_id": op["operation_id"], "kind": op["kind"],
            "status": op["status"], "amount_kop": int(op["amount_kop"]),
            "notifications": 0})
        by_op[op["operation_id"]]["notifications"] += count
    ops = sorted(by_op.values(), key=lambda x: x["operation_id"])
    executed_charges = [o for o in ops if o["kind"] == "charge" and o["status"] == "executed"]
    executed_holds = [o for o in ops if o["kind"] == "hold" and o["status"] == "executed"]
    expected_refunds = [o for o in ops if o["kind"] == "refund_expected"]
    done_refunds = [o for o in ops if o["kind"] == "refund_done" and o["status"] == "executed"]
    return {
        "operations": ops,
        "operations_count": len(ops),
        "notifications_count": notifications,
        "duplicate_notifications": notifications - len(ops),
        "charged_kop": sum(o["amount_kop"] for o in executed_charges),
        "charged_operations": executed_charges,
        "duplicate_charge_suspected": len(executed_charges) > 1,
        "hold_kop": sum(o["amount_kop"] for o in executed_holds),
        "refund_expected_kop": sum(o["amount_kop"] for o in expected_refunds),
        "refund_done_kop": sum(o["amount_kop"] for o in done_refunds),
    }


def refund_item(quantity_returned, *, price_kop, paid_kop, bonus_points, refunded_money_kop=0,
                refunded_bonus=0, quantity=1, confirmed=True):
    """Calculate refund for an item line using saved payment breakdown.

    No current-policy guesswork: if the breakdown is not confirmed, return
    needs_reconciliation. Never refund more than the saved paid money/points
    or repeat an already executed refund.
    """
    if not confirmed or paid_kop is None or bonus_points is None:
        return {"status": "needs_reconciliation", "money_kop": 0, "bonus_points": 0,
                "reason": "Нет подтверждённой сохранённой разбивки оплаты"}
    quantity = int(quantity)
    quantity_returned = int(quantity_returned)
    if quantity <= 0 or quantity_returned <= 0:
        raise ValueError("Некорректное количество")
    if quantity_returned > quantity:
        return {"status": "invalid_quantity", "money_kop": 0, "bonus_points": 0}
    price_kop, paid_kop, bonus_points = int(price_kop), int(paid_kop), int(bonus_points)
    already_money = int(refunded_money_kop)
    already_bonus = int(refunded_bonus)
    if quantity_returned == quantity:
        gross_money, gross_bonus = paid_kop, bonus_points
    else:
        # proportional to quantity with exact remainder on last units
        gross_money = paid_kop * quantity_returned // quantity
        gross_bonus = bonus_points * quantity_returned // quantity
    money_left = max(0, paid_kop - already_money)
    bonus_left = max(0, bonus_points - already_bonus)
    money = min(gross_money, money_left)
    bonus = min(gross_bonus, bonus_left)
    if money == 0 and bonus == 0:
        return {"status": "already_refunded" if (already_money or already_bonus) else "zero",
                "money_kop": 0, "bonus_points": 0}
    return {
        "status": "ok",
        "money_kop": money,
        "bonus_points": bonus,
        "money_rub": kop_to_rub(money),
        "limited_by_paid": gross_money > money_left or gross_bonus > bonus_left,
    }


def return_order_total(items):
    """Sum refund preview rows; only useful for tests/display."""
    return {"money_kop": sum(i["money_kop"] for i in items),
            "bonus_points": sum(i["bonus_points"] for i in items)}
