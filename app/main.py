from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import admin_router, auth_router, chat_router, documents_router
from .services.database import ensure_schema

app = FastAPI(
    title="ERPNext Support RAG",
    description="ERPNext-authenticated support assistant with authority-filtered pgvector retrieval.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router.router)
app.include_router(auth_router.mmos_router)
app.include_router(chat_router.router)
app.include_router(documents_router.router)
app.include_router(admin_router.router)


@app.on_event("startup")
def startup() -> None:
    ensure_schema()


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}
