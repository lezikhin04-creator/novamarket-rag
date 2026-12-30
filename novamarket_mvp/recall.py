"""Exact semantic ranking of local chunks plus independent lexical candidates."""
from collections import Counter,defaultdict
from functools import lru_cache
import math
import re

from .client import LabError, EMBED
from . import kb, retrieval
from .language import norm,expand
from .spelling import query


def terms(s):
    return [w[:5] for w in re.findall("[a-zа-я]{3,}",norm(s))]


def fuse(lists,constant=25):
    res=Counter()
    for group in lists:
        for i,key in enumerate(group,1):
            res[key]+=1/(constant+i)
    return sorted(res,key=lambda key:(-res[key],key))


@lru_cache(maxsize=1)
def _load(profile, version):
    return Index(kb.load_catalog(profile))


def index(profile, version, api):
    return _load(profile, version)


class Index:
    def __init__(self,docs):
        self.docs=docs
        self.grouped=defaultdict(list)
        self.postings=defaultdict(list)
        tokens={}
        for sid,e in docs.items():
            self.grouped[e["rule_key"]].append(e)
            tokens[sid]=terms(" ".join([e["title"]]*2+[e["condition"],e["action"],*e["exceptions"]]))
        avg=sum(map(len,tokens.values()))/len(tokens)
        for sid,words in tokens.items():
            for w,n in Counter(words).items():
                self.postings[w].append((sid,n*2.2/(n+1.2*(.25+.75*len(words)/avg))))

    def lex(self,q):
        counts=Counter()
        for w in sorted(set(terms(q))):
            post=self.postings.get(w,())
            idf=math.log((len(self.docs)+1)/(len(post)+.5))
            for sid,tf in post:
                counts[sid]+=idf*tf
        return counts

    def recall(self,q,api):
        qs=list(dict.fromkeys([q,expand(query(q))]))
        matches=retrieval.matches(api,qs)
        channels={}
        values={}
        documents=[]
        for name,scores in [("dense",matches[0]),("lex",self.lex(q)),
                            ("expanded",matches[-1]),("words",self.lex(qs[-1]))]:
            # Cap each channel by distinct themes so numerous editions don't crowd out other intents.
            order=sorted(scores,key=lambda sid:(-scores[sid],sid))
            themes={}
            for sid in order:
                themes.setdefault(self.docs[sid]["rule_key"],scores[sid])
            channels[name]=list(themes)[:20]
            values[name]=dict(list(themes.items())[:20])
            documents.append(order[:100])
        channels["original"]=fuse([channels["dense"],channels["lex"]])[:20]
        channels["union"]=fuse(list(channels.values())[:4])
        return dict(channels=channels,values=values,documents=fuse(documents))
