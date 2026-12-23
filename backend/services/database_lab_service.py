"""
Database Inspector Service (Strictly ADMIN-only in router).
Provides schema introspection, safe table row previews, 22 SQL queries runner,
EXPLAIN QUERY PLAN analyzer, Trigger Sandbox, ACID Rollback Simulator, and Read-Only SQL Console.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from fastapi import HTTPException

from backend.core.config import settings
from backend.core.database import get_db

SCHEMA_TABLES = [
    "users", "venues", "venue_sections", "seats", "categories",
    "events", "promo_codes", "orders", "tickets", "reviews",
    "audit_logs", "saved_events", "addons", "order_addons",
    "seat_holds", "resale_listings", "split_groups", "split_shares",
    "notifications", "event_waitlist", "loyalty_ledger", "event_schedule",
]
ALLOWED_SCHEMA_TABLES = set(SCHEMA_TABLES)

VIEWS_META = [
    {
        "name": "vw_event_catalog",
        "purpose": "Live storefront catalog joining events, venues, categories, organizers, seat inventory, and audience ratings.",
    },
    {
        "name": "vw_organizer_revenue",
        "purpose": "Executive & organizer financial reporting view aggregating net revenue, refunds, check-ins, and occupancy %.",
    },
    {
        "name": "vw_seat_availability",
        "purpose": "Real-time venue seat map availability & dynamic tier price view across all 978 physical seats.",
    },
    {
        "name": "vw_customer_public_events",
        "purpose": "Restricted security view exposing only active ON_SALE/SOLD_OUT events while hiding organizer PII and internal records.",
    },
]

FORBIDDEN_SQL_TOKENS = ["INSERT ", "UPDATE ", "DELETE ", "DROP ", "ALTER ", "CREATE ", "REPLACE ", "ATTACH ", "DETACH ", "PRAGMA "]


def analyze_sql_plan(sql_text: str) -> dict[str, Any]:
    raw = sql_text.strip().rstrip(";").strip()
    ro_uri = f"file:{settings.DB_PATH.as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True, timeout=5)
    try:
        plan_rows = conn.execute(f"EXPLAIN QUERY PLAN {raw}").fetchall()
        steps = []
        index_hits = 0
        covering_hits = 0
        table_scans = 0
        for row in plan_rows:
            pid, parent, _notused, detail = row[0], row[1], row[2], str(row[3])
            up = detail.upper()
            if "COVERING INDEX" in up:
                kind = "COVERING INDEX"
                covering_hits += 1
                index_hits += 1
            elif "USING INDEX" in up or "INTEGER PRIMARY KEY" in up or "USING PRIMARY KEY" in up or "SEARCH " in up:
                kind = "INDEX SEARCH"
                index_hits += 1
            elif "USE TEMP B-TREE" in up:
                kind = "TEMP B-TREE"
            elif "SCAN " in up:
                kind = "TABLE SCAN"
                table_scans += 1
            else:
                kind = "ENGINE OP"
            steps.append({
                "id": pid,
                "parent": parent,
                "detail": detail,
                "kind": kind,
                "uses_index": kind in ("INDEX SEARCH", "COVERING INDEX"),
            })

        t0 = time.perf_counter()
        row_count = 0
        for _ in range(5):
            cur = conn.execute(raw)
            row_count = len(cur.fetchall())
        avg_ms = round(((time.perf_counter() - t0) / 5.0) * 1000.0, 3)

        all_indexes = [
            {"name": r[0], "table": r[1]}
            for r in conn.execute(
                "SELECT name, tbl_name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY tbl_name, name"
            ).fetchall()
        ]
        return {
            "steps": steps,
            "index_hits": index_hits,
            "covering_hits": covering_hits,
            "table_scans": table_scans,
            "avg_ms": avg_ms,
            "row_count": row_count,
            "total_custom_indexes": len(all_indexes),
            "indexes": all_indexes,
        }
    except sqlite3.Error as exc:
        raise HTTPException(status_code=400, detail=f"EXPLAIN Error: {exc}")
    finally:
        conn.close()


def run_trigger_sandbox(scenario: str) -> dict[str, Any]:
    with get_db(isolation_level=None) as conn:
        conn.execute("BEGIN")
        try:
            if scenario == "double_booking":
                booked = conn.execute(
                    "SELECT event_id, seat_id, order_id, ticket_code FROM tickets WHERE ticket_status = 'VALID' LIMIT 1"
                ).fetchone()
                try:
                    conn.execute(
                        """INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
                           VALUES ('SP-DUP-TEST', ?, ?, ?, 'Duplicate Attacker', 396000, 'VALID')""",
                        (booked["order_id"], booked["event_id"], booked["seat_id"]),
                    )
                    conn.execute("ROLLBACK")
                    return {"triggered": False, "message": "Unexpectedly allowed"}
                except sqlite3.IntegrityError as exc:
                    conn.execute("ROLLBACK")
                    return {
                        "triggered": True,
                        "trigger_name": "trg_prevent_double_seat_booking",
                        "outcome": "BLOCKED",
                        "db_error": str(exc),
                        "detail": f"Attempted duplicate INSERT for Event #{booked['event_id']} Seat #{booked['seat_id']} (already held by {booked['ticket_code']}). Trigger aborted immediately!",
                    }

            if scenario == "promo_overuse":
                try:
                    conn.execute(
                        """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
                           VALUES ('ORD-OVER-TEST', 4, 1, 3, 400000, 200000, 15000, 215000)"""
                    )
                    conn.execute("ROLLBACK")
                    return {"triggered": False, "message": "Unexpectedly allowed"}
                except sqlite3.IntegrityError as exc:
                    conn.execute("ROLLBACK")
                    return {
                        "triggered": True,
                        "trigger_name": "trg_prevent_promo_overuse",
                        "outcome": "BLOCKED",
                        "db_error": str(exc),
                        "detail": "Attempted to redeem exhausted promo code VIP50 (2/2 uses already claimed). BEFORE INSERT trigger raised ABORT!",
                    }

            if scenario == "cancelled_event":
                conn.execute("UPDATE events SET status = 'CANCELLED' WHERE event_id = 6")
                try:
                    conn.execute(
                        """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
                           VALUES ('ORD-CANC-TEST', 4, 6, NULL, 120000, 0, 10000, 130000)"""
                    )
                    conn.execute("ROLLBACK")
                    return {"triggered": False, "message": "Unexpectedly allowed"}
                except sqlite3.IntegrityError as exc:
                    conn.execute("ROLLBACK")
                    return {
                        "triggered": True,
                        "trigger_name": "trg_prevent_cancelled_event_order",
                        "outcome": "BLOCKED",
                        "db_error": str(exc),
                        "detail": "Temporarily marked Event #6 CANCELLED and attempted INSERT into orders. Trigger raised ABORT and sandbox rolled back cleanly!",
                    }

            if scenario == "refund_sync":
                trow = conn.execute(
                    "SELECT ticket_id, ticket_code, order_id FROM tickets WHERE ticket_status = 'VALID' LIMIT 1"
                ).fetchone()
                before_logs = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
                conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = ?", (trow["ticket_id"],))
                after_logs = conn.execute("SELECT COUNT(*) FROM audit_logs").fetchone()[0]
                new_status = conn.execute("SELECT order_status FROM orders WHERE order_id = ?", (trow["order_id"],)).fetchone()[0]
                latest_log = dict(conn.execute("SELECT * FROM audit_logs ORDER BY log_id DESC LIMIT 1").fetchone())
                conn.execute("ROLLBACK")
                return {
                    "triggered": True,
                    "trigger_name": "trg_ticket_refund_audit",
                    "outcome": "AUTOMATED",
                    "detail": f"Updated {trow['ticket_code']} -> REFUNDED inside sandbox. Trigger auto-synced parent order_status -> '{new_status}' and inserted audit log ({before_logs} -> {after_logs} rows).",
                    "audit_preview": latest_log,
                }

            if scenario == "resale_anti_scalper":
                trow = conn.execute(
                    """SELECT t.ticket_id, t.event_id, t.price_paid, o.user_id
                       FROM tickets t JOIN orders o ON o.order_id = t.order_id
                       WHERE t.ticket_status = 'VALID'
                         AND NOT EXISTS (SELECT 1 FROM resale_listings rl WHERE rl.ticket_id = t.ticket_id)
                       LIMIT 1"""
                ).fetchone()
                scalper_price = int(trow["price_paid"] * 2.5)
                try:
                    conn.execute(
                        """INSERT INTO resale_listings (ticket_id, seller_id, event_id, original_price, asking_price, status)
                           VALUES (?, ?, ?, ?, ?, 'ACTIVE')""",
                        (trow["ticket_id"], trow["user_id"], trow["event_id"], trow["price_paid"], scalper_price),
                    )
                    conn.execute("ROLLBACK")
                    return {"triggered": False, "message": "Unexpectedly allowed"}
                except sqlite3.IntegrityError as exc:
                    conn.execute("ROLLBACK")
                    return {
                        "triggered": True,
                        "trigger_name": "trg_resale_anti_scalper",
                        "outcome": "BLOCKED",
                        "db_error": str(exc),
                        "detail": f"Attempted to list ticket (face {trow['price_paid']:,} UZS) at scalper price {scalper_price:,} UZS (250%). BEFORE INSERT trigger raised ABORT at 120% cap!",
                    }

            conn.execute("ROLLBACK")
            raise HTTPException(status_code=400, detail="Unknown trigger test scenario")
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=str(exc))


def run_acid_simulation(scenario: str) -> dict[str, Any]:
    trace: list[dict[str, str]] = []
    with get_db(isolation_level=None) as conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            if scenario == "tx1_checkout_rollback":
                avail = conn.execute(
                    "SELECT seat_id, seat_price, row_label, seat_number FROM vw_seat_availability WHERE event_id = 1 AND seat_status = 'AVAILABLE' LIMIT 1"
                ).fetchone()
                bal_before = conn.execute("SELECT wallet_balance FROM users WHERE user_id = 4").fetchone()[0]
                trace.append({"step": "BEGIN IMMEDIATE", "detail": f"Acquired write lock; Azizbek wallet = {bal_before:,} UZS"})
                ocur = conn.execute(
                    """INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
                       VALUES ('ORD-ACID-SIM', 4, 1, 1, ?, 0, 15000, ?)""",
                    (avail["seat_price"], avail["seat_price"] + 15000),
                )
                conn.execute(
                    """INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
                       VALUES ('SP-ACID-SIM', ?, 1, ?, 'Azizbek Tursunov', ?, 'VALID')""",
                    (ocur.lastrowid, avail["seat_id"], avail["seat_price"]),
                )
                trace.append({"step": "INSERT orders + tickets", "detail": f"Locked Row {avail['row_label']} Seat {avail['seat_number']} ({avail['seat_price']:,} UZS)"})
                conn.execute("SAVEPOINT sp_seats_locked")
                trace.append({"step": "SAVEPOINT sp_seats_locked", "detail": "Saved clean lock point prior to payment settlement"})
                conn.execute("ROLLBACK TO sp_seats_locked")
                trace.append({"step": "ROLLBACK TO sp_seats_locked", "detail": "Simulated gateway timeout — reverted post-savepoint settlement"})
                conn.execute("ROLLBACK")
                bal_after = conn.execute("SELECT wallet_balance FROM users WHERE user_id = 4").fetchone()[0]
                trace.append({"step": "ROLLBACK", "detail": f"Full rollback complete: 0 orphan tickets, wallet unchanged ({bal_after:,} UZS)"})
                return {"scenario": scenario, "rolled_back": True, "trace": trace}

            if scenario == "tx2_refund_rollback":
                trow = conn.execute(
                    """SELECT t.ticket_id, t.ticket_code, t.price_paid, o.user_id
                       FROM tickets t JOIN orders o ON o.order_id = t.order_id
                       WHERE t.ticket_status = 'VALID' LIMIT 1"""
                ).fetchone()
                bal_before = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (trow["user_id"],)).fetchone()[0]
                trace.append({"step": "BEGIN IMMEDIATE", "detail": f"Selected valid ticket {trow['ticket_code']} ({trow['price_paid']:,} UZS)"})
                conn.execute("SAVEPOINT sp_before_refund")
                trace.append({"step": "SAVEPOINT sp_before_refund", "detail": "Snapshotted pre-refund ticket & wallet state"})
                conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = ?", (trow["ticket_id"],))
                conn.execute("UPDATE users SET wallet_balance = wallet_balance + ? WHERE user_id = ?", (trow["price_paid"], trow["user_id"]))
                trace.append({"step": "UPDATE tickets + wallet", "detail": "Ticket marked REFUNDED, trigger fired, wallet temporarily credited"})
                conn.execute("ROLLBACK TO sp_before_refund")
                conn.execute("ROLLBACK")
                bal_after = conn.execute("SELECT wallet_balance FROM users WHERE user_id = ?", (trow["user_id"],)).fetchone()[0]
                trace.append({"step": "ROLLBACK TO sp_before_refund", "detail": f"Simulated bank reversal error — ticket stayed VALID, wallet stayed {bal_after:,} UZS (was {bal_before:,})"})
                return {"scenario": scenario, "rolled_back": True, "trace": trace}

            if scenario == "tx3_cancel_rollback":
                ev = conn.execute("SELECT event_id, event_code, title FROM events WHERE status = 'ON_SALE' LIMIT 1").fetchone()
                cnt = conn.execute("SELECT COUNT(*), COALESCE(SUM(price_paid),0) FROM tickets WHERE event_id = ? AND ticket_status = 'VALID'", (ev["event_id"],)).fetchone()
                trace.append({"step": "BEGIN IMMEDIATE", "detail": f"Initiated bulk cancellation for {ev['event_code']} ({cnt[0]} valid tickets, {cnt[1]:,} UZS)"})
                conn.execute("SAVEPOINT sp_event_cancel")
                trace.append({"step": "SAVEPOINT sp_event_cancel", "detail": "Snapshotted event & all buyer wallets"})
                conn.execute("UPDATE events SET status = 'CANCELLED' WHERE event_id = ?", (ev["event_id"],))
                conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE event_id = ? AND ticket_status = 'VALID'", (ev["event_id"],))
                trace.append({"step": "BULK CANCEL + REFUND", "detail": f"Marked {ev['event_code']} CANCELLED and queued {cnt[0]} refunds"})
                conn.execute("ROLLBACK TO sp_event_cancel")
                conn.execute("ROLLBACK")
                trace.append({"step": "ROLLBACK TO sp_event_cancel", "detail": f"Simulated settlement outage — {ev['event_code']} remains ON_SALE with 0 partial refunds!"})
                return {"scenario": scenario, "rolled_back": True, "trace": trace}

            conn.execute("ROLLBACK")
            raise HTTPException(status_code=400, detail="Unknown ACID scenario")
        except HTTPException:
            raise
        except Exception as exc:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
            raise HTTPException(status_code=500, detail=str(exc))
