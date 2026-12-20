"""Load the corpus document catalog (documents + their ACL sets) into the database.

Idempotent, like the seed: documents are upserted by (tenant, external_id), so re-running
changes nothing unless the manifest changed. Only metadata is stored here; parsing, chunking
and embedding are added by the ingestion pipeline (T05). Every file is checked against its
frozen SHA-256 before anything is written.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Connection, Engine, text

from app.eval.corpus import Manifest

MIME_TYPES = {"md": "text/markdown", "txt": "text/plain", "pdf": "application/pdf"}


class CatalogError(RuntimeError):
    pass


@dataclass
class CatalogResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0


_INSERT_ACL_SET = text(
    """
    INSERT INTO app.acl_sets (tenant_id, visibility, group_ids)
    VALUES (:tenant_id, :visibility, CAST(:group_ids AS bigint[]))
    ON CONFLICT (tenant_id, visibility, group_ids) DO NOTHING
    RETURNING id
    """
)
_FIND_ACL_SET = text(
    """
    SELECT id FROM app.acl_sets
    WHERE tenant_id = :tenant_id AND visibility = :visibility
      AND group_ids = CAST(:group_ids AS bigint[])
    """
)
_UPSERT_DOCUMENT = text(
    """
    INSERT INTO app.documents
        (tenant_id, acl_set_id, external_id, title, filename, mime_type, sha256, size_bytes)
    VALUES
        (:tenant_id, :acl_set_id, :external_id, :title, :filename, :mime_type, :sha256, :size)
    ON CONFLICT (tenant_id, external_id) DO UPDATE SET
        acl_set_id = EXCLUDED.acl_set_id, title = EXCLUDED.title, filename = EXCLUDED.filename,
        mime_type = EXCLUDED.mime_type, sha256 = EXCLUDED.sha256,
        size_bytes = EXCLUDED.size_bytes, updated_at = now()
    WHERE (app.documents.acl_set_id, app.documents.title, app.documents.filename,
           app.documents.mime_type, app.documents.sha256, app.documents.size_bytes)
        IS DISTINCT FROM
          (EXCLUDED.acl_set_id, EXCLUDED.title, EXCLUDED.filename,
           EXCLUDED.mime_type, EXCLUDED.sha256, EXCLUDED.size_bytes)
    RETURNING (xmax = 0) AS inserted
    """
)


def acl_set_id(conn: Connection, tenant_id: int, visibility: str, group_ids: list[int]) -> int:
    """Find or create the canonical ACL set for this access setting."""
    params = {"tenant_id": tenant_id, "visibility": visibility, "group_ids": sorted(group_ids)}
    row = conn.execute(_INSERT_ACL_SET, params).first()
    if row is not None:
        return int(row.id)
    return int(conn.execute(_FIND_ACL_SET, params).scalar_one())


def load_catalog(engine: Engine, manifest: Manifest, corpus_dir: Path) -> CatalogResult:
    """Upsert every manifest document in one transaction. Tenants and groups must be seeded."""
    files: dict[str, tuple[str, int]] = {}
    for doc in manifest.documents:
        data = (corpus_dir / doc.path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if doc.sha256 is not None and digest != doc.sha256:
            raise CatalogError(f"{doc.id}: file does not match its frozen checksum")
        files[doc.id] = (digest, len(data))

    result = CatalogResult()
    with engine.begin() as conn:
        tenant_ids = {r.slug: r.id for r in conn.execute(text("SELECT slug, id FROM app.tenants"))}
        group_ids = {
            (row.tenant, row.slug): row.id
            for row in conn.execute(
                text(
                    "SELECT t.slug AS tenant, g.slug, g.id FROM app.groups g "
                    "JOIN app.tenants t ON t.id = g.tenant_id"
                )
            )
        }
        for doc in manifest.documents:
            if doc.tenant not in tenant_ids:
                raise CatalogError(f"{doc.id}: tenant {doc.tenant} is not seeded; run seed first")
            tenant_id = tenant_ids[doc.tenant]
            acl = acl_set_id(
                conn, tenant_id, doc.visibility, [group_ids[(doc.tenant, g)] for g in doc.groups]
            )
            digest, size = files[doc.id]
            row = conn.execute(
                _UPSERT_DOCUMENT,
                {
                    "tenant_id": tenant_id,
                    "acl_set_id": acl,
                    "external_id": doc.id,
                    "title": doc.title,
                    "filename": Path(doc.path).name,
                    "mime_type": MIME_TYPES[doc.extension],
                    "sha256": digest,
                    "size": size,
                },
            ).first()
            if row is None:
                result.unchanged += 1
            elif row.inserted:
                result.created += 1
            else:
                result.updated += 1
    return result
