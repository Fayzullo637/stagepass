# STAGEPASS — 2 Kishilik Himoya Rejasi (TTPU Databases Defense Playbook)

Ushbu reja kurs loyihasining **Section 8 (Project Demonstration)** tartibiga 100% mos:
> **Database structure → data entry → queries/reports → views → trigger execution → transaction example → access control.**

---

## Rollarni Bo'lib Olish (2 Talaba)

### 1-Talaba (Database Architect — Schema, SQL, Views, Triggers & ACID Labs)
1. **Slayd 1–4 + `DB Inspector → 22-Table Schema & Audit`**:
   - 22 ta jadval qanday 3NF ga keltirilganini ko'rsat (`venues → venue_sections → seats`, `tickets`, `order_addons`, `seat_holds`, `resale_listings`, `split_groups`/`split_shares`, `notifications`, `event_waitlist`, `loyalty_ledger`, `event_schedule`).
   - `CHECK (wallet_balance >= 0)`, `UNIQUE(event_id, seat_id)` (`seat_holds`), va partial unique index `idx_tickets_no_double_booking` ni tushuntir.
2. **`DB Inspector → 22 SQL Queries` + `Custom SQL Console`**:
   - **Q09** (7 ta jadval JOIN), **Q14** (Correlated subquery), **Q17/Q18** (`INTERSECT` / `EXCEPT`), **Q19** (`RANK() OVER`), va **Q20–Q22** (sandboxed DML) ni jonli ishlatib ko'rsat.
   - Ustoz jonli savol bersa, **`Custom SQL Console`** da istalgan `SELECT` ni `Ctrl+Enter` bilan ishlatib natijasini ko'rsat!
   - Ustoz Oracle APEX haqida so'rasa, **"Oracle APEX"** tugmasini bosib 1-to-1 Oracle sintaksisini ko'rsat (`database/oracle_apex_full.sql`).
3. **`DB Inspector → 4 Views`, `8 Triggers` & `3 ACID Labs`**:
   - `vw_customer_public_events` (xavfsizlik view) vs `vw_organizer_revenue` (moliyaviy hisobot) farqini ko'rsat.
   - **"Double-Booking Block"**, **"Exhausted Promo VIP50"** va **"Anti-Scalper 120% Cap"** tugmalarini bosib, haqiqiy `sqlite3.IntegrityError: TRIGGER BLOCKED` xatolarini jonli ko'rsat!
   - **`3 ACID Labs`** tabida **TX-1 (`sp_seats_locked`)**, **TX-2 (`sp_before_refund`)** va **TX-3 (`sp_event_cancel`)** Rollback proof'larini jonli ishlatib atomiklikni isbotla.

### 2-Talaba (Full-Stack & Live Platform — WebSocket Holds, Resale, Splits, Upgrade & RBAC)
1. **Bosh sahifa (`Home`), `Resale (5)` Birjasi, `Calendar` & Tashkent GPS Xarita**:
   - Qidiruv, kategoriya filtrlari, `Saved`, **`Grid | Calendar | Resale (5)`** (anti-scalper 120% cap bilan P2P birja) va qorong'i Toshkent GPS xaritasini ko'rsat.
   - Tepa o'ngdagi **🔔 Notification Bell** ni bos → Malika'dan kelgan **`Split-Bill Invite (SPL-401)`** va **`Silver Tier Unlocked`** xabarnomasini ko'rsat!
2. **2-Tab Jonli WebSocket Seat Lock + 3D Arena + Split-Bill Checkout**:
   - Event #1 (`Hans Zimmer Tribute`) ni **2 ta brauzer oynasida** och (`Live (2)` yashil indikator yonadi!).
   - 1-oynada `Find Best 2` bos → `05:00` taymer yonadi va 2-oynada aynan shu 2 o'rindiq darhol sariq **`Held`** bo'lib qulflanadi!
   - **`2D | 3D On`** tugmasini bosib izometrik 3D arenani, **`Show Schedule & Setlist`** ni va **`Who's Going`** ni ko'rsat.
   - **`Redeem Loyalty Points`** + **`TTPU20 (-20%)`** yoki **`Split bill with friends`** bilan checkout qil!
