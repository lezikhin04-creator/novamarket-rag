"""Rank compatible themes. Semantic hints are never treated as documentary evidence."""
import re
from .language import norm
from .signals import cues
from .scope import extract,select


def ranked(text,trace,catalog,at):
    q=norm(text)
    scores=cues(text)
    values=trace["values"]
    filters=extract(text)
    ids={sid:i for i,sid in enumerate(trace["documents"],1)}
    topics=set(trace["channels"]["union"])|set(scores)
    order=[]
    for k,docs in catalog.items():
        title=norm(docs[0]["title"])
        exact=title in q or k.lower() in q
        if not exact and k not in topics:
            continue
        decision=select(docs,filters,at)
        if not decision.docs:
            continue
        sem=values["dense"].get(k,0.)
        ext=values["expanded"].get(k,0.)
        dense=max(sem,.97*ext)
        lex=values["words"].get(k,0.)
        cue=scores.get(k,0.)
        if not exact and not cue and dense<.48 and lex<7:
            continue
        score=2.3*max(dense,.41 if cue else 0)+.005*min(lex,35)+cue+(3 if q.strip(" .?!")==title or '«'+title+'»' in q or not scores else .55)*exact
        decision.docs.sort(key=lambda e:(bool(e.get("conflict_group")),ids.get(e["source_id"],9999),e["source_id"]))
        order.append((score,k,decision))
    order.sort(key=lambda row:(-row[0],row[1]))
    return order


def visible(order):
    if not order:
        return []
    return [r for r in order[:4] if r[0]>=order[0][0]-.85]
