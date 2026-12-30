"""Local API shared by the UI and CLI."""
import re
import sqlite3
from dataclasses import asdict
from time import perf_counter
from .client import Ollama, LabError
from .contract import Request,Step
from . import engine, order_actions as actions
from .snapshot import verify
from .language import parse,norm
from .safety import positions
from .router import route
from .answer import build
from .questions import split
from .evidence import verify_order,verify_guide

presets=actions.presets
normalize=actions.normalize

STATES={"packing":"на сборке","created":"создана","in_transit":"в пути",
        "delivered":"получена","cancelled":"отменена","returned":"возвращена"}


def order_shell(req,profile,info,steps,card):
    touched={s["item_id"] for s in steps}
    for i,s in enumerate(steps,1):
        s["number"]=i
    other=[dict(item_id=t["item_id"],product=t["product_name"],status=t["status"])
           for t in card["items"] if t["item_id"] not in touched]
    return dict(status="ok",kind="order",profile=profile,version=info["version"],context=asdict(req),
                steps=steps,other=other,mode="deterministic",explanation="")


def ask_for(detail):
    return asdict(Step(1,None,"Заказ",{},state="clarify",title="Уточнить затронутую позицию заказа",
                       detail=detail,phrase=detail))


def fact(intent,item,items):
    if intent=="list":
        message="Состав заказа — "+", ".join(f"{it['product_name']} × {it['quantity']}" for it in items)+"."
        return asdict(Step(1,None,"Заказ",{},state="confirmed",title="Состав заказа",
                     detail=message,owner="Оператор поддержки",phrase=message))
    fields=engine._base_facts(item)
    if intent=="refund_status":
        records=item.get("refunds",[])
        title="Статус возврата"
        state_map={"initiated":"начат","expected":"ожидается","done":"выполнен"}
        message=("Возврат по позиции — "+", ".join(state_map.get(r["status"],"требует проверки") for r in records)+"."
                 if records else "На дату проверки нет зарегистрированного возврата по позиции.")
    elif intent=="bonus":
        b=item.get("breakdown")
        if not b or not b["confirmed"] or b["paid_kop"]+100*b["bonus_points"]+b["discount_kop"]!=b["price_kop"]:
            return ask_for("Нужна сверка сохранённой разбивки оплаты.")
        message=f'По сохранённой разбивке списано баллов — {b["bonus_points"]}.'
        title="Оплата баллами"
    else:
        message="Статус позиции на дату запроса — "+STATES.get(item["status"],"требует проверки")+"."
        title="Статус позиции"
    return asdict(Step(1,item["item_id"],item["product_name"],actions.pick(fields,"seller_name delivery_executor status shipment_status"),
                state="confirmed",title=title,owner="Оператор поддержки",detail=message,
                phrase=item["product_name"]+" — "+message))


