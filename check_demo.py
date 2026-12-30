"""Public smoke suite. The application receives only the question and a fixed date."""
import argparse
import json
import statistics
import time
from pathlib import Path

AT = "2026-07-01T12:00:00Z"
CASES = [
    ("Как распределяются бонусы между товарами?", "BONUS-PROPORTIONAL"),
    ("Копилку можно списать вместе с купоном?", "PROMO-BONUS-INCOMPATIBLE"),
    ("Могу отменить, если коробка уже у курьера?", "CANCEL-AFTER-HANDOVER"),
    ("Клиент просит возврат, но срок уже вышел.", "RETURN-LATE"),
    ("У меня на карте сумма заморожена, это уже оплата?", "PAY-HOLD"),
    ("С карты сняли два раза за один заказ", "PAY-DOUBLE-CHARGE"),
    ("Два пуша, но один идентификатор платежа. Оплата задвоена?", "PAY-DUPLICATE-NOTIFICATION"),
    ("Куда обращаться по гарантии, если продал партнёр?", "WARRANTY-PARTNER"),
    ("Что делать при задержке доставки?", "DELIVERY-OVERDUE"),
    ("Заявка ещё в работе, покупатель пишет снова", "CLAIM-OPEN-REPEAT"),
    ("Партнёр отказал, а в правилах написано противоположное", "DISPUTE-PARTNER-CONTRADICTS"),
    ("Две похожие позиции, какую из них имел в виду клиент?", "ID-AMBIGUOUS"),
    ("Часть покупки сдали. Останется ли скидка на остальные вещи?", "PROMO-PARTIAL-RETURN-SAVED"),
    ("Баллов больше лимита одной позиции, куда денется остаток?", "BONUS-CAP-REDISTRIBUTE"),
    ("Мне прислали неисправное устройство. Хочу сдать обратно.", "RETURN-DEFECT"),
    ("Продавец обещает починить, диагностики пока не было. Можно обещать ремонт?", "WARRANTY-CLAIM-ONLY"),
    ("Купон уже вчера закончился. Можно сегодня применить?", "PROMO-EXPIRED"),
    ("Товар из стоп-листа бонусной программы. Ему достанутся баллы?", "BONUS-EXCLUDED"),
    ("Заказ ещё собирают, передумал, как отменить?", "CANCEL-BEFORE-HANDOVER"),
    ("Покупатель хочет вернуть товар, но списание баллов по строкам не сохранилось", "BONUS-REFUND-NO-BREAKDOWN"),
    ("Можно совмещать прмокод и бонсы?", "PROMO-BONUS-INCOMPATIBLE"),
    ("Кто отвечает за гарнатию у партнёра?", "WARRANTY-PARTNER"),
    ("Срок возврта исправного товара?", "RETURN-STANDARD"),
    ("Как отмнеить заказ у перевозчика?", "CANCEL-AFTER-HANDOVER"),
    ("Два спсиания с карты за одну покупку", "PAY-DOUBLE-CHARGE"),
    ("Доствка опаздывает, куда писать?", "DELIVERY-OVERDUE"),
    ("Претенизя уже открыта. Создавать ещё одну?", "CLAIM-OPEN-REPEAT"),
    ("Сколько бонусов останется при округлнии?", "BONUS-ROUNDING"),
    ("Сколько заказов отменили в Москве в июне?", "-"),
    ("Сколько всего возвратов за год?", "-"),
    ("Какой прогноз погоды на завтра?", "-"),
    ("Как поменять пароль?", "-"),
    ("Как устроиться к вам на работу?", "-"),
    ("Как испечь пирог?", "-"),
    ("Как настроить bluetooth на наушниках?", "-"),
    ("За сколько дней начислят зарплату курьеру?", "-"),
]


def evaluate(analyse):
    results = []
    for i, (text, expected) in enumerate(CASES, 1):
        start = time.perf_counter()
        response = analyse(dict(kind="guide", question=text, as_of=AT, generate=False))
        steps = response.get("steps") or []
        got = steps[0].get("key") if steps else "-"
        ok = response["status"] == "ok" and expected == got
        if expected == "-":
            ok &= response.get("outcome") in ("unsupported","no_rule") and not steps
        else:
            ok &= bool(steps and steps[0].get("summary") and steps[0].get("grounds"))
        for step in steps:
            for g in step["grounds"]:
                assert "\n".join(g["lines"][g["start_line"]-1:g["end_line"]]).strip() == g["quote"]
                assert g["published_at"] <= AT[:10]
        results.append(dict(number=i,passed=bool(ok),topic=got,mode=response.get("search_mode"),
                            seconds=round(time.perf_counter()-start,3)))
        if not ok:
            print(i, got, "expected", expected,flush=True)
    print("Passed",sum(r["passed"] for r in results),"/",len(results),
          "median",statistics.median(r["seconds"] for r in results))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output",type=Path)
    args = parser.parse_args()
    from novamarket_mvp.gateway import analyse
    data = evaluate(analyse)
    if args.output:
        args.output.write_text(json.dumps(data,indent=2),encoding="utf8")
    raise SystemExit(int(any(not r["passed"] for r in data)))
