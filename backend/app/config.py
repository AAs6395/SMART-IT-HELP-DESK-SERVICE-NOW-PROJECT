"""
backend/app/config.py
---------------------
Centralized configuration for ResolveDesk AI FastAPI backend using environment variables.
Supports PostgreSQL in production/Docker and SQLite for zero-setup local development and testing.
"""

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def _default_sqlite_url() -> str:
    instance_dir = BASE_DIR / "instance"
    instance_dir.mkdir(parents=True, exist_ok=True)
    db_path = (instance_dir / "resolvedesk.db").as_posix()
    return f"sqlite:///{db_path}"


class Settings:
    """Application settings loaded from environment variables with safe development defaults."""

    APP_NAME: str = os.getenv("APP_NAME", "ResolveDesk AI")
    APP_VERSION: str = os.getenv("APP_VERSION", "2.0.0")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    # Security & JWT
    SECRET_KEY: str = os.getenv("SECRET_KEY", "resolvedesk-ai-dev-secret-key-change-in-production")
    JWT_ALGORITHM: str = os.getenv("JWT_ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    REFRESH_TOKEN_EXPIRE_DAYS: int = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

    # Database (PostgreSQL or SQLite)
    DATABASE_URL: str = os.getenv("DATABASE_URL") or _default_sqlite_url()

    # Vector Store (Qdrant) & Cache (Redis)
    QDRANT_URL: str = os.getenv("QDRANT_URL", "")
    QDRANT_API_KEY: str = os.getenv("QDRANT_API_KEY", "")
    QDRANT_COLLECTION: str = os.getenv("QDRANT_COLLECTION", "resolvedesk_kb")
    REDIS_URL: str = os.getenv("REDIS_URL", "")

    # Generative AI / LLM Providers
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    # ServiceNow Integration
    SERVICENOW_MODE: str = os.getenv("SERVICENOW_MODE", "mock")  # "live" or "mock"
    SERVICENOW_INSTANCE_URL: str = os.getenv("SERVICENOW_INSTANCE_URL", "")
    SERVICENOW_USERNAME: str = os.getenv("SERVICENOW_USERNAME", "")
    SERVICENOW_PASSWORD: str = os.getenv("SERVICENOW_PASSWORD", "")
    SERVICENOW_TIMEOUT_SECONDS: int = int(os.getenv("SERVICENOW_TIMEOUT_SECONDS", "15"))

    # Email Notification Service
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USERNAME: str = os.getenv("SMTP_USERNAME", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "noreply@resolvedesk.ai")
    SMTP_USE_TLS: bool = os.getenv("SMTP_USE_TLS", "true").lower() == "true"

    # Rate limiting & uploads
    RATE_LIMIT_REQUESTS: int = int(os.getenv("RATE_LIMIT_REQUESTS", "120"))
    RATE_LIMIT_WINDOW_SECONDS: int = int(os.getenv("RATE_LIMIT_WINDOW_SECONDS", "60"))
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ]

    # ML Artifacts Directory
    ML_ARTIFACTS_DIR: Path = BASE_DIR / "ml" / "artifacts"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
