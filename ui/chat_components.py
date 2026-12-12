import re
from typing import Any

import requests
import streamlit as st


def render_source_list(sources: list[dict[str, str]]) -> None:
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


def render_pdf_references(entry: dict[str, Any], key_prefix: str) -> None:
    pdfs = entry.get("pdf_references", [])
    if pdfs:
        st.caption("PDF References")
        for index, pdf in enumerate(pdfs):
            st.download_button(
                f"📄 {pdf['title']} (.pdf)",
                data=pdf["content"],
                file_name=pdf["filename"],
                mime="application/pdf",
                key=f"{key_prefix}-pdf-{index}",
            )
    missing = entry.get("missing_pdf_references", [])
    if missing:
        titles = ", ".join(source["title"] for source in missing)
        st.caption(f"PDF reference not available yet: {titles}")


def format_markdown_steps(text: str) -> str:
    """Format procedural answers into clear sections and readable numbered steps."""
    if not text or not isinstance(text, str):
        return text

    lines = text.split("\n")
    formatted_lines: list[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped:
            formatted_lines.append("")
            continue

        # Preserve section headings at top level with clean spacing
        if re.match(r"^#{1,4}\s+", stripped) or (
            stripped.startswith("**")
            and stripped.endswith("**")
            and not re.match(r"^\d+\.", stripped)
        ):
            formatted_lines.append(f"\n{stripped}\n")
            continue

        step_match = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if step_match:
            num, rest = step_match.groups()
            # Only split when a complete sentence ends with '.' or ':' before the next sentence
            sentence_split = re.match(
                r"^((?:Open|Go to|Navigate to)\s+[^.:\n]+[.:])\s+([A-Z].*)$",
                rest,
            )
            if sentence_split:
                path_part = sentence_split.group(1).strip()
                action_part = sentence_split.group(2).strip()
                if not path_part.startswith("**"):
                    path_part = f"**{path_part}**"
                formatted_lines.append(f"\n{num}. {path_part}\n   - {action_part}")
            elif not rest.startswith("**"):
                formatted_lines.append(f"\n{num}. **{rest}**")
            else:
                formatted_lines.append(f"\n{num}. {rest}")
        elif stripped.startswith(("- ", "* ")):
            formatted_lines.append(f"   {stripped}")
        elif stripped.startswith(("> ", "---", "|")):
            formatted_lines.append(stripped)
        elif stripped.startswith(("If ", "Use ", "Check ", "Search ", "Select ", "Open ", "Click ", "Ensure ")):
            formatted_lines.append(f"   - {stripped}")
        else:
            formatted_lines.append(stripped)

    return "\n".join(formatted_lines).strip()


def render_chat_entry(
    entry: dict[str, Any],
    key_prefix: str,
    *,
    api_url: str,
    assistant_avatar: str | None = None,
) -> None:
    avatar = assistant_avatar if entry["role"] == "assistant" else None
    with st.chat_message(entry["role"], avatar=avatar):
        content = entry["content"]
        if entry["role"] == "assistant":
            content = format_markdown_steps(content)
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
        has_pdfs = entry["role"] == "assistant" and (
            entry.get("pdf_references") or entry.get("missing_pdf_references")
        )
        if sources or has_pdfs:
            label = f"Sources ({len(sources)})" if sources else "References"
            with st.expander(label):
                if sources:
                    render_source_list(sources)
                if has_pdfs:
                    render_pdf_references(entry, key_prefix)
        if entry["role"] == "assistant":
            audio_key = f"audio_{key_prefix}"
            autoplay_key = f"autoplay_{audio_key}"
            audio_bytes = entry.get("audio_bytes") or st.session_state.get(audio_key)
            autoplay = bool(st.session_state.pop(autoplay_key, False) or entry.pop("autoplay", False))
            if audio_bytes:
                st.audio(audio_bytes, format="audio/mp3", autoplay=autoplay)
            elif entry.get("content"):
                if st.button("🔊 Listen", key=f"btn_{audio_key}", help="Read this answer aloud"):
                    with st.spinner("Preparing audio..."):
                        try:
                            tts_res = requests.post(
                                f"{api_url}/chat/tts",
                                json={"text": entry["content"][:2000]},
                                headers={"Authorization": f"Bearer {st.session_state.token}"},
                                timeout=30,
                            )
                            if tts_res.ok:
                                entry["audio_bytes"] = tts_res.content
                                st.session_state[audio_key] = tts_res.content
                                st.session_state[autoplay_key] = True
                                st.rerun()
                            else:
                                st.caption("Voice playback unavailable.")
                        except Exception as err:
                            st.caption(f"Audio error: {err}")
