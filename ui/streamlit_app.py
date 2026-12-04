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
from PIL import Image, UnidentifiedImageError

try:
    from ui.db_manager import render_database_panel
except ImportError:
    from db_manager import render_database_panel

API = os.getenv("RAG_API_URL", "http://localhost:8000").rstrip("/")
MMOS_PORTAL_URL = os.getenv("MMOS_BASE_URL", "https://m-mines.in").rstrip("/")
APP_NAME = "M-Mines ERP Copilot"
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "mines-logo.jpg"
ASSISTANT_AVATAR = str(LOGO_PATH) if LOGO_PATH.exists() else None
SUGGESTIONS = (
    "Search for an item by name",
    "How do I create a Material Request?",
    "How many Item Groups can I access?",
)


@st.cache_data
def _logo_data_url() -> str:
    if not LOGO_PATH.exists():
        return ""
    encoded = base64.b64encode(LOGO_PATH.read_bytes()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _logo_img_html(size: int = 20, extra_style: str = "") -> str:
    data_url = _logo_data_url()
    if not data_url:
        return ""
    return (
        f'<img src="{data_url}" alt="MiniMines" '
        f'style="width:{size}px;height:{size}px;border-radius:50%;object-fit:cover;'
        f'background:#ffffff;padding:1px;display:inline-block;vertical-align:middle;{extra_style}" />'
    )


def _inject_custom_css() -> None:
    st.markdown(
        """
        <style>
        /* =========================================================
           ChatGPT Minimalist Dark Theme & Responsive Styles
           ========================================================= */
        :root {
            --bg-main: #212121;
            --bg-sidebar: #171717;
            --bg-surface: #2f2f2f;
            --bg-surface-hover: #383838;
            --border-subtle: #303030;
            --border-hover: #4e4e4e;
            --text-primary: #ececec;
            --text-secondary: #b4b4b4;
            --text-muted: #8e8ea0;
            --accent-green: #10a37f;
            --accent-green-hover: #1a7f64;
            --user-bubble: #2f2f2f;
        }

        /* Clean transparent header & suppress heading anchor chains */
        header[data-testid="stHeader"] {
            background: transparent !important;
        }
        [data-testid="stHeaderActionElements"] {
            display: none !important;
        }
        #MainMenu, footer {
            visibility: hidden;
            display: none;
        }

        /* Main Container - Balanced Centered Workspace */
        .main {
            background-color: var(--bg-main) !important;
        }
        .main .block-container {
            max-width: 840px !important;
            padding-top: 1.5rem !important;
            padding-bottom: 6.5rem !important;
            padding-left: 2.25rem !important;
            padding-right: 2.25rem !important;
        }

        /* Center headings cleanly where requested */
        div[data-testid="stHeading"] h1 {
            text-align: center !important;
            width: 100% !important;
        }

        /* Sidebar - Clean Operations Navigation */
        section[data-testid="stSidebar"] {
            background-color: var(--bg-sidebar) !important;
            border-right: 1px solid var(--border-subtle) !important;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1.15rem !important;
            padding-left: 1rem !important;
            padding-right: 1rem !important;
        }

        /* Sidebar Buttons */
        section[data-testid="stSidebar"] button {
            border-radius: 10px !important;
            border: 1px solid transparent !important;
            background: transparent !important;
            color: var(--text-primary) !important;
            text-align: left !important;
            justify-content: flex-start !important;
            padding: 0.55rem 0.85rem !important;
            font-size: 0.88rem !important;
            min-height: 40px !important;
            transition: all 0.15s ease !important;
        }
        section[data-testid="stSidebar"] button > div {
            justify-content: flex-start !important;
            width: 100% !important;
        }
        section[data-testid="stSidebar"] button:hover {
            background: var(--bg-surface) !important;
            border-color: var(--border-subtle) !important;
        }

        /* New Chat Button */
        div[data-testid="stSidebar"] div[data-testid="stButton"]:has(button[key="new-conversation"]) button,
        button[key="new-conversation"] {
            background-color: var(--bg-surface) !important;
            border: 1px solid var(--border-subtle) !important;
            color: var(--text-primary) !important;
            font-weight: 500 !important;
            border-radius: 12px !important;
            margin-bottom: 0.35rem !important;
        }
        button[key="new-conversation"]:hover {
            background-color: var(--bg-surface-hover) !important;
            border-color: var(--border-hover) !important;
        }

        /* Primary Action Buttons */
        button[kind="primary"] {
            background-color: #ffffff !important;
            color: #0d0d0d !important;
            border: none !important;
            font-weight: 600 !important;
            border-radius: 10px !important;
        }
        button[kind="primary"]:hover {
            background-color: #e5e5e5 !important;
            color: #000000 !important;
        }

        /* Quick Work Suggestion Cards on Home */
        div[data-testid="stButton"]:has(button[key*="home-suggestion"]) {
            height: 100% !important;
        }
        div[data-testid="stButton"]:has(button[key*="home-suggestion"]) button {
            background: linear-gradient(180deg, #2b2b2b 0%, #262626 100%) !important;
            border: 1px solid #3a3a3a !important;
            border-radius: 14px !important;
            padding: 16px 18px !important;
            color: var(--text-primary) !important;
            font-size: 0.89rem !important;
            font-weight: 500 !important;
            line-height: 1.4 !important;
            text-align: left !important;
            justify-content: flex-start !important;
            align-items: center !important;
            min-height: 76px !important;
            box-shadow: 0 3px 10px rgba(0,0,0,0.18) !important;
            transition: all 0.18s ease !important;
        }
        div[data-testid="stButton"]:has(button[key*="home-suggestion"]) button:hover {
            background: var(--bg-surface-hover) !important;
            border-color: rgba(16, 163, 127, 0.55) !important;
            transform: translateY(-2px);
        }

        /* Top Copilot Header Bar */
        .top-copilot-bar {
            display: flex;
            align-items: center;
            gap: 10px;
            padding-bottom: 0.65rem;
            margin-bottom: 0.35rem;
        }
        .home-hero-wrap {
            text-align: center;
            max-width: 620px;
            margin: 0.35rem auto 1.75rem auto;
            padding: 0 0.75rem;
        }
        .home-hero-title {
            font-size: 1.9rem;
            font-weight: 600;
            letter-spacing: -0.02em;
            color: #f3f4f6;
            margin: 0.75rem 0 0.4rem 0;
        }
        .home-hero-subtitle {
            color: #9ca3af;
            font-size: 0.95rem;
            line-height: 1.5;
            margin: 0 auto;
        }

        /* Floating ChatGPT-style Input Bar */
        div[data-testid="stChatInput"] {
            max-width: 780px !important;
            margin: 0 auto !important;
            border-radius: 26px !important;
            border: 1px solid var(--border-subtle) !important;
            background: var(--bg-surface) !important;
            box-shadow: 0 8px 30px rgba(0,0,0,0.3) !important;
            padding: 4px 6px !important;
        }
        div[data-testid="stChatInput"]:focus-within {
            border-color: var(--border-hover) !important;
        }
        div[data-testid="stChatInput"] textarea {
            background: transparent !important;
            color: var(--text-primary) !important;
            font-size: 0.95rem !important;
            caret-color: #ffffff !important;
        }

        /* Chat Message Layout */
        div[data-testid="stChatMessage"] {
            background: transparent !important;
            border: none !important;
            padding: 0.75rem 0 !important;
            gap: 0.85rem !important;
        }

        /* User Bubble - Sleek dark pill aligned right */
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) {
            background-color: var(--user-bubble) !important;
            border-radius: 20px !important;
            padding: 0.75rem 1.25rem !important;
            margin-left: auto !important;
            max-width: 80% !important;
            border: 1px solid var(--border-subtle) !important;
            color: var(--text-primary) !important;
        }
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) div[data-testid="stChatMessageAvatarUser"] {
            display: none !important;
        }

        /* Assistant Message - Full width, clean typography */
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarAssistant"]) {
            background: transparent !important;
            border: none !important;
            padding-left: 0.25rem !important;
            padding-right: 0.25rem !important;
            max-width: 100% !important;
            line-height: 1.65 !important;
        }
        div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarAssistant"]) div[data-testid="stChatMessageAvatarAssistant"] {
            background: #ffffff !important;
            border: 1.5px solid rgba(16, 163, 127, 0.45) !important;
            border-radius: 50% !important;
            width: 34px !important;
            height: 34px !important;
            padding: 2px !important;
            display: flex !important;
            align-items: center !important;
            justify-content: center !important;
            box-shadow: 0 2px 10px rgba(16, 163, 127, 0.22) !important;
            overflow: hidden !important;
        }

        /* Disclaimer Caption */
        div[data-testid="stCaptionContainer"] {
            text-align: center !important;
            font-size: 0.75rem !important;
            color: var(--text-muted) !important;
            line-height: 1.4 !important;
            margin: 0.5rem auto 0 auto !important;
            max-width: 780px !important;
        }

        /* Expander / Sources */
        div[data-testid="stExpander"] {
            border: 1px solid var(--border-subtle) !important;
            border-radius: 12px !important;
            background: var(--bg-surface) !important;
            margin-top: 0.5rem !important;
        }
        div[data-testid="stExpander"] summary {
            font-size: 0.84rem !important;
            color: var(--text-secondary) !important;
        }

        /* WhatsApp-style Mic & Audio Input */
        div[data-testid="stAudioInput"] {
            border: 1px solid var(--border-subtle) !important;
            border-radius: 20px !important;
            background: #282828 !important;
            padding: 4px 10px !important;
            box-shadow: 0 2px 10px rgba(0,0,0,0.2) !important;
            max-width: 780px !important;
            margin: 0.35rem auto !important;
        }

        /* 1-on-1 Voice Call Card */
        .voice-call-container {
            background: linear-gradient(180deg, #1f2937 0%, #111827 100%);
            border: 1px solid rgba(16, 163, 127, 0.3);
            border-radius: 24px;
            padding: 1.5rem;
            text-align: center;
            margin-bottom: 1.25rem;
            box-shadow: 0 8px 28px rgba(0, 0, 0, 0.4);
        }
        .voice-call-avatar {
            width: 64px;
            height: 64px;
            border-radius: 50%;
            background: linear-gradient(135deg, #10a37f 0%, #064e3b 100%);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            font-size: 28px;
            margin-bottom: 0.5rem;
            box-shadow: 0 0 20px rgba(16, 163, 127, 0.5);
            animation: pulse-ring 2s infinite;
        }
        @keyframes pulse-ring {
            0% { box-shadow: 0 0 0 0 rgba(16, 163, 127, 0.6); }
            70% { box-shadow: 0 0 0 14px rgba(16, 163, 127, 0); }
            100% { box-shadow: 0 0 0 0 rgba(16, 163, 127, 0); }
        }
        .voice-call-status {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 4px 12px;
            background: rgba(16, 163, 127, 0.15);
            border-radius: 9999px;
            color: #10a37f;
            font-size: 0.8rem;
            font-weight: 500;
            margin-bottom: 0.4rem;
        }

        /* Sleek User Profile at bottom of sidebar */
        .user-profile-card {
            display: flex;
            align-items: center;
            gap: 12px;
            padding: 10px 12px;
            border-radius: 12px;
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            margin-top: 1rem;
            margin-bottom: 0.5rem;
        }
        .user-avatar {
            width: 34px;
            height: 34px;
            border-radius: 50%;
            background: linear-gradient(135deg, #10a37f, #0d8a6c);
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 600;
            font-size: 0.9rem;
            color: #ffffff;
            flex-shrink: 0;
        }
        .user-info {
            display: flex;
            flex-direction: column;
            overflow: hidden;
        }
        .user-name {
            font-weight: 600;
            font-size: 0.88rem;
            color: var(--text-primary);
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .user-badge {
            font-size: 0.75rem;
            color: var(--accent-green);
        }

        /* =========================================================
           Device Responsiveness & Mobile Enhancements
           ========================================================= */
        @media (max-width: 768px) {
            .main .block-container {
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
                padding-top: 0.75rem !important;
                padding-bottom: 5.5rem !important;
            }
            div[data-testid="stChatMessage"]:has(div[data-testid="stChatMessageAvatarUser"]) {
                max-width: 90% !important;
                padding: 0.75rem 1rem !important;
            }
            div[data-testid="stChatInput"] {
                width: calc(100% - 1.5rem) !important;
                bottom: 0.5rem !important;
            }
            div[data-testid="stButton"]:has(button[key*="home-suggestion"]) button {
                padding: 12px 14px !important;
                font-size: 0.86rem !important;
                min-height: 48px !important;
            }
            h1, h2, h3 {
                font-size: 1.45rem !important;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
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
        else '<span style="font-weight: 700; font-size: 1.2rem; color: #ffffff;">MM</span>'
    )
    st.markdown(
        f"""
        <div style="display: flex; align-items: center; justify-content: center; margin-bottom: 0.75rem;">
            <div style="width: 62px; height: 62px; border-radius: 50%; background: #ffffff; padding: 3px; border: 2px solid rgba(16, 163, 127, 0.55); display: flex; align-items: center; justify-content: center; box-shadow: 0 6px 26px rgba(16, 163, 127, 0.25);">
                {inner}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_source_list(sources: list[dict[str, str]]) -> None:
    if not sources:
        st.caption("Sources will appear here after your first answer.")
        return

    for source in sources:
        source_name = source["source"]
        is_live = source_name.startswith("ERPNext ")
        with st.container(border=True):
            st.badge(
                "Live ERPNext" if is_live else "Approved manual",
                color="blue" if is_live else "green",
            )
            st.markdown(f"**{source['title']}**")
            st.caption(source_name)


def _render_pdf_references(entry: dict[str, Any], key_prefix: str) -> None:
    for index, pdf in enumerate(entry.get("pdf_references", [])):
        st.download_button(
            f"Download PDF reference: {pdf['title']}",
            data=pdf["content"],
            file_name=pdf["filename"],
            mime="application/pdf",
            key=f"{key_prefix}-pdf-{index}",
        )
    missing = entry.get("missing_pdf_references", [])
    if missing:
        titles = ", ".join(source["title"] for source in missing)
        st.caption(f"PDF reference not available yet: {titles}")


def _format_markdown_steps(text: str) -> str:
    """Format procedural answers into clear, structured, readable markdown steps."""
    if not text or not isinstance(text, str):
        return text

    lines = text.split("\n")
    formatted_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        step_match = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if step_match:
            num, rest = step_match.groups()
            # If the step combines an Open/Go to path with an action sentence, split them cleanly
            combined_path = re.match(
                r"^(Open\s+[A-Za-z0-9 _-]+(?:\s*>\s*[A-Za-z0-9 _-]+)+)\s+([A-Z].*)$",
                rest,
            )
            if combined_path:
                path_part = combined_path.group(1).strip()
                action_part = combined_path.group(2).strip()
                formatted_lines.append(f"\n{num}. **{path_part}**\n   - {action_part}")
            elif not rest.startswith("**"):
                formatted_lines.append(f"\n{num}. **{rest}**\n")
            else:
                formatted_lines.append(f"\n{num}. {rest}\n")
        elif stripped:
            if stripped.startswith(("- ", "* ")):
                formatted_lines.append(f"   {stripped}")
            elif stripped.startswith(("If ", "Use ", "Check ", "Search ", "Select ", "Open ", "Click ", "Ensure ")):
                formatted_lines.append(f"   - {stripped}")
            else:
                formatted_lines.append(f"   {stripped}")
        else:
            formatted_lines.append("")

    return "\n".join(formatted_lines).strip()


def _render_chat_entry(entry: dict[str, Any], key_prefix: str) -> None:
    avatar = ASSISTANT_AVATAR if entry["role"] == "assistant" else None
    with st.chat_message(entry["role"], avatar=avatar):
        content = entry["content"]
        if entry["role"] == "assistant":
            content = _format_markdown_steps(content)
        st.markdown(content)
        if entry.get("image_bytes"):
            if entry.get("image_preview_valid", True):
                st.image(
                    entry["image_bytes"],
                    caption="Attached screenshot",
                    alt="Screenshot attached to this chat message",
                    width=320,
                )
            else:
                st.caption("Screenshot preview unavailable; the server will validate it.")
        sources = entry.get("sources", [])
        if sources:
            with st.expander(f"Sources ({len(sources)})"):
                _render_source_list(sources)
        if entry["role"] == "assistant":
            _render_pdf_references(entry, key_prefix)
            audio_key = f"audio_{key_prefix}"
            audio_bytes = entry.get("audio_bytes")
            autoplay = entry.pop("autoplay", False)
            if audio_bytes:
                st.audio(audio_bytes, format="audio/mp3", autoplay=autoplay)
            elif st.session_state.get(audio_key):
                st.audio(st.session_state[audio_key], format="audio/mp3")
            elif entry.get("content"):
                col_audio, _ = st.columns([1, 3])
                with col_audio:
                    if st.button("🔊 Read aloud (Indian Voice)", key=f"btn_{audio_key}", help="Listen in a calm Indian female voice"):
                        with st.spinner("Generating Indian female voice..."):
                            try:
                                tts_res = requests.post(
                                    f"{API}/chat/tts",
                                    json={"text": entry["content"][:2000]},
                                    headers={"Authorization": f"Bearer {st.session_state.token}"},
                                    timeout=30,
                                )
                                if tts_res.ok:
                                    entry["audio_bytes"] = tts_res.content
                                    st.session_state[audio_key] = tts_res.content
                                    st.rerun()
                                else:
                                    st.caption("Voice generation unavailable.")
                            except Exception as err:
                                st.caption(f"Audio error: {err}")


def _complete_login(body: dict[str, Any]) -> None:
    st.session_state.token = body["access_token"]
    st.session_state.user = body["user"]
    conversation = _new_conversation()
    st.session_state.conversations = [conversation]
    st.session_state.active_conversation_id = conversation["id"]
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
        navigation = (
            ("chat", "Home", ":material/chat:"),
            ("explore", "Explore", ":material/explore:"),
            ("knowledge", "Library", ":material/menu_book:"),
            ("history", "History", ":material/history:"),
            ("database", "Database", ":material/database:"),
        )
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

        st.caption("Recent chats · this session")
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
            st.rerun()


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

    st.markdown("<hr style='border: none; border-top: 1px solid #2e2e2e; margin: 0 0 1rem 0;' />", unsafe_allow_html=True)

    if voice_call_active:
        voice_avatar_html = _logo_img_html(58) or "🎙️"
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
        st.markdown("<div style='height: 4vh;'></div>", unsafe_allow_html=True)
        _render_hero_orb()
        st.markdown(
            """
            <div class="home-hero-wrap">
                <div class="home-hero-title">How can I help with ERPNext today?</div>
                <p class="home-hero-subtitle">
                    Search live inventory &amp; material requests, follow approved company SOPs, or attach an ERP screenshot to troubleshoot errors step-by-step.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        prompt_cols = st.columns(3, gap="medium")
        for index, (col, suggestion) in enumerate(zip(prompt_cols, SUGGESTIONS)):
            with col:
                if st.button(
                    suggestion,
                    key=f"home-suggestion-{conversation['id']}-{index}",
                    type="secondary",
                    width="stretch",
                ):
                    _select_suggestion(suggestion)
        st.markdown("<div style='height: 1.25rem;'></div>", unsafe_allow_html=True)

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
                            data={"question": question},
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
                        api_question = question
                        if len(conversation["messages"]) >= 2:
                            prev_assistant = [m for m in conversation["messages"][:-1] if m.get("role") == "assistant"]
                            if prev_assistant and re.search(r"\b(solution|fix|that|this|it|resolve|why|how)\b", question, re.IGNORECASE):
                                last_answer = prev_assistant[-1].get("content", "").strip()
                                first_line = last_answer.split("\n")[0][:180]
                                if first_line:
                                    api_question = f"{question} (Regarding: {first_line})"
                        response = requests.post(
                            f"{API}/chat",
                            json={"question": api_question},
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
    st.caption("Conversations from this browser session.")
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
    else:
        _render_chat(_active_conversation())
