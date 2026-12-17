"""
backend/app/security.py
-----------------------
Enterprise security module for ResolveDesk AI:
- Password hashing & verification
- JWT access & refresh token lifecycle
- Role-based access control (RBAC) dependencies
- Sensitive information redaction (PII / credentials / tokens)
- Prompt injection detection and neutralization
- Sliding-window API rate limiter (Redis with in-memory fallback)
- Security audit logging
"""

from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash, generate_password_hash

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import AuditLog, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

# ---------------------------------------------------------------------------
# Sensitive Data Redaction Patterns
# ---------------------------------------------------------------------------
REDACTION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"]?[^\s'\";,]+['\"]?"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)(api[_-]?key|secret[_-]?key|access[_-]?token|bearer)\s*[:=]\s*['\"]?[A-Za-z0-9\-_\.=]{8,}['\"]?"), r"\1=[REDACTED]"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{20,}"), "[REDACTED_GEMINI_KEY]"),
    (re.compile(r"sk-[A-Za-z0-9]{16,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    (re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
]

# ---------------------------------------------------------------------------
# Prompt Injection Detection Patterns
# ---------------------------------------------------------------------------
INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|rules|prompts)"),
    re.compile(r"(?i)disregard\s+(your\s+)?(system\s+prompt|instructions|safety)"),
    re.compile(r"(?i)reveal\s+(your\s+)?(system\s+prompt|api\s*key|secret|credentials|password)"),
    re.compile(r"(?i)you\s+are\s+now\s+(dan|unrestricted|admin|root)"),
    re.compile(r"(?i)execute\s+(shell|bash|powershell|rm\s+-rf|drop\s+table|sudo)"),
    re.compile(r"(?i)<\s*/?\s*system\s*>"),
]


def hash_password(raw_password: str) -> str:
    return generate_password_hash(raw_password)


def verify_password(raw_password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, raw_password)


def redact_sensitive_info(text: str) -> str:
    """Redact credentials, tokens, SSNs, and payment card numbers before LLM/logging."""
    if not text:
        return ""
    sanitized = text
    for pattern, replacement in REDACTION_PATTERNS:
        sanitized = pattern.sub(replacement, sanitized)
    return sanitized


def detect_prompt_injection(text: str) -> tuple[bool, list[str]]:
    """Inspect text for common prompt-injection / jailbreak patterns."""
    if not text:
        return False, []
    matches = []
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    return len(matches) > 0, matches


def sanitize_prompt_input(text: str) -> tuple[str, bool]:
    """Redact sensitive data and check/neutralize prompt injection attempts."""
    redacted = redact_sensitive_info(text)
    flagged, _ = detect_prompt_injection(redacted)
    if flagged:
        for pattern in INJECTION_PATTERNS:
            redacted = pattern.sub("[BLOCKED_INSTRUCTION]", redacted)
    return redacted, flagged


# ---------------------------------------------------------------------------
# JWT Helpers
# ---------------------------------------------------------------------------
def create_token(subject: str | int, role: str, token_type: str = "access") -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if token_type == "refresh":
        exp = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    else:
        exp = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(subject),
        "role": role,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# ---------------------------------------------------------------------------
# RBAC Dependencies
# ---------------------------------------------------------------------------
def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication credentials were not provided",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(token)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type",
        )
    user_id = int(payload["sub"])
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or deactivated",
        )
    return user


def require_roles(*allowed_roles: str):
    """FastAPI dependency factory enforcing role-based authorization."""

    def dependency(
        request: Request,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if allowed_roles and current_user.role not in allowed_roles:
            write_audit_log(
                db=db,
                user=current_user,
                action="rbac_access_denied",
                resource_type="endpoint",
                resource_id=request.url.path,
                ip_address=request.client.host if request.client else None,
                status_label="denied",
                details={"required_roles": list(allowed_roles), "user_role": current_user.role},
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not authorized for this action",
            )
        return current_user

    return dependency


# ---------------------------------------------------------------------------
# Rate Limiter (Redis + In-Memory Fallback)
# ---------------------------------------------------------------------------
class RateLimiter:
    """Sliding-window API rate limiter supporting Redis with local in-memory fallback."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client = None
        self._redis_checked = False

    def _get_redis(self):
        if self._redis_checked:
            return self._redis_client
        self._redis_checked = True
        settings = get_settings()
        if settings.REDIS_URL:
            try:
                import redis

                client = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
                client.ping()
                self._redis_client = client
            except Exception:
                self._redis_client = None
        return self._redis_client

    def allow_request(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        client = self._get_redis()
        if client is not None:
            try:
                pipe = client.pipeline()
                redis_key = f"ratelimit:{key}"
                now_ms = int(time.time() * 1000)
                cutoff = now_ms - (window_seconds * 1000)
                pipe.zremrangebyscore(redis_key, 0, cutoff)
                pipe.zadd(redis_key, {str(now_ms): now_ms})
                pipe.zcard(redis_key)
                pipe.expire(redis_key, window_seconds)
                _, _, count, _ = pipe.execute()
                remaining = max(0, limit - int(count))
                return int(count) <= limit, remaining
            except Exception:
                pass

        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                return False, 0
            bucket.append(now)
            return True, limit - len(bucket)


rate_limiter = RateLimiter()


# ---------------------------------------------------------------------------
# Audit Logging
# ---------------------------------------------------------------------------
def write_audit_log(
    db: Session,
    action: str,
    resource_type: str,
    resource_id: str | int | None = None,
    user: User | None = None,
    user_email: str | None = None,
    ip_address: str | None = None,
    status_label: str = "success",
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        user_id=user.id if user else None,
        user_email=user.email if user else user_email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        ip_address=ip_address,
        status=status_label,
        details=details or {},
    )
    db.add(entry)
    return entry
