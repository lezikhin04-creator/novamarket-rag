"""Line-level operating procedures. No access to evaluation data or to future events."""
from . import applicability, kb, policy

OPERATOR = "Оператор поддержки"


def route(profile, card, line, intent):
    at = card["as_of"]
    facts = policy.rule_facts(card, line, at, channel="chat")
    catalog = kb._citation_catalog(profile)

    def present(key):
        return applicability.select(profile,key,facts,at,catalog=catalog,
                                    with_citation=False)["status"] != "missing"

    def step(action, title, *keys, owner=OPERATOR, status="answered", missing=(), notes=()):
        return dict(item_id=line["item_id"], product=line["product_name"], action=action,
                    action_title=title, status=status, responsible=owner, calculation=None,
                    missing=list(missing), notes=list(notes), rule_keys=list(keys), grounds=[])

    def clarify(field):
        return step("clarify_request","Уточнить сведения до решения",status="clarification_required",
                    missing=[field])

    def absent():
        return step("no_rule","В доступных регламентах нет применимого основания",status="no_rule")

    partner = facts["seller_type"] == "partner"
    if intent=="claim":
        history = [c for c in card["claims"] if c["item_id"] in (None,line["item_id"])]
        active = [c for c in history if c["status"]!="closed"]
        if active:
            claim = active[-1]
            need = claim["missing_materials"]
            if need:
                return step("request_claim_materials","Дополнить материалы открытой претензии",
                            "CLAIM-OPEN-REPEAT","CLAIM-MISSING-EVIDENCE",
                            status="clarification_required",missing=need,
                            notes=["Не создавайте вторую претензию."])
            return step("continue_claim","Продолжить разбор открытой претензии","CLAIM-OPEN-REPEAT")
        if history:
            return step("inform_claim_closed","Сообщить о принятом решении","CLAIM-CLOSED")
        return step("register_claim","Уточнить материалы для регистрации претензии","CLAIM-NEW",
                    status="clarification_required",missing=["материалы претензии по категории"])

    if intent=="promo":
        promo = card["order"].get("promo")
        if not promo:
            return clarify("промокод")
        if not promo["valid_from"] <= facts["purchase_date"] <= promo["valid_to"]:
            return step("refuse_promo","На дату покупки код не действовал","PROMO-EXPIRED")
        eligible = [i for i in card["items"] if
                    promo["seller_type"] in (None,"any",i["seller"]["seller_type"]) and
                    promo["category"] in (None,"any",i["category"])]
        if not eligible:
            return step("explain_promo_exclusions","Нет подходящих продавцов или категорий",
                        "PROMO-ITEM-EXCLUDED")
        saved = [i["breakdown"] for i in card["items"] if i.get("breakdown")]
        if not saved or len(saved)!=len(card["items"]) or not all(b["confirmed"] for b in saved):
            return clarify("сохранённая скидка при оплате")
        discount = sum(b["discount_kop"] for b in saved)
        total = sum(i["quantity"]*i["unit_price_kop"] for i in eligible)
        if discount and not promo.get("bonus_compatible",True) and any(b["bonus_points"] for b in saved):
            return step("reconcile_promo","Сверить несовместимую скидку и оплату баллами",
                        "PROMO-BONUS-INCOMPATIBLE",status="clarification_required",
                        missing=["согласованные условия применения акции и баллов"])
        if any(i not in eligible and i["breakdown"]["discount_kop"] for i in card["items"]):
            return clarify("распределение скидки по допустимым позициям")
        if total < promo["min_amount_kop"]:
            return clarify("минимальная сумма и применённые условия акции")
        if discount and len(eligible)==len(card["items"]):
            return step("confirm_promo_discount","Показать сохранённую скидку по акции",
                        "PROMO-ELIGIBLE",owner="Система расчёта")
        if len(eligible)==len(card["items"]):
            return clarify("причина отсутствия скидки в платеже")
        return step("explain_promo_exclusions","Проверить ограничения продавца и категории",
                    "PROMO-ITEM-EXCLUDED",owner="Система расчёта" if discount else OPERATOR)

    if intent=="delivery":
        shipment = line.get("shipment")
        if not shipment:
            return clarify("отправление")
        rules = []
        if len(card["shipments"])>1:
            rules.append("DELIVERY-SPLIT-SHIPMENTS")
        if partner:
            rules.append("DELIVERY-SELLER" if line["delivery_executor"]=="seller"
                         else "DELIVERY-OWN-BY-NOVA")
        if (shipment["status"] not in ("delivered","cancelled") and
                shipment.get("planned_delivery_at") and shipment["planned_delivery_at"] < at):
            rules.append("DELIVERY-OVERDUE")
        rules = [k for k in rules if present(k)]
        if not rules:
            return absent()
        owner = ("Служба поддержки партнёров" if line["delivery_executor"]=="seller"
                 else "Логистика NovaMarket")
        overdue = "DELIVERY-OVERDUE" in rules
        return step("open_shipment_search" if overdue else "coordinate_delivery",
                    "Открыть розыск отправления" if overdue else "Проверить маршрут отправления",
                    *rules,owner=owner,notes=["До ответа перевозчика не обещать дату получения."])

    if intent=="warranty":
        if not line.get("delivered_at"):
            return clarify("дата получения товара")
        key = "WARRANTY-PARTNER" if partner else "WARRANTY-OWN"
        if not present(key):
            return absent()
        months = policy.warranty_months(profile,facts,at,catalog=catalog)
        if not policy.warranty_valid(line["delivered_at"],at,months):
            return step("offer_paid_repair","Срок истёк, уточнить варианты платного ремонта",
                        "WARRANTY-EXPIRED")
        if line["status"] in ("defect_confirmed","warranty_approved"):
            return step("follow_diagnostic_report","Сверить ремонт или замену с заключением",
                        key,"WARRANTY-CONFIRMED",owner="Продавец-партнёр" if partner else OPERATOR)
        return step("register_warranty_claim","Направить обращение на диагностику",
                    "RETURN-DEFECT",key,"WARRANTY-CLAIM-ONLY",
                    missing=["подтверждённое заключение диагностики"],
                    notes=["Жалоба на поломку не подтверждает гарантийный случай."])

    if intent=="escalate":
        return step("escalate_authority","Передать факты и превышение полномочий руководителю",
                    "ESCALATE-NOT-AUTHORIZED",owner="Руководитель смены",status="escalation")
    if intent=="dispute":
        if not partner:
            return absent()
        if not line.get("delivered_at"):
            return clarify("дата выдачи и основание отказа")
        refusals=[e for claim in card["claims"] if claim["item_id"]==line["item_id"]
                  for e in claim.get("status_events",[]) if e["status"]=="partner_refusal" and e.get("note")]
        if not (present("DISPUTE-PARTNER-GROUNDED") or present("DISPUTE-PARTNER-CONTRADICTS")):
            return absent()
        if not refusals:
            return step("clarify_dispute","Собрать хронологию и основание отказа партнёра",
                        status="clarification_required",
                        missing=["дата, формулировка и основание отказа продавца"])
        if len(refusals)!=1 or refusals[0]["note"]!="return_window_expired":
            return clarify("проверенное основание отказа и применимая редакция правил")
        refusal_at=refusals[0]["occurred_at"]
        days = (policy.parse_day(refusal_at)-policy.parse_day(line["delivered_at"])).days
        if days<0 or refusal_at>at:
            return clarify("даты отказа и получения товара")
        window = policy.return_window_days(profile,facts,at,line["seller"]["return_days"],catalog)
        timeline=["Получение "+line["delivered_at"],"Отказ по сроку "+refusal_at,
                  f"Между получением и отказом {days} кал. дн., окно площадки {window} кал. дн."]
        if days > window:
            return step("explain_partner_refusal","Разъяснить основание отказа по сроку",
                        "DISPUTE-PARTNER-GROUNDED","RETURN-STANDARD",notes=timeline)
        return step("escalate_dispute","Передать спор с хронологией отказа",
                    "DISPUTE-PARTNER-CONTRADICTS","RETURN-PARTNER-POLICY",
                    status="escalation",owner="Служба споров",notes=timeline)
    return clarify("действие по позиции")
