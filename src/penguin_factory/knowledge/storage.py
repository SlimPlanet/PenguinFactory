from pathlib import PurePath
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import BaseModel

from ..database import Database
from ..gateway import Gateway, stage
from ..settings import KnowledgeSettings
from .domain import chunks, digest_of, extract


class Document(BaseModel):
    id: UUID
    name: str
    version: int
    digest: str
    parsed: bool
    parse_error: str | None
    indexed: int = 0
    fragments: int = 0


class Fragment(BaseModel):
    document_id: UUID
    name: str
    version: int
    position: int
    content: str
    indexed: bool
    score: float | None = None


def vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(value) for value in vector) + "]"


class Knowledge:
    def __init__(self, db: Database, gateway: Gateway, settings: KnowledgeSettings):
        self.db = db
        self.gateway = gateway
        self.settings = settings

    async def accept(self, name: str, payload: bytes) -> Document:
        name = PurePath(name).name
        if not name or len(name) > 240 or not 0 < len(payload) <= self.settings.max_upload_bytes:
            raise ValueError("Invalid filename or file length")
        if PurePath(name).suffix.lower() not in {".pdf", ".md", ".markdown", ".txt"}:
            raise ValueError("Choose PDF, Markdown, or UTF-8 text")
        digest = digest_of(payload)
        key = uuid5(NAMESPACE_URL, f"penguin-document/{name}/{digest}")
        async with self.db.connection() as conn:
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (name,))
            existing = await (await conn.execute(
                "SELECT * FROM documents WHERE id = %s", (key,)
            )).fetchone()
            if existing is not None:
                return Document.model_validate(existing)
            version_row = await (await conn.execute(
                """INSERT INTO document_versions (name, version) VALUES (%s, 1)
                   ON CONFLICT (name) DO UPDATE SET version = document_versions.version + 1
                   RETURNING version""",
                (name,),
            )).fetchone()
            assert version_row is not None
            row = await (await conn.execute(
                """INSERT INTO documents (id, name, version, digest, raw)
                   VALUES (%s, %s, %s, %s, %s) RETURNING *""",
                (key, name, version_row["version"], digest, payload),
            )).fetchone()
            await stage(conn, f"parse:{key}", "knowledge", "parse", {"document_id": str(key)})
            return Document.model_validate(row)

    async def parse(self, key: UUID) -> None:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT * FROM documents WHERE id = %s FOR UPDATE", (key,)
            )).fetchone()
            if row is None or row["parsed"] or row["parse_error"]:
                return
            raw: bytes = row["raw"]
            if self.settings.data_files:
                await self.gateway.store_file(key, raw, self.settings.file_ttl_ms)
                raw = await self.gateway.file(key) or raw
                if digest_of(raw) != row["digest"]:
                    raise ValueError("Data Files checksum mismatch")
            try:
                words = chunks(extract(row["name"], raw), self.settings.chunk_words,
                               self.settings.overlap_words)
                if not words:
                    raise ValueError("The document contains no extractable text")
            except Exception:
                await conn.execute(
                    "UPDATE documents SET raw = NULL, parse_error = %s WHERE id = %s",
                    ("Document could not be decoded or contains no extractable text", key),
                )
                return
            unique: dict[str, None] = {}
            for index, chunk in enumerate(words):
                digest = digest_of(chunk.encode())
                created = await conn.execute(
                    """INSERT INTO embeddings (digest, content) VALUES (%s, %s)
                       ON CONFLICT DO NOTHING""",
                    (digest, chunk),
                )
                if created.rowcount:
                    unique[digest] = None
                else:
                    pending = await (await conn.execute(
                        "SELECT embedding IS NULL AS pending FROM embeddings WHERE digest = %s",
                        (digest,),
                    )).fetchone()
                    if pending and pending["pending"]:
                        unique[digest] = None
                await conn.execute(
                    "INSERT INTO fragments (document_id, position, digest) VALUES (%s, %s, %s)",
                    (key, index, digest),
                )
            missing = list(unique)
            size = self.settings.batch_size
            for index in range(0, len(missing), size):
                await stage(conn, f"embed:{key}:{row['version']}:{index}", "embedding", "index",
                            {"digests": missing[index:index + size]})
            await conn.execute("UPDATE documents SET parsed = true, raw = NULL WHERE id = %s", (key,))

    async def documents(self) -> list[Document]:
        async with self.db.connection() as conn:
            cursor = await conn.execute(
                """SELECT d.*, count(f.digest) AS fragments, count(e.embedding) AS indexed
                   FROM documents d LEFT JOIN fragments f ON d.id = f.document_id
                   LEFT JOIN embeddings e ON f.digest = e.digest
                   GROUP BY d.id ORDER BY d.created_at DESC"""
            )
            return [Document.model_validate(row) for row in await cursor.fetchall()]

    async def delete(self, key: UUID) -> bool:
        async with self.db.connection() as conn:
            row = await (await conn.execute(
                "SELECT name, version FROM documents WHERE id = %s", (key,)
            )).fetchone()
            if row is None:
                return False
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (row["name"],))
            fragments = await conn.execute("SELECT digest FROM fragments WHERE document_id = %s", (key,))
            hashes = sorted({str(record["digest"]) for record in await fragments.fetchall()})
            cursor = await conn.execute("DELETE FROM documents WHERE id = %s", (key,))
            await conn.execute("DELETE FROM outbox WHERE key = %s", (f"parse:{key}",))
            await conn.execute(
                """DELETE FROM embeddings e WHERE e.digest = ANY(%s)
                   AND NOT EXISTS (SELECT 1 FROM fragments f WHERE f.digest = e.digest)""",
                (hashes,),
            )
            if cursor.rowcount and self.settings.data_files:
                await stage(conn, f"file:remove:{key}:{row['version']}", "data-files", "remove",
                            {"id": str(key)})
            return cursor.rowcount > 0

    async def fragments(self, key: UUID) -> list[Fragment]:
        async with self.db.connection() as conn:
            cursor = await conn.execute(
                """SELECT d.id AS document_id, d.name, d.version, f.position, e.content,
                          e.embedding IS NOT NULL AS indexed
                   FROM fragments f JOIN documents d ON d.id = f.document_id
                   JOIN embeddings e ON f.digest = e.digest
                   WHERE d.id = %s ORDER BY f.position""",
                (key,),
            )
            return [Fragment.model_validate(row) for row in await cursor.fetchall()]

    async def search(self, query: str, vector: list[float]) -> list[Fragment]:
        async with self.db.connection() as conn:
            limit = self.settings.search_limit
            cursor = await conn.execute(
                """WITH semantic AS (
                       SELECT digest, row_number() OVER (ORDER BY distance) AS rank
                       FROM (SELECT e.digest, e.embedding <=> %s::vector AS distance
                             FROM embeddings e
                             WHERE embedding IS NOT NULL AND EXISTS (
                                 SELECT 1 FROM fragments f WHERE f.digest = e.digest
                             )
                             ORDER BY distance LIMIT %s) neighbors
                   ), lexical AS (
                       SELECT e.digest, row_number() OVER (
                           ORDER BY ts_rank(e.lexemes, websearch_to_tsquery('simple', %s)) DESC
                       ) AS rank
                       FROM embeddings e WHERE e.lexemes @@ websearch_to_tsquery('simple', %s)
                         AND EXISTS (SELECT 1 FROM fragments f WHERE f.digest = e.digest)
                       ORDER BY rank LIMIT %s
                   ), scored AS (
                       SELECT coalesce(s.digest, l.digest) AS digest,
                           coalesce(1.0 / (60 + s.rank), 0) +
                           coalesce(1.0 / (60 + l.rank), 0) AS score
                       FROM semantic s FULL JOIN lexical l USING (digest)
                   )
                   SELECT d.id AS document_id, d.name, d.version, f.position, e.content,
                          e.embedding IS NOT NULL AS indexed, scored.score::float AS score
                   FROM scored JOIN embeddings e USING (digest)
                   JOIN LATERAL (
                       SELECT f.* FROM fragments f JOIN documents d ON f.document_id = d.id
                       WHERE f.digest = e.digest ORDER BY d.created_at DESC, f.position LIMIT 1
                   ) f ON true JOIN documents d ON d.id = f.document_id
                   ORDER BY scored.score DESC, d.name, f.position LIMIT %s""",
                (vector_literal(vector), limit * 4, query, query, limit * 4, limit),
            )
            return [Fragment.model_validate(row) for row in await cursor.fetchall()]
