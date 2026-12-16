"""Admin Analytics & Service Controls Dashboard for M-Mines ERP Copilot."""
from __future__ import annotations

import os
from typing import Any

import altair as alt
import pandas as pd
import requests
import streamlit as st

API = os.getenv("RAG_API_URL", "http://localhost:8000").rstrip("/")


def _auth_headers() -> dict[str, str]:
    token = st.session_state.get("token") or ""
    return {"Authorization": f"Bearer {token}"}


def _fetch_dashboard(days: int, department: str, auth_provider: str) -> dict[str, Any]:
    params: dict[str, Any] = {"days": days}
    if department != "All":
        params["department"] = department
    if auth_provider != "All":
        params["auth_provider"] = auth_provider
    response = requests.get(
        f"{API}/admin/analytics/dashboard",
        params=params,
        headers=_auth_headers(),
        timeout=20,
    )
    if response.status_code == 403:
        raise PermissionError("Administrator access (Tier 1) is required to view analytics.")
    response.raise_for_status()
    return response.json()


def _fetch_csv_export(days: int, department: str, auth_provider: str) -> bytes:
    params: dict[str, Any] = {"days": days}
    if department != "All":
        params["department"] = department
    if auth_provider != "All":
        params["auth_provider"] = auth_provider
    response = requests.get(
        f"{API}/admin/analytics/export",
        params=params,
        headers=_auth_headers(),
        timeout=20,
    )
    response.raise_for_status()
    return response.content


