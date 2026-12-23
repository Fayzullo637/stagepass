"""
Auth, Profile, Wallet, Notifications & Loyalty Controller.
Equivalent to ASP.NET Core AuthController + AccountController.
"""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from backend.core.config import settings
from backend.core.database import get_db, rows_to_dicts
from backend.core.realtime import compute_loyalty_tier
from backend.core.security import create_token, hash_password, require_user, verify_password
from backend.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    TopUpRequest,
)

router = APIRouter(tags=["Auth & Account"])


@router.api_route("/ping", methods=["GET", "HEAD"])
def ping():
    """Ultra-lightweight keep-alive probe for Render / UptimeRobot / GitHub Actions (zero DB I/O)."""
    return {"ok": True, "service": "stagepass"}


@router.api_route("/api/health", methods=["GET", "HEAD"])
def health():
    with get_db() as conn:
        events_count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        seats_count = conn.execute("SELECT COUNT(*) FROM seats").fetchone()[0]
        tickets_count = conn.execute("SELECT COUNT(*) FROM tickets WHERE ticket_status IN ('VALID','USED')").fetchone()[0]
        users_count = conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 1").fetchone()[0]
    return {
        "status": "ok",
        "platform": "STAGEPASS Tashkent",
        "version": settings.APP_VERSION,
        "env": settings.APP_ENV,
        "events": events_count,
        "mapped_seats": seats_count,
        "active_tickets": tickets_count,
        "active_users": users_count,
    }


@router.post("/api/auth/login")
def login(body: LoginRequest):
    ident = body.username.strip().lower()
    with get_db() as conn:
        row = conn.execute(
            """SELECT user_id, username, full_name, email, phone, password_hash, role, wallet_balance, is_active, created_at
               FROM users
               WHERE LOWER(username) = ? OR LOWER(email) = ?""",
            (ident, ident),
        ).fetchone()
    if not row or not verify_password(body.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username/email or password")
    if row["is_active"] == 0:
        raise HTTPException(status_code=403, detail="This account has been suspended. Contact support.")
    user = dict(row)
    user.pop("password_hash", None)
    return {"token": create_token(user), "user": user}


@router.post("/api/auth/register")
def register(body: RegisterRequest):
    uname = body.username.strip().lower()
    email = body.email.strip().lower()
    if not uname.replace("_", "").replace(".", "").isalnum():
        raise HTTPException(status_code=400, detail="Username may only contain letters, numbers, dots, or underscores")
    start_balance = settings.REGISTER_WELCOME_BALANCE
    with get_db() as conn:
        try:
            cur = conn.execute(
                """INSERT INTO users (username, full_name, email, phone, password_hash, role, wallet_balance, is_active)
                   VALUES (?, ?, ?, ?, ?, 'CUSTOMER', ?, 1)""",
                (uname, body.full_name.strip(), email, body.phone.strip(), hash_password(body.password), start_balance),
            )
            uid = cur.lastrowid
            conn.execute(
                """INSERT INTO loyalty_ledger (user_id, points_delta, reason)
                   VALUES (?, 100, 'Welcome to STAGEPASS Tashkent signup bonus')""",
                (uid,),
            )
            conn.execute(
                """INSERT INTO notifications (user_id, kind, title, body)
                   VALUES (?, 'SYSTEM', 'Welcome to STAGEPASS!',
                           'Account created with 100 Loyalty Points. Top up your wallet via HUMO/UZCARD/CLICK and use promo WELCOME10 for 10% off.')""",
                (uid,),
            )
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('users', ?, 'USER_REGISTERED', ?, ?)""",
                (uid, uid, f"New customer account '{uname}' registered (starting wallet {start_balance:,} UZS)"),
            )
            conn.commit()
            row = conn.execute(
                "SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at FROM users WHERE user_id = ?",
                (uid,),
            ).fetchone()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Username or email is already registered")
    user = dict(row)
    return {"token": create_token(user), "user": user}


@router.put("/api/auth/profile")
def update_profile(body: ProfileUpdateRequest, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET full_name = ?, phone = ? WHERE user_id = ?",
            (body.full_name.strip(), body.phone.strip(), user["user_id"]),
        )
        conn.commit()
        row = conn.execute(
            "SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at FROM users WHERE user_id = ?",
            (user["user_id"],),
        ).fetchone()
    return dict(row)


@router.post("/api/auth/change-password")
def change_password(body: ChangePasswordRequest, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE user_id = ?", (user["user_id"],)).fetchone()
        if not row or not verify_password(body.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Current password is incorrect")
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE user_id = ?",
            (hash_password(body.new_password), user["user_id"]),
        )
        conn.execute(
            """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
               VALUES ('users', ?, 'PASSWORD_CHANGED', ?, ?)""",
            (user["user_id"], user["user_id"], f"User '{user['username']}' updated account password"),
        )
        conn.commit()
    return {"status": "password_updated"}


@router.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        ticket_cnt = conn.execute(
            """SELECT COUNT(*) FROM tickets t
               JOIN orders o ON o.order_id = t.order_id
               WHERE o.user_id = ? AND t.ticket_status IN ('VALID', 'USED')""",
            (user["user_id"],),
        ).fetchone()[0]
        pts = conn.execute(
            "SELECT COALESCE(SUM(points_delta), 0) FROM loyalty_ledger WHERE user_id = ?",
            (user["user_id"],),
        ).fetchone()[0]
        unread = conn.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
            (user["user_id"],),
        ).fetchone()[0]
    tier_info = compute_loyalty_tier(pts)
    return {
        **user,
        "active_tickets_count": ticket_cnt,
        "loyalty_points": pts,
        "loyalty_tier": tier_info["tier"],
        "loyalty_discount_pct": tier_info["discount_pct"],
        "unread_notifications": unread,
    }


@router.post("/api/auth/topup")
def topup_wallet(body: TopUpRequest, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute(
            "UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?",
            (body.amount, user["user_id"]),
        )
        conn.execute(
            """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
               VALUES ('users', ?, 'WALLET_TOPUP', ?, ?)""",
            (user["user_id"], user["user_id"], f"Wallet topped up by +{body.amount:,} UZS"),
        )
        conn.commit()
        new_bal = conn.execute(
            "SELECT wallet_balance FROM users WHERE user_id = ?", (user["user_id"],)
        ).fetchone()[0]
    return {"wallet_balance": new_bal, "added": body.amount}


@router.get("/api/users/directory")
def list_users_directory(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT user_id, username, full_name, role
               FROM users
               WHERE user_id != ? AND is_active = 1
               ORDER BY full_name ASC
               LIMIT 40""",
            (user["user_id"],),
        ).fetchall()
    return rows_to_dicts(rows)


@router.get("/api/notifications")
def list_notifications(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT notif_id, kind, title, body, ref_id, is_read, created_at
               FROM notifications
               WHERE user_id = ?
               ORDER BY notif_id DESC LIMIT 20""",
            (user["user_id"],),
        ).fetchall()
    return rows_to_dicts(rows)


@router.post("/api/notifications/read-all")
def mark_all_notifications_read(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ?", (user["user_id"],))
        conn.commit()
    return {"status": "ok"}


@router.get("/api/loyalty/me")
def get_my_loyalty(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        pts = conn.execute(
            "SELECT COALESCE(SUM(points_delta), 0) FROM loyalty_ledger WHERE user_id = ?", (user["user_id"],)
        ).fetchone()[0]
        history = conn.execute(
            """SELECT entry_id, points_delta, reason, created_at
               FROM loyalty_ledger
               WHERE user_id = ?
               ORDER BY entry_id DESC LIMIT 20""",
            (user["user_id"],),
        ).fetchall()
    tier_info = compute_loyalty_tier(pts)
    return {"points": pts, **tier_info, "redeemable_uzs": (pts // 100) * 10000, "history": rows_to_dicts(history)}
