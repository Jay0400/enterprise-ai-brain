import pytest

from app.retrieval.fusion import rrf


def test_rrf_scores_and_order() -> None:
    fused = rrf({"bm25": [1, 2, 3], "vector": [3, 1, 4]}, k=60)
    scores = {f.id: f.score for f in fused}
    assert scores[1] == pytest.approx(1 / 61 + 1 / 62)
    assert scores[3] == pytest.approx(1 / 63 + 1 / 61)
    assert scores[2] == pytest.approx(1 / 62)
    assert scores[4] == pytest.approx(1 / 63)
    assert [f.id for f in fused] == [1, 3, 2, 4]
    assert fused[0].ranks == {"bm25": 1, "vector": 2}
    assert fused[2].ranks == {"bm25": 2}  # present in one list only


def test_ties_break_on_best_rank_then_id() -> None:
    # 5 is rank 1 in one list; 7 is rank 1 in the other: equal scores, equal best rank.
    fused = rrf({"a": [7, 9], "b": [5, 9]})
    assert [f.id for f in fused] == [9, 5, 7]
    assert fused[1].score == fused[2].score


def test_single_list_keeps_its_order_and_duplicates_count_once() -> None:
    fused = rrf({"bm25": [4, 2, 4, 9]})
    assert [f.id for f in fused] == [4, 2, 9]
    assert fused[0].ranks == {"bm25": 1}


def test_empty_and_invalid_k() -> None:
    assert rrf({"bm25": [], "vector": []}) == []
    with pytest.raises(ValueError, match="k must"):
        rrf({"a": [1]}, k=0)
