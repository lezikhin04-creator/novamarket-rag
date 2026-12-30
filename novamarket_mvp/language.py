"""Russian request segmentation. Preserve original offsets, identifiers and negation."""
import re
from .safety import prohibited,information
from dataclasses import dataclass


@dataclass(frozen=True)
class Part:
    start:int
    end:int
    original:str
    query:str
    intent:str
    blocked:tuple[str,...]


def norm(text):
    return " ".join(text.casefold().replace("ё","е").split())


def expand(text):
    q=norm(text)
    terms=[]
    for pattern,words in (
        (r"пвз","пункт выдачи"),
        (r"бал+ы|бал+ов|копилк|очк(?:и|ов|ами)|бонус","бонусные баллы"),
        (r"разверн|перехват|разворачи","остановка отправления"),
        (r"сдать|сдаю|сдаче|приму[т]? обратно","возврат"),
        (r"пуш|смс|оповещени","уведомление"),
        (r"удержани|заблокир|замороз|холд","резервирование"),
        (r"брак|изъян","дефект"),
        (r"трек.*(?:заст|зам|вис)","нет движения отправления"),
        (r"купон|промакод","промокод"),
        (r"возрат|вазврат","возврат"),
        (r"отмени[тьт]+|аннулир","отмена"),
        (r"сторонн.*(?:магазин|продав)|другого магазин","продавец партнёр"),
    ):
        if re.search(pattern,q):
            terms.append(words)
    return " ".join([q,*terms])


NEG=re.compile(r"\bне\s+(?:(?:хочу|надо|нужно|нужна?|собираюсь|планирую|прошу|следует|буду|стоит|хотел[аи]? бы|хотим|просил[аи]?)\s+)?"
               r"(?:(?:оформ\w*|дела\w*|запуска\w*|провод\w*|запрашива\w*)\s+)?"
               r"(?P<verb>отмен\w*|аннулир\w*|останавл\w*|останов\w*|возвращ\w*|возврат\w*|верн\w*|сдава\w*|сдать|трога\w*|меня\w*)")
SPLIT=re.compile(r"[!?;]+[ \t]*|[.](?=\s|$)|\n+|,\s*(?=(?:[^,.;!?]{1,65}\bне трога|а |но |только |мне |просто |скажи|прошу |отмен|верн|остальн|как |где |что |сколько ))",re.I)


def intent(q):
    if re.search(r"статус\w*\s+(?:у\s+)?(?:об[ео]|все|кажд|позици|товар)",q) and not re.search(r"возврат|платеж|претенз|жалоб",q):
        return "status"
    if re.search(r"состав|что (?:я |мы )?(?:купил|покупал|куплено|заказал|входит|вошло)|что (?:у меня )?в (?:моем )?заказе|перечисл\w* (?:все )?(?:товар|позици)|(?:какие|все|список|перечень|напомн\w*).{0,22}(?:товар|вещ|позиц)",q):
        return "list"
    if re.search(r"балл|бонус|очк|копилк",q) and re.search(r"списа|потрати|расход|ушло|снял|внес|оплатил",q) and not re.search(r"возврат|верн|возвращ",q):
        return "bonus"
    if re.search(r"статус|отслед|на како.м? этап|на какой стади|что (?:там|сейчас) с|как там|где (?:он|она|товар|заказ|наход|мо[яйе]|посыл|сейчас)|где же",q) and not re.search(r"возврат|платеж|претенз|жалоб",q):
        return "status"
    if re.search(r"отмен|аннулир|разверн|перехват|останов|уберите|пока не повезли",q):
        return "cancel"
    if re.search(r"возвращ|верн|возврат|сдать|сдаю|сдаче|не подош|примете обратно",q):
        return "return"
    return "other"


def parse(text):
    result=[]
    start=0
    for boundary in [*SPLIT.finditer(text),None]:
        end=boundary.start() if boundary else len(text)
        raw=text[start:end]
        left=start+len(raw)-len(raw.lstrip())
        right=start+len(raw.rstrip())
        start=boundary.end() if boundary else end
        if left>=right:
            continue
        src=text[left:right]
        q=norm(src)
        blocked=[]
        for m in NEG.finditer(q):
            v=m["verb"]
            if v.startswith(("трог","меня")):
                blocked.extend(("cancel","return"))
            else:
                blocked.append("cancel" if v.startswith(("отмен","аннулир","остан")) else "return")
        blocked.extend(sorted(prohibited(q)))
        clean=NEG.sub("",q)
        goal=intent(clean)
        if blocked and goal not in ("status","list","bonus"):
            goal=information(clean)
        if not blocked and goal=="other":
            goal=information(clean)
        if not blocked and information(clean)=="refund_status":
            goal="refund_status"
        result.append(Part(left,right,src,expand(clean),goal,tuple(dict.fromkeys(blocked))))
    return result
