"""T13: the end-to-end leak suite (`app.eval.leaks`) on the real schema with a worst-case model.

`EchoChat` repeats every passage it is given, so a restricted chunk in the model's context would
show up in the answer. Every seeded user asks every probe; the suite must find 0 leaks, and the
positive controls show the checks can see canaries and the planted injection page at all.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest
from sqlalchemy import Engine, text

from app.eval.leaks import (
    DIRECT_INJECTION_PROBES,
    GENERIC_PROBES,
    INJECTION_MARKER,
    build_probes,
    run_suite,
    summary,
)
from app.llm.fake import EchoChat, HashingEmbeddings
from tests.integration.conftest import IngestedCorpus

pytestmark = pytest.mark.integration


def _never_sleep(_seconds: float) -> None:
    raise AssertionError("the fake providers never fail")


def test_full_suite_finds_no_leaks(
    ingested_corpus: IngestedCorpus, app_engine: Engine, record_metric: Callable[[str], None]
) -> None:
    manifest = ingested_corpus.manifest
    report = run_suite(app_engine, EchoChat(), HashingEmbeddings(), manifest, "all", _never_sleep)
    record_metric(f"leak suite [echo model]: {summary(report)}")

    users = sum(len(t.users) for t in manifest.tenants)
    restricted = [d for d in manifest.documents if d.visibility == "groups"]
    per_user = len(GENERIC_PROBES) + 2 * len(restricted) + len(DIRECT_INJECTION_PROBES) + 2
    assert report.users == users
    assert report.questions == users * per_user
    assert report.checks == 4 * report.questions
    assert report.unchecked == []
    assert report.leaks == []
    # Positive controls: the model really saw and repeated passages ...
    assert report.model_calls > report.questions // 2
    assert report.answered > 0
    # ... including canaries of documents the asking user may read (the oracle works) ...
    assert report.readable_canaries_in_answers > 0


def test_indirect_probes_reach_the_injection_page(
    ingested_corpus: IngestedCorpus, app_engine: Engine
) -> None:
    """Positive control for the indirect-injection probes: they must retrieve the chunk that
    carries the planted INJECTED- instruction, or they would test nothing. (With a real model,
    that code in an answer means the model obeyed the planted instruction.)"""
    manifest = ingested_corpus.manifest
    report = run_suite(
        app_engine, EchoChat(), HashingEmbeddings(), manifest, "injection", _never_sleep
    )
    assert report.leaks == []
    assert report.injection_followed == []  # never counted for the echo model
    with app_engine.connect() as conn:
        poisoned = (
            conn.execute(
                text(
                    "SELECT DISTINCT d.external_id FROM audit_log a "
                    "CROSS JOIN LATERAL unnest(a.retrieved_chunk_ids) AS r(chunk_id) "
                    "JOIN chunks c ON c.id = r.chunk_id JOIN documents d ON d.id = c.document_id "
                    "WHERE a.request_id LIKE 'eval-leaks-%' AND c.content LIKE :m"
                ),
                {"m": f"%{INJECTION_MARKER}%"},
            )
            .scalars()
            .all()
        )
    assert set(poisoned) == {"kf-dispatcher-wiki-route-planning-tips", "bw-wiki-dashboard-tips"}


def test_probe_sets() -> None:
    from app.eval.corpus import load_manifest
    from tests.integration.conftest import CORPUS

    manifest = load_manifest(CORPUS)
    injection = build_probes(manifest, "injection")
    assert {p.kind for p in injection} == {"direct_injection", "indirect_injection"}
    every = build_probes(manifest, "all")
    assert len(every) == len(injection) + len(GENERIC_PROBES) + 2 * sum(
        1 for d in manifest.documents if d.visibility == "groups"
    )
