"""Read the as-of card from a read-only SQLite connection."""
import json
import sqlite3

def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _as_of_filter(rows, as_of):
    return [r for r in rows if r["occurred_at"] <= as_of and r["known_at"] <= as_of]


def _latest_status(events, entity_type, entity_id, default="unknown"):
    best = None
    for event in events:
        if event["entity_type"] == entity_type and event["entity_id"] == entity_id \
                and event["event_type"] == "status":
            key = (event["occurred_at"], event["event_id"])
            if best is None or key >= best[0]:
                data = event["data"]
                try:
                    if isinstance(data, str):
                        data = json.loads(data)
                    status = data.get("status") if isinstance(data, dict) else None
                except ValueError:
                    status = None
                best = (key, status or default)
    return best[1] if best else default


def _row_dict(row):
    return {k: row[k] for k in row.keys()}


def order_card(conn, customer_id, order_id, as_of, *, include_events=False):
    """Build a purchase card visible at moment T.

    Returns status:
    - ok: verified ownership; card is complete as of T;
    - clarification_required: not found, foreign or not yet existing at T.
      No order facts are returned in that case.
    All events require BOTH occurred_at <= T and known_at <= T.
    """
    order = conn.execute("SELECT * FROM orders WHERE order_id = ?", (order_id,)).fetchone()
    if order is None or order["customer_id"] != customer_id or order["created_at"] > as_of:
        return {"status": "clarification_required", "as_of": as_of,
                "reason": "ownership_or_not_found",
                "message": "Не удалось подтвердить заказ для указанного клиента. Уточните номер заказа."}
    customer = conn.execute("SELECT * FROM customers WHERE customer_id = ?", (customer_id,)).fetchone()
    events = conn.execute(
        "SELECT * FROM order_events WHERE order_id = ? AND occurred_at <= ? AND known_at <= ? "
        "ORDER BY occurred_at, event_id", (order_id, as_of, as_of)).fetchall()
    events = [_row_dict(e) for e in events]
    for event in events:
        try:
            event["data"] = json.loads(event["data"])
        except ValueError:
            event["data"] = {}

    items = []
    breakdown_rows = {r["item_id"]: r for r in conn.execute(
        "SELECT b.* FROM payment_breakdowns b JOIN order_items i ON i.item_id = b.item_id "
        "WHERE i.order_id = ? AND b.known_at <= ?", (order_id, as_of)).fetchall()}
    shipment_rows = [dict(r) for r in conn.execute(
        "SELECT * FROM shipments WHERE order_id = ? AND created_at <= ? ORDER BY shipment_id",
        (order_id, as_of)).fetchall()]
    shipments = {}
    for ship in shipment_rows:
        ship["status"] = _latest_status(events, "shipment", ship["shipment_id"], "created")
        shipments[ship["shipment_id"]] = ship
    seller_cache = {}

    for row in conn.execute(
            "SELECT i.*, p.name AS product_name, p.category, p.returnable, p.digital "
            "FROM order_items i JOIN products p ON p.product_id = i.product_id "
            "WHERE i.order_id = ? AND i.created_at <= ? ORDER BY i.item_id",
            (order_id, as_of)).fetchall():
        item = dict(row)
        seller = seller_cache.get(item["seller_id"])
        if seller is None:
            seller = dict(conn.execute("SELECT * FROM sellers WHERE seller_id = ?",
                                       (item["seller_id"],)).fetchone())
            seller_cache[item["seller_id"]] = seller
        item["seller"] = seller
        item["status"] = _latest_status(events, "item", item["item_id"], "created")
        delivered = [e["occurred_at"] for e in events
                     if e["entity_type"] == "item" and e["entity_id"] == item["item_id"]
                     and e["event_type"] == "status"
                     and isinstance(e["data"], dict) and e["data"].get("status") == "delivered"]
        item["delivered_at"] = max(delivered) if delivered else None
        item["shipment"] = shipments.get(item["shipment_id"])
        breakdown = breakdown_rows.get(item["item_id"])
        if breakdown:
            b = dict(breakdown)
            b["confirmed"] = bool(b["confirmed"])
            item["breakdown"] = b
        else:
            item["breakdown"] = None
        items.append(item)

    payments = []
    seen_ops = {}
    for row in conn.execute(
            "SELECT * FROM payment_notifications WHERE order_id = ? AND occurred_at <= ? "
            "AND known_at <= ? ORDER BY occurred_at, notification_id",
            (order_id, as_of, as_of)).fetchall():
        op = dict(row)
        existing = seen_ops.get(op["operation_id"])
        if existing is None:
            op["notification_count"] = 1
            seen_ops[op["operation_id"]] = op
            payments.append(op)
        else:
            existing["notification_count"] += 1

    refunds_map = {}
    for row in conn.execute(
            "SELECT r.* FROM refunds r JOIN order_items i ON i.item_id = r.item_id AND i.order_id = r.order_id "
            "WHERE r.order_id = ? AND r.created_at <= ? ORDER BY r.created_at, r.refund_id",
            (order_id, as_of)).fetchall():
        ref = dict(row)
        statuses = conn.execute(
            "SELECT status, occurred_at, known_at FROM refund_events WHERE refund_id = ? "
            "AND occurred_at <= ? AND known_at <= ? ORDER BY occurred_at, status",
            (ref["refund_id"], as_of, as_of)).fetchall()
        # A refund row has no known_at. Wait for the first visible event.
        if not statuses:
            continue
        ref["events"] = [dict(s) for s in statuses]
        ref["status"] = statuses[-1]["status"]
        refunds_map[ref["refund_id"]] = ref
    for item in items:
        item["refunds"] = [r for r in refunds_map.values() if r["item_id"] == item["item_id"]]

    bonus = [dict(r) for r in conn.execute(
        "SELECT * FROM bonus_entries WHERE order_id = ? AND occurred_at <= ? AND known_at <= ? "
        "ORDER BY occurred_at, entry_id", (order_id, as_of, as_of)).fetchall()]

    claims = []
    for row in conn.execute(
            "SELECT * FROM claims WHERE order_id = ? AND created_at <= ? AND known_at <= ? "
            "ORDER BY created_at, claim_id", (order_id, as_of, as_of)).fetchall():
        claim = dict(row)
        claim["missing_materials"] = json.loads(claim["missing_materials"])
        claim["previous_actions"] = json.loads(claim["previous_actions"])
        statuses = conn.execute(
            "SELECT status, occurred_at, known_at, note FROM claim_events WHERE claim_id = ? "
            "AND occurred_at <= ? AND known_at <= ? ORDER BY occurred_at, status",
            (claim["claim_id"], as_of, as_of)).fetchall()
        claim["status_events"] = [dict(s) for s in statuses]
        claim["status"] = statuses[-1]["status"] if statuses else "open"
        claims.append(claim)

    order_data = _row_dict(order)
    if order_data.get("promo_id"):
        promo_row = conn.execute("SELECT * FROM promos WHERE promo_id = ?",
                                 (order_data["promo_id"],)).fetchone()
        order_data["promo"] = _row_dict(promo_row) if promo_row else None
    else:
        order_data["promo"] = None
    card = {
        "status": "ok",
        "as_of": as_of,
        "customer": {"customer_id": customer["customer_id"], "loyalty_tier": customer["loyalty_tier"],
                     "region": customer["region"]},
        "order": {**order_data,
                  "status": _latest_status(events, "order", order_id, "created")},
        "items": items,
        "shipments": list(shipments.values()),
        "payments": payments,
        "refunds": list(refunds_map.values()),
        "bonus_entries": bonus,
        "claims": claims,
    }
    if include_events:
        card["events"] = events
    return card


def totals_by_item(card):
    """Convenience view: saved breakdown or unknown breakdown marker."""
    result = {}
    for item in card.get("items", []):
        b = item.get("breakdown")
        if b and b.get("confirmed"):
            result[item["item_id"]] = {
                "price_kop": b["price_kop"], "discount_kop": b["discount_kop"],
                "paid_kop": b["paid_kop"], "bonus_points": b["bonus_points"],
                "confirmed": True,
            }
        else:
            result[item["item_id"]] = {"confirmed": False, "reason": "needs_reconciliation"}
    return result
