"""Assemble independent, cited decisions with explicit gaps."""
import re
from .questions import plan,split
from .ranking import ranked,visible
from .router import route
from .recall import index
from .policy_gate import sufficient,clarification,broad_request
from .language import norm
from . import kb
from .snapshot import document
from .summary import summary
from .model import polish
from .client import LabError

def build(api,p,db,info,text,at,llm):
    base=dict(status="ok",kind="guide",profile="full",version=info["version"],
              context=dict(question=text,as_of=at),mode="deterministic",steps=[])
    parts=split(text)
    if any(route(t,db,at)[0]=="order_required" for t in parts):
        return {"status":"order_required"}
    if len(parts)==1 and (need:=broad_request(text)):
        return dict(base, outcome="clarify", missing=[need[0]], message=need[1])
    facts=[]
    idx=None
    reasons={}
    def search(part):
        nonlocal idx
        branch,obj=route(part,db,at)
        if branch=="count":
            facts.append(dict(question=part,entity=obj["entity"],total=obj["total"],table=obj["table"]))
            return [(0,"count",obj)]
        if branch!="guide":
            reasons[part]="unsupported"
            return []
        if idx is None:
            idx=index(p,info["version"],api)
        trace=idx.recall(part,api)
        candidates=visible(ranked(part,trace,idx.grouped,at))
        return [row for row in candidates if sufficient(part,row[1],trace,row[2])]
    selected,gaps=plan(text,search)
    base["facts"]=facts
    base["unanswered"]=gaps
    missing=[]
    messages=[]
    for part,key,decision in selected:
        if key=="count":
            continue
        n=len(base["steps"])+1
        entries=decision.docs
        ask=clarification(part,key,decision)
        line=summary(key,entries)
        if ask:
            missing.append(ask[0])
            if ask[0]=="seller_type":
                line=ask[1]+" Порядок обслуживания зависит от продавца."
            elif ask[0]=="promo_terms":
                line=ask[1]+" Если нет, используйте сохранённую разбивку скидки."
            else:
                line+=" "+ask[1]
        conflict=decision.conflict and not decision.missing
        if conflict:
            line="Найдены противоречащие пункты. Передайте их специалисту для сверки до принятия решения."
        options=[]
        for e in entries:
            ground=kb.citation(p,e["source_id"])
            checked=document("full",{"as_of":at},dict(ground,review_only=bool(e.get("conflict_group"))))
            options.append(checked)
        first=entries[0]
        base["steps"].append(dict(title=first["title"],summary=line,key=key,number=n,product=first["title"],
            owner=first["responsible"],grounds=options,process=first["process"],variants=len(entries),
            multiple=len({e["action"] for e in entries})>1,conflict=conflict,question=part,
            unresolved=decision.missing,conditional=bool(ask or decision.missing)))
    # Round-robin across answers, so variants of the first intent cannot hide the second.
    base["evidence_order"]=[]
    for rank in range(max((len(s["grounds"]) for s in base["steps"]),default=0)):
        for step in base["steps"]:
            if rank<len(step["grounds"]):
                source=step["grounds"][rank]
                pair=[source["source_id"],source["section_id"]]
                if pair not in base["evidence_order"]:
                    base["evidence_order"].append(pair)
        if len(base["evidence_order"])>=5:
            base["evidence_order"]=base["evidence_order"][:5]
            break
    if gaps:
        for part in gaps:
            why="Этот запрос выходит за рамки базы поддержки." if reasons.get(part) else "Для этого вопроса нет достаточного основания."
            messages.append(part+" — "+why)
    if len(parts)>4:
        messages.append("Разобраны первые четыре вопроса. Отправьте остальные отдельно.")
    base.update(missing=missing,message=" ".join(messages),outcome=(
        "partial" if gaps and selected else "unsupported" if gaps and reasons else "no_rule" if gaps else
        "conflict" if any(s["conflict"] for s in base["steps"]) else "clarify" if missing else "answer"))
    if llm:
        polish(api,base)
    return base
