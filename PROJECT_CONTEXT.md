# Project Handoff: ERPNext Support RAG

This note preserves the project status and decisions for future Copilot chats
opened with `D:\erpnext_support_rag`.

## Goal

Build the M-Mines RAG system, a company ERPNext support assistant, using the
architecture supplied by the user: ERPNext authentication, tiered authority
levels, daily query quota, authority-filtered vector retrieval, and an LLM
response through a configured chat-completions endpoint. The user supplied
authority tiers and local manuals; read-only live lookups have been verified
with one account, but Material Request access, the chat-completions endpoint,
and other employee accounts still need validation.
Do not invent company roles, ERP schema, URLs, or credentials.

## Implemented starter

- FastAPI backend and Streamlit chat UI.
- ERPNext login adapter: `/api/method/login`, then User and Employee resource
  lookups. ERPNext session cookies are encrypted in PostgreSQL; only an
  opaque session ID is put in the signed app JWT. Passwords and cookies are
  not sent back to the browser.
- Optional local user-directory export at `python -m app.export_directory`.
  It reads User and Employee DocTypes using a dedicated read-only Frappe API
  token from local `api_key` and `api_secret` settings (also accepts the
  older `ERPNEXT_API_KEY`/`ERPNEXT_API_SECRET` names) and writes an ignored CSV
  under `exports\`. The user confirmed authorization; a prior run exported
  110 User records visible to that integration account.
- Local JWT containing user identity and configured authority level.
- Role/designation-to-authority mapping: level 1 (IT/CEO/CTO) is highest,
  level 2 (Heads/BD heads/Manager) is middle, and all other authenticated
  ERPNext users default to level 3. If multiple mappings match, the lowest
  numbered (most privileged) level wins.
- PostgreSQL schema initialization for pgvector document chunks and daily
  usage, plus a generated full-text search vector and GIN index. The 50-query
  daily default is atomically enforced per email.
- Local PostgreSQL + pgvector Docker Compose setup on port 5433, with a
  persistent Docker volume and separate `rag_app` database login initialized
  on first database creation.
- Ollama-compatible embedding client; default model `nomic-embed-text` and
  dimension 768.
- pgvector similarity retrieval filtered in SQL by
  `document authority_level >= authenticated_user.authority_level`, with a
  second authorization check on every result. Current document policy makes
  all indexed documents available to all three tiers (document level 3).
- Hybrid retrieval fuses vector and PostgreSQL full-text rankings using
  reciprocal-rank fusion. Chunks without a meaningful full-text match are
  withheld when cosine distance exceeds 0.33; users get an explicit
  insufficient-evidence response rather than a random top-k passage.
- Procedure answers are prompted as numbered steps with documented ERPNext
  menu paths/actions first on their own lines and brief explanations on the next
  indented lines. Explanations should normally be one sentence of 20 words or
  fewer, with brief explanations for choices; the model is told not to invent
  paths, steps, or role permissions. When the authorized context documents at
  least five distinct actions, answers should include at least five numbered
  steps; do not pad answers when it documents fewer.
- Live ERPNext is queried only for explicit record, list, or count requests.
  Definitions and procedures use authorized manuals only. Explicit Item,
  Item Group, and Department list requests return all records visible to the
  signed-in user; supported counts are retrieved completely from ERPNext.
  Material Request lookups require a specific record request; procedural `MR`
  is recognized for manual retrieval but does not trigger a live permission
  check. Live searches are routed to the specifically named DocType, and a
  response-stage filter discards results from any other DocType. Department
  search uses the name field only; Material Request reads return standard
  header fields, not child item rows.
- Live answers contain only requested names, item codes, totals, or explicitly
  requested Material Request fields; they are never sent to the configured
  LLM. ERPNext role labels from the signed-in
  profile and authorized manual passages are sent to the configured model for role-specific guidance.
  Role labels are identity context, not proof of write permission. Live GETs
  validate read access; create, submit, and approval permissions are not tested.
  Sign out and back in after ERPNext role changes. Explicit live lookup errors
  are reported without adding unrelated manual guidance.
- Live counts and explicit lists are paginated through ERPNext; totals are
  never inferred from partial manual passages.
- Explicit but underspecified live-ERP requests ask for an Item, Item Group,
  Material Request, or Department target instead of falling back to unrelated
  manuals.
- OpenAI-compatible Bharat Router chat-completions client, configured for
  Qwen by default, with a separately configurable vision model for screenshots.
- Markdown/text ingestion with required YAML front matter and DOCX ingestion
  with a companion `.docx.yaml` metadata file; docs must be explicitly assigned
  authority levels. Paragraph-aware chunking synchronizes the index and removes
  obsolete chunks. Library inventory/publication notes and quality-review
  reports remain on disk but are excluded from answer retrieval.
- Answer-time PDF download references: a retrieved DOCX source may have a
  same-basename PDF under `manuals`; the API checks source authorization before
  serving it. PDF contents are not ingested.
- Streamlit workspace branded as M-Mines RAG system, with a light assistant-
  style layout, sidebar navigation, centered welcome screen, suggestion
  prompts, and chat-first main area. Home, Explore, Library, and History
  views appear as icon-labeled buttons in a two-column sidebar grid and
  preserve conversation and source access. The active button uses a sky-blue
  theme accent. Conversations and sources are session-only; the API does not
  expose a complete manual catalogue.
- Chat accepts one PNG/JPEG screenshot (5 MB maximum). The API validates it,
  retrieves authorized manuals and sends the image with the question to the
  configured vision model. Unrelated live ERPNext records are not searched.
  The API does not retain image bytes in application storage or the database
  after the request; multipart
  handling may temporarily buffer the upload. Streamlit retains it in session
  memory for chat history. Users are warned to redact secrets before uploading.
- Material Request lookup is enabled only for questions requesting a
  specific record. It uses the signed-in user's ERPNext session and returns
  standard header fields only. Procedures and definitions do not perform live
  lookups.
  Permission denials are reported; a successful read does not establish
  create, submit, or approval access. This path has been tested with mocks but
  not yet verified against the live ERPNext account.
- Audit logging, basic prompt guardrails, and focused access tests.

## Important files

- `README.md`: installation, configuration, architecture, run and ingestion
  instructions.
- `.env.example`: configuration placeholders; no real credentials.
- `app/auth/erpnext.py`: ERPNext sign-in and profile lookup.
- `app/export_directory.py`: authorized User/Employee directory CSV export.
- `app/auth/authority.py`: configured authority resolver.
- `app/services/database.py`: PostgreSQL/pgvector initialization and quota.
- `app/services/erpnext_live.py`: user-session Item, Item Group, Department,
  and targeted Material Request read lookups.
- `app/services/erpnext_sessions.py`: encrypted ERPNext session persistence.
- `app/services/vector_store.py`: authorized retrieval and document upsert.
- `app/ingest.py`: Markdown, text, and DOCX ingestion.
- `ui/streamlit_app.py`: login, session-only conversations, and chat UI.
- `ui/assets/mines-logo.jpg`: supplied Minines logo in the main content header.
- `app/routers/chat_router.py`: authenticated text and screenshot chat endpoints.
- `.streamlit/config.toml`: light assistant workspace and sidebar theme.
- `tests/test_streamlit_app.py`: UI rendering smoke tests.
- `tests/test_image_upload.py`: screenshot upload validation and API wiring.
- `data/README.md` and `manuals/README.md`: document intake guidance.

## Validation and current state

- `.\.venv\Scripts\python.exe -m pytest -q`: 50 tests passed, including
  screenshot upload, concise answer policy, explicit all-record ERPNext lists,
  exact live counts, item-code-only responses, and definition/procedure queries
  that do not search live DocTypes.
- `python -m compileall -q app ui tests`: passed.
- API `/health` returned `ok`; startup completed with the current schema.
- The running API on port 8000 was started without `--reload`; restart it after
  source changes before expecting the UI to use the updated retrieval behavior.
- Local PostgreSQL/pgvector was verified reachable as `minimines_rag`, with
  `document_chunks.search_vector` and the `erpnext_sessions` table present.
- The manual index was synchronized to 1,035 chunks across 31 manuals;
  inventory/publication notes and quality-review reports are absent.
- Retrieval checks returned relevant Material Request and Purchase Invoice
  passages and no passages for password-reset or weather questions.
- The local `ERPNEXT_SESSION_ENCRYPTION_KEY` is configured; do not display or
  copy its value.
- Ollama `nomic-embed-text` was verified by the user to return 768 dimensions.
- The ERPNext directory API token was verified; the local export returned 110
  User records visible to that integration account.
- Live Item Group counting, Item and Item Group search, Department name
  search, and a paginated Department count succeeded using an active encrypted
  per-user ERPNext session; session identity was verified against ERPNext.
  Search behavior and other employee accounts still need testing.
- Material Request lookup is covered by mocked success and 403 tests only.
  Verify it with the approved Jr Associate procurement account before production;
  no write or submit operation should be used for this check.
- The shared directory-export token must not be used for per-user live queries.
- The `.env` ERPNext base URL matches the supplied UAT site.
- Exact role/designation strings should be validated against ERPNext before
  production; unmatched authenticated users are assigned the lowest tier by
  the supplied policy.
- The ingestion starter supports `.md`, `.txt`, and `.docx`. DOCX ingestion
  requires a companion `<document>.docx.yaml` metadata file containing
  `authority_level`; PDF and other Office formats have not been implemented.

## Next steps when continuing

1. Validate live search matching and access using other approved employee
   accounts; Department DocField metadata is not readable to the current
   account, so Department access remains name-only. Verify the new
   Material Request read lookup with a user who has that DocType's read access.
2. Verify actual ERPNext role/designation names and User/Employee API fields.
3. Ask for any additional live DocTypes and fields before enabling them.
4. Ask for the manual/data file formats and authority classification rules.
5. Configure PostgreSQL/pgvector and the embedding service/model, ensuring the
   vector dimensions match the embedding model.
6. Configure the company's exact Bharat Router base URL, API key, text model,
   and confirm or override `BHARAT_ROUTER_VISION_MODEL`.
7. Test ERP authentication and query behavior with approved test accounts
   before indexing real company data.

Never commit `.env`, passwords, API keys, ERPNext session cookies, or
confidential source data. Keep the existing RBAC boundary server-side; never
accept an authority level or vector filter from the chat request body.

## New Copilot chat continuation prompt

Paste this into a new Copilot chat opened with this project folder:

```text
Continue the ERPNext Support RAG project in D:\erpnext_support_rag. First read
PROJECT_CONTEXT.md and README.md; preserve the server-side authorization and
secret-handling rules. Live ERPNext is queried only for explicit item/code,
department, item-group, Material Request, list, or count requests. Definition
and procedure questions use manuals only and return concise answers; live
answers contain only requested fields. Explicit Item, Item Group, and
Department list requests return all records visible to the signed-in user.
The latest full test suite passes (50 tests), and compileall passes. Restart
FastAPI on port 8000 after source changes; the running instance does not use
--reload. Do not inspect or reveal .env, invent company details, or perform
ERPNext write/submit actions. Make focused changes, update this handoff when
project status changes, and run
.\.venv\Scripts\python.exe -m pytest -q after code changes.
```
