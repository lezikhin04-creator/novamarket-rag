"""Three-valued applicability for free text. Never infer a missing selector from similarity."""
from dataclasses import dataclass
import re
from .language import norm
from . import engine,applicability

FIELDS={
 "region":{"RU-MOW":"москв","RU-SPE":"петербург|питер|спб","RU-SVE":"свердлов|екатеринбург",
           "RU-TA":"татарстан|казан","RU-NSO":"новосибирск","RU-KDA":"краснодар"},
 "loyalty":{"base":r"\b(?:базов|base\b)","silver":r"серебр|\bsilver\b","gold":r"золот|\bgold\b"},
 "seller_type":{"own":r"сам[ао]?\s+(?:магазин\s+)?novamarket|собственн|продавец\W+(?:это\W+)?novamarket|\bown\b|напрямую у novamarket",
               "partner":r"партнер|сторонн|друг\w+ магазин|внешн\w+ продав|чужой магазин|\bpartner\b"},
 "category":{cat:r"\b(?:"+"|".join(map(re.escape,words))+")" for cat,words in engine.CATEGORY_SYNONYMS.items()},
}
FIELDS["category"]["audio"]+=r"|\bаудио|\bгарнитур"
FIELDS["category"]["smartwatch"]+=r"|\bумн\w* час"
FIELDS["category"]["home"]+=r"|\bбытов"
FIELDS["category"]["storage"]+=r"|\bнакопител"

CHANNELS = {"card":r"\bкарт(?:а|е|ы|ой|у)\b", "sbp":r"\bсбп\b|быстрых платежей",
            "credit":r"\bкредит\w*", "wallet":r"\bкошел[еь]\w*", "bonus":r"\b(?:бонус|балл)\w*"}


def extract(text):
    q=norm(text)
    q=re.sub(r'(бонусн\w*|накопительн\w*) программ\w*|программ\w* лояльности','',q)
    q=re.sub(r'везет сама? novamarket','доставка novamarket',q)
    selectors={}
    for name,mapping in FIELDS.items():
        found={key for key,pattern in mapping.items() if re.search(pattern,q)}
        if name=="category" and "audio" in found and "аудиотехник" in q and "бытов" not in q:
            found.discard("home")
        if found:
            selectors[name]=found
    ids=set(re.findall(r"\bS-PTR-\d{3}\b",text.upper()))
    if ids:
        selectors["seller_id"]=ids
    methods={key for key,pattern in CHANNELS.items() if re.search(pattern,q)}
    if methods:
        selectors["operation_channel"]=methods
    return selectors


def payment_matches(entry,filters):
    if entry["rule_key"]!="PAY-HOLD" or "operation_channel" not in filters:
        return True
    # This corpus records the channel in the condition rather than the scope map.
    channel=re.match(r"Операция ([a-z]+)\b",entry["condition"])
    return bool(channel and channel[1] in filters["operation_channel"])


def permits(scope,filters):
    for name,values in filters.items():
        if name=="seller_id":
            if scope.get("seller_ids") and not values.intersection(scope["seller_ids"]):
                return False
        elif scope.get(name,"any")!="any" and scope[name] not in values:
            return False
    return True


@dataclass
class Decision:
    docs:list
    missing:list
    conflict:bool


def select(documents,filters,at,event=None):
    valid=[d for d in documents if payment_matches(d,filters) and permits(d["scope"],filters) and
           applicability._active_for_date(d,event or {},at)]
    if not valid:
        return Decision([],[],False)
    # Compare priority only among variants for the same facts.
    top={}
    for d in valid:
        key=str(sorted(d["scope"].items()))
        top[key]=max(top.get(key,-1),int(d["priority"]))
    valid=[d for d in valid if int(d["priority"])==top[str(sorted(d["scope"].items()))]]
    unknown=[]
    for f in FIELDS:
        values={d["scope"].get(f,"any") for d in valid}-{"any"}
        if len(values)>1 and len(filters.get(f,()))!=1:
            unknown.append(f)
    if len({tuple(d["scope"].get("seller_ids",[])) for d in valid})>1:
        unknown.append("seller_id")
    conflict=any(d.get("conflict_group") for d in valid)
    return Decision(valid,unknown,conflict)
