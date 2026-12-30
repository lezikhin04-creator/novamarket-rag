"""Local server, health check and one-shot queries for the portfolio build."""
import argparse
import json
import os
import sqlite3
import sys

from . import __version__
from .client import LabError, Ollama, CHAT, EMBED
from .gateway import analyse
from .order_actions import formatted
from .snapshot import verify


def doctor():
    _,db,info = verify(documents=True)
    conn = sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise LabError("SQLite не прошла проверку")
        for name in ("orders","customers","order_items","products","sellers"):
            if conn.execute(f"SELECT count(*) FROM {name}").fetchone()[0] != info["entities"][name]:
                raise LabError("Изменён состав учебной базы")
    finally:
        conn.close()
    with Ollama() as api:
        try:
            tags = api.tags()
        except LabError:
            tags = {}
    return dict(version=__version__, documents=len(info["docs"]), vectors=info["count"],
                **info["entities"], search="hybrid" if tags.get(EMBED,{}).get("digest")==info["digest"] else "lexical",
                qwen=CHAT in tags, python=sys.version.split()[0])


def main():
    parser=argparse.ArgumentParser(description="NovaMarket · помощник оператора")
    group=parser.add_mutually_exclusive_group()
    group.add_argument("--doctor", action="store_true", help="проверить данные и модели")
    group.add_argument("--ask", metavar="QUESTION", help="задать один вопрос в терминале")
    parser.add_argument("--lexical", action="store_true", help="только локальные правила и поиск по словам")
    parser.add_argument("--qwen", action="store_true", help="разрешить выбор проверенной формулировки в CLI")
    parser.add_argument("--customer")
    parser.add_argument("--order")
    parser.add_argument("--at",default="2026-07-01T12:00:00Z")
    parser.add_argument("--port",type=int,default=0)
    parser.add_argument("--open",action="store_true",help="открыть браузер")
    parser.add_argument("--json",action="store_true",help="полный ответ CLI с основаниями")
    args=parser.parse_args()
    if bool(args.order)!=bool(args.customer):
        parser.error("Укажите и --order, и --customer.")
    if args.lexical and args.qwen:
        parser.error("Для --qwen нужно разрешить обращение к локальной Ollama.")
    if args.lexical:
        os.environ["NOVAMARKET_LEXICAL"]="1"
    if args.doctor:
        print(json.dumps(doctor(),indent=2,ensure_ascii=False))
        return 0
    if args.ask is None:
        from .server import serve
        serve(args.port,args.open)
        return 0
    payload=dict(kind="order" if args.order else "guide",question=args.ask,as_of=args.at,
                 order_id=args.order,customer_id=args.customer,generate=args.qwen)
    result=analyse(payload)
    status=result["status"]
    if args.json:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    elif status!="ok":
        print({"denied":"Не удалось подтвердить доступ к заказу.",
               "invalid":"Проверьте поля запроса.",
               "order_required":"Укажите --customer и --order."}.get(status,"Не удалось проверить данные."))
    else:
        mode={"hybrid":"bge-m3 и BM25","lexical":"по словам","facts":"данные на дату запроса"}
        print("Режим поиска —",mode.get(result.get("search_mode"),"локальный"))
        if result.get("message"):
            print(result["message"])
        if "total" in result:
            print(result["entity"],result["total"])
        for fact in result.get("facts",[]):
            print(fact["entity"],fact["total"])
        for step in result.get("steps",[]):
            detail=step.get("summary") or step.get("detail")
            print(step["title"]+(" — "+detail if detail else ""))
            if step.get("money"):
                calc=step["money"]
                print("При одобрении возврата")
                print("Деньгами —",formatted(calc["refund_money_kop"]))
                print("Баллами —",f'{calc["refund_bonus_points"]:,}'.replace(","," "))
            if step.get("grounds"):
                if step.get("multiple") and step.get("conditional"):
                    print("Требуется выбор условий. Все варианты доступны через --json.")
                else:
                    source=step["grounds"][0]
                    a,b=source["start_line"],source["end_line"]
                    print(source["source_id"],"·",f"строка {a}" if a==b else f"строки {a}–{b}")
    return 0 if status=="ok" else 1


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (LabError, OSError, ValueError, sqlite3.Error) as exc:
        print("Ошибка запуска NovaMarket —",exc,file=sys.stderr)
        raise SystemExit(1)
