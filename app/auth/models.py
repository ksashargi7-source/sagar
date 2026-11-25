from __future__ import annotations

from pydantic import BaseModel, Field


class User(BaseModel):
    email: str
    full_name: str
    authority_level: int = Field(ge=1, le=3)
    erp_roles: list[str] = Field(default_factory=list)
    designation: str | None = None
    erpnext_session_id: str | None = Field(default=None, exclude=True, repr=False)

    def public_dict(self) -> dict:
        return {
            "email": self.email,
            "full_name": self.full_name,
            "authority_level": self.authority_level,
            "erp_roles": self.erp_roles,
            "designation": self.designation,
        }


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict
