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
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS query_logs (
                id BIGSERIAL PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                user_email TEXT NOT NULL,
                user_name TEXT NOT NULL DEFAULT '',
                employee_code TEXT NOT NULL DEFAULT '',
                department TEXT NOT NULL DEFAULT '',
                auth_provider TEXT NOT NULL DEFAULT 'erpnext',
                authority_level SMALLINT NOT NULL DEFAULT 3,
                question TEXT NOT NULL,
                normalized_query TEXT NOT NULL,
                route_type TEXT NOT NULL DEFAULT 'manual_rag',
                target_doctype TEXT NOT NULL DEFAULT '',
                outcome TEXT NOT NULL DEFAULT 'answered',
                source_count INTEGER NOT NULL DEFAULT 0,
                top_source TEXT NOT NULL DEFAULT '',
                top_score DOUBLE PRECISION,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                has_image BOOLEAN NOT NULL DEFAULT FALSE
            )
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS query_logs_created_at_idx
            ON query_logs (created_at DESC)
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS query_logs_normalized_idx
            ON query_logs (normalized_query)
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS query_logs_outcome_idx
            ON query_logs (outcome)
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS query_logs_user_created_idx
            ON query_logs (user_email, created_at DESC)
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS admin_query_resolutions (
                normalized_query TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'open',
                admin_notes TEXT NOT NULL DEFAULT '',
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS user_quota_overrides (
                email TEXT PRIMARY KEY,
                daily_limit INTEGER NOT NULL CHECK (daily_limit >= 0),
                updated_by TEXT NOT NULL DEFAULT '',
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS chat_conversations (
                id TEXT PRIMARY KEY,
                user_email TEXT NOT NULL,
                title TEXT NOT NULL DEFAULT 'New conversation',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS chat_conversations_user_updated_idx
            ON chat_conversations (user_email, updated_at DESC)
        """))
        connection.execute(text("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id BIGSERIAL PRIMARY KEY,
                conversation_id TEXT NOT NULL REFERENCES chat_conversations(id) ON DELETE CASCADE,
                user_email TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources_json JSONB NOT NULL DEFAULT '[]'::jsonb,
                has_image BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """))
        connection.execute(text("""
            CREATE INDEX IF NOT EXISTS chat_messages_conv_id_idx
            ON chat_messages (conversation_id, id ASC)
        """))


def get_effective_daily_limit(email: str) -> int:
    default_limit = get_settings().daily_query_limit
    if default_limit < 1:
        raise ValueError("DAILY_QUERY_LIMIT must be positive.")
    with get_engine().connect() as connection:
        override = connection.execute(
            text("SELECT daily_limit FROM user_quota_overrides WHERE email = :email"),
            {"email": email},
        ).scalar_one_or_none()
    return default_limit if override is None else int(override)


def reserve_daily_query(email: str) -> tuple[bool, int]:
    """Atomically reserve one of the user's daily queries."""
    limit = get_effective_daily_limit(email)
    if limit <= 0:
        return False, 0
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
