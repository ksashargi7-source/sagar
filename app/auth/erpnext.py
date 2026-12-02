from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.parse import quote

import requests

from ..config import get_settings
from .authority import resolve_authority
from .models import User


class ERPNextAuthenticationError(Exception):
    pass


@dataclass
class ERPNextLogin:
    user: User
    cookies: dict[str, str]


def authenticate_erpnext(email: str, password: str) -> ERPNextLogin:
    """Authenticate against ERPNext and derive authority from ERP user data."""
    settings = get_settings()
    base_url = settings.erpnext_base_url.rstrip("/")
    if not base_url:
        raise RuntimeError("ERPNEXT_BASE_URL is not configured.")

    session = requests.Session()
    try:
        response = session.post(
            f"{base_url}/api/method/login",
            json={"usr": email, "pwd": password},
            timeout=15,
        )
        if response.status_code in (401, 403):
            raise ERPNextAuthenticationError("Invalid ERPNext credentials.")
        response.raise_for_status()

        user_response = session.get(
            f"{base_url}/api/resource/User/{quote(email, safe='')}",
            params={"fields": json.dumps(["name", "full_name", "enabled", "roles"])},
            timeout=15,
        )
        user_response.raise_for_status()
        erp_user = user_response.json()["data"]
        if not erp_user.get("enabled", 1):
            raise ERPNextAuthenticationError("This ERPNext account is disabled.")

        roles = [
            str(item.get("role"))
            for item in erp_user.get("roles", [])
            if isinstance(item, dict) and item.get("role")
        ]
        employee_response = session.get(
            f"{base_url}/api/resource/Employee",
            params={
                "filters": json.dumps([["Employee", "user_id", "=", email]]),
                "fields": json.dumps(["name", "designation", "department", "company"]),
                "limit_page_length": 1,
            },
            timeout=15,
        )
        employee_response.raise_for_status()
        employees = employee_response.json().get("data") or []
        designation = employees[0].get("designation") if employees else None
        cookies = session.cookies.get_dict()
        if not cookies.get("sid"):
            raise ERPNextAuthenticationError("ERPNext login did not create an authenticated session.")
    except ERPNextAuthenticationError:
        raise
    except (requests.RequestException, ValueError, KeyError) as exc:
        raise RuntimeError(f"ERPNext authentication/profile lookup failed: {exc}") from exc
    finally:
        session.close()

    authority = resolve_authority(
        roles,
        designation,
        settings.authority_mapping,
        settings.default_authority_level,
    )
    if authority not in (1, 2, 3):
        raise RuntimeError("Authority mapping values must be 1 (highest), 2, or 3 (lowest).")

    return ERPNextLogin(
        user=User(
            email=erp_user.get("name", email),
            full_name=erp_user.get("full_name") or email,
            authority_level=authority,
            erp_roles=roles,
            designation=designation,
        ),
        cookies=cookies,
    )


def lookup_erpnext_profile_by_email(email: str) -> tuple[list[str], str | None]:
    """Best-effort ERPNext User roles and Employee designation lookup via service token."""
    cleaned_email = (email or "").strip()
    if not cleaned_email:
        return [], None

    settings = get_settings()
    base_url = settings.erpnext_base_url.rstrip("/")
    api_key = getattr(settings, "erpnext_api_key", "")
    api_secret = getattr(settings, "erpnext_api_secret", "")
    if not base_url or not api_key or not api_secret:
        return [], None

    roles: list[str] = []
    designation: str | None = None
    with requests.Session() as session:
        session.headers["Authorization"] = f"token {api_key}:{api_secret}"
        try:
            user_resp = session.get(
                f"{base_url}/api/resource/User/{quote(cleaned_email, safe='')}",
                params={"fields": json.dumps(["name", "enabled", "roles"])},
                timeout=10,
                allow_redirects=False,
            )
            if user_resp.status_code == 200:
                erp_user = user_resp.json().get("data") or {}
                if erp_user.get("enabled", 1):
                    roles = [
                        str(item.get("role"))
                        for item in erp_user.get("roles", [])
                        if isinstance(item, dict) and item.get("role")
                    ]
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass

        try:
            emp_resp = session.get(
                f"{base_url}/api/resource/Employee",
                params={
                    "filters": json.dumps([["Employee", "user_id", "=", cleaned_email]]),
                    "fields": json.dumps(["designation"]),
                    "limit_page_length": 1,
                },
                timeout=10,
                allow_redirects=False,
            )
            if emp_resp.status_code == 200:
                employees = emp_resp.json().get("data") or []
                if employees and isinstance(employees[0], dict):
                    designation = employees[0].get("designation")
        except (requests.RequestException, ValueError, KeyError, TypeError):
            pass

    return roles, designation
