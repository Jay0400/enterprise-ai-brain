"""Blast radius of an access change: who gains or loses which documents (and their chunks).

Pure functions over a snapshot of one tenant, so the same code serves the dry-run preview
(`POST /api/admin/acl/preview`) and the audit details of the real change. The read rule is the
one `app.retrieval.access` enforces in SQL: a document is readable when its ACL set is
tenant-wide, or names at least one of the user's groups. Inactive users are left out: they can
read nothing either way.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Literal
from uuid import UUID

Visibility = Literal["tenant", "groups"]


@dataclass(frozen=True)
class DocState:
    id: UUID
    title: str
    visibility: Visibility
    group_ids: frozenset[int]
    chunks: int


@dataclass(frozen=True)
class UserState:
    id: int
    name: str
    email: str
    is_active: bool
    group_ids: frozenset[int]


@dataclass(frozen=True)
class TenantState:
    users: tuple[UserState, ...]
    documents: tuple[DocState, ...]

    def with_document_access(
        self, document_id: UUID, visibility: Visibility, group_ids: Iterable[int]
    ) -> TenantState:
        groups = frozenset(group_ids)
        return replace(
            self,
            documents=tuple(
                replace(d, visibility=visibility, group_ids=groups) if d.id == document_id else d
                for d in self.documents
            ),
        )

    def with_user(
        self, user_id: int, *, group_ids: Iterable[int] | None = None, is_active: bool | None = None
    ) -> TenantState:
        def change(u: UserState) -> UserState:
            if u.id != user_id:
                return u
            return replace(
                u,
                group_ids=u.group_ids if group_ids is None else frozenset(group_ids),
                is_active=u.is_active if is_active is None else is_active,
            )

        return replace(self, users=tuple(change(u) for u in self.users))

    def without_document(self, document_id: UUID) -> TenantState:
        return replace(self, documents=tuple(d for d in self.documents if d.id != document_id))


def can_read(user: UserState, doc: DocState) -> bool:
    return user.is_active and (doc.visibility == "tenant" or bool(doc.group_ids & user.group_ids))


@dataclass(frozen=True)
class DocRef:
    id: UUID
    title: str
    chunks: int


@dataclass(frozen=True)
class UserImpact:
    id: int
    name: str
    email: str
    documents: tuple[DocRef, ...]
    chunks: int


@dataclass(frozen=True)
class Impact:
    users_gaining: tuple[UserImpact, ...] = ()
    users_losing: tuple[UserImpact, ...] = ()
    documents_unlocked: tuple[DocRef, ...] = ()  # gained by at least one user
    documents_revoked: tuple[DocRef, ...] = ()  # lost by at least one user

    @property
    def chunks_unlocked(self) -> int:
        return sum(d.chunks for d in self.documents_unlocked)

    @property
    def chunks_revoked(self) -> int:
        return sum(d.chunks for d in self.documents_revoked)

    @property
    def unchanged(self) -> bool:
        return not self.users_gaining and not self.users_losing

    def summary(self) -> dict[str, int]:
        """Counts only (no names), for audit details."""
        return {
            "users_gaining": len(self.users_gaining),
            "users_losing": len(self.users_losing),
            "documents_unlocked": len(self.documents_unlocked),
            "documents_revoked": len(self.documents_revoked),
            "chunks_unlocked": self.chunks_unlocked,
            "chunks_revoked": self.chunks_revoked,
        }


def _readable(state: TenantState) -> dict[int, set[UUID]]:
    return {u.id: {d.id for d in state.documents if can_read(u, d)} for u in state.users}


def compare(before: TenantState, after: TenantState) -> Impact:
    """What changes for each user between two snapshots of the same tenant."""
    docs = {d.id: d for d in (*after.documents, *before.documents)}  # before wins on title
    users = {u.id: u for u in before.users}
    old, new = _readable(before), _readable(after)

    def ref(doc_id: UUID) -> DocRef:
        d = docs[doc_id]
        return DocRef(d.id, d.title, d.chunks)

    def impacts(diffs: dict[int, set[UUID]]) -> tuple[UserImpact, ...]:
        out = []
        for user_id in sorted(diffs, key=lambda i: (users[i].name, i)):
            refs = tuple(sorted((ref(d) for d in diffs[user_id]), key=lambda r: r.title))
            if refs:
                u = users[user_id]
                out.append(UserImpact(u.id, u.name, u.email, refs, sum(r.chunks for r in refs)))
        return tuple(out)

    gains = {u: new.get(u, set()) - old[u] for u in old}
    losses = {u: old[u] - new.get(u, set()) for u in old}
    unlocked = {d for s in gains.values() for d in s}
    revoked = {d for s in losses.values() for d in s}
    return Impact(
        users_gaining=impacts(gains),
        users_losing=impacts(losses),
        documents_unlocked=tuple(sorted((ref(d) for d in unlocked), key=lambda r: r.title)),
        documents_revoked=tuple(sorted((ref(d) for d in revoked), key=lambda r: r.title)),
    )
