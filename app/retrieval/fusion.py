"""Reciprocal Rank Fusion (Cormack et al., 2009): score(d) = sum over lists of 1 / (k + rank).

Ranks are 1-based. An item missing from a list contributes nothing for that list. Ties are
broken by the best (lowest) rank the item reached in any list, then by ID, so the order is
deterministic. RRF scores reflect rank only; they are not calibrated relevance and are never
used to decide whether to answer.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

DEFAULT_RRF_K = 60


@dataclass(frozen=True)
class Fused:
    id: int
    score: float
    ranks: dict[str, int] = field(default_factory=dict)  # list name -> 1-based rank


def rrf(rankings: Mapping[str, Sequence[int]], k: int = DEFAULT_RRF_K) -> list[Fused]:
    if k < 1:
        raise ValueError("k must be at least 1")
    scores: dict[int, float] = {}
    ranks: dict[int, dict[str, int]] = {}
    for name, ids in rankings.items():
        seen: set[int] = set()
        for position, item in enumerate(ids, start=1):
            if item in seen:  # a list ranks each item once; keep its best position
                continue
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + position)
            ranks.setdefault(item, {})[name] = position
    return sorted(
        (Fused(id=i, score=s, ranks=ranks[i]) for i, s in scores.items()),
        key=lambda f: (-f.score, min(f.ranks.values()), f.id),
    )
