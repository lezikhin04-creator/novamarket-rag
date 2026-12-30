"""Immutable cosine search. NumPy is an optional CPU acceleration."""
from array import array
from functools import lru_cache
import json
import math
from operator import mul
import sys

from .client import EMBED, LabError
from .snapshot import INFO
from .paths import NOVAMARKET
from . import kb

try:
    import numpy as np
except ImportError:
    np = None


def all_chunks(profile, docs=None):
    for sid, doc in kb._citation_catalog(profile).items():
        for part in kb._chunks_for(profile, sid):
            yield dict(part, metadata={k:doc[k] for k in ("revision","process","rule_key",
                       "effective_from","effective_to","published_at","priority")})


@lru_cache(maxsize=1)
def vectors():
    ids = json.loads((NOVAMARKET.data/"sources.json").read_text("utf8"))
    if len(ids) != INFO["count"] or set(ids) != set(INFO["docs"]):
        raise LabError("Неверная привязка фрагментов")
    rows = array("f")
    with (NOVAMARKET.data/"vectors.f32").open("rb") as stream:
        rows.fromfile(stream, INFO["count"] * INFO["dimension"])
    if sys.byteorder != "little":
        rows.byteswap()
    if np is not None:
        rows = np.frombuffer(rows, dtype=np.float32).reshape(len(ids), -1)
    return ids, rows


def similarity(vector):
    dim = INFO["dimension"]
    length = math.hypot(*vector)
    if len(vector) != dim or not length or not math.isfinite(length):
        raise LabError("Некорректный вектор")
    ids, rows = vectors()
    unit = [x / length for x in vector]
    if np is None:
        scores = (sum(map(mul, rows[i:i+dim], unit)) for i in range(0,len(rows),dim))
    else:
        scores = np.einsum("ij,j->i", rows, np.asarray(unit, dtype=np.float32))
    found = {}
    for sid, score in zip(ids, scores, strict=True):
        if score > found.get(sid, -2):
            found[sid] = float(score)
    return found


def available(api):
    try:
        return api.tags().get(EMBED, {}).get("digest") == INFO["digest"]
    except LabError:
        return False


def matches(api, texts):
    if available(api):
        try:
            results = [similarity(vec) for vec in api.embed(texts)]
            api.mode = "hybrid"
            return results
        except LabError:
            pass
    api.mode = "lexical"
    return [{} for _ in texts]


def search(api, question, profile=NOVAMARKET, k=5):
    """Supply the dense channel for the order engine. It always adds BM25 and card facts."""
    scores = matches(api, [question])[0]
    order = sorted(scores, key=lambda sid:(-scores[sid],sid))
    return INFO, [dict(source_id=sid, distance=1-scores[sid], rank=i)
                  for i,sid in enumerate(order[:k],1)]
