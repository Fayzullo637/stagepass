# STAGEPASS — System Architecture & Developer Guide

STAGEPASS is a full-stack live event ticketing, interactive multi-venue seat-map, and relational database platform built for **Tashkent venues** (Humo Arena, Alisher Navoi Opera & Ballet Theatre, Milliy Stadium, Magic City Amphitheater, Turkiston Palace).

This document explains the **clean layered architecture** so both university reviewers and future open-source contributors can understand and extend any layer within minutes.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
    Browser["React 18 + TypeScript SPA\n(Vite, Tailwind, Recharts, MapLibre, jsQR)"]
    HTTP["FastAPI Routers\n(Thin HTTP Controllers)"]
    WS["WebSocket EventHub\n(/ws/events/{id})"]
    SVC["Application Services\n(ACID SAVEPOINT Unit-of-Work)"]
    CORE["Core Infrastructure\n(Config, SQLite Factory, PBKDF2 + RBAC)"]
    DB[("SQLite 3.35+ WAL\n22 Tables · 4 Views · 8 Triggers · 10 Indexes")]

    Browser -- "REST JSON (Bearer HMAC Token)" --> HTTP
    Browser <-- "Live Seat Holds & Price Push" --> WS
    HTTP --> CORE
    HTTP --> SVC
    SVC --> CORE
    SVC --> WS
    CORE --> DB
    SVC --> DB
