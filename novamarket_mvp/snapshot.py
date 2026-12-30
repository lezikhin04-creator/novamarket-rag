"""Checksums for the packaged, read-only training snapshot."""
from functools import lru_cache
import hashlib
import json
import gzip
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from .client import LabError
from .paths import NOVAMARKET
from . import kb, proof

INFO = json.loads((NOVAMARKET.data / "snapshot.json").read_text("utf8"))
PROFILES = {"full":(NOVAMARKET, NOVAMARKET.db)}


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


@lru_cache(maxsize=1100)
def _check(path, expected, stamp):
    if digest(path) != expected:
        raise LabError("Нарушена целостность снимка")


def check(path, expected):
    stat = path.stat()
    _check(path, expected, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))


def unpack(db, expected):
    """Materialize only the verified SQLite payload shipped in a source distribution."""
    packed = db.with_suffix(".sqlite3.gz")
    if db.exists() or not packed.exists():
        return
    with NamedTemporaryFile(prefix=".unpack-",dir=db.parent,delete=False) as target:
        temp = Path(target.name)
        try:
            with gzip.open(packed, "rb") as stream:
                while block := stream.read(1024*1024):
                    if target.tell()+len(block) > 256*1024*1024:
                        raise LabError("Превышен размер учебного снимка")
                    target.write(block)
            target.close()
            if digest(temp)!=expected:
                raise LabError("Повреждена копия базы заказов")
            if not db.exists():
                os.replace(temp,db)
        finally:
            target.close()
            temp.unlink(missing_ok=True)


def verify(profile="full", *, documents=False):
    p, db = PROFILES[profile]
    unpack(db, INFO["files"][db.name])
    for file, expected in INFO["files"].items():
        check(p.data / file, expected)
    if documents:
        if set(INFO["docs"]) != set(kb.load_catalog(p)):
            raise LabError("Нарушен состав каталога")
        for file, expected in INFO["docs"].items():
            check(p.docs / file, expected)
    return p, db, INFO


def document(profile, card, ground):
    p=PROFILES[profile][0]
    sid=ground["source_id"]
    path=p.docs/sid
    expected=INFO["docs"].get(sid)
    if not expected or not path.resolve().is_relative_to(p.docs.resolve()) or digest(path)!=expected:
        raise LabError("Документ не подтверждён")
    proof.verify_source(p,card,ground)
    source=kb.citation(p,sid)
    if any(ground[k]!=source[k] for k in ("quote","start_line","end_line","revision")):
        raise LabError("Не удалось сверить цитату")
    lines=path.read_text("utf-8-sig").splitlines()
    entry=kb._citation_catalog(p)[sid]
    return {**source, "lines":lines, "review_only":bool(ground.get("review_only")),
            "owner":entry["responsible"],"condition":entry["condition"],"exceptions":entry.get("exceptions") or []}
