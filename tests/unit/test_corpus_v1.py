"""The committed corpus must stay valid and, once frozen, byte-identical to its checksums."""

from pathlib import Path

from app.eval.corpus import check_corpus, load_manifest

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
SOURCES = ROOT / "data" / "corpus_src"


def test_committed_corpus_passes_every_check() -> None:
    assert check_corpus(CORPUS, SOURCES) == []


def test_committed_corpus_is_frozen() -> None:
    manifest = load_manifest(CORPUS)
    assert manifest.frozen
    assert manifest.version == "corpus-v1"
