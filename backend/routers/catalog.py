"""
Public Catalog, Interactive Seat Map, Holds, Waitlist, Reviews & Promo Validation Controller.
"""

from __future__ import annotations

import time
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.core.database import get_db, rows_to_dicts
from backend.core.realtime import event_hub
from backend.core.security import get_optional_user, require_user
from backend.schemas.events import ReviewCreateRequest, SeatHoldRequest, WaitlistJoinRequest
from backend.schemas.orders import PromoValidateRequest

router = APIRouter(tags=["Catalog & Seat Map"])


@router.get("/api/venues")
def list_venues():
    with get_db() as conn:
        rows = conn.execute(
            """SELECT v.*,
                      (SELECT COUNT(*) FROM seats s WHERE s.venue_id = v.venue_id) AS mapped_seats,
                      (SELECT COUNT(*) FROM events e WHERE e.venue_id = v.venue_id AND e.status IN ('ON_SALE', 'SOLD_OUT')) AS active_events
               FROM venues v
               ORDER BY v.venue_id"""
        ).fetchall()
    return rows_to_dicts(rows)


@router.get("/api/categories")
def list_categories():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM categories ORDER BY category_id").fetchall()
    return rows_to_dicts(rows)


@router.get("/api/addons")
def list_addons():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM addons ORDER BY addon_id").fetchall()
    return rows_to_dicts(rows)


@router.get("/api/saved-events")
def get_saved_events(user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT event_id FROM saved_events WHERE user_id = ? ORDER BY saved_at DESC",
            (user["user_id"],),
        ).fetchall()
    return {"event_ids": [r["event_id"] for r in rows]}


