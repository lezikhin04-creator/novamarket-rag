"""Shared local adapter for CLI and UI. Never expose the engine response verbatim."""
from dataclasses import asdict
from datetime import datetime,timezone
import re
import sqlite3
from threading import Lock
from time import perf_counter

from .client import LabError, Ollama
from .contract import Request, Step, rows, pick, utc
from .contract import checked
from .contract import deadlines
from . import engine, proof
from .snapshot import verify, document



BUSY=Lock()
EXAMPLES=[
    ("Остановка отправления", "C-00001","ORD-000001","Хочу отменить накопитель в пути. Кто отвечает за остановку?"),
    ("Возврат товара партнёра", "C-00002","ORD-000002","Хочу вернуть наушники. Сколько денег и баллов можно вернуть?"),
    ("Состав заказа", "C-00005","ORD-000005","Покажите состав заказа"),
    ("Статусы двух товаров", "C-00005","ORD-000005","Уточните статус обеих позиций. Ничего не отменяйте."),
    ("Доля бонусов", "C-00002","ORD-000002","Сколько баллов списано за наушники?"),
]
TOPICS=[
    "Можно ли совмещать промокод и бонусы?",
    "На карте деньги заморожены. Это уже списание?",
    "Как отменить заказ, если он уже у перевозчика?",
    "Кто отвечает за гарантию товара партнёра?",
    "Сколько дней есть на возврат товара надлежащего качества?",
    "Что делать, если деньги списали дважды?",
    "Как распределяются бонусы между товарами?",
    "Что делать при задержке доставки?",
    "Нужно ли заводить повторную претензию?",
]


def presets():
    return dict(topics=TOPICS,orders=[dict(label=label,customer_id=c,order_id=o,question=q,
                as_of="2026-07-01T12:00:00Z") for label,c,o,q in EXAMPLES])


def normalize(payload):
    if not isinstance(payload,dict):
        raise ValueError
    kind=payload.get("kind")
    profile=payload.get("profile","full")
    if kind not in ("guide","order") or profile!="full":
        raise ValueError
    llm=payload.get("generate",False)
    if type(llm)!=bool:
        raise ValueError
    values=dict(payload)
    if kind=="guide":
        values.update(order_id="-",customer_id="-")
        values.setdefault("as_of",datetime.now(timezone.utc).isoformat(timespec="seconds"))
    req=Request.parse(values)
    moment=datetime.fromisoformat(req.as_of.replace("Z","+00:00"))
    req=Request(req.customer_id.upper(),req.order_id.upper(),
                moment.isoformat(timespec="seconds").replace("+00:00","Z"),req.question)
    return kind,profile,req,llm


def formatted(kop):
    return f"{kop//100:,}".replace(","," ")+(f",{kop%100:02d}" if kop%100 else "")+" ₽"


