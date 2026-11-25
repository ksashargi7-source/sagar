from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import bindparam, text

from ..auth.models import User
from ..auth.rbac import can_user_read
from ..config import get_settings
from .guardrails import expand_material_request_abbreviation
from .database import get_engine
from .embeddings import embed_text, embed_texts

MAX_VECTOR_DISTANCE = 0.33
EMBEDDING_BATCH_SIZE = 64
_RETRIEVAL_STOP_WORDS = {
    "a", "about", "all", "an", "and", "are", "as", "at", "be", "can", "check",
    "create", "do", "does", "for", "from", "give", "guide", "have", "help",
    "how", "i", "in", "is", "it", "me", "make", "of", "on", "or", "please",
    "process", "procedure", "show", "step", "steps", "tell", "the", "to", "what",
    "when", "where", "which", "who", "why", "with", "would", "you", "your",
}


@dataclass
class RetrievedChunk:
    id: str
    text: str
    metadata: dict
    distance: float


def add_chunks(chunks: list[dict]) -> None:
    statement = _upsert_statement()
    with get_engine().begin() as connection:
        _upsert_chunks(connection, statement, chunks)


def sync_chunks(chunks: list[dict]) -> None:
    """Upsert the file corpus and remove chunk IDs no longer present in it."""
    if not chunks:
        return
    upsert = _upsert_statement()
    delete = text("DELETE FROM document_chunks WHERE id IN :ids").bindparams(
        bindparam("ids", expanding=True)
    )
    with get_engine().begin() as connection:
        _upsert_chunks(connection, upsert, chunks)
        existing_ids = set(connection.execute(
            text("SELECT id FROM document_chunks")
        ).scalars())
        current_ids = {chunk["id"] for chunk in chunks}
        stale_ids = existing_ids - current_ids
        if stale_ids:
            connection.execute(delete, {"ids": sorted(stale_ids)})


def _upsert_statement():
    return text("""
        INSERT INTO document_chunks
            (id, content, source, title, authority_level, chunk_index, embedding)
        VALUES
            (:id, :content, :source, :title, :authority_level, :chunk_index,
             CAST(:embedding AS vector))
        ON CONFLICT (id) DO UPDATE SET
            content = EXCLUDED.content,
            source = EXCLUDED.source,
            title = EXCLUDED.title,
            authority_level = EXCLUDED.authority_level,
            chunk_index = EXCLUDED.chunk_index,
            embedding = EXCLUDED.embedding
    """)


def _upsert_chunks(connection, statement, chunks: list[dict]) -> None:
    for start in range(0, len(chunks), EMBEDDING_BATCH_SIZE):
        batch = chunks[start : start + EMBEDDING_BATCH_SIZE]
        vectors = embed_texts([chunk["content"] for chunk in batch])
        if len(vectors) != len(batch):
            raise RuntimeError(
                f"Embedding service returned {len(vectors)} vectors for {len(batch)} chunks."
            )
        for chunk, vector in zip(batch, vectors):
            connection.execute(statement, {**chunk, "embedding": str(vector)})


def _lexical_query(query: str) -> str:
    terms = re.findall(r"[A-Za-z0-9][A-Za-z0-9_-]*", query)
    return " ".join(
        term.casefold()
        for term in terms
        if term.casefold() not in _RETRIEVAL_STOP_WORDS
    )


def secure_search(user: User, query: str, k: int | None = None) -> list[RetrievedChunk]:
    """Fuse authorized rankings and discard passages without relevance evidence."""
    settings = get_settings()
    result_limit = settings.top_k if k is None else k
    if result_limit < 1:
        raise ValueError("Search result limit must be positive.")
    candidate_limit = max(result_limit * 4, 20)
    query = expand_material_request_abbreviation(query)
    query_vector = embed_text(query)
    lexical_query = _lexical_query(query)
    statement = text("""
        WITH authorized AS MATERIALIZED (
            SELECT id, content, source, title, authority_level, chunk_index,
                   embedding, search_vector
            FROM document_chunks
            WHERE authority_level >= :authority_level
        ),
        vector_candidates AS (
            SELECT id,
                   row_number() OVER (
                       ORDER BY embedding <=> CAST(:query_vector AS vector)
                   ) AS rank,
                   embedding <=> CAST(:query_vector AS vector) AS distance
            FROM authorized
            ORDER BY embedding <=> CAST(:query_vector AS vector)
            LIMIT :candidate_limit
        ),
        lexical_candidates AS (
            SELECT id,
                   row_number() OVER (
                       ORDER BY ts_rank_cd(
                           search_vector,
                           plainto_tsquery('english', :lexical_query)
                       ) DESC, id
                   ) AS rank
            FROM authorized
            WHERE search_vector @@ plainto_tsquery('english', :lexical_query)
            ORDER BY ts_rank_cd(
                search_vector,
                plainto_tsquery('english', :lexical_query)
            ) DESC, id
            LIMIT :candidate_limit
        ),
        fused_candidates AS (
            SELECT vector_candidates.id,
                   1.0 / (60 + vector_candidates.rank)
                     + COALESCE(1.0 / (60 + lexical_candidates.rank), 0) AS fused_rank,
                   vector_candidates.distance,
                   lexical_candidates.rank AS lexical_rank
            FROM vector_candidates
            LEFT JOIN lexical_candidates USING (id)

            UNION ALL

            SELECT lexical_candidates.id,
                   1.0 / (60 + lexical_candidates.rank) AS fused_rank,
                   authorized.embedding <=> CAST(:query_vector AS vector) AS distance,
                   lexical_candidates.rank AS lexical_rank
            FROM lexical_candidates
            JOIN authorized USING (id)
            WHERE NOT EXISTS (
                SELECT 1
                FROM vector_candidates
                WHERE vector_candidates.id = lexical_candidates.id
            )
        )
        SELECT authorized.id, authorized.content, authorized.source, authorized.title,
               authorized.authority_level, authorized.chunk_index,
               fused_candidates.distance, fused_candidates.lexical_rank
        FROM fused_candidates
        JOIN authorized USING (id)
        ORDER BY fused_candidates.fused_rank DESC, fused_candidates.distance ASC
        LIMIT :candidate_limit
    """)
    with get_engine().connect() as connection:
        rows = connection.execute(
            statement,
            {
                "query_vector": str(query_vector),
                "lexical_query": lexical_query,
                "authority_level": user.authority_level,
                "candidate_limit": candidate_limit,
            },
        ).mappings().all()

    chunks = []
    for row in rows:
        distance = float(row["distance"])
        if row["lexical_rank"] is None and distance > MAX_VECTOR_DISTANCE:
            continue
        metadata = {
            "source": row["source"],
            "title": row["title"],
            "authority_level": row["authority_level"],
            "chunk_index": row["chunk_index"],
        }
        if can_user_read(user, metadata):
            chunks.append(
                RetrievedChunk(
                    id=row["id"],
                    text=row["content"],
                    metadata=metadata,
                    distance=distance,
                )
            )
            if len(chunks) == result_limit:
                break
    return chunks
