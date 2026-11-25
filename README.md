# ERPNext Support RAG

A starter for the **M-Mines RAG system**, an ERPNext-authenticated support
assistant. It follows the provided design: ERPNext login, authority-level
mapping, a PostgreSQL daily quota, pgvector retrieval filtered by authority,
an OpenAI-compatible Bharat Router/Qwen response path, and a Streamlit chat UI.

**The local PostgreSQL/pgvector schema, Ollama embedding model, and read-only
live Item, Item Group, and Department access have been verified with one
ERPNext account.** Material Request lookup is now configured but still needs
live verification with an account that has that DocType's read permission.
Validate other employee accounts and the configured chat-completions endpoint
before production. Manuals in `manuals\` are indexed only after you run the
ingestion command.

## Architecture

```text
Streamlit UI
  ├─ ERPNext email/password ──> ERPNext /api/method/login
  │                              └─ User roles + Employee designation
  └─ Local JWT + question ────> FastAPI
                                 ├─ JWT identity and authority level
                                 ├─ PostgreSQL atomic daily quota (default 50)
                                 ├─ Ollama-compatible embedding endpoint
                                 ├─ Hybrid pgvector + PostgreSQL full-text retrieval
                                 │  with authority and relevance filtering
                                 ├─ ERPNext Item / Item Group / Department lookups
                                 │  plus targeted Material Request reads
                                 │  under the signed-in user's permissions
                                 └─ Bharat Router chat-completions API (Qwen model)
```

The local JWT contains the resolved user identity and authority, not the
ERPNext password or session cookie. Levels follow the supplied order: `1` is
the highest authority, `2` is the middle tier, and `3` is the broadest/lowest
tier. A level 1 user can retrieve all document levels; level 2 can retrieve
levels 2 and 3; level 3 can retrieve only level 3. Retrieval derives its SQL
predicate from the verified token and re-checks returned rows. The vector
filter is the authorization boundary; prompt/output guardrails are additional
protections, not replacements for access control.

Retrieval combines vector similarity with PostgreSQL full-text matches using
reciprocal-rank fusion. A passage must either match all meaningful query terms
in full text or pass a conservative cosine-distance cutoff (0.33); weak matches
are withheld instead of being sent to the model. The assistant asks for scope
for unsupported group types and is instructed not to invent totals from partial
manual search results. The configured default for an unscoped group count is
the live ERPNext Item Group DocType. Procedure answers use numbered steps with
the documented ERPNext menu path/action first on its own line, followed by a
brief explanation on the next indented line. Explanations are normally one
sentence of 20 words or fewer; choices are explained briefly. Include at least
five steps when the authorized manual context documents five or more distinct
actions. Use fewer when it does not; do not pad or invent steps.

Live ERPNext is queried only for explicit record, list, or count requests.
Definitions and procedures use authorized manuals only; procedural answers
contain concise numbered steps without extra ERPNext record information.
Explicit Item, Item Group, and Department list requests return all records
visible to the signed-in user. Exact unfiltered counts are also fetched from
ERPNext. Item, Item Group, Department, and targeted Material Request lookups
are supported; common procedural `MR` shorthand is treated as Material Request
for manual retrieval, not as a live lookup. A second server-side response
filter discards any records that do not match the question's targeted
DocType. ERPNext applies the signed-in user's permissions and a 403 is reported
as a read-access denial. Live answers contain only requested names, item
codes, totals, or explicitly requested Material Request fields; they are never
sent to the LLM endpoint.
Role labels read from ERPNext
at sign-in and authorized manual passages are included in the answer prompt so
role-specific manual rules can be applied. Role labels are identity context,
not proof of write permission. The API does not attempt create, submit, or
approve operations; a successful Material Request read confirms read access
only. If an explicit live lookup is unavailable or denied, the response
reports the issue instead of adding unrelated manual guidance.

The app stores the ERPNext session cookie encrypted in PostgreSQL; only an
opaque session ID is present in the signed app token. All live record requests
are read-only. Exact unfiltered counts are paginated for Item, Item Group, and
Department records visible to that user; filtered or unsupported totals are
not inferred from partial search results.

## Streamlit interface

The chat UI uses a light, assistant-style workspace inspired by the supplied
reference: M-Mines branding and session navigation in a left sidebar, a
centered welcome screen with a soft purple orb, suggestion prompts, and a
chat-first main area. Home, Explore, Library, and History appear as
icon-labeled buttons in a compact two-column sidebar grid and retain the
app's existing conversation and source features. The sidebar navigation uses
a sky-blue active-button accent configured in `.streamlit/config.toml`; the
supplied Minines logo is displayed in the sidebar. Recent conversations and
sources remain session-only.

Users can attach one PNG or JPEG screenshot (up to 5 MB) in the chat input.
The screenshot and question are sent to the configured vision model for
analysis; unrelated live ERPNext records are not searched or included. The API
validates image type, size, and dimensions and does not retain the image in
application storage or the database after the request. Multipart handling may
temporarily buffer the upload while the request is processed. The Streamlit
session retains it in memory to show chat history. Redact passwords, API keys,
and other sensitive information before uploading. The default
`BHARAT_ROUTER_VISION_MODEL` is `qwen2.5-vl-7b-instruct`; confirm that model is
available to your configured provider or set the provider's exact model ID in
`.env`. Retrieved live ERPNext records are still not included in the LLM
request.

## Setup (PowerShell)

```powershell
cd D:\erpnext_support_rag
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` before starting:

1. Set `ERPNEXT_BASE_URL` and verify that the role/designation labels in
   `AUTHORITY_MAPPING` exactly match those returned by your ERPNext instance.
   The current supplied mapping is IT/CEO/CTO = level 1, Heads/BD heads/Manager
   = level 2, and all other authenticated users default to level 3.
2. For the optional user-directory export below, configure a dedicated
   read-only ERPNext API integration account in `api_key` and `api_secret`.
   Do not use a personal password or share the token.
3. Set distinct, strong, URL-safe values for `POSTGRES_PASSWORD` and
   `RAG_DB_PASSWORD`. Set the password portion of `DATABASE_URL` to the same
   value as `RAG_DB_PASSWORD`. Keep `.env` local; it is ignored by Git.
4. Configure the embedding service/model. The default expects Ollama and
   `nomic-embed-text` (768 dimensions); the configured dimensions must match
   the model output and cannot be changed after indexing without rebuilding
   the vector column and re-indexing.
5. Set the exact Bharat Router OpenAI-compatible base URL, API key, and text
   model supplied by your company. Confirm that the default
   `BHARAT_ROUTER_VISION_MODEL` is available or set the provider's exact
   vision-model ID.
6. Replace `JWT_SECRET` with a long random secret.
7. Generate an encryption key and set `ERPNEXT_SESSION_ENCRYPTION_KEY` in
   `.env` so per-user ERPNext sessions can be stored safely:

   ```powershell
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

