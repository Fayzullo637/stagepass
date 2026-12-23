<div align="center">

<img src="docs/github_banner.svg" alt="STAGEPASS — Tashkent Live Event Ticketing & Relational Database Platform" width="100%" />

<br/>

[![CI](https://github.com/Fayzullo637/stagepass/actions/workflows/ci.yml/badge.svg)](https://github.com/Fayzullo637/stagepass/actions/workflows/ci.yml)
[![Keep Render Awake](https://github.com/Fayzullo637/stagepass/actions/workflows/keep-alive.yml/badge.svg)](https://github.com/Fayzullo637/stagepass/actions/workflows/keep-alive.yml)
[![Live on Render](https://img.shields.io/badge/Live_Demo-Render-46E3B7?style=flat&logo=render&logoColor=09090B)](https://stagepass-tashkent.onrender.com)
[![License: MIT](https://img.shields.io/badge/License-MIT-FF2E54.svg)](LICENSE)

<br/>

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React_18-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite_3NF-07405E?style=for-the-badge&logo=sqlite&logoColor=white)
![Oracle APEX](https://img.shields.io/badge/Oracle_APEX-F80000?style=for-the-badge&logo=oracle&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-0F172A?style=for-the-badge&logo=tailwind-css&logoColor=38BDF8)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)

<p align="center">
  <strong>Production-grade live event ticketing, interactive multi-venue 2D/3D box-office, and relational database platform for Tashkent.</strong><br/>
  Built with Clean Layered Architecture (<code>core</code> · <code>schemas</code> · <code>services</code> · <code>routers</code>), raw parameterized SQL, WebSocket concurrency, and explicit ACID <code>SAVEPOINT</code> transactions.
</p>

<p align="center">
  <a href="#-live-screenshots">Screenshots</a> ·
  <a href="#-architecture">Architecture</a> ·
  <a href="#-database-design-3nf">Database Design</a> ·
  <a href="#-quick-start">Quick Start</a> ·
  <a href="#-deploy-on-render--zero-sleep-setup">Render Deploy</a> ·
  <a href="ARCHITECTURE.md">Developer Guide</a>
</p>

</div>

---

## Highlights

| Consumer Box Office | Organizer Studio & Admin Console | Relational Database Core |
| --- | --- | --- |
| **3 Venue-Accurate 2D/3D Seat Maps** (Humo Arena Horseshoe, Navoi Opera Royal Boxes, Milliy Stadium 4-Sided Pitch — **978 mapped seats**) | **12-Month Revenue Analytics** powered by a full 2026 dataset (58 users, 18 events, 1,147 orders, 2,564 passes) | **22 Normalized Tables (3NF)** mirrored in both [SQLite](database/schema.sql) and [Oracle APEX PL/SQL](database/oracle_apex_full.sql) |
| **Real-Time WebSocket Seat Holds** (`/ws/events/{id}`) with 5-minute concurrency lock & live viewer counter | **Venue Demand Heatmap & Dynamic Surge Pricing** (`+10%`, `+20%`, `-15%`, 1-click Flash Promos) | **22 Distinct SQL Queries** + live `EXPLAIN QUERY PLAN` index analyzer & OS-enforced `?mode=ro` SQL Console |
| **Verified Fan-to-Fan P2P Resale** (120% anti-scalper DB trigger + instant QR rotation) & **Group Split-Bill** | **Real Camera QR Turnstile Scanner** (`jsQR` + audio chimes + CSV gate manifest) & **Promo Pause/Resume** | **4 Views**, **8 Automated Triggers**, **10 Indexes** (incl. partial unique double-booking guard) |
| **3 Languages (`EN · UZ · RU`)**, Tashkent GPS Map, 1-Click VIP Upgrade, Waitlist FIFO, & ISO-18004 QR Passes | **Admin Users & Roles Console** (provision `ADMIN`/`ORGANIZER`, suspend/revoke tokens, reset passwords, adjust wallets) | **6 Explicit ACID `SAVEPOINT` Flows** (`BEGIN IMMEDIATE` → `SAVEPOINT` → `ROLLBACK` / `COMMIT`) |

---

## Live Screenshots

<table>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/01_home_desktop.png" alt="STAGEPASS Storefront" />
      <p align="center"><sub><b>Public Box-Office Storefront</b> — Dark obsidian UI, live search, EN/UZ/RU, Resale & Sold-Out indicators</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/02_seatmap_checkout.png" alt="Interactive Curved Arena Seat Map" />
      <p align="center"><sub><b>Interactive Curved Arena Seat Map</b> — 2D/3D isometric view, live 5-min WebSocket holds & checkout</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/02b_stadium_seatmap.png" alt="Milliy Stadium Seat Map" />
      <p align="center"><sub><b>Milliy Stadium 4-Sided Pitch Geometry</b> — West VIP Tribune, East Stand & North/South Goal Stands</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/02c_opera_seatmap.png" alt="Alisher Navoi Opera Seat Map" />
      <p align="center"><sub><b>Alisher Navoi Opera House Geometry</b> — Orchestra pit, Front VIP, Royal Side Boxes & Dress Circle</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/04_organizer_studio.png" alt="Organizer Studio 12-Month Analytics" />
      <p align="center"><sub><b>Organizer Studio Analytics</b> — 502M+ UZS 12-month box-office revenue trend across 2026</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/08_admin_users.png" alt="Admin Users and Roles Console" />
      <p align="center"><sub><b>Admin Console (Users & Roles)</b> — Provision staff, assign RBAC roles, suspend accounts & adjust wallets</sub></p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/09_gate_promos.png" alt="Live Gate QR Scanner & Promos" />
      <p align="center"><sub><b>Live Turnstile QR Scanner & Promo Manager</b> — Webcam check-in, pause/resume promos & quota control</sub></p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/05_sql_lab.png" alt="Admin Database Inspector" />
      <p align="center"><sub><b>Admin-Only Database Inspector</b> — 22 SQLite/Oracle queries, <code>EXPLAIN QUERY PLAN</code>, triggers & ACID labs</sub></p>
    </td>
  </tr>
</table>

---

## Architecture

STAGEPASS uses a **Clean Layered Architecture** designed to feel immediately familiar to **ASP.NET Core / C#** and modern backend engineers. See [ARCHITECTURE.md](ARCHITECTURE.md) for the complete layer-by-layer C# analog table and contributor guide.

```mermaid
flowchart LR
    SPA["React 18 + TypeScript SPA\n(Vite · Tailwind · Recharts · MapLibre · jsQR)"]
    API["FastAPI Routers\n(Thin Domain Controllers)"]
    WS["WebSocket EventHub\n(/ws/events/{id})"]
    SVC["Application Services\n(ACID SAVEPOINT Unit-of-Work)"]
    CORE["Core Infrastructure\n(Config · SQLite WAL · PBKDF2 RBAC)"]
    DB[("SQLite 3.35+ / Oracle APEX\n22 Tables · 4 Views · 8 Triggers · 10 Indexes")]

    SPA -- "REST JSON (HMAC Bearer)" --> API
    SPA <-- "Live Seat Holds & Price Push" --> WS
    API --> CORE
    API --> SVC
    SVC --> CORE
    SVC --> WS
    CORE --> DB
    SVC --> DB
```

```text
stagepass/
├── backend/
│   ├── main.py                  # Slim 85-line FastAPI composition root & SPA host
│   ├── core/                    # config.py (.env), database.py (WAL/FK), security.py (PBKDF2/RBAC), realtime.py (WS)
│   ├── schemas/                 # Pydantic Request/Response DTOs (auth, events, orders, admin)
│   ├── services/                # ACID transactions (checkout, resale/splits, db inspector lab)
│   └── routers/                 # Bounded controllers (auth, catalog, orders, marketplace, studio, admin, database_lab)
├── database/
│   ├── schema.sql               # 22 tables (3NF), 4 views, 8 triggers, 10 indexes (SQLite)
│   ├── oracle_apex_full.sql     # Complete Oracle 19c / APEX SQL & PL/SQL equivalent
│   ├── queries.py               # 22 distinct SQL queries (SQLite + Oracle APEX)
│   └── seed_data.py             # 1-year realistic Tashkent box-office seeder (Jan 2026 – Mar 2027)
├── frontend/                    # React 18 + TypeScript + Vite + Tailwind CSS SPA
├── tests/test_api.py            # Automated pytest suite (RBAC, ACID, Triggers, Admin CRUD)
├── docs/                        # ER diagram, PDF report, PPTX deck, Defense Playbook & screenshots
├── Dockerfile                   # Multi-stage production container (Node 22 + Python 3.12)
├── render.yaml                  # Render.com 1-click Blueprint
└── .github/workflows/           # ci.yml (pytest + tsc/vite) & keep-alive.yml (Render 10-min ping)
```

---

## Database Design (3NF)

> Built for **TTPU `[SE-26-II] Databases`** — exceeding every relational database requirement with real-world integrity enforcement.

| Requirement | Course Min | STAGEPASS | Key Objects |
| --- | :---: | :---: | --- |
| Related Tables (3NF) | 6 | **22** | `users`, `venues`, `venue_sections`, `seats`, `events`, `orders`, `tickets`, `promo_codes`, `resale_listings`, `split_groups`, `split_shares`, `seat_holds`, `event_waitlist`, `loyalty_ledger`, `notifications`, `audit_logs`, `reviews`, `saved_events`, `addons`, `order_addons`, `categories`, `event_schedule` |
| Distinct SQL Queries | 20 | **22** | Filtering, `GROUP BY`, `HAVING`, 3–6 table joins, nested & correlated subqueries, `UNION ALL`/`INTERSECT`/`EXCEPT`, Window `RANK() OVER`, sandboxed DML |
| Views | 2 | **4** | `vw_event_catalog`, `vw_organizer_revenue`, `vw_seat_availability`, `vw_customer_public_events` |
| Triggers | 2 | **8** | Double-booking guard, cancelled-event guard, promo ceiling/expiry guard, promo counter, booking audit, refund sync, **120% anti-scalper resale cap**, waitlist FIFO auto-notify |
| ACID Transactions | 2 | **6** | `sp_seats_locked`, `sp_before_refund`, `sp_event_cancel`, `sp_resale_swap`, `sp_seat_upgrade`, `sp_split_pay` |
| User Roles (RBAC) | 2 | **3** | `CUSTOMER` (public storefront), `ORGANIZER` (Studio & Gate), `ADMIN` (Users/Roles + DB Inspector) |

<details>
<summary><b>View Full 22-Table Entity-Relationship (ER) Diagram</b></summary>
<br/>
<p align="center">
  <img src="docs/er_diagram.png" alt="STAGEPASS 22-Table ER Diagram" width="100%" />
</p>
</details>

---

## Quick Start

```bash
# 1. Clone & install Python dependencies
git clone https://github.com/Fayzullo637/stagepass.git
cd stagepass
pip install -r requirements.txt

# 2. Build the 1-year relational database (22 tables, 4 views, 8 triggers)
python database/seed_data.py

# 3. Build the React + TypeScript frontend
cd frontend && npm ci && npm run build && cd ..

# 4. Run the unified FastAPI + WebSocket + SPA server
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

- **App:** `http://localhost:8000`
- **Swagger / OpenAPI:** `http://localhost:8000/docs`
- **Run Automated Tests:** `pytest tests/test_api.py -v`

---

## Deploy on Render & Zero-Sleep Setup

1. In **Render Dashboard** → **New +** → **Blueprint** → select `Fayzullo637/stagepass` → **Apply**.
   - `render.yaml` + `Dockerfile` automatically build the frontend & backend, generate `STAGEPASS_SECRET_KEY`, and verify health via `GET /ping`.
2. **Keep Render Free Tier Awake Automatically:**
   - This repository includes [`.github/workflows/keep-alive.yml`](.github/workflows/keep-alive.yml), which pings `${RENDER_URL}/ping` every **10 minutes** (zero DB overhead).
   - If your Render URL differs from `https://stagepass-tashkent.onrender.com`, set a repository variable at **Settings → Secrets and variables → Actions → Variables → `RENDER_URL`**.
   - For zero-jitter 24/7 uptime (recommended alongside GitHub Actions), also add a free 5-minute HTTP `HEAD` monitor to `<your-render-url>/ping` on **UptimeRobot** or **cron-job.org**.
3. **Production Security Reminder:** After deploying, sign in to your admin account and update the default password under **Profile → Change Password**.

---

## Contributing & License

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [ARCHITECTURE.md](ARCHITECTURE.md).  
Released under the [MIT License](LICENSE).
