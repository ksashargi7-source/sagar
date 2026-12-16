from __future__ import annotations

import csv
import io
import random
import re
from typing import Any

from sqlalchemy import text

from ..auth.models import User
from ..config import get_settings
from .database import get_engine

STRUGGLE_OUTCOMES = (
    "no_authorized_docs",
    "live_not_found",
    "write_blocked",
    "clarification",
    "erp_unavailable",
    "guardrail_blocked",
    "llm_error",
)

_SECRET_RE = re.compile(
    r"(?i)\b(bearer\s+[A-Za-z0-9._-]+|token\s+[A-Za-z0-9:._-]+|"
    r"(?:api[_-]?key|secret|password|pin)\s*[:=]\s*\S+)"
)
_MR_ID_RE = re.compile(r"\b(?:[A-Z]{2,5}-)?MR[-/]\d+(?:-\d+)*\b", re.IGNORECASE)
_PO_ID_RE = re.compile(r"\b(?:MMPO\d+|MMSO\d+|(?:[A-Z]{2,5}-)?PO[-/]\d+(?:-\d+)*)\b", re.IGNORECASE)
_NON_WORD_RE = re.compile(r"[^\w\s<>-]+")
_SPACE_RE = re.compile(r"\s+")


def is_admin_user(user: User) -> bool:
    settings = get_settings()
    allowlist = {email.strip().lower() for email in settings.admin_emails if email.strip()}
    return user.authority_level == 1 or user.email.strip().lower() in allowlist


def sanitize_question(question: str) -> str:
    return _SECRET_RE.sub("[REDACTED]", question or "").strip()[:4000]


def normalize_query(question: str) -> str:
    cleaned = sanitize_question(question).lower()
    cleaned = _MR_ID_RE.sub("<mr_id>", cleaned)
    cleaned = _PO_ID_RE.sub("<po_id>", cleaned)
    cleaned = _NON_WORD_RE.sub(" ", cleaned)
    cleaned = _SPACE_RE.sub(" ", cleaned).strip()
    return cleaned[:300] or "<empty>"


def log_query_event(
    *,
    user: User,
    question: str,
    route_type: str,
    target_doctype: str = "",
    outcome: str = "answered",
    source_count: int = 0,
    top_source: str = "",
    top_score: float | None = None,
    latency_ms: int = 0,
    has_image: bool = False,
) -> None:
    """Persist structured search telemetry without ever blocking user chat."""
    safe_q = sanitize_question(question)
    norm_q = normalize_query(safe_q)
    try:
        with get_engine().begin() as conn:
            conn.execute(
                text("""
                    INSERT INTO query_logs (
                        user_email, user_name, employee_code, department, auth_provider,
                        authority_level, question, normalized_query, route_type,
                        target_doctype, outcome, source_count, top_source, top_score,
                        latency_ms, has_image
                    ) VALUES (
                        :user_email, :user_name, :employee_code, :department, :auth_provider,
                        :authority_level, :question, :normalized_query, :route_type,
                        :target_doctype, :outcome, :source_count, :top_source, :top_score,
                        :latency_ms, :has_image
                    )
                """),
                {
                    "user_email": user.email,
                    "user_name": user.full_name or "",
                    "employee_code": user.employee_code or "",
                    "department": user.department or "Unassigned",
                    "auth_provider": user.auth_provider or "erpnext",
                    "authority_level": int(user.authority_level),
                    "question": safe_q[:1000],
                    "normalized_query": norm_q,
                    "route_type": route_type,
                    "target_doctype": target_doctype,
                    "outcome": outcome,
                    "source_count": int(source_count),
                    "top_source": top_source[:255],
                    "top_score": top_score,
                    "latency_ms": max(0, int(latency_ms)),
                    "has_image": bool(has_image),
                },
            )
            retention_days = get_settings().query_log_retention_days
            if retention_days > 0 and random.random() < 0.02:
                conn.execute(
                    text("DELETE FROM query_logs WHERE created_at < NOW() - (:days * INTERVAL '1 day')"),
                    {"days": retention_days},
                )
    except Exception:
        # Telemetry must never interrupt end-user chat responses.
        return


def _build_where(
    days: int,
    department: str | None = None,
    auth_provider: str | None = None,
) -> tuple[str, dict[str, Any]]:
    clauses = ["created_at >= NOW() - (:days * INTERVAL '1 day')"]
    params: dict[str, Any] = {"days": max(1, min(int(days), 365))}
    if department and department != "All":
        clauses.append("department = :department")
        params["department"] = department
    if auth_provider and auth_provider != "All":
        clauses.append("auth_provider = :auth_provider")
        params["auth_provider"] = auth_provider
    return " AND ".join(clauses), params


