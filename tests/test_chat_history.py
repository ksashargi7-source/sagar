from fastapi.testclient import TestClient

from app.auth.jwt import get_current_user
from app.auth.models import User
from app.main import app
from app.services import chat_history, rag


def _user() -> User:
    return User(
        email="mm119@mmos.m-mines.in",
        full_name="Employee MM119",
        authority_level=2,
        erp_roles=["MM OS User"],
        department="Stores",
        auth_provider="mmos",
        employee_code="MM119",
    )


def test_compact_title_and_sources():
    title = chat_history._compact_title("   How   do I   create a Material Request   in ERPNext?  ")
    assert title == "How do I create a Material Request in ERPNext?"

    long_title = chat_history._compact_title("a" * 100)
    assert len(long_title) == 60
    assert long_title.endswith("...")

    sources = chat_history._compact_sources([
        {"source": "Manual-01.docx", "title": "Material Request", "authority_level": 3, "extra_blob": "ignored"}
    ])
    assert sources == [{"source": "Manual-01.docx", "title": "Material Request", "authority_level": 3}]


def test_chat_persists_turn_and_history_endpoints(monkeypatch):
    appended: list[dict] = []
    monkeypatch.setattr("app.routers.chat_router.reserve_daily_query", lambda _e: (True, 1))
    monkeypatch.setattr("app.routers.chat_router.log_query_event", lambda **_kw: None)
    monkeypatch.setattr(
        "app.routers.chat_router.answer_question",
        lambda _u, _q, **_kw: rag.ChatAnswer(
            answer="Open Stock > Material Request.",
            sources=[{"source": "Manual-01.docx", "title": "MR Manual", "authority_level": 3}],
        ),
    )
    monkeypatch.setattr("app.routers.chat_router.append_turn", lambda **kw: appended.append(kw))
    monkeypatch.setattr(
        "app.routers.chat_router.list_user_conversations",
        lambda email, limit=25: [
            {
                "id": "conv-1",
                "title": "How to create MR?",
                "updated_at": "2026-12-16T12:00:00+00:00",
                "messages": [{"role": "user", "content": "How to create MR?", "sources": []}],
            }
        ],
    )
    monkeypatch.setattr("app.routers.chat_router.delete_user_conversation", lambda email, cid: cid == "conv-1")

    app.dependency_overrides[get_current_user] = _user
    try:
        client = TestClient(app)
        res = client.post(
            "/chat",
            json={"question": "How to create MR?", "conversation_id": "conv-1"},
        )
        assert res.status_code == 200
        assert len(appended) == 1
        assert appended[0]["user_email"] == "mm119@mmos.m-mines.in"
        assert appended[0]["conversation_id"] == "conv-1"

        hist = client.get("/chat/history")
        assert hist.status_code == 200
        body = hist.json()
        assert body["retention_days"] == 10
        assert len(body["conversations"]) == 1
        assert body["conversations"][0]["id"] == "conv-1"

        deleted = client.delete("/chat/history/conv-1")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True
    finally:
        app.dependency_overrides.pop(get_current_user, None)
