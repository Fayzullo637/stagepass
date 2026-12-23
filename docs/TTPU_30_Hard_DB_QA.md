# STAGEPASS — TTPU Databases Himoyasi uchun 30 ta Eng Qiyin Savol va Aniq Javoblar

Ushbu qo‘llanma 2 kishilik jamoa (`Fayzulla Lutfullaev & Partner`) uchun ustoz himoya vaqtida berishi mumkin bo‘lgan **nazariy + amaliy (SQL, 3NF, ACID, Trigger, Index, Oracle APEX, Concurrency)** savollariga 10–20 soniyalik aniq va ishonchli javoblarni beradi.

---

## I. Ma'lumotlar Bazasi Dizayni va Normalizatsiya (1NF → 2NF → 3NF → BCNF)

### 1. Loyihangiz necha jadvaldan iborat va ular 3NF da ekanligini qanday isbotlaysiz?
- **Javob:** Baza **22 ta bog‘langan jadval**dan iborat.
  - **1NF:** Barcha ustunlar atomar (bir katakda vergul bilan ro‘yxat saqlanmaydi; masalan, `event_schedule` va `order_addons` alohida jadvallar).
  - **2NF:** Kompozit PK li jadvallarda (`saved_events(user_id, event_id)`, `order_addons(order_id, addon_id)`) barcha PK bo‘lmagan ustunlar to‘liq PK ga bog‘liq — qisman bog‘liqlik yo‘q.
  - **3NF:** Tranzitiv bog‘liqlik yo‘q. Masalan, `seats` jadvalida narx saqlanmaydi — narx `events.base_price × venue_sections.price_multiplier` orqali `vw_seat_availability` view’ida hisoblanadi; shuning uchun sektor koeffitsienti o‘zgarsa, 978 ta o‘rindiqni yangilash shart emas.

### 2. Nega `orders` va `tickets` alohida jadval qilingan? Bitta jadval qilsa bo‘lmasmidi?
- **Javob:** Bitta buyurtmada (`orders`) foydalanuvchi 1 dan 8 tagacha o‘rindiq sotib olishi mumkin (`1:N`), va har bir o‘rindiqning alohida QR kodi (`ticket_code`), alohida egasi (`holder_name`), alohida narxi (`price_paid`) va mustaqil statusi (`VALID / USED / REFUNDED`) bor. Bitta jadvalda qisman qaytarish (`PARTIAL_REFUND`), bitta chiptani do‘stga o‘tkazish (`transfer`), yoki bitta o‘rindiqni VIP ga ko‘tarish (`upgrade`) imkonsiz bo‘lar edi.

### 3. Loyihada ko‘pga-ko‘p (`M:N`) bog‘lanishlar qayerda va qanday yechilgan?
- **Javob:** 4 ta aniq M:N bog‘lanish bor:
  1. `events ↔ seats` → `tickets` (har bir tadbirda bir nechta o‘rindiq sotiladi, bitta jismoniy o‘rindiq har xil tadbirlarda qayta sotiladi).
  2. `orders ↔ addons` → `order_addons` (kompozit PK `(order_id, addon_id)`).
  3. `users ↔ events` (Wishlist) → `saved_events` (kompozit PK `(user_id, event_id)`).
  4. `split_groups ↔ users/seats` → `split_shares`.

### 4. Nega `tickets.price_paid` ustuni saqlanadi, axir narxni `events.base_price × price_multiplier` dan hisoblasa bo‘ladiku?
- **Javob:** Bu **tarixiy snapshot (audit accuracy)** uchun shart! Organizator keyinchalik **Dynamic Surge Pricing** bilan `events.base_price` ni +20% oshirsa yoki mijoz `TTPU20` promokod bilan sotib olgan bo‘lsa, kecha sotib olingan chiptaning qaytariladigan summasi (`REFUND`) o‘zgarib ketmasligi kerak. Bu 3NF ni buzmaydi, chunki `price_paid` xarid paytidagi faktik tranzaksiya atributi.

### 5. `ON DELETE CASCADE` va `ON DELETE RESTRICT` qayerda va nima uchun har xil ishlatilgan?
- **Javob:**
  - `CASCADE`: `venues → venue_sections → seats`, `orders → order_addons`, `split_groups → split_shares`, `events → event_schedule` — ota yozuv o‘chsa, bola yozuvlar mustaqil ma'noga ega emas.
  - `RESTRICT`: `events → orders/tickets`, `promo_codes → orders`, `users → orders` — moliyaviy tarixi bor tadbir yoki promokodni tasodifan `DELETE` qilib yuborishdan himoya qiladi (Admin panelda `EVT-101` ni o‘chirishga urinsa `HTTP 409 FOREIGN KEY PROTECTED` chiqadi).

