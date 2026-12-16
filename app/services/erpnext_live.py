from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import quote

import requests

from ..auth.models import User
from ..config import get_settings
from .guardrails import (
    item_code_requested,
    live_doctype_target,
    live_list_scope,
    live_status_count_target,
    needs_live_material_request_lookup,
    needs_live_purchase_order_lookup,
    requested_status_filter,
    requests_personal_records,
)
from .erpnext_sessions import (
    ERPNextSessionError,
    delete_erpnext_session,
    load_erpnext_session,
)

PAGE_SIZE = 500
ITEM_GROUP_FIELDS = ["name", "parent_item_group", "is_group"]
ITEM_FIELDS = ["name", "item_name", "item_group", "disabled", "is_stock_item"]
MATERIAL_REQUEST_FIELDS = [
    "name",
    "material_request_type",
    "status",
    "transaction_date",
    "schedule_date",
    "company",
    "set_warehouse",
    "owner",
]
BIN_FIELDS = [
    "item_code",
    "warehouse",
    "actual_qty",
    "projected_qty",
    "reserved_qty",
]
PURCHASE_ORDER_FIELDS = [
    "name",
    "supplier",
    "status",
    "transaction_date",
    "grand_total",
    "owner",
]
LIVE_SEARCH_FIELDS = {
    "Material Request": (
        MATERIAL_REQUEST_FIELDS,
        ("name", "material_request_type", "status", "set_warehouse"),
    ),
    "Purchase Order": (
        PURCHASE_ORDER_FIELDS,
        ("name", "supplier", "status"),
    ),
    "Bin": (
        BIN_FIELDS,
        ("item_code", "warehouse"),
    ),
    "Item": (ITEM_FIELDS, ("name", "item_name", "item_group")),
    "Item Group": (ITEM_GROUP_FIELDS, ("name", "parent_item_group")),
    "Department": (["name"], ("name",)),
}
LIVE_COUNT_FIELDS = {
    "Item": ["name"],
    "Item Group": ["name"],
    "Department": ["name"],
}
LIVE_LIST_FIELDS = {
    "Item": ["name", "item_name"],
    "Item Group": ["name"],
    "Department": ["name"],
}


class ERPNextPermissionError(Exception):
    pass


class ERPNextLiveError(RuntimeError):
    pass


def _check_response(response: requests.Response, operation: str) -> None:
    if response.status_code == 401:
        raise ERPNextSessionError("Your ERPNext session expired. Sign in again.")
    if response.status_code == 403:
        raise ERPNextPermissionError(
            f"Your ERPNext account is not permitted to read {operation}."
        )
    if 300 <= response.status_code < 400:
        raise ERPNextLiveError(f"ERPNext redirected the {operation} request.")
    try:
        response.raise_for_status()
    except requests.HTTPError as exc:
        raise ERPNextLiveError(
            f"ERPNext {operation} request failed with HTTP {response.status_code}."
        ) from exc


def _open_user_session(user: User) -> requests.Session:
    settings = get_settings()
    use_service_account = getattr(settings, "erpnext_use_service_account", False)
    api_key = getattr(settings, "erpnext_api_key", "")
    api_secret = getattr(settings, "erpnext_api_secret", "")
    if use_service_account and api_key and api_secret:
        base_url = settings.erpnext_base_url.rstrip("/")
        if not base_url:
            raise ERPNextLiveError("ERPNEXT_BASE_URL is not configured.")
        session = requests.Session()
        session.headers["Authorization"] = f"token {api_key}:{api_secret}"
        return session

    cookies = load_erpnext_session(user)
    session = requests.Session()
    session.cookies.update(cookies)
    try:
        response = session.get(
            f"{settings.erpnext_base_url.rstrip('/')}/api/method/frappe.auth.get_logged_user",
            timeout=15,
            allow_redirects=False,
        )
        _check_response(response, "session validation")
        logged_in_user = response.json().get("message")
    except (ERPNextSessionError, ERPNextPermissionError, ERPNextLiveError):
        session.close()
        raise
    except requests.RequestException as exc:
        session.close()
        raise ERPNextLiveError("Could not reach ERPNext to validate your session.") from exc
    except (ValueError, AttributeError) as exc:
        session.close()
        raise ERPNextLiveError("ERPNext returned an invalid session response.") from exc

    if not isinstance(logged_in_user, str) or logged_in_user.casefold() != user.email.casefold():
        session.close()
        raise ERPNextSessionError("The ERPNext session identity does not match your signed-in account.")
    return session