```

---

## 2. Clean Layered Architecture (with ASP.NET Core / C# Analogs)

If you come from **C# / ASP.NET Core**, every folder in `backend/` maps 1-to-1 to familiar enterprise patterns:

| STAGEPASS Module | C# / ASP.NET Core Equivalent | Responsibility |
| --- | --- | --- |
| `backend/main.py` (~85 lines) | `Program.cs` | Composition root: bootstraps DB, CORS, registers routers, mounts WebSocket hub & static SPA |
| `backend/core/config.py` | `appsettings.json` + `IOptions<T>` | Reads environment variables (`STAGEPASS_SECRET_KEY`, `STAGEPASS_DB_PATH`, `STAGEPASS_REGISTER_BALANCE`, `STAGEPASS_CORS_ORIGINS`) |
| `backend/core/database.py` | `IDbConnectionFactory` (Dapper / ADO.NET) | Raw parameterized SQLite3 connections with `PRAGMA foreign_keys = ON`, `WAL` mode, and `isolation_level=None` for explicit transactions |
| `backend/core/security.py` | `PasswordHasher<T>` + `[Authorize(Roles = "...")]` | Per-user salted `PBKDF2-HMAC-SHA256`, constant-time verification, HMAC-SHA256 Bearer tokens, active-account check, and RBAC dependencies |
| `backend/core/realtime.py` | `SignalR Hub` | Per-event WebSocket rooms broadcasting seat holds, bookings, upgrades, resales, and dynamic pricing |
| `backend/schemas/*.py` | Request / Response `DTOs` (`record`) | Pydantic input validation (`auth.py`, `events.py`, `orders.py`, `admin.py`) |
| `backend/services/*.py` | `Application Services` / `UnitOfWork` | Multi-step ACID transactions (`checkout_service.py`, `marketplace_service.py`, `database_lab_service.py`) |
| `backend/routers/*.py` | `ApiController` classes | Thin HTTP route handlers grouped by bounded domain (`auth`, `catalog`, `orders`, `marketplace`, `studio`, `admin`, `database_lab`) |

---

## 3. Relational Database Architecture (22 Tables in 3NF)

Every table is normalized to **Third Normal Form (3NF)** with explicit `PRIMARY KEY`, `FOREIGN KEY` (`ON DELETE CASCADE / RESTRICT / SET NULL`), `NOT NULL`, `UNIQUE`, and `CHECK` constraints, mirrored in both [database/schema.sql](database/schema.sql) (SQLite) and [database/oracle_apex_full.sql](database/oracle_apex_full.sql) (Oracle 19c / APEX).

### Bounded Schema Domains
1. **Identity & Access (3 tables):** `users` (with `role`, `wallet_balance >= 0`, `is_active`), `notifications`, `loyalty_ledger`
2. **Venue & Architectural Geometry (4 tables):** `venues` (with Tashkent GPS coords), `venue_sections` (VIP/LOWER/BALCONY price multipliers), `seats` (978 mapped `(x_pos, y_pos)` coordinates across Arena Horseshoe, Opera Proscenium + Royal Boxes, and 4-Sided Football Stadium), `categories`
3. **Box-Office & Commerce (6 tables):** `events`, `event_schedule`, `promo_codes`, `orders`, `tickets` (partial unique index prevents double-booking!), `addons`, `order_addons` (M:N)
4. **Concurrency, Social & Marketplace (6 tables):** `seat_holds` (5-min real-time lock), `resale_listings` (fan-to-fan P2P capped at 120%), `split_groups`, `split_shares`, `event_waitlist`, `saved_events` (M:N), `reviews`
5. **Security & Compliance (1 table):** `audit_logs` (immutable ledger populated by SQL triggers and admin actions)

### Views (4)
- `vw_event_catalog` — live storefront catalog with seat counts, dynamic min/max tier prices, and audience ratings.
- `vw_organizer_revenue` — organizer/executive financial reporting view (net revenue, check-ins, refunds, occupancy %).
- `vw_seat_availability` — real-time seat availability & price calculation across all physical venue seats.
- `vw_customer_public_events` — security-restricted public view exposing only active `ON_SALE` / `SOLD_OUT` events without internal organizer PII.

### Triggers (8)
1. `trg_prevent_double_seat_booking` (`BEFORE INSERT ON tickets`) — aborts any duplicate active booking on `(event_id, seat_id)`.
2. `trg_prevent_cancelled_event_order` (`BEFORE INSERT ON orders`) — blocks orders for `CANCELLED` or `COMPLETED` events.
3. `trg_prevent_promo_overuse` (`BEFORE INSERT ON orders`) — enforces promo `is_active = 1`, `expires_at >= date('now')`, and `used_count < max_uses`.
4. `trg_promo_increment_usage` (`AFTER INSERT ON orders`) — atomically increments `promo_codes.used_count` and logs to `audit_logs`.
5. `trg_ticket_booking_audit` (`AFTER INSERT ON tickets`) — automatically records every issued ticket in `audit_logs`.
6. `trg_ticket_refund_audit` (`AFTER UPDATE ON tickets`) — syncs parent `orders.order_status` (`PARTIAL_REFUND` / `REFUNDED`) and logs refund.
7. `trg_resale_anti_scalper` (`BEFORE INSERT ON resale_listings`) — enforces 120% face-value anti-scalper price ceiling at the database layer.
8. `trg_waitlist_notify_on_refund` (`AFTER UPDATE ON tickets`) — cancels active resale on refunded tickets and notifies the #1 FIFO waitlist user.

### Explicit ACID `SAVEPOINT` Transactions (6)
- `sp_seats_locked` — Multi-seat checkout + promo + add-ons + loyalty + wallet deduction (`CHECK wallet_balance >= 0`).
- `sp_before_refund` — Partial single-ticket refund + instant seat release + wallet credit.
- `sp_event_cancel` — Atomic event cancellation + bulk buyer wallet refund across all ticket holders.
- `sp_resale_swap` — Atomic buyer debit, 95% seller credit, ownership transfer, and QR `ticket_code` rotation.
- `sp_seat_upgrade` — Pay only price difference to move from Balcony/Lower to an available higher-tier seat.
- `sp_split_pay` — Multi-user group split-bill settlement issuing individual QR passes when final friend pays.

---

## 4. Production Security & Role-Based Access Control (RBAC)

| Capability | Guest (Anon) | `CUSTOMER` | `ORGANIZER` | `ADMIN` |
| --- | :---: | :---: | :---: | :---: |
| Browse catalog, venues GPS map, seat maps, resale | Yes | Yes | Yes | Yes |
| Register (`0 UZS` start), Top-Up, Book, Refund, Resale, Split-Bill | — | Yes | Yes | Yes |
| Organizer Studio (12-Month Analytics, Heatmaps, Dynamic Pricing, Event Create/Edit, Gate QR Turnstile, Promo Create/Toggle) | — | — | Yes | Yes |
| Hard-Delete Event / Promo (FK-protected) | — | — | — | Yes |
| Admin Console (`/api/admin/users`: provision staff, assign roles, suspend/reactivate, reset passwords, adjust wallets) | — | — | — | Yes |
| DB Inspector (`/api/db/*`: 22 queries, `EXPLAIN QUERY PLAN`, Read-Only `?mode=ro` SQL Console, Trigger/ACID Sandbox) | — | — | — | Yes |

- **Zero hardcoded secrets in frontend:** No demo credentials or role-switchers exist in the client bundle.
- **Immediate suspension enforcement:** Setting `users.is_active = 0` rejects both new logins and existing Bearer tokens immediately.
- **OS-enforced Read-Only SQL Console:** Custom SQL runs on a separate `file:...?mode=ro` SQLite URI connection and blocks non-`SELECT`/`WITH`/`EXPLAIN` keywords.

---

## 5. How to Extend STAGEPASS (For Future Contributors)

Adding a new domain feature follows a consistent 4-step pattern:
1. **Schema:** Add table/index/trigger in `database/schema.sql`, mirror in `database/oracle_apex_full.sql`, and add realistic sample rows in `database/seed_data.py`.
2. **DTOs & Service:** Define Pydantic request models in `backend/schemas/`, put multi-statement SQL transactions in `backend/services/`.
3. **Router:** Expose thin endpoints in `backend/routers/` using `Depends(require_user)` or `Depends(require_roles(...))`, and register in `backend/main.py`.
4. **Tests & UI:** Add automated coverage in `tests/test_api.py` (`pytest -v`) and modular React components in `frontend/src/components/`.
