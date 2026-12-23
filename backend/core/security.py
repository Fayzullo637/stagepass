"""
Authentication, Password Hashing & Role-Based Access Control (RBAC).
Equivalent to ASP.NET Core Identity PasswordHasher + JWT Bearer + [Authorize(Roles = "...")].
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Optional

from fastapi import Depends, Header, HTTPException

from backend.core.config import settings
from backend.core.database import get_db
from database.seed_data import hash_password, verify_password

__all__ = [
    "hash_password",
    "verify_password",
    "create_token",
    "decode_token",
    "get_optional_user",
    "require_user",
    "require_roles",
]


def create_token(user: dict[str, Any]) -> str:
    payload = {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "exp": int(time.time()) + settings.TOKEN_TTL_SECONDS,
    }
    raw = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
    sig = hmac.new(settings.SECRET_KEY, raw.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{raw}.{sig}"


def decode_token(token: str) -> dict[str, Any]:
    try:
        raw, sig = token.split(".", 1)
        expected = hmac.new(settings.SECRET_KEY, raw.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(raw.encode("ascii")).decode("utf-8"))
        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("expired")
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired authentication token")


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> Optional[dict[str, Any]]:
    if not authorization:
        return None
    token = authorization.replace("Bearer ", "").strip()
    if not token:
        return None
    payload = decode_token(token)
    with get_db() as conn:
        row = conn.execute(
            """SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at
               FROM users WHERE user_id = ?""",
            (payload["user_id"],),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=401, detail="User account no longer exists")
    if row["is_active"] == 0:
        raise HTTPException(status_code=403, detail="This account has been suspended by an administrator")
    return dict(row)


def require_user(user: Optional[dict[str, Any]] = Depends(get_optional_user)) -> dict[str, Any]:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required. Sign in to continue.")
    return user


def require_roles(*allowed_roles: str):
    """FastAPI dependency factory enforcing strict role-based authorization."""
    def checker(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
        if user["role"] not in allowed_roles:
            raise HTTPException(
                status_code=403,
                detail=f"Access denied: role '{user['role']}' cannot perform this action (requires {', '.join(allowed_roles)}).",
            )
        return user
    return checker
