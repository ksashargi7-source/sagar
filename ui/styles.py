import base64
from pathlib import Path

import streamlit as st

LOGO_PATH = Path(__file__).resolve().parent / "assets" / "mines-logo.jpg"
ASSISTANT_AVATAR = str(LOGO_PATH) if LOGO_PATH.exists() else None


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

        /* Clean compact header & suppress heading anchor chains */
        header[data-testid="stHeader"] {
            background: transparent !important;
            height: 2.25rem !important;
            min-height: 2.25rem !important;
        }
        [data-testid="stHeaderActionElements"] {
            display: none !important;
        }
        #MainMenu, footer {
            visibility: hidden;
            display: none;
        }

        /* Main Container - Crisp Centered Workspace with Minimal Top Margin */
        .main,
        [data-testid="stMain"] {
            background-color: var(--bg-main) !important;
        }
        [data-testid="stMainBlockContainer"],
        .main .block-container {
            max-width: 780px !important;
            padding-top: 0.5rem !important;
            padding-bottom: 5.5rem !important;
            padding-left: 1.75rem !important;
            padding-right: 1.75rem !important;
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
            background: #2a2a2a !important;
            border: 1px solid #383838 !important;
            border-radius: 12px !important;
            padding: 12px 15px !important;
            color: var(--text-primary) !important;
            font-size: 0.87rem !important;
            font-weight: 500 !important;
            line-height: 1.35 !important;
            text-align: left !important;
            justify-content: flex-start !important;
            align-items: center !important;
            min-height: 58px !important;
            box-shadow: none !important;
            transition: background 0.15s ease, border-color 0.15s ease !important;
        }
        div[data-testid="stButton"]:has(button[key*="home-suggestion"]) button:hover {
            background: #333333 !important;
            border-color: rgba(16, 163, 127, 0.5) !important;
        }

        /* Top Copilot Header Bar */
        .top-copilot-bar {
            display: flex;
            align-items: center;
            gap: 9px;
            padding: 0.15rem 0;
        }
        .home-hero-wrap {
            text-align: center;
            max-width: 560px;
            margin: 0.35rem auto 1.35rem auto;
            padding: 0 0.5rem;
        }
        .home-hero-title {
            font-size: 1.65rem;
            font-weight: 600;
            letter-spacing: -0.02em;
            color: #f3f4f6;
            margin: 0.45rem 0 0.3rem 0;
        }
        .home-hero-subtitle {
            color: #9ca3af;
            font-size: 0.9rem;
            line-height: 1.45;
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
            border-radius: 10px !important;
            background: var(--bg-surface) !important;
            margin-top: 0.45rem !important;
        }
        div[data-testid="stExpander"] summary {
            font-size: 0.8rem !important;
            padding: 0.4rem 0.75rem !important;
            color: var(--text-secondary) !important;
        }
        div[data-testid="stExpander"] div[data-testid="stDownloadButton"] button {
            padding: 0.28rem 0.7rem !important;
            font-size: 0.78rem !important;
            min-height: 30px !important;
            border-radius: 8px !important;
        }
        div[data-testid="stAudio"] {
            max-width: 340px !important;
            margin-top: 0.35rem !important;
        }
        div[data-testid="stButton"]:has(button[key*="btn_audio_"]) button {
            padding: 0.28rem 0.85rem !important;
            font-size: 0.8rem !important;
            min-height: 32px !important;
            border-radius: 9999px !important;
            background: rgba(16, 163, 127, 0.12) !important;
            border: 1px solid rgba(16, 163, 127, 0.35) !important;
            color: #e5e7eb !important;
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

