"""Routing decisions and read-only aggregates."""
import re
from .language import norm
from .counts import count_question

OFF_TOPIC=r"основал|основател|зарплат|ваканси|устроиться|собеседован|парковк|головно[йм] офис|бухгалтерск\w* систем|офис|рецепт|корпоратив|в мир[еа]|чемпионат|на лун|погод|пароль"
STAT=r"сколько|число|количеств|посчита|средн\w+ чек|сумм\w+ всех|доля|процент"
ENTITY=r"покупателей|клиентов|заказов|товарных позиций|позиций|возвратов|списанных баллов"
FILTER=r"за (?:этот|прошл|последн)|январ|феврал|март|апрел|за май|за ма[яй]|июн|июл|август|сентябр|октябр|ноябр|декабр|регион|уровн|gold|silver|оплатили|отменено|отменили|средн\w+ чек|сумм\w+ всех|вчера|сегодня|партнер|за год"
TOTALS={
    "заказов":"Сколько заказов?",
    "покупателей":"Сколько клиентов?",
    "клиентов":"Сколько клиентов?",
    "позиций":"Сколько позиций в заказах?",
}


def route(text,db,at):
    q=norm(text)
    if re.search(r"\b(ord-\d+|c-\d+|demo-[a-z])\b|где (?:сейчас )?(?:мой|моя|мои) (?:заказ|посылк|товар)|статус моего заказа",q):
        return "order_required",None
    if re.search(OFF_TOPIC,q):
        return "unsupported",None
    if re.search(r"бесплатн\w* доставк|сколько стоит доставк|стоимость доставк|час\w* работ\w* магазин|рассрочк|настроить (?:bluetooth|блютуз)",q):
        return "unsupported",None
    if not re.search(STAT,q) or not re.search(ENTITY+r"|средн\w+ чек",q):
        return "guide",None
    if re.search(FILTER,q):
        return "unsupported",None
    # Parse the whole count request. Never strip unrecognized filters.
    q=re.sub(r"\bна "+re.escape(at[:10])+r"\b","",q)
    q=re.sub(r"[.,!?]"," ",q)
    q=re.sub(r"\b(подскажи(?:те)?|назови(?:те)?|скажи(?:те)?|можешь|посчита(?:ть|й|йте)|покажи(?:те)?|общее|сколько|всего|число|количество|в базе|у нас|зарегистрировано|числится|в novamarket|novamarket|в компании|в системе|какое|товарных|в заказах|пожалуйста)\b"," ",q)
    entity=" ".join(q.split())
    if entity in TOTALS:
        return "count",count_question(TOTALS[entity],db,at)
    return "unsupported",None
