from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt
import pytest

from app.auth import jwt as app_jwt
from app.auth import mmos
from app.auth.models import MMOSPinLoginRequest, MMOSRedeemRequest, MMOSSessionRequest, User
from app.routers import auth_router
from app.services import erpnext_live


def _b64u(n: int) -> str:
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def test_open_user_session_uses_shared_service_account_when_enabled(monkeypatch):
    monkeypatch.setattr(
        erpnext_live,
        "get_settings",
        lambda: SimpleNamespace(
            erpnext_base_url="https://erp.example.invalid",
            erpnext_use_service_account=True,
            erpnext_api_key="service-key",
            erpnext_api_secret="service-secret",
        ),
    )
    mmos_user = User(
        email="mm05@m-mines.com",
        full_name="Operator",
        authority_level=3,
        auth_provider="mmos",
        employee_code="MM05",
    )

    session = erpnext_live._open_user_session(mmos_user)
    try:
        assert session.headers["Authorization"] == "token service-key:service-secret"
    finally:
        session.close()


def test_mmos_pin_login_authenticates_and_maps_authority(monkeypatch):
    calls = []

    class FakeSession:
        def post(self, url, **kwargs):
            calls.append(("POST", url, kwargs))
            if url.endswith("/api/auth/pin"):
                assert kwargs["json"] == {"employee_code": "MM05", "pin": "1234"}
                return SimpleNamespace(status_code=200, raise_for_status=lambda: None)
            if url.endswith("/api/auth/logout"):
                return SimpleNamespace(status_code=200)
            raise AssertionError(f"Unexpected POST {url}")

        def get(self, url, **kwargs):
            calls.append(("GET", url, kwargs))
            assert url == "https://mmos.example.invalid/api/me"
            return SimpleNamespace(
                status_code=200,
                raise_for_status=lambda: None,
                json=lambda: {
                    "user": {
                        "employee_code": "MM05",
                        "name": "Asha Rao",
                        "email": "asha@m-mines.com",
                        "department": "Purchase",
                        "band": "L2",
                        "approval_level": "L3 (HOD)",
                        "is_platform_admin": False,
                    },
                    "services": [
                        {"slug": "erp-assistant", "roles": ["viewer"]},
                    ],
                },
            )

        def close(self):
            calls.append(("CLOSE", "", {}))

    monkeypatch.setattr(
        mmos,
        "get_settings",
        lambda: SimpleNamespace(
            mmos_base_url="https://mmos.example.invalid",
            mmos_service_slug="erp-assistant",
            authority_mapping={"Manager": 2},
            default_authority_level=3,
        ),
    )
    monkeypatch.setattr(mmos.requests, "Session", FakeSession)
    monkeypatch.setattr(
        mmos,
        "lookup_erpnext_profile_by_email",
        lambda email: (["Purchase User"], "Purchase Lead"),
    )

    user = mmos.authenticate_mmos_pin(" MM05 ", "1234")

    assert user.email == "asha@m-mines.com"
    assert user.full_name == "Asha Rao"
    assert user.employee_code == "MM05"
    assert user.department == "Purchase"
    assert user.auth_provider == "mmos"
    assert user.authority_level == 2
    assert user.erp_roles == ["Purchase User", "viewer"]
    assert any(method == "POST" and url.endswith("/api/auth/logout") for method, url, _ in calls)


def test_mmos_pin_login_rejects_bad_credentials(monkeypatch):
    class FakeSession:
        def post(self, url, **kwargs):
            if url.endswith("/api/auth/pin"):
                return SimpleNamespace(
                    status_code=401,
                    json=lambda: {"message": "Incorrect employee code or PIN."},
                )
            return SimpleNamespace(status_code=200)

        def close(self):
            pass

    monkeypatch.setattr(
        mmos,
        "get_settings",
        lambda: SimpleNamespace(mmos_base_url="https://mmos.example.invalid"),
    )
    monkeypatch.setattr(mmos.requests, "Session", FakeSession)

    with pytest.raises(mmos.MMOSAuthenticationError, match="Incorrect employee code or PIN"):
        mmos.authenticate_mmos_pin("MM05", "0000")


def test_mmos_pin_login_reports_origin_denied_clearly(monkeypatch):
    class FakeSession:
        def post(self, url, **kwargs):
            if url.endswith("/api/auth/pin"):
                return SimpleNamespace(
                    status_code=403,
                    json=lambda: {"error": "origin_denied"},
                )
            return SimpleNamespace(status_code=200)

        def close(self):
            pass

    monkeypatch.setattr(
        mmos,
        "get_settings",
        lambda: SimpleNamespace(mmos_base_url="https://mmos.example.invalid"),
    )
    monkeypatch.setattr(mmos.requests, "Session", FakeSession)

    with pytest.raises(mmos.MMOSAuthenticationError, match="origin_denied"):
        mmos.authenticate_mmos_pin("MM119", "1234")


def test_mmos_sso_token_verification_and_redeem_flow(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode("ascii")
    numbers = private_key.public_key().public_numbers()
    jwk_entry = {
        "kty": "RSA",
        "kid": "mmos-test-key",
        "use": "sig",
        "alg": "RS256",
        "n": _b64u(numbers.n),
        "e": _b64u(numbers.e),
    }

    mmos._JWKS_KEYS.clear()
    mmos._JWKS_LAST_FETCH = 0.0
    test_settings = SimpleNamespace(
        mmos_base_url="https://mmos.example.invalid",
        mmos_issuer="https://m-mines.in",
        mmos_service_slug="erp-assistant",
        streamlit_app_url="http://localhost:8501",
        authority_mapping={"IT": 1},
        default_authority_level=3,
        jwt_secret="unit-test-secret",
        jwt_algorithm="HS256",
        jwt_expire_minutes=60,
    )
    monkeypatch.setattr(mmos, "get_settings", lambda: test_settings)
    monkeypatch.setattr(auth_router, "get_settings", lambda: test_settings)
    monkeypatch.setattr(app_jwt, "get_settings", lambda: test_settings)
    monkeypatch.setattr(
        mmos.requests,
        "get",
        lambda *args, **kwargs: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"keys": [jwk_entry]},
        ),
    )
    monkeypatch.setattr(
        mmos,
        "lookup_erpnext_profile_by_email",
        lambda email: (["System Manager"], None),
    )
    monkeypatch.setattr(auth_router, "save_provider_session", lambda email, provider: "mmos-sess-1")
    monkeypatch.setattr(auth_router, "log_event", lambda *args, **kwargs: None)

    now = datetime.now(timezone.utc)
    service_token = jwt.encode(
        {
            "iss": "https://m-mines.in",
            "sub": "user:123",
            "aud": "erp-assistant",
            "jti": "jti-123",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
            "emp": "MM01",
            "email": "cto@m-mines.com",
            "name": "Chief Officer",
            "dept": "IT",
            "band": "L1",
            "roles": ["admin"],
            "platform_admin": True,
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "mmos-test-key"},
    )

    session_res = auth_router.mmos_accept_session(MMOSSessionRequest(token=service_token))
    assert session_res["ok"] is True
    assert session_res["redirect_url"].startswith("http://localhost:8501/?mmos_code=")
    code = session_res["redirect_url"].split("mmos_code=")[1]

    redeemed = auth_router.mmos_redeem(MMOSRedeemRequest(code=code))
    assert redeemed.user["email"] == "cto@m-mines.com"
    assert redeemed.user["employee_code"] == "MM01"
    assert redeemed.user["authority_level"] == 1
    assert redeemed.user["auth_provider"] == "mmos"

    # Reusing the one-time code fails closed
    with pytest.raises(Exception):
        auth_router.mmos_redeem(MMOSRedeemRequest(code=code))

    # Wrong audience is rejected
    bad_aud_token = jwt.encode(
        {
            "iss": "https://m-mines.in",
            "sub": "user:123",
            "aud": "itemcode",
            "jti": "jti-456",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        private_pem,
        algorithm="RS256",
        headers={"kid": "mmos-test-key"},
    )
    with pytest.raises(mmos.MMOSAuthenticationError):
        mmos.verify_mmos_service_token(bad_aud_token)


def test_mmos_jwt_authenticates_with_provider_session(monkeypatch):
    test_settings = SimpleNamespace(
        jwt_secret="unit-test-secret",
        jwt_algorithm="HS256",
        jwt_expire_minutes=60,
    )
    monkeypatch.setattr(app_jwt, "get_settings", lambda: test_settings)
    checked = []

    def fake_ensure_active(session_id, email, auth_provider):
        checked.append((session_id, email, auth_provider))

    monkeypatch.setattr(app_jwt, "ensure_provider_session_active", fake_ensure_active)

    user = User(
        email="mm19@mmos.m-mines.in",
        full_name="Floor Staff",
        authority_level=3,
        auth_provider="mmos",
        employee_code="MM19",
    )
    token = app_jwt.create_access_token(user, "mmos-sess-42")
    parsed = app_jwt.get_current_user(SimpleNamespace(credentials=token))

    assert parsed.email == "mm19@mmos.m-mines.in"
    assert parsed.auth_provider == "mmos"
    assert parsed.employee_code == "MM19"
    assert checked == [("mmos-sess-42", "mm19@mmos.m-mines.in", "mmos")]
