# STAGEPASS — Tashkent Live Event Ticketing & Relational Database Platform

> **TTPU `[SE-26-II] Databases` Course Project — Production-Ready Full-Stack Box Office**  
> Built by **Fayzulla Lutfullaev & Partner** (Turin Polytechnic University in Tashkent)

STAGEPASS is an end-to-end live event ticketing platform built for Tashkent's flagship venues (**Humo Arena**, **Alisher Navoi Opera & Ballet Theatre**, **Milliy Stadium**, **Magic City Amphitheater**, and **Turkiston Palace**). It combines a clean **FastAPI + raw parameterized SQLite3/Oracle APEX** relational database architecture with an interactive **React + TypeScript + WebSocket** box-office frontend.

---

## Key Platform Capabilities

### Consumer Box Office
- **3 Venue-Accurate Interactive Seat Maps** (`2D` & `3D` isometric view): Curved Horseshoe Amphitheater, Opera Proscenium + Royal Side Boxes, and 4-Sided Football Stadium Pitch (978 physical mapped seats).
- **Real-Time Concurrency:** Live WebSocket rooms (`/ws/events/{id}`) with 5-minute atomic `seat_holds` locks synced across devices.
- **Verified Fan-to-Fan P2P Resale Exchange:** Enforced by database trigger `trg_resale_anti_scalper` (max 120% face value) with atomic QR code rotation.
- **Group Split-Bill Checkout:** Reserve adjacent seats with friends, send live inbox invites, and atomically issue passes when everyone pays.
- **1-Click VIP Seat Upgrades, Waitlist FIFO Alerts, Loyalty Tiers (Bronze/Silver/Gold), & Real Scannable ISO-18004 QR Passes.**
- **3 Languages (`EN | UZ | RU`)** and interactive **Tashkent Venues GPS Map**.

### Organizer Studio & Admin Console (`ORGANIZER` / `ADMIN`)
- **12-Month Box-Office Revenue Analytics** powered by a full 1-year Tashkent dataset (Jan–Dec 2026: 58 users, 18 events across `ON_SALE`, `SOLD_OUT`, `COMPLETED`, `CANCELLED`, 1,140+ orders, 2,500+ passes).
- **Live Venue Demand Heatmap & Dynamic Surge Pricing** (`+10%`, `+20%`, `-15%`, 1-click Flash Promos).
- **Real Camera QR Turnstile Scanner** (`jsQR` webcam decoder + audio chimes + duplicate rejection + CSV gate manifest).
- **Admin Users & Roles Console (`ADMIN` only):** Provision new `ADMIN` / `ORGANIZER` / `CUSTOMER` accounts, reassign roles, suspend/reactivate accounts (immediately revoking active tokens), reset passwords, adjust wallets, and pause/resume promo campaigns.
- **Database Inspector & SQL Lab (`ADMIN` only):** 22-table live schema + row preview, 22 SQLite/Oracle APEX queries with `EXPLAIN QUERY PLAN` index analysis, 4 Views, 8 Triggers Sandbox, 3 ACID `SAVEPOINT` Rollback Labs, and OS-enforced Read-Only (`?mode=ro`) SQL Console.

---

## Course Project Rubric Coverage

| Requirement | Minimum | STAGEPASS Implementation |
| --- | :---: | --- |
| Related Tables (3NF) | 6 | **22 normalized tables** (PK/FK, `UNIQUE`, `CHECK`, 1:N, M:N, 10 indexes) |
| Distinct SQL Queries | 20 | **22 queries** (`database/queries.py` — SQLite + Oracle APEX + `EXPLAIN QUERY PLAN`) |
| Views | 2 | **4 views** (`vw_event_catalog`, `vw_organizer_revenue`, `vw_seat_availability`, `vw_customer_public_events`) |
| Triggers | 2 | **8 triggers** (SQLite + Oracle PL/SQL in `database/oracle_apex_full.sql`) |
| Transactions | 2 scenarios | **6 explicit `BEGIN IMMEDIATE` + `SAVEPOINT` / `ROLLBACK` / `COMMIT` flows** |
| User Roles (RBAC) | 2 | **3 roles** (`CUSTOMER`, `ORGANIZER`, `ADMIN`) with PBKDF2-HMAC-SHA256 & strict backend RBAC |

---

## Project Structure

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full Clean Layered Architecture guide (including ASP.NET Core / C# module analogs).

```text
├── backend/
│   ├── main.py              # Slim FastAPI composition root & SPA host
│   ├── core/                # config.py, database.py, security.py, realtime.py
│   ├── schemas/             # Pydantic Request/Response DTOs
│   ├── services/            # ACID transactions (checkout, marketplace, db lab)
│   └── routers/             # Thin domain controllers (auth, catalog, orders, marketplace, studio, admin, database_lab)
├── database/
│   ├── schema.sql           # 22 tables, 4 views, 8 triggers, 10 indexes (SQLite)
│   ├── oracle_apex_full.sql # Complete Oracle 19c / APEX SQL & PL/SQL equivalent
│   ├── queries.py           # 22 distinct SQL queries (SQLite + Oracle APEX)
│   └── seed_data.py         # 1-year realistic Tashkent box-office seeder
├── frontend/                # React 18 + TypeScript + Vite + Tailwind SPA
├── tests/test_api.py        # Comprehensive pytest suite (RBAC, ACID, Triggers, Admin)
├── docs/                    # ER diagram, PDF report, PPTX deck, Defense Playbook
├── Dockerfile               # Multi-stage production container (Node + Python)
├── render.yaml              # Render.com 1-click GitHub Blueprint
└── .github/workflows/ci.yml # GitHub Actions CI (pytest + tsc/vite build)
```

---

## Quick Start (Local)

```bash
# 1. Install backend dependencies & seed 1-year database
pip install -r requirements.txt
python database/seed_data.py

# 2. Build frontend production bundle
cd frontend && npm install && npm run build && cd ..

# 3. Start unified FastAPI + SPA server (binds 0.0.0.0:8000 for local & LAN Wi-Fi)
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000** (API docs: **http://localhost:8000/docs**).

---

## Deploying Online to Render.com (1-Click from GitHub)

1. Push this repository to GitHub.
2. In **Render Dashboard** → click **New +** → **Blueprint** → select your GitHub repository.
3. Render automatically detects `render.yaml` and `Dockerfile`, auto-generates `STAGEPASS_SECRET_KEY`, builds both frontend and backend, and starts the live HTTPS service.
4. *(Optional)* To persist database changes across free-tier container restarts, upgrade to a Starter plan and uncomment the `disk:` block in `render.yaml` (`STAGEPASS_DB_PATH=/var/data/stagepass.db`).

---

## Testing

```bash
pytest tests/test_api.py -v
```