### 6. Qaysi jadvalda `CHECK` constraintlar ishlatilgan?
- **Javob:** `users.wallet_balance >= 0` (manfiy balansga ruxsat yo‘q), `promo_codes.discount_pct BETWEEN 1 AND 80`, `promo_codes.used_count <= max_uses`, `reviews.rating BETWEEN 1 AND 5`, `events.status IN ('ON_SALE','SOLD_OUT','CANCELLED','COMPLETED')`, `resale_listings.asking_price > 0`.

### 7. Nega `users` jadvalida bitta `role` ustuni va `is_active` flag ishlatilgan, alohida `roles` jadvali emas?
- **Javob:** Platformada rollar soni qat'iy 3 ta (`ADMIN`, `ORGANIZER`, `CUSTOMER`) va `CHECK (role IN (...))` bilan domenni nazorat qilamiz. Har bir foydalanuvchi bitta aniq rolga ega bo‘lgani uchun ortiqcha JOIN qilmasdan tez RBAC tekshiruvi ta'minlanadi. `is_active CHECK (is_active IN (0, 1))` esa Admin Console’dan hisobni bir zumda bloklash (`scalper_bot99`) va mavjud Bearer tokenlarni zudlik bilan bekor qilish imkonini beradi.

---

## II. Concurrency, Double-Booking va Real-Time WebSocket Holds

### 8. Ikki foydalanuvchi bir millisekundda bitta o‘rindiqni bosib sotib olmoqchi bo‘lsa nima bo‘ladi?
- **Javob:** Uch qatlamli himoya ishlaydi:
  1. **UI/Real-time qatlam:** `seat_holds` jadvalida `UNIQUE(event_id, seat_id)` mavjud — 1-mijoz bosishi bilan `BEGIN IMMEDIATE` ichida 5 daqiqalik qulf qo‘yiladi va WebSocket (`/ws/events/{id}`) orqali 2-mijoz ekranida darhol sariq `Held` bo‘ladi.
  2. **Trigger qatlam:** `trg_prevent_double_seat_booking` (`BEFORE INSERT ON tickets`) aktiv (`VALID`/`USED`) chipta borligini tekshirib `RAISE(ABORT)` qaytaradi.
  3. **Index qatlam:** Partial unique index `idx_tickets_no_double_booking ON tickets(event_id, seat_id) WHERE ticket_status IN ('VALID','USED')` baza darajasida atomik kafolat beradi.

### 9. Nega oddiy `UNIQUE(event_id, seat_id)` emas, balki **Partial Unique Index** ishlatilgan?
- **Javob:** Agar oddiy `UNIQUE(event_id, seat_id)` qo‘yilsa, mijoz chiptani `REFUNDED` qilgandan keyin o‘sha o‘rindiqni boshqa xaridor qayta sotib ololmas edi! Partial unique index faqat `WHERE ticket_status IN ('VALID', 'USED')` holatida unikallikni majburlaydi — refund qilingan o‘rindiq darhol qayta sotilishi mumkin.

### 10. 5 daqiqalik `seat_holds` tugasa, kim o‘chiradi?
- **Javob:** Har safar `/api/events/{id}/seats`, `/api/events/{id}/holds` yoki `/api/checkout` chaqirilganda `DELETE FROM seat_holds WHERE event_id = ? AND expires_at <= datetime('now')` muddati o‘tgan qulflarni atomik tozalaydi — alohida cron’ga qaram bo‘lmasdan doim aniq natija beradi.

### 11. `BEGIN IMMEDIATE` bilan oddiy `BEGIN` (DEFERRED) ning farqi nima?
- **Javob:** Oddiy `BEGIN` o‘qish paytida lock olmaydi; ikki tranzaksiya bir vaqtda o‘qib, keyin yozishga o‘tganda `SQLITE_BUSY` deadlock xavfi tug‘iladi. `BEGIN IMMEDIATE` darhol `RESERVED` yozish qulfini oladi, shuning uchun checkout, refund, resale va upgrade tranzaksiyalari ketma-ket va xavfsiz bajariladi.

---

## III. ACID Tranzaksiyalar va SAVEPOINT

