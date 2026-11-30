from pathlib import Path
from io import BytesIO
from types import SimpleNamespace

import requests
from PIL import Image
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "ui" / "streamlit_app.py"


def _make_app() -> AppTest:
    return AppTest.from_file(str(APP_PATH), default_timeout=15)


def test_login_screen_renders_without_authentication():
    app = _make_app().run()

    assert not app.exception
    assert any(button.label == "Sign in" for button in app.button)
    assert any("Welcome back" in title.value for title in app.title)
    assert any("M-Mines" in item.value for item in app.markdown)


def test_authenticated_workspace_shows_session_conversations_and_sources():
    app = _make_app().run()
    app.session_state["token"] = "test-token"
    app.session_state["user"] = {
        "full_name": "Test User",
        "authority_level": 3,
        "erp_roles": ["Jr Associate procurement"],
    }
    app.session_state["conversations"] = [
        {
            "id": "test-conversation",
            "title": "Item group question",
            "messages": [
                {"role": "user", "content": "How many Item Groups can I access?"},
                {
                    "role": "assistant",
                    "content": "There are records visible to your account.",
                    "sources": [
                        {
                            "title": "Live Item Group records",
                            "source": "ERPNext Item Group",
                        }
                    ],
                    "pdf_references": [],
                    "missing_pdf_references": [],
                },
            ],
        }
    ]
    app.session_state["active_conversation_id"] = "test-conversation"
    app.run()

    assert not app.exception
    assert any(button.label == "Library" for button in app.button)
    assert any(button.label == "New chat" for button in app.button)
    assert any(caption.value == "ERPNext Item Group" for caption in app.caption)
    assert any("Jr Associate procurement" in caption.value for caption in app.caption)
    assert any("role labels and retrieved manual excerpts" in caption.value for caption in app.caption)


def test_authenticated_navigation_renders_explore_library_and_history():
    app = _make_app().run()
    app.session_state["token"] = "test-token"
    app.session_state["user"] = {
        "full_name": "Test User",
        "authority_level": 3,
        "erp_roles": [],
    }
    app.session_state["conversations"] = [
        {"id": "test-conversation", "title": "New conversation", "messages": []}
    ]
    app.session_state["active_conversation_id"] = "test-conversation"
    app.run()
    assert any("How can I" in item.value for item in app.markdown)
    assert any(button.label == "How do I create a Material Request?" for button in app.button)

    app.get_by_key("navigate-explore").click().run()
    assert not app.exception
    assert any(title.value == "Explore" for title in app.title)

    app.get_by_key("navigate-knowledge").click().run()
    assert not app.exception
    assert any(title.value == "Library" for title in app.title)

    app.get_by_key("navigate-history").click().run()
    assert not app.exception
    assert any(title.value == "History" for title in app.title)


def test_screenshot_attachment_is_sent_to_the_image_chat_endpoint(monkeypatch):
    calls = []

    def fake_post(url, *, data, files, headers, timeout):
        calls.append((url, data, files, headers, timeout))
        return SimpleNamespace(
            status_code=200,
            ok=True,
            json=lambda: {"answer": "Screenshot analyzed.", "sources": []},
            text="",
        )

    monkeypatch.setattr(requests, "post", fake_post)
    app = _make_app().run()
    app.session_state["token"] = "test-token"
    app.session_state["user"] = {
        "full_name": "Test User",
        "authority_level": 3,
    }
    app.session_state["conversations"] = [
        {"id": "test-conversation", "title": "New conversation", "messages": []}
    ]
    app.session_state["active_conversation_id"] = "test-conversation"
    app.run()

    image = Image.new("RGB", (2, 2), color=(20, 40, 60))
    image_buffer = BytesIO()
    image.save(image_buffer, format="PNG")
    image_bytes = image_buffer.getvalue()
    app.chat_input[0].upload("issue.png", image_bytes).run()

    assert not app.exception
    assert len(calls) == 1
    url, data, files, headers, timeout = calls[0]
    assert url.endswith("/chat/image")
    assert data["question"] == (
        "Please analyze the attached screenshot and explain the visible issue."
    )
    assert files["image"][0] == "issue.png"
    assert files["image"][1] == image_bytes
    assert files["image"][2] == "image/png"
    assert headers["Authorization"] == "Bearer test-token"
    assert timeout == 180
