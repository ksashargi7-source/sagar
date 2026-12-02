from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from ..config import get_settings
from ..services.erpnext_sessions import (
    ERPNextSessionError,
    ensure_erpnext_session_active,
    ensure_provider_session_active,
)
from .models import User

_bearer = HTTPBearer(auto_error=True)


def create_access_token(user: User, erpnext_session_id: str) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    return jwt.encode(
        {
            "sub": user.email,
            "name": user.full_name,
            "authority_level": user.authority_level,
            "erp_roles": user.erp_roles,
            "designation": user.designation,
            "auth_provider": user.auth_provider,
            "employee_code": user.employee_code,
            "department": user.department,
            "jti": erpnext_session_id,
            "exp": expires,
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
) -> User:
    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        auth_provider = payload.get("auth_provider") or "erpnext"
        user = User(
            email=payload["sub"],
            full_name=payload.get("name") or payload["sub"],
            authority_level=payload["authority_level"],
            erp_roles=payload.get("erp_roles") or [],
            designation=payload.get("designation"),
            auth_provider=auth_provider,
            employee_code=payload.get("employee_code"),
            department=payload.get("department"),
            erpnext_session_id=payload["jti"],
        )
        if auth_provider == "erpnext":
            ensure_erpnext_session_active(user.erpnext_session_id or "", user.email)
        else:
            ensure_provider_session_active(
                user.erpnext_session_id or "",
                user.email,
                auth_provider,
            )
        return user
    except (JWTError, KeyError, TypeError, ValueError, ERPNextSessionError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
            headers={"WWW-Authenticate": "Bearer"},
        )