Start PostgreSQL with pgvector from the project root:

```powershell
docker compose up -d
docker compose ps
```

This starts `pgvector/pgvector:pg17` as `minimines-rag-db`, publishes
`localhost:5433`, and persists database files in the `minimines_pgdata` Docker
volume. On first initialization, the container creates the `minimines_rag`
database, enables `vector`, and creates the `rag_app` login used by the
backend. The initialization script only runs when the data volume is empty.
For pgAdmin, register a server using host `localhost`, port `5433`, database
`minimines_rag`, username `rag_app`, and the `RAG_DB_PASSWORD` from `.env`.

The backend creates the `document_chunks`, `daily_usage`, and encrypted
`erpnext_sessions` tables at API startup, and maintains a generated full-text
search column/index on document chunks. The app account needs schema creation
privileges for this. No separate `documents`, `chat_history`, or `users` tables
are used by this starter. `docker compose down` stops the container but
preserves the volume; deleting the volume permanently removes the database
data.

Start the API and UI in separate terminals:

```powershell
uvicorn app.main:app --reload --port 8000
streamlit run ui/streamlit_app.py
```

`/health` is a liveness check. The API startup creates the chunk table and
daily usage table; startup will fail clearly if PostgreSQL is unavailable or
the database user lacks permissions. Start Docker Desktop and wait for Docker
Engine to report running before using `docker compose`.

## ERPNext integration requirements

