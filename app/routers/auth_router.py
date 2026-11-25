from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError

from ..auth.erpnext import ERPNextAuthenticationError, authenticate_erpnext
from ..auth.jwt import create_access_token, get_current_user
from ..auth.models import LoginRequest, TokenResponse, User
from ..services.audit import log_event
from ..services.erpnext_live import ERPNextLiveError, revoke_erpnext_session
from ..services.erpnext_sessions import save_erpnext_session

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest) -> TokenResponse:
    try:
        login_result = authenticate_erpnext(request.email, request.password)
        session_id = save_erpnext_session(login_result.user.email, login_result.cookies)
    except ERPNextAuthenticationError as exc:
        log_event("login_failed", email=request.email, reason=str(exc))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        log_event("erpnext_error", email=request.email, error=type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not create the secure ERPNext session. Check API configuration and database availability.",
        ) from exc

    log_event(
        "login_ok",
        email=login_result.user.email,
        authority_level=login_result.user.authority_level,
        erp_roles=login_result.user.erp_roles,
    )
    return TokenResponse(
        access_token=create_access_token(login_result.user, session_id),
        user=login_result.user.public_dict(),
    )


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return user.public_dict()


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: User = Depends(get_current_user)) -> Response:
    try:
        revoke_erpnext_session(user)
    except ERPNextLiveError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not revoke the server-side ERPNext session.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
