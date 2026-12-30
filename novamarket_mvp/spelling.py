"""One-edit corrections for domain terms only, never for IDs, facts, scopes or negations."""
import re
from collections import defaultdict
from functools import lru_cache
from .language import norm

VOCABULARY = """
отмена отменить отменять отменили отменяется отменяется отправка отправление перевозчик
передача отгрузка доставка доставки доставку доставили курьер курьера просрочка задержка
получение получение получено опоздание посылка посылки перевозчика упаковка
гарантия гарантии гарантию гарантийный ремонт диагностика неисправный дефект неисправность
возврат возврата вернуть вернули возвращать возвращается частичный частично заказ заказа
списали списание списания списаний заблокирована заморожена резервирование операция операции
уведомление уведомления оплата оплату платёж платежа платежи зачисление выписка
претензия претензии претензию заявление жалоба жалобы обращение обращения материалы
бонус бонусы бонусами бонусов бонусная бонусной баллы баллов баллами распределение распределить
распределяются округление округления округлении перераспределить лимит лимита
скидка скидки скидку скидкой промокод промокода промокодом промокоды акция акции акцию
совместить совмещать просрочен истечении пересчёт сумма остаток отказ отказал спор
товар товара товары покупатель покупателя покупка покупки заказов позиция позиции
""".split()
WORDS = frozenset(map(norm, VOCABULARY))
TOKEN = re.compile(r"(?<![\w-])[а-я]{5,22}(?![\w-])")


def deletions(word):
    return {word[:i]+word[i+1:] for i in range(len(word))}


@lru_cache(maxsize=1)
def index():
    table = defaultdict(set)
    for word in WORDS:
        for short in deletions(word):
            table[short].add(word)
    return table


def one_edit(a,b):
    if len(a)!=len(b):
        short,long=sorted((a,b),key=len)
        return short in deletions(long)
    diff=[n for n,(x,y) in enumerate(zip(a,b)) if x!=y]
    return len(diff)==1 or (len(diff)==2 and diff[1]==diff[0]+1 and
                             a[diff[0]]==b[diff[1]] and a[diff[1]]==b[diff[0]])


@lru_cache(maxsize=4096)
def correct(word):
    if word in WORDS:
        return word
    shorter=deletions(word)
    candidates=set(index().get(word,())) | (shorter & WORDS)
    for token in shorter:
        candidates.update(index().get(token,()))
    candidates={w for w in candidates if one_edit(word,w)}
    if len(candidates)==1:
        return candidates.pop()
    return word


def query(text):
    return TOKEN.sub(lambda m:correct(m[0]),norm(text))