def get_filter_options() -> dict[str, list[str]]:
    with get_engine().connect() as conn:
        depts = [
            row[0]
            for row in conn.execute(
                text("SELECT DISTINCT department FROM query_logs WHERE department <> '' ORDER BY department")
            ).fetchall()
        ]
        providers = [
            row[0]
            for row in conn.execute(
                text("SELECT DISTINCT auth_provider FROM query_logs WHERE auth_provider <> '' ORDER BY auth_provider")
            ).fetchall()
        ]
    return {"departments": depts, "auth_providers": providers}


def get_overview(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> dict[str, Any]:
    where_sql, params = _build_where(days, department, auth_provider)
    with get_engine().connect() as conn:
        row = conn.execute(
            text(f"""
                SELECT
                    COUNT(*)::int AS total_queries,
                    COUNT(DISTINCT user_email)::int AS unique_users,
                    COUNT(*) FILTER (WHERE outcome = 'answered')::int AS answered_count,
                    COUNT(*) FILTER (WHERE outcome <> 'answered')::int AS struggle_count,
                    COALESCE(ROUND(AVG(latency_ms))::int, 0) AS avg_latency_ms,
                    COUNT(*) FILTER (WHERE has_image)::int AS image_queries,
                    COUNT(*) FILTER (WHERE route_type = 'live_erp')::int AS live_queries,
                    COUNT(*) FILTER (WHERE route_type = 'manual_rag')::int AS manual_queries
                FROM query_logs
                WHERE {where_sql}
            """),
            params,
        ).mappings().one()
    total = row["total_queries"] or 0
    return {
        **dict(row),
        "answer_rate": round((row["answered_count"] / total) * 100, 1) if total else 0.0,
        "struggle_rate": round((row["struggle_count"] / total) * 100, 1) if total else 0.0,
    }


def get_trends(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    DATE(created_at) AS day,
                    COUNT(*) FILTER (WHERE outcome = 'answered')::int AS answered,
                    COUNT(*) FILTER (WHERE outcome <> 'answered')::int AS struggle,
                    COUNT(*)::int AS total
                FROM query_logs
                WHERE {where_sql}
                GROUP BY DATE(created_at)
                ORDER BY day ASC
            """),
            params,
        ).mappings().all()
    return [{"day": str(r["day"]), "answered": r["answered"], "struggle": r["struggle"], "total": r["total"]} for r in rows]


def get_route_breakdown(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    CASE
                        WHEN target_doctype <> '' THEN route_type || ' (' || target_doctype || ')'
                        ELSE route_type
                    END AS category,
                    route_type,
                    target_doctype,
                    COUNT(*)::int AS count
                FROM query_logs
                WHERE {where_sql}
                GROUP BY category, route_type, target_doctype
                ORDER BY count DESC
            """),
            params,
        ).mappings().all()
    return [dict(r) for r in rows]


def get_department_breakdown(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    department,
                    auth_provider,
                    COUNT(*)::int AS queries,
                    COUNT(DISTINCT user_email)::int AS unique_users,
                    COUNT(*) FILTER (WHERE outcome <> 'answered')::int AS struggles
                FROM query_logs
                WHERE {where_sql}
                GROUP BY department, auth_provider
                ORDER BY queries DESC
            """),
            params,
        ).mappings().all()
    return [dict(r) for r in rows]


def get_top_queries(
    days: int = 30,
    limit: int = 25,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    params["limit"] = max(1, min(int(limit), 100))
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    q.normalized_query,
                    MIN(q.question) AS sample_question,
                    COUNT(*)::int AS total_count,
                    COUNT(DISTINCT q.user_email)::int AS unique_users,
                    MAX(q.route_type) AS route_type,
                    MAX(q.target_doctype) AS target_doctype,
                    COUNT(*) FILTER (WHERE q.outcome <> 'answered')::int AS struggle_count,
                    MAX(q.created_at) AS last_asked_at,
                    COALESCE(r.status, 'open') AS resolution_status
                FROM query_logs q
                LEFT JOIN admin_query_resolutions r
                    ON r.normalized_query = q.normalized_query
                WHERE {where_sql}
                GROUP BY q.normalized_query, r.status
                ORDER BY total_count DESC, unique_users DESC
                LIMIT :limit
            """),
            params,
        ).mappings().all()
    return [
        {**dict(r), "last_asked_at": r["last_asked_at"].isoformat() if r["last_asked_at"] else ""}
        for r in rows
    ]


