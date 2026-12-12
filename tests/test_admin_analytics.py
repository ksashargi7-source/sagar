from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.auth.jwt import get_current_user
from app.auth.models import User
from app.main import app
from app.services import analytics, rag


def _admin_user() -> User:
    return User(
        email="cto@m-mines.com",
        full_name="CTO Admin",
        authority_level=1,
        erp_roles=["IT"],
        department="IT",
        auth_provider="mmos_sso",
    )


def _staff_user() -> User:
    return User(
        email="buyer@m-mines.com",
        full_name="Staff Buyer",
        authority_level=2,
        erp_roles=["Purchase User"],
        department="Purchase",
        auth_provider="mmos_sso",
    )


def test_normalize_and_sanitize_query():
    raw = "Check status of MAT-MR-2026-00001 with token abc123:secret999!"
    sanitized = analytics.sanitize_question(raw)
    assert "abc123" not in sanitized
    assert "[REDACTED]" in sanitized

    norm1 = analytics.normalize_query("Check status of MAT-MR-2026-00001")
    norm2 = analytics.normalize_query("check status of MAT-MR-2026-00099?")
    assert norm1 == norm2 == "check status of <mr_id>"

    po_norm = analytics.normalize_query("Show PO MMPO262700717")
    assert po_norm == "show po <po_id>"


def test_admin_authorization_blocks_non_admin_and_allows_tier1(monkeypatch):
    monkeypatch.setattr("app.routers.admin_router.get_filter_options", lambda: {"departments": ["IT"], "auth_providers": ["mmos_sso"]})
    monkeypatch.setattr("app.routers.admin_router.get_overview", lambda **_kw: {"total_queries": 12, "unique_users": 4, "answer_rate": 83.3, "struggle_rate": 16.7, "avg_latency_ms": 210})
    monkeypatch.setattr("app.routers.admin_router.get_trends", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_route_breakdown", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_department_breakdown", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_top_queries", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_struggles", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_top_sources", lambda **_kw: [])
    monkeypatch.setattr("app.routers.admin_router.get_users_summary", lambda **_kw: [])
    monkeypatch.setattr(
        "app.routers.admin_router.get_user_queries",
        lambda **_kw: [{"user_email": "buyer@m-mines.com", "question": "Show PO", "outcome": "answered"}],
    )
    monkeypatch.setattr(
        "app.routers.admin_router.get_storage_stats",
        lambda: {"query_logs_rows": 10, "query_logs_size": "32 kB", "document_chunks_size": "2 MB", "total_db_size": "12 MB", "retention_days": 90},
    )

    client = TestClient(app)

    app.dependency_overrides[get_current_user] = _staff_user
    try:
        forbidden = client.get("/admin/analytics/dashboard")
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_user, None)

    app.dependency_overrides[get_current_user] = _admin_user
    try:
        ok = client.get("/admin/analytics/dashboard?days=30")
        assert ok.status_code == 200
        body = ok.json()
        assert body["overview"]["total_queries"] == 12
        assert body["overview"]["unique_users"] == 4
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_admin_controls_and_csv_export(monkeypatch):
    calls: list[tuple[str, tuple]] = []
    monkeypatch.setattr("app.routers.admin_router.export_query_logs_csv", lambda **_kw: "question,outcome\nhi,answered\n")
    monkeypatch.setattr("app.routers.admin_router.set_gap_status", lambda *args: calls.append(("gap", args)))
    monkeypatch.setattr("app.routers.admin_router.set_user_quota", lambda *args: calls.append(("quota", args)))
    monkeypatch.setattr("app.routers.admin_router.reset_user_daily_usage", lambda *args: calls.append(("reset", args)))
    monkeypatch.setattr("app.routers.admin_router.revoke_user_sessions", lambda *args: 2)
    monkeypatch.setattr("app.routers.admin_router.prune_old_query_logs", lambda days: 7)

    app.dependency_overrides[get_current_user] = _admin_user
    try:
        client = TestClient(app)

        csv_res = client.get("/admin/analytics/export?days=7")
        assert csv_res.status_code == 200
        assert "text/csv" in csv_res.headers["content-type"]
        assert "question,outcome" in csv_res.text

        r1 = client.post("/admin/controls/gap-status", json={"normalized_query": "how to cancel po", "status": "manual_updated", "admin_notes": "Added SOP"})
        assert r1.status_code == 200
        r2 = client.post("/admin/controls/quota", json={"email": "buyer@m-mines.com", "daily_limit": 100})
        assert r2.status_code == 200
        r3 = client.post("/admin/controls/quota/reset", json={"email": "buyer@m-mines.com"})
        assert r3.status_code == 200
        r4 = client.post("/admin/controls/session/revoke", json={"email": "buyer@m-mines.com"})
        assert r4.status_code == 200
        assert r4.json()["revoked_sessions"] == 2
        r5 = client.post("/admin/controls/logs/prune", json={"retention_days": 60})
        assert r5.status_code == 200
        assert r5.json()["deleted_rows"] == 7
        assert len(calls) == 3
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_chat_logs_query_telemetry(monkeypatch):
    logged: list[dict] = []
    monkeypatch.setattr("app.routers.chat_router.reserve_daily_query", lambda _e: (True, 1))
    monkeypatch.setattr(
        "app.routers.chat_router.answer_question",
        lambda _u, _q, **_kw: rag.ChatAnswer(
            answer="No matching purchase order records found.",
            sources=[],
            route_type="live_erp",
            target_doctype="Purchase Order",
            outcome="live_not_found",
        ),
    )
    monkeypatch.setattr("app.routers.chat_router.log_query_event", lambda **kw: logged.append(kw))

    app.dependency_overrides[get_current_user] = _staff_user
    try:
        client = TestClient(app)
        res = client.post("/chat", json={"question": "Show PO MMPO999999"})
        assert res.status_code == 200
        assert len(logged) == 1
        assert logged[0]["route_type"] == "live_erp"
        assert logged[0]["target_doctype"] == "Purchase Order"
        assert logged[0]["outcome"] == "live_not_found"
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_itadmin_email_has_admin_access_regardless_of_tier():
    itadmin = User(
        email="itadmin@m-mines.com",
        full_name="IT Admin",
        authority_level=3,
        erp_roles=["System Manager"],
        department="IT",
        auth_provider="mmos_sso",
    )
    assert analytics.is_admin_user(itadmin) is True
