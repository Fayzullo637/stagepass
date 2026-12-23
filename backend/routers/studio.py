"""
Organizer Studio & Box-Office Operations Controller (RBAC: ADMIN & ORGANIZER).
Includes 12-month analytics, venue heatmaps, dynamic pricing, event CRUD, CSV manifests, and Promo CRUD.
"""

from __future__ import annotations

import socket
import sqlite3
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from backend.core.database import get_db, rows_to_dicts
from backend.core.realtime import event_hub
from backend.core.security import require_roles
from backend.schemas.admin import PromoCreateRequest, PromoUpdateRequest
from backend.schemas.events import CancelEventRequest, DynamicPricingRequest, EventCreateRequest, EventUpdateRequest
from backend.services.checkout_service import execute_atomic_cancel_event
from database.seed_data import round_uzs

router = APIRouter(tags=["Organizer Studio"])


@router.get("/api/studio/overview")
def studio_overview(user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    with get_db() as conn:
        events_rev = conn.execute("SELECT * FROM vw_organizer_revenue ORDER BY net_ticket_revenue DESC").fetchall()
        categories_rev = conn.execute(
            """SELECT c.name AS category,
                      COUNT(CASE WHEN t.ticket_status IN ('VALID','USED') THEN 1 END) AS tickets_sold,
                      COALESCE(SUM(CASE WHEN t.ticket_status IN ('VALID','USED') THEN t.price_paid ELSE 0 END), 0) AS revenue
               FROM categories c
               LEFT JOIN events e ON e.category_id = c.category_id
               LEFT JOIN tickets t ON t.event_id = e.event_id
               GROUP BY c.category_id, c.name
               ORDER BY revenue DESC"""
        ).fetchall()
        tier_rev = conn.execute(
            """SELECT
                      CASE vs.tier_code
                          WHEN 'VIP' THEN 'VIP Floor / Boxes / Tribune'
                          WHEN 'LOWER' THEN 'Lower Bowl / Parterre / East'
                          ELSE 'Balcony / Dress Circle / Goal Stands'
                      END AS tier,
                      vs.tier_code,
                      vs.color_hex,
                      COUNT(t.ticket_id) AS tickets_sold,
                      SUM(t.price_paid) AS revenue
               FROM tickets t
               JOIN seats s ON s.seat_id = t.seat_id
               JOIN venue_sections vs ON vs.section_id = s.section_id
               WHERE t.ticket_status IN ('VALID','USED')
               GROUP BY vs.tier_code, vs.color_hex
               ORDER BY revenue DESC"""
        ).fetchall()
        monthly_rev = conn.execute(
            """SELECT substr(o.created_at, 1, 7) AS month,
                      COUNT(DISTINCT o.order_id) AS orders_count,
                      COALESCE(SUM(CASE WHEN o.order_status != 'CANCELLED' THEN o.total_amount ELSE 0 END), 0) AS revenue
               FROM orders o
               GROUP BY substr(o.created_at, 1, 7)
               ORDER BY month ASC"""
        ).fetchall()
        recent_tickets = conn.execute(
            """SELECT t.ticket_id, t.ticket_code, t.holder_name, t.price_paid, t.ticket_status, t.checked_in_at,
                      e.event_code, e.title AS event_title, vs.section_name, s.row_label, s.seat_number
               FROM tickets t
               JOIN events e ON e.event_id = t.event_id
               JOIN seats s ON s.seat_id = t.seat_id
               JOIN venue_sections vs ON vs.section_id = s.section_id
               ORDER BY CASE t.ticket_status WHEN 'VALID' THEN 0 WHEN 'USED' THEN 1 ELSE 2 END ASC,
                        t.ticket_id DESC LIMIT 25"""
        ).fetchall()
        promos = conn.execute("SELECT * FROM promo_codes ORDER BY promo_id ASC").fetchall()

    rev_list = rows_to_dicts(events_rev)
    total_revenue = sum(r["net_ticket_revenue"] for r in rev_list)
    total_sold = sum(r["active_tickets_sold"] for r in rev_list)
    total_refunded = sum(r["refunded_tickets"] for r in rev_list)
    avg_occ = round(sum(r["occupancy_pct"] or 0 for r in rev_list) / max(len(rev_list), 1), 1)

    return {
        "kpis": {
            "total_revenue": total_revenue,
            "total_tickets_sold": total_sold,
            "total_refunded": total_refunded,
            "avg_occupancy_pct": avg_occ,
            "active_events": sum(1 for r in rev_list if r["status"] in ("ON_SALE", "SOLD_OUT")),
        },
        "events_revenue": rev_list,
        "categories_revenue": rows_to_dicts(categories_rev),
        "tier_revenue": rows_to_dicts(tier_rev),
        "monthly_revenue": rows_to_dicts(monthly_rev),
        "recent_tickets": rows_to_dicts(recent_tickets),
        "promos": rows_to_dicts(promos),
    }


@router.get("/api/studio/events/{event_id}/heatmap")
def get_event_heatmap(event_id: int, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    with get_db() as conn:
        ev = conn.execute(
            """SELECT e.event_id, e.event_code, e.title, e.base_price, e.status,
                      v.name AS venue_name, v.venue_type
               FROM events e JOIN venues v ON v.venue_id = e.venue_id
               WHERE e.event_id = ?""",
            (event_id,),
        ).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Event not found")

        seats = conn.execute(
            """SELECT sa.seat_id, sa.section_id, sa.section_name, sa.tier_code, sa.color_hex,
                      sa.row_label, sa.seat_number, sa.x_pos, sa.y_pos, sa.seat_price, sa.seat_status
               FROM vw_seat_availability sa
               WHERE sa.event_id = ?
               ORDER BY sa.display_order ASC, sa.row_label ASC, sa.seat_number ASC""",
            (event_id,),
        ).fetchall()

        sections_raw = conn.execute(
            """SELECT vs.section_name, vs.tier_code, vs.price_multiplier, vs.color_hex,
                      COUNT(sa.seat_id) AS total_seats,
                      SUM(CASE WHEN sa.seat_status = 'SOLD' THEN 1 ELSE 0 END) AS sold_seats,
                      SUM(CASE WHEN sa.seat_status = 'SOLD' THEN sa.seat_price ELSE 0 END) AS est_revenue
               FROM venue_sections vs
               JOIN vw_seat_availability sa ON sa.section_id = vs.section_id AND sa.event_id = ?
               GROUP BY vs.section_id, vs.section_name, vs.tier_code, vs.price_multiplier, vs.color_hex
               ORDER BY vs.display_order ASC""",
            (event_id,),
        ).fetchall()

    seat_list = rows_to_dicts(seats)
    row_totals: dict[tuple[str, str], list[int]] = {}
    for s in seat_list:
        k = (s["section_name"], s["row_label"])
        pair = row_totals.setdefault(k, [0, 0])
        pair[0] += 1
        if s["seat_status"] == "SOLD":
            pair[1] += 1

    for s in seat_list:
        tot, sld = row_totals[(s["section_name"], s["row_label"])]
        s["row_heat"] = round(sld / max(tot, 1), 2)

    total_all = len(seat_list)
    sold_all = sum(1 for s in seat_list if s["seat_status"] == "SOLD")
    occ_pct = round(100.0 * sold_all / max(total_all, 1), 1)

    if occ_pct >= 80:
        recommendation = {"action": "SURGE_20", "suggested_pct": 20, "label": "High demand (80%+) — recommend +20% surge pricing"}
    elif occ_pct >= 60:
        recommendation = {"action": "SURGE_10", "suggested_pct": 10, "label": "Strong momentum (60%+) — recommend +10% price lift"}
    else:
        recommendation = {"action": "FLASH_PROMO", "suggested_pct": -15, "label": "Early sales phase — consider -15% flash drop or promo"}

    sections = []
    for sec in sections_raw:
        d = dict(sec)
        d["occupancy_pct"] = round(100.0 * d["sold_seats"] / max(d["total_seats"], 1), 1)
        sections.append(d)

    return {
        "event": dict(ev),
        "total_seats": total_all,
        "sold_seats": sold_all,
        "occupancy_pct": occ_pct,
        "recommendation": recommendation,
        "sections": sections,
        "seats": seat_list,
    }


@router.post("/api/studio/events/{event_id}/pricing")
def apply_dynamic_pricing(
    event_id: int,
    body: DynamicPricingRequest,
    user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER")),
):
    with get_db(isolation_level=None) as conn:
        try:
            conn.execute("BEGIN IMMEDIATE")
            ev = conn.execute("SELECT event_id, event_code, title, base_price FROM events WHERE event_id = ?", (event_id,)).fetchone()
            if not ev:
                conn.execute("ROLLBACK")
                raise HTTPException(status_code=404, detail="Event not found")

            old_price = ev["base_price"]
            new_price = old_price
            created_promo = None

            if body.new_base_price is not None:
                new_price = round_uzs(body.new_base_price)
            elif body.pct_change is not None:
                new_price = max(30000, round_uzs(old_price * (1 + body.pct_change / 100.0)))

            if new_price != old_price:
                conn.execute("UPDATE events SET base_price = ? WHERE event_id = ?", (new_price, event_id))
                conn.execute(
                    """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                       VALUES ('events', ?, 'DYNAMIC_PRICING', ?, ?)""",
                    (event_id, user["user_id"], f"Dynamic pricing on {ev['event_code']}: {old_price:,} -> {new_price:,} UZS"),
                )

            if body.flash_promo_code:
                code = body.flash_promo_code.strip().upper()
                conn.execute(
                    """INSERT INTO promo_codes (code, discount_pct, max_uses, used_count, expires_at, is_active)
                       VALUES (?, ?, ?, 0, '2027-06-01', 1)
                       ON CONFLICT(code) DO UPDATE SET discount_pct = excluded.discount_pct, max_uses = excluded.max_uses, is_active = 1""",
                    (code, body.flash_discount_pct, body.flash_max_uses),
                )
                created_promo = {"code": code, "discount_pct": body.flash_discount_pct, "max_uses": body.flash_max_uses}
                conn.execute(
                    """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                       VALUES ('promo_codes', ?, 'FLASH_PROMO_LAUNCHED', ?, ?)""",
                    (event_id, user["user_id"], f"Launched Flash Promo {code} (-{body.flash_discount_pct}%) for {ev['event_code']}"),
                )

            conn.execute("COMMIT")
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=400, detail=str(exc))

    event_hub.broadcast(event_id, {"type": "seats_updated", "event_id": event_id, "reason": "dynamic_pricing"})
    return {
        "event_id": event_id,
        "old_base_price": old_price,
        "new_base_price": new_price,
        "flash_promo": created_promo,
    }


@router.post("/api/events")
def create_event(body: EventCreateRequest, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    code = f"EVT-{uuid.uuid4().hex[:4].upper()}"
    with get_db() as conn:
        try:
            cur = conn.execute(
                """INSERT INTO events (
                       event_code, title, artist, description, venue_id, category_id, organizer_id,
                       event_date, doors_open, base_price, service_fee, poster_url, is_featured, status
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ON_SALE')""",
                (
                    code, body.title.strip(), body.artist.strip(), body.description.strip(),
                    body.venue_id, body.category_id, user["user_id"],
                    body.event_date, body.doors_open, body.base_price, body.service_fee,
                    body.poster_url, body.is_featured,
                ),
            )
            eid = cur.lastrowid
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('events', ?, 'EVENT_CREATED', ?, ?)""",
                (eid, user["user_id"], f"Published new event {code}: {body.title.strip()}"),
            )
            conn.commit()
            created = conn.execute("SELECT * FROM vw_event_catalog WHERE event_id = ?", (eid,)).fetchone()
            return dict(created)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=400, detail=f"Constraint error: {exc}")


@router.put("/api/events/{event_id}")
def update_event(event_id: int, body: EventUpdateRequest, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    fields = []
    values: list[Any] = []
    for col in ("title", "artist", "description", "event_date", "base_price", "status", "is_featured"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            values.append(val.strip() if isinstance(val, str) else val)
    if not fields:
        raise HTTPException(status_code=400, detail="No fields supplied for update")
    values.append(event_id)
    with get_db() as conn:
        cur = conn.execute(f"UPDATE events SET {', '.join(fields)} WHERE event_id = ?", values)
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Event not found")
        conn.execute(
            """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
               VALUES ('events', ?, 'EVENT_UPDATED', ?, ?)""",
            (event_id, user["user_id"], f"Updated event #{event_id} ({', '.join(f.split(' =')[0] for f in fields)})"),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM vw_event_catalog WHERE event_id = ?", (event_id,)).fetchone()
    return dict(updated)


@router.delete("/api/events/{event_id}")
def delete_event(event_id: int, user: dict[str, Any] = Depends(require_roles("ADMIN"))):
    with get_db() as conn:
        try:
            cur = conn.execute("DELETE FROM events WHERE event_id = ?", (event_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Event not found")
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('events', ?, 'EVENT_DELETED', ?, ?)""",
                (event_id, user["user_id"], f"Deleted event #{event_id}"),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(
                status_code=409,
                detail="FOREIGN KEY PROTECTED: Cannot hard-delete an event that already has historical orders/tickets. Use 'Cancel & Bulk Refund' instead.",
            )
    return {"deleted": event_id}


@router.post("/api/events/{event_id}/cancel-refund")
def atomic_cancel_event(
    event_id: int,
    body: CancelEventRequest = CancelEventRequest(),
    user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER")),
):
    return execute_atomic_cancel_event(event_id, body, user)


@router.get("/api/events/{event_id}/manifest.csv")
def export_event_manifest_csv(event_id: int, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    with get_db() as conn:
        ev = conn.execute("SELECT event_code, title FROM events WHERE event_id = ?", (event_id,)).fetchone()
        if not ev:
            raise HTTPException(status_code=404, detail="Event not found")
        rows = conn.execute(
            """SELECT t.ticket_code, o.order_code, t.holder_name, u.email, vs.section_name, s.row_label, s.seat_number, t.price_paid, t.ticket_status
               FROM tickets t
               JOIN orders o ON o.order_id = t.order_id
               JOIN users u ON u.user_id = o.user_id
               JOIN seats s ON s.seat_id = t.seat_id
               JOIN venue_sections vs ON vs.section_id = s.section_id
               WHERE t.event_id = ?
               ORDER BY vs.display_order, s.row_label, s.seat_number""",
            (event_id,),
        ).fetchall()
    lines = ["ticket_code,order_code,holder_name,email,section,row,seat,price_paid_uzs,status"]
    for r in rows:
        vals = [str(r[k]).replace(",", " ") for k in r.keys()]
        lines.append(",".join(vals))
    return PlainTextResponse(
        "\n".join(lines),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{ev["event_code"]}_manifest.csv"'},
    )


@router.post("/api/promos")
def create_promo(body: PromoCreateRequest, user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    code = body.code.strip().upper()
    with get_db() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO promo_codes (code, discount_pct, max_uses, used_count, expires_at, is_active) VALUES (?, ?, ?, 0, ?, 1)",
                (code, body.discount_pct, body.max_uses, body.expires_at),
            )
            pid = cur.lastrowid
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('promo_codes', ?, 'PROMO_CREATED', ?, ?)""",
                (pid, user["user_id"], f"Created promo '{code}' (-{body.discount_pct}%, limit {body.max_uses}, expires {body.expires_at})"),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM promo_codes WHERE promo_id = ?", (pid,)).fetchone()
            return dict(row)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"Promo code constraint error: {exc}")


@router.patch("/api/promos/{promo_id}")
def update_promo(
    promo_id: int,
    body: PromoUpdateRequest,
    user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER")),
):
    fields = []
    values: list[Any] = []
    for col in ("discount_pct", "max_uses", "expires_at", "is_active"):
        val = getattr(body, col)
        if val is not None:
            fields.append(f"{col} = ?")
            values.append(val.strip() if isinstance(val, str) else val)
    if not fields:
        raise HTTPException(status_code=400, detail="No promo fields provided for update")
    values.append(promo_id)
    with get_db() as conn:
        try:
            cur = conn.execute(f"UPDATE promo_codes SET {', '.join(fields)} WHERE promo_id = ?", values)
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Promo not found")
            row = conn.execute("SELECT * FROM promo_codes WHERE promo_id = ?", (promo_id,)).fetchone()
            conn.execute(
                """INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
                   VALUES ('promo_codes', ?, 'PROMO_UPDATED', ?, ?)""",
                (promo_id, user["user_id"], f"Updated promo '{row['code']}' (active={row['is_active']}, max_uses={row['max_uses']}, expires={row['expires_at']})"),
            )
            conn.commit()
            return dict(row)
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail=f"Promo constraint violated: {exc}")


@router.delete("/api/promos/{promo_id}")
def delete_promo(promo_id: int, user: dict[str, Any] = Depends(require_roles("ADMIN"))):
    with get_db() as conn:
        try:
            cur = conn.execute("DELETE FROM promo_codes WHERE promo_id = ?", (promo_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Promo not found")
            conn.commit()
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Cannot delete promo code already referenced by customer orders (FK integrity).")
    return {"deleted": promo_id}


@router.get("/api/network/info")
def get_network_info(user: dict[str, Any] = Depends(require_roles("ADMIN", "ORGANIZER"))):
    """Returns local Wi-Fi LAN IPv4 URL so mobile devices on the same network can join live."""
    lan_ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.5)
        s.connect(("8.8.8.8", 80))
        lan_ip = s.getsockname()[0]
        s.close()
    except Exception:
        try:
            lan_ip = socket.gethostbyname(socket.gethostname())
        except Exception:
            lan_ip = "127.0.0.1"
    return {
        "lan_ip": lan_ip,
        "port": 8000,
        "lan_url": f"http://{lan_ip}:8000",
        "event1_url": f"http://{lan_ip}:8000/#/event/1",
    }
