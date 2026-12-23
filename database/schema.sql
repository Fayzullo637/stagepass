-- ============================================================================
-- STAGEPASS — Live Event Ticketing & Arena Seat-Reservation Database Schema
-- 22 Normalized Relational Tables (3NF), 4 Views, 8 Triggers, 10 Indexes
-- Compatible with SQLite 3.35+ (PRAGMA foreign_keys = ON)
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- 1. USERS (Roles: ADMIN, ORGANIZER, CUSTOMER + Wallet Balance Constraint)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    user_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT    NOT NULL UNIQUE,
    full_name       TEXT    NOT NULL,
    email           TEXT    NOT NULL UNIQUE,
    phone           TEXT    NOT NULL,
    password_hash   TEXT    NOT NULL,
    role            TEXT    NOT NULL CHECK (role IN ('ADMIN', 'ORGANIZER', 'CUSTOMER')),
    wallet_balance  INTEGER NOT NULL DEFAULT 0 CHECK (wallet_balance >= 0),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- 2. VENUES (Tashkent Flagship Arenas, Theaters, Stadiums + Real GPS Coords)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS venues (
    venue_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_code      TEXT    NOT NULL UNIQUE,
    name            TEXT    NOT NULL,
    district        TEXT    NOT NULL,
    address         TEXT    NOT NULL,
    capacity        INTEGER NOT NULL CHECK (capacity > 0),
    venue_type      TEXT    NOT NULL CHECK (venue_type IN ('ARENA', 'THEATER', 'STADIUM', 'AMPHITHEATER', 'PALACE')),
    latitude        REAL    NOT NULL DEFAULT 41.3111,
    longitude       REAL    NOT NULL DEFAULT 69.2797
);

-- ----------------------------------------------------------------------------
-- 3. VENUE_SECTIONS (VIP Floor, Lower Bowl, Balcony Tiers per Venue)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS venue_sections (
    section_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id         INTEGER NOT NULL REFERENCES venues(venue_id) ON DELETE CASCADE,
    section_name     TEXT    NOT NULL,
    tier_code        TEXT    NOT NULL CHECK (tier_code IN ('VIP', 'LOWER', 'BALCONY')),
    price_multiplier REAL    NOT NULL CHECK (price_multiplier > 0),
    color_hex        TEXT    NOT NULL,
    display_order    INTEGER NOT NULL CHECK (display_order > 0),
    UNIQUE (venue_id, section_name)
);

-- ----------------------------------------------------------------------------
-- 4. SEATS (Physical Curved Arena Coordinates per Venue Section)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS seats (
    seat_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    venue_id        INTEGER NOT NULL REFERENCES venues(venue_id) ON DELETE CASCADE,
    section_id      INTEGER NOT NULL REFERENCES venue_sections(section_id) ON DELETE CASCADE,
    row_label       TEXT    NOT NULL,
    seat_number     INTEGER NOT NULL CHECK (seat_number > 0),
    x_pos           REAL    NOT NULL,
    y_pos           REAL    NOT NULL,
    is_accessible   INTEGER NOT NULL DEFAULT 0 CHECK (is_accessible IN (0, 1)),
    UNIQUE (venue_id, section_id, row_label, seat_number)
);

-- ----------------------------------------------------------------------------
-- 5. CATEGORIES (Event Discovery Genres)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS categories (
    category_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    slug            TEXT    NOT NULL UNIQUE,
    name            TEXT    NOT NULL UNIQUE,
    description     TEXT    NOT NULL
);

