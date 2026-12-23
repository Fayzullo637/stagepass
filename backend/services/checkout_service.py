"""
ACID Box-Office Transaction Service (Equivalent to C# CheckoutService / UnitOfWork).
Encapsulates explicit BEGIN IMMEDIATE / SAVEPOINT / ROLLBACK / COMMIT workflows:
  1. Multi-seat Checkout with Promo, Add-ons & Loyalty Redemption (SAVEPOINT sp_seats_locked)
  2. Partial Ticket Refund & Instant Seat Release (SAVEPOINT sp_before_refund)
  3. Atomic Peer-to-Peer Ticket Transfer
  4. 1-Click Seat Tier Upgrade (SAVEPOINT sp_seat_upgrade)
  5. Atomic Event Cancellation & Bulk Buyer Wallet Refund (SAVEPOINT sp_event_cancel)
"""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from fastapi import HTTPException

from backend.core.database import get_db
from backend.core.realtime import event_hub
from backend.schemas.events import CancelEventRequest
from backend.schemas.orders import CheckoutRequest, RefundRequest, SeatUpgradeRequest, TicketTransferRequest
from database.seed_data import round_uzs


def execute_atomic_checkout(body: CheckoutRequest, user: dict[str, Any]) -> dict[str, Any]:
    unique_seat_ids = list(dict.fromkeys(body.seat_ids))
    trace: list[dict[str, str]] = []

    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            trace.append({"step": "BEGIN IMMEDIATE", "detail": "Acquired exclusive write lock on database"})

            ev = conn.execute("SELECT * FROM events WHERE event_id = ?", (body.event_id,)).fetchone()
            if not ev:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Event not found")

            placeholders = ",".join("?" for _ in unique_seat_ids)
            seat_rows = conn.execute(
                f"""SELECT s.seat_id, s.row_label, s.seat_number, vs.section_name, vs.tier_code,
                           CAST(ROUND(? * vs.price_multiplier / 1000.0) * 1000 AS INTEGER) AS seat_price
                    FROM seats s
                    JOIN venue_sections vs ON vs.section_id = s.section_id
                    WHERE s.venue_id = ? AND s.seat_id IN ({placeholders})""",
                [ev["base_price"], ev["venue_id"], *unique_seat_ids],
            ).fetchall()

            if len(seat_rows) != len(unique_seat_ids):
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="One or more selected seats do not belong to this venue")

            promo_id = None
            discount_pct = 0
            if body.promo_code and body.promo_code.strip():
                p_row = conn.execute(
                    "SELECT * FROM promo_codes WHERE UPPER(code) = ?",
                    (body.promo_code.strip().upper(),),
                ).fetchone()
                if not p_row:
                    conn.execute("ROLLBACK")
                    raise HTTPException(status_code=400, detail=f"Promo code '{body.promo_code}' not found")
                promo_id = p_row["promo_id"]
                discount_pct = p_row["discount_pct"]

            unique_addon_ids = list(dict.fromkeys(body.addon_ids or []))
            addon_rows = []
            if unique_addon_ids:
                a_ph = ",".join("?" for _ in unique_addon_ids)
                addon_rows = conn.execute(
                    f"SELECT addon_id, addon_code, name, price FROM addons WHERE addon_id IN ({a_ph})",
                    unique_addon_ids,
                ).fetchall()

            addons_total = sum(a["price"] for a in addon_rows)
            subtotal = sum(r["seat_price"] for r in seat_rows)
            promo_discount = round_uzs(subtotal * discount_pct / 100.0)

            points_redeemed = 0
            points_discount = 0
            if body.redeem_points:
                avail_pts = conn.execute(
                    "SELECT COALESCE(SUM(points_delta), 0) FROM loyalty_ledger WHERE user_id = ?",
                    (user["user_id"],),
                ).fetchone()[0]
                usable_blocks = min(avail_pts // 100, max(0, (subtotal - promo_discount) // 10000))
                if usable_blocks > 0:
                    points_redeemed = usable_blocks * 100
                    points_discount = usable_blocks * 10000

            discount_amount = promo_discount + points_discount
            service_fee_total = ev["service_fee"] * len(seat_rows)
            total_amount = max(0, subtotal - discount_amount + service_fee_total + addons_total)

            order_code = f"ORD-{uuid.uuid4().hex[:6].upper()}"
            cur = conn.execute(
                """INSERT INTO orders (
                       order_code, user_id, event_id, promo_id,
                       subtotal_amount, discount_amount, service_fee_total, total_amount, order_status
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED')""",
                (order_code, user["user_id"], body.event_id, promo_id, subtotal, discount_amount, service_fee_total, total_amount),
            )
            order_id = cur.lastrowid
            trace.append({"step": "INSERT orders", "detail": f"Created {order_code} (total {total_amount:,} UZS); promo & status triggers validated"})

            for a in addon_rows:
                conn.execute(
                    "INSERT INTO order_addons (order_id, addon_id, quantity, unit_price) VALUES (?, ?, 1, ?)",
                    (order_id, a["addon_id"], a["price"]),
                )
            if addon_rows:
                trace.append({"step": "INSERT order_addons", "detail": f"Attached {len(addon_rows)} upgrade add-on(s) (+{addons_total:,} UZS)"})

            ratio = (subtotal - discount_amount) / max(subtotal, 1)
            holder = (body.holder_name or user["full_name"]).strip()
            issued_tickets = []
            for s in seat_rows:
                tcode = f"SP-{uuid.uuid4().hex[:6].upper()}"
                paid = round_uzs(s["seat_price"] * ratio)
                tcur = conn.execute(
                    """INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
                       VALUES (?, ?, ?, ?, ?, ?, 'VALID')""",
                    (tcode, order_id, body.event_id, s["seat_id"], holder, paid),
                )
                issued_tickets.append({
                    "ticket_id": tcur.lastrowid,
                    "ticket_code": tcode,
                    "section_name": s["section_name"],
                    "row_label": s["row_label"],
                    "seat_number": s["seat_number"],
                    "price_paid": paid,
                    "ticket_status": "VALID",
                })
            trace.append({"step": "INSERT tickets", "detail": f"Locked {len(issued_tickets)} seats; anti-double-booking & audit triggers succeeded"})

            conn.execute("SAVEPOINT sp_seats_locked")
            trace.append({"step": "SAVEPOINT sp_seats_locked", "detail": "Created savepoint prior to wallet settlement"})

            if body.simulate_failure == "payment_error":
                conn.execute("ROLLBACK TO sp_seats_locked")
                trace.append({"step": "ROLLBACK TO sp_seats_locked", "detail": "Simulated payment gateway failure — reverted post-savepoint settlement"})
                conn.execute("ROLLBACK")
                trace.append({"step": "ROLLBACK", "detail": "Full atomic rollback completed — 0 seats locked, wallet untouched"})
                bal = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (user["user_id"],)).fetchone()[0]
                return {
                    "committed": False,
                    "rolled_back": True,
                    "reason": "Simulated payment gateway timeout triggered ROLLBACK TO sp_seats_locked -> full ROLLBACK.",
                    "wallet_balance": bal,
                    "trace": trace,
                }

            deduct_amount = total_amount if body.simulate_failure != "insufficient_funds" else (user["wallet_balance"] + 500000)
            conn.execute(
                "UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?",
                (deduct_amount, user["user_id"]),
            )
            trace.append({"step": "UPDATE users.wallet_balance", "detail": f"Deducted -{deduct_amount:,} UZS (CHECK wallet_balance >= 0 passed)"})

            conn.execute(
                f"DELETE FROM seat_holds WHERE event_id = ? AND seat_id IN ({placeholders})",
                [body.event_id, *unique_seat_ids],
            )
            if points_redeemed > 0:
                conn.execute(
                    "INSERT INTO loyalty_ledger (user_id, points_delta, reason, order_id) VALUES (?, ?, ?, ?)",
                    (user["user_id"], -points_redeemed, f"Redeemed {points_redeemed} pts on {order_code}", order_id),
                )
            earned_pts = max(10, total_amount // 2000)
            conn.execute(
                "INSERT INTO loyalty_ledger (user_id, points_delta, reason, order_id) VALUES (?, ?, ?, ?)",
                (user["user_id"], earned_pts, f"Earned points from {order_code} ({ev['event_code']})", order_id),
            )

            conn.execute("COMMIT")
            trace.append({"step": "COMMIT", "detail": f"Transaction committed durably — +{earned_pts} loyalty pts awarded!"})
            event_hub.broadcast(body.event_id, {"type": "seats_updated", "event_id": body.event_id, "reason": "booked"})

            new_bal = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (user["user_id"],)).fetchone()[0]
            return {
                "committed": True,
                "rolled_back": False,
                "order": {
                    "order_id": order_id,
                    "order_code": order_code,
                    "subtotal_amount": subtotal,
                    "discount_amount": discount_amount,
                    "service_fee_total": service_fee_total,
                    "addons_total": addons_total,
                    "total_amount": total_amount,
                    "points_redeemed": points_redeemed,
                    "points_earned": earned_pts,
                },
                "addons": [dict(a) for a in addon_rows],
                "tickets": issued_tickets,
                "wallet_balance": new_bal,
                "trace": trace,
            }

        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            msg = str(exc)
            if "wallet_balance" in msg:
                raise HTTPException(
                    status_code=400,
                    detail="CHECK CONSTRAINT + ROLLBACK: Insufficient wallet balance. Top up your wallet to complete booking.",
                )
            raise HTTPException(status_code=409, detail=f"DATABASE CONSTRAINT / TRIGGER ROLLBACK: {msg}")


