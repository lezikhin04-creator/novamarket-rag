"""Deterministic source discovery and lossless, line-addressable chunks."""
import hashlib
import json
import re
from bisect import bisect_right
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .client import LabError

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data/docs"
INDEX = ROOT / "data/index"
REPORTS = ROOT / "reports"
CHUNKING = {"words": 100, "overlap": 20, "chars": 1400}
HEADING = re.compile(r"^#{1,6}[ \t]+(.+)$", re.MULTILINE)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


@dataclass(frozen=True)
class Document:
    source_id: str
    text: str
    content_hash: str
    encoding: str
    title: str


def discover(folder=DOCS):
    docs, warnings = [], []
    if not folder.is_dir():
        return docs, ["Нет папки документов"]
    root = folder.resolve()
    try:
        for path in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
            if path.suffix.lower() not in {".txt", ".md"} or not path.is_file():
                continue
            name = path.relative_to(root).as_posix()
            if not path.resolve().is_relative_to(root):
                warnings.append("Внешняя ссылка пропущена")
                continue
            raw = path.read_bytes()
            encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
            try:
                text = raw.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
            except UnicodeDecodeError as exc:
                raise LabError(f"{name} · ошибка UTF-8") from exc
            if not text.strip():
                warnings.append(f"{name} · пустой файл")
                continue
            heading = HEADING.search(text)
            title = heading[1].strip() if heading else path.stem
            docs.append(Document(name, text, hashlib.sha256(raw).hexdigest(), encoding, title))
    except (OSError, RuntimeError) as exc:
        raise LabError("Не удалось прочитать документы") from exc
    return docs, warnings


def corpus_hash(docs):
    return fingerprint([(d.source_id, d.content_hash) for d in docs])


def chunks(doc, params=None):
    cfg = params or CHUNKING
    size, overlap, limit = cfg["words"], cfg["overlap"], cfg["chars"]
    if not 0 <= overlap < size or limit < 1:
        raise ValueError("Некорректные параметры нарезки")
    text = doc.text
    newlines = [m.start() for m in re.finditer("\n", text)]
    headings = list(HEADING.finditer(text)) if doc.source_id.lower().endswith(".md") else []
    sections = [(0, doc.title, 0)] if not headings or headings[0].start() else []
    sections.extend((h.start(), h[1].strip(), h.end()) for h in headings)
    names = Counter()
    used = set()
    for i, (_, title, start) in enumerate(sections):
        end = sections[i + 1][0] if i + 1 < len(sections) else len(text)
        slug = re.sub(r"[^\w]+", "-", title.casefold()).strip("-") or "section"
        key = slug
        while key in used:
            names[slug] += 1
            key = f"{slug}-{names[slug] + 1}"
        used.add(key)
        spans = []
        for match in re.compile(r"\S+").finditer(text, start, end):
            for a in range(match.start(), match.end(), limit):
                spans.append((a, min(a + limit, match.end())))
        pos = ordinal = 0
        while pos < len(spans):
            left = spans[pos][0]
            stop = pos + 1
            while stop < min(pos + size, len(spans)) and spans[stop][1] - left <= limit:
                stop += 1
            right = spans[stop - 1][1]
            value = text[left:right]
            yield {"source_id": doc.source_id, "section_id": key, "title": title,
                   "chunk_id": fingerprint([doc.source_id, key, ordinal, cfg, value]),
                   "start_line": 1 + bisect_right(newlines, left),
                   "end_line": 1 + bisect_right(newlines, right - 1), "text": value}
            if stop == len(spans):
                break
            pos = max(pos + 1, stop - overlap)
            ordinal += 1
