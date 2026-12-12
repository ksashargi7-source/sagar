from __future__ import annotations

import secrets
import threading
import time
from typing import Any

import requests
from jose import JWTError, jwk, jwt

from ..config import get_settings
from .authority import resolve_authority
from .erpnext import lookup_erpnext_profile_by_email
from .models import User

_JWKS_CACHE_LOCK = threading.Lock()
_JWKS_KEYS: dict[str, dict[str, Any]] = {}
_JWKS_LAST_FETCH = 0.0
_REDEEM_LOCK = threading.Lock()
_REDEEM_CODES: dict[str, tuple[float, dict[str, Any]]] = {}
_REDEEM_TTL_SECONDS = 60


class MMOSAuthenticationError(Exception):
    pass


def _resolve_mmos_authority(
    roles: list[str],
    designation: str | None,
    *,
    band: str | None = None,
    approval_level: str | None = None,
    is_platform_admin: bool = False,
) -> int:
    settings = get_settings()
    base_authority = resolve_authority(
        roles,
        designation,
        settings.authority_mapping,
        settings.default_authority_level,
    )
    mmos_authority = settings.default_authority_level
    norm_band = (band or "").strip().casefold()
    norm_approval = (approval_level or "").strip().casefold()
    if is_platform_admin or norm_band in {"l1", "l1s"} or "apex" in norm_approval:
        mmos_authority = 1
    elif (
        norm_band == "l2"
        or "hod" in norm_approval
        or "head" in norm_approval
        or "manager" in norm_approval
    ):
        mmos_authority = 2
    resolved = min(base_authority, mmos_authority)
    return resolved if resolved in (1, 2, 3) else 3


def _build_user_from_mmos(
    *,
    email: str | None,
    full_name: str,
    employee_code: str,
    department: str | None = None,
    band: str | None = None,
    approval_level: str | None = None,
    is_platform_admin: bool = False,
    mmos_roles: list[str] | None = None,
) -> User:
    cleaned_code = (employee_code or "").strip()
    cleaned_email = (email or "").strip()
    erp_roles, erp_designation = lookup_erpnext_profile_by_email(cleaned_email)
    combined_roles = list(dict.fromkeys([*erp_roles, *(mmos_roles or [])]))
    user_identifier = (
        cleaned_email
        or (f"{cleaned_code.lower()}@mmos.m-mines.in" if cleaned_code else "mmos-user@mmos.m-mines.in")
    )
    authority = _resolve_mmos_authority(
        combined_roles,
        erp_designation,
        band=band,
        approval_level=approval_level,
        is_platform_admin=is_platform_admin,
    )
    return User(
        email=user_identifier,
        full_name=(full_name or user_identifier).strip(),
        authority_level=authority,
        erp_roles=combined_roles,
        designation=erp_designation or approval_level or band,
        auth_provider="mmos",
        employee_code=cleaned_code or None,
        department=(department or "").strip() or None,
    )


def authenticate_mmos_pin(employee_code: str, pin: str) -> User:
    """Authenticate an employee against MM OS using employee code + PIN."""
    settings = get_settings()
    base_url = settings.mmos_base_url.rstrip("/")
    if not base_url:
        raise RuntimeError("MMOS_BASE_URL is not configured.")

    session = requests.Session()
    try:
        login_resp = session.post(
            f"{base_url}/api/auth/pin",
            json={"employee_code": employee_code.strip(), "pin": pin},
            timeout=15,
        )
        if login_resp.status_code == 401:
            detail = "Incorrect employee code or PIN."
            try:
                body = login_resp.json()
                detail = body.get("message") or body.get("detail", {}).get("message") or detail
            except ValueError:
                pass
            raise MMOSAuthenticationError(detail)
        if login_resp.status_code == 403:
            detail = "MM OS denied direct PIN login."
            try:
                body = login_resp.json()
                error_code = body.get("error") or ""
                if error_code == "origin_denied":
                    detail = (
                        "MM OS blocks direct PIN login from external apps (origin_denied). "
                        "Please sign in at the MM OS portal and launch this app from its tile, "
                        "or use ERPNext Sign in."
                    )
                else:
                    detail = body.get("message") or detail
            except ValueError:
                pass
            raise MMOSAuthenticationError(detail)
        if login_resp.status_code == 429:
            raise MMOSAuthenticationError(
                "Too many MM OS login attempts. Please wait a few minutes and try again."
            )
        login_resp.raise_for_status()

        me_resp = session.get(f"{base_url}/api/me", timeout=15)
        if me_resp.status_code in (401, 403):
            raise MMOSAuthenticationError("MM OS rejected the session after sign-in.")
        me_resp.raise_for_status()
        me_payload = me_resp.json()
        profile = me_payload.get("user") or {}
        if not profile:
            raise MMOSAuthenticationError("MM OS returned an empty user profile.")

        service_slug = settings.mmos_service_slug
        mmos_roles: list[str] = []
        for svc in me_payload.get("services") or []:
            if isinstance(svc, dict) and svc.get("slug") == service_slug:
                mmos_roles.extend(str(r) for r in (svc.get("roles") or []) if r)

        return _build_user_from_mmos(
            email=profile.get("email"),
            full_name=profile.get("name") or employee_code,
            employee_code=profile.get("employee_code") or employee_code,
            department=profile.get("department"),
            band=profile.get("band"),
            approval_level=profile.get("approval_level"),
            is_platform_admin=bool(profile.get("is_platform_admin")),
            mmos_roles=mmos_roles,
        )
    except MMOSAuthenticationError:
        raise
    except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
        raise RuntimeError(f"MM OS authentication failed: {exc}") from exc
    finally:
        try:
            session.post(f"{base_url}/api/auth/logout", timeout=5)
        except Exception:
            pass
        session.close()


