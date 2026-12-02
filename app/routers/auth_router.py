from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.exc import SQLAlchemyError

from ..auth.erpnext import ERPNextAuthenticationError, authenticate_erpnext
from ..auth.jwt import create_access_token, get_current_user
from ..auth.mmos import (
    MMOSAuthenticationError,
    authenticate_mmos_pin,
    consume_redeem_code,
    create_redeem_code,
    verify_mmos_service_token,
)
from ..auth.models import (
    LoginRequest,
    MMOSPinLoginRequest,
    MMOSRedeemRequest,
    MMOSSessionRequest,
    TokenResponse,
    User,
)
from ..config import get_settings
from ..services.audit import log_event
from ..services.erpnext_live import ERPNextLiveError, revoke_erpnext_session
from ..services.erpnext_sessions import (
    delete_provider_session,
    save_erpnext_session,
    save_provider_session,
)

router = APIRouter(prefix="/auth", tags=["auth"])
mmos_router = APIRouter(prefix="/_mmos", tags=["mmos"])

_MMOS_ACCEPT_HTML = """<!doctype html>
<meta charset="utf-8">
<title>Signing in via MM OS...</title>
<body style="font-family:system-ui,sans-serif;color:#ececec;background:#212121;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;">
<p id="mmos-msg">Signing in via MM OS...</p>
<script>
(function () {
  var frag = window.location.hash || "";
  var m = frag.match(/token=([^&]+)/);
  var msg = document.getElementById("mmos-msg");
  if (!m) { msg.textContent = "No MM OS token in URL."; return; }
  var token = decodeURIComponent(m[1]);
  history.replaceState(null, "", window.location.pathname + window.location.search);
  fetch("/_mmos/session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token: token })
  }).then(function (r) {
    if (!r.ok) throw new Error("rejected");
    return r.json();
  }).then(function (data) {
    if (data && data.redirect_url) {
      window.location.replace(data.redirect_url);
    } else {
      msg.textContent = "Signed in, but no redirect URL configured.";
    }
  }).catch(function () {
    msg.textContent = "MM OS sign-in failed or expired. Launch the tile again from MM OS.";
  });
})();
</script>
</body>
"""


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


@router.post("/mmos/login", response_model=TokenResponse)
def mmos_pin_login(request: MMOSPinLoginRequest) -> TokenResponse:
    try:
        user = authenticate_mmos_pin(request.employee_code, request.pin)
        session_id = save_provider_session(user.email, "mmos")
    except MMOSAuthenticationError as exc:
        log_event("mmos_login_failed", employee_code=request.employee_code, reason=str(exc))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        log_event("mmos_error", employee_code=request.employee_code, error=type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not sign in via MM OS. Check MM OS connectivity and database availability.",
        ) from exc

    log_event(
        "mmos_login_ok",
        email=user.email,
        employee_code=user.employee_code,
        authority_level=user.authority_level,
        erp_roles=user.erp_roles,
    )
    return TokenResponse(
        access_token=create_access_token(user, session_id),
        user=user.public_dict(),
    )


@router.post("/mmos/redeem", response_model=TokenResponse)
def mmos_redeem(request: MMOSRedeemRequest) -> TokenResponse:
    payload = consume_redeem_code(request.code)
    if payload is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired MM OS sign-in code. Launch the app again from MM OS.",
        )
    return TokenResponse(
        access_token=payload["access_token"],
        user=payload["user"],
    )


@router.post("/mmos/token", response_model=TokenResponse)
def mmos_token_login(request: MMOSSessionRequest) -> TokenResponse:
    try:
        user = verify_mmos_service_token(request.token.strip())
        session_id = save_provider_session(user.email, "mmos")
    except MMOSAuthenticationError as exc:
        log_event("mmos_token_failed", reason=str(exc))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        log_event("mmos_token_error", error=type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not verify the MM OS token or create a session.",
        ) from exc

    log_event(
        "mmos_token_ok",
        email=user.email,
        employee_code=user.employee_code,
        authority_level=user.authority_level,
    )
    return TokenResponse(
        access_token=create_access_token(user, session_id),
        user=user.public_dict(),
    )


@mmos_router.get("/health")
def mmos_health() -> dict:
    settings = get_settings()
    return {"status": "ok", "service": settings.mmos_service_slug}


@mmos_router.get("/accept", response_class=HTMLResponse)
def mmos_accept() -> HTMLResponse:
    return HTMLResponse(_MMOS_ACCEPT_HTML)


@mmos_router.post("/session")
def mmos_accept_session(request: MMOSSessionRequest) -> dict:
    try:
        user = verify_mmos_service_token(request.token)
        session_id = save_provider_session(user.email, "mmos")
    except MMOSAuthenticationError as exc:
        log_event("mmos_sso_failed", reason=str(exc))
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    except (RuntimeError, SQLAlchemyError) as exc:
        log_event("mmos_sso_error", error=type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not establish the MM OS session.",
        ) from exc

    access_token = create_access_token(user, session_id)
    code = create_redeem_code(
        {"access_token": access_token, "user": user.public_dict()}
    )
    log_event(
        "mmos_sso_ok",
        email=user.email,
        employee_code=user.employee_code,
        authority_level=user.authority_level,
    )
    app_url = get_settings().streamlit_app_url.rstrip("/")
    return {"ok": True, "redirect_url": f"{app_url}/?mmos_code={code}"}


@router.get("/me")
def me(user: User = Depends(get_current_user)) -> dict:
    return user.public_dict()


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(user: User = Depends(get_current_user)) -> Response:
    try:
        if user.auth_provider == "mmos":
            delete_provider_session(user)
        else:
            revoke_erpnext_session(user)
    except ERPNextLiveError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not revoke the server-side session.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