def _post_control(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    response = requests.post(
        f"{API}{endpoint}",
        json=payload,
        headers=_auth_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def render_admin_dashboard() -> None:
    st.title("Admin Analytics & Controls")
    st.caption(
        "Bird's-eye view of user searches, repeated questions, struggle/gap signals, and live service controls."
    )

    col_days, col_dept, col_auth, col_refresh, col_export = st.columns([1, 1.3, 1.2, 0.8, 1.1])
    with col_days:
        days = st.selectbox("Window", [7, 14, 30, 90], index=2, format_func=lambda d: f"Last {d} days")
    with col_dept:
        dept_options = ["All", *st.session_state.get("_admin_dept_options", [])]
        department = st.selectbox("Department", dept_options)
    with col_auth:
        auth_options = ["All", *st.session_state.get("_admin_auth_options", [])]
        auth_provider = st.selectbox("Auth Provider", auth_options)
    with col_refresh:
        st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
        if st.button("Refresh", icon=":material/refresh:", use_container_width=True):
            st.rerun()

    try:
        data = _fetch_dashboard(days, department, auth_provider)
    except PermissionError as exc:
        st.error(str(exc))
        return
    except requests.RequestException as exc:
        st.error(f"Could not load analytics dashboard: {exc}")
        return

    filters = data.get("filters", {})
    st.session_state["_admin_dept_options"] = filters.get("departments", [])
    st.session_state["_admin_auth_options"] = filters.get("auth_providers", [])

    with col_export:
        st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
        try:
            csv_bytes = _fetch_csv_export(days, department, auth_provider)
            st.download_button(
                "Export CSV",
                data=csv_bytes,
                file_name=f"erp_chatbot_analytics_{days}d.csv",
                mime="text/csv",
                icon=":material/download:",
                use_container_width=True,
            )
        except requests.RequestException:
            st.caption("CSV unavailable")

    overview = data.get("overview", {})
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Total Searches", overview.get("total_queries", 0))
    k2.metric("Active Users", overview.get("unique_users", 0))
    k3.metric("Answer Rate", f"{overview.get('answer_rate', 0.0)}%")
    k4.metric("Struggle / Gap Rate", f"{overview.get('struggle_rate', 0.0)}%")
    k5.metric("Avg Latency", f"{overview.get('avg_latency_ms', 0)} ms")

    tab_overview, tab_user_queries, tab_repeated, tab_struggles, tab_controls = st.tabs(
        ["Overview", "User Queries", "Repeated Queries", "Struggle & Gap Radar", "Users & Controls"]
    )

    with tab_overview:
        trends = data.get("trends", [])
        if trends:
            st.subheader("Daily Search Volume & Struggles")
            trend_df = pd.DataFrame(trends).melt(
                id_vars=["day"],
                value_vars=["answered", "struggle"],
                var_name="Outcome",
                value_name="Queries",
            )
            chart = (
                alt.Chart(trend_df)
                .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                .encode(
                    x=alt.X("day:T", title="Date"),
                    y=alt.Y("Queries:Q", title="Searches"),
                    color=alt.Color(
                        "Outcome:N",
                        scale=alt.Scale(domain=["answered", "struggle"], range=["#10a37f", "#f59e0b"]),
                    ),
                    tooltip=["day:T", "Outcome:N", "Queries:Q"],
                )
                .properties(height=280)
            )
            st.altair_chart(chart, use_container_width=True)
        else:
            st.info("No query telemetry recorded yet for this window. Searches will appear here automatically.")

        c_left, c_right = st.columns(2)
        with c_left:
            st.subheader("Query Mix by Route & DocType")
            routes = data.get("routes", [])
            if routes:
                routes_df = pd.DataFrame(routes)
                route_chart = (
                    alt.Chart(routes_df)
                    .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#3b82f6")
                    .encode(
                        x=alt.X("count:Q", title="Queries"),
                        y=alt.Y("category:N", sort="-x", title=""),
                        tooltip=["category:N", "count:Q"],
                    )
                    .properties(height=240)
                )
                st.altair_chart(route_chart, use_container_width=True)
            else:
                st.caption("No route data yet.")

        with c_right:
            st.subheader("Usage by Department & Auth")
            depts = data.get("departments", [])
            if depts:
                dept_df = pd.DataFrame(depts)
                dept_chart = (
                    alt.Chart(dept_df)
                    .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
                    .encode(
                        x=alt.X("queries:Q", title="Queries"),
                        y=alt.Y("department:N", sort="-x", title=""),
                        color=alt.Color("auth_provider:N", title="Auth"),
                        tooltip=["department:N", "auth_provider:N", "queries:Q", "unique_users:Q", "struggles:Q"],
                    )
                    .properties(height=240)
                )
                st.altair_chart(dept_chart, use_container_width=True)
            else:
                st.caption("No department breakdown yet.")

    with tab_user_queries:
        st.subheader("Individual User Query Log")
        st.caption("Exact questions searched by each user in the selected window.")
        raw_queries = data.get("user_queries", [])
        if raw_queries:
            uq_df = pd.DataFrame(raw_queries)
            f1, f2, f3 = st.columns([1.4, 1.1, 1.5])
            with f1:
                user_choices = ["All"] + sorted(uq_df["user_email"].dropna().unique().tolist())
                selected_user = st.selectbox("Filter by User", user_choices, key="uq_user_filter")
            with f2:
                outcome_choices = ["All", "answered", "struggles"] + sorted(
                    [o for o in uq_df["outcome"].dropna().unique().tolist() if o != "answered"]
                )
                selected_outcome = st.selectbox("Filter by Outcome", outcome_choices, key="uq_outcome_filter")
            with f3:
                keyword = st.text_input("Search question text", placeholder="e.g. purchase order, stock...", key="uq_kw_filter")

            filtered = uq_df.copy()
            if selected_user != "All":
                filtered = filtered[filtered["user_email"] == selected_user]
            if selected_outcome == "struggles":
                filtered = filtered[filtered["outcome"] != "answered"]
            elif selected_outcome != "All":
                filtered = filtered[filtered["outcome"] == selected_outcome]
            if keyword.strip():
                filtered = filtered[filtered["question"].str.contains(keyword.strip(), case=False, na=False)]

            st.caption(f"Showing {len(filtered)} query log(s)")
            st.dataframe(
                filtered[
                    [
                        "created_at",
                        "user_email",
                        "user_name",
                        "department",
                        "question",
                        "outcome",
                        "route_type",
                        "target_doctype",
                        "top_source",
                        "latency_ms",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No individual user queries recorded yet.")

    with tab_repeated:
        top_queries = data.get("top_queries", [])
        st.subheader("Most Frequently Searched Queries")
        if top_queries:
            tq_df = pd.DataFrame(top_queries)
            top_chart = (
                alt.Chart(tq_df.head(12))
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#10a37f")
                .encode(
                    x=alt.X("total_count:Q", title="Times Searched"),
                    y=alt.Y("sample_question:N", sort="-x", title=""),
                    tooltip=["sample_question:N", "total_count:Q", "unique_users:Q", "struggle_count:Q"],
                )
                .properties(height=300)
            )
            st.altair_chart(top_chart, use_container_width=True)
            st.dataframe(
                tq_df[
                    [
                        "sample_question",
                        "total_count",
                        "unique_users",
                        "route_type",
                        "target_doctype",
                        "struggle_count",
                        "resolution_status",
                        "last_asked_at",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No repeated queries recorded yet.")

        st.subheader("Most Referenced Manuals & Live Sources")
        top_sources = data.get("top_sources", [])
        if top_sources:
            src_df = pd.DataFrame(top_sources)
            st.dataframe(src_df, use_container_width=True, hide_index=True)
        else:
            st.caption("No source hits recorded yet.")

    with tab_struggles:
        struggles = data.get("struggles", [])
        st.subheader("What Users Are Struggling With")
        if struggles:
            st_df = pd.DataFrame(struggles)
            outcome_summary = (
                st_df.groupby("outcome", as_index=False)["total_count"].sum().sort_values("total_count", ascending=False)
            )
            outcome_chart = (
                alt.Chart(outcome_summary)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color="#f59e0b")
                .encode(
                    x=alt.X("total_count:Q", title="Occurrences"),
                    y=alt.Y("outcome:N", sort="-x", title="Struggle Type"),
                    tooltip=["outcome:N", "total_count:Q"],
                )
                .properties(height=200)
            )
            st.altair_chart(outcome_chart, use_container_width=True)
            st.dataframe(
                st_df[
                    [
                        "sample_question",
                        "outcome",
                        "total_count",
                        "unique_users",
                        "resolution_status",
                        "admin_notes",
                        "last_asked_at",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )

            st.markdown("#### Update Gap Resolution Status")
            options = {
                f"{row['sample_question'][:80]} ({row['outcome']} · {row['total_count']}x)": row
                for row in struggles
            }
            selected_label = st.selectbox("Select struggle query", list(options.keys()))
            selected_row = options[selected_label]
            c1, c2 = st.columns([1, 2])
            with c1:
                status_choices = ["open", "manual_updated", "resolved", "ignored"]
                current_idx = (
                    status_choices.index(selected_row["resolution_status"])
                    if selected_row["resolution_status"] in status_choices
                    else 0
                )
                new_status = st.selectbox("Status", status_choices, index=current_idx)
            with c2:
                notes = st.text_input("Admin notes (e.g. uploaded SOP v1.4)", value=selected_row.get("admin_notes", ""))
            if st.button("Save Gap Status", type="primary"):
                try:
                    _post_control(
                        "/admin/controls/gap-status",
                        {
                            "normalized_query": selected_row["normalized_query"],
                            "status": new_status,
                            "admin_notes": notes,
                        },
                    )
                    st.success("Gap status saved.")
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(f"Could not save gap status: {exc}")
        else:
            st.success("No user struggles recorded in this window.")

    with tab_controls:
        users = data.get("users", [])
        st.subheader("User Activity & Daily Quotas")
        if users:
            users_df = pd.DataFrame(users)
            st.dataframe(
                users_df[
                    [
                        "user_name",
                        "user_email",
                        "employee_code",
                        "department",
                        "auth_provider",
                        "period_queries",
                        "struggle_count",
                        "today_queries",
                        "daily_limit",
                        "last_active_at",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
            )

            st.markdown("#### User Service Controls")
            user_emails = [u["user_email"] for u in users]
            target_email = st.selectbox("Select user", user_emails)
            current_user = next(u for u in users if u["user_email"] == target_email)

            col_q, col_reset, col_revoke = st.columns([1.4, 1, 1])
            with col_q:
                new_limit = st.number_input(
                    "Daily query limit (0 = suspend)",
                    min_value=0,
                    max_value=10000,
                    value=int(current_user.get("daily_limit", 50)),
                )
                if st.button("Apply Quota", use_container_width=True):
                    try:
                        _post_control("/admin/controls/quota", {"email": target_email, "daily_limit": int(new_limit)})
                        st.success(f"Updated daily limit for {target_email} to {new_limit}.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Failed to update quota: {exc}")
            with col_reset:
                st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
                if st.button("Reset Today's Count", use_container_width=True):
                    try:
                        _post_control("/admin/controls/quota/reset", {"email": target_email})
                        st.success(f"Reset today's usage for {target_email}.")
                        st.rerun()
                    except requests.RequestException as exc:
                        st.error(f"Failed to reset usage: {exc}")
            with col_revoke:
                st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
                if st.button("Revoke Sessions", use_container_width=True):
                    try:
                        res = _post_control("/admin/controls/session/revoke", {"email": target_email})
                        st.success(f"Revoked {res.get('revoked_sessions', 0)} session(s) for {target_email}.")
                    except requests.RequestException as exc:
                        st.error(f"Failed to revoke sessions: {exc}")
        else:
            st.info("No active users recorded yet for this window.")

        st.divider()
        st.subheader("Storage & Log Retention")
        storage = data.get("storage", {})
        s1, s2, s3, s4, s5 = st.columns(5)
        s1.metric("Query Log Rows", storage.get("query_logs_rows", 0))
        s2.metric("Query Logs Size", storage.get("query_logs_size", "N/A"))
        s3.metric("Saved Chats (10d)", storage.get("chat_conversations_rows", 0))
        s4.metric("Chat History Size", storage.get("chat_history_size", "N/A"))
        s5.metric("Total DB Size", storage.get("total_db_size", "N/A"))

        p1, p2 = st.columns([1.2, 1])
        with p1:
            prune_days = st.number_input(
                "Prune query logs older than (days)",
                min_value=1,
                max_value=365,
                value=int(storage.get("retention_days", 90) or 90),
                help="Auto-retention cleans logs older than the configured retention period; use this to prune manually anytime.",
            )
        with p2:
            st.markdown("<div style='height: 1.7rem;'></div>", unsafe_allow_html=True)
            if st.button("Prune Old Logs", use_container_width=True):
                try:
                    res = _post_control("/admin/controls/logs/prune", {"retention_days": int(prune_days)})
                    st.success(f"Pruned {res.get('deleted_rows', 0)} old query log row(s).")
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(f"Could not prune logs: {exc}")