-- ----------------------------------------------------------------------------
-- 6. EVENTS (Live Concerts, Opera, Sports, Festivals, Stand-Up)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS events (
    event_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    event_code      TEXT    NOT NULL UNIQUE,
    title           TEXT    NOT NULL,
    artist          TEXT    NOT NULL,
    description     TEXT    NOT NULL,
    venue_id        INTEGER NOT NULL REFERENCES venues(venue_id),
    category_id     INTEGER NOT NULL REFERENCES categories(category_id),
    organizer_id    INTEGER NOT NULL REFERENCES users(user_id),
    event_date      TEXT    NOT NULL,
    doors_open      TEXT    NOT NULL,
    base_price      INTEGER NOT NULL CHECK (base_price > 0),
    service_fee     INTEGER NOT NULL DEFAULT 15000 CHECK (service_fee >= 0),
    poster_url      TEXT    NOT NULL,
    is_featured     INTEGER NOT NULL DEFAULT 0 CHECK (is_featured IN (0, 1)),
    status          TEXT    NOT NULL DEFAULT 'ON_SALE' CHECK (status IN ('ON_SALE', 'SOLD_OUT', 'CANCELLED', 'COMPLETED')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- 7. PROMO_CODES (Discount Campaigns with Usage Ceiling & Expiry)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS promo_codes (
    promo_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    code            TEXT    NOT NULL UNIQUE,
    discount_pct    INTEGER NOT NULL CHECK (discount_pct BETWEEN 1 AND 80),
    max_uses        INTEGER NOT NULL CHECK (max_uses > 0),
    used_count      INTEGER NOT NULL DEFAULT 0 CHECK (used_count >= 0 AND used_count <= max_uses),
    expires_at      TEXT    NOT NULL,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

-- ----------------------------------------------------------------------------
-- 8. ORDERS (Customer Checkout Transactions)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS orders (
    order_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    order_code        TEXT    NOT NULL UNIQUE,
    user_id           INTEGER NOT NULL REFERENCES users(user_id),
    event_id          INTEGER NOT NULL REFERENCES events(event_id),
    promo_id          INTEGER          REFERENCES promo_codes(promo_id),
    subtotal_amount   INTEGER NOT NULL CHECK (subtotal_amount >= 0),
    discount_amount   INTEGER NOT NULL DEFAULT 0 CHECK (discount_amount >= 0),
    service_fee_total INTEGER NOT NULL DEFAULT 0 CHECK (service_fee_total >= 0),
    total_amount      INTEGER NOT NULL CHECK (total_amount >= 0),
    order_status      TEXT    NOT NULL DEFAULT 'CONFIRMED' CHECK (order_status IN ('CONFIRMED', 'PARTIAL_REFUND', 'REFUNDED', 'CANCELLED')),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- 9. TICKETS (M:N Resolution: Events/Orders <-> Physical Seats)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_code     TEXT    NOT NULL UNIQUE,
    order_id        INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    event_id        INTEGER NOT NULL REFERENCES events(event_id),
    seat_id         INTEGER NOT NULL REFERENCES seats(seat_id),
    holder_name     TEXT    NOT NULL,
    price_paid      INTEGER NOT NULL CHECK (price_paid >= 0),
    ticket_status   TEXT    NOT NULL DEFAULT 'VALID' CHECK (ticket_status IN ('VALID', 'USED', 'REFUNDED')),
    checked_in_at   TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- 10. REVIEWS (Verified Customer Ratings per Event)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reviews (
    review_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    event_id        INTEGER NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    rating          INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment         TEXT    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, event_id)
);

-- ----------------------------------------------------------------------------
-- 11. AUDIT_LOGS (Trigger-Populated Immutable Security & Ledger Table)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    log_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    table_name      TEXT    NOT NULL,
    record_id       INTEGER NOT NULL,
    action_type     TEXT    NOT NULL,
    actor_user_id   INTEGER          REFERENCES users(user_id),
    summary         TEXT    NOT NULL,
    logged_at       TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- ----------------------------------------------------------------------------
-- 12. SAVED_EVENTS (Customer Wishlist / Bookmarks — M:N Users <-> Events)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS saved_events (
    user_id         INTEGER NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    event_id        INTEGER NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    saved_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, event_id)
);

-- ----------------------------------------------------------------------------
-- 13. ADDONS (Checkout Upgrades: VIP Parking, Fast-Track, Lounge, Program)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS addons (
    addon_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    addon_code      TEXT    NOT NULL UNIQUE,
    name            TEXT    NOT NULL,
    description     TEXT    NOT NULL,
    price           INTEGER NOT NULL CHECK (price >= 0),
    category        TEXT    NOT NULL CHECK (category IN ('PARKING', 'ENTRY', 'MERCH', 'LOUNGE'))
);

-- ----------------------------------------------------------------------------
-- 14. ORDER_ADDONS (M:N Resolution: Orders <-> Checkout Add-ons)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS order_addons (
    order_id        INTEGER NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    addon_id        INTEGER NOT NULL REFERENCES addons(addon_id),
    quantity        INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    unit_price      INTEGER NOT NULL CHECK (unit_price >= 0),
    PRIMARY KEY (order_id, addon_id)
);

-- ----------------------------------------------------------------------------
-- INDEXES (Performance + Partial Unique Double-Booking Guard)
-- ----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_seats_venue_section ON seats(venue_id, section_id);
CREATE INDEX IF NOT EXISTS idx_events_venue_cat ON events(venue_id, category_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_user_event ON orders(user_id, event_id);
CREATE INDEX IF NOT EXISTS idx_tickets_event_status ON tickets(event_id, ticket_status);
CREATE INDEX IF NOT EXISTS idx_tickets_order ON tickets(order_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tickets_no_double_booking
    ON tickets(event_id, seat_id)
    WHERE ticket_status IN ('VALID', 'USED');

-- ============================================================================
-- VIEWS (4 Meaningful Reporting, Operational & Security Views)
-- ============================================================================

-- VIEW 1: Live Event Catalog with Real-Time Seat Inventory, Pricing & Rating
CREATE VIEW IF NOT EXISTS vw_event_catalog AS
SELECT
    e.event_id,
    e.event_code,
    e.title,
    e.artist,
    e.description,
    e.event_date,
    e.doors_open,
    e.base_price,
    e.service_fee,
    e.poster_url,
    e.is_featured,
    e.status,
    v.venue_id,
    v.name AS venue_name,
    v.district AS venue_district,
    v.venue_type,
    c.category_id,
    c.slug AS category_slug,
    c.name AS category_name,
    u.user_id AS organizer_id,
    u.full_name AS organizer_name,
    (SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id) AS total_seats,
    (SELECT COUNT(*) FROM tickets t WHERE t.event_id = e.event_id AND t.ticket_status IN ('VALID', 'USED')) AS sold_seats,
    (SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id) -
    (SELECT COUNT(*) FROM tickets t WHERE t.event_id = e.event_id AND t.ticket_status IN ('VALID', 'USED')) AS seats_left,
    CAST(ROUND(e.base_price * COALESCE((SELECT MIN(vs.price_multiplier) FROM venue_sections vs WHERE vs.venue_id = e.venue_id), 1.0) / 1000.0) * 1000 AS INTEGER) AS min_price,
    CAST(ROUND(e.base_price * COALESCE((SELECT MAX(vs.price_multiplier) FROM venue_sections vs WHERE vs.venue_id = e.venue_id), 1.8) / 1000.0) * 1000 AS INTEGER) AS max_price,
    ROUND(COALESCE((SELECT AVG(r.rating) FROM reviews r WHERE r.event_id = e.event_id), 0), 1) AS avg_rating,
    (SELECT COUNT(*) FROM reviews r WHERE r.event_id = e.event_id) AS review_count
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
JOIN users u ON u.user_id = e.organizer_id;

-- VIEW 2: Organizer & Executive Revenue + Occupancy Analytics
CREATE VIEW IF NOT EXISTS vw_organizer_revenue AS
SELECT
    e.event_id,
    e.event_code,
    e.title,
    e.event_date,
    e.status,
    v.name AS venue_name,
    c.name AS category_name,
    u.full_name AS organizer_name,
    (SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id) AS total_seats,
    COUNT(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN 1 END) AS active_tickets_sold,
    COUNT(CASE WHEN t.ticket_status = 'USED' THEN 1 END) AS checked_in_count,
    COUNT(CASE WHEN t.ticket_status = 'REFUNDED' THEN 1 END) AS refunded_tickets,
    COALESCE(SUM(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN t.price_paid ELSE 0 END), 0) AS net_ticket_revenue,
    COALESCE(SUM(CASE WHEN t.ticket_status = 'REFUNDED' THEN t.price_paid ELSE 0 END), 0) AS refunded_amount,
    ROUND(
        100.0 * COUNT(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN 1 END) /
        NULLIF((SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id), 0),
        1
    ) AS occupancy_pct
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
JOIN users u ON u.user_id = e.organizer_id
LEFT JOIN tickets t ON t.event_id = e.event_id
GROUP BY e.event_id, e.event_code, e.title, e.event_date, e.status, v.name, c.name, u.full_name;

-- VIEW 3: Real-Time Event Seat Map Availability & Calculated Pricing
CREATE VIEW IF NOT EXISTS vw_seat_availability AS
SELECT
    e.event_id,
    s.seat_id,
    s.venue_id,
    s.section_id,
    vs.section_name,
    vs.tier_code,
    vs.color_hex,
    vs.display_order,
    s.row_label,
    s.seat_number,
    s.x_pos,
    s.y_pos,
    s.is_accessible,
    CAST(ROUND(e.base_price * vs.price_multiplier / 1000.0) * 1000 AS INTEGER) AS seat_price,
    CASE
        WHEN EXISTS (
            SELECT 1 FROM tickets t
            WHERE t.event_id = e.event_id
              AND t.seat_id = s.seat_id
              AND t.ticket_status IN ('VALID', 'USED')
        ) THEN 'SOLD'
        ELSE 'AVAILABLE'
    END AS seat_status
FROM events e
JOIN seats s ON s.venue_id = e.venue_id
JOIN venue_sections vs ON vs.section_id = s.section_id;

-- VIEW 4: Restricted Consumer Public View (Hides Organizer PII & Cancelled Events)
CREATE VIEW IF NOT EXISTS vw_customer_public_events AS
SELECT
    event_id,
    event_code,
    title,
    artist,
    event_date,
    doors_open,
    venue_name,
    venue_district,
    category_name,
    min_price,
    max_price,
    seats_left,
    avg_rating,
    poster_url,
    status
FROM vw_event_catalog
WHERE status IN ('ON_SALE', 'SOLD_OUT');

-- ============================================================================
-- TRIGGERS (8 Automated Business Rule & Audit Triggers; 1-6 below, 7-8 at end)
-- ============================================================================

-- TRIGGER 1: Prevent Double-Booking of Any Active Seat for the Same Event
CREATE TRIGGER IF NOT EXISTS trg_prevent_double_seat_booking
BEFORE INSERT ON tickets
FOR EACH ROW
WHEN NEW.ticket_status IN ('VALID', 'USED')
BEGIN
    SELECT RAISE(ABORT, 'TRIGGER BLOCKED: Seat is already booked for this event (Double-Booking Prevention)')
    WHERE EXISTS (
        SELECT 1 FROM tickets
        WHERE event_id = NEW.event_id
          AND seat_id = NEW.seat_id
          AND ticket_status IN ('VALID', 'USED')
    );
END;

-- TRIGGER 2: Block Orders on Cancelled or Completed Events
CREATE TRIGGER IF NOT EXISTS trg_prevent_cancelled_event_order
BEFORE INSERT ON orders
FOR EACH ROW
BEGIN
    SELECT RAISE(ABORT, 'TRIGGER BLOCKED: Cannot book tickets for a CANCELLED or COMPLETED event')
    WHERE EXISTS (
        SELECT 1 FROM events
        WHERE event_id = NEW.event_id
          AND status IN ('CANCELLED', 'COMPLETED')
    );
END;

-- TRIGGER 3: Enforce Promo Code Active Status, Expiry & Max Usage Ceiling
CREATE TRIGGER IF NOT EXISTS trg_prevent_promo_overuse
BEFORE INSERT ON orders
FOR EACH ROW
WHEN NEW.promo_id IS NOT NULL
BEGIN
    SELECT RAISE(ABORT, 'TRIGGER BLOCKED: Promo code is inactive, expired, or has reached its max usage limit')
    WHERE EXISTS (
        SELECT 1 FROM promo_codes
        WHERE promo_id = NEW.promo_id
          AND (is_active = 0 OR used_count >= max_uses OR expires_at < date('now'))
    );
END;

-- TRIGGER 4: Auto-Increment Promo Code Usage & Write Audit Entry
CREATE TRIGGER IF NOT EXISTS trg_promo_increment_usage
AFTER INSERT ON orders
FOR EACH ROW
WHEN NEW.promo_id IS NOT NULL
BEGIN
    UPDATE promo_codes
    SET used_count = used_count + 1
    WHERE promo_id = NEW.promo_id;

    INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
    VALUES (
        'promo_codes',
        NEW.promo_id,
        'PROMO_REDEEMED',
        NEW.user_id,
        'Order ' || NEW.order_code || ' redeemed promo #' || NEW.promo_id || ' (-' || NEW.discount_amount || ' UZS)'
    );
END;

-- TRIGGER 5: Auto-Log Every Issued Ticket into Audit Ledger
CREATE TRIGGER IF NOT EXISTS trg_ticket_booking_audit
AFTER INSERT ON tickets
FOR EACH ROW
BEGIN
    INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
    VALUES (
        'tickets',
        NEW.ticket_id,
        'TICKET_ISSUED',
        (SELECT user_id FROM orders WHERE order_id = NEW.order_id),
        'Issued ' || NEW.ticket_code || ' for event #' || NEW.event_id || ' seat #' || NEW.seat_id || ' (' || NEW.price_paid || ' UZS)'
    );
END;

-- TRIGGER 6: Auto-Log Ticket Refunds & Synchronize Parent Order Status
CREATE TRIGGER IF NOT EXISTS trg_ticket_refund_audit
AFTER UPDATE OF ticket_status ON tickets
FOR EACH ROW
WHEN NEW.ticket_status = 'REFUNDED' AND OLD.ticket_status != 'REFUNDED'
BEGIN
    UPDATE orders
    SET order_status = CASE
        WHEN (SELECT COUNT(*) FROM tickets WHERE order_id = NEW.order_id AND ticket_status IN ('VALID', 'USED')) = 0
        THEN 'REFUNDED'
        ELSE 'PARTIAL_REFUND'
    END
    WHERE order_id = NEW.order_id AND order_status != 'CANCELLED';

    INSERT INTO audit_logs (table_name, record_id, action_type, actor_user_id, summary)
    VALUES (
        'tickets',
        NEW.ticket_id,
        'TICKET_REFUNDED',
        (SELECT user_id FROM orders WHERE order_id = NEW.order_id),
        'Refunded ' || NEW.ticket_code || ' (' || NEW.price_paid || ' UZS) — seat #' || NEW.seat_id || ' released'
    );
END;

-- ============================================================================
-- 15. SEAT_HOLDS (Real-Time 5-Minute Concurrency Reservation Lock)
-- ============================================================================
CREATE TABLE IF NOT EXISTS seat_holds (
    hold_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id        INTEGER NOT NULL,
    seat_id         INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    expires_at      TEXT    NOT NULL,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (event_id, seat_id),
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE,
    FOREIGN KEY (seat_id)  REFERENCES seats(seat_id)   ON DELETE CASCADE,
    FOREIGN KEY (user_id)  REFERENCES users(user_id)   ON DELETE CASCADE
);

-- ============================================================================
-- 16. RESALE_LISTINGS (Verified Fan-to-Fan P2P Resale Exchange)
-- ============================================================================
CREATE TABLE IF NOT EXISTS resale_listings (
    listing_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id       INTEGER NOT NULL UNIQUE,
    seller_id       INTEGER NOT NULL,
    event_id        INTEGER NOT NULL,
    original_price  INTEGER NOT NULL CHECK (original_price > 0),
    asking_price    INTEGER NOT NULL CHECK (asking_price > 0),
    status          TEXT    NOT NULL DEFAULT 'ACTIVE'
                    CHECK (status IN ('ACTIVE', 'SOLD', 'CANCELLED')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    sold_at         TEXT,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    FOREIGN KEY (seller_id) REFERENCES users(user_id)     ON DELETE RESTRICT,
    FOREIGN KEY (event_id)  REFERENCES events(event_id)   ON DELETE RESTRICT
);

-- ============================================================================
-- 17. SPLIT_GROUPS & 18. SPLIT_SHARES (Group Split-Bill Multi-User ACID)
-- ============================================================================
CREATE TABLE IF NOT EXISTS split_groups (
    split_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    split_code        TEXT    NOT NULL UNIQUE,
    event_id          INTEGER NOT NULL,
    organizer_user_id INTEGER NOT NULL,
    total_amount      INTEGER NOT NULL CHECK (total_amount >= 0),
    status            TEXT    NOT NULL DEFAULT 'PENDING'
                      CHECK (status IN ('PENDING', 'COMPLETED', 'CANCELLED')),
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (event_id)          REFERENCES events(event_id) ON DELETE RESTRICT,
    FOREIGN KEY (organizer_user_id) REFERENCES users(user_id)   ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS split_shares (
    share_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    split_id        INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    seat_id         INTEGER NOT NULL,
    amount_due      INTEGER NOT NULL CHECK (amount_due > 0),
    status          TEXT    NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'PAID', 'DECLINED')),
    paid_at         TEXT,
    UNIQUE (split_id, seat_id),
    FOREIGN KEY (split_id) REFERENCES split_groups(split_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)  REFERENCES users(user_id)         ON DELETE RESTRICT,
    FOREIGN KEY (seat_id)  REFERENCES seats(seat_id)         ON DELETE RESTRICT
);

-- ============================================================================
-- 19. NOTIFICATIONS (Live User Inbox & Bell Alerts)
-- ============================================================================
CREATE TABLE IF NOT EXISTS notifications (
    notif_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    kind            TEXT    NOT NULL
                    CHECK (kind IN ('SPLIT_INVITE', 'WAITLIST_OPEN', 'RESALE_SOLD', 'SEAT_UPGRADED', 'LOYALTY_REWARD', 'SYSTEM')),
    title           TEXT    NOT NULL,
    body            TEXT    NOT NULL,
    ref_id          INTEGER,
    is_read         INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
);

-- ============================================================================
-- 20. EVENT_WAITLIST (High-Demand Queue Auto-Notified by Refund Trigger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS event_waitlist (
    waitlist_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id        INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    tier_code       TEXT    NOT NULL CHECK (tier_code IN ('ANY', 'VIP', 'LOWER', 'BALCONY')),
    status          TEXT    NOT NULL DEFAULT 'WAITING'
                    CHECK (status IN ('WAITING', 'NOTIFIED', 'FULFILLED')),
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (event_id, user_id, tier_code),
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE,
    FOREIGN KEY (user_id)  REFERENCES users(user_id)   ON DELETE CASCADE
);

-- ============================================================================
-- 21. LOYALTY_LEDGER (Bronze / Silver / Gold Points & Cashback Ledger)
-- ============================================================================
CREATE TABLE IF NOT EXISTS loyalty_ledger (
    entry_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER NOT NULL,
    points_delta    INTEGER NOT NULL,
    reason          TEXT    NOT NULL,
    order_id        INTEGER,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id)  REFERENCES users(user_id)   ON DELETE CASCADE,
    FOREIGN KEY (order_id) REFERENCES orders(order_id) ON DELETE SET NULL
);

-- ============================================================================
-- 22. EVENT_SCHEDULE (Normalized Show Timeline & Setlist per Event)
-- ============================================================================
CREATE TABLE IF NOT EXISTS event_schedule (
    schedule_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id        INTEGER NOT NULL,
    slot_time       TEXT    NOT NULL,
    title           TEXT    NOT NULL,
    detail          TEXT    NOT NULL,
    display_order   INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (event_id) REFERENCES events(event_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_seat_holds_event ON seat_holds(event_id, expires_at);
CREATE INDEX IF NOT EXISTS idx_resale_active ON resale_listings(event_id, status);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, is_read, created_at);
CREATE INDEX IF NOT EXISTS idx_loyalty_user ON loyalty_ledger(user_id);

-- TRIGGER 7: Anti-Scalper Price Cap on Fan-to-Fan Resale Exchange (Max 120% Face Value)
CREATE TRIGGER IF NOT EXISTS trg_resale_anti_scalper
BEFORE INSERT ON resale_listings
FOR EACH ROW
WHEN NEW.asking_price > CAST(ROUND(NEW.original_price * 1.20) AS INTEGER)
BEGIN
    SELECT RAISE(ABORT, 'TRIGGER BLOCKED: Resale asking price exceeds 120% anti-scalper ceiling');
END;

-- TRIGGER 8: Auto-Notify Earliest Waitlist Member When Any Ticket Is Refunded
CREATE TRIGGER IF NOT EXISTS trg_waitlist_notify_on_refund
AFTER UPDATE OF ticket_status ON tickets
FOR EACH ROW
WHEN NEW.ticket_status = 'REFUNDED' AND OLD.ticket_status != 'REFUNDED'
BEGIN
    UPDATE resale_listings
    SET status = 'CANCELLED'
    WHERE ticket_id = NEW.ticket_id AND status = 'ACTIVE';

    INSERT INTO notifications (user_id, kind, title, body, ref_id)
    SELECT
        w.user_id,
        'WAITLIST_OPEN',
        'Seat Just Opened Up',
        'A refunded seat is now available for ' || (SELECT title FROM events WHERE event_id = NEW.event_id) || '. Book before it sells out.',
        NEW.event_id
    FROM event_waitlist w
    WHERE w.event_id = NEW.event_id
      AND w.status = 'WAITING'
    ORDER BY w.waitlist_id ASC
    LIMIT 1;

    UPDATE event_waitlist
    SET status = 'NOTIFIED'
    WHERE waitlist_id = (
        SELECT w.waitlist_id
        FROM event_waitlist w
        WHERE w.event_id = NEW.event_id
          AND w.status = 'WAITING'
        ORDER BY w.waitlist_id ASC
        LIMIT 1
    );
END;
