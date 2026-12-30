"""One search per independent request. Preserve scoped facts when splitting comparisons."""
import re
from .language import norm
from .signals import cues


def split(text):
    q=norm(text)
    quotes=re.findall("«([^»]+)»",text)
    if len(quotes)>1 and re.search(r"сравн|отлич|разниц|сначала|потом|линии|случа|ситуаци|тем",q):
        return quotes
    if re.search(r"отлич|сравн",q):
        text=re.sub(r"\s+и что (?:делать|предпринять) в каждом случае[?!.]*$","",text,flags=re.I)
    fragments=re.split(r"\.\s+(?:и\s+)?(?:еще|ещё|также|отдельно)\s+|\?\s*(?=[А-Яа-яЁё])|;\s+|(?:,\s*|\s+)(?:а\s+|и\s+)(?=(?:как|что|кто|когда|какие|чем|сколько|куда|можно ли)\b)",text,flags=re.I)
    result=[]
    for frag in fragments:
        part=frag.strip(" .,?!")
        if not part:
            continue
        if result and (re.match(r"^(?:и |а )?(?:как|что|кто|когда|какие|чем|сколько|куда|можно ли)\b",part,re.I)
                       and len(part.split())<=4 and not cues(part) and not re.search(r"сколько .*заказ|возврат|отмен|вернуть|закрыт|открыт|вез",part,re.I)):
            result[-1]+="? "+part
        else:
            result.append(part)
    # A question with a common predicate can require two opposing rules.
    if len(result)==1 and re.search(r"сравн|отлич|разниц|в каждом случае",q):
        matches=re.split(r"\s+и\s+",result[0],maxsplit=1,flags=re.I)
        if len(matches)==2 and all(cues(v) for v in matches):
            result=matches
    if len(result)==1:
        return [text]
    # Supply an omitted subject only for a comparison, never a customer or product ID.
    for i,part in enumerate(result):
        if i and re.search("претензи|жалоб",q) and re.search(r"закрыт|открыт",norm(part)):
            result[i]="Претензия. "+part
        if i and "трек" in q and "вез" in norm(part):
            result[i]="Доставка, трек не движется. "+part
    return result or [text]


def plan(text,search):
    parts=split(text)
    selected=[]
    gaps=[]
    for n,part in enumerate(parts[:4]):
        choices=search(part)
        if not choices:
            gaps.append(part)
            continue
        targets=choices[:1]
        if len(parts)==1:
            # Keep multiple strongly evidenced subjects for ellipsis or contrast.
            found=cues(text)
            if re.search(r"сравн|отлич|разниц|а что|а как|если .+и если|в каждом|силами .+ и ",norm(text)):
                targets=[c for c in choices if c[1] in found][:4] or targets
        for score,key,data in targets:
            if not any(key==k and data==d for _,k,d in selected):
                selected.append((part,key,data))
    return selected[:4],gaps+parts[4:]
