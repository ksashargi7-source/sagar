import io
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.auth.jwt import get_current_user
from app.auth.models import User
from app.main import app
from app.services import erpnext_live, guardrails, rag


def _corporate_user(email: str = "buyer@m-mines.com") -> User:
    return User(
        email=email,
        full_name="Buyer User",
        authority_level=2,
        erp_roles=["Purchase User"],
        can_upload_docs=False,
    )


def _mmos_pin_user() -> User:
    return User(
        email="mm119@mmos.m-mines.in",
        full_name="MM119",
        authority_level=2,
        erp_roles=["MM OS User"],
        can_upload_docs=False,
    )


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise AssertionError(f"Unexpected HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


class _FakeSession:
    def __init__(self, handler):
        self._handler = handler
        self.calls: list[tuple[str, dict]] = []

    def get(self, url: str, params: dict | None = None, **_kwargs):
        self.calls.append((url, params or {}))
        return self._handler(url, params or {})

    def close(self) -> None:
        pass


def test_prompt_has_no_literal_placeholder_and_includes_history():
    messages = guardrails.build_prompt(
        "What about warehouse?",
        ["[source: sop.docx]\nSelect Set Target Warehouse."],
        user_roles=["Stock User"],
        history=[
            {"role": "user", "content": "How do I create a Material Request?"},
            {"role": "assistant", "content": "Open Stock > Material Request."},
        ],
    )
    system_prompt = messages[0]["content"]
    assert "Briefly explain what to do next." not in system_prompt
    assert "How do I create a Material Request?" in messages[1]["content"]
    assert "What about warehouse?" in messages[-1]["content"]


def test_prompt_omits_history_for_unrelated_standalone_question():
    messages = guardrails.build_prompt(
        "How do I create a PR?",
        ["[source: pr_sop.docx]\nOpen Buying > Purchase Receipt."],
        user_roles=["Purchase User"],
        history=[
            {"role": "user", "content": "How do I create a Material Request?"},
            {"role": "assistant", "content": "Open Stock > Material Request."},
        ],
    )
    user_prompt = messages[-1]["content"]
    assert "<recent_conversation>" not in user_prompt
    assert "Material Request" not in user_prompt
    assert "How do I create a PR?" in user_prompt


def test_live_bin_stock_lookup(monkeypatch):
    user = _corporate_user()
    fake_session = _FakeSession(
        lambda url, params: _FakeResponse(
            200,
            {
                "data": [
                    {
                        "item_code": "ITEM-001",
                        "warehouse": "Stores - MM",
                        "actual_qty": 42.0,
                        "projected_qty": 50.0,
                        "reserved_qty": 5.0,
                    }
                ]
            },
        )
    )
    monkeypatch.setattr(erpnext_live, "_open_user_session", lambda _u: fake_session)
    monkeypatch.setattr(
        erpnext_live,
        "get_settings",
        lambda: SimpleNamespace(erpnext_base_url="https://erp.example.invalid"),
    )

    result = rag.answer_question(user, "Check stock for ITEM-001")
    assert "ITEM-001" in result.answer
    assert "Stores - MM" in result.answer
    assert "42.0" in result.answer
    assert result.sources[0]["source"] == "ERPNext Bin"


def test_live_purchase_order_recent_and_owner_filtering(monkeypatch):
    corp_user = _corporate_user("arjun@m-mines.com")
    fake_session = _FakeSession(
        lambda url, params: _FakeResponse(
            200,
            {
                "data": [
                    {
                        "name": "MMPO252600056",
                        "supplier": "Alpha Minerals",
                        "status": "To Receive and Bill",
                        "transaction_date": "2026-12-01",
                        "grand_total": 125000.0,
                        "owner": "arjun@m-mines.com",
                    }
                ]
            },
        )
    )
    monkeypatch.setattr(erpnext_live, "_open_user_session", lambda _u: fake_session)
    monkeypatch.setattr(
        erpnext_live,
        "get_settings",
        lambda: SimpleNamespace(erpnext_base_url="https://erp.example.invalid"),
    )

    result = rag.answer_question(corp_user, "Show my recent Purchase Orders")
    assert "MMPO252600056" in result.answer
    assert "Alpha Minerals" in result.answer
    assert result.sources[0]["source"] == "ERPNext Purchase Order"
    assert '"owner", "=", "arjun@m-mines.com"' in fake_session.calls[0][1]["filters"]


def test_mmos_pin_user_gets_clear_message_for_my_purchase_orders(monkeypatch):
    pin_user = _mmos_pin_user()
    fake_session = _FakeSession(lambda url, params: _FakeResponse(200, {"data": []}))
    monkeypatch.setattr(erpnext_live, "_open_user_session", lambda _u: fake_session)
    monkeypatch.setattr(
        erpnext_live,
        "get_settings",
        lambda: SimpleNamespace(erpnext_base_url="https://erp.example.invalid"),
    )

    result = rag.answer_question(pin_user, "Show my recent Purchase Orders")
    assert "does not have a linked corporate ERPNext email" in result.answer
    assert len(fake_session.calls) == 0


def test_status_filtered_counts_and_material_request_defaults(monkeypatch):
    user = _corporate_user()
    fake_session = _FakeSession(
        lambda url, params: _FakeResponse(
            200,
            {
                "data": [
                    {"name": "MAT-MR-2026-00001", "status": "Pending"},
                    {"name": "BP-MR-2026-00000", "status": "Pending"},
                ]
            },
        )
    )
    monkeypatch.setattr(erpnext_live, "_open_user_session", lambda _u: fake_session)
    monkeypatch.setattr(
        erpnext_live,
        "get_settings",
        lambda: SimpleNamespace(erpnext_base_url="https://erp.example.invalid"),
    )

    assert guardrails.live_count_scope("How many Material Requests are there?") == "unsupported"
    count_result = rag.answer_question(user, "How many pending Material Requests are there?")
    assert "**2 pending Material Requests**" in count_result.answer

    mr_result = rag.answer_question(user, "Check Material Request MAT-MR-2026-00001 details")
    assert "MAT-MR-2026-00001" in mr_result.answer
    assert "Status: Pending" in mr_result.answer


def test_write_action_prepends_read_only_notice(monkeypatch):
    user = _corporate_user()
    monkeypatch.setattr(rag, "secure_search", lambda _u, _q: [])

    result = rag.answer_question(user, "Create a Material Request for 500kg aluminum")
    assert "Read-Only Notice" in result.answer
    assert "cannot create, update, approve, or submit records" in result.answer


def test_stt_sanitizes_elevenlabs_errors_and_chat_forwards_history(monkeypatch):
    user = _corporate_user()
    captured: dict = {}

    def _fake_answer(u, q, **kwargs):
        captured["question"] = q
        captured["history"] = kwargs.get("history")
        return rag.ChatAnswer("Test reply", [])

    monkeypatch.setattr("app.routers.chat_router.answer_question", _fake_answer)
    monkeypatch.setattr("app.routers.chat_router.reserve_daily_query", lambda _email: (True, 1))
    monkeypatch.setattr(
        "app.routers.chat_router.speech_to_text",
        lambda _file: (_ for _ in ()).throw(
            RuntimeError("status_code: 400, headers: {'secret': 'xyz'}, body: {'detail': 'invalid_audio'}")
        ),
    )

    app.dependency_overrides[get_current_user] = lambda: user
    try:
        client = TestClient(app)
        chat_res = client.post(
            "/chat",
            json={
                "question": "What about warehouse?",
                "history": [{"role": "user", "content": "How do I create an MR?"}],
            },
        )
        assert chat_res.status_code == 200
        assert captured["history"] == [{"role": "user", "content": "How do I create an MR?"}]

        stt_res = client.post(
            "/chat/stt",
            files={"audio": ("bad.wav", io.BytesIO(b"not-audio"), "audio/wav")},
        )
        assert stt_res.status_code == 400
        assert "secret" not in stt_res.text
        assert "headers" not in stt_res.text
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_format_markdown_steps_preserves_menu_paths_and_sections():
    from ui.chat_components import format_markdown_steps

    raw = (
        "### Purchase Material Request\n"
        "1. Open Stock > Material Request > Add Material Request.\n"
        "2. Set the purpose to Purchase.\n"
        "### Material Transfer\n"
        "1. Open Stock > Material Request > Add Material Request.\n"
        "2. Set the purpose to Material Transfer."
    )
    formatted = format_markdown_steps(raw)
    assert "Add Material Request." in formatted
    assert "\n   - Request." not in formatted
    assert "### Purchase Material Request" in formatted
    assert "### Material Transfer" in formatted


def test_troubleshooting_question_does_not_trigger_live_item_dump():
    q = "in purchased order i am not able to find the material request to get item from"
    assert guardrails.needs_live_item_lookup(q) is False
    assert guardrails.live_doctype_target(q) is None
    assert guardrails.live_list_scope(q) is None