def execute_atomic_refund(ticket_id: int, body: RefundRequest, user: dict[str, Any]) -> dict[str, Any]:
    trace: list[dict[str, str]] = []
    event_id_to_broadcast: int | None = None
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            trace.append({"step": "BEGIN IMMEDIATE", "detail": f"Started atomic refund transaction for ticket #{ticket_id}"})

            row = conn.execute(
                """SELECT t.ticket_id, t.ticket_code, t.event_id, t.price_paid, t.ticket_status, o.user_id, o.order_id
                   FROM tickets t
                   JOIN orders o ON o.order_id = t.order_id
                   WHERE t.ticket_id = ?""",
                (ticket_id,),
            ).fetchone()
            if not row:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Ticket not found")
            if row["user_id"] != user["user_id"] and user["role"] not in ("ADMIN", "ORGANIZER"):
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=403, detail="You can only refund your own tickets")
            if row["ticket_status"] != "VALID":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail=f"Ticket is already {row['ticket_status']} and cannot be refunded")

            event_id_to_broadcast = row["event_id"]
            conn.execute("SAVEPOINT sp_before_refund")
            trace.append({"step": "SAVEPOINT sp_before_refund", "detail": "Saved clean pre-refund state"})

            conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = ?", (ticket_id,))
            trace.append({"step": "UPDATE tickets -> REFUNDED", "detail": "Fired trg_ticket_refund_audit & waitlist trigger"})

            conn.execute(
                "UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?",
                (row["price_paid"], row["user_id"]),
            )
            trace.append({"step": "UPDATE users.wallet_balance", "detail": f"Credited +{row['price_paid']:,} UZS back to buyer wallet"})

            if body.simulate_failure:
                conn.execute("ROLLBACK TO sp_before_refund")
                conn.execute("ROLLBACK")
                trace.append({"step": "ROLLBACK TO sp_before_refund", "detail": "Simulated bank reversal error — ticket stayed VALID, wallet unchanged!"})
                bal = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (row["user_id"],)).fetchone()[0]
                return {
                    "committed": False,
                    "rolled_back": True,
                    "ticket_code": row["ticket_code"],
                    "wallet_balance": bal,
                    "trace": trace,
                }

            conn.execute("COMMIT")
            trace.append({"step": "COMMIT", "detail": "Refund committed — physical seat is now immediately AVAILABLE on the arena map!"})

            new_bal = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (row["user_id"],)).fetchone()[0]
            if event_id_to_broadcast is not None:
                event_hub.broadcast(event_id_to_broadcast, {"type": "seats_updated", "event_id": event_id_to_broadcast, "reason": "refund"})
            return {
                "committed": True,
                "rolled_back": False,
                "ticket_code": row["ticket_code"],
                "refunded_amount": row["price_paid"],
                "wallet_balance": new_bal,
                "trace": trace,
            }
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=str(exc))