def order_response(raw,profile,req,info,card):
    if raw.get("reason")=="ownership_or_not_found":
        return {"status":"denied"}
    if (raw.get("status")=="error" or raw.get("retrieval_status")!="ok"
        or raw.get("retrieval_version")!=info["version"] or Request.parse(raw)!=req):
        return {"status":"error","code":"verification"}
    items={it["item_id"]:it for it in card["items"]}
    steps=[]
    for n,row in enumerate(rows(raw),1):
        key=row.get("item_id")
        item=items.get(key)
        if key and not item:
            raise LabError("Позиция не принадлежит заказу")
        facts=engine._base_facts(item) if item else {}
        product=item["product_name"] if item else "Заказ"
        s=Step(n,key,product,pick(facts,"seller_name delivery_executor status shipment_status"))
        action=row.get("action","")
        state=row.get("status",raw["status"])
        s.owner=row.get("responsible","")
        s.title=row.get("action_title") or "Проверить основание"
        s.notes=list(row.get("notes") or [])
        grounds=row.get("grounds") or []
        if action=="escalate_rule_conflict":
            grounds=[g for group in row["conflicts"] for g in group["grounds"]]
        s.grounds=[document(profile,card,g) for g in grounds]
        s.deadlines=deadlines(row,{g["source_id"] for g in s.grounds})
        calc=row.get("calculation") or {}
        if action=="escalate_rule_conflict":
            s.state="conflict"
            s.notes.extend(row.get("applicability_warnings") or [])
            s.detail="Передайте противоречащие пункты специалисту. До проверки не обещайте результат."
        elif state=="clarification_required" or row.get("missing"):
            s.state="clarify"
            s.detail="Нужно уточнить — "+", ".join(row.get("missing") or ["позицию и действие"])
        elif state=="no_rule" or row.get("missing_rules"):
            s.state="gap"
            s.detail="Недостаточно оснований. Требуется ручная проверка."
        elif state=="escalation":
            s.state="escalate"
        elif (state=="answered" and s.owner and (s.grounds or row.get("transaction_evidence"))
              and not any(g["review_only"] for g in s.grounds)):
            s.state="confirmed"
            if action=="accept_return":
                saved=item.get("breakdown") or {}
                if saved.get("confirmed") and not item.get("refunds"):
                    s.money=checked(calc,dict(remaining=item["quantity"],charged_kop=saved["paid_kop"],
                        money_limit=saved["paid_kop"],bonus_limit=saved["bonus_points"]))
                if not s.money:
                    s.state="clarify"
                    s.title="Сверить остаток и оплату"
                    s.notes=[]
                    s.detail="Не подтверждено количество оставшихся единиц. До сверки сумму не называйте."
                elif facts.get("seller_type")=="partner":
                    s.title="Согласовать возврат с партнёром"
            elif action in ("confirm_bonus_allocation","report_zero_bonus"):
                s.detail=f'По сохранённой разбивке списано баллов — {calc["bonus_points"]}.'
            elif action in ("already_refunded","inform_refund_done"):
                s.history="Уже перечислено "+formatted(calc["money_kop"])+". Повторная выплата не требуется."
            elif action in ("inform_refund_pending","inform_return_in_progress"):
                s.history="В обработке. Зачисление не подтверждено."
            elif action=="confirm_order_ownership":
                s.detail="Принадлежность подтверждена. Состав заказа — "+", ".join(
                    f'{v["product_name"]} × {v["quantity"]}' for v in items.values())+"."
            elif "charged_kop" in calc:
                s.detail="Списано по заказу — "+formatted(calc["charged_kop"])+"."
        if s.state=="review":
            s.title="Проверить данные вручную"
            s.notes=[]
        if s.state!="confirmed":
            s.phrase=f"{product} — требуется дополнительная проверка."
            if action in ("clarify_request","clarify_item") and not item:
                s.phrase="Уточните, пожалуйста, название товара и что нужно с ним сделать."
        elif s.money:
            s.phrase=(f'{product} — при одобрении возврата за {s.money["requested_quantity"]} шт. '
                      f'можно вернуть {formatted(s.money["refund_money_kop"])} и '
                      f'отдельно баллы — {s.money["refund_bonus_points"]}.')
        elif action=="request_stop_shipment":
            s.phrase=f"{product} — можно запросить остановку отправления. Её должен подтвердить перевозчик."
        else:
            s.phrase=f"{product} — "+(s.history or s.detail or "следующий шаг уточнит специалист поддержки.")
        steps.append(asdict(s))
    touched={s["item_id"] for s in steps}
    other=[dict(item_id=k,product=v["product_name"],status=v["status"]) for k,v in items.items() if k not in touched]
    explanation=""
    if (raw.get("mode")=="full" and all(s["state"]=="confirmed" for s in steps)
        and raw["explanation"] in proof.summaries(raw)):
        explanation=raw["explanation"]
    return dict(status="ok",kind="order",profile=profile,version=info["version"],
                context=asdict(req),steps=steps,other=other,mode=raw["mode"],explanation=explanation)


def with_context(req, card):
    """Resolve only unambiguous generic references, never a different product or ID."""
    text=req.question
    if len(card["items"])==1 and re.fullmatch(
        r"(?:я |могу ли я |можно ли |хочу |как |нужно )*(?:вернуть|отменить|остановить)"
        r"(?: этот| мой)? (?:заказ|товар|позицию|доставку)(?: в пути)?[.? !]*", text,re.I):
        text=text.rstrip(".?! ")+" "+card["items"][0]["item_id"]
    parts=engine.split_clauses(text)
    if len(parts)==2 and re.fullmatch(
            r"(?:кто отвечает за остановку|сколько (?:денег и баллов|баллов и денег|денег) можно вернуть)[?!. ]*",
            parts[1], re.I):
        a=engine.detect_actions(parts[0])
        if a and a==engine.detect_actions(parts[1]) and len(engine.matched_items(parts[0],card["items"]))==1:
            text=parts[0]
    return Request(req.customer_id,req.order_id,req.as_of,text)


def run(api,kind,profile,req,llm):
    p,db,info=verify(profile)
    if kind!="order":
        raise ValueError
    card=engine.read_card(db,req.customer_id,req.order_id,req.as_of)
    if card["status"]!="ok":
        return {"status":"denied"}
    foreign=re.findall(r"\b(?:ORD-\d+|DEMO-[A-Z]|C-\d+)\b",req.question.upper())
    if any(k not in (req.order_id,req.customer_id) for k in foreign):
        return {"status":"denied"}
    prepared=with_context(req,card)
    raw=engine.ask(api,p,db,**asdict(prepared),use_llm=llm)
    result=order_response(raw,profile,prepared,info,card)
    if result["status"]=="ok":
        result["context"]=asdict(req)
        if prepared!=req:
            result["interpreted"]=prepared.question
    verify(profile)
    return result
