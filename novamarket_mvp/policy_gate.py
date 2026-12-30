"""Clarifications, calibrated rejection and scopes for free-form answers."""
from .language import norm
from .scope import extract
from .signals import cues
import re


def broad_request(text):
    """Ask for the fact that separates workflows instead of selecting a random edition."""
    from .spelling import query
    q = query(text).strip(" .!?")
    if re.fullmatch(r"(?:как |можно ли |я хочу |хочу |помогите )?(?:мне )?отменить (?:мой )?(?:заказ|покупку|товар)", q):
        return "handover", "Заказ ещё собирают, уже передали перевозчику или покупатель его получил?"
    if re.fullmatch(r"(?:как |можно ли |я хочу |хочу |помогите )?(?:мне )?(?:вернуть|сдать)(?: обратно)? (?:товар|заказ|покупку|деньги)", q):
        return "reason", "У товара есть дефект или покупатель возвращает исправную вещь?"
    if re.fullmatch(r"(?:какие (?:у вас )?)?(?:условия |срок )?гаранти[яи]", q):
        return "seller_type", "Покупку продал сам NovaMarket или магазин-партнёр?"
    if re.fullmatch(r"(?:что (?:делать )?с |как (?:использовать|применить) )?промокод(?:ом)?",q):
        return "promotion", "Промокод не принимается, закончился или вы хотите совместить скидку с бонусами?"
    return None

def clarification(q,key,d):
    text=norm(q)
    fields=extract(q)
    if key=="PROMO-PARTIAL-RETURN-SAVED" and not re.search(r"пересч|перерасч|не оговор|не требу|нет услов|без услов|сохраненн",text):
        return "promo_terms","Требуют ли условия акции пересчёта при частичном возврате?"
    if key.startswith("BONUS-") and "loyalty" in d.missing and re.search(
            r"лимит|потолок|максим|сколько|уровн|разрешен",text):
        return "loyalty","Уточните уровень программы лояльности, от него зависит лимит баллов."
    if key=="WARRANTY-OWN" and "category" not in fields and "seller_type" in fields:
        return "category","К какой категории относится товар?"
    if key.startswith("WARRANTY-") and "seller_type" not in fields and re.search(
            r"кто|куда|где|чей",text) and not re.search("подтверж|окончан|истек|прошел",text):
        return "seller_type","Кто продал товар — NovaMarket или партнёр? От этого зависит адресат обращения."
    if key=="RETURN-STANDARD" and re.search("последн|до какого|когда еще|до как|какого числ",text):
        return "receipt","Когда покупатель получил товар? Дата нужна, чтобы определить последний день возврата."
    if key=="RETURN-PARTNER-POLICY" and "seller_id" in d.missing and re.search(r"когда|срок|сколько",text):
        return "seller_id","Уточните продавца, чтобы выбрать применимое окно возврата."
    if len(fields.get("loyalty",()))>1:
        return "loyalty","Какой уровень действовал на момент покупки?"
    if len(fields.get("region",()))>1:
        return "region","Уточните регион доставки."
    return None


def sufficient(text,key,trace,decision,threshold=.56):
    q=norm(text)
    title=norm(decision.docs[0]["title"])
    if key in cues(q) or title in q or key.lower() in q:
        return True
    dense=trace["values"]["dense"].get(key,0.)
    lex=trace["values"]["words"].get(key,0.)
    if (dense>=threshold and lex>=2.0) or dense>=.70 or lex>=20 and dense>=.48:
        return True
    # A corroborated pair of independent channels can rescue a short paraphrase.
    channels=trace["channels"]
    best_semantic=key in channels["dense"][:3] or key in channels["expanded"][:3]
    best_lexical=key in channels["words"][:3] or key in channels["lex"][:3]
    if best_semantic and best_lexical and dense>=.51 and lex>=4:
        return True
    return not channels["dense"] and lex>=22 and key in channels["words"][:1]