@router.post("/api/saved-events/{event_id}/toggle")
def toggle_saved_event(event_id: int, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        exists = conn.execute(
            "SELECT 1 FROM saved_events WHERE user_id = ? AND event_id = ?",
            (user["user_id"], event_id),
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM saved_events WHERE user_id = ? AND event_id = ?", (user["user_id"], event_id))
            saved = False
        else:
            conn.execute("INSERT INTO saved_events (user_id, event_id) VALUES (?, ?)", (user["user_id"], event_id))
            saved = True
        conn.commit()
    return {"event_id": event_id, "saved": saved}


@router.get("/api/events")
def list_events(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    venue_id: Optional[int] = Query(default=None),
    include_past: bool = Query(default=False),
    include_cancelled: bool = Query(default=False),
    user: Optional[dict[str, Any]] = Depends(get_optional_user),
):
    is_privileged = user is not None and user["role"] in ("ADMIN", "ORGANIZER")
    clauses = []
    params: list[Any] = []

    if include_cancelled and is_privileged:
        pass
    elif include_past:
        clauses.append("status IN ('ON_SALE', 'SOLD_OUT', 'COMPLETED')")
    else:
        clauses.append("status IN ('ON_SALE', 'SOLD_OUT')")

    if search and search.strip():
        like = f"%{search.strip()}%"
        clauses.append("(title LIKE ? OR artist LIKE ? OR venue_name LIKE ? OR category_name LIKE ?)")
        params.extend([like, like, like, like])

    if category and category.strip() and category != "all":
        clauses.append("(category_slug = ? OR LOWER(category_name) = LOWER(?))")
        params.extend([category.strip(), category.strip()])

    if venue_id:
        clauses.append("venue_id = ?")
        params.append(venue_id)

    where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    sql = f"""SELECT c.*,
                     (SELECT COUNT(*) FROM resale_listings rl
                      JOIN tickets tk ON tk.ticket_id = rl.ticket_id
                      WHERE rl.event_id = c.event_id AND rl.status = 'ACTIVE' AND tk.ticket_status = 'VALID') AS resale_count
              FROM vw_event_catalog c
              {where_sql}
              ORDER BY is_featured DESC,
                       CASE status WHEN 'ON_SALE' THEN 0 WHEN 'SOLD_OUT' THEN 1 WHEN 'COMPLETED' THEN 2 ELSE 3 END ASC,
                       event_date ASC"""

    with get_db() as conn:
        rows = conn.execute(sql, params).fetchall()
    return rows_to_dicts(rows)


@router.get("/api/events/{event_id}")
def get_event_detail(event_id: int, user: Optional[dict[str, Any]] = Depends(get_optional_user)):
    with get_db() as conn:
        ev = conn.execute("SELECT * FROM vw_event_catalog WHERE event_id = ?", (event_id,)).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Event not found")

        sections = conn.execute(
            """SELECT
                   vs.section_id, vs.section_name, vs.tier_code, vs.price_multiplier, vs.color_hex, vs.display_order,
                   CAST(ROUND(? * vs.price_multiplier / 1000.0) * 1000 AS INTEGER) AS tier_price,
                   (SELECT COUNT(*) FROM seats s WHERE s.section_id = vs.section_id) AS total_seats,
                   (SELECT COUNT(*) FROM seats s WHERE s.section_id = vs.section_id
                    AND NOT EXISTS (
                        SELECT 1 FROM tickets t WHERE t.event_id = ? AND t.seat_id = s.seat_id AND t.ticket_status IN ('VALID','USED')
                    )) AS available_seats
               FROM venue_sections vs
               WHERE vs.venue_id = ?
               ORDER BY vs.display_order ASC""",
            (ev["base_price"], event_id, ev["venue_id"]),
        ).fetchall()

        reviews = conn.execute(
            """SELECT r.review_id, r.rating, r.comment, r.created_at, u.full_name, u.username
               FROM reviews r
               JOIN users u ON u.user_id = r.user_id
               WHERE r.event_id = ?
               ORDER BY r.created_at DESC""",
            (event_id,),
        ).fetchall()

        schedule = conn.execute(
            """SELECT schedule_id, slot_time, title, detail, display_order
               FROM event_schedule
               WHERE event_id = ?
               ORDER BY display_order ASC""",
            (event_id,),
        ).fetchall()

        attendees = conn.execute(
            """SELECT DISTINCT t.holder_name
               FROM tickets t
               WHERE t.event_id = ? AND t.ticket_status IN ('VALID', 'USED')
               ORDER BY t.ticket_id DESC LIMIT 8""",
            (event_id,),
        ).fetchall()

        going_count = conn.execute(
            "SELECT COUNT(*) FROM tickets WHERE event_id = ? AND ticket_status IN ('VALID', 'USED')",
            (event_id,),
        ).fetchone()[0]

        waitlist_count = conn.execute(
            "SELECT COUNT(*) FROM event_waitlist WHERE event_id = ? AND status = 'WAITING'",
            (event_id,),
        ).fetchone()[0]

        user_on_waitlist = False
        if user:
            wl_row = conn.execute(
                "SELECT 1 FROM event_waitlist WHERE event_id = ? AND user_id = ? AND status = 'WAITING' LIMIT 1",
                (event_id, user["user_id"]),
            ).fetchone()
            user_on_waitlist = wl_row is not None

    return {
        "event": dict(ev),
        "sections": rows_to_dicts(sections),
        "reviews": rows_to_dicts(reviews),
        "schedule": rows_to_dicts(schedule),
        "attendees": [r["holder_name"] for r in attendees],
        "going_count": going_count,
        "waitlist_count": waitlist_count,
        "user_on_waitlist": user_on_waitlist,
    }


@router.get("/api/events/{event_id}/seats")
def get_event_seats(event_id: int, user: Optional[dict[str, Any]] = Depends(get_optional_user)):
    uid = user["user_id"] if user else -1
    with get_db() as conn:
        ev = conn.execute("SELECT * FROM vw_event_catalog WHERE event_id = ?", (event_id,)).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Event not found")

        conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND expires_at <= datetime('now')", (event_id,))
        conn.commit()

        seats = conn.execute(
            """SELECT sa.seat_id, sa.section_id, sa.section_name, sa.tier_code, sa.color_hex, sa.display_order,
                      sa.row_label, sa.seat_number, sa.x_pos, sa.y_pos, sa.is_accessible, sa.seat_price, sa.seat_status,
                      CASE
                          WHEN sh.user_id IS NULL THEN 'NONE'
                          WHEN sh.user_id = ? THEN 'MINE'
                          ELSE 'OTHER'
                      END AS hold_status,
                      sh.expires_at AS hold_expires_at,
                      rl.listing_id AS resale_listing_id,
                      rl.asking_price AS resale_price,
                      rl.original_price AS resale_original_price,
                      su.full_name AS resale_seller,
                      rl.seller_id AS resale_seller_id
               FROM vw_seat_availability sa
               LEFT JOIN seat_holds sh
                      ON sh.event_id = sa.event_id AND sh.seat_id = sa.seat_id AND sh.expires_at > datetime('now')
               LEFT JOIN tickets tk
                      ON tk.event_id = sa.event_id AND tk.seat_id = sa.seat_id AND tk.ticket_status = 'VALID'
               LEFT JOIN resale_listings rl
                      ON rl.ticket_id = tk.ticket_id AND rl.status = 'ACTIVE'
               LEFT JOIN users su
                      ON su.user_id = rl.seller_id
               WHERE sa.event_id = ?
               ORDER BY sa.display_order ASC, sa.row_label ASC, sa.seat_number ASC""",
            (uid, event_id),
        ).fetchall()

        tiers = conn.execute(
            """SELECT vs.section_name, vs.tier_code, vs.color_hex, vs.display_order,
                      CAST(ROUND(? * vs.price_multiplier / 1000.0) * 1000 AS INTEGER) AS seat_price,
                      COUNT(sa.seat_id) AS total,
                      SUM(CASE WHEN sa.seat_status = 'AVAILABLE' THEN 1 ELSE 0 END) AS available
               FROM venue_sections vs
               JOIN vw_seat_availability sa ON sa.section_id = vs.section_id AND sa.event_id = ?
               WHERE vs.venue_id = ?
               GROUP BY vs.section_id, vs.section_name, vs.tier_code, vs.color_hex, vs.display_order
               ORDER BY vs.display_order ASC""",
            (ev["base_price"], event_id, ev["venue_id"]),
        ).fetchall()

    return {
        "event": dict(ev),
        "tiers": rows_to_dicts(tiers),
        "seats": rows_to_dicts(seats),
        "active_viewers": max(1, len(event_hub.rooms.get(event_id, set()))),
    }


@router.post("/api/events/{event_id}/holds")
def set_seat_holds(event_id: int, body: SeatHoldRequest, user: dict[str, Any] = Depends(require_user)):
    unique_ids = list(dict.fromkeys(body.seat_ids))
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND expires_at <= datetime('now')", (event_id,))
            if unique_ids:
                ph = ",".join("?" for _ in unique_ids)
                conn.execute(
                    f"DELETE FROM seat_holds WHERE event_id = ? AND user_id = ? AND seat_id NOT IN ({ph})",
                    [event_id, user["user_id"], *unique_ids],
                )
            else:
                conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND user_id = ?", (event_id, user["user_id"]))

            held_ids: list[int] = []
            blocked_ids: list[int] = []
            expires_at = None
            for sid in unique_ids:
                other = conn.execute(
                    "SELECT user_id FROM seat_holds WHERE event_id = ? AND seat_id = ? AND expires_at > datetime('now')",
                    (event_id, sid),
                ).fetchone()
                if other and other["user_id"] != user["user_id"]:
                    blocked_ids.append(sid)
                    continue
                sold = conn.execute(
                    "SELECT 1 FROM tickets WHERE event_id = ? AND seat_id = ? AND ticket_status IN ('VALID', 'USED')",
                    (event_id, sid),
                ).fetchone()
                if sold:
                    blocked_ids.append(sid)
                    continue
                conn.execute(
                    """INSERT INTO seat_holds (event_id, seat_id, user_id, expires_at)
                       VALUES (?, ?, ?, datetime('now', '+5 minutes'))
                       ON CONFLICT(event_id, seat_id)
                       DO UPDATE SET expires_at = datetime('now', '+5 minutes') WHERE user_id = excluded.user_id""",
                    (event_id, sid, user["user_id"]),
                )
                held_ids.append(sid)

            if held_ids:
                expires_at = conn.execute(
                    "SELECT MAX(expires_at) FROM seat_holds WHERE event_id = ? AND user_id = ?",
                    (event_id, user["user_id"]),
                ).fetchone()[0]

            conn.execute("COMMIT")
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=str(exc))

    event_hub.broadcast(event_id, {"type": "seats_updated", "event_id": event_id, "reason": "hold"})
    return {"held_seat_ids": held_ids, "blocked_seat_ids": blocked_ids, "expires_at": expires_at, "ttl_seconds": 300}


@router.delete("/api/events/{event_id}/holds")
def clear_seat_holds(event_id: int, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute("DELETE FROM seat_holds WHERE event_id = ? AND user_id = ?", (event_id, user["user_id"]))
        conn.commit()
    event_hub.broadcast(event_id, {"type": "seats_updated", "event_id": event_id, "reason": "release"})
    return {"status": "released"}


@router.post("/api/events/{event_id}/waitlist")
def join_event_waitlist(event_id: int, body: WaitlistJoinRequest, user: dict[str, Any] = Depends(require_user)):
    tier = body.tier_code.upper()
    if tier not in ("ANY", "VIP", "LOWER", "BALCONY"):
        tier = "ANY"
    with get_db() as conn:
        conn.execute(
            """INSERT INTO event_waitlist (event_id, user_id, tier_code, status)
               VALUES (?, ?, ?, 'WAITING')
               ON CONFLICT(event_id, user_id, tier_code) DO UPDATE SET status = 'WAITING'""",
            (event_id, user["user_id"], tier),
        )
        conn.commit()
    return {"status": "joined", "event_id": event_id, "tier_code": tier}


@router.delete("/api/events/{event_id}/waitlist")
def leave_event_waitlist(event_id: int, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        conn.execute(
            "DELETE FROM event_waitlist WHERE event_id = ? AND user_id = ? AND status = 'WAITING'",
            (event_id, user["user_id"]),
        )
        conn.commit()
    return {"status": "left", "event_id": event_id}


@router.post("/api/events/{event_id}/reviews")
def upsert_review(event_id: int, body: ReviewCreateRequest, user: dict[str, Any] = Depends(require_user)):
    with get_db() as conn:
        exists = conn.execute("SELECT 1 FROM events WHERE event_id = ?", (event_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail="Event not found")
        conn.execute(
            """INSERT INTO reviews (user_id, event_id, rating, comment)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, event_id)
               DO UPDATE SET rating = excluded.rating, comment = excluded.comment, created_at = datetime('now')""",
            (user["user_id"], event_id, body.rating, body.comment.strip()),
        )
        conn.commit()
    return {"status": "saved"}


@router.post("/api/promos/validate")
def validate_promo(body: PromoValidateRequest):
    code = body.code.strip().upper()
    with get_db() as conn:
        row = conn.execute("SELECT * FROM promo_codes WHERE UPPER(code) = ?", (code,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail=f"Promo code '{code}' does not exist")
    promo = dict(row)
    today = time.strftime("%Y-%m-%d")
    if promo["is_active"] == 0:
        raise HTTPException(status_code=400, detail=f"Promo '{code}' is inactive")
    if promo["expires_at"] < today:
        raise HTTPException(status_code=400, detail=f"Promo '{code}' expired on {promo['expires_at']}")
    if promo["used_count"] >= promo["max_uses"]:
        raise HTTPException(
            status_code=400,
            detail=f"Promo '{code}' has reached its max usage ceiling ({promo['used_count']}/{promo['max_uses']})",
        )
    return {
        "valid": True,
        "promo_id": promo["promo_id"],
        "code": promo["code"],
        "discount_pct": promo["discount_pct"],
        "remaining_uses": promo["max_uses"] - promo["used_count"],
    }
