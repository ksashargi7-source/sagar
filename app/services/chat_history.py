from __future__ import annotations

import json
import random
from typing import Any

from sqlalchemy import text

from ..config import get_settings
from .database import get_engine

MAX_STORED_MESSAGE_CHARS = 8000
MAX_CONVERSATIONS_PER_USER = 50


def _compact_title(question: str) -> str:
    cleaned = " ".join((question or "").split()).strip()
    if not cleaned:
        return "New conversation"
    return cleaned if len(cleaned) <= 60 else f"{cleaned[:57]}..."


def _compact_sources(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not sources:
        return []
    compact = []
    for src in sources[:8]:
        compact.append({
            "source": str(src.get("source", ""))[:200],
            "title": str(src.get("title", ""))[:200],
            "authority_level": int(src.get("authority_level", 3) or 3),
        })
    return compact


def append_turn(
    *,
    user_email: str,
    conversation_id: str,
    question: str,
    answer: str,
    sources: list[dict[str, Any]] | None = None,
    has_image: bool = False,
) -> None:
    """Persist a user+assistant turn compactly with 10-day retention and per-user cap."""
    conv_id = (conversation_id or "").strip()[:64]
    email = (user_email or "").strip().lower()
    if not conv_id or not email:
        return

    retention_days = max(1, int(get_settings().chat_history_retention_days))
    title = _compact_title(question)
    sources_json = json.dumps(_compact_sources(sources))

    try:
        with get_engine().begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO chat_conversations (id, user_email, title, created_at, updated_at)
                    VALUES (:id, :email, :title, NOW(), NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        updated_at = NOW(),
                        title = CASE
                            WHEN chat_conversations.title = 'New conversation' THEN EXCLUDED.title
                            ELSE chat_conversations.title
                        END
                    WHERE chat_conversations.user_email = :email
                """),
                {"id": conv_id, "email": email, "title": title},
            )
            conn.execute(
                text("""
                    INSERT INTO chat_messages (
                        conversation_id, user_email, role, content, sources_json, has_image
                    ) VALUES
                        (:conv_id, :email, 'user', :q_content, '[]'::jsonb, :has_image),
                        (:conv_id, :email, 'assistant', :a_content, CAST(:sources_json AS jsonb), FALSE)
                """),
                {
                    "conv_id": conv_id,
                    "email": email,
                    "q_content": (question or "")[:MAX_STORED_MESSAGE_CHARS],
                    "a_content": (answer or "")[:MAX_STORED_MESSAGE_CHARS],
                    "sources_json": sources_json,
                    "has_image": bool(has_image),
                },
            )
            # Opportunistic 10-day TTL cleanup & per-user cap (keeps DB compact)
            if random.random() < 0.05:
                conn.execute(
                    text("""
                        DELETE FROM chat_conversations
                        WHERE updated_at < NOW() - (:days * INTERVAL '1 day')
                    """),
                    {"days": retention_days},
                )
            conn.execute(
                text("""
                    DELETE FROM chat_conversations
                    WHERE user_email = :email
                      AND id NOT IN (
                          SELECT id FROM chat_conversations
                          WHERE user_email = :email
                          ORDER BY updated_at DESC
                          LIMIT :max_convs
                      )
                """),
                {"email": email, "max_convs": MAX_CONVERSATIONS_PER_USER},
            )
    except Exception:
        # Persistence must never break live chat responses.
        return


def list_user_conversations(user_email: str, limit: int = 25) -> list[dict[str, Any]]:
    """Return user's conversations and messages from the configured retention window (batched)."""
    email = (user_email or "").strip().lower()
    if not email:
        return []
    retention_days = max(1, int(get_settings().chat_history_retention_days))
    safe_limit = max(1, min(int(limit), MAX_CONVERSATIONS_PER_USER))

    with get_engine().connect() as conn:
        conv_rows = conn.execute(
            text("""
                SELECT id, title, updated_at
                FROM chat_conversations
                WHERE user_email = :email
                  AND updated_at >= NOW() - (:days * INTERVAL '1 day')
                ORDER BY updated_at DESC
                LIMIT :limit
            """),
            {"email": email, "days": retention_days, "limit": safe_limit},
        ).mappings().all()

        if not conv_rows:
            return []

        conv_ids = [row["id"] for row in conv_rows]
        msg_rows = conn.execute(
            text("""
                SELECT conversation_id, role, content, sources_json, has_image, created_at
                FROM chat_messages
                WHERE user_email = :email
                  AND conversation_id = ANY(:conv_ids)
                ORDER BY id ASC
            """),
            {"email": email, "conv_ids": conv_ids},
        ).mappings().all()

    by_conv: dict[str, list[dict[str, Any]]] = {cid: [] for cid in conv_ids}
    for msg in msg_rows:
        sources = msg["sources_json"] if isinstance(msg["sources_json"], list) else []
        by_conv[msg["conversation_id"]].append({
            "role": msg["role"],
            "content": msg["content"],
            "sources": sources,
            "has_image": bool(msg["has_image"]),
            "pdf_references": [],
            "missing_pdf_references": [],
            "audio_bytes": None,
            "autoplay": False,
        })

    return [
        {
            "id": row["id"],
            "title": row["title"],
            "updated_at": row["updated_at"].isoformat() if row["updated_at"] else "",
            "messages": by_conv.get(row["id"], []),
        }
        for row in conv_rows
    ]


def delete_user_conversation(user_email: str, conversation_id: str) -> bool:
    email = (user_email or "").strip().lower()
    if not email or not conversation_id:
        return False
    with get_engine().begin() as conn:
        res = conn.execute(
            text("DELETE FROM chat_conversations WHERE id = :id AND user_email = :email"),
            {"id": conversation_id, "email": email},
        )
        return bool(res.rowcount)


def prune_expired_conversations(retention_days: int | None = None) -> int:
    days = (
        max(0, min(int(retention_days), 365))
        if retention_days is not None
        else max(1, int(get_settings().chat_history_retention_days))
    )
    with get_engine().begin() as conn:
        if days == 0:
            res = conn.execute(text("DELETE FROM chat_conversations"))
        else:
            res = conn.execute(
                text("""
                    DELETE FROM chat_conversations
                    WHERE updated_at < NOW() - (:days * INTERVAL '1 day')
                """),
                {"days": days},
            )
        return int(res.rowcount or 0)
