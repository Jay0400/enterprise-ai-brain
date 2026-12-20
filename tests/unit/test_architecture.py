"""Only `app/retrieval/access.py` may read the chunks table (ARCHITECTURE principle 1).

Ingestion may insert and delete chunks; nothing else may select from or join it.
"""

import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
ALLOWED = {APP / "retrieval" / "access.py"}
READ = re.compile(r"(?<!DELETE )\b(?:FROM|JOIN)\s+(?:app\.)?chunks\b", re.IGNORECASE)


def test_only_access_module_reads_chunks() -> None:
    offenders = [
        str(path.relative_to(APP))
        for path in APP.rglob("*.py")
        if "migrations" not in path.parts
        and path not in ALLOWED
        and READ.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_the_rule_detects_a_reader() -> None:
    assert READ.search("SELECT id FROM chunks c")
    assert READ.search("x JOIN app.chunks ON")
    assert not READ.search("DELETE FROM chunks WHERE document_id = :id")
    assert not READ.search("INSERT INTO chunks (id)")


def test_access_module_filters_every_chunk_select() -> None:
    source = (APP / "retrieval" / "access.py").read_text(encoding="utf-8")
    selects = re.findall(r'"""(.*?)"""', source, re.DOTALL) + re.findall(r'"(SELECT[^"]*)"', source)
    readers = [s for s in selects if READ.search(s)]
    assert len(readers) >= 5
    for sql in readers:
        assert "c.tenant_id = :tenant_id" in sql, sql