The login adapter calls `POST /api/method/login`, then reads the logged-in
user from `/api/resource/User/{email}` and finds their Employee record via
`user_id`. The ERPNext account therefore needs permission to read the relevant
User and Employee fields. Verify these endpoints and permissions with your
ERPNext administrator; deployments may customize DocType permissions or field
names. Users with no explicitly mapped role/designation are denied login.

For explicitly requested live lookups, the authenticated ERPNext session is
kept encrypted in the application database and is used for read-only Item,
Item Group, Department, and targeted Material Request searches as that same
signed-in user. Explicit Item, Item Group, and Department lists and supported
counts are paginated and limited by that user's ERPNext permissions. Material
Request searches use standard header fields; child item rows are not
retrieved. Procedures and definitions do not query live records. The shared
API key in `.env` is not used for per-user lookups.

Example mapping (replace names with the exact ERPNext role or designation
labels in your company):

```dotenv
AUTHORITY_MAPPING={"IT":1,"CEO":1,"CTO":1,"Heads":2,"BD heads":2,"Manager":2}
DEFAULT_AUTHORITY_LEVEL=3
```

Role/designation matching is case-insensitive. If several mapped values apply,
the most privileged level (lowest number) wins. Authenticated users without a
matching role/designation default to level 3, as requested. Verify this policy
and exact ERPNext labels with your administrator before production.

## Exporting the ERPNext user directory

The chat login only reads the currently signed-in user's profile; it does not
enumerate the company directory. To export users and their linked Employee
department, create an ERPNext API integration user with only the required
read permissions for the User and Employee DocTypes. Have your ERPNext
administrator approve this access, then put its API key and secret in the
local `.env` as `api_key` and `api_secret`.

Run from the project root:

```powershell
python -m app.export_directory
```

The script uses HTTPS and Frappe token authentication, follows paginated API
results, and writes `exports\erpnext_users_departments.csv` locally. The CSV
is ignored by Git. It includes User email/name/status/type and linked Employee
department/designation; users without an Employee record have blank department
and designation. ERPNext permissions determine which records are returned.

## Indexing documents

Put approved `.md`, `.txt`, or `.docx` manuals under `manuals\` (or approved
data under `data\`), add the required metadata, then run:

```powershell
python -m app.ingest
```

Example:

```text
---
title: Creating a purchase order
authority_level: 3
---
Approved procedure text...
```

DOCX files require a companion metadata file named `<document>.docx.yaml`:

```text
employee-guide.docx
employee-guide.docx.yaml
```

The companion YAML must contain `authority_level` and can also contain `title`.
The ingestion job excludes the library inventory, publication notes, and
quality-review reports from the answer corpus. It uses paragraph-aware chunks
and synchronizes the PostgreSQL index with the current files, removing obsolete
chunk IDs when documents are updated or removed. Files remain on disk.
An empty file corpus is left unchanged to avoid accidentally clearing the
entire index.

To show a downloadable PDF reference beneath an answer, place the PDF in
`manuals\` using the same base filename as its indexed DOCX, for example:

```text
Manual-02-Purchase-Order-v1.1.docx
Manual-02-Purchase-Order-v1.1.docx.yaml
Manual-02-Purchase-Order-v1.1.pdf
```

The DOCX is still the retrieval source; the PDF is only offered as a download
when that DOCX appears among the answer's authorized sources. PDF downloads use
the authenticated API and are checked against the user's document authority.
PDF text is not currently extracted or indexed.

Supported access levels are `1` (IT/CEO/CTO), `2` (Heads/BD heads/Manager),
and `3` (all other users). Under the current approved policy, indexed documents
are available to all three tiers and therefore use level `3`. If this policy
changes, assign levels according to the approved access rule before indexing.
Company-specific ERP document extraction is not implemented.

## Verify

```powershell
python -m pytest
```

Changing `ERPNEXT_SESSION_ENCRYPTION_KEY` makes previously stored sessions
undecryptable; users must sign in again. Keep this key and `.env` in a secret
store in production, and restrict access to database backups because session
cookies are stored there encrypted.

Do not expose the development server publicly as-is. Before production, use
HTTPS, a managed secret store, database backups and access controls, restricted
CORS origins, ERPNext permission review, retention rules for audit logs, and
security testing. The configured daily quota applies per authenticated email
and uses PostgreSQL's server date.