### 12. ACID har bir harfi loyihangizda qayerda ko‘rinadi?
- **Javob:**
  - **Atomicity:** Checkout’da order, tickets, add-ons, loyalty points va wallet yechish — hammasi `COMMIT` bo‘ladi yoki `ROLLBACK TO sp_seats_locked` bilan 100% bekor bo‘ladi.
  - **Consistency:** `CHECK (wallet_balance >= 0)`, FK, va 8 ta trigger bazani hech qachon noto‘g‘ri holatga tushirmaydi.
  - **Isolation:** `BEGIN IMMEDIATE` bilan parallel checkout/resale bir-birining oraliq ma'lumotini ko‘rmaydi.
  - **Durability:** `COMMIT` dan so‘ng barcha chiptalar va audit yozuvlari `stagepass.db` diskiga yoziladi.

### 13. Loyihada `SAVEPOINT` qayerlarda ishlatilgan?
- **Javob:** 6 ta real biznes oqimida:
  1. `sp_seats_locked` — ko‘p o‘rindiqli checkout (to‘lov xato bersa o‘rindiqlar qulfdan yechiladi).
  2. `sp_before_refund` — qisman chipta qaytarish.
  3. `sp_event_cancel` — tadbirni bekor qilib barcha xaridorlarga ommaviy pul qaytarish.
  4. `sp_resale_swap` — Fan-to-Fan P2P resale (xaridordan yechish + sotuvchiga 95% + QR kodni yangilash).
  5. `sp_seat_upgrade` — Balcony/Lower → VIP ga faqat narx farqini to‘lab almashtirish.
  6. `sp_split_pay` — do‘stlar bilan bo‘lib to‘lashda oxirgi ulush to‘langanda barcha QR chiptalarni chiqarish.

### 14. P2P Resale paytida sotuvchining eski QR kodi bilan zalga kirib ketishidan qanday himoyalangan?
- **Javob:** `POST /api/resale/{id}/buy` ichidagi `SAVEPOINT sp_resale_swap` tranzaksiyasida `UPDATE tickets SET order_id = ?, holder_name = ?, ticket_code = 'SP-R...'` bajariladi — ya'ni **QR kod atomik ravishda yangilanadi**. Sotuvchining eski QR kodi endi bazada yo‘q, Gate Turnstile uni qizil `ACCESS DENIED` bilan rad etadi.

### 15. Group Split-Bill da bitta do‘st "Decline" (Rad etish) bossa, allaqachon to‘lagan do‘stlarning puli nima bo‘ladi?
- **Javob:** `POST /api/splits/{id}/decline` bitta `BEGIN IMMEDIATE` tranzaksiyasida barcha `status = 'PAID'` bo‘lgan ishtirokchilarning `amount_due` summasini ularning hamyoniga qaytaradi, `seat_holds` dagi barcha band o‘rindiqlarni bo‘shatadi va `split_groups.status = 'CANCELLED'` qiladi.

---

## IV. Triggerlar (8 ta) va View’lar (4 ta)

### 16. Nega `trg_resale_anti_scalper` biznes-mantiqini faqat Python’da emas, DB Trigger’da ham yozdingiz?
- **Javob:** Ilova kodi (FastAPI) bypass qilinsa yoki to‘g‘ridan-to‘g‘ri SQL/Oracle APEX orqali `INSERT INTO resale_listings` bajarilsa ham, `BEFORE INSERT` trigger `asking_price > ROUND(original_price * 1.20)` shartini ushlab `RAISE(ABORT)` bilan bloklaydi — bu **Database-level integrity enforcement**.

### 17. `trg_waitlist_notify_on_refund` qanday tartibda ishlaydi?
- **Javob:** `AFTER UPDATE OF ticket_status ON tickets` (`NEW = 'REFUNDED'`) ishga tushganda: (1) agar bu chipta resale’da turgan bo‘lsa, listingni `CANCELLED` qiladi; (2) `event_waitlist` dan `WHERE event_id = NEW.event_id AND status = 'WAITING' ORDER BY waitlist_id ASC LIMIT 1` (FIFO navbat!) bo‘yicha #1 mijozni topib `notifications` jadvaliga `WAITLIST_OPEN` yozadi va uning waitlist statusini `NOTIFIED` qiladi.

### 18. `trg_ticket_refund_audit` parent `orders.order_status` ni qanday biladi?
- **Javob:** Trigger ichida correlated subquery hisoblaydi: agar o‘sha `order_id` da boshqa `VALID/USED` chipta qolmagan bo‘lsa `order_status = 'REFUNDED'`, aks holda `order_status = 'PARTIAL_REFUND'` ga avtomatik o‘zgartiradi va `audit_logs` ga yozadi.

