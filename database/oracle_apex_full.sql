-- ============================================================================
-- STAGEPASS — Oracle APEX / Oracle 19c+ Complete SQL Script (22 Tables, 8 Triggers)
-- Equivalent to SQLite schema.sql + seed + 4 Views + 8 PL/SQL Triggers
-- + 22 SQL Queries + ACID SAVEPOINT/ROLLBACK/COMMIT Transaction Blocks
-- Designed for TTPU [SE-26-II] Databases Course Project (Oracle APEX Workshop)
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. SEQUENCES
-- ----------------------------------------------------------------------------
CREATE SEQUENCE seq_users          START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_venues         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_venue_sections START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_seats          START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_categories     START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_events         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_promos         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_orders         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_tickets        START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_reviews        START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_audit_logs     START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_addons         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_seat_holds     START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_resale         START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_split_groups   START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_split_shares   START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_notifications  START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_waitlist       START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_loyalty        START WITH 1 INCREMENT BY 1 NOCACHE;
CREATE SEQUENCE seq_schedule       START WITH 1 INCREMENT BY 1 NOCACHE;

-- ----------------------------------------------------------------------------
-- 2. TABLES (22 Normalized Tables in 3NF)
-- ----------------------------------------------------------------------------
CREATE TABLE users (
    user_id         NUMBER        PRIMARY KEY,
    username        VARCHAR2(50)  NOT NULL UNIQUE,
    full_name       VARCHAR2(120) NOT NULL,
    email           VARCHAR2(120) NOT NULL UNIQUE,
    phone           VARCHAR2(30)  NOT NULL,
    password_hash   VARCHAR2(200) NOT NULL,
    role            VARCHAR2(20)  NOT NULL CHECK (role IN ('ADMIN', 'ORGANIZER', 'CUSTOMER')),
    wallet_balance  NUMBER(12)    DEFAULT 0 NOT NULL CHECK (wallet_balance >= 0),
    is_active       NUMBER(1)     DEFAULT 1 NOT NULL CHECK (is_active IN (0, 1)),
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE venues (
    venue_id        NUMBER        PRIMARY KEY,
    venue_code      VARCHAR2(20)  NOT NULL UNIQUE,
    name            VARCHAR2(150) NOT NULL,
    district        VARCHAR2(80)  NOT NULL,
    address         VARCHAR2(200) NOT NULL,
    capacity        NUMBER(7)     NOT NULL CHECK (capacity > 0),
    venue_type      VARCHAR2(30)  NOT NULL CHECK (venue_type IN ('ARENA', 'THEATER', 'STADIUM', 'AMPHITHEATER', 'PALACE')),
    latitude        NUMBER(9,6)   DEFAULT 41.3111 NOT NULL,
    longitude       NUMBER(9,6)   DEFAULT 69.2797 NOT NULL
);

CREATE TABLE venue_sections (
    section_id       NUMBER        PRIMARY KEY,
    venue_id         NUMBER        NOT NULL REFERENCES venues(venue_id) ON DELETE CASCADE,
    section_name     VARCHAR2(80)  NOT NULL,
    tier_code        VARCHAR2(20)  NOT NULL CHECK (tier_code IN ('VIP', 'LOWER', 'BALCONY')),
    price_multiplier NUMBER(5,2)   NOT NULL CHECK (price_multiplier > 0),
    color_hex        VARCHAR2(10)  NOT NULL,
    display_order    NUMBER(3)     NOT NULL CHECK (display_order > 0),
    CONSTRAINT uq_venue_section UNIQUE (venue_id, section_name)
);

CREATE TABLE seats (
    seat_id         NUMBER        PRIMARY KEY,
    venue_id        NUMBER        NOT NULL REFERENCES venues(venue_id) ON DELETE CASCADE,
    section_id      NUMBER        NOT NULL REFERENCES venue_sections(section_id) ON DELETE CASCADE,
    row_label       VARCHAR2(5)   NOT NULL,
    seat_number     NUMBER(4)     NOT NULL CHECK (seat_number > 0),
    x_pos           NUMBER(7,2)   NOT NULL,
    y_pos           NUMBER(7,2)   NOT NULL,
    is_accessible   NUMBER(1)     DEFAULT 0 NOT NULL CHECK (is_accessible IN (0, 1)),
    CONSTRAINT uq_seat_pos UNIQUE (venue_id, section_id, row_label, seat_number)
);

CREATE TABLE categories (
    category_id     NUMBER        PRIMARY KEY,
    slug            VARCHAR2(50)  NOT NULL UNIQUE,
    name            VARCHAR2(80)  NOT NULL UNIQUE,
    description     VARCHAR2(250) NOT NULL
);

CREATE TABLE events (
    event_id        NUMBER        PRIMARY KEY,
    event_code      VARCHAR2(20)  NOT NULL UNIQUE,
    title           VARCHAR2(200) NOT NULL,
    artist          VARCHAR2(150) NOT NULL,
    description     VARCHAR2(600) NOT NULL,
    venue_id        NUMBER        NOT NULL REFERENCES venues(venue_id),
    category_id     NUMBER        NOT NULL REFERENCES categories(category_id),
    organizer_id    NUMBER        NOT NULL REFERENCES users(user_id),
    event_date      VARCHAR2(30)  NOT NULL,
    doors_open      VARCHAR2(10)  NOT NULL,
    base_price      NUMBER(10)    NOT NULL CHECK (base_price > 0),
    service_fee     NUMBER(10)    DEFAULT 15000 NOT NULL CHECK (service_fee >= 0),
    poster_url      VARCHAR2(255) NOT NULL,
    is_featured     NUMBER(1)     DEFAULT 0 NOT NULL CHECK (is_featured IN (0, 1)),
    status          VARCHAR2(20)  DEFAULT 'ON_SALE' NOT NULL CHECK (status IN ('ON_SALE', 'SOLD_OUT', 'CANCELLED', 'COMPLETED')),
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE promo_codes (
    promo_id        NUMBER        PRIMARY KEY,
    code            VARCHAR2(30)  NOT NULL UNIQUE,
    discount_pct    NUMBER(3)     NOT NULL CHECK (discount_pct BETWEEN 1 AND 80),
    max_uses        NUMBER(6)     NOT NULL CHECK (max_uses > 0),
    used_count      NUMBER(6)     DEFAULT 0 NOT NULL,
    expires_at      DATE          NOT NULL,
    is_active       NUMBER(1)     DEFAULT 1 NOT NULL CHECK (is_active IN (0, 1)),
    CONSTRAINT chk_promo_usage CHECK (used_count >= 0 AND used_count <= max_uses)
);

CREATE TABLE orders (
    order_id          NUMBER        PRIMARY KEY,
    order_code        VARCHAR2(30)  NOT NULL UNIQUE,
    user_id           NUMBER        NOT NULL REFERENCES users(user_id),
    event_id          NUMBER        NOT NULL REFERENCES events(event_id),
    promo_id          NUMBER                 REFERENCES promo_codes(promo_id),
    subtotal_amount   NUMBER(12)    NOT NULL CHECK (subtotal_amount >= 0),
    discount_amount   NUMBER(12)    DEFAULT 0 NOT NULL CHECK (discount_amount >= 0),
    service_fee_total NUMBER(12)    DEFAULT 0 NOT NULL CHECK (service_fee_total >= 0),
    total_amount      NUMBER(12)    NOT NULL CHECK (total_amount >= 0),
    order_status      VARCHAR2(20)  DEFAULT 'CONFIRMED' NOT NULL CHECK (order_status IN ('CONFIRMED', 'PARTIAL_REFUND', 'REFUNDED', 'CANCELLED')),
    created_at        TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE tickets (
    ticket_id       NUMBER        PRIMARY KEY,
    ticket_code     VARCHAR2(30)  NOT NULL UNIQUE,
    order_id        NUMBER        NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id),
    seat_id         NUMBER        NOT NULL REFERENCES seats(seat_id),
    holder_name     VARCHAR2(120) NOT NULL,
    price_paid      NUMBER(10)    NOT NULL CHECK (price_paid >= 0),
    ticket_status   VARCHAR2(20)  DEFAULT 'VALID' NOT NULL CHECK (ticket_status IN ('VALID', 'USED', 'REFUNDED')),
    checked_in_at   TIMESTAMP,
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE reviews (
    review_id       NUMBER        PRIMARY KEY,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    rating          NUMBER(1)     NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment_text    VARCHAR2(500) NOT NULL,
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT uq_user_event_review UNIQUE (user_id, event_id)
);

CREATE TABLE audit_logs (
    log_id          NUMBER        PRIMARY KEY,
    table_name      VARCHAR2(40)  NOT NULL,
    record_id       NUMBER        NOT NULL,
    action_type     VARCHAR2(40)  NOT NULL,
    actor_user_id   NUMBER                 REFERENCES users(user_id),
    summary         VARCHAR2(400) NOT NULL,
    logged_at       TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE saved_events (
    user_id         NUMBER        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    saved_at        TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT pk_saved_events PRIMARY KEY (user_id, event_id)
);

CREATE TABLE addons (
    addon_id        NUMBER        PRIMARY KEY,
    addon_code      VARCHAR2(20)  NOT NULL UNIQUE,
    name            VARCHAR2(120) NOT NULL,
    description     VARCHAR2(300) NOT NULL,
    price           NUMBER(10)    NOT NULL CHECK (price >= 0),
    category        VARCHAR2(20)  NOT NULL CHECK (category IN ('PARKING', 'ENTRY', 'MERCH', 'LOUNGE'))
);

CREATE TABLE order_addons (
    order_id        NUMBER        NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    addon_id        NUMBER        NOT NULL REFERENCES addons(addon_id),
    quantity        NUMBER(3)     DEFAULT 1 NOT NULL CHECK (quantity > 0),
    unit_price      NUMBER(10)    NOT NULL CHECK (unit_price >= 0),
    CONSTRAINT pk_order_addons PRIMARY KEY (order_id, addon_id)
);

-- 15. SEAT_HOLDS (Real-Time 5-Minute WebSocket Concurrency Lock)
CREATE TABLE seat_holds (
    hold_id         NUMBER        PRIMARY KEY,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    seat_id         NUMBER        NOT NULL REFERENCES seats(seat_id)   ON DELETE CASCADE,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id)   ON DELETE CASCADE,
    expires_at      TIMESTAMP     NOT NULL,
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT uq_seat_hold_active UNIQUE (event_id, seat_id)
);

-- 16. RESALE_LISTINGS (Verified Fan-to-Fan P2P Resale Exchange)
CREATE TABLE resale_listings (
    listing_id      NUMBER        PRIMARY KEY,
    ticket_id       NUMBER        NOT NULL UNIQUE REFERENCES tickets(ticket_id) ON DELETE CASCADE,
    seller_id       NUMBER        NOT NULL REFERENCES users(user_id),
    event_id        NUMBER        NOT NULL REFERENCES events(event_id),
    original_price  NUMBER(10)    NOT NULL CHECK (original_price > 0),
    asking_price    NUMBER(10)    NOT NULL CHECK (asking_price > 0),
    status          VARCHAR2(20)  DEFAULT 'ACTIVE' NOT NULL CHECK (status IN ('ACTIVE', 'SOLD', 'CANCELLED')),
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    sold_at         TIMESTAMP
);

-- 17. SPLIT_GROUPS & 18. SPLIT_SHARES (Group Split-Bill Multi-User ACID)
CREATE TABLE split_groups (
    split_id          NUMBER        PRIMARY KEY,
    split_code        VARCHAR2(25)  NOT NULL UNIQUE,
    event_id          NUMBER        NOT NULL REFERENCES events(event_id),
    organizer_user_id NUMBER        NOT NULL REFERENCES users(user_id),
    total_amount      NUMBER(12)    NOT NULL CHECK (total_amount >= 0),
    status            VARCHAR2(20)  DEFAULT 'PENDING' NOT NULL CHECK (status IN ('PENDING', 'COMPLETED', 'CANCELLED')),
    created_at        TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

CREATE TABLE split_shares (
    share_id        NUMBER        PRIMARY KEY,
    split_id        NUMBER        NOT NULL REFERENCES split_groups(split_id) ON DELETE CASCADE,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id),
    seat_id         NUMBER        NOT NULL REFERENCES seats(seat_id),
    amount_due      NUMBER(10)    NOT NULL CHECK (amount_due > 0),
    status          VARCHAR2(20)  DEFAULT 'PENDING' NOT NULL CHECK (status IN ('PENDING', 'PAID', 'DECLINED')),
    paid_at         TIMESTAMP,
    CONSTRAINT uq_split_seat UNIQUE (split_id, seat_id)
);

-- 19. NOTIFICATIONS (Live User Inbox & Bell Alerts)
CREATE TABLE notifications (
    notif_id        NUMBER        PRIMARY KEY,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    kind            VARCHAR2(25)  NOT NULL CHECK (kind IN ('SPLIT_INVITE', 'WAITLIST_OPEN', 'RESALE_SOLD', 'SEAT_UPGRADED', 'LOYALTY_REWARD', 'SYSTEM')),
    title           VARCHAR2(160) NOT NULL,
    body            VARCHAR2(500) NOT NULL,
    ref_id          NUMBER,
    is_read         NUMBER(1)     DEFAULT 0 NOT NULL CHECK (is_read IN (0, 1)),
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

-- 20. EVENT_WAITLIST (High-Demand FIFO Queue Auto-Notified by Refund Trigger)
CREATE TABLE event_waitlist (
    waitlist_id     NUMBER        PRIMARY KEY,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id)   ON DELETE CASCADE,
    tier_code       VARCHAR2(20)  NOT NULL CHECK (tier_code IN ('ANY', 'VIP', 'LOWER', 'BALCONY')),
    status          VARCHAR2(20)  DEFAULT 'WAITING' NOT NULL CHECK (status IN ('WAITING', 'NOTIFIED', 'FULFILLED')),
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
    CONSTRAINT uq_waitlist_entry UNIQUE (event_id, user_id, tier_code)
);

-- 21. LOYALTY_LEDGER (Bronze / Silver / Gold Points & Cashback Ledger)
CREATE TABLE loyalty_ledger (
    entry_id        NUMBER        PRIMARY KEY,
    user_id         NUMBER        NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    points_delta    NUMBER(8)     NOT NULL,
    reason          VARCHAR2(250) NOT NULL,
    order_id        NUMBER                 REFERENCES orders(order_id) ON DELETE SET NULL,
    created_at      TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL
);

-- 22. EVENT_SCHEDULE (Normalized Show Timeline & Setlist per Event)
CREATE TABLE event_schedule (
    schedule_id     NUMBER        PRIMARY KEY,
    event_id        NUMBER        NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
    slot_time       VARCHAR2(15)  NOT NULL,
    title           VARCHAR2(160) NOT NULL,
    detail          VARCHAR2(400) NOT NULL,
    display_order   NUMBER(3)     DEFAULT 1 NOT NULL
);

-- Performance Indexes (matching SQLite EXPLAIN QUERY PLAN coverage)
CREATE INDEX idx_seats_venue_section ON seats(venue_id, section_id);
CREATE INDEX idx_orders_event        ON orders(event_id, user_id);
CREATE INDEX idx_tickets_event_seat  ON tickets(event_id, seat_id, ticket_status);
CREATE INDEX idx_seat_holds_event    ON seat_holds(event_id, expires_at);
CREATE INDEX idx_resale_active       ON resale_listings(event_id, status);
CREATE INDEX idx_notif_user          ON notifications(user_id, is_read, created_at);
CREATE INDEX idx_loyalty_user        ON loyalty_ledger(user_id);

-- ----------------------------------------------------------------------------
-- 3. VIEWS (4 Reporting, Seat Map & Restricted Consumer Views)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_event_catalog AS
SELECT
    e.event_id, e.event_code, e.title, e.artist, e.event_date, e.base_price, e.status,
    v.name AS venue_name, v.district AS venue_district,
    c.name AS category_name, u.full_name AS organizer_name,
    (SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id) AS total_seats,
    (SELECT COUNT(*) FROM tickets t WHERE t.event_id = e.event_id AND t.ticket_status IN ('VALID','USED')) AS sold_seats,
    (SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id) -
    (SELECT COUNT(*) FROM tickets t WHERE t.event_id = e.event_id AND t.ticket_status IN ('VALID','USED')) AS seats_left,
    ROUND(NVL((SELECT AVG(r.rating) FROM reviews r WHERE r.event_id = e.event_id), 0), 1) AS avg_rating
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
JOIN users u ON u.user_id = e.organizer_id;

CREATE OR REPLACE VIEW vw_organizer_revenue AS
SELECT
    e.event_id, e.event_code, e.title, e.status,
    v.name AS venue_name, c.name AS category_name, u.full_name AS organizer_name,
    COUNT(CASE WHEN t.ticket_status IN ('VALID','USED') THEN 1 END) AS active_tickets_sold,
    COUNT(CASE WHEN t.ticket_status = 'REFUNDED' THEN 1 END) AS refunded_tickets,
    NVL(SUM(CASE WHEN t.ticket_status IN ('VALID','USED') THEN t.price_paid ELSE 0 END), 0) AS net_ticket_revenue,
    ROUND(100 * COUNT(CASE WHEN t.ticket_status IN ('VALID','USED') THEN 1 END) /
          NULLIF((SELECT COUNT(*) FROM seats s WHERE s.venue_id = e.venue_id), 0), 1) AS occupancy_pct
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
JOIN users u ON u.user_id = e.organizer_id
LEFT JOIN tickets t ON t.event_id = e.event_id
GROUP BY e.event_id, e.event_code, e.title, e.status, v.name, c.name, u.full_name;

CREATE OR REPLACE VIEW vw_seat_availability AS
SELECT
    e.event_id, s.seat_id, vs.section_name, vs.tier_code, s.row_label, s.seat_number,
    ROUND(e.base_price * vs.price_multiplier) AS seat_price,
    CASE WHEN EXISTS (
        SELECT 1 FROM tickets t
        WHERE t.event_id = e.event_id AND t.seat_id = s.seat_id AND t.ticket_status IN ('VALID','USED')
    ) THEN 'SOLD' ELSE 'AVAILABLE' END AS seat_status
FROM events e
JOIN seats s ON s.venue_id = e.venue_id
JOIN venue_sections vs ON vs.section_id = s.section_id;

CREATE OR REPLACE VIEW vw_customer_public_events AS
SELECT event_id, event_code, title, artist, event_date, venue_name, category_name, base_price, seats_left, avg_rating, status
FROM vw_event_catalog
WHERE status IN ('ON_SALE', 'SOLD_OUT');

-- ----------------------------------------------------------------------------
-- 4. PL/SQL TRIGGERS (8 Automated Business Rule & Audit Triggers)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE TRIGGER trg_prevent_double_seat_booking
BEFORE INSERT ON tickets
FOR EACH ROW
WHEN (NEW.ticket_status IN ('VALID', 'USED'))
DECLARE
    v_cnt NUMBER;
BEGIN
    SELECT COUNT(*) INTO v_cnt
    FROM tickets
    WHERE event_id = :NEW.event_id
      AND seat_id = :NEW.seat_id
      AND ticket_status IN ('VALID', 'USED');
    IF v_cnt > 0 THEN
        RAISE_APPLICATION_ERROR(-20001, 'TRIGGER BLOCKED: Seat is already booked for this event.');
    END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_prevent_cancelled_event_order
BEFORE INSERT ON orders
FOR EACH ROW
DECLARE
    v_status VARCHAR2(20);
BEGIN
    SELECT status INTO v_status FROM events WHERE event_id = :NEW.event_id;
    IF v_status IN ('CANCELLED', 'COMPLETED') THEN
        RAISE_APPLICATION_ERROR(-20002, 'TRIGGER BLOCKED: Cannot book tickets for CANCELLED or COMPLETED event.');
    END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_prevent_promo_overuse
BEFORE INSERT ON orders
FOR EACH ROW
WHEN (NEW.promo_id IS NOT NULL)
DECLARE
    v_active NUMBER; v_used NUMBER; v_max NUMBER; v_exp DATE;
BEGIN
    SELECT is_active, used_count, max_uses, expires_at
    INTO v_active, v_used, v_max, v_exp
    FROM promo_codes WHERE promo_id = :NEW.promo_id;
    IF v_active = 0 OR v_used >= v_max OR v_exp < TRUNC(SYSDATE) THEN
        RAISE_APPLICATION_ERROR(-20003, 'TRIGGER BLOCKED: Promo code is inactive, expired, or exhausted.');
    END IF;
END;
/

CREATE OR REPLACE TRIGGER trg_promo_increment_usage
AFTER INSERT ON orders
FOR EACH ROW
WHEN (NEW.promo_id IS NOT NULL)
BEGIN
    UPDATE promo_codes SET used_count = used_count + 1 WHERE promo_id = :NEW.promo_id;
    INSERT INTO audit_logs (log_id, table_name, record_id, action_type, actor_user_id, summary)
    VALUES (seq_audit_logs.NEXTVAL, 'promo_codes', :NEW.promo_id, 'PROMO_REDEEMED', :NEW.user_id,
            'Order ' || :NEW.order_code || ' redeemed promo #' || :NEW.promo_id);
END;
/

CREATE OR REPLACE TRIGGER trg_ticket_booking_audit
AFTER INSERT ON tickets
FOR EACH ROW
DECLARE
    v_uid NUMBER;
BEGIN
    SELECT user_id INTO v_uid FROM orders WHERE order_id = :NEW.order_id;
    INSERT INTO audit_logs (log_id, table_name, record_id, action_type, actor_user_id, summary)
    VALUES (seq_audit_logs.NEXTVAL, 'tickets', :NEW.ticket_id, 'TICKET_ISSUED', v_uid,
            'Issued ' || :NEW.ticket_code || ' for event #' || :NEW.event_id || ' seat #' || :NEW.seat_id);
END;
/

CREATE OR REPLACE TRIGGER trg_ticket_refund_audit
AFTER UPDATE OF ticket_status ON tickets
FOR EACH ROW
WHEN (NEW.ticket_status = 'REFUNDED' AND OLD.ticket_status != 'REFUNDED')
DECLARE
    v_uid NUMBER;
BEGIN
    SELECT user_id INTO v_uid FROM orders WHERE order_id = :NEW.order_id;
    INSERT INTO audit_logs (log_id, table_name, record_id, action_type, actor_user_id, summary)
    VALUES (seq_audit_logs.NEXTVAL, 'tickets', :NEW.ticket_id, 'TICKET_REFUNDED', v_uid,
            'Refunded ' || :NEW.ticket_code || ' (' || :NEW.price_paid || ' UZS) — seat released');
END;
/

-- TRIGGER 7: Anti-Scalper Price Cap on Fan-to-Fan Resale Exchange (Max 120% Face Value)
CREATE OR REPLACE TRIGGER trg_resale_anti_scalper
BEFORE INSERT ON resale_listings
FOR EACH ROW
BEGIN
    IF :NEW.asking_price > ROUND(:NEW.original_price * 1.20) THEN
        RAISE_APPLICATION_ERROR(-20004, 'TRIGGER BLOCKED: Resale asking price exceeds 120% anti-scalper ceiling.');
    END IF;
END;
/

-- TRIGGER 8: Auto-Notify Earliest Waitlist Member When Any Ticket Is Refunded
CREATE OR REPLACE TRIGGER trg_waitlist_notify_on_refund
AFTER UPDATE OF ticket_status ON tickets
FOR EACH ROW
WHEN (NEW.ticket_status = 'REFUNDED' AND OLD.ticket_status != 'REFUNDED')
DECLARE
    v_wl_id    NUMBER;
    v_wl_uid   NUMBER;
    v_ev_title VARCHAR2(200);
BEGIN
    UPDATE resale_listings
    SET status = 'CANCELLED'
    WHERE ticket_id = :NEW.ticket_id AND status = 'ACTIVE';

    BEGIN
        SELECT waitlist_id, user_id
        INTO v_wl_id, v_wl_uid
        FROM (
            SELECT waitlist_id, user_id
            FROM event_waitlist
            WHERE event_id = :NEW.event_id AND status = 'WAITING'
            ORDER BY waitlist_id ASC
        )
        WHERE ROWNUM = 1;

        SELECT title INTO v_ev_title FROM events WHERE event_id = :NEW.event_id;

        INSERT INTO notifications (notif_id, user_id, kind, title, body, ref_id)
        VALUES (
            seq_notifications.NEXTVAL,
            v_wl_uid,
            'WAITLIST_OPEN',
            'Seat Just Opened Up',
            'A refunded seat is now available for ' || v_ev_title || '. Book before it sells out.',
            :NEW.event_id
        );

        UPDATE event_waitlist SET status = 'NOTIFIED' WHERE waitlist_id = v_wl_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            NULL;
    END;
END;
/

-- ----------------------------------------------------------------------------
-- 5. ACID TRANSACTION EXAMPLES (SAVEPOINT / ROLLBACK TO / COMMIT)
-- ----------------------------------------------------------------------------
-- Scenario A: Atomic Multi-Seat Checkout with Promo & Wallet Deduction
/*
DECLARE
    v_order_id NUMBER := seq_orders.NEXTVAL;
BEGIN
    INSERT INTO orders (order_id, order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
    VALUES (v_order_id, 'ORD-APEX-9001', 4, 1, 1, 792000, 158400, 30000, 663600);

    INSERT INTO tickets (ticket_id, ticket_code, order_id, event_id, seat_id, holder_name, price_paid)
    VALUES (seq_tickets.NEXTVAL, 'SP-APEX-1', v_order_id, 1, 24, 'Azizbek Tursunov', 316800);

    SAVEPOINT sp_seats_locked;

    UPDATE users SET wallet_balance = wallet_balance - 663600 WHERE user_id = 4;
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK TO sp_seats_locked;
        ROLLBACK;
        RAISE;
END;
/
*/

-- Scenario B: Atomic Partial Refund & Seat Release with SAVEPOINT
/*
BEGIN
    SAVEPOINT sp_before_refund;
    UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = 1 AND ticket_status = 'VALID';
    UPDATE users SET wallet_balance = wallet_balance + (SELECT price_paid FROM tickets WHERE ticket_id = 1) WHERE user_id = 4;
    COMMIT;
EXCEPTION
    WHEN OTHERS THEN
        ROLLBACK TO sp_before_refund;
        RAISE;
END;
/
*/
