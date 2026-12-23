# STAGEPASS — 2 Kishilik Himoya Rejasi va Prezentatsiya Ssenariysi (v3 Production)

Ushbu qo'llanma **TTPU `[SE-26-II] Databases`** kurs loyihasining **Section 8 (Project Demonstration)** tartibiga 100% mos:
> **Database structure → data entry → queries/reports → views → trigger execution → transaction example → access control.**

- **Live Production App:** `https://stagepass-tashkent.onrender.com/` (Render.com — istalgan kompyuterdan ochiladi!)
- **Local Fallback:** `http://localhost:8000` (`uvicorn backend.main:app --host 0.0.0.0 --port 8000`)
- **GitHub Repository:** `https://github.com/Fayzullo637/stagepass`
- **Prezentatsiya fayllari:**
  - `02_STAGEPASS_Presentation.pptx` — 14 slaydlik PowerPoint (**har bir slaydda tayyor Uzbek/English Speaker Notes yozilgan!** PowerPoint Presenter View'da ochsangiz, ekranda faqat slayd, noutbukda esa nutqingiz ko'rinadi).
  - `02b_STAGEPASS_Presentation_Web.html` — Brauzerda ochiladigan interaktiv 16:9 slaydlar (`←/→` almashtirish, `N` — o'zbekcha nutq matni, `F` — fullscreen).

---

## 1-Qism: Slaydlar Bo'yicha Taqsimot (~6 daqiqa)

| Slayd | Mavzu | Kim gapiradi | Vaqt | Asosiy urg'u |
| :---: | --- | :---: | :---: | --- |
| 01 | Cover & Live KPIs | **Student 1 (Fayzulla)** | 25s | 22 jadval, 1,147 buyurtma, 2,564 chipta, 502,066,000 UZS, jonli Render URL |
| 02 | Problem Statement | **Student 1 (Fayzulla)** | 35s | Double-booking, promo overuse, partial refund, RBAC muammolari |
| 03 | Clean Layered Architecture | **Student 1 (Fayzulla)** | 40s | `core` / `schemas` / `services` / `routers` (C# ASP.NET Core 1-to-1) + Raw SQL |
| 04 | 22-Table ER Diagram | **Student 1 (Fayzulla)** | 45s | 5 ta domen, `users.is_active`, 978 o'rindiq, `2,795` audit logs |
| 05 | 3NF & Integrity Constraints | **Student 1 (Fayzulla)** | 45s | 1NF→2NF→3NF, 4 ta M:N, Partial Unique Index, `CASCADE` vs `RESTRICT`, Oracle APEX |
| 06 | 3D Seat Map & WebSocket Holds | **Student 2 (Partner)** | 45s | 3 arena geometriyasi, 5 daqiqalik `seat_holds` lock, Loyalty + Promo checkout |
| 07 | 6 ACID `SAVEPOINT` Flows | **Student 2 (Partner)** | 45s | `sp_seats_locked`, `sp_before_refund`, `sp_event_cancel`, `sp_resale_swap`, `sp_seat_upgrade`, `sp_split_pay` |
| 08 | 22 SQL Queries & `EXPLAIN` | **Student 1 (Fayzulla)** | 45s | Q01–Q22, SQLite/Oracle toggle, `EXPLAIN QUERY PLAN` (0 table scans), `?mode=ro` SQL Console |
| 09 | 4 Views & 8 Triggers | **Student 1 (Fayzulla)** | 45s | Security view vs Revenue view, Anti-Scalper 120% Cap, Waitlist FIFO Auto-Notify |
| 10 | 1-Year Analytics & Studio | **Student 2 (Partner)** | 40s | 12 oylik 2026 daromad grafigi (502M+ UZS), Venue Heatmap, Surge Pricing, Event CRUD |
| 11 | Gate QR Turnstile & Promos | **Student 2 (Partner)** | 35s | ISO-18004 kamera QR skaner (`VALID` → `USED`), `FLASHPAUSE` pauza/davom ettirish |
| 12 | Production Security & RBAC | **Student 2 (Partner)** | 40s | PBKDF2-HMAC-SHA256, `Users & Roles` Console (58 hisob), `scalper_bot99` suspension (`403`) |
| 13 | 7-Step Live Demo Roadmap | **Ikkalasi** | 20s | Section 8 tartibida jonli saytga o'tish |
| 14 | Compliance Scorecard & Q&A | **Ikkalasi** | 20s | Barcha talablar 2×–4× ortig'i bilan bajarilgani + savollarga javob |

---

## 2-Qism: Jonli Tizim Namoyishi (~6 daqiqa — 2 Brauzer Oynasi Tayyorlang!)

> **Pro Tip (Juda silliq himoya uchun):** Himoyadan oldin Chrome'da 2 ta profil ochib qo'ying:
> - **Oyna A (Oddiy oyna):** `customer` (`user123`) — Azizbek (mijoz ko'rinishi)
> - **Oyna B (Incognito):** `admin` (`admin123`) — Fayzulla (Admin Studio + Users & Roles + DB Inspector)
> Saytda hech qanday demo-tugma yo'qligi uchun real `Sign in` orqali kirish professional ko'rinadi!

### 1. Database Structure (Student 1 — Oyna B, Admin)
- Pastki menyudan **`DB Inspector`** → **`22-Table Schema & Audit`** tabini och.
- 22 ta 3NF jadvalning jonli satr sonlarini ko'rsat (`orders: 1,147`, `tickets: 2,564`, `audit_logs: 2,795`, `seats: 978`, `users: 58`).

### 2. Data Entry & Real-Time WebSocket Concurrency (Student 2 — Oyna A + B)
- Oyna A (`Customer`) va Oyna B (`Admin`) da **Event #1 (`Hans Zimmer Tribute`)** ni yonma-yon och (`Live (2)` yashil ko'rsatkich yonadi!).
- Oyna A da **`3D On`** → **`Find Best 2`** bos → `05:00` taymer yonadi va Oyna B da aynan shu 2 o'rindiq darhol sariq **`Held`** bo'ladi!
- **`TTPU20 (-20%)`** promokod + **`Redeem Loyalty Points`** qo'llab **`Pay`** bos → 1 soniyada ISO-18004 QR chipta yaratiladi!
- Oyna B da **`Studio → + Publish Event`** orqali yangi tadbir yaratib **Data Entry** ni ko'rsat.

### 3. Queries, `EXPLAIN QUERY PLAN` & Views (Student 1 — Oyna B, Admin)
- **`DB Inspector → 22 SQL Queries`**:
  - **Q09** (7-jadval JOIN VIP boarding manifest) → **`Run Query`** + **`Analyze Query Plan`** (indeks ishlatilishini ko'rsat!).
  - **Q19** (`RANK() OVER` Window function) → **`Oracle APEX`** tugmasini bosib 1-to-1 Oracle sintaksisini ko'rsat.
- **`Custom SQL Console`**: Ustoz so'ragan istalgan `SELECT` ni yozib `Ctrl+Enter` bilan ishlat (`file:...?mode=ro` read-only himoyasini ayt!).
- **`4 Views`**: `vw_customer_public_events` (xavfsizlik) vs `vw_organizer_revenue` (moliyaviy hisobot) ni solishtir.

### 4. 8 Triggers Live Execution (Student 1 — Oyna B, Admin)
- **`8 Triggers`** tabida ketma-ket bosing:
  1. **`Double-Booking Block`** (`trg_prevent_double_seat_booking`)
  2. **`Exhausted Promo VIP50`** (`trg_prevent_promo_overuse`)
  3. **`Anti-Scalper 120% Cap`** (`trg_resale_anti_scalper`)
- Har birida baza dvigateli qaytargan real `sqlite3.IntegrityError: TRIGGER BLOCKED` xatosini ko'rsat!

### 5. ACID Transactions (`SAVEPOINT` Rollback + Live Flows) (Student 2 — Oyna B + A)
- Oyna B da **`DB Inspector → 3 ACID Labs`**: **TX-1 (`sp_seats_locked`)** va **TX-2 (`sp_before_refund`)** Rollback isbotlarini ishlat (oldin/keyin balans va o'rindiqlar 100% o'zgarmaganini ko'rsat).
- Oyna A da **`My Tickets`**: **`Upgrade`** (Balcony → VIP narx farqi), **`Resale`** (120% dan baland narx yozib ko'rsat → bloklaydi!), **`Split Bills (SPL-401)`**, va **`Refund`** (qaytarilganda #1 Waitlist mijozga avtomatik xabar ketadi!).

### 6. Access Control (RBAC) & Admin Console (Student 2 — Oyna A + B)
- Oyna A (`Customer`) da URL ni `/#/sql-lab` ga o'zgartir → **Admin-only Lock Screen (`HTTP 403`)** ni ko'rsat!
- Oyna B (`Admin`) da:
  - **`Studio → Revenue & Analytics`**: 12 oylik 2026 daromad grafigi (`502,066,000 UZS`).
  - **`Studio → Users & Roles`**: 58 foydalanuvchi, **`scalper_bot99` (`SUSPENDED`)**, yangi Organizer ochish yoki balansni sozlash.
  - **`Studio → Live Gate & Promos`**: `FLASHPAUSE` promokodni 1 klikda yoqish/pauza qilish + QR Turnstile skanerlash.
  - **`Studio → Managed Events`**: `EVT-101` da Delete bos → **`HTTP 409 FOREIGN KEY PROTECTED`** (sotilgan chiptalari bor tadbirni o'chirib bo'lmaydi!).

---

## Himoyaga Tayyorgarlik Uchun Qo'shimcha Fayl
- `09_TTPU_30_Hard_DB_QA.md` — Ustoz so'rashi mumkin bo'lgan 30 ta eng qiyin nazariy va amaliy savolga 15 soniyalik tayyor javoblar!
- `08_STAGEPASS_DEMO_CHEATSHEET.txt` — Barcha test akkauntlar, parollar va 12 ta promokod ro'yxati.