def execute_ticket_transfer(ticket_id: int, body: TicketTransferRequest, user: dict[str, Any]) -> dict[str, Any]:
    target_key = body.recipient.strip().lower()
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            trow = conn.execute(
                """SELECT t.ticket_id, t.ticket_code, t.event_id, t.seat_id, t.price_paid, t.ticket_status, o.user_id
                   FROM tickets t
                   JOIN orders o ON o.order_id = t.order_id
                   WHERE t.ticket_id = ?""",
                (ticket_id,),
            ).fetchone()
            if not trow:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Ticket not found")
            if trow["user_id"] != user["user_id"] and user["role"] != "ADMIN":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=403, detail="You can only transfer your own passes")
            if trow["ticket_status"] != "VALID":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail=f"Only VALID passes can be transferred (status: {trow['ticket_status']})")

            recip = conn.execute(
                "SELECT user_id, username, full_name, email FROM users WHERE (LOWER(username) = ? OR LOWER(email) = ?) AND is_active = 1",
                (target_key, target_key),
            ).fetchone()
            if not recip:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail=f"No active STAGEPASS user found matching '{body.recipient}'")
            if recip["user_id"] == user["user_id"]:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Cannot transfer a pass to yourself")

            xfer_code = f"XFR-{uuid.uuid4().hex[:6].upper()}"
            ocur = conn.execute(
                """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount, order_status)
                   VALUES (?, ?, ?, NULL, 0, 0, 0, 0, 'CONFIRMED')""",
                (xfer_code, recip["user_id"], trow["event_id"]),
            )
            conn.execute(
                "UPDATE tickets SET order_id = ?, holder_name = ? WHERE ticket_id = ?",
                (ocur.lastrowid, recip["full_name"], ticket_id),
            )
            conn.execute("UPDATE resale_listings SET status = 'CANCELLED' WHERE ticket_id = ? AND status = 'ACTIVE'", (ticket_id,))
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('tickets', ?, 'TICKET_TRANSFERRED', ?, ?)""",
                (ticket_id, user["user_id"], f"Transferred {trow['ticket_code']} from {user['username']} to {recip['username']} ({recip['full_name']})"),
            )
            conn.execute("COMMIT")
            return {
                "transferred": True,
                "ticket_code": trow["ticket_code"],
                "recipient_name": recip["full_name"],
                "recipient_username": recip["username"],
            }
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=str(exc))


def execute_seat_upgrade(ticket_id: int, body: SeatUpgradeRequest, user: dict[str, Any]) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            trow = conn.execute(
                """SELECT t.ticket_id, t.ticket_code, t.event_id, t.seat_id AS old_seat_id, t.price_paid, t.ticket_status,
                          o.user_id, e.title AS event_title
                   FROM tickets t
                   JOIN orders o ON o.order_id = t.order_id
                   JOIN events e ON e.event_id = t.event_id
                   WHERE t.ticket_id = ?""",
                (ticket_id,),
            ).fetchone()
            if not trow:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Ticket not found")
            if trow["user_id"] != user["user_id"]:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=403, detail="You can only upgrade your own ticket")
            if trow["ticket_status"] != "VALID":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Only VALID tickets can be upgraded")

            new_seat = conn.execute(
                """SELECT seat_id, section_name, tier_code, row_label, seat_number, seat_price, seat_status
                   FROM vw_seat_availability
                   WHERE event_id = ? AND seat_id = ?""",
                (trow["event_id"], body.new_seat_id),
            ).fetchone()
            if not new_seat or new_seat["seat_status"] != "AVAILABLE":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=409, detail="Selected target seat is not available")

            diff = new_seat["seat_price"] - trow["price_paid"]
            if diff <= 0:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Please choose a higher-tier seat to upgrade")

            conn.execute("SAVEPOINT sp_seat_upgrade")
            conn.execute("UPDATE users SET wallet_balance = wallet_balance - ? WHERE user_id = ?", (diff, user["user_id"]))
            conn.execute("UPDATE resale_listings SET status = 'CANCELLED' WHERE ticket_id = ? AND status = 'ACTIVE'", (ticket_id,))
            conn.execute(
                "UPDATE tickets SET seat_id = ?, price_paid = ? WHERE ticket_id = ?",
                (body.new_seat_id, new_seat["seat_price"], ticket_id),
            )
            conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND seat_id = ?", (trow["event_id"], body.new_seat_id))
            conn.execute(
                """INSERT INTO notifications (user_id, kind, title, body, ref_id)
                   VALUES (?, 'SEAT_UPGRADED', 'Seat Upgraded!', ?, ?)""",
                (
                    user["user_id"],
                    f"{trow['ticket_code']} upgraded to {new_seat['section_name']} Row {new_seat['row_label']} #{new_seat['seat_number']} (paid +{diff:,} UZS difference).",
                    trow["event_id"],
                ),
            )
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('tickets', ?, 'SEAT_UPGRADED', ?, ?)""",
                (
                    ticket_id,
                    user["user_id"],
                    f"Upgraded {trow['ticket_code']} seat #{trow['old_seat_id']} -> #{body.new_seat_id} (+{diff:,} UZS)",
                ),
            )
            conn.execute("COMMIT")
        except sqlite3.IntegrityError as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            if "wallet_balance" in str(exc):
                raise HTTPException(status_code=400, detail="Insufficient wallet balance for seat upgrade difference")
            raise HTTPException(status_code=409, detail=str(exc))

    event_hub.broadcast(trow["event_id"], {"type": "seats_updated", "event_id": trow["event_id"], "reason": "upgrade"})
    return {
        "status": "upgraded",
        "ticket_code": trow["ticket_code"],
        "new_section": new_seat["section_name"],
        "new_row": new_seat["row_label"],
        "new_seat_number": new_seat["seat_number"],
        "difference_paid": diff,
    }


