"""T10: blast-radius maths and cursor encoding (no database)."""

from __future__ import annotations

import uuid

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.admin.blast_radius import DocState, TenantState, UserState, can_read, compare
from app.admin.service import slugify
from app.api.pagination import InvalidCursorError, decode_cursor, encode_cursor

OPS, FIN = 1, 2
HANDBOOK = DocState(uuid.UUID(int=1), "Handbook", "tenant", frozenset(), 4)
RUNBOOK = DocState(uuid.UUID(int=2), "Runbook", "groups", frozenset({OPS}), 3)
BUDGET = DocState(uuid.UUID(int=3), "Budget", "groups", frozenset({FIN}), 5)
ALICE = UserState(10, "Alice", "alice@x.example", True, frozenset({OPS}))
BOB = UserState(11, "Bob", "bob@x.example", True, frozenset({FIN}))
GONE = UserState(12, "Gone", "gone@x.example", False, frozenset({OPS, FIN}))
STATE = TenantState(users=(ALICE, BOB, GONE), documents=(HANDBOOK, RUNBOOK, BUDGET))


def test_read_rule_matches_the_access_filter() -> None:
    assert can_read(ALICE, HANDBOOK)
    assert can_read(ALICE, RUNBOOK)
    assert not can_read(ALICE, BUDGET)
    assert not can_read(GONE, HANDBOOK)  # inactive users read nothing


def test_moving_a_document_between_groups() -> None:
    impact = compare(STATE, STATE.with_document_access(RUNBOOK.id, "groups", {FIN}))
    assert [u.name for u in impact.users_losing] == ["Alice"]
    assert [u.name for u in impact.users_gaining] == ["Bob"]
    assert impact.users_losing[0].chunks == 3
    assert [d.title for d in impact.documents_revoked] == ["Runbook"]
    assert (impact.chunks_unlocked, impact.chunks_revoked) == (3, 3)
    assert impact.summary() == {
        "users_gaining": 1,
        "users_losing": 1,
        "documents_unlocked": 1,
        "documents_revoked": 1,
        "chunks_unlocked": 3,
        "chunks_revoked": 3,
    }


def test_making_a_document_tenant_wide_unlocks_it_for_everyone_else() -> None:
    impact = compare(STATE, STATE.with_document_access(BUDGET.id, "tenant", ()))
    assert [u.name for u in impact.users_gaining] == ["Alice"]
    assert impact.users_losing == ()


def test_user_changes() -> None:
    removed = compare(STATE, STATE.with_user(ALICE.id, group_ids=()))
    assert [(u.name, [d.title for d in u.documents]) for u in removed.users_losing] == [
        ("Alice", ["Runbook"])
    ]
    deactivated = compare(STATE, STATE.with_user(BOB.id, is_active=False))
    assert [d.title for d in deactivated.users_losing[0].documents] == ["Budget", "Handbook"]
    assert deactivated.users_losing[0].chunks == 9
    assert compare(STATE, STATE.with_user(ALICE.id, group_ids={OPS})).unchanged


def test_deleting_a_document() -> None:
    impact = compare(STATE, STATE.without_document(HANDBOOK.id))
    assert [u.name for u in impact.users_losing] == ["Alice", "Bob"]
    assert impact.chunks_revoked == 4


@given(
    st.lists(st.frozensets(st.integers(1, 4)), min_size=1, max_size=6),
    st.lists(
        st.tuples(
            st.sampled_from(["tenant", "groups"]), st.frozensets(st.integers(1, 4), min_size=1)
        ),
        min_size=1,
        max_size=6,
    ),
    st.frozensets(st.integers(1, 4), min_size=1),
)
def test_gains_and_losses_are_exactly_the_change_in_readable_sets(
    memberships: list[frozenset[int]],
    docs: list[tuple[str, frozenset[int]]],
    new_groups: frozenset[int],
) -> None:
    users = tuple(UserState(i, f"U{i}", f"u{i}@x", True, g) for i, g in enumerate(memberships))
    documents = tuple(
        DocState(
            uuid.UUID(int=i + 1),
            f"D{i}",
            "tenant" if v == "tenant" else "groups",
            frozenset() if v == "tenant" else g,
            i + 1,
        )
        for i, (v, g) in enumerate(docs)
    )
    before = TenantState(users, documents)
    after = before.with_document_access(documents[0].id, "groups", new_groups)
    impact = compare(before, after)
    for u_before, u_after in zip(before.users, after.users, strict=True):
        old = {d.id for d in before.documents if can_read(u_before, d)}
        new = {d.id for d in after.documents if can_read(u_after, d)}
        gained = next((x for x in impact.users_gaining if x.id == u_before.id), None)
        lost = next((x for x in impact.users_losing if x.id == u_before.id), None)
        assert ({d.id for d in gained.documents} if gained else set()) == new - old
        assert ({d.id for d in lost.documents} if lost else set()) == old - new
        assert (new - old) <= {documents[0].id}
        assert (old - new) <= {documents[0].id}


def test_cursor_round_trip_and_rejection() -> None:
    assert decode_cursor(encode_cursor("Leave Policy", "abc"), str, str) == ("Leave Policy", "abc")
    assert decode_cursor(encode_cursor(42), int) == (42,)
    for bad, types in [
        ("", (int,)),
        ("!!!", (int,)),
        (encode_cursor("x"), (int,)),
        (encode_cursor(1, 2), (int,)),
        ("dHJ1ZQ", (int,)),  # json `true`: a bool is not an int here
        ("W3RydWVd", (int,)),  # [true]
        ("a" * 600, (int,)),
        (encode_cursor(2**63), (int,)),  # beyond Postgres bigint (T15)
        (encode_cursor(-1), (int,)),
    ]:
        with pytest.raises(InvalidCursorError):
            decode_cursor(bad, *types)


def test_slugify() -> None:
    assert slugify("Project Falcon") == "project-falcon"
    assert slugify("  R&D / Labs  ") == "r-d-labs"
    assert slugify("!!!") == ""
