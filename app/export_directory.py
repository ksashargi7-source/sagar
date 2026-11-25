"""Export ERPNext users and their Employee department to a local CSV."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import requests

from .config import get_settings

PAGE_SIZE = 500
EXPORT_PATH = Path(__file__).resolve().parent.parent / "exports" / "erpnext_users_departments.csv"


def _fetch_all(
    session: requests.Session,
    endpoint: str,
    fields: list[str],
) -> list[dict[str, Any]]:
    settings = get_settings()
    url = f"{settings.erpnext_base_url.rstrip('/')}/api/resource/{endpoint}"
    records: list[dict[str, Any]] = []
    start = 0
    while True:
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
        response.raise_for_status()
        page = response.json().get("data")
        if not isinstance(page, list):
            raise RuntimeError(f"ERPNext returned an invalid {endpoint} response.")
        records.extend(record for record in page if isinstance(record, dict))
        if len(page) < PAGE_SIZE:
            return records
        start += PAGE_SIZE


def merge_directory(
    users: list[dict[str, Any]],
    employees: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Join ERPNext User and Employee rows without dropping users lacking an Employee."""
    employee_by_user: dict[str, list[dict[str, Any]]] = {}
    for employee in employees:
        user_id = str(employee.get("user_id") or "").strip().casefold()
        if user_id:
            employee_by_user.setdefault(user_id, []).append(employee)

    merged = []
    for user in users:
        email = str(user.get("name") or "")
        linked_employees = employee_by_user.get(email.casefold(), [])
        departments = sorted(
            {str(employee["department"]) for employee in linked_employees if employee.get("department")}
        )
        designations = sorted(
            {str(employee["designation"]) for employee in linked_employees if employee.get("designation")}
        )
        merged.append(
            {
                "email": email,
                "full_name": str(user.get("full_name") or ""),
                "enabled": str(user.get("enabled", "")),
                "user_type": str(user.get("user_type") or ""),
                "department": "; ".join(departments),
                "designation": "; ".join(designations),
            }
        )
    return sorted(merged, key=lambda row: row["email"].casefold())


def export_directory(output_path: Path = EXPORT_PATH) -> int:
    settings = get_settings()
    base_url = settings.erpnext_base_url.rstrip("/")
    if not base_url.startswith("https://"):
        raise RuntimeError("ERPNEXT_BASE_URL must use HTTPS before sending ERPNext credentials.")
    if not settings.erpnext_api_key or not settings.erpnext_api_secret:
        raise RuntimeError(
            "Set ERPNEXT_API_KEY and ERPNEXT_API_SECRET in your local .env "
            "using an approved read-only ERPNext integration account."
        )

    with requests.Session() as session:
        session.headers["Authorization"] = (
            f"token {settings.erpnext_api_key}:{settings.erpnext_api_secret}"
        )
        users = _fetch_all(
            session,
            "User",
            ["name", "full_name", "enabled", "user_type"],
        )
        employees = _fetch_all(
            session,
            "Employee",
            ["user_id", "department", "designation"],
        )

    rows = merge_directory(users, employees)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8-sig") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=["email", "full_name", "enabled", "user_type", "department", "designation"],
        )
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    count = export_directory()
    print(f"Exported {count} ERPNext user records to {EXPORT_PATH}")


if __name__ == "__main__":
    main()