def get_struggles(
    days: int = 30,
    limit: int = 50,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    params["limit"] = max(1, min(int(limit), 100))
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    q.normalized_query,
                    MIN(q.question) AS sample_question,
                    q.outcome,
                    MAX(q.route_type) AS route_type,
                    MAX(q.target_doctype) AS target_doctype,
                    COUNT(*)::int AS total_count,
                    COUNT(DISTINCT q.user_email)::int AS unique_users,
                    MAX(q.created_at) AS last_asked_at,
                    COALESCE(r.status, 'open') AS resolution_status,
                    COALESCE(r.admin_notes, '') AS admin_notes
                FROM query_logs q
                LEFT JOIN admin_query_resolutions r
                    ON r.normalized_query = q.normalized_query
                WHERE {where_sql} AND q.outcome <> 'answered'
                GROUP BY q.normalized_query, q.outcome, r.status, r.admin_notes
                ORDER BY total_count DESC, last_asked_at DESC
                LIMIT :limit
            """),
            params,
        ).mappings().all()
    return [
        {**dict(r), "last_asked_at": r["last_asked_at"].isoformat() if r["last_asked_at"] else ""}
        for r in rows
    ]


def get_top_sources(
    days: int = 30,
    limit: int = 15,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    params["limit"] = max(1, min(int(limit), 50))
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    top_source AS source,
                    COUNT(*)::int AS hits,
                    ROUND(AVG(COALESCE(top_score, 0))::numeric, 3)::float AS avg_score
                FROM query_logs
                WHERE {where_sql} AND top_source <> ''
                GROUP BY top_source
                ORDER BY hits DESC
                LIMIT :limit
            """),
            params,
        ).mappings().all()
    return [dict(r) for r in rows]


def get_users_summary(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    default_limit = get_settings().daily_query_limit
    params["default_limit"] = default_limit
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    q.user_email,
                    MAX(q.user_name) AS user_name,
                    MAX(q.employee_code) AS employee_code,
                    MAX(q.department) AS department,
                    MAX(q.auth_provider) AS auth_provider,
                    COUNT(*)::int AS period_queries,
                    COUNT(*) FILTER (WHERE q.outcome <> 'answered')::int AS struggle_count,
                    COALESCE(MAX(d.query_count), 0)::int AS today_queries,
                    COALESCE(MAX(o.daily_limit), :default_limit)::int AS daily_limit,
                    MAX(q.created_at) AS last_active_at
                FROM query_logs q
                LEFT JOIN daily_usage d
                    ON d.email = q.user_email AND d.usage_date = CURRENT_DATE
                LEFT JOIN user_quota_overrides o
                    ON o.email = q.user_email
                WHERE {where_sql}
                GROUP BY q.user_email
                ORDER BY period_queries DESC
            """),
            params,
        ).mappings().all()
    return [
        {**dict(r), "last_active_at": r["last_active_at"].isoformat() if r["last_active_at"] else ""}
        for r in rows
    ]


def export_query_logs_csv(
    days: int = 30,
    department: str | None = None,
    auth_provider: str | None = None,
) -> str:
    where_sql, params = _build_where(days, department, auth_provider)
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    created_at, user_email, user_name, employee_code, department,
                    auth_provider, question, normalized_query, route_type,
                    target_doctype, outcome, source_count, top_source, latency_ms, has_image
                FROM query_logs
                WHERE {where_sql}
                ORDER BY created_at DESC
                LIMIT 5000
            """),
            params,
        ).mappings().all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "created_at", "user_email", "user_name", "employee_code", "department",
        "auth_provider", "question", "normalized_query", "route_type",
        "target_doctype", "outcome", "source_count", "top_source", "latency_ms", "has_image",
    ])
    for r in rows:
        writer.writerow([
            r["created_at"].isoformat() if r["created_at"] else "",
            r["user_email"],
            r["user_name"],
            r["employee_code"],
            r["department"],
            r["auth_provider"],
            r["question"],
            r["normalized_query"],
            r["route_type"],
            r["target_doctype"],
            r["outcome"],
            r["source_count"],
            r["top_source"],
            r["latency_ms"],
            r["has_image"],
        ])
    return buf.getvalue()


def set_gap_status(
    normalized_query: str,
    status: str,
    admin_notes: str,
    updated_by: str,
) -> None:
    if status not in {"open", "manual_updated", "resolved", "ignored"}:
        raise ValueError("Invalid resolution status.")
    with get_engine().begin() as conn:
        conn.execute(
            text("""
                INSERT INTO admin_query_resolutions (normalized_query, status, admin_notes, updated_by, updated_at)
                VALUES (:normalized_query, :status, :admin_notes, :updated_by, NOW())
                ON CONFLICT (normalized_query)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    admin_notes = EXCLUDED.admin_notes,
                    updated_by = EXCLUDED.updated_by,
                    updated_at = NOW()
            """),
            {
                "normalized_query": normalized_query[:300],
                "status": status,
                "admin_notes": admin_notes[:1000],
                "updated_by": updated_by,
            },
        )


