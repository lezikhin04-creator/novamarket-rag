"""Resolve a rule to verified lines of its original Markdown edition."""
import json
from functools import lru_cache
from .paths import NOVAMARKET

def load_catalog(profile=NOVAMARKET):
    return json.loads((profile.data / "catalog.json").read_text("utf8"))["documents"]

_CHUNK_CACHE = {}


def _chunks_for(profile, source_id):
    """Read only the cited document and cache its parsed chunks by mtime/size."""
    import hashlib
    from .documents import HEADING, Document, chunks
    path = profile.docs / source_id
    stat = path.stat()
    key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    cached = _CHUNK_CACHE.get(key)
    if cached is not None:
        return cached
    raw = path.read_bytes()
    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    text = raw.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
    heading = HEADING.search(text)
    title = heading[1].strip() if heading else path.stem
    doc = Document(source_id, text, hashlib.sha256(raw).hexdigest(), encoding, title)
    pieces = list(chunks(doc))
    # Keep cache bounded when many temporary profiles are used in tests.
    if len(_CHUNK_CACHE) > 20000:
        _CHUNK_CACHE.clear()
    _CHUNK_CACHE[key] = pieces
    return pieces


@lru_cache(maxsize=2)
def _cached_catalog(profile, mtime_ns, size):
    return load_catalog(profile)


def _citation_catalog(profile):
    path = profile.data / "catalog.json"
    if not path.exists():
        return {}
    info = path.stat()
    return _cached_catalog(profile, info.st_mtime_ns, info.st_size)


def citation(profile, source_id, section_title="Действие"):
    """Return a verifiable citation from the actual regulation document chunk."""
    import re
    entry = _citation_catalog(profile)[source_id]
    wanted = re.sub(r"[^\w]+", "-", section_title.casefold()).strip("-") or "section"
    pieces = _chunks_for(profile, source_id)
    if not pieces:
        raise ValueError(f"empty document {source_id}")
    chunk = next((c for c in pieces if c["section_id"] == wanted), pieces[0])
    return {
        "source_id": source_id,
        "title": entry["title"],
        "revision": entry["revision"],
        "process": entry["process"],
        "rule_key": entry["rule_key"],
        "section_id": chunk["section_id"],
        "section_title": chunk["title"],
        "start_line": chunk["start_line"],
        "end_line": chunk["end_line"],
        "quote": chunk["text"],
        "effective_from": entry["effective_from"],
        "effective_to": entry["effective_to"],
        "published_at": entry["published_at"],
        "priority": entry["priority"],
    }


def entry_by_rule(profile, rule_key, **overrides):
    """Find catalog document for rule key, optionally filtered by scope/date."""
    matches = [e for e in _citation_catalog(profile).values() if e["rule_key"] == rule_key]
    for key, value in overrides.items():
        matches = [e for e in matches if e.get(key) == value]
    matches.sort(key=lambda e: (e["effective_from"], e["revision"]))
    return matches[-1] if matches else None


def cite_rule(profile, rule_key, section_title="Действие", **overrides):
    entry = entry_by_rule(profile, rule_key, **overrides)
    if not entry:
        return None
    return citation(profile, entry["source_id"], section_title)