def order(api,p,db,req,profile,info,card,llm):
    items=card["items"]
    parts=parse(req.question)
    forbidden={verb for part in parts for verb in part.blocked}
    guarded_items=[it for part in parts if part.blocked for it in engine.matched_items(part.original,items)]
    tasks=[part for part in parts if part.intent!="other"]
    # A prohibited operation is never sent back to the legacy keyword matcher.
    if not tasks or any(t.intent in forbidden and not (
            guarded_items and engine.matched_items(t.original,items) and
            all(it not in guarded_items for it in engine.matched_items(t.original,items))) for t in tasks):
        if forbidden:
            return order_shell(req,profile,info,[ask_for("Изменений не запрашиваем. Какие сведения нужны?")],card)
        return actions.run(api,"order",profile,req,llm)
    steps=[]
    focus=[]
    processed=set()
    for part in parts:
        positional=positions(part.query,items)
        target=positional or engine.matched_items(part.original,items)
        if re.search(r"\b(?:перв|втор|трет)\w*\s+(?:позици|товар|строк|вещ)",part.query) and not positional:
            steps.append(ask_for("Уточните номер позиции, такой строки в заказе нет."))
            continue
        if target:
            focus=target
        if part.intent=="other":
            continue
        if part.intent=="list":
            steps.append(fact("list",None,items))
            continue
        factual=part.intent in ("bonus","status","refund_status")
        both=bool(re.search(r"\b(?:оба|обе|обоих|обеих|обоим|обеим|обоими|обеими)\b",part.query))
        all_items=bool(re.search(r"\b(?:все|весь|всех|всем)\b",part.query))
        multi=bool(re.search(r"\b(?:обе|оба|все|весь)\b",part.query))
        if factual:
            multi=both or all_items or bool(positional)
            if part.intent=="status" and re.search(r"\b(?:где|статус)\s+(?:мой |моего )?заказ(?:а)?\b",part.query):
                multi=not target
        except_part=re.search(r"\bкроме\s+(.+)",part.query)
        if except_part:
            excluded=engine.matched_items(except_part[1],items)
            target=[it for it in items if it not in excluded] if excluded else []
        elif both and factual:
            if not target and not re.search(r"\b(?:ord-\d+-i\d+|p-\d+|demo-)",part.query):
                target=focus if len(focus)==2 else items
            if len(target)!=2:
                target=[]
        elif multi and not target and not re.search(r"\b(?:ord-\d+-i\d+|p-\d+|demo-)",part.query):
            target=items
        elif not target and not re.search(r"\b(?:ord-|p-\d|demo-)",part.query):
            target=focus or (items if len(items)==1 else [])
        if not target or (len(target)>1 and not multi and not all(
                norm(it["product_name"]) in part.query or it["item_id"].lower() in part.query for it in target)):
            steps.append(ask_for("Уточните название или артикул нужной позиции."))
            continue
        for it in target:
            if (part.intent,it["item_id"]) in processed:
                continue
            processed.add((part.intent,it["item_id"]))
            if factual:
                steps.append(fact(part.intent,it,items))
                continue
            if not positional and not forbidden and len(parts)==1 and len(target)==1 and not multi and not re.search("сдаю|разверн|перехват",part.query):
                return actions.run(api,"order",profile,req,llm)
            verb="Отменить" if part.intent=="cancel" else "Вернуть"
            text=verb+" "+it["item_id"]
            if part.intent=="return":
                if len(target)>1 or forbidden:
                    steps.append(ask_for("Уточните количество и причину возврата для каждой позиции."))
                    continue
                text="Вернуть "+it["item_id"]+" "+part.original
            prepared=Request(req.customer_id,req.order_id,req.as_of,text)
            sub=actions.run(api,"order",profile,prepared,False)
            if sub.get("status")!="ok":
                return sub
            if any(t.get("item_id") not in (None,it["item_id"]) for t in sub["steps"]):
                raise LabError("Позиция изменилась")
            steps.extend(sub["steps"])
    if forbidden and any((not guarded_items or s.get("item_id") in {g["item_id"] for g in guarded_items}) and ((s["money"] and "return" in forbidden) or
            ("cancel" in forbidden and re.search("отмен|останов",s["title"].lower())) or
            ("return" in forbidden and "возврат" in s["title"].lower() and not s["title"].startswith("Статус"))) for s in steps):
        steps=[ask_for("Уточните, какие сведения показать без изменения заказа.")]
    return order_shell(req,profile,info,steps,card)


def run(api,kind,profile,req,llm):
    p,db,info=verify(profile)
    if kind=="order":
        foreign=re.findall(r"\b(?:ORD-\d+|DEMO-[A-Z]|C-\d+)\b",req.question.upper())
        if any(k not in (req.order_id,req.customer_id) for k in foreign):
            return {"status":"denied"}
        card=engine.read_card(db,req.customer_id,req.order_id,req.as_of)
        if card["status"]!="ok":
            return {"status":"denied"}
        result=order(api,p,db,req,profile,info,card,llm)
        verify_order(result,card,req.question)
    else:
        kind,result=route(req.question,db,req.as_of)
        if kind=="order_required":
            return {"status":"order_required"}
        if len(split(req.question))>1:
            result=build(api,p,db,info,req.question,req.as_of,llm)
        elif kind=="unsupported":
            result=dict(status="ok",kind="guide",outcome="unsupported",profile=profile,
                  version=info["version"],context=asdict(req),mode="deterministic",steps=[],
                  message="Запрос выходит за пределы доступных правил или подсчётов.")
        elif kind=="guide":
            result=build(api,p,db,info,req.question,req.as_of,llm)
    if result.get('kind')=='guide':
        verify_guide(p,req.as_of,result['steps'])
    verify(profile)
    return result


def analyse(payload):
    try:
        args=normalize(payload)
    except (ValueError,TypeError,OverflowError):
        return {"status":"invalid"}
    if not actions.BUSY.acquire(timeout=3):
        return {"status":"error","code":"busy"}
    start=perf_counter()
    try:
        with Ollama() as api:
            result=run(api,*args)
        if result.get("status")=="ok":
            result["search_mode"]=api.mode
            result["elapsed"]=round(perf_counter()-start,2)
        return result
    except (LabError,sqlite3.Error,KeyError,ValueError,IndexError,TypeError,OSError,ArithmeticError,AttributeError):
        return {"status":"error","code":"verification"}
    finally:
        actions.BUSY.release()
