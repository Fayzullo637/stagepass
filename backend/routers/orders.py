"""
Orders, My Tickets, Refunds, Transfers, Upgrades & Gate Check-In Controller.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from backend.core.database import get_db, rows_to_dicts
from backend.core.security import require_roles, require_user
from backend.schemas.orders import CheckoutRequest, RefundRequest, SeatUpgradeRequest, TicketTransferRequest
from backend.services.checkout_service import (
    execute_atomic_checkout,
    execute_atomic_refund,
    execute_seat_upgrade,
    execute_ticket_transfer,
)

router = APIRouter(tags=["Orders & Tickets"])


@router.post("/api/checkout")
def atomic_checkout(body: CheckoutRequest, user: dict[str, Any] = Depends(require_user)):
    return execute_atomic_checkout(body, user)


@router.get("/api/my-tickets")
def get_my_tickets(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT
                   t.ticket_id, t.ticket_code, t.holder_name, t.price_paid, t.ticket_status, t.checked_in_at, t.created_at,
                   o.order_id, o.order_code, o.order_status, o.discount_amount, o.total_amount AS order_total,
                   e.event_id, e.event_code, e.title AS event_title, e.artist, e.event_date, e.doors_open, e.poster_url, e.status AS event_status,
                   v.name AS venue_name, v.address AS venue_address,
                   vs.section_name, vs.tier_code, vs.color_hex,
                   s.seat_id, s.row_label, s.seat_number,
                   rl.listing_id AS resale_listing_id, rl.asking_price AS resale_asking_price
               FROM tickets t
               JOIN orders o ON o.order_id = t.order_id
               JOIN events e ON e.event_id = t.event_id
               JOIN venues v ON v.venue_id = e.venue_id
               JOIN seats s ON s.seat_id = t.seat_id
               JOIN venue_sections vs ON vs.section_id = s.section_id
               LEFT JOIN resale_listings rl ON rl.ticket_id = t.ticket_id AND rl.status = 'ACTIVE'
               WHERE o.user_id = ?
               ORDER BY t.ticket_id DESC""",
            (user["user_id"],),
        ).fetchall()
    return rows_to_dicts(rows)


@router.get("/api/my-orders")
def get_my_orders(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT o.order_id, o.order_code, o.subtotal_amount, o.discount_amount, o.service_fee_total,
                      o.total_amount, o.order_status, o.created_at,
                      e.event_code, e.title AS event_title, e.event_date, v.name AS venue_name,
                      p.code AS promo_code,
                      (SELECT COUNT(*) FROM tickets t WHERE t.order_id = o.order_id) AS seat_count,
                      (SELECT GROUP_CONCAT(a.name, ', ') FROM order_addons oa JOIN addons a ON a.addon_id = oa.addon_id WHERE oa.order_id = o.order_id) AS addons_summary
               FROM orders o
               JOIN events e ON e.event_id = o.event_id
               JOIN venues v ON v.venue_id = e.venue_id
               LEFT JOIN promo_codes p ON p.promo_id = o.promo_id
               WHERE o.user_id = ?
               ORDER BY o.order_id DESC""",
            (user["user_id"],),
        ).fetchall()
    return rows_to_dicts(rows)


@router.post("/api/tickets/{ticket_id}/refund")
def atomic_refund_ticket(
    ticket_id: int,
    body: RefundRequest = RefundRequest(),
    user: dict[str, Any] = Depends(require_user),
):
    return execute_atomic_refund(ticket_id, body, user)


@router.post("/api/tickets/{ticket_id}/transfer")
def transfer_ticket(ticket_id: int, body: TicketTransferRequest, user: dict[str, Any] = Depends(require_user)):
    return execute_ticket_transfer(ticket_id, body, user)


@router.post("/api/tickets/{ticket_id}/upgrade")
def upgrade_ticket_seat(ticket_id: int, body: SeatUpgradeRequest, user: dict[str, Any] = Depends(require_user)):
    return execute_seat_upgrade(ticket_id, body, user)


@router.get("/api/tickets/verify/{ticket_code}")
def verify_ticket_code(ticket_code: str, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    code = ticket_code.strip().upper()
    with get_db() as conn:
        row = conn.execute(
            """SELECT t.ticket_id, t.ticket_code, t.holder_name, t.price_paid, t.ticket_status, t.checked_in_at,
                      o.order_code, e.event_code, e.title AS event_title, e.event_date,
                      v.name AS venue_name, vs.section_name, s.row_label, s.seat_number
               FROM tickets t
               JOIN orders o ON o.order_id = t.order_id
               JOIN events e ON e.event_id = t.event_id
               JOIN venues v ON v.venue_id = e.venue_id
               JOIN seats s ON s.seat_id = t.seat_id
               JOIN venue_sections vs ON vs.section_id = s.section_id
               WHERE UPPER(t.ticket_code) = ?""",
            (code,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"No digital pass found with code '{code}'")
    return dict(row)


@router.post("/api/tickets/{ticket_id}/checkin")
def checkin_ticket(ticket_id: int, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    with get_db() as conn:
        row = conn.execute("SELECT ticket_id, ticket_code, ticket_status FROM tickets WHERE ticket_id = ?", (ticket_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Ticket not found")
        if row["ticket_status"] != "VALID":
            raise HTTPException(status_code=400, detail=f"Cannot check in ticket with status {row['ticket_status']}")
        conn.execute(
            "UPDATE tickets SET ticket_status = 'USED', checked_in_at = datetime('now') WHERE ticket_id = ?",
            (ticket_id,),
        )
        conn.execute(
            """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
               VALUES ('tickets', ?, 'GATE_CHECKIN', ?, ?)""",
            (ticket_id, user["user_id"], f"Gate QR check-in validated for {row['ticket_code']}"),
        )
        conn.commit()
    return {"status": "checked_in", "ticket_code": row["ticket_code"]}
