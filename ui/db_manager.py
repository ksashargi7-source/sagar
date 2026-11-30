"""Database Management Panel for M-Mines RAG System.

Provides full CRUD operations, health diagnostics, quota management,
session monitoring, and custom SQL query console.
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import streamlit as st
from sqlalchemy import text

from app.services.database import get_engine
from app.services.embeddings import embed_text


def _fetch_db_metrics() -> dict[str, Any]:
    metrics: dict[str, Any] = {
        "chunk_count": 0,
        "document_count": 0,
        "active_sessions": 0,
        "today_queries": 0,
        "pgvector_version": "N/A",
        "db_size": "N/A",
    }
    try:
        with get_engine().connect() as conn:
            # Chunk count & distinct docs
            r1 = conn.execute(
                text("SELECT count(*), count(DISTINCT source) FROM document_chunks")
            ).fetchone()
            if r1:
                metrics["chunk_count"] = r1[0] or 0
                metrics["document_count"] = r1[1] or 0

            # Active sessions
            r2 = conn.execute(
                text("SELECT count(*) FROM erpnext_sessions WHERE expires_at > NOW()")
            ).scalar()
            metrics["active_sessions"] = r2 or 0

            # Today's queries
            r3 = conn.execute(
                text("SELECT coalesce(sum(query_count), 0) FROM daily_usage WHERE usage_date = CURRENT_DATE")
            ).scalar()
            metrics["today_queries"] = r3 or 0

            # pgvector version
            r4 = conn.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
            if r4:
                metrics["pgvector_version"] = r4

            # Database size
            r5 = conn.execute(
                text("SELECT pg_size_pretty(pg_database_size(current_database()))")
            ).scalar()
            if r5:
                metrics["db_size"] = r5
    except Exception as exc:
        metrics["error"] = str(exc)
    return metrics


def render_database_panel() -> None:
    st.markdown(
        """
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;">
            <div>
                <h2 style="margin: 0; font-weight: 700; letter-spacing: -0.02em;">Database Manager</h2>
                <span style="font-size: 0.85rem; color: #8e8ea0;">PostgreSQL + pgvector Administration & Maintenance</span>
            </div>
            <div style="display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: 9999px; background: rgba(16,163,127,0.12); border: 1px solid rgba(16,163,127,0.3); color: #10a37f; font-size: 0.82rem; font-weight: 500;">
                <span>🟢</span> Connected · Hostinger PostgreSQL
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    metrics = _fetch_db_metrics()
    if "error" in metrics:
        st.error(f"Database error: {metrics['error']}")
        return

    # Metric summary cards
    m_cols = st.columns(4, gap="small")
    with m_cols[0]:
        with st.container(border=True):
            st.metric("Vector Chunks", f"{metrics['chunk_count']:,}", help="Total indexed passages")
    with m_cols[1]:
        with st.container(border=True):
            st.metric("Manuals Indexed", f"{metrics['document_count']}", help="Distinct source files")
    with m_cols[2]:
        with st.container(border=True):
            st.metric("Active Sessions", f"{metrics['active_sessions']}", help="Unexpired login sessions")
    with m_cols[3]:
        with st.container(border=True):
            st.metric("DB Storage", f"{metrics['db_size']}", help=f"pgvector v{metrics['pgvector_version']}")

    # Quick Maintenance actions
    with st.expander("🛠️ Maintenance Actions", expanded=False):
        b_cols = st.columns(3, gap="small")
        with b_cols[0]:
            if st.button("🔄 Sync & Re-index Manuals", use_container_width=True, help="Scans manuals/ and updates pgvector"):
                with st.spinner("Ingesting and embedding manuals..."):
                    proc = subprocess.run(
                        [sys.executable, "-m", "app.ingest"],
                        capture_output=True,
                        text=True,
                    )
                    if proc.returncode == 0:
                        st.success("Manuals successfully synchronized!")
                        st.rerun()
                    else:
                        st.error(f"Ingestion failed: {proc.stderr or proc.stdout}")
        with b_cols[1]:
            if st.button("🧹 Prune Expired Sessions", use_container_width=True):
                with get_engine().begin() as conn:
                    res = conn.execute(text("DELETE FROM erpnext_sessions WHERE expires_at <= NOW()"))
                    st.success(f"Cleaned up {res.rowcount} expired sessions!")
                    st.rerun()
        with b_cols[2]:
            if st.button("⚡ Optimize Tables (ANALYZE)", use_container_width=True):
                with get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                    conn.execute(text("ANALYZE document_chunks; ANALYZE daily_usage;"))
                    st.success("Query planner statistics refreshed!")

    # Tabs for each table
    tab_chunks, tab_usage, tab_sessions, tab_sql = st.tabs(
        ["📚 Document Chunks", "📊 Daily Usage & Quotas", "🔐 Active Sessions", "💻 SQL Console"]
    )

    # =========================================================================
    # TAB 1: Document Chunks
    # =========================================================================
    with tab_chunks:
        st.markdown("#### Document Chunks (`document_chunks`)")
        st.caption("Inspect, search, create, update, or remove vectorized manual chunks.")

        # Search & Filter
        f_cols = st.columns([3, 2, 1], gap="small")
        with f_cols[0]:
            search_query = st.text_input("Search content or title", placeholder="Filter by keyword...", label_visibility="collapsed")
        with f_cols[1]:
            try:
                with get_engine().connect() as conn:
                    sources = [r[0] for r in conn.execute(text("SELECT DISTINCT source FROM document_chunks ORDER BY source")).fetchall()]
            except Exception:
                sources = []
            selected_source = st.selectbox("Source Document", ["All Documents"] + sources, label_visibility="collapsed")
        with f_cols[2]:
            selected_level = st.selectbox("Tier", ["All Tiers", "Level 1", "Level 2", "Level 3"], label_visibility="collapsed")

        # Query chunks
        sql_parts = ["SELECT id, source, title, authority_level, chunk_index, substring(content, 1, 140) as preview, content FROM document_chunks WHERE 1=1"]
        params: dict[str, Any] = {}
        if search_query.strip():
            sql_parts.append("AND (content ILIKE :q OR title ILIKE :q)")
            params["q"] = f"%{search_query.strip()}%"
        if selected_source != "All Documents":
            sql_parts.append("AND source = :source")
            params["source"] = selected_source
        if selected_level != "All Tiers":
            sql_parts.append("AND authority_level = :level")
            params["level"] = int(selected_level.split()[-1])

        sql_parts.append("ORDER BY source, chunk_index LIMIT 100")
        full_query = " ".join(sql_parts)

        try:
            with get_engine().connect() as conn:
                df_chunks = pd.read_sql(text(full_query), conn, params=params)
        except Exception as exc:
            st.error(f"Query error: {exc}")
            df_chunks = pd.DataFrame()

        st.caption(f"Showing {len(df_chunks)} chunks (max 100 per page)")
        if not df_chunks.empty:
            st.dataframe(
                df_chunks[["id", "source", "title", "authority_level", "chunk_index", "preview"]],
                use_container_width=True,
                hide_index=True,
            )

        # CRUD Accordions
        crud_exp_1, crud_exp_2, crud_exp_3 = st.columns(3, gap="small")

        with crud_exp_1:
            with st.popover("➕ Add New Chunk", use_container_width=True):
                st.markdown("##### Create Document Chunk")
                with st.form("add_chunk_form", border=False):
                    new_source = st.text_input("Source Document Name", value="Custom-Manual-v1.0.docx")
                    new_title = st.text_input("Title / Topic", value="Custom Policy")
                    new_level = st.selectbox("Authority Level", [1, 2, 3], index=2)
                    new_index = st.number_input("Chunk Index", min_value=0, value=0)
                    new_content = st.text_area("Chunk Content", height=140, placeholder="Paste manual section content...")
                    add_submit = st.form_submit_button("Generate Embedding & Save", type="primary", use_container_width=True)

                if add_submit:
                    if not new_content.strip():
                        st.error("Content cannot be empty.")
                    else:
                        try:
                            with st.spinner("Generating 768-dim vector embedding..."):
                                vector = embed_text(new_content.strip())
                                digest = hashlib.sha256(f"{new_source}:{new_index}:{new_content[:50]}".encode()).hexdigest()
                                with get_engine().begin() as conn:
                                    conn.execute(
                                        text("""
                                            INSERT INTO document_chunks (id, content, source, title, authority_level, chunk_index, embedding)
                                            VALUES (:id, :content, :source, :title, :authority_level, :chunk_index, CAST(:embedding AS vector))
                                            ON CONFLICT (id) DO UPDATE SET
                                                content = EXCLUDED.content,
                                                source = EXCLUDED.source,
                                                title = EXCLUDED.title,
                                                authority_level = EXCLUDED.authority_level,
                                                chunk_index = EXCLUDED.chunk_index,
                                                embedding = EXCLUDED.embedding
                                        """),
                                        {
                                            "id": digest,
                                            "content": new_content.strip(),
                                            "source": new_source.strip(),
                                            "title": new_title.strip(),
                                            "authority_level": int(new_level),
                                            "chunk_index": int(new_index),
                                            "embedding": str(vector),
                                        },
                                    )
                                st.success("Chunk created and embedded successfully!")
                                st.rerun()
                        except Exception as e:
                            st.error(f"Error creating chunk: {e}")

        with crud_exp_2:
            with st.popover("✏️ Edit Selected Chunk", use_container_width=True):
                st.markdown("##### Edit Chunk")
                chunk_id_to_edit = st.text_input("Enter Chunk ID to Edit")
                if chunk_id_to_edit:
                    try:
                        with get_engine().connect() as conn:
                            row = conn.execute(
                                text("SELECT id, source, title, authority_level, chunk_index, content FROM document_chunks WHERE id = :id"),
                                {"id": chunk_id_to_edit.strip()},
                            ).fetchone()
                        if row:
                            with st.form("edit_chunk_form", border=False):
                                edit_title = st.text_input("Title", value=row[2])
                                edit_level = st.selectbox("Authority Level", [1, 2, 3], index=[1, 2, 3].index(row[3]))
                                edit_content = st.text_area("Content", value=row[5], height=160)
                                update_submit = st.form_submit_button("Update & Re-embed", type="primary", use_container_width=True)

                            if update_submit:
                                with st.spinner("Re-embedding chunk..."):
                                    vector = embed_text(edit_content.strip())
                                    with get_engine().begin() as conn:
                                        conn.execute(
                                            text("""
                                                UPDATE document_chunks
                                                SET title = :title, authority_level = :level, content = :content, embedding = CAST(:embedding AS vector)
                                                WHERE id = :id
                                            """),
                                            {
                                                "id": row[0],
                                                "title": edit_title.strip(),
                                                "level": int(edit_level),
                                                "content": edit_content.strip(),
                                                "embedding": str(vector),
                                            },
                                        )
                                    st.success("Chunk updated successfully!")
                                    st.rerun()
                        else:
                            st.warning("Chunk ID not found.")
                    except Exception as e:
                        st.error(f"Error: {e}")

        with crud_exp_3:
            with st.popover("🗑️ Delete Chunk", use_container_width=True):
                st.markdown("##### Delete Chunk")
                chunk_id_del = st.text_input("Chunk ID to Delete", key="del_chunk_id")
                confirm_del = st.checkbox("Confirm permanent deletion", key="del_chk_confirm")
                if st.button("Delete Permanently", type="primary", use_container_width=True, key="btn_del_chunk"):
                    if not chunk_id_del.strip():
                        st.error("Please enter a Chunk ID.")
                    elif not confirm_del:
                        st.warning("Please check the confirmation box.")
                    else:
                        try:
                            with get_engine().begin() as conn:
                                r = conn.execute(
                                    text("DELETE FROM document_chunks WHERE id = :id"),
                                    {"id": chunk_id_del.strip()},
                                )
                                if r.rowcount > 0:
                                    st.success(f"Chunk {chunk_id_del[:12]}... deleted!")
                                    st.rerun()
                                else:
                                    st.warning("Chunk ID not found.")
                        except Exception as e:
                            st.error(f"Delete failed: {e}")

    # =========================================================================
    # TAB 2: Daily Usage Quotas
    # =========================================================================
    with tab_usage:
        st.markdown("#### User Quota & Usage Records (`daily_usage`)")
        st.caption("Manage atomic daily query limits per employee email.")

        try:
            with get_engine().connect() as conn:
                df_usage = pd.read_sql(
                    text("SELECT email, usage_date, query_count FROM daily_usage ORDER BY usage_date DESC, query_count DESC LIMIT 100"),
                    conn,
                )
        except Exception as exc:
            st.error(f"Error fetching usage: {exc}")
            df_usage = pd.DataFrame()

        if not df_usage.empty:
            st.dataframe(df_usage, use_container_width=True, hide_index=True)
        else:
            st.caption("No usage logs recorded yet.")

        u_cols = st.columns(2, gap="medium")
        with u_cols[0]:
            with st.container(border=True):
                st.markdown("##### 🔄 Reset User Quota to Zero")
                st.caption("Instantly unlock a user whose 50-query daily limit was reached.")
                with st.form("reset_quota_form", border=False):
                    reset_email = st.text_input("User Email", placeholder="user@m-mines.com")
                    reset_date = st.date_input("Usage Date", value=datetime.now().date())
                    if st.form_submit_button("Reset Query Count", type="primary", use_container_width=True):
                        if reset_email.strip():
                            with get_engine().begin() as conn:
                                res = conn.execute(
                                    text("UPDATE daily_usage SET query_count = 0 WHERE email = :email AND usage_date = :dt"),
                                    {"email": reset_email.strip(), "dt": reset_date},
                                )
                                if res.rowcount > 0:
                                    st.success(f"Quota reset for {reset_email} on {reset_date}!")
                                    st.rerun()
                                else:
                                    st.warning("No usage record found for that email & date.")

        with u_cols[1]:
            with st.container(border=True):
                st.markdown("##### ✏️ Set Custom Query Count")
                with st.form("set_quota_form", border=False):
                    set_email = st.text_input("User Email", placeholder="user@m-mines.com", key="set_q_email")
                    set_count = st.number_input("New Query Count", min_value=0, max_value=1000, value=0)
                    if st.form_submit_button("Apply Count", use_container_width=True):
                        if set_email.strip():
                            with get_engine().begin() as conn:
                                conn.execute(
                                    text("""
                                        INSERT INTO daily_usage (email, usage_date, query_count)
                                        VALUES (:email, CURRENT_DATE, :count)
                                        ON CONFLICT (email, usage_date)
                                        DO UPDATE SET query_count = EXCLUDED.query_count
                                    """),
                                    {"email": set_email.strip(), "count": int(set_count)},
                                )
                                st.success(f"Set count to {set_count} for {set_email}!")
                                st.rerun()

    # =========================================================================
    # TAB 3: ERPNext Sessions
    # =========================================================================
    with tab_sessions:
        st.markdown("#### Encrypted ERPNext Sessions (`erpnext_sessions`)")
        st.caption("Monitor active and expired user sessions stored in PostgreSQL.")

        try:
            with get_engine().connect() as conn:
                df_sess = pd.read_sql(
                    text("""
                        SELECT session_id, email,
                               created_at, expires_at,
                               CASE WHEN expires_at > NOW() THEN 'Active' ELSE 'Expired' END as status
                        FROM erpnext_sessions
                        ORDER BY created_at DESC LIMIT 50
                    """),
                    conn,
                )
        except Exception as exc:
            st.error(f"Error fetching sessions: {exc}")
            df_sess = pd.DataFrame()

        if not df_sess.empty:
            st.dataframe(df_sess, use_container_width=True, hide_index=True)
        else:
            st.caption("No session records found.")

        with st.container(border=True):
            st.markdown("##### 🔒 Revoke Session")
            rev_cols = st.columns([3, 1], gap="small")
            with rev_cols[0]:
                session_to_revoke = st.text_input("Session ID to Revoke", placeholder="Paste session_id UUID...", label_visibility="collapsed")
            with rev_cols[1]:
                if st.button("Revoke Now", type="primary", use_container_width=True):
                    if session_to_revoke.strip():
                        with get_engine().begin() as conn:
                            r = conn.execute(
                                text("DELETE FROM erpnext_sessions WHERE session_id = :sid"),
                                {"sid": session_to_revoke.strip()},
                            )
                            if r.rowcount > 0:
                                st.success("Session revoked!")
                                st.rerun()
                            else:
                                st.warning("Session ID not found.")

    # =========================================================================
    # TAB 4: SQL Query Console
    # =========================================================================
    with tab_sql:
        st.markdown("#### Interactive SQL Console")
        st.caption("Execute custom PostgreSQL / pgvector queries directly against DEMODATABASE.")

        sample_sql = "SELECT id, source, title, authority_level FROM document_chunks LIMIT 10;"
        query_input = st.text_area("SQL Statement", value=sample_sql, height=100)

        sql_run_cols = st.columns([1, 4])
        with sql_run_cols[0]:
            execute_btn = st.button("Run Query", type="primary", use_container_width=True)

        if execute_btn and query_input.strip():
            raw_sql = query_input.strip()
            is_select = raw_sql.strip().lower().startswith("select") or raw_sql.strip().lower().startswith("with")
            try:
                if is_select:
                    with get_engine().connect() as conn:
                        df_res = pd.read_sql(text(raw_sql), conn)
                    st.dataframe(df_res, use_container_width=True)
                    st.caption(f"Returned {len(df_res)} rows.")
                else:
                    with get_engine().begin() as conn:
                        result = conn.execute(text(raw_sql))
                        st.success(f"Executed statement successfully! Affected rows: {result.rowcount}")
            except Exception as e:
                st.error(f"SQL Execution Error: {e}")