def set_user_quota(email: str, daily_limit: int | None, updated_by: str) -> None:
    with get_engine().begin() as conn:
        if daily_limit is None:
            conn.execute(
                text("DELETE FROM user_quota_overrides WHERE email = :email"),
                {"email": email},
            )
        else:
            if daily_limit < 0:
                raise ValueError("Daily limit must be non-negative.")
            conn.execute(
                text("""
                    INSERT INTO user_quota_overrides (email, daily_limit, updated_by, updated_at)
                    VALUES (:email, :daily_limit, :updated_by, NOW())
                    ON CONFLICT (email)
                    DO UPDATE SET
                        daily_limit = EXCLUDED.daily_limit,
                        updated_by = EXCLUDED.updated_by,
                        updated_at = NOW()
                """),
                {"email": email, "daily_limit": int(daily_limit), "updated_by": updated_by},
            )


def reset_user_daily_usage(email: str) -> None:
    with get_engine().begin() as conn:
        conn.execute(
            text("DELETE FROM daily_usage WHERE email = :email AND usage_date = CURRENT_DATE"),
            {"email": email},
        )


def revoke_user_sessions(email: str) -> int:
    with get_engine().begin() as conn:
        r1 = conn.execute(text("DELETE FROM app_sessions WHERE email = :email"), {"email": email})
        r2 = conn.execute(text("DELETE FROM erpnext_sessions WHERE email = :email"), {"email": email})
        return int((r1.rowcount or 0) + (r2.rowcount or 0))


def get_user_queries(
    days: int = 30,
    user_email: str | None = None,
    outcome: str | None = None,
    limit: int = 100,
    department: str | None = None,
    auth_provider: str | None = None,
) -> list[dict[str, Any]]:
    where_sql, params = _build_where(days, department, auth_provider)
    clauses = [where_sql]
    if user_email and user_email != "All":
        clauses.append("user_email = :user_email")
        params["user_email"] = user_email
    if outcome == "struggles":
        clauses.append("outcome <> 'answered'")
    elif outcome and outcome != "All":
        clauses.append("outcome = :outcome")
        params["outcome"] = outcome
    params["limit"] = max(1, min(int(limit), 500))
    final_where = " AND ".join(clauses)
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(f"""
                SELECT
                    id,
                    created_at,
                    user_email,
                    user_name,
                    employee_code,
                    department,
                    auth_provider,
                    question,
                    route_type,
                    target_doctype,
                    outcome,
                    top_source,
                    latency_ms,
                    has_image
                FROM query_logs
                WHERE {final_where}
                ORDER BY created_at DESC
                LIMIT :limit
            """),
            params,
        ).mappings().all()
    return [
        {**dict(r), "created_at": r["created_at"].isoformat() if r["created_at"] else ""}
        for r in rows
    ]


def get_storage_stats() -> dict[str, Any]:
    settings = get_settings()
    retention_days = settings.query_log_retention_days
    chat_retention_days = settings.chat_history_retention_days
    with get_engine().connect() as conn:
        row = conn.execute(
            text("""
                SELECT
                    (SELECT COUNT(*)::int FROM query_logs) AS query_logs_rows,
                    (SELECT COUNT(*)::int FROM chat_conversations) AS chat_conversations_rows,
                    (SELECT MIN(created_at) FROM query_logs) AS oldest_log_at,
                    pg_size_pretty(pg_total_relation_size('query_logs')) AS query_logs_size,
                    pg_size_pretty(
                        pg_total_relation_size('chat_conversations') + pg_total_relation_size('chat_messages')
                    ) AS chat_history_size,
                    pg_size_pretty(pg_total_relation_size('document_chunks')) AS document_chunks_size,
                    pg_size_pretty(pg_database_size(current_database())) AS total_db_size
            """)
        ).mappings().one()
    return {
        "query_logs_rows": row["query_logs_rows"] or 0,
        "chat_conversations_rows": row["chat_conversations_rows"] or 0,
        "oldest_log_at": row["oldest_log_at"].isoformat() if row["oldest_log_at"] else "",
        "query_logs_size": row["query_logs_size"] or "0 bytes",
        "chat_history_size": row["chat_history_size"] or "0 bytes",
        "document_chunks_size": row["document_chunks_size"] or "0 bytes",
        "total_db_size": row["total_db_size"] or "0 bytes",
        "retention_days": retention_days,
        "chat_retention_days": chat_retention_days,
    }


def prune_old_query_logs(retention_days: int) -> int:
    days = max(0, min(int(retention_days), 3650))
    with get_engine().begin() as conn:
        if days == 0:
            res = conn.execute(text("DELETE FROM query_logs"))
        else:
            res = conn.execute(
                text("DELETE FROM query_logs WHERE created_at < NOW() - (:days * INTERVAL '1 day')"),
                {"days": days},
            )
        return int(res.rowcount or 0)
