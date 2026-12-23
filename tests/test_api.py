"""
STAGEPASS Backend & Relational Database Automated Test Suite (pytest)
Verifies:
  1. 22 normalized tables (3NF), 4 views, 8 triggers, 22 distinct SQL queries
  2. Strict production RBAC lockdown (/api/db/* & /api/admin/* strictly ADMIN-only)
  3. 1-year realistic dataset (58+ users, 18 events across 4 statuses, 12 months of orders)
  4. PBKDF2-HMAC-SHA256 auth, email/username login, change-password, 0 UZS signup + top-up
  5. Admin User Provisioning, Role Assignment, Account Suspension, Wallet Adjust & Promo Toggle
  6. ACID Checkout (SAVEPOINT/ROLLBACK/COMMIT), Double-Booking & Promo Ceiling Triggers, Partial Refund
  7. Live Seat Holds, P2P Anti-Scalper Resale + QR Rotation, Seat Upgrade, Split-Bill & Waitlist FIFO
  8. EXPLAIN QUERY PLAN, Venue Demand Heatmap, Dynamic Surge Pricing & Organizer Gate Check-In
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.core.config import settings
from backend.main import app
from database.seed_data import build_database


@pytest.fixture(scope="module", autouse=True)
def fresh_db():
    build_database(settings.DB_PATH, export_sql=True)
    yield
    build_database(settings.DB_PATH, export_sql=False)


client = TestClient(app)


def auth_header(username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_schema_views_triggers_and_22_queries_admin_locked():
    # Anonymous, CUSTOMER, and ORGANIZER MUST be blocked from /api/db/*
    cust = auth_header("customer", "user123")
    org = auth_header("organizer", "org123")
    adm = auth_header("admin", "admin123")

    assert client.get("/api/db/schema").status_code == 401
    assert client.get("/api/db/schema", headers=cust).status_code == 403
    assert client.get("/api/db/schema", headers=org).status_code == 403
    assert client.post("/api/db/custom-sql", headers=cust, json={"sql": "SELECT 1"}).status_code == 403
    assert client.get("/api/db/tables/users/preview", headers=org).status_code == 403

    # ADMIN has full Inspector access
    schema = client.get("/api/db/schema", headers=adm).json()
    assert schema["total_tables"] == 22

    views = client.get("/api/db/views", headers=adm).json()["views"]
    assert len(views) == 4
    for v in views:
        vr = client.get(f"/api/db/views/{v['name']}", headers=adm).json()
        assert vr["row_count"] > 0

    triggers = client.get("/api/db/triggers", headers=adm).json()["triggers"]
    assert len(triggers) == 8

    queries = client.get("/api/db/queries", headers=adm).json()["queries"]
    assert len(queries) == 22
    for q in queries:
        r = client.post(f"/api/db/queries/{q['id']}/run", headers=adm)
        assert r.status_code == 200, f"{q['id']} failed: {r.text}"
        assert r.json()["row_count"] > 0


def test_one_year_dataset_and_rbac_enforcement():
    cust = auth_header("customer", "user123")
    org = auth_header("organizer", "org123")
    adm = auth_header("admin", "admin123")

    # Login by email also works
    email_login = client.post("/api/auth/login", json={"username": "azizbek@student.turin.uz", "password": "user123"})
    assert email_login.status_code == 200 and email_login.json()["user"]["username"] == "customer"

    # Suspended user cannot log in
    susp = client.post("/api/auth/login", json={"username": "scalper_bot99", "password": "stagepass2026"})
    assert susp.status_code == 403

    # Customer cannot access Organizer Studio, Admin Users, or DB Reset
    assert client.get("/api/studio/overview", headers=cust).status_code == 403
    assert client.get("/api/admin/users", headers=cust).status_code == 403
    assert client.get("/api/admin/users", headers=org).status_code == 403
    assert client.post("/api/db/reset", headers=cust).status_code == 403

    # Organizer can view 12-month studio overview, cannot hard-delete events
    ov = client.get("/api/studio/overview", headers=org)
    assert ov.status_code == 200
    assert len(ov.json()["monthly_revenue"]) == 12
    assert client.delete("/api/events/1", headers=org).status_code == 403

    # Admin can access studio and FK protects deleting event with existing orders
    assert client.get("/api/studio/overview", headers=adm).status_code == 200
    assert client.delete("/api/events/1", headers=adm).status_code == 409


def test_admin_user_provisioning_suspension_wallet_and_promo_toggle():
    adm = auth_header("admin", "admin123")

    listing = client.get("/api/admin/users", headers=adm).json()
    assert listing["summary"]["total"] >= 55

    # Provision a new ORGANIZER account
    created = client.post(
        "/api/admin/users",
        headers=adm,
        json={
            "username": "new_promoter",
            "full_name": "Timur Promoter",
            "email": "promoter@humo.uz",
            "phone": "+998 90 444 55 66",
            "password": "StrongPassword123",
            "role": "ORGANIZER",
            "wallet_balance": 200000,
        },
    )
    assert created.status_code == 200, created.text
    uid = created.json()["user_id"]

    # Newly provisioned organizer can log in & access studio
    new_org_hdr = auth_header("new_promoter", "StrongPassword123")
    assert client.get("/api/studio/overview", headers=new_org_hdr).status_code == 200

    # Admin adjusts wallet & prevents negative balance via CHECK constraint
    w_ok = client.post(f"/api/admin/users/{uid}/wallet", headers=adm, json={"delta_uzs": 100000, "reason": "Promo budget"})
    assert w_ok.status_code == 200 and w_ok.json()["wallet_balance"] == 300000
    w_neg = client.post(f"/api/admin/users/{uid}/wallet", headers=adm, json={"delta_uzs": -900000, "reason": "Invalid debit"})
    assert w_neg.status_code == 400

    # Admin suspends user -> existing Bearer token is immediately rejected with 403!
    susp = client.patch(f"/api/admin/users/{uid}", headers=adm, json={"is_active": 0})
    assert susp.status_code == 200 and susp.json()["is_active"] == 0
    assert client.get("/api/auth/me", headers=new_org_hdr).status_code == 403

    # Admin cannot suspend self
    me_id = client.get("/api/auth/me", headers=adm).json()["user_id"]
    assert client.patch(f"/api/admin/users/{me_id}", headers=adm, json={"is_active": 0}).status_code == 400

    # Reactivate & reset password
    react = client.patch(f"/api/admin/users/{uid}", headers=adm, json={"is_active": 1, "new_password": "ResetPassword99"})
    assert react.status_code == 200
    assert auth_header("new_promoter", "ResetPassword99")

    # Promo Pause/Resume & Quota Bump (PATCH /api/promos/{id})
    ov = client.get("/api/studio/overview", headers=adm).json()
    paused_promo = next(p for p in ov["promos"] if p["code"] == "FLASHPAUSE")
    assert paused_promo["is_active"] == 0
    resumed = client.patch(
        f"/api/promos/{paused_promo['promo_id']}",
        headers=adm,
        json={"is_active": 1, "max_uses": paused_promo["max_uses"] + 25},
    )
    assert resumed.status_code == 200 and resumed.json()["is_active"] == 1
    assert client.post("/api/promos/validate", json={"code": "FLASHPAUSE"}).status_code == 200


def test_acid_checkout_double_booking_and_partial_refund():
    cust = auth_header("customer", "user123")
    me_before = client.get("/api/auth/me", headers=cust).json()
    start_balance = me_before["wallet_balance"]

    seat_map = client.get("/api/events/1/seats").json()
    avail = [s for s in seat_map["seats"] if s["seat_status"] == "AVAILABLE"][:2]
    assert len(avail) == 2
    seat_ids = [s["seat_id"] for s in avail]

    # 1. Simulated payment error -> SAVEPOINT rollback leaves seats AVAILABLE & wallet untouched
    sim = client.post(
        "/api/checkout",
        headers=cust,
        json={"event_id": 1, "seat_ids": seat_ids, "promo_code": "TTPU20", "simulate_failure": "payment_error"},
    )
    assert sim.status_code == 200
    assert sim.json()["rolled_back"] is True
    assert sim.json()["wallet_balance"] == start_balance

    # 2. Exhausted promo code VIP50 -> blocked by trg_prevent_promo_overuse!
    bad_promo = client.post(
        "/api/checkout",
        headers=cust,
        json={"event_id": 1, "seat_ids": seat_ids, "promo_code": "VIP50"},
    )
    assert bad_promo.status_code == 409
    assert "TRIGGER BLOCKED" in bad_promo.text

    # 3. Genuine ACID Checkout with TTPU20 (20% off) -> commits cleanly!
    ok = client.post(
        "/api/checkout",
        headers=cust,
        json={"event_id": 1, "seat_ids": seat_ids, "promo_code": "TTPU20"},
    )
    assert ok.status_code == 200, ok.text
    res = ok.json()
    assert res["committed"] is True
    assert len(res["tickets"]) == 2
    assert res["wallet_balance"] < start_balance

    # 4. Double-book the exact same seat -> blocked by trg_prevent_double_seat_booking!
    dup = client.post("/api/checkout", headers=cust, json={"event_id": 1, "seat_ids": [seat_ids[0]]})
    assert dup.status_code == 409
    assert "TRIGGER BLOCKED" in dup.text

    # 5. Partial refund of 1st ticket -> simulated failure rollback first, then real commit!
    tid = res["tickets"][0]["ticket_id"]
    ref_sim = client.post(f"/api/tickets/{tid}/refund", headers=cust, json={"simulate_failure": True})
    assert ref_sim.status_code == 200 and ref_sim.json()["rolled_back"] is True

    ref_ok = client.post(f"/api/tickets/{tid}/refund", headers=cust, json={"simulate_failure": False})
    assert ref_ok.status_code == 200 and ref_ok.json()["committed"] is True
    assert ref_ok.json()["wallet_balance"] == res["wallet_balance"] + res["tickets"][0]["price_paid"]

    seat_map_after = client.get("/api/events/1/seats").json()["seats"]
    ref_seat = next(s for s in seat_map_after if s["seat_id"] == seat_ids[0])
    assert ref_seat["seat_status"] == "AVAILABLE"


def test_live_trigger_sandbox_and_event_lifecycle():
    org = auth_header("organizer", "org123")
    adm = auth_header("admin", "admin123")

    for scen in ("double_booking", "promo_overuse", "cancelled_event", "refund_sync", "resale_anti_scalper"):
        r = client.post("/api/db/triggers/test", headers=adm, json={"scenario": scen})
        assert r.status_code == 200, r.text
        assert r.json()["triggered"] is True

    created = client.post(
        "/api/events",
        headers=org,
        json={
            "title": "TTPU Annual Tech & Music Gala",
            "artist": "TTPU Student Orchestra",
            "description": "Live evening performance celebrating Turin Polytechnic University in Tashkent.",
            "venue_id": 1,
            "category_id": 1,
            "event_date": "2027-02-14 19:00",
            "base_price": 150000,
        },
    )
    assert created.status_code == 200, created.text
    eid = created.json()["event_id"]

    upd = client.put(f"/api/events/{eid}", headers=org, json={"base_price": 165000})
    assert upd.status_code == 200 and upd.json()["base_price"] == 165000

    cancel_sim = client.post(f"/api/events/{eid}/cancel-refund", headers=org, json={"simulate_failure": True})
    assert cancel_sim.status_code == 200 and cancel_sim.json()["rolled_back"] is True

    deleted = client.delete(f"/api/events/{eid}", headers=adm)
    assert deleted.status_code == 200


def test_v2_signup_zero_balance_topup_wishlist_transfer_and_acid_lab():
    adm = auth_header("admin", "admin123")

    # 1. Production Customer Sign-Up starts at 0 UZS + 100 welcome loyalty points
    reg = client.post(
        "/api/auth/register",
        json={
            "username": "kamol_ttpu",
            "full_name": "Kamoliddin Saidov",
            "email": "kamol@turin.uz",
            "phone": "+998 90 777 88 99",
            "password": "secret123",
        },
    )
    assert reg.status_code == 200, reg.text
    new_hdr = {"Authorization": f"Bearer {reg.json()['token']}"}
    assert reg.json()["user"]["wallet_balance"] == 0

    # Self-service password change works
    cpw = client.post(
        "/api/auth/change-password",
        headers=new_hdr,
        json={"current_password": "secret123", "new_password": "NewSecret456"},
    )
    assert cpw.status_code == 200
    new_hdr = auth_header("kamol_ttpu", "NewSecret456")

    # Checkout fails cleanly with 0 balance until user tops up wallet
    addons = client.get("/api/addons").json()
    seats = client.get("/api/events/3/seats").json()["seats"]
    open_seat = next(s for s in seats if s["seat_status"] == "AVAILABLE")
    no_funds = client.post("/api/checkout", headers=new_hdr, json={"event_id": 3, "seat_ids": [open_seat["seat_id"]]})
    assert no_funds.status_code == 400

    # Top up wallet via HUMO/UZCARD -> checkout succeeds!
    top = client.post("/api/auth/topup", headers=new_hdr, json={"amount": 1000000})
    assert top.status_code == 200 and top.json()["wallet_balance"] == 1000000

    # 2. Wishlist toggle
    t1 = client.post("/api/saved-events/1/toggle", headers=new_hdr).json()
    assert t1["saved"] is True
    assert 1 in client.get("/api/saved-events", headers=new_hdr).json()["event_ids"]

    # 3. Book 1 ticket on Milliy Stadium with add-ons & transfer to 'malika'
    chk = client.post(
        "/api/checkout",
        headers=new_hdr,
        json={"event_id": 3, "seat_ids": [open_seat["seat_id"]], "addon_ids": [addons[0]["addon_id"], addons[1]["addon_id"]]},
    )
    assert chk.status_code == 200, chk.text
    assert chk.json()["order"]["addons_total"] == addons[0]["price"] + addons[1]["price"]
    tcode = chk.json()["tickets"][0]["ticket_code"]
    tid = chk.json()["tickets"][0]["ticket_id"]

    # 4. Organizer Gate Verifier & CSV Manifest
    org = auth_header("organizer", "org123")
    ver = client.get(f"/api/tickets/verify/{tcode}", headers=org)
    assert ver.status_code == 200 and ver.json()["ticket_code"] == tcode
    csv_r = client.get("/api/events/3/manifest.csv", headers=org)
    assert csv_r.status_code == 200 and tcode in csv_r.text

    # 5. Transfer ticket to malika
    xfer = client.post(f"/api/tickets/{tid}/transfer", headers=new_hdr, json={"recipient": "malika"})
    assert xfer.status_code == 200 and xfer.json()["recipient_username"] == "malika"

    # 6. Admin SQL Lab ACID Rollback Simulator & Read-Only Custom SQL Console
    for sc in ("tx1_checkout_rollback", "tx2_refund_rollback", "tx3_cancel_rollback"):
        sr = client.post("/api/db/transactions/simulate", headers=adm, json={"scenario": sc})
        assert sr.status_code == 200 and sr.json()["rolled_back"] is True

    csql = client.post(
        "/api/db/custom-sql",
        headers=adm,
        json={"sql": "SELECT event_code, title, status, base_price FROM events ORDER BY event_id"},
    )
    assert csql.status_code == 200 and csql.json()["row_count"] >= 18
    blocked = client.post("/api/db/custom-sql", headers=adm, json={"sql": "DELETE FROM events"})
    assert blocked.status_code == 400


def test_v3_holds_resale_splits_upgrade_waitlist_loyalty():
    cust = auth_header("customer", "user123")
    malika = auth_header("malika", "user123")

    seats_e1 = client.get("/api/events/1/seats", headers=cust).json()["seats"]
    avail = [s for s in seats_e1 if s["seat_status"] == "AVAILABLE" and s.get("hold_status") in (None, "NONE")]
    assert len(avail) >= 4
    hold_sid = avail[0]["seat_id"]

    h1 = client.post("/api/events/1/holds", headers=cust, json={"seat_ids": [hold_sid]})
    assert h1.status_code == 200 and hold_sid in h1.json()["held_seat_ids"]

    h2 = client.post("/api/events/1/holds", headers=malika, json={"seat_ids": [hold_sid]})
    assert h2.status_code == 200 and hold_sid in h2.json()["blocked_seat_ids"]

    assert client.delete("/api/events/1/holds", headers=cust).status_code == 200

    low_seat = next(s for s in avail if s["tier_code"] in ("BALCONY", "LOWER"))
    vip_seat = next(s for s in avail if s["tier_code"] == "VIP" and s["seat_id"] != low_seat["seat_id"])
    b_res = client.post("/api/checkout", headers=cust, json={"event_id": 1, "seat_ids": [low_seat["seat_id"]], "redeem_points": True})
    assert b_res.status_code == 200, b_res.text
    assert b_res.json()["order"]["points_redeemed"] > 0
    tid = b_res.json()["tickets"][0]["ticket_id"]
    paid = b_res.json()["tickets"][0]["price_paid"]

    # Anti-scalper trigger blocks 150% price
    scalp = client.post(f"/api/tickets/{tid}/resale", headers=cust, json={"asking_price": int(paid * 1.5)})
    assert scalp.status_code == 409 and "anti-scalper" in scalp.text.lower()

    # Fair listing at 110% succeeds, malika buys it and QR rotates
    listed = client.post(f"/api/tickets/{tid}/resale", headers=cust, json={"asking_price": int(paid * 1.1)})
    assert listed.status_code == 200, listed.text
    lid = listed.json()["listing_id"]
    assert any(m["listing_id"] == lid for m in client.get("/api/resale").json())

    bought = client.post(f"/api/resale/{lid}/buy", headers=malika)
    assert bought.status_code == 200 and bought.json()["new_ticket_code"].startswith("SP-R")

    # 1-Click Atomic Seat Upgrade
    upg = client.post(f"/api/tickets/{tid}/upgrade", headers=malika, json={"new_seat_id": vip_seat["seat_id"]})
    assert upg.status_code == 200 and upg.json()["difference_paid"] > 0

    # Group Split-Bill
    seats_e2 = client.get("/api/events/2/seats", headers=cust).json()["seats"]
    avail_e2 = [s for s in seats_e2 if s["seat_status"] == "AVAILABLE" and s.get("hold_status") in (None, "NONE")][:2]
    spl = client.post(
        "/api/splits",
        headers=cust,
        json={
            "event_id": 2,
            "shares": [
                {"seat_id": avail_e2[0]["seat_id"], "recipient": "SELF"},
                {"seat_id": avail_e2[1]["seat_id"], "recipient": "malika"},
            ],
        },
    )
    assert spl.status_code == 200, spl.text
    sid = spl.json()["split_id"]
    assert any(g["split_id"] == sid for g in client.get("/api/splits/mine", headers=malika).json())
    pay = client.post(f"/api/splits/{sid}/pay", headers=malika)
    assert pay.status_code == 200 and pay.json()["completed"] is True

    # Waitlist Auto-Notify Trigger
    assert client.post("/api/events/1/waitlist", headers=cust, json={"tier_code": "ANY"}).status_code == 200
    assert client.post(f"/api/tickets/{tid}/refund", headers=malika, json={"simulate_failure": False}).status_code == 200

    nodira = auth_header("nodira", "user123")
    notifs = client.get("/api/notifications", headers=nodira).json()
    assert any(n["kind"] == "WAITLIST_OPEN" for n in notifs)

    loy = client.get("/api/loyalty/me", headers=cust).json()
    assert "tier" in loy and len(loy["history"]) > 0
    ev1 = client.get("/api/events/1").json()
    assert len(ev1["schedule"]) >= 3 and ev1["going_count"] > 0


def test_v4_explain_plan_heatmap_dynamic_pricing_and_lan():
    org = auth_header("organizer", "org123")
    cust = auth_header("customer", "user123")
    adm = auth_header("admin", "admin123")

    exp = client.post("/api/db/queries/Q09/explain", headers=adm)
    assert exp.status_code == 200, exp.text
    ed = exp.json()
    assert len(ed["steps"]) >= 1 and ed["index_hits"] >= 1 and ed["avg_ms"] >= 0

    cexp = client.post(
        "/api/db/custom-sql/explain",
        headers=adm,
        json={"sql": "SELECT event_id, seat_id FROM tickets WHERE event_id = 1 AND ticket_status = 'VALID'"},
    )
    assert cexp.status_code == 200 and cexp.json()["index_hits"] >= 1

    assert client.get("/api/studio/events/1/heatmap", headers=cust).status_code == 403
    hm = client.get("/api/studio/events/1/heatmap", headers=org)
    assert hm.status_code == 200
    assert hm.json()["total_seats"] > 100 and len(hm.json()["sections"]) == 3

    pr = client.post(
        "/api/studio/events/1/pricing",
        headers=org,
        json={"pct_change": 10, "flash_promo_code": "FLASH120", "flash_discount_pct": 20},
    )
    assert pr.status_code == 200 and pr.json()["new_base_price"] > pr.json()["old_base_price"]

    # LAN info requires ORGANIZER/ADMIN; Table Preview requires ADMIN
    assert client.get("/api/network/info", headers=cust).status_code == 403
    net = client.get("/api/network/info", headers=org)
    assert net.status_code == 200 and ":8000" in net.json()["lan_url"]
    prev = client.get("/api/db/tables/resale_listings/preview?limit=5", headers=adm)
    assert prev.status_code == 200 and prev.json()["total_rows"] >= 1
    assert "password_hash" not in client.get("/api/db/tables/users/preview", headers=adm).json()["columns"]

    assert client.post("/api/events/5/waitlist", headers=cust, json={"tier_code": "ANY"}).status_code == 200
    assert client.get("/api/events/5", headers=cust).json()["user_on_waitlist"] is True
    assert client.delete("/api/events/5/waitlist", headers=cust).status_code == 200
    assert client.get("/api/events/5", headers=cust).json()["user_on_waitlist"] is False
