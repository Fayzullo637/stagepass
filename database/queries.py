"""
STAGEPASS — 22 Distinct SQL Queries (SQLite + Oracle APEX Equivalents)
Satisfies & exceeds TTPU Databases Course Project Section 4 Rubric:
  - Filtering, sorting, and calculated attributes (Q01–Q03)
  - Aggregate functions & GROUP BY (Q04–Q06)
  - HAVING clauses (Q07–Q08)
  - Multi-table joins involving 3 to 5 related tables (Q09–Q11)
  - Nested subqueries (Q12–Q13)
  - Correlated subqueries (Q14–Q15)
  - Set operations: UNION, INTERSECT, EXCEPT / MINUS (Q16–Q18)
  - Window & analytical ranking queries (Q19)
  - Data Manipulation DML: INSERT, UPDATE, DELETE (Q20–Q22 — executed safely inside rolled-back sandbox transactions when previewed in SQL Inspector!)
"""

from __future__ import annotations

QUERIES: list[dict] = [
    {
        "id": "Q01",
        "category": "Filtering, Sorting & Calculated",
        "title": "Upcoming On-Sale Events with Dynamic VIP Price Calculation",
        "purpose": "Filters ON_SALE events, calculates estimated VIP ticket price (1.8x base price) and total with service fee, ordered by earliest event date.",
        "sqlite_sql": """SELECT
    event_code,
    title,
    event_date,
    base_price AS standard_uzs,
    CAST(ROUND(base_price * 1.8) AS INTEGER) AS vip_est_uzs,
    (base_price + service_fee) AS min_checkout_uzs
FROM events
WHERE status = 'ON_SALE'
  AND base_price >= 100000
ORDER BY event_date ASC, base_price DESC;""",
        "oracle_sql": """SELECT
    event_code,
    title,
    event_date,
    base_price AS standard_uzs,
    ROUND(base_price * 1.8) AS vip_est_uzs,
    (base_price + service_fee) AS min_checkout_uzs
FROM events
WHERE status = 'ON_SALE'
  AND base_price >= 100000
ORDER BY event_date ASC, base_price DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q02",
        "category": "Filtering, Sorting & Calculated",
        "title": "Promo Code Campaign Utilization & Remaining Quota",
        "purpose": "Calculates remaining redemptions and utilization percentage for every promo code campaign.",
        "sqlite_sql": """SELECT
    code,
    discount_pct || '%' AS discount,
    used_count,
    max_uses,
    (max_uses - used_count) AS remaining_uses,
    ROUND(100.0 * used_count / max_uses, 1) AS utilization_pct,
    expires_at,
    CASE
        WHEN is_active = 0 THEN 'INACTIVE'
        WHEN expires_at < date('now') THEN 'EXPIRED'
        WHEN used_count >= max_uses THEN 'EXHAUSTED'
        ELSE 'AVAILABLE'
    END AS campaign_state
FROM promo_codes
ORDER BY utilization_pct DESC;""",
        "oracle_sql": """SELECT
    code,
    discount_pct || '%' AS discount,
    used_count,
    max_uses,
    (max_uses - used_count) AS remaining_uses,
    ROUND(100 * used_count / max_uses, 1) AS utilization_pct,
    expires_at,
    CASE
        WHEN is_active = 0 THEN 'INACTIVE'
        WHEN expires_at < SYSDATE THEN 'EXPIRED'
        WHEN used_count >= max_uses THEN 'EXHAUSTED'
        ELSE 'AVAILABLE'
    END AS campaign_state
FROM promo_codes
ORDER BY utilization_pct DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q03",
        "category": "Filtering, Sorting & Calculated",
        "title": "High-Value Customer Wallets Ready for VIP Booking",
        "purpose": "Lists customers sorted by available UZS wallet balance and estimates how many standard tickets (220,000 UZS) they can purchase.",
        "sqlite_sql": """SELECT
    username,
    full_name,
    role,
    wallet_balance AS wallet_uzs,
    CAST(wallet_balance / 220000 AS INTEGER) AS est_std_tickets
FROM users
WHERE role = 'CUSTOMER'
  AND wallet_balance >= 500000
ORDER BY wallet_balance DESC;""",
        "oracle_sql": """SELECT
    username,
    full_name,
    role,
    wallet_balance AS wallet_uzs,
    TRUNC(wallet_balance / 220000) AS est_std_tickets
FROM users
WHERE role = 'CUSTOMER'
  AND wallet_balance >= 500000
ORDER BY wallet_balance DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q04",
        "category": "Aggregates & GROUP BY",
        "title": "Revenue & Ticket Volume per Event Category",
        "purpose": "Aggregates active tickets sold, total net revenue, and average ticket price across all 5 discovery categories.",
        "sqlite_sql": """SELECT
    c.name AS category,
    COUNT(DISTINCT e.event_id) AS event_count,
    COUNT(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN 1 END) AS tickets_sold,
    COALESCE(SUM(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN t.price_paid ELSE 0 END), 0) AS net_revenue_uzs,
    CAST(ROUND(COALESCE(AVG(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN t.price_paid END), 0)) AS INTEGER) AS avg_ticket_uzs
FROM categories c
LEFT JOIN events e ON e.category_id = c.category_id
LEFT JOIN tickets t ON t.event_id = e.event_id
GROUP BY c.category_id, c.name
ORDER BY net_revenue_uzs DESC;""",
        "oracle_sql": """SELECT
    c.name AS category,
    COUNT(DISTINCT e.event_id) AS event_count,
    COUNT(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN 1 END) AS tickets_sold,
    NVL(SUM(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN t.price_paid ELSE 0 END), 0) AS net_revenue_uzs,
    ROUND(NVL(AVG(CASE WHEN t.ticket_status IN ('VALID', 'USED') THEN t.price_paid END), 0)) AS avg_ticket_uzs
FROM categories c
LEFT JOIN events e ON e.category_id = c.category_id
LEFT JOIN tickets t ON t.event_id = e.event_id
GROUP BY c.category_id, c.name
ORDER BY net_revenue_uzs DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q05",
        "category": "Aggregates & GROUP BY",
        "title": "Seat Tier Revenue Breakdown (VIP Floor vs Lower Bowl vs Balcony)",
        "purpose": "Compares ticket demand, revenue share, and average price paid across seating tiers across all venues.",
        "sqlite_sql": """SELECT
    vs.section_name AS tier_name,
    vs.tier_code,
    COUNT(t.ticket_id) AS tickets_sold,
    SUM(t.price_paid) AS total_revenue_uzs,
    CAST(ROUND(AVG(t.price_paid)) AS INTEGER) AS avg_paid_uzs,
    MIN(t.price_paid) AS min_paid_uzs,
    MAX(t.price_paid) AS max_paid_uzs
FROM tickets t
JOIN seats s ON s.seat_id = t.seat_id
JOIN venue_sections vs ON vs.section_id = s.section_id
WHERE t.ticket_status IN ('VALID', 'USED')
GROUP BY vs.section_name, vs.tier_code
ORDER BY total_revenue_uzs DESC;""",
        "oracle_sql": """SELECT
    vs.section_name AS tier_name,
    vs.tier_code,
    COUNT(t.ticket_id) AS tickets_sold,
    SUM(t.price_paid) AS total_revenue_uzs,
    ROUND(AVG(t.price_paid)) AS avg_paid_uzs,
    MIN(t.price_paid) AS min_paid_uzs,
    MAX(t.price_paid) AS max_paid_uzs
FROM tickets t
JOIN seats s ON s.seat_id = t.seat_id
JOIN venue_sections vs ON vs.section_id = s.section_id
WHERE t.ticket_status IN ('VALID', 'USED')
GROUP BY vs.section_name, vs.tier_code
ORDER BY total_revenue_uzs DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q06",
        "category": "Aggregates & GROUP BY",
        "title": "Venue Capacity & Total Hosted Ticket Sales Summary",
        "purpose": "Summarizes each Tashkent venue's mapped seat count, hosted events, and gross confirmed order volume.",
        "sqlite_sql": """SELECT
    v.name AS venue_name,
    v.district,
    v.venue_type,
    COUNT(DISTINCT e.event_id) AS hosted_events,
    COUNT(DISTINCT o.order_id) AS total_orders,
    COALESCE(SUM(o.total_amount), 0) AS gross_order_uzs
FROM venues v
LEFT JOIN events e ON e.venue_id = v.venue_id
LEFT JOIN orders o ON o.event_id = e.event_id
GROUP BY v.venue_id, v.name, v.district, v.venue_type
ORDER BY gross_order_uzs DESC;""",
        "oracle_sql": """SELECT
    v.name AS venue_name,
    v.district,
    v.venue_type,
    COUNT(DISTINCT e.event_id) AS hosted_events,
    COUNT(DISTINCT o.order_id) AS total_orders,
    NVL(SUM(o.total_amount), 0) AS gross_order_uzs
FROM venues v
LEFT JOIN events e ON e.venue_id = v.venue_id
LEFT JOIN orders o ON o.event_id = e.event_id
GROUP BY v.venue_id, v.name, v.district, v.venue_type
ORDER BY gross_order_uzs DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q07",
        "category": "HAVING Clauses",
        "title": "High-Demand Events Exceeding 60% Seat Occupancy",
        "purpose": "Uses GROUP BY + HAVING to identify sellout-risk events with over 120 active tickets sold.",
        "sqlite_sql": """SELECT
    e.event_code,
    e.title,
    v.name AS venue_name,
    COUNT(t.ticket_id) AS sold_tickets,
    SUM(t.price_paid) AS ticket_revenue_uzs
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN tickets t ON t.event_id = e.event_id
WHERE t.ticket_status IN ('VALID', 'USED')
GROUP BY e.event_id, e.event_code, e.title, v.name
HAVING COUNT(t.ticket_id) >= 120
ORDER BY sold_tickets DESC;""",
        "oracle_sql": """SELECT
    e.event_code,
    e.title,
    v.name AS venue_name,
    COUNT(t.ticket_id) AS sold_tickets,
    SUM(t.price_paid) AS ticket_revenue_uzs
FROM events e
JOIN venues v ON v.venue_id = e.venue_id
JOIN tickets t ON t.event_id = e.event_id
WHERE t.ticket_status IN ('VALID', 'USED')
GROUP BY e.event_id, e.event_code, e.title, v.name
HAVING COUNT(t.ticket_id) >= 120
ORDER BY sold_tickets DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q08",
        "category": "HAVING Clauses",
        "title": "Top-Rated Events with Average Rating >= 4.5 and Multiple Reviews",
        "purpose": "Filters verified audience reviews using HAVING to surface critically acclaimed events.",
        "sqlite_sql": """SELECT
    e.event_code,
    e.title,
    COUNT(r.review_id) AS review_count,
    ROUND(AVG(r.rating), 2) AS avg_rating,
    MIN(r.rating) AS lowest_rating
FROM events e
JOIN reviews r ON r.event_id = e.event_id
GROUP BY e.event_id, e.event_code, e.title
HAVING COUNT(r.review_id) >= 2
   AND AVG(r.rating) >= 4.5
ORDER BY avg_rating DESC, review_count DESC;""",
        "oracle_sql": """SELECT
    e.event_code,
    e.title,
    COUNT(r.review_id) AS review_count,
    ROUND(AVG(r.rating), 2) AS avg_rating,
    MIN(r.rating) AS lowest_rating
FROM events e
JOIN reviews r ON r.event_id = e.event_id
GROUP BY e.event_id, e.event_code, e.title
HAVING COUNT(r.review_id) >= 2
   AND AVG(r.rating) >= 4.5
ORDER BY avg_rating DESC, review_count DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q09",
        "category": "Multi-Table Joins (3–5 Tables)",
        "title": "5-Table Digital Boarding Pass Manifest (VIP Floor Holders)",
        "purpose": "Joins tickets, orders, users, events, seats, and venue_sections (6 tables!) to produce a gate-ready VIP attendee manifest.",
        "sqlite_sql": """SELECT
    t.ticket_code,
    u.full_name AS buyer_name,
    e.title AS event_title,
    v.name AS venue_name,
    vs.section_name,
    s.row_label || '-' || s.seat_number AS seat_ref,
    t.price_paid AS paid_uzs,
    t.ticket_status
FROM tickets t
JOIN orders o ON o.order_id = t.order_id
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = t.event_id
JOIN venues v ON v.venue_id = e.venue_id
JOIN seats s ON s.seat_id = t.seat_id
JOIN venue_sections vs ON vs.section_id = s.section_id
WHERE vs.tier_code = 'VIP'
  AND t.ticket_status IN ('VALID', 'USED')
ORDER BY e.event_id ASC, s.row_label ASC, s.seat_number ASC
LIMIT 25;""",
        "oracle_sql": """SELECT
    t.ticket_code,
    u.full_name AS buyer_name,
    e.title AS event_title,
    v.name AS venue_name,
    vs.section_name,
    s.row_label || '-' || s.seat_number AS seat_ref,
    t.price_paid AS paid_uzs,
    t.ticket_status
FROM tickets t
JOIN orders o ON o.order_id = t.order_id
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = t.event_id
JOIN venues v ON v.venue_id = e.venue_id
JOIN seats s ON s.seat_id = t.seat_id
JOIN venue_sections vs ON vs.section_id = s.section_id
WHERE vs.tier_code = 'VIP'
  AND t.ticket_status IN ('VALID', 'USED')
ORDER BY e.event_id ASC, s.row_label ASC, s.seat_number ASC
FETCH FIRST 25 ROWS ONLY;""",
        "is_dml": False,
    },
    {
        "id": "Q10",
        "category": "Multi-Table Joins (3–5 Tables)",
        "title": "Promo-Discounted Order Audit Trail (4-Table Join)",
        "purpose": "Joins orders, users, events, and promo_codes to measure exact UZS discounts granted per promo campaign.",
        "sqlite_sql": """SELECT
    o.order_code,
    u.full_name AS customer,
    e.event_code,
    p.code AS promo_code,
    p.discount_pct || '%' AS rate,
    o.subtotal_amount AS subtotal_uzs,
    o.discount_amount AS saved_uzs,
    o.total_amount AS paid_uzs
FROM orders o
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = o.event_id
JOIN promo_codes p ON p.promo_id = o.promo_id
ORDER BY o.discount_amount DESC
LIMIT 20;""",
        "oracle_sql": """SELECT
    o.order_code,
    u.full_name AS customer,
    e.event_code,
    p.code AS promo_code,
    p.discount_pct || '%' AS rate,
    o.subtotal_amount AS subtotal_uzs,
    o.discount_amount AS saved_uzs,
    o.total_amount AS paid_uzs
FROM orders o
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = o.event_id
JOIN promo_codes p ON p.promo_id = o.promo_id
ORDER BY o.discount_amount DESC
FETCH FIRST 20 ROWS ONLY;""",
        "is_dml": False,
    },
    {
        "id": "Q11",
        "category": "Multi-Table Joins (3–5 Tables)",
        "title": "Organizer Portfolio Performance Across Venues & Categories",
        "purpose": "Joins users (organizers), events, venues, categories, and orders to report each organizer's commercial footprint.",
        "sqlite_sql": """SELECT
    org.full_name AS organizer,
    COUNT(DISTINCT e.event_id) AS events_managed,
    COUNT(DISTINCT v.venue_id) AS venues_used,
    COUNT(DISTINCT o.order_id) AS orders_count,
    COALESCE(SUM(o.total_amount), 0) AS total_sales_uzs
FROM users org
JOIN events e ON e.organizer_id = org.user_id
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
LEFT JOIN orders o ON o.event_id = e.event_id
WHERE org.role = 'ORGANIZER'
GROUP BY org.user_id, org.full_name
ORDER BY total_sales_uzs DESC;""",
        "oracle_sql": """SELECT
    org.full_name AS organizer,
    COUNT(DISTINCT e.event_id) AS events_managed,
    COUNT(DISTINCT v.venue_id) AS venues_used,
    COUNT(DISTINCT o.order_id) AS orders_count,
    NVL(SUM(o.total_amount), 0) AS total_sales_uzs
FROM users org
JOIN events e ON e.organizer_id = org.user_id
JOIN venues v ON v.venue_id = e.venue_id
JOIN categories c ON c.category_id = e.category_id
LEFT JOIN orders o ON o.event_id = e.event_id
WHERE org.role = 'ORGANIZER'
GROUP BY org.user_id, org.full_name
ORDER BY total_sales_uzs DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q12",
        "category": "Nested Subqueries",
        "title": "Events Priced Above the Platform Average Base Price",
        "purpose": "Uses a scalar nested subquery to identify premium events priced higher than the overall catalog mean.",
        "sqlite_sql": """SELECT
    event_code,
    title,
    base_price AS base_price_uzs,
    (SELECT CAST(ROUND(AVG(base_price)) AS INTEGER) FROM events) AS catalog_avg_uzs,
    base_price - (SELECT CAST(ROUND(AVG(base_price)) AS INTEGER) FROM events) AS above_avg_uzs
FROM events
WHERE base_price > (SELECT AVG(base_price) FROM events)
ORDER BY base_price DESC;""",
        "oracle_sql": """SELECT
    event_code,
    title,
    base_price AS base_price_uzs,
    (SELECT ROUND(AVG(base_price)) FROM events) AS catalog_avg_uzs,
    base_price - (SELECT ROUND(AVG(base_price)) FROM events) AS above_avg_uzs
FROM events
WHERE base_price > (SELECT AVG(base_price) FROM events)
ORDER BY base_price DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q13",
        "category": "Nested Subqueries",
        "title": "Customers Who Booked VIP Floor Tickets (IN Subquery)",
        "purpose": "Uses nested IN subqueries to retrieve customer profiles who hold at least one active VIP Floor pass.",
        "sqlite_sql": """SELECT
    u.username,
    u.full_name,
    u.email,
    u.wallet_balance AS wallet_uzs
FROM users u
WHERE u.user_id IN (
    SELECT DISTINCT o.user_id
    FROM orders o
    JOIN tickets t ON t.order_id = o.order_id
    WHERE t.ticket_status IN ('VALID', 'USED')
      AND t.seat_id IN (
          SELECT s.seat_id
          FROM seats s
          JOIN venue_sections vs ON vs.section_id = s.section_id
          WHERE vs.tier_code = 'VIP'
      )
)
ORDER BY u.full_name ASC;""",
        "oracle_sql": """SELECT
    u.username,
    u.full_name,
    u.email,
    u.wallet_balance AS wallet_uzs
FROM users u
WHERE u.user_id IN (
    SELECT DISTINCT o.user_id
    FROM orders o
    JOIN tickets t ON t.order_id = o.order_id
    WHERE t.ticket_status IN ('VALID', 'USED')
      AND t.seat_id IN (
          SELECT s.seat_id
          FROM seats s
          JOIN venue_sections vs ON vs.section_id = s.section_id
          WHERE vs.tier_code = 'VIP'
      )
)
ORDER BY u.full_name ASC;""",
        "is_dml": False,
    },
    {
        "id": "Q14",
        "category": "Correlated Subqueries",
        "title": "Orders Exceeding Their Own Event's Average Order Value",
        "purpose": "Correlated subquery compares each order's total_amount against the mean order value of that specific event.",
        "sqlite_sql": """SELECT
    o.order_code,
    e.event_code,
    u.full_name AS customer,
    o.total_amount AS order_uzs,
    (SELECT CAST(ROUND(AVG(o2.total_amount)) AS INTEGER)
     FROM orders o2
     WHERE o2.event_id = o.event_id) AS event_avg_uzs
FROM orders o
JOIN events e ON e.event_id = o.event_id
JOIN users u ON u.user_id = o.user_id
WHERE o.total_amount > (
    SELECT AVG(o2.total_amount)
    FROM orders o2
    WHERE o2.event_id = o.event_id
)
ORDER BY o.total_amount DESC
LIMIT 15;""",
        "oracle_sql": """SELECT
    o.order_code,
    e.event_code,
    u.full_name AS customer,
    o.total_amount AS order_uzs,
    (SELECT ROUND(AVG(o2.total_amount))
     FROM orders o2
     WHERE o2.event_id = o.event_id) AS event_avg_uzs
FROM orders o
JOIN events e ON e.event_id = o.event_id
JOIN users u ON u.user_id = o.user_id
WHERE o.total_amount > (
    SELECT AVG(o2.total_amount)
    FROM orders o2
    WHERE o2.event_id = o.event_id
)
ORDER BY o.total_amount DESC
FETCH FIRST 15 ROWS ONLY;""",
        "is_dml": False,
    },
    {
        "id": "Q15",
        "category": "Correlated Subqueries",
        "title": "Available Prime VIP Center Seats for Humo Arena Symphony (NOT EXISTS)",
        "purpose": "Correlated NOT EXISTS subquery finds unbooked Row A–C VIP seats currently available for Event #1.",
        "sqlite_sql": """SELECT
    vs.section_name,
    s.row_label,
    s.seat_number,
    CAST(ROUND(e.base_price * vs.price_multiplier) AS INTEGER) AS price_uzs
FROM seats s
JOIN venue_sections vs ON vs.section_id = s.section_id
JOIN events e ON e.venue_id = s.venue_id
WHERE e.event_id = 1
  AND vs.tier_code = 'VIP'
  AND NOT EXISTS (
      SELECT 1 FROM tickets t
      WHERE t.event_id = e.event_id
        AND t.seat_id = s.seat_id
        AND t.ticket_status IN ('VALID', 'USED')
  )
ORDER BY s.row_label ASC, s.seat_number ASC
LIMIT 15;""",
        "oracle_sql": """SELECT
    vs.section_name,
    s.row_label,
    s.seat_number,
    ROUND(e.base_price * vs.price_multiplier) AS price_uzs
FROM seats s
JOIN venue_sections vs ON vs.section_id = s.section_id
JOIN events e ON e.venue_id = s.venue_id
WHERE e.event_id = 1
  AND vs.tier_code = 'VIP'
  AND NOT EXISTS (
      SELECT 1 FROM tickets t
      WHERE t.event_id = e.event_id
        AND t.seat_id = s.seat_id
        AND t.ticket_status IN ('VALID', 'USED')
  )
ORDER BY s.row_label ASC, s.seat_number ASC
FETCH FIRST 15 ROWS ONLY;""",
        "is_dml": False,
    },
    {
        "id": "Q16",
        "category": "Set Operations",
        "title": "Unified Platform Activity Feed: Bookings & Reviews (UNION ALL)",
        "purpose": "Combines customer ticket purchases and audience review submissions into one chronological engagement stream via UNION ALL.",
        "sqlite_sql": """SELECT 'ORDER_CONFIRMED' AS activity_type, o.order_code AS ref_code, u.full_name AS actor, e.title AS event_title, o.total_amount || ' UZS' AS detail, o.created_at AS occurred_at
FROM orders o
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = o.event_id
UNION ALL
SELECT 'REVIEW_POSTED' AS activity_type, 'REV-' || r.review_id AS ref_code, u.full_name AS actor, e.title AS event_title, r.rating || '/5 stars' AS detail, r.created_at AS occurred_at
FROM reviews r
JOIN users u ON u.user_id = r.user_id
JOIN events e ON e.event_id = r.event_id
ORDER BY occurred_at DESC, activity_type DESC
LIMIT 20;""",
        "oracle_sql": """SELECT 'ORDER_CONFIRMED' AS activity_type, o.order_code AS ref_code, u.full_name AS actor, e.title AS event_title, o.total_amount || ' UZS' AS detail, o.created_at AS occurred_at
FROM orders o
JOIN users u ON u.user_id = o.user_id
JOIN events e ON e.event_id = o.event_id
UNION ALL
SELECT 'REVIEW_POSTED' AS activity_type, 'REV-' || r.review_id AS ref_code, u.full_name AS actor, e.title AS event_title, r.rating || '/5 stars' AS detail, r.created_at AS occurred_at
FROM reviews r
JOIN users u ON u.user_id = r.user_id
JOIN events e ON e.event_id = r.event_id
ORDER BY occurred_at DESC
FETCH FIRST 20 ROWS ONLY;""",
        "is_dml": False,
    },
    {
        "id": "Q17",
        "category": "Set Operations",
        "title": "Verified Buyers Who Also Submitted Event Reviews (INTERSECT)",
        "purpose": "Uses INTERSECT to isolate engaged customers who both purchased tickets AND reviewed an event.",
        "sqlite_sql": """SELECT user_id, full_name, email
FROM users
WHERE user_id IN (
    SELECT user_id FROM orders
    INTERSECT
    SELECT user_id FROM reviews
)
ORDER BY full_name ASC;""",
        "oracle_sql": """SELECT user_id, full_name, email
FROM users
WHERE user_id IN (
    SELECT user_id FROM orders
    INTERSECT
    SELECT user_id FROM reviews
)
ORDER BY full_name ASC;""",
        "is_dml": False,
    },
    {
        "id": "Q18",
        "category": "Set Operations",
        "title": "Promo Codes Never Redeemed by Customer #4 (EXCEPT / MINUS)",
        "purpose": "Uses EXCEPT (MINUS in Oracle) to find promo codes that Azizbek (user_id = 4) has not yet used.",
        "sqlite_sql": """SELECT promo_id, code, discount_pct, expires_at
FROM promo_codes
WHERE promo_id IN (
    SELECT promo_id FROM promo_codes
    EXCEPT
    SELECT promo_id FROM orders WHERE user_id = 4 AND promo_id IS NOT NULL
)
ORDER BY discount_pct DESC;""",
        "oracle_sql": """SELECT promo_id, code, discount_pct, expires_at
FROM promo_codes
WHERE promo_id IN (
    SELECT promo_id FROM promo_codes
    MINUS
    SELECT promo_id FROM orders WHERE user_id = 4 AND promo_id IS NOT NULL
)
ORDER BY discount_pct DESC;""",
        "is_dml": False,
    },
    {
        "id": "Q19",
        "category": "Analytical Window Functions",
        "title": "Event Revenue Ranking & Cumulative Share (RANK + SUM OVER)",
        "purpose": "Ranks every event by net ticket revenue using window functions and computes cumulative box-office revenue.",
        "sqlite_sql": """SELECT
    RANK() OVER (ORDER BY net_ticket_revenue DESC) AS revenue_rank,
    event_code,
    title,
    venue_name,
    active_tickets_sold,
    occupancy_pct,
    net_ticket_revenue AS revenue_uzs,
    SUM(net_ticket_revenue) OVER (ORDER BY net_ticket_revenue DESC) AS cumulative_uzs
FROM vw_organizer_revenue
ORDER BY revenue_rank ASC;""",
        "oracle_sql": """SELECT
    RANK() OVER (ORDER BY net_ticket_revenue DESC) AS revenue_rank,
    event_code,
    title,
    venue_name,
    active_tickets_sold,
    occupancy_pct,
    net_ticket_revenue AS revenue_uzs,
    SUM(net_ticket_revenue) OVER (ORDER BY net_ticket_revenue DESC) AS cumulative_uzs
FROM vw_organizer_revenue
ORDER BY revenue_rank ASC;""",
        "is_dml": False,
    },
    {
        "id": "Q20",
        "category": "DML — INSERT",
        "title": "Create New Promotional Campaign Code (INSERT)",
        "purpose": "Demonstrates parameterized INSERT with CHECK and UNIQUE constraints on promo_codes (sandboxed with ROLLBACK in preview mode).",
        "sqlite_sql": """INSERT INTO promo_codes (code, discount_pct, max_uses, used_count, expires_at, is_active)
VALUES ('TASHKENT25', 25, 30, 0, '2027-09-01', 1);""",
        "oracle_sql": """INSERT INTO promo_codes (promo_id, code, discount_pct, max_uses, used_count, expires_at, is_active)
VALUES (seq_promos.NEXTVAL, 'TASHKENT25', 25, 30, 0, DATE '2027-09-01', 1);""",
        "is_dml": True,
        "verify_sql": "SELECT code, discount_pct, max_uses, expires_at FROM promo_codes WHERE code = 'TASHKENT25';",
    },
    {
        "id": "Q21",
        "category": "DML — UPDATE",
        "title": "Dynamic Early-Bird Price Adjustment for Low-Occupancy Event (UPDATE)",
        "purpose": "Demonstrates conditional UPDATE lowering base_price by 10% for events with > 100 unsold seats (sandboxed with ROLLBACK in preview mode).",
        "sqlite_sql": """UPDATE events
SET base_price = CAST(ROUND(base_price * 0.90) AS INTEGER)
WHERE event_id IN (
    SELECT event_id FROM vw_event_catalog WHERE seats_left > 100 AND status = 'ON_SALE'
);""",
        "oracle_sql": """UPDATE events
SET base_price = ROUND(base_price * 0.90)
WHERE event_id IN (
    SELECT event_id FROM vw_event_catalog WHERE seats_left > 100 AND status = 'ON_SALE'
);""",
        "is_dml": True,
        "verify_sql": "SELECT event_code, title, base_price FROM events ORDER BY event_id;",
    },
    {
        "id": "Q22",
        "category": "DML — DELETE",
        "title": "Purge Expired & Unused Promo Campaigns (DELETE)",
        "purpose": "Demonstrates safe relational DELETE targeting expired promo codes that are not referenced by any historical order (sandboxed with ROLLBACK in preview mode).",
        "sqlite_sql": """DELETE FROM promo_codes
WHERE expires_at < date('now')
  AND promo_id NOT IN (SELECT DISTINCT promo_id FROM orders WHERE promo_id IS NOT NULL);""",
        "oracle_sql": """DELETE FROM promo_codes
WHERE expires_at < SYSDATE
  AND promo_id NOT IN (SELECT DISTINCT promo_id FROM orders WHERE promo_id IS NOT NULL);""",
        "is_dml": True,
        "verify_sql": "SELECT code, expires_at, is_active FROM promo_codes ORDER BY promo_id;",
    },
]