def revoke_erpnext_session(user: User) -> None:
    settings = get_settings()
    try:
        cookies = load_erpnext_session(user)
    except ERPNextSessionError:
        delete_erpnext_session(user)
        return

    session = requests.Session()
    session.cookies.update(cookies)
    try:
        try:
            response = session.post(
                f"{settings.erpnext_base_url.rstrip('/')}/api/method/logout",
                timeout=15,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ERPNextLiveError("Could not confirm logout with ERPNext.") from exc
        if response.status_code not in (200, 401):
            _check_response(response, "logout")
    finally:
        session.close()
        delete_erpnext_session(user)


def _fetch_all(
    session: requests.Session,
    doctype: str,
    fields: list[str],
) -> list[dict[str, Any]]:
    settings = get_settings()
    url = f"{settings.erpnext_base_url.rstrip('/')}/api/resource/{quote(doctype, safe='')}"
    records: list[dict[str, Any]] = []
    start = 0
    while True:
        try:
            response = session.get(
                url,
                params={
                    "fields": json.dumps(fields),
                    "limit_start": start,
                    "limit_page_length": PAGE_SIZE,
                },
                timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ERPNextLiveError(f"Could not retrieve {doctype} records from ERPNext.") from exc
        _check_response(response, doctype)
        try:
            page = response.json().get("data")
        except (ValueError, AttributeError) as exc:
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.") from exc
        if not isinstance(page, list):
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.")
        records.extend(record for record in page if isinstance(record, dict))
        if len(page) < PAGE_SIZE:
            return records
        start += PAGE_SIZE


def fetch_item_groups(user: User) -> list[dict[str, Any]]:
    session = _open_user_session(user)
    try:
        return _fetch_all(session, "Item Group", ITEM_GROUP_FIELDS)
    finally:
        session.close()


def _search_records(
    session: requests.Session,
    doctype: str,
    fields: list[str],
    search_fields: tuple[str, ...],
    terms: list[str],
    *,
    all_matches: bool = False,
) -> list[dict[str, Any]]:
    if not terms:
        raise ERPNextLiveError("A search term is required for filtered live searches.")

    settings = get_settings()
    filters = [
        [doctype, field, "like", f"%{term}%"]
        for term in terms
        for field in search_fields
    ]
    page_size = PAGE_SIZE if all_matches else 21
    records: list[dict[str, Any]] = []
    start = 0
    while True:
        try:
            response = session.get(
                f"{settings.erpnext_base_url.rstrip('/')}/api/resource/{quote(doctype, safe='')}",
                params={
                    "fields": json.dumps(fields),
                    "or_filters": json.dumps(filters),
                    "limit_start": start,
                    "limit_page_length": page_size,
                },
                timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ERPNextLiveError(f"Could not search live {doctype} records.") from exc
        _check_response(response, doctype)
        try:
            page = response.json().get("data")
        except (ValueError, AttributeError) as exc:
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.") from exc
        if not isinstance(page, list):
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.")
        records.extend(record for record in page if isinstance(record, dict))
        if not all_matches or len(page) < page_size:
            return records
        start += page_size


def _verify_read_access(session: requests.Session, doctype: str) -> None:
    settings = get_settings()
    try:
        response = session.get(
            f"{settings.erpnext_base_url.rstrip('/')}/api/resource/{quote(doctype, safe='')}",
            params={
                "fields": json.dumps(["name"]),
                "limit_start": 0,
                "limit_page_length": 1,
            },
            timeout=30,
            allow_redirects=False,
        )
    except requests.RequestException as exc:
        raise ERPNextLiveError(f"Could not verify read access to {doctype}.") from exc
    _check_response(response, doctype)
    try:
        records = response.json().get("data")
    except (ValueError, AttributeError) as exc:
        raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.") from exc
    if not isinstance(records, list):
        raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.")


def _has_linked_erpnext_email(user: User) -> bool:
    email = (user.email or "").strip().lower()
    return bool(email) and not email.endswith("@mmos.m-mines.in")


def _status_filters_for(doctype: str, status_filter: str | None) -> list[list[Any]]:
    if not status_filter:
        return []
    if doctype == "Purchase Order" and status_filter in {"Pending", "Open"}:
        return [[doctype, "status", "in", ["To Receive and Bill", "To Bill", "To Receive"]]]
    if doctype == "Material Request" and status_filter == "Open":
        return [[doctype, "status", "in", ["Pending", "Partially Ordered", "Partially Received"]]]
    return [[doctype, "status", "=", status_filter]]


def _fetch_filtered_records(
    session: requests.Session,
    doctype: str,
    fields: list[str],
    *,
    filters: list[list[Any]] | None = None,
    or_filters: list[list[Any]] | None = None,
    order_by: str = "modified desc",
    limit: int = 20,
    fetch_all: bool = False,
) -> list[dict[str, Any]]:
    settings = get_settings()
    page_size = PAGE_SIZE if fetch_all else limit
    records: list[dict[str, Any]] = []
    start = 0
    while True:
        params: dict[str, Any] = {
            "fields": json.dumps(fields),
            "limit_start": start,
            "limit_page_length": page_size,
            "order_by": order_by,
        }
        if filters:
            params["filters"] = json.dumps(filters)
        if or_filters:
            params["or_filters"] = json.dumps(or_filters)
        try:
            response = session.get(
                f"{settings.erpnext_base_url.rstrip('/')}/api/resource/{quote(doctype, safe='')}",
                params=params,
                timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ERPNextLiveError(f"Could not search live {doctype} records.") from exc
        _check_response(response, doctype)
        try:
            page = response.json().get("data")
        except (ValueError, AttributeError) as exc:
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.") from exc
        if not isinstance(page, list):
            raise ERPNextLiveError(f"ERPNext returned an invalid {doctype} response.")
        records.extend(record for record in page if isinstance(record, dict))
        if not fetch_all or len(page) < page_size:
            return records
        start += page_size


def search_live_records(
    user: User,
    question: str,
    *,
    complete_count_doctype: str | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, str]]:
    """Search only the live DocType explicitly targeted by the question."""
    records = {doctype: [] for doctype in LIVE_SEARCH_FIELDS}
    warnings: dict[str, str] = {}
    terms = _search_terms(question)
    status_count = live_status_count_target(question)
    status_filter = requested_status_filter(question)
    personal_only = requests_personal_records(question)
    target_doctype = live_doctype_target(
        question,
        complete_count_doctype=complete_count_doctype,
    )
    if not target_doctype and status_count:
        target_doctype = status_count[0]
    list_doctype = live_list_scope(question)
    target_doctypes = {target_doctype} if target_doctype else set()
    if not target_doctypes:
        warnings["query"] = "No targeted live DocType applies to this question."
        return records, warnings

    session = _open_user_session(user)
    try:
        for doctype, (fields, search_fields) in LIVE_SEARCH_FIELDS.items():
            if doctype not in target_doctypes:
                continue
            try:
                if personal_only and doctype in {"Purchase Order", "Material Request"}:
                    if not _has_linked_erpnext_email(user):
                        identity = user.full_name or user.email
                        warnings[doctype] = (
                            f"Your MM OS account ({identity}) does not have a linked "
                            f"corporate ERPNext email, so I cannot filter {doctype} records by 'my'. "
                            f"Ask with a specific record ID, supplier, or 'recent {doctype}s' instead."
                        )
                        continue

                extra_filters: list[list[Any]] = []
                if personal_only and doctype in {"Purchase Order", "Material Request"}:
                    extra_filters.append([doctype, "owner", "=", user.email])

                if status_count and doctype == status_count[0]:
                    extra_filters.extend(_status_filters_for(doctype, status_count[1]))
                    records[doctype] = _fetch_filtered_records(
                        session,
                        doctype,
                        ["name", "status"],
                        filters=extra_filters,
                        fetch_all=True,
                    )
                elif doctype == complete_count_doctype:
                    records[doctype] = _fetch_all(
                        session, doctype, LIVE_COUNT_FIELDS[doctype]
                    )
                elif complete_count_doctype is not None:
                    continue
                elif doctype == list_doctype and not terms:
                    records[doctype] = _fetch_all(
                        session, doctype, LIVE_LIST_FIELDS[doctype]
                    )
                elif (
                    doctype in {"Purchase Order", "Material Request"}
                    and not terms
                    and (
                        personal_only
                        or status_filter is not None
                        or "recent" in question.lower()
                        or "latest" in question.lower()
                    )
                ):
                    extra_filters.extend(_status_filters_for(doctype, status_filter))
                    records[doctype] = _fetch_filtered_records(
                        session,
                        doctype,
                        fields,
                        filters=extra_filters or None,
                        order_by="transaction_date desc, modified desc",
                        limit=15,
                    )
                elif not terms and (
                    doctype != "Material Request"
                    or needs_live_material_request_lookup(question)
                ):
                    warnings[doctype] = {
                        "Item": "Which item name or code should I look up?",
                        "Item Group": "Which item group should I look up?",
                        "Department": "Which department should I look up?",
                        "Material Request": "Which Material Request number should I look up?",
                        "Purchase Order": "Which Purchase Order number, supplier, or recent POs should I look up?",
                        "Bin": "Which item code or warehouse should I check stock for?",
                    }[doctype]
                elif terms:
                    if doctype == "Material Request" and not needs_live_material_request_lookup(question):
                        _verify_read_access(session, doctype)
                    elif doctype == "Purchase Order" and not needs_live_purchase_order_lookup(question):
                        _verify_read_access(session, doctype)
                    elif extra_filters or status_filter:
                        extra_filters.extend(_status_filters_for(doctype, status_filter))
                        or_filters = [
                            [doctype, field, "like", f"%{term}%"]
                            for term in terms
                            for field in search_fields
                        ]
                        records[doctype] = _fetch_filtered_records(
                            session,
                            doctype,
                            fields,
                            filters=extra_filters or None,
                            or_filters=or_filters,
                            limit=20,
                        )
                    else:
                        fields_to_fetch = fields
                        fields_to_search = search_fields
                        if doctype == "Item":
                            if item_code_requested(question):
                                fields_to_fetch = ["name"]
                                fields_to_search = ("name",)
                            else:
                                fields_to_fetch = ["name", "item_name"]
                                fields_to_search = ("name", "item_name")
                        records[doctype] = _search_records(
                            session,
                            doctype,
                            fields_to_fetch,
                            fields_to_search,
                            terms,
                            all_matches=doctype == list_doctype,
                        )
                elif doctype == "Material Request":
                    _verify_read_access(session, doctype)
                elif doctype == "Purchase Order":
                    _verify_read_access(session, doctype)
            except ERPNextPermissionError:
                warnings[doctype] = f"Your ERPNext account cannot read {doctype}."
            except ERPNextLiveError:
                warnings[doctype] = f"Live search for {doctype} is unavailable."
    finally:
        session.close()
    return records, warnings


_SEARCH_STOP_WORDS = {
    "a", "able", "about", "after", "all", "an", "and", "appearing", "approved",
    "are", "available", "because", "before", "bill", "but", "by", "can",
    "cancelled", "cannot", "cant", "check", "closed", "code", "coming",
    "company", "completed", "could", "count", "create", "current", "date",
    "department", "departments", "details", "disabled", "display", "do", "does",
    "draft", "enabled", "erp", "erpnext", "fetch", "find", "finding", "for",
    "from", "get", "getting", "give", "group", "groups", "has", "have", "how",
    "i", "in", "into", "inventory", "is", "item", "items", "latest", "list",
    "live", "look", "lookup", "many", "material", "me", "mine", "mr", "my",
    "name", "need", "not", "number", "of", "once", "only", "onto", "open",
    "order", "orders", "own", "pending", "please", "po", "process", "product",
    "products", "purchase", "purchased", "purpose", "qty", "quantity",
    "receive", "recent", "record", "records", "rejected", "request",
    "requests", "retrieve", "search", "should", "show", "showing", "since",
    "sku", "status", "steps", "stock", "submitted", "the", "there", "to",
    "tried", "trying", "type", "unable", "up", "used", "using", "want",
    "warehouse", "we", "what", "when", "where", "which", "while", "why",
    "with", "within", "without", "work", "works", "would",
}


def _search_terms(question: str) -> list[str]:
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9._/-]*", question)
    return [word for word in words if word.casefold() not in _SEARCH_STOP_WORDS][:5]


