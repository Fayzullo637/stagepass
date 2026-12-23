"""
Marketplace Service: Verified Fan-to-Fan P2P Resale (120% anti-scalper trigger + QR rotation)
and Group Split-Bill Multi-User ACID Settlement.
"""

from __future__ import annotations

import sqlite3
import time
import uuid
from typing import Any

from fastapi import HTTPException

from backend.core.database import get_db
from backend.core.realtime import event_hub
from backend.schemas.orders import ResaleListRequest, SplitCreateRequest
from database.seed_data import round_uzs


def create_resale(ticket_id: int, body: ResaleListRequest, user: dict[str, Any]) -> dict[str, Any]:
    with get_db() as conn:
        row = conn.execute(
            """SELECT t.ticket_id, t.event_id, t.price_paid, t.ticket_status, o.user_id
               FROM tickets t JOIN orders o ON o.order_id = t.order_id
               WHERE t.ticket_id = ?""",
            (ticket_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ticket not found")
        if row["user_id"] != user["user_id"]:
            raise HTTPException(status_code=403, detail="You can only list your own tickets")
        if row["ticket_status"] != "VALID":
            raise HTTPException(status_code=400, detail="Only VALID tickets can be listed for resale")
        try:
            conn.execute("DELETE FROM resale_listings WHERE ticket_id = ? AND status = 'CANCELLED'", (ticket_id,))
            cur = conn.execute(
                """INSERT INTO resale_listings (ticket_id, seller_id, event_id, original_price, asking_price, status)
                   VALUES (?, ?, ?, ?, ?, 'ACTIVE')""",
                (ticket_id, user["user_id"], row["event_id"], row["price_paid"], body.asking_price),
            )
            lid = cur.lastrowid
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('resale_listings', ?, 'RESALE_LISTED', ?, ?)""",
                (lid, user["user_id"], f"Listed ticket #{ticket_id} on Verified Resale Market for {body.asking_price:,} UZS"),
            )
            conn.commit()
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

    event_hub.broadcast(row["event_id"], {"type": "seats_updated", "event_id": row["event_id"], "reason": "resale_listed"})
    return {"listing_id": lid, "asking_price": body.asking_price, "status": "ACTIVE"}


def buy_resale(listing_id: int, user: dict[str, Any]) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                """SELECT rl.*, t.ticket_code, t.seat_id, t.ticket_status, e.title AS event_title, e.event_code
                   FROM resale_listings rl
                   JOIN tickets t ON t.ticket_id = rl.ticket_id
                   JOIN events e ON e.event_id = rl.event_id
                   WHERE rl.listing_id = ?""",
                (listing_id,),
            ).fetchone()
            if not row or row["status"] != "ACTIVE" or row["ticket_status"] != "VALID":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=409, detail="This resale ticket is no longer available")
            if row["seller_id"] == user["user_id"]:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="You cannot purchase your own resale listing")

            price = row["asking_price"]
            seller_payout = round_uzs(price * 0.95)
            platform_fee = price - seller_payout

            conn.execute("SAVEPOINT sp_resale_swap")
            conn.execute("UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?", (price, user["user_id"]))
            conn.execute("UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?", (seller_payout, row["seller_id"]))

            new_order_code = f"RSL-{uuid.uuid4().hex[:6].upper()}"
            ocur = conn.execute(
                """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount, order_status)
                   VALUES (?, ?, ?, NULL, ?, 0, ?, ?, 'CONFIRMED')""",
                (new_order_code, user["user_id"], row["event_id"], price, platform_fee, price),
            )
            new_oid = ocur.lastrowid
            new_tcode = f"SP-R{uuid.uuid4().hex[:5].upper()}"
            conn.execute(
                """UPDATE tickets
                   SET order_id = ?, holder_name = ?, price_paid = ?, ticket_code = ?
                   WHERE ticket_id = ?""",
                (new_oid, user["full_name"], price, new_tcode, row["ticket_id"]),
            )
            conn.execute(
                "UPDATE resale_listings SET status = 'SOLD', sold_at = datetime('now') WHERE listing_id = ?",
                (listing_id,),
            )
            conn.execute(
                """INSERT INTO notifications (user_id, kind, title, body, ref_id)
                   VALUES (?, 'RESALE_SOLD', 'Resale Ticket Sold!', ?, ?)""",
                (
                    row["seller_id"],
                    f"{user['full_name']} bought your {row['event_title']} pass. +{seller_payout:,} UZS credited to your wallet.",
                    row["event_id"],
                ),
            )
            earned = max(10, price // 2000)
            conn.execute(
                "INSERT INTO loyalty_ledger (user_id, points_delta, reason, order_id) VALUES (?, ?, ?, ?)",
                (user["user_id"], earned, f"Verified Resale purchase ({new_tcode})", new_oid),
            )
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('resale_listings', ?, 'RESALE_COMPLETED', ?, ?)""",
                (
                    listing_id,
                    user["user_id"],
                    f"Resale swap {row['ticket_code']} -> {new_tcode} ({price:,} UZS; seller +{seller_payout:,} UZS)",
                ),
            )
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            if "wallet_balance" in str(exc):
                raise HTTPException(status_code=400, detail="Insufficient wallet balance for this resale ticket")
            raise HTTPException(status_code=409, detail=str(exc))

    event_hub.broadcast(row["event_id"], {"type": "seats_updated", "event_id": row["event_id"], "reason": "resale_sold"})
    return {"status": "purchased", "new_ticket_code": new_tcode, "order_code": new_order_code, "price_paid": price}


