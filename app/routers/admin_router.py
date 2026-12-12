from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from pydantic import BaseModel, Field

from ..auth.jwt import get_current_user
from ..auth.models import User
from ..services.analytics import (
    export_query_logs_csv,
    get_department_breakdown,
    get_filter_options,
    get_overview,
    get_route_breakdown,
    get_storage_stats,
    get_struggles,
    get_top_queries,
    get_top_sources,
    get_trends,
    get_user_queries,
    get_users_summary,
    is_admin_user,
    prune_old_query_logs,
    reset_user_daily_usage,
    revoke_user_sessions,
    set_gap_status,
    set_user_quota,
)

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not is_admin_user(user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Administrator access required.",
        )
    return user


class GapStatusRequest(BaseModel):
    normalized_query: str = Field(min_length=1, max_length=300)
    status: str = Field(pattern="^(open|manual_updated|resolved|ignored)$")
    admin_notes: str = Field(default="", max_length=1000)


class QuotaOverrideRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    daily_limit: int | None = Field(default=None, ge=0, le=10000)


class UserActionRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class PruneLogsRequest(BaseModel):
    retention_days: int = Field(default=90, ge=0, le=3650)


@router.get("/analytics/dashboard")
def analytics_dashboard(
    days: int = Query(default=30, ge=1, le=365),
    department: str | None = Query(default=None),
    auth_provider: str | None = Query(default=None),
    admin: User = Depends(require_admin),
) -> dict:
    return {
        "filters": get_filter_options(),
        "overview": get_overview(days=days, department=department, auth_provider=auth_provider),
        "trends": get_trends(days=days, department=department, auth_provider=auth_provider),
        "routes": get_route_breakdown(days=days, department=department, auth_provider=auth_provider),
        "departments": get_department_breakdown(days=days, department=department, auth_provider=auth_provider),
        "top_queries": get_top_queries(days=days, limit=25, department=department, auth_provider=auth_provider),
        "struggles": get_struggles(days=days, limit=50, department=department, auth_provider=auth_provider),
        "top_sources": get_top_sources(days=days, limit=15, department=department, auth_provider=auth_provider),
        "users": get_users_summary(days=days, department=department, auth_provider=auth_provider),
        "user_queries": get_user_queries(days=days, limit=150, department=department, auth_provider=auth_provider),
        "storage": get_storage_stats(),
    }


@router.get("/analytics/user-queries")
def analytics_user_queries(
    days: int = Query(default=30, ge=1, le=365),
    user_email: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    department: str | None = Query(default=None),
    auth_provider: str | None = Query(default=None),
    limit: int = Query(default=150, ge=1, le=500),
    admin: User = Depends(require_admin),
) -> dict:
    return {
        "queries": get_user_queries(
            days=days,
            user_email=user_email,
            outcome=outcome,
            limit=limit,
            department=department,
            auth_provider=auth_provider,
        )
    }


@router.get("/analytics/export")
def export_analytics(
    days: int = Query(default=30, ge=1, le=365),
    department: str | None = Query(default=None),
    auth_provider: str | None = Query(default=None),
    admin: User = Depends(require_admin),
):
    csv_data = export_query_logs_csv(days=days, department=department, auth_provider=auth_provider)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="erp_chatbot_query_logs.csv"'},
    )


@router.post("/controls/gap-status")
def update_gap_status(
    payload: GapStatusRequest,
    admin: User = Depends(require_admin),
) -> dict:
    set_gap_status(
        payload.normalized_query,
        payload.status,
        payload.admin_notes,
        admin.email,
    )
    return {"status": "ok"}


@router.post("/controls/quota")
def update_user_quota(
    payload: QuotaOverrideRequest,
    admin: User = Depends(require_admin),
) -> dict:
    set_user_quota(payload.email, payload.daily_limit, admin.email)
    return {"status": "ok"}


@router.post("/controls/quota/reset")
def reset_quota(
    payload: UserActionRequest,
    admin: User = Depends(require_admin),
) -> dict:
    reset_user_daily_usage(payload.email)
    return {"status": "ok"}


@router.post("/controls/session/revoke")
def revoke_session(
    payload: UserActionRequest,
    admin: User = Depends(require_admin),
) -> dict:
    revoked = revoke_user_sessions(payload.email)
    return {"status": "ok", "revoked_sessions": revoked}


@router.post("/controls/logs/prune")
def prune_logs(
    payload: PruneLogsRequest,
    admin: User = Depends(require_admin),
) -> dict:
    deleted = prune_old_query_logs(payload.retention_days)
    return {"status": "ok", "deleted_rows": deleted}
