from __future__ import annotations

from pydantic import BaseModel, Field


class User(BaseModel):
    email: str
    full_name: str
    authority_level: int = Field(ge=1, le=3)
    erp_roles: list[str] = Field(default_factory=list)
    designation: str | None = None
    auth_provider: str = "erpnext"
    employee_code: str | None = None
    department: str | None = None
    erpnext_session_id: str | None = Field(default=None, exclude=True, repr=False)

    def public_dict(self) -> dict:
        data = {
            "email": self.email,
            "full_name": self.full_name,
            "authority_level": self.authority_level,
            "erp_roles": self.erp_roles,
            "designation": self.designation,
            "auth_provider": self.auth_provider,
        }
        if self.employee_code:
            data["employee_code"] = self.employee_code
        if self.department:
            data["department"] = self.department
        return data


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class MMOSPinLoginRequest(BaseModel):
    employee_code: str = Field(min_length=1, max_length=64)
    pin: str = Field(min_length=1, max_length=64)


class MMOSSessionRequest(BaseModel):
    token: str = Field(min_length=10, max_length=8192)


class MMOSRedeemRequest(BaseModel):
    code: str = Field(min_length=8, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict
