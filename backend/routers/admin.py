"""
Platform Administration Controller (Strictly ADMIN-only).
Manages real user/staff account provisioning, role assignments, account suspension, and wallet adjustments.
"""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.core.database import get_db, rows_to_dicts
from backend.core.security import hash_password, require_roles
from backend.schemas.admin import AdminUserCreateRequest, AdminUserUpdateRequest, AdminWalletAdjustRequest

router = APIRouter(prefix="/api/admin", tags=["Admin Management"])

VALID_ROLES = {"ADMIN", "ORGANIZER", "CUSTOMER"}


@router.get("/users")
def admin_list_users(
    search: Optional[str] = Query(default=None),
    role: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),  # 'active' | 'suspended'
    user: dict[str, Any] = Depends(require_roles("ADMIN")),
):
    clauses = []
    params: list[Any] = []
    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(u.username LIKE ? OR u.full_name LIKE ? OR u.email LIKE ? OR u.phone LIKE ?)")
        params.extend([like, like, like, like])
    if role and role.upper() in VALID_ROLES:
        clauses.append("u.role = ?")
        params.append(role.upper())
    if status == "active":
        clauses.append("u.is_active = 1")
    elif status == "suspended":
        clauses.append("u.is_active = 0")

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT u.user_id, u.username, u.full_name, u.email, u.phone, u.role,
                       u.wallet_balance, u.is_active, u.created_at,
                       (SELECT COUNT(*) FROM orders o WHERE o.user_id = u.user_id) AS order_count,
                       (SELECT COUNT(*) FROM tickets t JOIN orders o ON o.order_id = t.order_id
                        WHERE o.user_id = u.user_id AND t.ticket_status IN ('VALID', 'USED')) AS ticket_count,
                       (SELECT COALESCE(SUM(points_delta), 0) FROM loyalty_ledger l WHERE l.user_id = u.user_id) AS loyalty_points
                FROM users u
                {where_sql}
                ORDER BY CASE u.role WHEN 'ADMIN' THEN 0 WHEN 'ORGANIZER' THEN 1 ELSE 2 END ASC,
                         u.user_id ASC""",
            params,
        ).fetchall()
        summary = conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN role = 'ADMIN' THEN 1 ELSE 0 END) AS admins,
                      SUM(CASE WHEN role = 'ORGANIZER' THEN 1 ELSE 0 END) AS organizers,
                      SUM(CASE WHEN role = 'CUSTOMER' THEN 1 ELSE 0 END) AS customers,
                      SUM(CASE WHEN is_active = 0 THEN 1 ELSE 0 END) AS suspended
               FROM users"""
        ).fetchone()
    return {"users": rows_to_dicts(rows), "summary": dict(summary)}


@router.post("/users")
def admin_create_user(
    body: AdminUserCreateRequest,
    admin: dict[str, Any] = Depends(require_roles("ADMIN")),
):
    role = body.role.strip().upper()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Role must be ADMIN, ORGANIZER, or CUSTOMER")
    uname = body.username.strip().lower()
    email = body.email.strip().lower()
    if not uname.replace("_", "").replace(".", "").isalnum():
        raise HTTPException(status_code=400, detail="Username may only contain letters, numbers, dots, or underscores")

    with get_db() as conn:
        try:
            cur = conn.execute(
                """INSERT INTO users (username, full_name, email, phone, password_hash, role, wallet_balance, is_active)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
                (uname, body.full_name.strip(), email, body.phone.strip(), hash_password(body.password), role, body.wallet_balance),
            )
            uid = cur.lastrowid
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('users', ?, 'ADMIN_USER_CREATED', ?, ?)""",
                (uid, admin["user_id"], f"Admin '{admin['username']}' provisioned {role} account '{uname}' ({body.full_name.strip()})"),
            )
            conn.commit()
            row = conn.execute(
                """SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at
                   FROM users WHERE user_id = ?""",
                (uid,),
            ).fetchone()
            return dict(row)
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Username or email already exists")


@router.patch("/users/{target_user_id}")
def admin_update_user(
    target_user_id: int,
    body: AdminUserUpdateRequest,
    admin: dict[str, Any] = Depends(require_roles("ADMIN")),
):
    if target_user_id == admin["user_id"]:
        if body.is_active == 0:
            raise HTTPException(status_code=400, detail="You cannot suspend your own active admin account")
        if body.role is not None and body.role.upper() != "ADMIN":
            raise HTTPException(status_code=400, detail="You cannot demote your own admin role")

    fields: list[str] = []
    values: list[Any] = []
    changes: list[str] = []

    if body.full_name is not None:
        fields.append("full_name = ?")
        values.append(body.full_name.strip())
        changes.append("full_name")
    if body.phone is not None:
        fields.append("phone = ?")
        values.append(body.phone.strip())
        changes.append("phone")
    if body.role is not None:
        r = body.role.strip().upper()
        if r not in VALID_ROLES:
            raise HTTPException(status_code=400, detail="Invalid role")
        fields.append("role = ?")
        values.append(r)
        changes.append(f"role->{r}")
    if body.is_active is not None:
        fields.append("is_active = ?")
        values.append(body.is_active)
        changes.append("active" if body.is_active else "suspended")
    if body.new_password is not None:
        fields.append("password_hash = ?")
        values.append(hash_password(body.new_password))
        changes.append("password_reset")

    if not fields:
        raise HTTPException(status_code=400, detail="No update fields provided")

    values.append(target_user_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE users SET {', '.join(fields)} WHERE user_id = ?", values)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="User not found")
        row = conn.execute(
            "SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at FROM users WHERE user_id = ?",
            (target_user_id,),
        ).fetchone()
        conn.execute(
            """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
               VALUES ('users', ?, 'ADMIN_USER_UPDATED', ?, ?)""",
            (target_user_id, admin["user_id"], f"Admin '{admin['username']}' updated @{row['username']}: {', '.join(changes)}"),
        )
        conn.commit()
        return dict(row)


@router.post("/users/{target_user_id}/wallet")
def admin_adjust_wallet(
    target_user_id: int,
    body: AdminWalletAdjustRequest,
    admin: dict[str, Any] = Depends(require_roles("ADMIN")),
):
    with get_db() as conn:
        try:
            cur = conn.execute(
                "UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?",
                (body.delta_uzs, target_user_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="User not found")
            row = conn.execute("SELECT username, wallet_balance FROM users WHERE user_id = ?", (target_user_id,)).fetchone()
            sign = "+" if body.delta_uzs >= 0 else ""
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('users', ?, 'ADMIN_WALLET_ADJUST', ?, ?)""",
                (target_user_id, admin["user_id"], f"Wallet {sign}{body.delta_uzs:,} UZS for @{row['username']}: {body.reason.strip()}"),
            )
            conn.commit()
            return {"user_id": target_user_id, "username": row["username"], "wallet_balance": row["wallet_balance"]}
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=400, detail="CHECK CONSTRAINT: Wallet balance cannot become negative")
