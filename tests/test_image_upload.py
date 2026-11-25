from base64 import b64encode
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers

from app.auth.models import User
from app.routers import chat_router


def _allow_test_query(email: str) -> tuple[bool, int]:
    assert email == "employee@example.invalid"
    return True, 1


def _png_bytes() -> bytes:
    image = Image.new("RGB", (2, 2), color=(20, 40, 60))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _upload(content: bytes, content_type: str = "image/png") -> UploadFile:
    return UploadFile(
        file=BytesIO(content),
        filename="screenshot.png",
        headers=Headers({"content-type": content_type}),
    )


def test_chat_image_validates_and_forwards_screenshot(monkeypatch):
    screenshot = _png_bytes()
    captured = {}
    monkeypatch.setattr(chat_router, "reserve_daily_query", _allow_test_query)

    def fake_answer(_user, question, *, image_data_url=None):
        captured.update(user=_user, question=question, image_data_url=image_data_url)
        return SimpleNamespace(
            answer="Screenshot analyzed.",
            sources=[],
            blocked=False,
        )

    monkeypatch.setattr(chat_router, "answer_question", fake_answer)
    user = User(
        email="employee@example.invalid",
        full_name="Employee",
        authority_level=3,
    )
    response = chat_router.chat_with_image(
        image=_upload(screenshot),
        question="  What is shown?  ",
        user=user,
    )

    assert response.answer == "Screenshot analyzed."
    assert captured["user"] == user
    assert captured["question"] == "What is shown?"
    assert captured["image_data_url"] == (
        f"data:image/png;base64,{b64encode(screenshot).decode('ascii')}"
    )


def test_chat_image_uses_default_question_when_only_image_is_submitted(monkeypatch):
    monkeypatch.setattr(chat_router, "reserve_daily_query", _allow_test_query)
    captured = {}

    def fake_answer(_user, question, *, image_data_url=None):
        assert _user.email == "employee@example.invalid"
        captured.update(question=question, has_image=bool(image_data_url))
        return SimpleNamespace(answer="Analyzed.", sources=[], blocked=False)

    monkeypatch.setattr(chat_router, "answer_question", fake_answer)
    user = User(
        email="employee@example.invalid",
        full_name="Employee",
        authority_level=3,
    )

    chat_router.chat_with_image(image=_upload(_png_bytes()), question="", user=user)

    assert captured["question"] == (
        "Please analyze the attached screenshot and explain the visible issue."
    )
    assert captured["has_image"]


def test_image_upload_rejects_invalid_and_oversized_files():
    with pytest.raises(HTTPException) as invalid:
        chat_router._image_data_url(_upload(b"not an image"))
    assert invalid.value.status_code == 415

    with pytest.raises(HTTPException) as oversized:
        chat_router._image_data_url(
            _upload(b"x" * (chat_router.MAX_IMAGE_BYTES + 1))
        )
    assert oversized.value.status_code == 413


def test_image_upload_rejects_mime_mismatch_and_oversized_dimensions(monkeypatch):
    screenshot = _png_bytes()
    with pytest.raises(HTTPException) as mismatched:
        chat_router._image_data_url(_upload(screenshot, "image/jpeg"))
    assert mismatched.value.status_code == 415

    monkeypatch.setattr(chat_router, "MAX_IMAGE_PIXELS", 3)
    with pytest.raises(HTTPException) as oversized:
        chat_router._image_data_url(_upload(screenshot))
    assert oversized.value.status_code == 413