def execute_atomic_cancel_event(event_id: int, body: CancelEventRequest, user: dict[str, Any]) -> dict[str, Any]:
    trace: list[dict[str, str]] = []
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            ev = conn.execute("SELECT event_id, event_code, title, status FROM events WHERE event_id = ?", (event_id,)).fetchone()
            if not ev:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Event not found")
            if ev["status"] == "CANCELLED":
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=400, detail="Event is already CANCELLED")

            conn.execute("SAVEPOINT sp_event_cancel")
            trace.append({"step": "SAVEPOINT sp_event_cancel", "detail": f"Snapshotted event {ev['event_code']} before bulk cancellation"})

            refund_rows = conn.execute(
                """SELECT o.user_id, SUM(t.price_paid) AS refund_sum, COUNT(t.ticket_id) AS ticket_cnt
                   FROM tickets t
                   JOIN orders o ON o.order_id = t.order_id
                   WHERE t.event_id = ? AND t.ticket_status = 'VALID'
                   GROUP BY o.user_id""",
                (event_id,),
            ).fetchall()

            conn.execute("UPDATE events SET status = 'CANCELLED' WHERE event_id = ?", (event_id,))
            trace.append({"step": "UPDATE events -> CANCELLED", "detail": f"Marked {ev['event_code']} CANCELLED (blocks new orders via trigger)"})

            total_refunded = 0
            total_tickets = 0
            for r in refund_rows:
                conn.execute(
                    "UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?",
                    (r["refund_sum"], r["user_id"]),
                )
                total_refunded += r["refund_sum"]
                total_tickets += r["ticket_cnt"]

            conn.execute("UPDATE orders SET order_status = 'CANCELLED' WHERE event_id = ?", (event_id,))
            conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE event_id = ? AND ticket_status = 'VALID'", (event_id,))
            trace.append({
                "step": "BULK WALLET REFUND",
                "detail": f"Credited {total_refunded:,} UZS across {len(refund_rows)} buyers ({total_tickets} tickets marked REFUNDED)",
            })

            if body.simulate_failure:
                conn.execute("ROLLBACK TO sp_event_cancel")
                conn.execute("ROLLBACK")
                trace.append({"step": "ROLLBACK TO sp_event_cancel", "detail": "Simulated settlement outage — event remains ON_SALE, 0 partial refunds!"})
                return {
                    "committed": False,
                    "rolled_back": True,
                    "event_code": ev["event_code"],
                    "affected_tickets": total_tickets,
                    "refunded_uzs": total_refunded,
                    "trace": trace,
                }

            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('events', ?, 'EVENT_CANCEL_BULK_REFUND', ?, ?)""",
                (event_id, user["user_id"], f"Cancelled {ev['event_code']} & atomically refunded {total_refunded:,} UZS ({total_tickets} tickets)"),
            )
            conn.execute("COMMIT")
            trace.append({"step": "COMMIT", "detail": "Bulk cancellation and all buyer refunds committed atomically"})
            return {
                "committed": True,
                "rolled_back": False,
                "event_code": ev["event_code"],
                "affected_tickets": total_tickets,
                "refunded_uzs": total_refunded,
                "trace": trace,
            }
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=str(exc))
