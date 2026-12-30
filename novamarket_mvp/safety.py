"""Explicit non-actions and negation covering a following or preceding action."""
import re

VERBS={"cancel":r"отмен\w*|аннулир\w*|останов\w*|останавлива\w*|отказ\w* от отправ\w*",
       "return":r"возврат\w*|верн\w*|возвращ\w*|сда(?:ть|ва\w*)"}
BEFORE=(r"(?:\bбез|\bникак\w*|\bвместо|\bкроме|\bисключая|"
        r"\bне (?:хочу|нужно|надо|планиру\w*|собира\w*|прошу|хотел\w*|жел\w*|просил\w*|стоит|соглас\w*)|"
        r"\bни в коем случае не|\bне (?:дела\w*|оформ\w*|провод\w*|начина\w*|запуска\w*))\s*"
        r"(?:,\s*чтобы\s*)?(?:\w+[\s,]+){0,4}")
AFTER=(r"(?:\s+\w+){0,6}\s+(?:мне )?(?:не (?:нуж\w*|дела\w*|провод\w*|оформ\w*|надо|прошу|запуска\w*|требу\w*|планиру\w*|хочу)|"
       r"запрещ\w*|исключ\w*|отмените заявку)\b")


def prohibited(q):
    # Keep independent positive requests on the other side of a conjunction.
    result=set()
    for clause in re.split(r"[,;]?\s+(?:а|но|зато|только|при этом|и)\s+",q):
        for key,pattern in VERBS.items():
            token=r"\b(?:"+pattern+r")\b"
            if re.search(BEFORE+token,clause) or re.search(token+AFTER,clause):
                result.add(key)
    return result


def information(q):
    if re.search(r"(?:статус|состояние|когда|где|проверить|проведен|узнать).{0,25}(?:возврат|вернутся)|возврат\w*.{0,14}(?:уже|проведен|прошел|на какой стадии|зачислен)",q):
        return "refund_status"
    if re.search(r"(?:расход|потрат\w*|ушло|было списано|списали|списано|сняли|сколько использ\w*)",q) and re.search(r"балл|бонус|очк|копилк",q):
        return "bonus"
    if re.search(r"статус|где (?:он|она|товар|накопител|моя|посыл|заказ|сейчас)|когда (?:его |мне )?(?:привез|достав)|состояни[иея]|отслед",q):
        return "status"
    return "other"


def positions(q,items):
    chosen=[]
    for i,ord_pat in enumerate((r"перв\w*",r"втор\w*",r"трет\w*"),1):
        if re.search(r"\b"+ord_pat+r"\s+(?:позици\w*|товар\w*|вещ\w*|строк\w*)",q):
            chosen.extend(it for it in items if it["item_id"].upper().endswith("-I"+str(i)))
    return chosen