### 19. 4 ta View’ning maqsadlari nima? Qaysi biri xavfsizlik (access restriction) uchun?
- **Javob:**
  - `vw_event_catalog`: do‘kon katalogi (7 jadval/agregatsiyani soddalashtiradi).
  - `vw_organizer_revenue`: moliyaviy hisobot (sof daromad, qaytarishlar, bandlik %).
  - `vw_seat_availability`: 978 ta o‘rindiqning real-time statusi va dinamik narxi.
  - `vw_customer_public_events`: **xavfsizlik view’i** — faqat `ON_SALE / SOLD_OUT` tadbirlarni ko‘rsatib, bekor qilingan tadbirlar va organizatorning ichki ma'lumotlarini yashiradi.

### 20. `CHECK` constraint bilan `BEFORE INSERT TRIGGER` ning farqi nima?
- **Javob:** `CHECK` faqat bitta satrning o‘z ustunlarini tekshira oladi (masalan `wallet_balance >= 0`). Boshqa jadvalni tekshirish (masalan `promo_codes.used_count >= max_uses` yoki `events.status = 'CANCELLED'`) uchun SQL standartida `CHECK` ichida subquery taqiqlangan — shuning uchun `BEFORE INSERT TRIGGER` ishlatiladi.

---

## V. SQL Query’lar, Indekslar va `EXPLAIN QUERY PLAN`

### 21. Correlated subquery bilan oddiy nested subquery farqini loyihangiz misolida ayting.
- **Javob:**
  - Oddiy nested subquery (**Q12/Q13**) ichki query bir marta ishlaydi (masalan `WHERE base_price > (SELECT AVG(base_price) FROM events)`).
  - Correlated subquery (**Q14/Q15**) tashqi jadvalning har bir satriga bog‘lanadi: masalan, har bir tadbir uchun o‘sha tadbirning o‘z o‘rtacha chipta narxidan qimmat chiptalarni topish yoki `NOT EXISTS` bilan hali birorta ham chipta sotilmagan VIP o‘rindiqlarni chiqarish.

### 22. `WHERE` va `HAVING` ning farqi nima? Qaysi query’da ko‘rsatasiz?
- **Javob:** `WHERE` guruhlashdan (`GROUP BY`) oldin alohida satrlarni filtrlaydi; `HAVING` esa `GROUP BY` dan keyin agregat funksiyalarni (`COUNT`, `SUM`, `AVG`) filtrlaydi. **Q07 va Q08** da `HAVING occupancy_pct >= 50` va `HAVING AVG(rating) >= 4.5` ishlatilgan.

### 23. Window funksiyalar (`RANK() OVER`, `SUM() OVER`) `GROUP BY` dan nimasi bilan farq qiladi?
- **Javob:** `GROUP BY` satrlarni bitta jamlanma satrga siqib yuboradi, Window funksiyalar (**Q19**) esa barcha detallarni saqlagan holda har bir kategoriya ichida reyting (`RANK() OVER (PARTITION BY category ORDER BY revenue DESC)`) yoki yig‘ilib boruvchi daromad (`SUM() OVER`) hisoblaydi.

### 24. `EXPLAIN QUERY PLAN` da `SEARCH USING INDEX` va `SCAN` ning farqi nima?
- **Javob:** `SCAN` — jadvaldagi barcha satrlarni boshidan oxirigacha o‘qish ($O(N)$). `SEARCH USING INDEX` — B-Tree indeks orqali to‘g‘ridan-to‘g‘ri kerakli satrni topish ($O(\log N)$). `COVERING INDEX` esa jadvalning o‘ziga ham murojaat qilmasdan faqat indeksdan javob qaytaradi. DB Inspector’da **"Analyze Query Plan"** bosib buni jonli ko‘rsatamiz!

### 25. Qaysi ustunlarga indeks qo‘yish foydali, qaysilariga kerak emas?
- **Javob:** Tez-tez `JOIN`, `WHERE`, va `ORDER BY` da keladigan FK va qidiruv ustunlariga (`tickets(event_id, seat_id, ticket_status)`, `orders(event_id, user_id)`, `seat_holds(event_id, expires_at)`, `notifications(user_id, is_read)`) indeks qo‘yganmiz. Juda kam qiymatli (masalan 5 satrli `categories`) yoki juda tez-tez o‘zgaradigan kichik jadvallarga ortiqcha indeks yozishni sekinlashtiradi.

