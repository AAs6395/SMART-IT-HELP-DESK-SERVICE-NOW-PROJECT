"""
backend/app/main.py
-------------------
FastAPI application factory for ResolveDesk AI with Swagger/OpenAPI docs,
CORS, sliding-window rate limiting, security headers, and startup initialization.

Run locally with:
    uvicorn backend.app.main:app --reload --port 8000
Swagger UI available at:
    http://127.0.0.1:8000/docs
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.config import get_settings
from backend.app.database import Base, SessionLocal, engine
from backend.app.routes import (
    admin,
    agents,
    analytics,
    auth,
    health,
    ml,
    rag,
    servicenow,
    tickets,
)
from backend.app.security import rate_limiter
from backend.app.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, index_rag=True)
    finally:
        db.close()
    yield


def create_fastapi_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="ResolveDesk AI – Enterprise IT Help Desk API",
        description=(
            "Production-oriented Enterprise ITSM platform powered by Scikit-learn/XGBoost ML, "
            "Hybrid Qdrant RAG, LangGraph 9-Agent Resolution Workflow, JWT RBAC, and ServiceNow REST Integration."
        ),
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def rate_limit_and_security_headers(request: Request, call_next):
        client_ip = request.client.host if request.client else "local"
        if request.url.path.startswith("/api/"):
            allowed, remaining = rate_limiter.allow_request(
                key=f"{client_ip}:{request.url.path}",
                limit=settings.RATE_LIMIT_REQUESTS,
                window_seconds=settings.RATE_LIMIT_WINDOW_SECONDS,
            )
            if not allowed:
                return JSONResponse(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                )
        else:
            remaining = settings.RATE_LIMIT_REQUESTS

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(tickets.router)
    app.include_router(ml.router)
    app.include_router(rag.router)
    app.include_router(agents.router)
    app.include_router(servicenow.router)
    app.include_router(analytics.router)
    app.include_router(admin.router)

    return app


app = create_fastapi_app()
