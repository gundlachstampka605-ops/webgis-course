from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from fastapi import Depends, HTTPException, Query, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import get_settings
from app.db.repository import utc_now_iso
from app.db.session import connect

bearer_scheme = HTTPBearer(auto_error=False)


def _hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, salt, digest = stored_hash.split("$", 2)
    except ValueError:
        return False
    if algorithm != "pbkdf2_sha256":
        return False
    return hmac.compare_digest(_hash_password(password, salt), stored_hash)


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_id": row["user_id"],
        "name": row["name"],
        "phone": row["phone"],
        "role": row["role"],
    }


def _challenge_ok(answer: str | None) -> bool:
    settings = get_settings()
    expected = settings.admin_challenge_answer.strip()
    if not expected:
        return True
    return hmac.compare_digest((answer or "").strip(), expected)


def admin_challenge() -> dict[str, str]:
    return {"question": get_settings().admin_challenge_question}


def register_user(name: str, phone: str, password: str, role: str, challenge_answer: str | None) -> dict[str, Any]:
    if role == "admin" and not _challenge_ok(challenge_answer):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="管理员验证答案不正确")
    with connect() as conn:
        existing = conn.execute("SELECT user_id FROM users WHERE phone = ?", (phone,)).fetchone()
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该手机号已经注册")
        user_id = "admin" if role == "admin" and phone == "admin" else f"U{uuid4().hex[:12]}"
        conn.execute(
            """
            INSERT INTO users (user_id, name, phone, role, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, name, phone, role, _hash_password(password), utc_now_iso()),
        )
        row = conn.execute("SELECT * FROM users WHERE phone = ?", (phone,)).fetchone()
    return _public_user(dict(row))


def login_user(phone: str, password: str, role: str, challenge_answer: str | None) -> dict[str, Any]:
    if role == "admin" and not _challenge_ok(challenge_answer):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="管理员验证答案不正确")
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE phone = ? AND role = ?", (phone, role)).fetchone()
        if row is None or not _verify_password(password, row["password_hash"]):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号、密码或用户类型不正确")
        user = _public_user(dict(row))
        token = secrets.token_urlsafe(32)
        expires_at = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token, user["user_id"], utc_now_iso(), expires_at),
        )
    return {"token": token, "user": user}


def get_user_by_token(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    now = datetime.now(timezone.utc).isoformat()
    with connect() as conn:
        row = conn.execute(
            """
            SELECT u.*
            FROM sessions s
            JOIN users u ON u.user_id = s.user_id
            WHERE s.token = ? AND s.expires_at > ?
            """,
            (token, now),
        ).fetchone()
    return _public_user(dict(row)) if row else None


def _token_from_request(
    credentials: HTTPAuthorizationCredentials | None,
    token_query: str | None,
) -> str | None:
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    return token_query


async def current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    token_query: str | None = Query(default=None, alias="token"),
) -> dict[str, Any] | None:
    token = _token_from_request(credentials, token_query)
    return get_user_by_token(token)


async def require_user(
    user: dict[str, Any] | None = Depends(current_user_optional),
) -> dict[str, Any]:
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
    return user


def logout_token(token: str | None) -> None:
    if not token:
        return
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