---

## VI. Xavfsizlik, RBAC, Oracle APEX va Arxitektura

### 26. SQL Injection hujumidan loyiha qanday himoyalangan?
- **Javob:** Barcha backend SQL so‘rovlarida 100% **parameterized prepared statements** (`?` placeholderlar) ishlatilgan — hech qayerda foydalanuvchi kiritmasi SQL string’ga qo‘shilmaydi. Custom SQL Console esa OS darajasida `file:stagepass.db?mode=ro` (read-only) rejimda ochiladi va barcha DML/DDL kalit so‘zlarni (`DELETE`, `DROP`, `UPDATE`, `;`) bloklaydi.

### 27. Parollar, sessiyalar va RBAC qanday himoyalangan?
- **Javob:** Parollar hech qachon ochiq matnda saqlanmaydi — har bir foydalanuvchi uchun alohida random salt bilan **`PBKDF2-HMAC-SHA256`** (`120,000` iteratsiya, `hmac.compare_digest` constant-time tekshiruv) ishlatiladi. Kirishdan so‘ng server `HMAC-SHA256` imzoli Bearer token beradi; har bir himoyalangan endpoint (`require_roles(...)`) ham foydalanuvchi rolini, ham `users.is_active = 1` holatini baza orqali tekshiradi — bloklangan hisoblar va ruxsatsiz rollar darhol `HTTP 403 Forbidden` oladi. `DB Inspector` (`/api/db/*`) va `Users & Roles` (`/api/admin/*`) faqat `ADMIN` uchun ochiq, frontendda esa birorta ham hardcoded parol yoki demo-tugma yo‘q.

### 28. SQLite bilan Oracle APEX (`database/oracle_apex_full.sql`) o‘rtasida qanday sintaksis farqlari bor?
- **Javob:**
  1. `AUTOINCREMENT` o‘rniga Oracle `SEQUENCE` (`seq_orders.NEXTVAL`).
  2. `INTEGER / TEXT` o‘rniga `NUMBER / VARCHAR2 / TIMESTAMP`.
  3. `COALESCE` / `IFNULL` o‘rniga `NVL`.
  4. `EXCEPT` o‘rniga Oracle `MINUS` (**Q18**).
  5. `RAISE(ABORT, ...)` o‘rniga PL/SQL `RAISE_APPLICATION_ERROR(-20001, ...)` va `CREATE OR REPLACE TRIGGER ... /`.

### 29. Kamera QR Turnstile skayneri qanday ishlaydi? Qayta kirishga urinsa nima bo‘ladi?
- **Javob:** Chiptadagi QR kodlar haqiqiy **ISO/IEC 18004** standartida generatsiya qilinadi (`qrcode`). Organizer Portal’dagi kamera `jsQR` bilan kodni (`SP-5001`) o‘qiydi → `GET /api/tickets/verify/{code}` → agar `VALID` bo‘lsa `POST /api/tickets/{id}/checkin` orqali `ticket_status = 'USED'` va `checked_in_at = datetime('now')` qiladi (`ENTRY GRANTED`). Xuddi shu QR 2-marta ko‘rsatilsa `ticket_status = 'USED'` bo‘lgani uchun qizil `ACCESS DENIED` va signal beradi.

### 30. Tizim arxitekturasi qanday tashkil etilgan va 100,000 foydalanuvchiga qanday kengayadi?
- **Javob:** Backend **Clean Layered Architecture** asosida 4 qatlamga ajratilgan: `core/` (Config, SQLite WAL Factory, PBKDF2/RBAC, WebSocket Hub), `schemas/` (Pydantic DTOs), `services/` (6 ta ACID `SAVEPOINT` Unit-of-Work), `routers/` (7 ta bounded controller) — xuddi C# ASP.NET Core (`Program.cs`, `IOptions`, `IDbConnectionFactory`, `Services`, `ApiControllers`) kabi. Hozir tizim Docker + Render.com (`https://stagepass-tashkent.onrender.com/`) da 1 yillik (1,147 buyurtma, 2,564 chipta, 502M+ UZS) baza bilan jonli ishlaydi. 100k+ foydalanuvchiga kengayganda faqat `core/database.py` adapterini **PostgreSQL / Oracle RAC** ga almashtiramiz (`database/oracle_apex_full.sql` tayyor), `seat_holds` va WebSocket Hub uchun Redis Pub/Sub qo‘shamiz hamda `audit_logs` ni oylar bo‘yicha **table partitioning** qilamiz.
