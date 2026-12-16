import base64
from html import escape
from io import BytesIO
import mimetypes
import os
from pathlib import Path
import re
import sys
from typing import Any
from urllib.parse import quote
from uuid import uuid4

# Ensure project root is in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import requests
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, UnidentifiedImageError

from app.config import get_settings

try:
    from ui.admin_dashboard import render_admin_dashboard
    from ui.db_manager import render_database_panel
except ImportError:
    from admin_dashboard import render_admin_dashboard
    from db_manager import render_database_panel

API = os.getenv("RAG_API_URL", "http://localhost:8000").rstrip("/")
MMOS_PORTAL_URL = os.getenv("MMOS_BASE_URL", "https://m-mines.in").rstrip("/")
APP_NAME = "M-Mines ERP Copilot"
SUGGESTIONS = (
    "Search for an item by name",
    "How do I create a Material Request?",
    "How many Item Groups can I access?",
)


try:
    from ui.styles import (
        ASSISTANT_AVATAR,
        LOGO_PATH,
        _inject_custom_css,
        _logo_data_url,
        _logo_img_html,
    )
    from ui.chat_components import (
        format_markdown_steps as _format_markdown_steps,
        render_chat_entry,
        render_pdf_references as _render_pdf_references,
        render_source_list as _render_source_list,
    )
except ImportError:
    from styles import (
        ASSISTANT_AVATAR,
        LOGO_PATH,
        _inject_custom_css,
        _logo_data_url,
        _logo_img_html,
    )
    from chat_components import (
        format_markdown_steps as _format_markdown_steps,
        render_chat_entry,
        render_pdf_references as _render_pdf_references,
        render_source_list as _render_source_list,
    )

def _new_conversation() -> dict[str, Any]:
    return {"id": uuid4().hex, "title": "New conversation", "messages": []}


