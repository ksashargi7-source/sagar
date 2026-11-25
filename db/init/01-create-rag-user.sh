#!/bin/bash
set -Eeuo pipefail

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 <<'SQL'
\getenv app_password RAG_DB_PASSWORD
\getenv database_name POSTGRES_DB
CREATE ROLE rag_app WITH LOGIN PASSWORD :'app_password';
GRANT CONNECT ON DATABASE :"database_name" TO rag_app;
GRANT USAGE, CREATE ON SCHEMA public TO rag_app;
CREATE EXTENSION IF NOT EXISTS vector;
SQL
