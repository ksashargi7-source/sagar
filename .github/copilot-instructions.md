# Copilot instructions

Before making changes, read `PROJECT_CONTEXT.md` and `README.md`. This project
is a starter ERPNext RAG assistant; company ERP details, roles, manuals,
credentials, and service endpoints are intentionally not yet provided.

- Preserve the server-side authorization boundary: derive authority only from
  verified ERPNext-backed identity/JWT claims and filter pgvector results in
  PostgreSQL. Never trust access levels or retrieval filters from a client.
- Do not add or fabricate company data, ERP role names, credentials, or
  service URLs. Ask the user for missing integration details.
- Keep secrets out of source control and logs.
- Run `python -m pytest -q` from this project root after code changes.
- Keep `PROJECT_CONTEXT.md` and `README.md` current when architecture,
  configuration, or integration status changes.