def _get_jwk_for_kid(kid: str) -> dict[str, Any]:
    global _JWKS_KEYS, _JWKS_LAST_FETCH
    settings = get_settings()
    base_url = settings.mmos_base_url.rstrip("/")
    if not base_url:
        raise RuntimeError("MMOS_BASE_URL is not configured.")

    now = time.monotonic()
    with _JWKS_CACHE_LOCK:
        should_refresh = kid not in _JWKS_KEYS and (now - _JWKS_LAST_FETCH >= 60.0 or not _JWKS_KEYS)
        if should_refresh:
            _JWKS_LAST_FETCH = now
            resp = requests.get(f"{base_url}/.well-known/jwks.json", timeout=10)
            resp.raise_for_status()
            keys = resp.json().get("keys") or []
            _JWKS_KEYS = {
                str(item["kid"]): item
                for item in keys
                if isinstance(item, dict) and item.get("kid")
            }
        key_data = _JWKS_KEYS.get(kid)
    if not key_data:
        raise MMOSAuthenticationError("Unknown MM OS signing key.")
    return key_data


def verify_mmos_service_token(token: str) -> User:
    """Verify an RS256 MM OS service handoff JWT via MM OS JWKS and map to User."""
    settings = get_settings()
    try:
        header = jwt.get_unverified_header(token)
    except JWTError as exc:
        raise MMOSAuthenticationError("Malformed MM OS token.") from exc

    if header.get("alg") != "RS256":
        raise MMOSAuthenticationError("Unsupported MM OS token algorithm.")
    kid = header.get("kid")
    if not kid:
        raise MMOSAuthenticationError("Missing MM OS key id.")

    try:
        jwk_dict = _get_jwk_for_kid(str(kid))
        public_key = jwk.construct(jwk_dict, algorithm="RS256")
        claims = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=settings.mmos_service_slug,
            issuer=settings.mmos_issuer,
            options={"leeway": 60},
        )
    except MMOSAuthenticationError:
        raise
    except (JWTError, requests.RequestException, ValueError, KeyError) as exc:
        raise MMOSAuthenticationError("Invalid or expired MM OS service token.") from exc

    roles = [str(r) for r in (claims.get("roles") or []) if r]
    return _build_user_from_mmos(
        email=claims.get("email"),
        full_name=claims.get("name") or claims.get("emp") or claims.get("sub") or "MM OS User",
        employee_code=claims.get("emp") or "",
        department=claims.get("dept"),
        band=claims.get("band"),
        approval_level=claims.get("approval_level"),
        is_platform_admin=bool(claims.get("platform_admin", False)),
        mmos_roles=roles,
    )


def create_redeem_code(token_payload: dict[str, Any]) -> str:
    """Store a short-lived one-time code so Streamlit can redeem the session safely."""
    code = secrets.token_urlsafe(32)
    expires_at = time.monotonic() + _REDEEM_TTL_SECONDS
    with _REDEEM_LOCK:
        expired = [k for k, (exp, _) in _REDEEM_CODES.items() if exp <= time.monotonic()]
        for k in expired:
            _REDEEM_CODES.pop(k, None)
        _REDEEM_CODES[code] = (expires_at, token_payload)
    return code


def consume_redeem_code(code: str) -> dict[str, Any] | None:
    with _REDEEM_LOCK:
        entry = _REDEEM_CODES.pop(code, None)
    if entry is None:
        return None
    expires_at, payload = entry
    if expires_at <= time.monotonic():
        return None
    return payload
