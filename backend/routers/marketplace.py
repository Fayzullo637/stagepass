"""
Fan-to-Fan Verified Resale Marketplace & Group Split-Bill Controller.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException

from backend.core.database import get_db, rows_to_dicts
from backend.core.realtime import event_hub
from backend.core.security import require_user
from backend.schemas.orders import ResaleListRequest, SplitCreateRequest
from backend.services.marketplace_service import buy_resale, create_resale, create_split, decline_split, pay_split

router = APIRouter(tags=["Resale & Split-Bills"])


@router.get("/api/resale")
def list_resale_market(event_id: Optional[int] = None):
    where = ["rl.status = 'ACTIVE'", "t.ticket_status = 'VALID'"]
    params: list[Any] = []
    if event_id is not None:
        where.append("rl.event_id = ?")
        params.append(event_id)
    with get_db() as conn:
        rows = conn.execute(
            f"""SELECT rl.listing_id, rl.ticket_id, rl.seller_id, rl.event_id, rl.original_price, rl.asking_price,
                       rl.status, rl.created_at,
                       u.full_name AS seller_name, u.username AS seller_username,
                       t.ticket_code,
                       e.event_code, e.title AS event_title, e.event_date, e.poster_url,
                       v.name AS venue_name,
                       s.seat_id, s.row_label, s.seat_number,
                       vs.section_name, vs.tier_code, vs.color_hex
                FROM resale_listings rl
                JOIN tickets t ON t.ticket_id = rl.ticket_id
                JOIN users u ON u.user_id = rl.seller_id
                JOIN events e ON e.event_id = rl.event_id
                JOIN venues v ON v.venue_id = e.venue_id
                JOIN seats s ON s.seat_id = t.seat_id
                JOIN venue_sections vs ON vs.section_id = s.section_id
                WHERE {' AND '.join(where)}
                ORDER BY rl.listing_id DESC""",
            params,
        ).fetchall()
    return rows_to_dicts(rows)


@router.post("/api/tickets/{ticket_id}/resale")
def create_resale_listing(ticket_id: int, body: ResaleListRequest, user: dict[str, Any] = Depends(require_user)):
    return create_resale(ticket_id, body, user)


@router.delete("/api/resale/{listing_id}")
def cancel_resale_listing(listing_id: int, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM resale_listings WHERE listing_id = ?", (listing_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Listing not found")
        if row["seller_id"] != user["user_id"] and user["role"] != "ADMIN":
            raise HTTPException(status_code=403, detail="Not authorized to cancel this listing")
        conn.execute("UPDATE resale_listings SET status = 'CANCELLED' WHERE listing_id = ?", (listing_id,))
        conn.commit()
    event_hub.broadcast(row["event_id"], {"type": "seats_updated", "event_id": row["event_id"], "reason": "resale_cancelled"})
    return {"status": "cancelled"}


@router.post("/api/resale/{listing_id}/buy")
def buy_resale_ticket(listing_id: int, user: dict[str, Any] = Depends(require_user)):
    return buy_resale(listing_id, user)


@router.post("/api/splits")
def create_split_bill(body: SplitCreateRequest, user: dict[str, Any] = Depends(require_user)):
    return create_split(body, user)


@router.get("/api/splits/mine")
def get_my_splits(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        groups = conn.execute(
            """SELECT DISTINCT sg.split_id, sg.split_code, sg.event_id, sg.organizer_user_id, sg.total_amount, sg.status, sg.created_at,
                      e.title AS event_title, e.event_date, e.poster_url, v.name AS venue_name,
                      ou.full_name AS organizer_name
               FROM split_groups sg
               JOIN events e ON e.event_id = sg.event_id
               JOIN venues v ON v.venue_id = e.venue_id
               JOIN users ou ON ou.user_id = sg.organizer_user_id
               JOIN split_shares ss ON ss.split_id = sg.split_id
               WHERE sg.organizer_user_id = ? OR ss.user_id = ?
               ORDER BY sg.split_id DESC""",
            (user["user_id"], user["user_id"]),
        ).fetchall()
        out = []
        for g in groups:
            gdict = dict(g)
            shares = conn.execute(
                """SELECT ss.share_id, ss.user_id, ss.seat_id, ss.amount_due, ss.status, ss.paid_at,
                          u.full_name, u.username, s.row_label, s.seat_number, vs.section_name
                   FROM split_shares ss
                   JOIN users u ON u.user_id = ss.user_id
                   JOIN seats s ON s.seat_id = ss.seat_id
                   JOIN venue_sections vs ON vs.section_id = s.section_id
                   WHERE ss.split_id = ?""",
                (g["split_id"],),
            ).fetchall()
            gdict["shares"] = rows_to_dicts(shares)
            out.append(gdict)
    return out


@router.post("/api/splits/{split_id}/pay")
def pay_split_share(split_id: int, user: dict[str, Any] = Depends(require_user)):
    return pay_split(split_id, user)


@router.post("/api/splits/{split_id}/decline")
def decline_split_share(split_id: int, user: dict[str, Any] = Depends(require_user)):
    return decline_split(split_id, user)