def _initialize_session() -> None:
    defaults = {
        "token": None,
        "user": None,
        "page": "chat",
        "conversation_search": "",
        "pending_question": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    if "conversations" not in st.session_state:
        messages = st.session_state.pop("history", [])
        conversation = _new_conversation()
        conversation["messages"] = messages
        st.session_state.conversations = [conversation]
        st.session_state.active_conversation_id = conversation["id"]
    elif not st.session_state.conversations:
        conversation = _new_conversation()
        st.session_state.conversations = [conversation]
        st.session_state.active_conversation_id = conversation["id"]

    if not any(
        conversation["id"] == st.session_state.get("active_conversation_id")
        for conversation in st.session_state.conversations
    ):
        st.session_state.active_conversation_id = st.session_state.conversations[0]["id"]


def _active_conversation() -> dict[str, Any]:
    return next(
        conversation
        for conversation in st.session_state.conversations
        if conversation["id"] == st.session_state.active_conversation_id
    )


def _conversation_title(conversation: dict[str, Any]) -> str:
    for message in conversation["messages"]:
        if message["role"] == "user":
            title = " ".join(message["content"].split())
            return title if len(title) <= 42 else f"{title[:39].rstrip()}..."
    return "New conversation"


def _sources_from_messages(messages: list[dict[str, Any]]) -> list[dict[str, str]]:
    sources: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for message in messages:
        for source in message.get("sources", []):
            source_name = source["source"]
            title = source["title"]
            key = (source_name, title)
            if key not in seen:
                seen.add(key)
                sources.append({"source": source_name, "title": title})
    return sources


def _is_previewable_image(image_bytes: bytes, mime_type: str) -> bool:
    expected_format = {"image/png": "PNG", "image/jpeg": "JPEG"}.get(mime_type)
    if expected_format is None:
        return False
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            if (
                image.format != expected_format
                or image.width * image.height > 20_000_000
            ):
                return False
            image.verify()
    except (
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        UnidentifiedImageError,
        ValueError,
    ):
        return False
    return True


def _render_brand() -> None:
    logo_html = _logo_img_html(
        34,
        "border: 1.5px solid rgba(16, 163, 127, 0.4); box-shadow: 0 2px 8px rgba(0,0,0,0.25); flex-shrink: 0;",
    )
    st.markdown(
        f"""
        <div style="display: flex; align-items: center; gap: 10px; padding: 0.15rem 0 0.35rem 0;">
            {logo_html}
            <div style="display: flex; flex-direction: column; line-height: 1.2;">
                <span style="font-weight: 700; font-size: 1.05rem; letter-spacing: -0.02em; color: #ececec;">M-Mines</span>
                <span style="font-size: 0.74rem; color: #8e8ea0;">ERP Operations</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_assistant_badge(*, centered: bool = False) -> None:
    logo_html = _logo_img_html(16)
    wrapper_style = "display: flex; justify-content: center; width: 100%;" if centered else ""
    badge = (
        f'<div style="display: inline-flex; align-items: center; gap: 7px; padding: 5px 12px; '
        f'border-radius: 9999px; background: rgba(16,163,127,0.12); border: 1px solid rgba(16,163,127,0.32); '
        f'color: #10a37f; font-size: 0.78rem; font-weight: 600; margin-bottom: 0.65rem;">'
        f'{logo_html}<span>MiniMines ERP Copilot</span>'
        f'</div>'
    )
    html = f'<div style="{wrapper_style}">{badge}</div>' if centered else badge
    st.markdown(html, unsafe_allow_html=True)


def _first_name() -> str:
    full_name = str(st.session_state.user.get("full_name") or "").strip()
    return escape(full_name.split()[0]) if full_name else "there"


def _render_hero_orb() -> None:
    data_url = _logo_data_url()
    inner = (
        f'<img src="{data_url}" alt="MiniMines logo" '
        f'style="width: 100%; height: 100%; border-radius: 50%; object-fit: cover;" />'
        if data_url
        else '<span style="font-weight: 700; font-size: 1rem; color: #ffffff;">MM</span>'
    )
    st.markdown(
        f"""
        <div style="display: flex; align-items: center; justify-content: center; margin-top: 1.25rem; margin-bottom: 0.5rem;">
            <div style="width: 48px; height: 48px; border-radius: 50%; background: #ffffff; padding: 2px; border: 1.5px solid rgba(16, 163, 127, 0.45); display: flex; align-items: center; justify-content: center; box-shadow: 0 2px 12px rgba(0, 0, 0, 0.25);">
                {inner}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_chat_entry(entry: dict[str, Any], key_prefix: str) -> None:
    render_chat_entry(
        entry,
        key_prefix,
        api_url=API,
        assistant_avatar=ASSISTANT_AVATAR,
    )


def _load_persisted_conversations(token: str) -> list[dict[str, Any]]:
    try:
        response = requests.get(
            f"{API}/chat/history",
            params={"limit": 25},
            headers={"Authorization": f"Bearer {token}"},
            timeout=10,
        )
        if response.ok:
            items = response.json().get("conversations", [])
            if isinstance(items, list):
                return [c for c in items if isinstance(c, dict) and c.get("id")]
    except requests.RequestException:
        pass
    return []


def _complete_login(body: dict[str, Any]) -> None:
    st.session_state.token = body["access_token"]
    st.session_state.user = body["user"]
    fresh = _new_conversation()
    saved = _load_persisted_conversations(body["access_token"])
    st.session_state.conversations = [fresh, *saved]
    st.session_state.active_conversation_id = fresh["id"]
    st.session_state.page = "chat"
    st.rerun()


def _submit_login(endpoint: str, payload: dict[str, str], rejection_message: str) -> None:
    try:
        response = requests.post(f"{API}{endpoint}", json=payload, timeout=30)
        if response.ok:
            _complete_login(response.json())
        elif response.status_code in (401, 403):
            detail = ""
            try:
                detail = response.json().get("detail", "")
            except ValueError:
                pass
            st.error(detail or rejection_message)
        else:
            st.error(f"Sign-in failed ({response.status_code}): {response.text}")
    except requests.RequestException as exc:
        st.error(f"Cannot reach the ERP Support API at {API}: {exc}")


def _consume_mmos_redirect() -> None:
    if st.session_state.user:
        return
    raw_code = st.query_params.get("mmos_code")
    code = raw_code[0] if isinstance(raw_code, list) else raw_code
    if not code:
        return
    st.query_params.clear()
    try:
        response = requests.post(
            f"{API}/auth/mmos/redeem",
            json={"code": code},
            timeout=15,
        )
        if response.ok:
            _complete_login(response.json())
        else:
            st.session_state["mmos_login_error"] = (
                "MM OS sign-in link expired or was already used. Please launch again from MM OS or sign in below."
            )
    except requests.RequestException as exc:
        st.session_state["mmos_login_error"] = f"Cannot reach the ERP Support API at {API}: {exc}"


def _render_login() -> None:
    with st.sidebar:
        _render_brand()
        st.caption("Your ERPNext operations workspace")

    login_columns = st.columns([1, 2.2, 1])
    with login_columns[1]:
        st.markdown("<div style='height: 3.5vh;'></div>", unsafe_allow_html=True)
        _render_assistant_badge(centered=True)
        st.title("Welcome back", text_alignment="center")
        st.markdown(
            """
            <div style="text-align: center; margin-top: -0.35rem; margin-bottom: 1.35rem;">
                <p style="color: #b4b4b4; font-size: 0.94rem; margin: 0 0 0.25rem 0;">
                    Sign in with MM OS or your ERPNext account to continue.
                </p>
                <p style="color: #8e8ea0; font-size: 0.82rem; margin: 0;">
                    Live ERPNext records, SOP workflows, and screenshot troubleshooting.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        mmos_error = st.session_state.pop("mmos_login_error", None)
        if mmos_error:
            st.error(mmos_error)
        with st.container(border=True):
            tab_mmos, tab_erp = st.tabs(["MM OS SSO", "ERPNext Sign in"])
            with tab_mmos:
                st.markdown(
                    f"Sign in on **[MM OS]({MMOS_PORTAL_URL})** (via Google or PIN) and click the **ERP Support** tile to open this assistant automatically."
                )
                st.caption(
                    "Note: MM OS blocks external apps from submitting employee PINs directly for security."
                )
                st.link_button(
                    "Open MM OS Portal (SSO)",
                    MMOS_PORTAL_URL,
                    type="primary",
                    width="stretch",
                )
                with st.expander("Or paste an MM OS service token"):
                    with st.form("login-mmos-token", enter_to_submit=False, border=False):
                        mmos_token = st.text_input(
                            "MM OS service token",
                            type="password",
                            placeholder="eyJ...",
                        )
                        token_submitted = st.form_submit_button(
                            "Sign in with MM OS Token",
                            width="stretch",
                        )
                    if token_submitted:
                        _submit_login(
                            "/auth/mmos/token",
                            {"token": mmos_token},
                            "MM OS rejected the service token. Launch the tile again from MM OS.",
                        )
            with tab_erp:
                with st.form("login-erpnext", enter_to_submit=False, border=False):
                    email = st.text_input("ERPNext email", autocomplete="email")
                    password = st.text_input(
                        "ERPNext password",
                        type="password",
                        autocomplete="current-password",
                    )
                    erp_submitted = st.form_submit_button(
                        "Sign in",
                        type="primary",
                        width="stretch",
                    )
                if erp_submitted:
                    _submit_login(
                        "/auth/login",
                        {"email": email, "password": password},
                        "ERPNext rejected the sign-in. Check your email and password, "
                        "or contact your ERPNext administrator if they are correct.",
                    )
    st.stop()


def _render_sidebar() -> None:
    with st.sidebar:
        _render_brand()
        st.caption("Permission-aware ERPNext support")

        st.markdown("<div style='height: 0.5rem;'></div>", unsafe_allow_html=True)

        if st.button(
            "New chat",
            icon=":material/add:",
            type="primary",
            width="stretch",
            key="new-conversation",
        ):
            conversation = _new_conversation()
            st.session_state.conversations.insert(0, conversation)
            st.session_state.active_conversation_id = conversation["id"]
            st.session_state.page = "chat"
            st.session_state.pending_question = None
            st.rerun()

        st.text_input(
            "Search history",
            placeholder="Search chats...",
            label_visibility="collapsed",
            key="conversation_search",
        )

        st.caption("Workspace")
        nav_items = [
            ("chat", "Home", ":material/chat:"),
            ("explore", "Explore", ":material/explore:"),
            ("knowledge", "Library", ":material/menu_book:"),
            ("history", "History", ":material/history:"),
            ("database", "Database", ":material/database:"),
        ]
        current_user = st.session_state.user or {}
        admin_emails = {e.strip().lower() for e in get_settings().admin_emails if e.strip()}
        is_admin = (
            current_user.get("authority_level") == 1
            or str(current_user.get("email") or "").strip().lower() in admin_emails
        )
        if is_admin:
            nav_items.append(("analytics", "Analytics", ":material/analytics:"))
        navigation = tuple(nav_items)
        for row_start in range(0, len(navigation), 2):
            columns = st.columns(2, gap="small")
            for column, (page, label, icon) in zip(
                columns, navigation[row_start : row_start + 2]
            ):
                with column:
                    if st.button(
                        label,
                        icon=icon,
                        type=(
                            "primary"
                            if st.session_state.page == page
                            else "secondary"
                        ),
                        width="stretch",
                        key=f"navigate-{page}",
                    ):
                        st.session_state.page = page
                        st.rerun()

        st.caption("Recent chats (saved 10 days)")
        query = st.session_state.conversation_search.strip().casefold()
        visible_conversations = [
            conversation
            for conversation in st.session_state.conversations
            if not query or query in _conversation_title(conversation).casefold()
        ]
        if not visible_conversations:
            st.caption("No matching conversations.")
        for conversation in visible_conversations[:8]:
            is_active = conversation["id"] == st.session_state.active_conversation_id
            if st.button(
                _conversation_title(conversation),
                type="primary" if is_active else "secondary",
                width="stretch",
                key=f"conversation-{conversation['id']}",
            ):
                st.session_state.active_conversation_id = conversation["id"]
                st.session_state.page = "chat"
                st.rerun()

        st.markdown("<div style='flex-grow: 1;'></div>", unsafe_allow_html=True)

        user = st.session_state.user or {}
        display_name = escape(str(user.get("full_name") or "Signed-in user"))
        initials = "".join([part[0] for part in display_name.split()[:2]]).upper() or "U"
        tier = user.get("authority_level", 3)

        st.markdown(
            f"""
            <div class="user-profile-card">
                <div class="user-avatar">{initials}</div>
                <div class="user-info">
                    <span class="user-name">{display_name}</span>
                    <span class="user-badge">Tier {tier} Access</span>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        with st.expander("Session details", expanded=False):
            if user.get("auth_provider") == "mmos":
                emp_label = user.get("employee_code") or user.get("email", "")
                st.caption(f"Signed in via MM OS ({emp_label})")
            role_labels = user.get("erp_roles") or []
            st.caption(
                "ERPNext roles at sign-in: "
                + (", ".join(role_labels) if role_labels else "none returned")
            )
            st.caption(f"Manual access tier {user['authority_level']} | mapped by the server")
            st.caption(
                "Live reads use your ERPNext permissions. Sign out and back in after "
                "role changes; this assistant does not perform writes."
            )

        if st.button(
            "Log out",
            icon=":material/logout:",
            width="stretch",
            key="logout-button",
        ):
            try:
                logout_response = requests.post(
                    f"{API}/auth/logout",
                    headers={"Authorization": f"Bearer {st.session_state.token}"},
                    timeout=10,
                )
                logout_response.raise_for_status()
            except requests.RequestException as exc:
                st.warning(f"Could not confirm server-side logout: {exc}")
            finally:
                st.session_state.token = None
                st.session_state.user = None
                st.session_state.conversations = []
                st.session_state.pending_question = None
                st.session_state.page = "chat"
            redirect_url = escape(MMOS_PORTAL_URL)
            components.html(
                f'<script>window.top.location.href = "{redirect_url}";</script>',
                height=0,
            )
            st.markdown(f"Signed out. Redirecting to [MM OS]({redirect_url})...")
            st.stop()


def _render_chat(conversation: dict[str, Any]) -> None:
    has_messages = bool(conversation.get("messages"))

    # Top Control Bar: Branded Workspace Header & Live Voice Toggle
    col_mode_info, col_mode_toggle = st.columns([2.2, 1], vertical_alignment="center")
    with col_mode_info:
        logo_html = _logo_img_html(22)
        st.markdown(
            f"""<div class="top-copilot-bar">
                {logo_html}
                <span style="font-weight: 600; font-size: 0.96rem; color: #ececec;">ERP Operations Copilot</span>
                <span style="font-size: 0.72rem; background: rgba(16,163,127,0.14); color: #10a37f; padding: 2px 9px; border-radius: 9999px; border: 1px solid rgba(16,163,127,0.28);">
                    Voice Ready · Indian English
                </span>
            </div>""",
            unsafe_allow_html=True,
        )
    with col_mode_toggle:
        voice_call_active = st.toggle(
            "🎙️ 1-on-1 Voice Call",
            value=st.session_state.get("voice_call_mode", False),
            key=f"voice_mode_toggle_{conversation['id']}",
            help="Toggle between standard text/voice chat and a live 1-on-1 voice conversation with an ERP expert",
        )
        st.session_state.voice_call_mode = voice_call_active

    if voice_call_active:
        voice_avatar_html = _logo_img_html(54) or "🎙️"
        st.markdown(
            f"""
            <div class="voice-call-container">
                <div class="voice-call-avatar">{voice_avatar_html}</div>
                <div class="voice-call-status">🟢 Live Consultation Active</div>
                <h3 style="margin: 0.25rem 0 0.4rem 0; font-size: 1.25rem; color: #ffffff;">ERP Specialist Live Voice</h3>
                <p style="font-size: 0.85rem; color: #9ca3af; margin: 0 auto; max-width: 520px;">
                    Speak your question below. The specialist answers in Indian female voice with live step-by-step guidance.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    elif not has_messages:
        _render_hero_orb()
        st.markdown(
            """
            <div class="home-hero-wrap">
                <div class="home-hero-title">How can I help today?</div>
                <p class="home-hero-subtitle">
                    ERPNext workflows, live stock &amp; items, or screenshot troubleshooting.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        prompt_cols = st.columns(3, gap="small")
        for index, (col, suggestion) in enumerate(zip(prompt_cols, SUGGESTIONS)):
            with col:
                if st.button(
                    suggestion,
                    key=f"home-suggestion-{conversation['id']}-{index}",
                    type="secondary",
                    width="stretch",
                ):
                    _select_suggestion(suggestion)
        st.markdown("<div style='height: 2rem;'></div>", unsafe_allow_html=True)

    if has_messages:
        for index, entry in enumerate(conversation["messages"]):
            _render_chat_entry(entry, f"chat-{conversation['id']}-{index}")

    st.caption(
        "Your ERPNext role labels and retrieved manual excerpts are sent to the "
        "configured response model; submitted screenshots are also sent to its "
        "vision model. Live ERPNext records are not sent. Redact passwords and "
        "API keys before uploading."
    )

    placeholder_text = (
        "🎙️ Live Call Active: Speak to ERP Specialist or type..."
        if voice_call_active
        else "Ask anything about ERPNext, upload screenshot, or tap mic to speak..."
    )

    submission = st.chat_input(
        placeholder_text,
        accept_file=True,
        file_type=["png", "jpg", "jpeg"],
        accept_audio=True,
        audio_sample_rate=16000,
        max_upload_size=5,
        max_chars=4000,
        key=f"chat-input-{conversation['id']}",
    )
    uploaded_image = None
    question = ""

    if isinstance(submission, str):
        question = submission.strip()
    elif submission is not None:
        # 1. Process microphone audio recorded directly inside the chat input bar
        if hasattr(submission, "audio") and submission.audio is not None:
            with st.spinner("🎙️ Transcribing voice in real-time with ElevenLabs..."):
                try:
                    stt_response = requests.post(
                        f"{API}/chat/stt",
                        files={"audio": ("voice.wav", submission.audio.getvalue(), "audio/wav")},
                        headers={"Authorization": f"Bearer {st.session_state.token}"},
                        timeout=30,
                    )
                    if stt_response.ok:
                        spoken_text = stt_response.json().get("text", "").strip()
                        if spoken_text:
                            question = spoken_text
                    else:
                        st.caption("Speech transcription failed.")
                except requests.RequestException as err:
                    st.caption(f"Speech transcription error: {err}")

        # 2. Process typed message
        if not question and hasattr(submission, "text") and submission.text:
            question = (submission.text or "").strip()

        # 3. Process attached image
        if hasattr(submission, "files") and submission.files:
            uploaded_image = submission.files[0]

    if not question:
        question = st.session_state.pop("pending_question", None) or ""
    if uploaded_image is not None and not question:
        question = "Please analyze the attached screenshot and explain the visible issue."

    if question:
        user_entry: dict[str, Any] = {"role": "user", "content": question}
        image_bytes = None
        image_mime_type = "application/octet-stream"
        if uploaded_image is not None:
            image_bytes = uploaded_image.getvalue()
            image_mime_type = uploaded_image.type or ""
            if image_mime_type not in {"image/png", "image/jpeg"}:
                image_mime_type = (
                    mimetypes.guess_type(uploaded_image.name)[0]
                    or image_mime_type
                    or "application/octet-stream"
                )
            user_entry.update(
                {
                    "image_bytes": image_bytes,
                    "image_mime_type": image_mime_type,
                    "image_preview_valid": _is_previewable_image(
                        image_bytes, image_mime_type
                    ),
                }
            )
        conversation["messages"].append(user_entry)
        conversation["title"] = _conversation_title(conversation)
        _render_chat_entry(
            user_entry,
            f"chat-{conversation['id']}-current-user",
        )
        with st.chat_message("assistant", avatar=ASSISTANT_AVATAR):
            spinner_msg = (
                "Preparing Indian female voice reply..."
                if voice_call_active
                else ("Analyzing screenshot..." if uploaded_image is not None else "Finding an answer...")
            )
            with st.spinner(spinner_msg):
                try:
                    headers = {
                        "Authorization": f"Bearer {st.session_state.token}"
                    }
                    if uploaded_image is not None and image_bytes is not None:
                        response = requests.post(
                            f"{API}/chat/image",
                            data={"question": question, "conversation_id": conversation["id"]},
                            files={
                                "image": (
                                    uploaded_image.name,
                                    image_bytes,
                                    image_mime_type,
                                )
                            },
                            headers=headers,
                            timeout=180,
                        )
                    else:
                        history = [
                            {"role": m["role"], "content": str(m["content"])[:4000]}
                            for m in conversation["messages"][:-1][-6:]
                            if m.get("role") in {"user", "assistant"}
                            and str(m.get("content", "")).strip()
                        ]
                        response = requests.post(
                            f"{API}/chat",
                            json={
                                "question": question,
                                "history": history,
                                "conversation_id": conversation["id"],
                            },
                            headers=headers,
                            timeout=180,
                        )
                    if response.status_code == 401:
                        st.error("Your session expired. Please sign in again.")
                        st.session_state.token = None
                        st.session_state.user = None
                        st.session_state.conversations = []
                        st.rerun()
                    elif response.status_code == 429:
                        st.warning(response.json().get("detail", "Daily query quota reached."))
                    elif not response.ok:
                        err_detail = "The AI service is temporarily unavailable. Please retry in a moment."
                        if response.status_code == 503:
                            err_detail = "⚠️ The AI response service is temporarily overloaded. Please tap send or speak again in a few moments."
                        else:
                            try:
                                err_detail = f"⚠️ {response.json().get('detail', response.text)}"
                            except Exception:
                                err_detail = f"⚠️ Request failed ({response.status_code})."
                        assistant_entry = {
                            "role": "assistant",
                            "content": err_detail,
                            "sources": [],
                            "pdf_references": [],
                            "missing_pdf_references": [],
                            "audio_bytes": None,
                            "autoplay": False,
                        }
                        conversation["messages"].append(assistant_entry)
                    else:
                        body = response.json()
                        sources = body.get("sources", [])
                        pdf_references = []
                        missing_pdf_references = []
                        for source in sources:
                            if not source["source"].lower().endswith(".docx"):
                                continue
                            try:
                                pdf_response = requests.get(
                                    f"{API}/documents/{quote(source['source'], safe='')}/pdf",
                                    headers={
                                        "Authorization": f"Bearer {st.session_state.token}"
                                    },
                                    timeout=30,
                                )
                                if pdf_response.status_code == 404:
                                    missing_pdf_references.append(source)
                                    continue
                                pdf_response.raise_for_status()
                            except requests.RequestException:
                                continue
                            pdf_references.append(
                                {
                                    "title": source["title"],
                                    "filename": f"{Path(source['source']).stem}.pdf",
                                    "content": pdf_response.content,
                                }
                            )

                        # In 1-on-1 Voice Call mode, automatically synthesize speech for immediate autoplay
                        audio_bytes = None
                        if voice_call_active:
                            try:
                                tts_res = requests.post(
                                    f"{API}/chat/tts",
                                    json={"text": body["answer"][:2000]},
                                    headers={"Authorization": f"Bearer {st.session_state.token}"},
                                    timeout=30,
                                )
                                if tts_res.ok:
                                    audio_bytes = tts_res.content
                            except Exception:
                                pass

                        assistant_entry = {
                            "role": "assistant",
                            "content": body["answer"],
                            "sources": sources,
                            "pdf_references": pdf_references,
                            "missing_pdf_references": missing_pdf_references,
                            "audio_bytes": audio_bytes,
                            "autoplay": bool(audio_bytes and voice_call_active),
                        }
                        conversation["messages"].append(assistant_entry)
                except requests.RequestException as exc:
                    st.error(f"API request failed: {exc}")
        st.rerun()


def _select_suggestion(question: str) -> None:
    st.session_state.pending_question = question
    st.session_state.page = "chat"
    st.rerun()


def _render_explore_page() -> None:
    _render_assistant_badge()
    st.title("Explore")
    st.caption("Start with a common ERPNext support question.")
    for index, suggestion in enumerate(SUGGESTIONS):
        with st.container(border=True):
            st.markdown(f"**{suggestion}**")
            if st.button(
                "Ask this",
                key=f"explore-suggestion-{index}",
                icon=":material/arrow_forward:",
            ):
                _select_suggestion(suggestion)


def _render_history_page() -> None:
    _render_assistant_badge()
    st.title("History")
    st.caption("Your saved conversations from the last 10 days.")
    if not st.session_state.conversations:
        st.caption("Your conversations will appear here.")
        return

    for conversation in st.session_state.conversations:
        with st.container(border=True):
            if st.button(
                _conversation_title(conversation),
                key=f"history-{conversation['id']}",
                icon=":material/chat_bubble_outline:",
                width="stretch",
            ):
                st.session_state.active_conversation_id = conversation["id"]
                st.session_state.page = "chat"
                st.rerun()
            message_count = len(conversation["messages"])
            st.caption(f"{message_count} messages")


def _render_knowledge_page() -> None:
    sources = _sources_from_messages(
        [
            message
            for conversation in st.session_state.conversations
            for message in conversation["messages"]
        ]
    )
    _render_assistant_badge()
    st.title("Library")
    st.caption(
        "Sources referenced in your conversations. This is not a complete "
        "catalogue of indexed manuals."
    )
    _render_source_list(sources)


st.set_page_config(
    page_title=APP_NAME,
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else None,
    layout="wide",
    initial_sidebar_state="expanded",
)
_inject_custom_css()
_initialize_session()
_consume_mmos_redirect()

if not st.session_state.user:
    _render_login()
else:
    _render_sidebar()
    if st.session_state.page == "knowledge":
        _render_knowledge_page()
    elif st.session_state.page == "explore":
        _render_explore_page()
    elif st.session_state.page == "history":
        _render_history_page()
    elif st.session_state.page == "database":
        render_database_panel()
    elif st.session_state.page == "analytics":
        render_admin_dashboard()
    else:
        _render_chat(_active_conversation())
