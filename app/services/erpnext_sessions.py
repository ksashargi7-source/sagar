from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import text

from ..auth.models import User
from ..config import get_settings
from .database import get_engine


class ERPNextSessionError(Exception):
    pass


def _cipher(key: str) -> Fernet:
    if not key:
        raise RuntimeError("ERPNEXT_SESSION_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("ERPNEXT_SESSION_ENCRYPTION_KEY is invalid.") from exc


def encrypt_session_cookies(cookies: dict[str, str], key: str) -> str:
    return _cipher(key).encrypt(
        json.dumps(cookies, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")


def decrypt_session_cookies(encrypted: str, key: str) -> dict[str, str]:
    try:
        cookies = json.loads(_cipher(key).decrypt(encrypted.encode("ascii")))
    except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ERPNextSessionError("The saved ERPNext session cannot be decrypted.") from exc
    if not isinstance(cookies, dict) or not cookies.get("sid"):
        raise ERPNextSessionError("The saved ERPNext session is invalid.")
    return {str(name): str(value) for name, value in cookies.items()}


def save_erpnext_session(email: str, cookies: dict[str, str]) -> str:
    if not cookies.get("sid"):
        raise RuntimeError("ERPNext did not provide an authenticated session cookie.")

    settings = get_settings()
    session_id = str(uuid4())
    encrypted_cookies = encrypt_session_cookies(cookies, settings.erpnext_session_encryption_key)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    with get_engine().begin() as connection:
        connection.execute(
            text("DELETE FROM erpnext_sessions WHERE expires_at <= NOW()")
        )
        connection.execute(
            text("""
                INSERT INTO erpnext_sessions
                    (session_id, email, encrypted_cookies, expires_at)
                VALUES (:session_id, :email, :encrypted_cookies, :expires_at)
            """),
            {
                "session_id": session_id,
                "email": email,
                "encrypted_cookies": encrypted_cookies,
                "expires_at": expires_at,
            },
        )
    return session_id


def load_erpnext_session(user: User) -> dict[str, str]:
    if not user.erpnext_session_id:
        raise ERPNextSessionError("Your ERPNext session is missing. Sign in again.")

    with get_engine().connect() as connection:
        encrypted = connection.execute(
            text("""
                SELECT encrypted_cookies
                FROM erpnext_sessions
                WHERE session_id = :session_id
                  AND email = :email
                  AND expires_at > NOW()
            """),
            {"session_id": user.erpnext_session_id, "email": user.email},
        ).scalar_one_or_none()
    if encrypted is None:
        raise ERPNextSessionError("Your ERPNext session expired. Sign in again.")

    return decrypt_session_cookies(encrypted, get_settings().erpnext_session_encryption_key)


def ensure_erpnext_session_active(session_id: str, email: str) -> None:
    with get_engine().connect() as connection:
        active = connection.execute(
            text("""
                SELECT 1
                FROM erpnext_sessions
                WHERE session_id = :session_id
                  AND email = :email
                  AND expires_at > NOW()
            """),
            {"session_id": session_id, "email": email},
        ).scalar_one_or_none()
    if active is None:
        raise ERPNextSessionError("Your session expired or was revoked. Sign in again.")


def delete_erpnext_session(user: User) -> None:
    if not user.erpnext_session_id:
        return
    with get_engine().begin() as connection:
        connection.execute(
            text("""
                DELETE FROM erpnext_sessions
                WHERE session_id = :session_id AND email = :email
            """),
            {"session_id": user.erpnext_session_id, "email": user.email},
        )


def save_provider_session(email: str, auth_provider: str) -> str:
    settings = get_settings()
    session_id = str(uuid4())
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    with get_engine().begin() as connection:
        connection.execute(text("DELETE FROM app_sessions WHERE expires_at <= NOW()"))
        connection.execute(
            text("""
                INSERT INTO app_sessions (session_id, email, auth_provider, expires_at)
                VALUES (:session_id, :email, :auth_provider, :expires_at)
            """),
            {
                "session_id": session_id,
                "email": email,
                "auth_provider": auth_provider,
                "expires_at": expires_at,
            },
        )
    return session_id


def ensure_provider_session_active(session_id: str, email: str, auth_provider: str) -> None:
    with get_engine().connect() as connection:
        active = connection.execute(
            text("""
                SELECT 1
                FROM app_sessions
                WHERE session_id = :session_id
                  AND email = :email
                  AND auth_provider = :auth_provider
                  AND expires_at > NOW()
            """),
            {
                "session_id": session_id,
                "email": email,
                "auth_provider": auth_provider,
            },
        ).scalar_one_or_none()
    if active is None:
        raise ERPNextSessionError("Your session expired or was revoked. Sign in again.")


def delete_provider_session(user: User) -> None:
    if not user.erpnext_session_id:
        return
    with get_engine().begin() as connection:
        connection.execute(
            text("""
                DELETE FROM app_sessions
                WHERE session_id = :session_id AND email = :email
            """),
            {"session_id": user.erpnext_session_id, "email": user.email},
        )
