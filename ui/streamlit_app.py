from html import escape
from io import BytesIO
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import uuid4

import requests
import streamlit as st
from PIL import Image, UnidentifiedImageError

API = os.getenv("RAG_API_URL", "http://localhost:8000").rstrip("/")
APP_NAME = "M-Mines RAG system"
LOGO_PATH = Path(__file__).resolve().parent / "assets" / "mines-logo.jpg"
SUGGESTIONS = (
    "Search for an item by name",
    "How do I create a Material Request?",
    "How many Item Groups can I access?",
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
    with st.container(horizontal=True, vertical_alignment="center"):
        st.image(str(LOGO_PATH), width=38, alt="M-Mines logo")
        st.markdown("**M-Mines**  \nRAG system")


def _render_assistant_badge() -> None:
    st.badge(
        "ERPNext assistant",
        icon=":material/auto_awesome:",
        color="violet",
    )


def _first_name() -> str:
    full_name = str(st.session_state.user.get("full_name") or "").strip()
    return escape(full_name.split()[0]) if full_name else "there"


def _render_hero_orb() -> None:
    st.html(
        """
        <style>
        .mmr-hero-orb {
            width: 92px;
            height: 92px;
            margin: 0 auto;
            border-radius: 50%;
            background:
                radial-gradient(circle at 34% 30%, #ffffff 0 7%, #d9d5ff 21%,
                    #978bf1 48%, #b8caff 69%, #eef4ff 84%, #ffffff 100%);
            box-shadow: 0 16px 42px rgba(104, 91, 220, 0.18);
        }
        </style>
        <div class="mmr-hero-orb" aria-hidden="true"></div>
        """,
        width=112,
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


def _render_chat_entry(entry: dict[str, Any], key_prefix: str) -> None:
    avatar = ":material/auto_awesome:" if entry["role"] == "assistant" else None
    with st.chat_message(entry["role"], avatar=avatar):
        st.markdown(entry["content"])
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


def _render_login() -> None:
    with st.sidebar:
        _render_brand()
        st.caption("Your ERPNext support workspace")

    st.space("large")
    login_columns = st.columns([1, 3, 1])
    with login_columns[1]:
        with st.container(horizontal_alignment="center"):
            _render_assistant_badge()
            st.space("medium")
            st.title("Welcome back", text_alignment="center")
            st.caption("Sign in with your ERPNext account to continue.")
            st.caption("ERPNext for live records. Manuals for guidance.")
        with st.container(border=True):
            with st.form("login", enter_to_submit=False, border=False):
                email = st.text_input("ERPNext email", autocomplete="email")
                password = st.text_input(
                    "ERPNext password",
                    type="password",
                    autocomplete="current-password",
                )
                submitted = st.form_submit_button(
                    "Sign in",
                    type="primary",
                    width="stretch",
                )
            if submitted:
                try:
                    response = requests.post(
                        f"{API}/auth/login",
                        json={"email": email, "password": password},
                        timeout=30,
                    )
                    if response.ok:
                        body = response.json()
                        st.session_state.token = body["access_token"]
                        st.session_state.user = body["user"]
                        conversation = _new_conversation()
                        st.session_state.conversations = [conversation]
                        st.session_state.active_conversation_id = conversation["id"]
                        st.session_state.page = "chat"
                        st.rerun()
                    elif response.status_code in (401, 403):
                        st.error(
                            "ERPNext rejected the sign-in. Check your email and password, "
                            "or contact your ERPNext administrator if they are correct."
                        )
                    else:
                        st.error(f"Sign-in failed ({response.status_code}): {response.text}")
                except requests.RequestException as exc:
                    st.error(f"Cannot reach the RAG API at {API}: {exc}")
    st.stop()


def _render_sidebar() -> None:
    with st.sidebar:
        _render_brand()
        st.caption("Permission-aware ERPNext support")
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
            ("chat", "Home", ":material/home:"),
            ("explore", "Explore", ":material/explore:"),
            ("knowledge", "Library", ":material/library_books:"),
            ("history", "History", ":material/history:"),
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

        user = st.session_state.user
        with st.container(border=True):
            display_name = escape(str(user.get("full_name") or "Signed-in user"))
            st.markdown(f"**{display_name}**")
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
    chat_column = st.container()
    with chat_column:
        _render_assistant_badge()
        if conversation["messages"]:
            st.title(_conversation_title(conversation), icon=":material/chat:")
            st.caption("ERPNext for live records · manuals for definitions and procedures")
        else:
            st.space("large")
            with st.container(horizontal_alignment="center"):
                _render_hero_orb()
                st.markdown(
                    f"### Welcome, {_first_name()}",
                    text_alignment="center",
                )
                st.markdown(
                    "## How can I :violet[assist you today]?",
                    text_alignment="center",
                )
                st.caption(
                    "Ask about ERPNext processes, live records, and approved manuals."
                )
            st.space("medium")
            with st.container(horizontal_alignment="center"):
                st.caption("Try asking")
            with st.container(
                horizontal=True,
                horizontal_alignment="center",
            ):
                for index, suggestion in enumerate(SUGGESTIONS):
                    if st.button(
                        suggestion,
                        key=f"home-suggestion-{conversation['id']}-{index}",
                        type="secondary",
                        wrap=True,
                    ):
                        _select_suggestion(suggestion)

        for index, entry in enumerate(conversation["messages"]):
            _render_chat_entry(entry, f"chat-{conversation['id']}-{index}")

        st.caption(
            "Your ERPNext role labels and retrieved manual excerpts are sent to the "
            "configured response model; submitted screenshots are also sent to its "
            "vision model. Live ERPNext records are not sent. Redact passwords and "
            "API keys before uploading."
        )
        submission = st.chat_input(
            "Ask anything about ERPNext...",
            accept_file=True,
            file_type=["png", "jpg", "jpeg"],
            max_upload_size=5,
            max_chars=4000,
            key=f"chat-input-{conversation['id']}",
        )
        uploaded_image = None
        if isinstance(submission, str):
            question = submission.strip()
        elif submission is not None:
            question = (submission.text or "").strip()
            if submission.files:
                uploaded_image = submission.files[0]
        else:
            question = ""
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
            with st.chat_message("assistant"):
                status_label = (
                    "Searching manuals before analyzing the screenshot..."
                    if uploaded_image is not None
                    else "Finding an answer..."
                )
                status = st.status(status_label)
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
                        response = requests.post(
                            f"{API}/chat",
                            json={"question": question},
                            headers=headers,
                            timeout=180,
                        )
                    if response.status_code == 401:
                        status.update(label="Session expired", state="error")
                        st.error("Your session expired. Please sign in again.")
                        st.session_state.token = None
                        st.session_state.user = None
                        st.session_state.conversations = []
                        st.rerun()
                    elif response.status_code == 429:
                        status.update(label="Daily query limit reached", state="error")
                        st.warning(response.json().get("detail", "Daily query quota reached."))
                    elif not response.ok:
                        status.update(label="The request could not be completed", state="error")
                        st.error(f"Request failed ({response.status_code}): {response.text}")
                    else:
                        body = response.json()
                        status.update(
                            label="Answer ready",
                            state="complete",
                        )
                        st.markdown(body["answer"])
                        sources = body["sources"]
                        if sources:
                            with st.expander(f"Sources ({len(sources)})"):
                                _render_source_list(sources)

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
                            except requests.RequestException as exc:
                                st.error(f"Could not load PDF reference: {exc}")
                                continue
                            pdf_references.append(
                                {
                                    "title": source["title"],
                                    "filename": f"{Path(source['source']).stem}.pdf",
                                    "content": pdf_response.content,
                                }
                            )

                        assistant_entry = {
                            "role": "assistant",
                            "content": body["answer"],
                            "sources": sources,
                            "pdf_references": pdf_references,
                            "missing_pdf_references": missing_pdf_references,
                        }
                        conversation["messages"].append(assistant_entry)
                        _render_pdf_references(
                            assistant_entry,
                            f"current-{conversation['id']}-{len(conversation['messages'])}",
                        )
                except requests.RequestException as exc:
                    status.update(label="Could not reach the RAG API", state="error")
                    st.error(f"API request failed: {exc}")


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
    page_icon=str(LOGO_PATH),
    layout="centered",
    initial_sidebar_state="expanded",
)
_initialize_session()

if not st.session_state.user:
    _render_login()

_render_sidebar()
if st.session_state.page == "knowledge":
    _render_knowledge_page()
elif st.session_state.page == "explore":
    _render_explore_page()
elif st.session_state.page == "history":
    _render_history_page()
else:
    _render_chat(_active_conversation())
