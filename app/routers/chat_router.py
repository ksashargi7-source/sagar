import base64
from io import BytesIO
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from ..auth.jwt import get_current_user
from ..auth.models import User
from ..config import get_settings
from ..services.analytics import log_query_event
from ..services.chat_history import (
    append_turn,
    delete_user_conversation,
    list_user_conversations,
)
from ..services.database import reserve_daily_query
from ..services.erpnext_live import ERPNextLiveError, ERPNextPermissionError
from ..services.erpnext_sessions import ERPNextSessionError
from ..services.rag import answer_question
from ..services.voice import speech_to_text, text_to_speech_stream

router = APIRouter(prefix="/chat", tags=["chat"])
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
IMAGE_FORMATS = {"image/png": "PNG", "image/jpeg": "JPEG"}


class ChatHistoryMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[ChatHistoryMessage] = Field(default_factory=list, max_length=12)
    conversation_id: str | None = Field(default=None, max_length=64)


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    voice_id: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[dict]
    blocked: bool = False


def _image_data_url(image: UploadFile) -> str:
    expected_format = IMAGE_FORMATS.get(image.content_type or "")
    if expected_format is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Only PNG and JPEG screenshots are supported.",
        )
    if image.size is not None and image.size > MAX_IMAGE_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Screenshot exceeds the 5 MB upload limit.",
        )

    image_bytes = image.file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Screenshot exceeds the 5 MB upload limit.",
        )
    try:
        with Image.open(BytesIO(image_bytes)) as decoded:
            if decoded.format != expected_format:
                raise HTTPException(
                    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Image content does not match its declared file type.",
                )
            if decoded.width * decoded.height > MAX_IMAGE_PIXELS:
                raise HTTPException(
                    status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Screenshot dimensions are too large to process.",
                )
            decoded.verify()
    except (
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        UnidentifiedImageError,
        ValueError,
    ) as exc:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The uploaded file is not a valid PNG or JPEG image.",
        ) from exc

    encoded = base64.b64encode(image_bytes).decode("ascii")
    return f"data:{image.content_type};base64,{encoded}"


def _run_chat(
    user: User,
    question: str,
    image_data_url: str | None = None,
    history: list[dict[str, str]] | None = None,
    conversation_id: str | None = None,
) -> ChatResponse:
    allowed, _ = reserve_daily_query(user.email)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily query quota reached ({get_settings().daily_query_limit}).",
        )
    started = time.perf_counter()
    try:
        kwargs: dict = {}
        if image_data_url is not None:
            kwargs["image_data_url"] = image_data_url
        if history:
            kwargs["history"] = history
        result = answer_question(user, question, **kwargs)
    except ERPNextSessionError as exc:
        log_query_event(
            user=user,
            question=question,
            route_type="live_erp",
            outcome="erp_unavailable",
            latency_ms=int((time.perf_counter() - started) * 1000),
            has_image=image_data_url is not None,
        )
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except ERPNextPermissionError as exc:
        log_query_event(
            user=user,
            question=question,
            route_type="live_erp",
            outcome="erp_unavailable",
            latency_ms=int((time.perf_counter() - started) * 1000),
            has_image=image_data_url is not None,
        )
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ERPNextLiveError as exc:
        log_query_event(
            user=user,
            question=question,
            route_type="live_erp",
            outcome="erp_unavailable",
            latency_ms=int((time.perf_counter() - started) * 1000),
            has_image=image_data_url is not None,
        )
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except RuntimeError as exc:
        log_query_event(
            user=user,
            question=question,
            route_type="image_rag" if image_data_url else "manual_rag",
            outcome="llm_error",
            latency_ms=int((time.perf_counter() - started) * 1000),
            has_image=image_data_url is not None,
        )
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    top_source = str(result.sources[0].get("source", "")) if result.sources else ""
    top_score = result.sources[0].get("score") if result.sources else None
    route_type = getattr(result, "route_type", "image_rag" if image_data_url else "manual_rag")
    target_doctype = getattr(result, "target_doctype", "")
    outcome = getattr(result, "outcome", "guardrail_blocked" if result.blocked else "answered")
    log_query_event(
        user=user,
        question=question,
        route_type=route_type,
        target_doctype=target_doctype,
        outcome=outcome,
        source_count=len(result.sources),
        top_source=top_source,
        top_score=float(top_score) if isinstance(top_score, (int, float)) else None,
        latency_ms=int((time.perf_counter() - started) * 1000),
        has_image=image_data_url is not None,
    )
    if conversation_id:
        append_turn(
            user_email=user.email,
            conversation_id=conversation_id,
            question=question,
            answer=result.answer,
            sources=result.sources,
            has_image=image_data_url is not None,
        )
    return ChatResponse(answer=result.answer, sources=result.sources, blocked=result.blocked)


@router.post("", response_model=ChatResponse)
def chat(request: ChatRequest, user: User = Depends(get_current_user)) -> ChatResponse:
    history = [{"role": item.role, "content": item.content} for item in request.history]
    return _run_chat(
        user,
        request.question,
        history=history,
        conversation_id=request.conversation_id,
    )


@router.post("/image", response_model=ChatResponse)
def chat_with_image(
    image: UploadFile = File(...),
    question: str = Form(default="", max_length=4000),
    conversation_id: str = Form(default="", max_length=64),
    user: User = Depends(get_current_user),
) -> ChatResponse:
    question = question.strip() or (
        "Please analyze the attached screenshot and explain the visible issue."
    )
    conv_id = conversation_id.strip() if isinstance(conversation_id, str) else ""
    return _run_chat(
        user,
        question,
        _image_data_url(image),
        conversation_id=conv_id or None,
    )


@router.get("/history")
def get_chat_history(
    limit: int = 25,
    user: User = Depends(get_current_user),
) -> dict:
    return {
        "conversations": list_user_conversations(user.email, limit=limit),
        "retention_days": get_settings().chat_history_retention_days,
    }


@router.delete("/history/{conversation_id}")
def remove_chat_history(
    conversation_id: str,
    user: User = Depends(get_current_user),
) -> dict:
    return {
        "status": "ok",
        "deleted": delete_user_conversation(user.email, conversation_id),
    }


@router.post("/tts")
def generate_speech(
    request: TTSRequest,
    user: User = Depends(get_current_user),
):
    try:
        stream = text_to_speech_stream(request.text, voice_id=request.voice_id)
        return StreamingResponse(stream, media_type="audio/mpeg")
    except Exception as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voice synthesis service is temporarily unavailable.",
        ) from exc


@router.post("/stt")
def transcribe_speech(
    audio: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    try:
        text = speech_to_text(audio.file)
        return {"text": text}
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        msg = str(exc).lower()
        if status_code == 400 or "invalid" in msg or "corrupt" in msg or "audio" in msg:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Could not transcribe audio. Please upload a valid audio recording.",
            ) from exc
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Speech transcription service is temporarily unavailable.",
        ) from exc
