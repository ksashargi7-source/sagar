from functools import lru_cache

from sqlalchemy import create_engine, text

from ..config import get_settings


@lru_cache
def get_engine():
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def ensure_schema() -> None:
    settings = get_settings()
    dimensions = settings.embedding_dimensions
    if dimensions < 1:
        raise ValueError("EMBEDDING_DIMENSIONS must be positive.")
    with get_engine().begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.execute(text(f"""
            CREATE TABLE IF NOT EXISTS document_chunks (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                authority_level SMALLINT NOT NULL CHECK (authority_level BETWEEN 1 AND 3),
                chunk_index INTEGER NOT NULL,
                embedding vector({dimensions}) NOT NULL
            )
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS document_chunks_authority_idx
            ON document_chunks (authority_level)
        """))
        connection.execute(text("""
            ALTER TABLE document_chunks
            ADD COLUMN IF NOT EXISTS search_vector tsvector
            GENERATED ALWAYS AS (to_tsvector('english', content)) STORED
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS document_chunks_search_vector_idx
            ON document_chunks USING GIN (search_vector)
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS daily_usage (
                email TEXT NOT NULL,
                usage_date DATE NOT NULL DEFAULT CURRENT_DATE,
                query_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (email, usage_date)
            )
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS erpnext_sessions (
                session_id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                encrypted_cookies TEXT NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS app_sessions (
                session_id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                auth_provider TEXT NOT NULL,
                expires_at TIMESTAMPTZ NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))


def reserve_daily_query(email: str) -> tuple[bool, int]:
    """Atomically reserve one of the user's daily queries."""
    limit = get_settings().daily_query_limit
    if limit < 1:
        raise ValueError("DAILY_QUERY_LIMIT must be positive.")
    statement = text("""
        INSERT INTO daily_usage (email, usage_date, query_count)
        VALUES (:email, CURRENT_DATE, 1)
        ON CONFLICT (email, usage_date)
        DO UPDATE SET query_count = daily_usage.query_count + 1
        WHERE daily_usage.query_count < :daily_limit
        RETURNING query_count
    """)
    with get_engine().begin() as connection:
        count = connection.execute(
            statement,
            {"email": email, "daily_limit": limit},
        ).scalar_one_or_none()
    if count is None:
        return False, limit
    return True, count