def create_split(body: SplitCreateRequest, user: dict[str, Any]) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            ev = conn.execute("SELECT * FROM events WHERE event_id = ?", (body.event_id,)).fetchone()
            if not ev or ev["status"] != "ON_SALE":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Event is not available for split booking")

            resolved_shares = []
            total_amt = 0
            organizer_due = 0

            for sh in body.shares:
                seat = conn.execute(
                    "SELECT seat_id, section_name, row_label, seat_number, seat_price, seat_status FROM vw_seat_availability WHERE event_id = ? AND seat_id = ?",
                    (body.event_id, sh.seat_id),
                ).fetchone()
                if not seat or seat["seat_status"] != "AVAILABLE":
                    conn.execute("ROLLBACK")
                    raise HTTPException(status_code=409, detail=f"Seat #{sh.seat_id} is no longer available")

                if sh.recipient.strip().upper() == "SELF":
                    target_uid = user["user_id"]
                    target_name = user["full_name"]
                else:
                    rec = conn.execute(
                        "SELECT user_id, full_name FROM users WHERE (LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)) AND is_active = 1",
                        (sh.recipient.strip(), sh.recipient.strip()),
                    ).fetchone()
                    if not rec:
                        conn.execute("ROLLBACK")
                        raise HTTPException(status_code=404, detail=f"Active friend '{sh.recipient}' not found on STAGEPASS")
                    target_uid = rec["user_id"]
                    target_name = rec["full_name"]

                due = seat["seat_price"] + ev["service_fee"]
                total_amt += due
                if target_uid == user["user_id"]:
                    organizer_due += due
                resolved_shares.append((target_uid, target_name, seat, due))

            if organizer_due > 0:
                conn.execute("UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?", (organizer_due, user["user_id"]))

            split_code = f"SPL-{uuid.uuid4().hex[:5].upper()}"
            scur = conn.execute(
                """INSERT INTO split_groups (split_code, event_id, organizer_user_id, total_amount, status)
                   VALUES (?, ?, ?, ?, 'PENDING')""",
                (split_code, body.event_id, user["user_id"], total_amt),
            )
            split_id = scur.lastrowid

            for target_uid, _tname, seat, due in resolved_shares:
                is_org = target_uid == user["user_id"]
                conn.execute(
                    """INSERT INTO split_shares (split_id, user_id, seat_id, amount_due, status, paid_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (split_id, target_uid, seat["seat_id"], due, "PAID" if is_org else "PENDING", time.strftime("%Y-%m-%d %H:%M:%S") if is_org else None),
                )
                conn.execute(
                    """INSERT INTO seat_holds (event_id, seat_id, user_id, expires_at)
                       VALUES (?, ?, ?, datetime('now', '+24 hours'))
                       ON CONFLICT(event_id, seat_id) DO UPDATE SET user_id = excluded.user_id, expires_at = excluded.expires_at""",
                    (body.event_id, seat["seat_id"], target_uid),
                )
                if not is_org:
                    conn.execute(
                        """INSERT INTO notifications (user_id, kind, title, body, ref_id)
                           VALUES (?, 'SPLIT_INVITE', ?, ?, ?)""",
                        (
                            target_uid,
                            f"Split-Bill Invite from {user['full_name'].split()[0]}",
                            f"{user['full_name']} reserved {seat['section_name']} Row {seat['row_label']} #{seat['seat_number']} for {ev['title']}. Pay your share ({due:,} UZS) to confirm.",
                            split_id,
                        ),
                    )

            conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            if "wallet_balance" in str(exc):
                raise HTTPException(status_code=400, detail="Insufficient wallet balance for your share")
            raise HTTPException(status_code=409, detail=str(exc))

    event_hub.broadcast(body.event_id, {"type": "seats_updated", "event_id": body.event_id, "reason": "split_created"})
    return {"split_id": split_id, "split_code": split_code, "total_amount": total_amt, "organizer_paid": organizer_due}


def pay_split(split_id: int, user: dict[str, Any]) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            grp = conn.execute("SELECT * FROM split_groups WHERE split_id = ?", (split_id,)).fetchone()
            if not grp or grp["status"] != "PENDING":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Split group is not active")

            my_shares = conn.execute(
                "SELECT * FROM split_shares WHERE split_id = ? AND user_id = ? AND status = 'PENDING'",
                (split_id, user["user_id"]),
            ).fetchall()
            if not my_shares:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="No pending share for your account")

            due_total = sum(s["amount_due"] for s in my_shares)
            conn.execute("SAVEPOINT sp_split_pay")
            conn.execute("UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?", (due_total, user["user_id"]))
            conn.execute(
                "UPDATE split_shares SET status = 'PAID', paid_at = datetime('now') WHERE split_id = ? AND user_id = ? AND status = 'PENDING'",
                (split_id, user["user_id"]),
            )

            remaining = conn.execute(
                "SELECT COUNT(*) FROM split_shares WHERE split_id = ? AND status != 'PAID'", (split_id,)
            ).fetchone()[0]

            completed = False
            if remaining == 0:
                completed = True
                ev = conn.execute("SELECT * FROM events WHERE event_id = ?", (grp["event_id"],)).fetchone()
                all_shares = conn.execute(
                    """SELECT ss.*, u.full_name FROM split_shares ss
                       JOIN users u ON u.user_id = ss.user_id
                       WHERE ss.split_id = ?""",
                    (split_id,),
                ).fetchall()
                for sh in all_shares:
                    ocode = f"SPL-{uuid.uuid4().hex[:6].upper()}"
                    fee = ev["service_fee"]
                    seat_p = max(0, sh["amount_due"] - fee)
                    ocur = conn.execute(
                        """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount, order_status)
                           VALUES (?, ?, ?, NULL, ?, 0, ?, ?, 'CONFIRMED')""",
                        (ocode, sh["user_id"], grp["event_id"], seat_p, fee, sh["amount_due"]),
                    )
                    oid = ocur.lastrowid
                    tcode = f"SP-G{uuid.uuid4().hex[:5].upper()}"
                    conn.execute(
                        """INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
                           VALUES (?, ?, ?, ?, ?, ?, 'VALID')""",
                        (tcode, oid, grp["event_id"], sh["seat_id"], sh["full_name"], seat_p),
                    )
                    conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND seat_id = ?", (grp["event_id"], sh["seat_id"]))
                    conn.execute(
                        "INSERT INTO loyalty_ledger (user_id, points_delta, reason, order_id) VALUES (?, ?, ?, ?)",
                        (sh["user_id"], max(10, sh["amount_due"] // 2000), f"Group Split-Bill confirmed ({grp['split_code']})", oid),
                    )
                conn.execute("UPDATE split_groups SET status = 'COMPLETED' WHERE split_id = ?", (split_id,))
                conn.execute(
                    """INSERT INTO notifications (user_id, kind, title, body, ref_id)
                       VALUES (?, 'SYSTEM', 'Group Split Completed!', ?, ?)""",
                    (grp["organizer_user_id"], f"Everyone paid for {grp['split_code']} ({ev['title']}). All QR passes are now live in My Tickets!", grp["event_id"]),
                )

            conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND kind = 'SPLIT_INVITE' AND ref_id = ?", (user["user_id"], split_id))
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            if "wallet_balance" in str(exc):
                raise HTTPException(status_code=400, detail="Insufficient wallet balance to pay your share")
            raise HTTPException(status_code=409, detail=str(exc))

    event_hub.broadcast(grp["event_id"], {"type": "seats_updated", "event_id": grp["event_id"], "reason": "split_paid"})
    return {"status": "completed" if completed else "paid_waiting_others", "paid_amount": due_total, "completed": completed}


def decline_split(split_id: int, user: dict[str, Any]) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        conn.execute("BEGIN IMMEDIATE")
        grp = conn.execute("SELECT * FROM split_groups WHERE split_id = ?", (split_id,)).fetchone()
        if not grp or grp["status"] != "PENDING":
            conn.execute("ROLLBACK")
            raise HTTPException(status_code=400, detail="Split group is not pending")
        paid_shares = conn.execute(
            "SELECT user_id, amount_due FROM split_shares WHERE split_id = ? AND status = 'PAID'", (split_id,)
        ).fetchall()
        for ps in paid_shares:
            conn.execute("UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?", (ps["amount_due"], ps["user_id"]))
        all_seats = conn.execute("SELECT seat_id FROM split_shares WHERE split_id = ?", (split_id,)).fetchall()
        for (sid,) in all_seats:
            conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND seat_id = ?", (grp["event_id"], sid))
        conn.execute("UPDATE split_shares SET status = 'DECLINED' WHERE split_id = ? AND user_id = ?", (split_id, user["user_id"]))
        conn.execute("UPDATE split_groups SET status = 'CANCELLED' WHERE split_id = ?", (split_id,))
        conn.execute("UPDATE notifications SET is_read = 1 WHERE user_id = ? AND kind = 'SPLIT_INVITE' AND ref_id = ?", (user["user_id"], split_id))
        conn.execute("COMMIT")
    event_hub.broadcast(grp["event_id"], {"type": "seats_updated", "event_id": grp["event_id"], "reason": "split_declined"})
    return {"status": "cancelled"}