3. **My Tickets — 3D Holographic Pass, 1-Click VIP Upgrade, P2P Resale, Split Bills & Loyalty**:
   - **`My Tickets`** ga o't → **3D / Print** (sichqoncha bilan aylanadigan gologramma chipta), **Upgrade** (Balcony/Parterre → VIP faqat narx farqini to'lab almashtirish), **Resale** (120% dan oshsa trigger bloklaydi!), **Split Bills (`SPL-401` → Pay My Share)**, **Loyalty (Bronze/Silver/Gold ledger)** va **Refund** (`trg_waitlist_notify_on_refund` navbatdagi #1 mijozga avtomatik xabar yuboradi!).
4. **Access Control (RBAC) & Organizer Portal**:
   - Customer holatida footer/menyudan **`Organizer Portal`** ni bos → **HTTP 403 RBAC** himoyasini ko'rsat!
   - **`Switch to Organizer (Sardor)`** → jonli daromad grafigi, **`+ Publish New Event`** (data entry!), CSV Attendee Export, Gate Pass Verifier (`SP-5001` / **`Scan In`**), va Promo Campaigns!
   - Oxirida **`Admin (Fayzulla)`** ga o'tib `EVT-101` da Delete bos → **FOREIGN KEY PROTECTED** xatosini ko'rsat!

---

## Ustoz So'rashi Mumkin Bo'lgan Top-6 Savol va Qisqa Javoblar

1. **Nega `tickets` jadvali alohida?** — Chunki `orders` (1 ta buyurtma) va `seats` (ko'p o'rindiqlar) o'rtasida M:N bog'lanish bor, hamda har bir o'rindiqning alohida QR kodi (`ticket_code`), narxi va statusi (`VALID`/`USED`/`REFUNDED`) bo'ladi.
2. **Double-booking va raqobat (concurrency) dan qanday himoyalangan?** — Uch qatlamli himoya: (1) `seat_holds` jadvalida `UNIQUE(event_id, seat_id)` + 5 daqiqalik WebSocket lock; (2) `trg_prevent_double_seat_booking` `BEFORE INSERT` triggeri; (3) partial unique index `WHERE ticket_status IN ('VALID','USED')`.
3. **Anti-scalper P2P Resale qanday ishlaydi?** — `trg_resale_anti_scalper` `BEFORE INSERT ON resale_listings` 120% dan yuqori narxni baza darajasida `RAISE(ABORT)` bilan to'xtatadi; sotib olishda `SAVEPOINT sp_resale_swap` ichida sotuvchiga 95% o'tkaziladi va `ticket_code` yangi QR kodga aylanadi (eski QR bekor qilinadi).
4. **`SAVEPOINT` qayerda ishlatilgan?** — Checkout (`sp_seats_locked`), qisman refund (`sp_before_refund`), ommaviy bekor qilish (`sp_event_cancel`), P2P resale (`sp_resale_swap`), o'rindiq upgrade (`sp_seat_upgrade`), va group split-bill (`sp_split_pay`).
5. **Waitlist triggeri nima qiladi?** — `trg_waitlist_notify_on_refund` har qanday chipta `REFUNDED` bo'lganda aktiv resale listingni bekor qiladi va `event_waitlist` dagi eng birinchi (FIFO) mijozga `notifications` jadvaliga avtomatik xabarnoma yozadi.
6. **Oracle APEX da ishlaydimi?** — Ha, `database/oracle_apex_full.sql` da jadvallar, `SEQUENCE`, 4 view, `CREATE OR REPLACE TRIGGER ... FOR EACH ROW` PL/SQL triggerlar va 22 ta Oracle query tayyor.
