"""
STAGEPASS Database Builder & 1-Year Production-Grade Seeder
Builds database/stagepass.db from database/schema.sql (22 3NF Tables, 4 Views, 8 Triggers, 10 Indexes)
and populates a full 12-month Tashkent box-office history (Jan 2026 – Mar 2027):
  - 58 realistic users across ADMIN, ORGANIZER, and CUSTOMER roles (PBKDF2-HMAC-SHA256 salted hashes)
  - 5 Tashkent venues with 3 venue-accurate architectural seating geometries (978 physical seats)
  - 18 events: 9 upcoming ON_SALE, 1 upcoming SOLD_OUT, 7 historical COMPLETED (Feb–Oct 2026), 1 CANCELLED
  - 12 promo code campaigns (active, exhausted, paused, expired historical, and unused expired)
  - 1,000+ orders & 2,400+ tickets organically timestamped across 12 months
  - Verified multi-language reviews (EN/UZ/RU), active & historical P2P resales, split-bills,
    waitlists, loyalty ledger entries, notifications, show schedules, and synced audit logs.
"""

from __future__ import annotations

import hashlib
import hmac
import math
import os
import random
import secrets
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SCHEMA_PATH = BASE_DIR / "schema.sql"
DB_PATH = Path(os.getenv("STAGEPASS_DB_PATH", str(BASE_DIR / "stagepass.db")))
SEED_SQL_PATH = BASE_DIR / "seed.sql"

PBKDF2_ITERATIONS_RUNTIME = 120_000
PBKDF2_ITERATIONS_SEED = 40_000


def hash_password(password: str, salt_hex: str | None = None, iterations: int = PBKDF2_ITERATIONS_RUNTIME) -> str:
    """
    Derives a per-user salted PBKDF2-HMAC-SHA256 hash (ASP.NET Identity / Django style).
    Format: pbkdf2_sha256$<iterations>$<salt_hex>$<derived_key_hex>
    """
    salt = salt_hex or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password verification supporting PBKDF2-HMAC-SHA256 (and legacy SHA-256 fallback)."""
    if stored_hash.startswith("pbkdf2_sha256$"):
        try:
            _, iter_s, salt_hex, expected_hex = stored_hash.split("$", 3)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iter_s))
            return hmac.compare_digest(dk.hex(), expected_hex)
        except Exception:
            return False
    legacy = hashlib.sha256(f"stagepass_ttpu_2026:{password}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def _seed_pw(username: str, password: str) -> str:
    """Deterministic per-user salt during database seeding so seed.sql stays reproducible."""
    salt_hex = hashlib.sha256(f"stagepass-salt-v2:{username}".encode("utf-8")).hexdigest()[:32]
    return hash_password(password, salt_hex=salt_hex, iterations=PBKDF2_ITERATIONS_SEED)


def round_uzs(val: float) -> int:
    return int(round(val / 1000.0) * 1000)


def generate_arena_seats() -> list[tuple[str, str, int, float, float, int]]:
    """Curved Horseshoe Amphitheater (202 seats) for Humo Arena, Magic City, Turkiston Palace."""
    cx, cy = 500.0, -95.0
    seats: list[tuple[str, str, int, float, float, int]] = []

    def add_curved_row(
        tier: str,
        row_label: str,
        radius: float,
        blocks: list[tuple[float, float, int]],
        accessible_edge: bool = False,
    ):
        seat_num = 1
        for deg_start, deg_end, count in blocks:
            for i in range(count):
                deg = deg_start if count == 1 else deg_start + (deg_end - deg_start) * (i / (count - 1))
                rad = math.radians(deg)
                x = round(cx + radius * math.sin(rad), 1)
                y = round(cy + radius * math.cos(rad), 1)
                is_acc = 1 if (accessible_edge and (seat_num == 1 or i == count - 1)) else 0
                seats.append((tier, row_label, seat_num, x, y, is_acc))
                seat_num += 1

    vip_blocks = [(-37.0, -21.0, 5), (-14.5, 14.5, 7), (21.0, 37.0, 5)]
    for idx, row_lbl in enumerate(["A", "B", "C"]):
        add_curved_row("VIP", row_lbl, 252.0 + idx * 26.0, vip_blocks, accessible_edge=(row_lbl == "C"))

    lower_blocks = [(-44.0, -34.0, 3), (-28.5, -18.5, 4), (-12.5, 12.5, 5), (18.5, 28.5, 4), (34.0, 44.0, 3)]
    for idx, row_lbl in enumerate(["D", "E", "F", "G"]):
        add_curved_row("LOWER", row_lbl, 344.0 + idx * 25.0, lower_blocks, accessible_edge=(row_lbl == "D"))

    balcony_blocks = [(-45.5, -35.5, 4), (-30.0, -17.5, 5), (-12.0, 12.0, 7), (17.5, 30.0, 5), (35.5, 45.5, 4)]
    for idx, row_lbl in enumerate(["H", "J", "K"]):
        add_curved_row("BALCONY", row_lbl, 466.0 + idx * 25.0, balcony_blocks, accessible_edge=False)

    return seats


def generate_opera_theater_seats() -> list[tuple[str, str, int, float, float, int]]:
    """Classic Opera House layout (198 seats) for Alisher Navoi Opera & Ballet Theatre."""
    seats: list[tuple[str, str, int, float, float, int]] = []

    for r_idx, row_lbl in enumerate(["A", "B"]):
        y_base = 166.0 + r_idx * 24.0
        for s_num in range(1, 15):
            offset = -16 if s_num <= 7 else 16
            x = round(500.0 + (s_num - 7.5) * 26.0 + offset * 0.45, 1)
            curve = ((s_num - 7.5) ** 2) * 0.22
            seats.append(("VIP", row_lbl, s_num, x, round(y_base - curve, 1), 0))

    for col_idx, x_left in enumerate([118.0, 146.0]):
        for i in range(6):
            y = round(176.0 + i * 32.0 + col_idx * 4.0, 1)
            seats.append(("VIP", f"BL{col_idx + 1}", i + 1, x_left, y, 0))
    for col_idx, x_right in enumerate([854.0, 882.0]):
        for i in range(6):
            y = round(176.0 + i * 32.0 + col_idx * 4.0, 1)
            seats.append(("VIP", f"BR{col_idx + 1}", i + 1, x_right, y, 0))

    for r_idx, row_lbl in enumerate(["C", "D", "E", "F"]):
        y_base = 232.0 + r_idx * 25.0
        for s_num in range(1, 21):
            x = round(235.0 + (s_num - 1) * 26.0, 1) if s_num <= 10 else round(531.0 + (s_num - 11) * 26.0, 1)
            is_acc = 1 if (row_lbl == "C" and s_num in (1, 10, 11, 20)) else 0
            seats.append(("LOWER", row_lbl, s_num, x, y_base, is_acc))

    for r_idx, row_lbl in enumerate(["G", "H", "I"]):
        y_base = 398.0 + r_idx * 27.0
        for s_num in range(1, 23):
            norm = (s_num - 11.5) / 10.5
            x = round(500.0 + norm * 342.0, 1)
            y = round(y_base - (norm ** 2) * 24.0, 1)
            seats.append(("BALCONY", row_lbl, s_num, x, y, 0))

    return seats


def generate_stadium_seats() -> list[tuple[str, str, int, float, float, int]]:
    """4-Sided Football Stadium Bowl (174 seats) for Milliy Stadium around central green pitch."""
    seats: list[tuple[str, str, int, float, float, int]] = []

    for r_idx, row_lbl in enumerate(["W1", "W2", "W3"]):
        y = round(122.0 - r_idx * 25.0, 1)
        for s_num in range(1, 19):
            gap = -10 if s_num <= 9 else 10
            x = round(265.0 + (s_num - 0.5) * (470.0 / 18.0) + gap * 0.5, 1)
            seats.append(("VIP", row_lbl, s_num, x, y, 1 if (row_lbl == "W1" and s_num in (1, 18)) else 0))

    for r_idx, row_lbl in enumerate(["E1", "E2", "E3"]):
        y = round(408.0 + r_idx * 25.0, 1)
        for s_num in range(1, 19):
            gap = -10 if s_num <= 9 else 10
            x = round(265.0 + (s_num - 0.5) * (470.0 / 18.0) + gap * 0.5, 1)
            seats.append(("LOWER", row_lbl, s_num, x, y, 1 if (row_lbl == "E1" and s_num in (1, 18)) else 0))

    for r_idx, row_lbl in enumerate(["N1", "N2", "N3"]):
        x = round(212.0 - r_idx * 26.0, 1)
        for s_num in range(1, 12):
            y = round(170.0 + (s_num - 1) * 19.5, 1)
            seats.append(("BALCONY", row_lbl, s_num, x, y, 0))

    for r_idx, row_lbl in enumerate(["S1", "S2", "S3"]):
        x = round(788.0 + r_idx * 26.0, 1)
        for s_num in range(1, 12):
            y = round(170.0 + (s_num - 1) * 19.5, 1)
            seats.append(("BALCONY", row_lbl, s_num, x, y, 0))

    return seats


def _build_realistic_users(rng: random.Random) -> list[tuple]:
    """Generates 58 realistic Tashkent accounts organically registered across 2026."""
    core_users = [
        # IDs 1..7 preserved for stable foreign-key references & defense walkthrough
        ("admin", "Fayzulla Lutfullaev", "admin@stagepass.uz", "+998 90 100 00 01", _seed_pw("admin", "admin123"), "ADMIN", 8500000, 1, "2026-01-03 09:15:00"),
        ("organizer", "Sardor Karimov (Humo Live)", "events@humoarena.uz", "+998 90 200 10 20", _seed_pw("organizer", "org123"), "ORGANIZER", 4200000, 1, "2026-01-05 10:30:00"),
        ("organizer2", "Dilnoza Rakhimova (Navoi Arts)", "boxoffice@navoitheatre.uz", "+998 90 200 20 30", _seed_pw("organizer2", "org123"), "ORGANIZER", 3100000, 1, "2026-01-07 11:45:00"),
        ("customer", "Azizbek Tursunov", "azizbek@student.turin.uz", "+998 93 555 12 34", _seed_pw("customer", "user123"), "CUSTOMER", 2500000, 1, "2026-01-12 14:20:00"),
        ("malika", "Malika Umarova", "malika.u@mail.uz", "+998 97 701 44 88", _seed_pw("malika", "user123"), "CUSTOMER", 1900000, 1, "2026-01-14 16:05:00"),
        ("jasur", "Jasur Bekmurodov", "jasur.b@gmail.com", "+998 91 334 90 12", _seed_pw("jasur", "user123"), "CUSTOMER", 1650000, 1, "2026-01-18 19:40:00"),
        ("nodira", "Nodira Alimova", "nodira.a@turin.uz", "+998 94 612 77 05", _seed_pw("nodira", "user123"), "CUSTOMER", 1100000, 1, "2026-01-22 12:10:00"),
        # Additional platform staff (IDs 8..10)
        ("org_milliy", "Rustam Toshmatov (Milliy Sports)", "tickets@milliystadium.uz", "+998 90 210 30 40", _seed_pw("org_milliy", "org123"), "ORGANIZER", 2900000, 1, "2026-01-25 09:50:00"),
        ("org_silkroad", "Kamola Ismoilova (Silk Road Live)", "hello@silkroadlive.uz", "+998 97 320 45 60", _seed_pw("org_silkroad", "org123"), "ORGANIZER", 3600000, 1, "2026-02-02 11:00:00"),
        ("ops_admin", "Bekzod Rahimov (Platform Ops)", "ops@stagepass.uz", "+998 90 100 00 02", _seed_pw("ops_admin", "admin123"), "ADMIN", 5000000, 1, "2026-01-04 10:00:00"),
    ]

    community_profiles = [
        ("jamshid_k", "Jamshid Karimov", "jamshid.k@gmail.com"),
        ("madina_s", "Madina Saidova", "madina.s@mail.uz"),
        ("bobur_t", "Bobur Toshpulatov", "bobur.t@turin.uz"),
        ("sevara_n", "Sevara Nazarova", "sevara.n@gmail.com"),
        ("ulugbek_r", "Ulugbek Rakhmonov", "ulugbek.r@inbox.uz"),
        ("nilufar_m", "Nilufar Mirzayeva", "nilufar.m@gmail.com"),
        ("shohrux_a", "Shohrux Abdullayev", "shohrux.a@mail.uz"),
        ("zarnigor_b", "Zarnigor Bozorova", "zarnigor.b@gmail.com"),
        ("otabek_u", "Otabek Usmonov", "otabek.u@turin.uz"),
        ("mohira_d", "Mohira Davlatova", "mohira.d@mail.uz"),
        ("sherzod_y", "Sherzod Yo'ldoshev", "sherzod.y@gmail.com"),
        ("gulnora_k", "Gulnora Komilova", "gulnora.k@inbox.uz"),
        ("farrux_i", "Farrux Ibragimov", "farrux.i@gmail.com"),
        ("dildora_x", "Dildora Xolmatova", "dildora.x@mail.uz"),
        ("sanjar_q", "Sanjar Qodirov", "sanjar.q@gmail.com"),
        ("laziza_t", "Laziza To'xtayeva", "laziza.t@turin.uz"),
        ("muhammad_z", "Muhammad Zokirov", "muhammad.z@gmail.com"),
        ("shahzoda_o", "Shahzoda Olimova", "shahzoda.o@mail.uz"),
        ("behzod_g", "Behzod G'aniyev", "behzod.g@gmail.com"),
        ("kamilla_v", "Kamilla Valiyeva", "kamilla.v@inbox.uz"),
        ("timur_e", "Timur Ergashev", "timur.e@gmail.com"),
        ("aziza_p", "Aziza Po'latova", "aziza.p@mail.uz"),
        ("alisher_n", "Alisher Norboyev", "alisher.n@turin.uz"),
        ("sabina_r", "Sabina Rustamova", "sabina.r@gmail.com"),
        ("davron_m", "Davron Mamatov", "davron.m@mail.uz"),
        ("nozanin_k", "Nozanin Kadirova", "nozanin.k@gmail.com"),
        ("islom_b", "Islom Berdiyev", "islom.b@inbox.uz"),
        ("munisa_t", "Munisa Turdiyeva", "munisa.t@gmail.com"),
        ("elbek_s", "Elbek Sultonov", "elbek.s@turin.uz"),
        ("farangiz_h", "Farangiz Hamidova", "farangiz.h@mail.uz"),
        ("mirzo_a", "Mirzo Asadov", "mirzo.a@gmail.com"),
        ("rayhona_u", "Rayhona Umarbekova", "rayhona.u@mail.uz"),
        ("sirojiddin_f", "Sirojiddin Fayziyev", "siroj.f@gmail.com"),
        ("guzal_m", "Go'zal Mahmudova", "guzal.m@inbox.uz"),
        ("akmal_d", "Akmal Djurayev", "akmal.d@gmail.com"),
        ("feruza_j", "Feruza Jalilova", "feruza.j@mail.uz"),
        ("rustam_k", "Rustam Kurbanov", "rustam.k@gmail.com"),
        ("parizoda_s", "Parizoda Sharipova", "parizoda.s@turin.uz"),
        ("doniyor_r", "Doniyor Rasulov", "doniyor.r@gmail.com"),
        ("shirin_b", "Shirin Bakhromova", "shirin.b@mail.uz"),
        ("bahrom_n", "Bahrom Normurodov", "bahrom.n@gmail.com"),
        ("iroda_t", "Iroda Tursunova", "iroda.t@inbox.uz"),
        ("javohir_m", "Javohir Murodov", "javohir.m@turin.uz"),
        ("zilola_a", "Zilola Akbarova", "zilola.a@gmail.com"),
        ("qodir_s", "Qodir Sobirov", "qodir.s@mail.uz"),
        ("lola_k", "Lola Karimberdiyeva", "lola.k@gmail.com"),
        ("oybek_r", "Oybek Rajabov", "oybek.r@gmail.com"),
        ("scalper_bot99", "Suspended Bot Account", "blocked99@spam.test"),
    ]

    prefixes = ["90", "91", "93", "94", "95", "97", "99"]
    start_dt = datetime(2026, 1, 20, 9, 0, 0)
    extra_users = []
    for idx, (uname, fname, email) in enumerate(community_profiles):
        # Spread user signups organically over 330 days of 2026
        day_offset = int((idx / len(community_profiles)) * 325) + rng.randint(0, 5)
        signup_dt = start_dt + timedelta(days=day_offset, hours=rng.randint(0, 12), minutes=rng.randint(0, 59))
        phone = f"+998 {rng.choice(prefixes)} {rng.randint(100, 999)} {rng.randint(10, 99)} {rng.randint(10, 99)}"
        is_active = 0 if uname == "scalper_bot99" else 1
        wallet = 0 if not is_active else rng.choice([0, 150000, 350000, 620000, 950000, 1400000, 2200000, 3600000])
        extra_users.append(
            (uname, fname, email, phone, _seed_pw(uname, "stagepass2026"), "CUSTOMER", wallet, is_active, signup_dt.strftime("%Y-%m-%d %H:%M:%S"))
        )

    return core_users + extra_users


def build_database(db_path: Path = DB_PATH, export_sql: bool = True) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(str(db_path))
    conn.execute("PRAGMA foreign_keys = ON;")

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    rng = random.Random(202612)

    # ------------------------------------------------------------------
    # 1. USERS (58 accounts across ADMIN, ORGANIZER, CUSTOMER)
    # ------------------------------------------------------------------
    users_data = _build_realistic_users(rng)
    conn.executemany(
        """INSERT INTO users (username, full_name, email, phone, password_hash, role, wallet_balance, is_active, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        users_data,
    )
    user_name_map = {r[0]: r[1] for r in conn.execute("SELECT user_id, full_name FROM users").fetchall()}
    active_customer_ids = [r[0] for r in conn.execute("SELECT user_id FROM users WHERE role = 'CUSTOMER' AND is_active = 1").fetchall()]

    # ------------------------------------------------------------------
    # 2. VENUES (5 iconic Tashkent venues with real GPS coordinates)
    # ------------------------------------------------------------------
    venues_data = [
        ("VEN-HUMO", "Humo Arena", "Chilonzor", "45 Afrosiyob St, Tashkent", 12500, "ARENA", 41.3065, 69.2512),
        ("VEN-NAVOI", "Alisher Navoi Opera & Ballet Theatre", "Yunusobod", "28 Zarafshon St, Tashkent", 1400, "THEATER", 41.3094, 69.2718),
        ("VEN-MILLIY", "Milliy Stadium", "Chilonzor", "47 Bunyodkor Ave, Tashkent", 34000, "STADIUM", 41.2797, 69.2124),
        ("VEN-MAGIC", "Magic City Amphitheater", "Shayxontohur", "174 Bobur St, Tashkent", 3200, "AMPHITHEATER", 41.3046, 69.2454),
        ("VEN-TURK", "Turkiston Palace", "Yunusobod", "2 Navoi Ave, Tashkent", 2800, "PALACE", 41.3208, 69.2784),
    ]
    conn.executemany(
        """INSERT INTO venues (venue_code, name, district, address, capacity, venue_type, latitude, longitude)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        venues_data,
    )

    # ------------------------------------------------------------------
    # 3. VENUE SECTIONS & 4. SEATS (3 venue-specific architectural geometries)
    # ------------------------------------------------------------------
    arena_template = generate_arena_seats()
    theater_template = generate_opera_theater_seats()
    stadium_template = generate_stadium_seats()

    section_labels_by_type = {
        "ARENA": [
            ("VIP Floor", "VIP", 1.80, "#F59E0B", 1),
            ("Lower Bowl", "LOWER", 1.25, "#10B981", 2),
            ("Balcony", "BALCONY", 1.00, "#0EA5E9", 3),
        ],
        "PALACE": [
            ("VIP Parterre", "VIP", 1.80, "#F59E0B", 1),
            ("Orchestra Hall", "LOWER", 1.25, "#10B981", 2),
            ("Grand Balcony", "BALCONY", 1.00, "#0EA5E9", 3),
        ],
        "AMPHITHEATER": [
            ("Front Terrace VIP", "VIP", 1.80, "#F59E0B", 1),
            ("Middle Amphitheater", "LOWER", 1.25, "#10B981", 2),
            ("Upper Rim", "BALCONY", 1.00, "#0EA5E9", 3),
        ],
        "THEATER": [
            ("Royal Boxes & Front VIP", "VIP", 1.85, "#F59E0B", 1),
            ("Main Parterre", "LOWER", 1.25, "#10B981", 2),
            ("Dress Circle", "BALCONY", 1.00, "#0EA5E9", 3),
        ],
        "STADIUM": [
            ("West VIP Tribune", "VIP", 1.80, "#F59E0B", 1),
            ("East Sideline Stand", "LOWER", 1.25, "#10B981", 2),
            ("North & South Goal Stands", "BALCONY", 1.00, "#0EA5E9", 3),
        ],
    }

    for vid, vtype in conn.execute("SELECT venue_id, venue_type FROM venues ORDER BY venue_id").fetchall():
        tier_to_section = {}
        for s_name, tier_code, mult, color, order_idx in section_labels_by_type[vtype]:
            cur = conn.execute(
                """INSERT INTO venue_sections (venue_id, section_name, tier_code, price_multiplier, color_hex, display_order)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (vid, s_name, tier_code, mult, color, order_idx),
            )
            tier_to_section[tier_code] = cur.lastrowid

        tpl = stadium_template if vtype == "STADIUM" else theater_template if vtype == "THEATER" else arena_template
        conn.executemany(
            """INSERT INTO seats (venue_id, section_id, row_label, seat_number, x_pos, y_pos, is_accessible)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [(vid, tier_to_section[tier], rlbl, snum, x, y, acc) for (tier, rlbl, snum, x, y, acc) in tpl],
        )

    # ------------------------------------------------------------------
    # 5. CATEGORIES
    # ------------------------------------------------------------------
    categories_data = [
        ("concerts", "Concerts", "Live symphonies, arena headliners, and orchestral showcases"),
        ("arena-sports", "Arena Sports", "Top-flight football derbies, hockey nights, and championship matches"),
        ("opera-theater", "Opera & Theater", "Classical ballet galas, grand opera, and dramatic stage premieres"),
        ("stand-up", "Stand-Up", "Late-night comedy specials and live touring solo shows"),
        ("festivals", "Festivals", "Open-air jazz evenings, cultural gatherings, and summer soundscapes"),
    ]
    conn.executemany("INSERT INTO categories (slug, name, description) VALUES (?, ?, ?)", categories_data)

    # ------------------------------------------------------------------
    # 6. EVENTS (18 events spanning 12 months: 9 ON_SALE, 1 SOLD_OUT, 7 COMPLETED, 1 CANCELLED)
    # Historical events are inserted as ON_SALE while seeding historical orders,
    # then transitioned to their final lifecycle status so triggers are authentically respected.
    # ------------------------------------------------------------------
    events_spec = [
        # (code, title, artist, desc, venue_id, cat_id, org_id, event_date, doors, base_price, fee, poster, featured, final_status, created_at)
        ("EVT-101", "Hans Zimmer Tribute — Live Symphony at Humo Arena", "Tashkent Philharmonic & 80-Piece Orchestra",
         "An immersive 80-piece orchestral celebration of Interstellar, Inception, Dune, and Gladiator with synchronized architectural lighting at Humo Arena.",
         1, 1, 2, "2026-12-26 19:30", "18:30", 220000, 15000, "/posters/poster_symphony.jpg", 1, "ON_SALE", "2026-10-15 10:00:00"),
        ("EVT-102", "Swan Lake — Classical Ballet Gala", "National Ballet of Uzbekistan",
         "Pyotr Ilyich Tchaikovsky's timeless four-act masterpiece performed with live pit orchestra at the historic Alisher Navoi Opera & Ballet Theatre.",
         2, 3, 3, "2026-12-28 19:00", "18:15", 180000, 12000, "/posters/poster_ballet.jpg", 0, "ON_SALE", "2026-10-20 11:30:00"),
        ("EVT-103", "Tashkent Football Derby: Pakhtakor vs Bunyodkor", "Uzbekistan Super League Night Match",
         "Under the floodlights of Milliy Stadium, Tashkent's fiercest football rivalry returns for a decisive winter night derby.",
         3, 2, 8, "2027-01-04 20:00", "18:30", 100000, 10000, "/posters/poster_football.jpg", 0, "ON_SALE", "2026-11-01 09:00:00"),
        ("EVT-104", "Magic City Golden Hour Jazz Night", "Silk Road Quartet & Guest Saxophonists",
         "Soulful acoustic jazz, warm stage lights, and live saxophone improvisation beneath the open evening sky at Magic City Amphitheater.",
         4, 5, 9, "2027-01-09 19:00", "18:00", 140000, 12000, "/posters/poster_jazz.jpg", 0, "ON_SALE", "2026-11-05 14:15:00"),
        ("EVT-105", "Electronic Orchestra — Silk Road Fusion", "Synthwave Collective & Electric Strings",
         "Analog synthesizers collide with electric cellos and precision laser choreography inside Turkiston Palace.",
         5, 1, 2, "2027-01-15 20:00", "19:00", 200000, 15000, "/posters/poster_electronic.jpg", 0, "ON_SALE", "2026-11-10 12:00:00"),
        ("EVT-106", "Tashkent Late-Night Stand-Up Special", "Central Asia Comedy Collective",
         "Sharp observational comedy from four headline touring comedians in an intimate velvet-and-spotlight theater taping.",
         5, 4, 3, "2027-01-22 20:30", "19:30", 120000, 10000, "/posters/poster_standup.jpg", 0, "ON_SALE", "2026-11-14 16:40:00"),
        ("EVT-107", "New Year Eve Symphony Gala — Silk Road Finale", "Uzbekistan State Chamber Orchestra",
         "A festive December 30 orchestral gala blending classical waltzes and Uzbek maqom melodies beneath the grand chandelier of Humo Arena.",
         1, 1, 2, "2026-12-30 20:00", "19:00", 160000, 12000, "/posters/poster_symphony.jpg", 0, "ON_SALE", "2026-10-28 13:00:00"),
        # ID 8: Upcoming SOLD_OUT showcase (drives Waitlist & Fan Resale marketplace!)
        ("EVT-108", "Winter Jazz & Neo-Soul Candlelight Sessions", "Tashkent Brass Ensemble & Friends",
         "An intimate sold-out winter amphitheater concert illuminated by 2,000 warm candles. Join the waitlist or grab verified fan resale passes.",
         4, 5, 9, "2027-01-18 19:30", "18:30", 150000, 12000, "/posters/poster_jazz.jpg", 0, "SOLD_OUT", "2026-10-05 10:00:00"),
        # ID 9-10: Upcoming Q1 2027 headliners
        ("EVT-109", "Navruz Eve Grand Symphony & Laser Show", "National Philharmonic & Visual Arts Lab",
         "A monumental spring celebration uniting traditional Uzbek dutar masters, full orchestra, and 360-degree arena projection mapping.",
         1, 1, 2, "2027-03-20 19:30", "18:15", 190000, 15000, "/posters/poster_electronic.jpg", 0, "ON_SALE", "2026-11-28 10:20:00"),
        ("EVT-110", "Tashkent Champions Cup: Futsal & All-Star Night", "Uzbekistan Pro Arena League",
         "High-tempo championship futsal clash paired with halftime freestyle shows under Humo Arena's main scoreboard.",
         1, 2, 8, "2027-02-07 19:00", "17:45", 110000, 10000, "/posters/poster_football.jpg", 0, "ON_SALE", "2026-12-02 15:00:00"),
        # IDs 11-17: Full 2026 Historical COMPLETED Events (Feb – Oct 2026)
        ("EVT-091", "Tchaikovsky Winter Ballet Gala", "Alisher Navoi Soloists",
         "Sold-out February gala featuring excerpts from The Nutcracker and Sleeping Beauty with full pit orchestra.",
         2, 3, 3, "2026-02-14 19:00", "18:00", 170000, 12000, "/posters/poster_ballet.jpg", 0, "COMPLETED", "2026-01-10 09:00:00"),
        ("EVT-092", "Navruz Open-Air Acoustic Festival", "Samarkand & Tashkent Indie Collective",
         "Spring equinox sunset festival celebrating contemporary Uzbek acoustic folk, jazz, and percussion.",
         4, 5, 9, "2026-03-21 18:30", "17:30", 120000, 10000, "/posters/poster_jazz.jpg", 0, "COMPLETED", "2026-02-01 11:00:00"),
        ("EVT-093", "Uzbekistan Cup Quarter-Final: Pakhtakor vs Nasaf", "Uzbekistan Football Association",
         "Electric knockout football tie decided in front of a roaring spring crowd at Milliy Stadium.",
         3, 2, 8, "2026-05-09 20:00", "18:30", 95000, 10000, "/posters/poster_football.jpg", 0, "COMPLETED", "2026-03-25 10:00:00"),
        ("EVT-094", "Summer Electronic Nights — Tashkent Edition", "Silk Road Synth Collective",
         "A packed June audiovisual night fusing melodic techno, analog synths, and live electric strings.",
         5, 1, 2, "2026-06-20 20:00", "19:00", 185000, 15000, "/posters/poster_electronic.jpg", 0, "COMPLETED", "2026-04-28 12:30:00"),
        ("EVT-095", "Comedy Club Tashkent — Summer Tour", "Central Asia Stand-Up Roster",
         "Two hours of razor-sharp Tashkent observational stand-up recorded live at Turkiston Palace.",
         5, 4, 3, "2026-08-15 20:30", "19:30", 115000, 10000, "/posters/poster_standup.jpg", 0, "COMPLETED", "2026-06-30 14:00:00"),
        ("EVT-096", "Independence Day Philharmonic Symphony", "State Symphony Orchestra of Uzbekistan",
         "Flagship September 1st orchestral tribute celebrating Uzbekistan's Independence Day at Humo Arena.",
         1, 1, 2, "2026-09-01 19:30", "18:15", 210000, 15000, "/posters/poster_symphony.jpg", 0, "COMPLETED", "2026-07-12 09:30:00"),
        ("EVT-097", "Autumn Opera Premiere: Carmen", "National Opera & Chorus of Uzbekistan",
         "Georges Bizet's fiery four-act opera staged with period costumes and live symphony accompaniment.",
         2, 3, 3, "2026-10-24 19:00", "18:15", 175000, 12000, "/posters/poster_ballet.jpg", 0, "COMPLETED", "2026-08-29 10:45:00"),
        # ID 18: Historical CANCELLED event (proves atomic bulk refund lifecycle!)
        ("EVT-098", "Autumn Rooftop Synth Showcase (Weather Cancelled)", "Tashkent Ambient Project",
         "Open-air late-autumn showcase cancelled due to severe storm forecast; all buyers received automatic 100% wallet refunds.",
         4, 5, 9, "2026-11-08 19:00", "18:00", 130000, 10000, "/posters/poster_electronic.jpg", 0, "CANCELLED", "2026-09-20 11:00:00"),
    ]

    conn.executemany(
        """INSERT INTO events (
               event_code, title, artist, description, venue_id, category_id, organizer_id,
               event_date, doors_open, base_price, service_fee, poster_url, is_featured, status, created_at
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ON_SALE', ?)""",
        [row[:13] + (row[14],) for row in events_spec],
    )

    # ------------------------------------------------------------------
    # 7. PROMO CODES (12 campaigns: active, exhausted, paused, expired)
    # Historical expired promos are temporarily seeded with future expiry while
    # inserting past 2026 orders, then set to their true historical expiry date.
    # ------------------------------------------------------------------
    promos_spec = [
        # (code, pct, max_uses, initial_used, temp_exp, final_exp, final_active)
        ("TTPU20", 20, 50, 0, "2027-06-30", "2027-06-30", 1),
        ("HUMO15", 15, 250, 0, "2027-06-30", "2027-06-30", 1),
        ("VIP50", 50, 2, 2, "2027-06-30", "2027-06-30", 1),             # Exhausted (2/2) -> trigger test!
        ("EXPIRED10", 10, 40, 4, "2025-01-01", "2025-01-01", 1),        # Unused expired -> trigger test & Q22 DELETE!
        ("WINTER2027", 15, 200, 0, "2027-03-31", "2027-03-31", 1),
        ("WELCOME10", 10, 500, 0, "2027-12-31", "2027-12-31", 1),
        ("DERBY15", 15, 100, 0, "2027-02-28", "2027-02-28", 1),
        ("OPERA20", 20, 80, 0, "2027-05-31", "2027-05-31", 1),
        ("NAVRUZ26", 25, 150, 0, "2027-12-31", "2026-04-01", 1),        # Historical spring campaign
        ("SUMMER26", 15, 180, 0, "2027-12-31", "2026-09-01", 1),        # Historical summer campaign
        ("INDEP26", 20, 120, 0, "2027-12-31", "2026-09-10", 1),         # Historical Sept 1 campaign
        ("FLASHPAUSE", 30, 50, 0, "2027-08-01", "2027-08-01", 0),       # Paused campaign for Admin toggle
    ]
    conn.executemany(
        """INSERT INTO promo_codes (code, discount_pct, max_uses, used_count, expires_at, is_active)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [(c, pct, mu, iu, texp, 1 if c != "FLASHPAUSE" else 0) for (c, pct, mu, iu, texp, _fexp, _fa) in promos_spec],
    )
    promo_id_by_code = {r[0]: r[1] for r in conn.execute("SELECT code, promo_id FROM promo_codes").fetchall()}

    # ------------------------------------------------------------------
    # 8. ORDERS & 9. TICKETS (Organically distributed across 12 months!)
    # ------------------------------------------------------------------
    event_sell_targets = {
        1: 112,   # Hans Zimmer (202 -> 90 left)
        2: 146,   # Swan Lake (198 -> 52 left)
        3: 94,    # Milliy Derby (174 -> 80 left)
        4: 174,   # Magic City Jazz (202 -> 28 left — hot!)
        5: 134,   # Electronic Orchestra (202 -> 68 left)
        6: 120,   # Stand-Up Special (202 -> 82 left)
        7: 138,   # NYE Symphony (202 -> 64 left)
        8: 202,   # Winter Jazz Candlelight (202/202 -> 100% SOLD OUT!)
        9: 68,    # Navruz 2027 (early-bird)
        10: 54,   # Tashkent Champions Cup (early-bird)
        # Historical 2026 completed events (high attendance!)
        11: 184,  # Feb 14 Ballet
        12: 192,  # Mar 21 Navruz Fest
        13: 158,  # May 9 Cup Quarter-Final
        14: 188,  # Jun 20 Summer Electronic
        15: 176,  # Aug 15 Comedy Tour
        16: 196,  # Sep 1 Independence Symphony
        17: 180,  # Oct 24 Carmen Opera
        # Historical cancelled event (tickets refunded below!)
        18: 36,   # Nov 8 Rooftop Synth (weather cancelled)
    }

    order_seq = 1001
    ticket_seq = 5001

    def random_order_ts(event_date_str: str, created_at_str: str, is_historical: bool) -> str:
        ev_dt = datetime.strptime(event_date_str, "%Y-%m-%d %H:%M")
        cr_dt = datetime.strptime(created_at_str, "%Y-%m-%d %H:%M:%S")
        now_cap = datetime(2026, 12, 23, 15, 30, 0)
        end_dt = min(ev_dt - timedelta(hours=3), now_cap)
        if end_dt <= cr_dt:
            end_dt = cr_dt + timedelta(hours=6)
        span_sec = max(int((end_dt - cr_dt).total_seconds()), 3600)
        chosen = cr_dt + timedelta(seconds=rng.randint(0, span_sec))
        return chosen.strftime("%Y-%m-%d %H:%M:%S")

    def seed_order(
        user_id: int,
        event_id: int,
        seat_rows: list[tuple[int, int]],
        order_ts: str,
        promo_id: int | None = None,
        mark_used: bool = False,
        checkin_ts: str | None = None,
    ) -> int:
        nonlocal order_seq, ticket_seq
        service_fee = conn.execute("SELECT service_fee FROM events WHERE event_id = ?", (event_id,)).fetchone()[0]
        subtotal = sum(p for _, p in seat_rows)
        discount_pct = 0
        if promo_id is not None:
            discount_pct = conn.execute("SELECT discount_pct FROM promo_codes WHERE promo_id = ?", (promo_id,)).fetchone()[0]
        discount_amt = round_uzs(subtotal * discount_pct / 100.0)
        fee_total = service_fee * len(seat_rows)
        total = subtotal - discount_amt + fee_total
        order_code = f"ORD-{order_seq}"
        order_seq += 1
        cur = conn.execute(
            """INSERT INTO orders (
                   order_code, user_id, event_id, promo_id,
                   subtotal_amount, discount_amount, service_fee_total, total_amount,
                   order_status, created_at
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'CONFIRMED', ?)""",
            (order_code, user_id, event_id, promo_id, subtotal, discount_amt, fee_total, total, order_ts),
        )
        oid = cur.lastrowid
        ratio = (subtotal - discount_amt) / max(subtotal, 1)
        for sid, raw_price in seat_rows:
            tcode = f"SP-{ticket_seq}"
            ticket_seq += 1
            paid = round_uzs(raw_price * ratio)
            tstatus = "USED" if mark_used else "VALID"
            conn.execute(
                """INSERT INTO tickets (
                       ticket_code, order_id, event_id, seat_id, holder_name,
                       price_paid, ticket_status, checked_in_at, created_at
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (tcode, oid, event_id, sid, user_name_map[user_id], paid, tstatus, checkin_ts if mark_used else None, order_ts),
            )
        return oid

    for eid, target_sold in event_sell_targets.items():
        spec = events_spec[eid - 1]
        ev_date, doors_open, final_status, ev_created = spec[7], spec[8], spec[13], spec[14]
        is_completed = final_status == "COMPLETED"
        ev_dt = datetime.strptime(ev_date, "%Y-%m-%d %H:%M")

        all_seats = conn.execute(
            """SELECT s.seat_id,
                      CAST(ROUND(e.base_price * vs.price_multiplier / 1000.0) * 1000 AS INTEGER) AS price,
                      vs.tier_code, s.row_label, s.seat_number
               FROM seats s
               JOIN venue_sections vs ON vs.section_id = s.section_id
               JOIN events e ON e.venue_id = s.venue_id
               WHERE e.event_id = ?
               ORDER BY vs.display_order ASC, s.row_label ASC, s.seat_number ASC""",
            (eid,),
        ).fetchall()

        used_seat_ids: set[int] = set()

        # Reserve Azizbek's (user_id=4) realistic upcoming & past tickets first
        if eid == 1:
            az_seats = [(r[0], r[1]) for r in all_seats if r[3] == "A" and r[4] in (7, 8)]
            seed_order(4, eid, az_seats, "2026-11-18 19:22:10", promo_id=promo_id_by_code["TTPU20"])
            used_seat_ids.update(s[0] for s in az_seats)
        elif eid == 2:
            az_seats = [(r[0], r[1]) for r in all_seats if r[3] == "D" and r[4] in (9, 10)]
            seed_order(4, eid, az_seats, "2026-11-26 14:15:40", promo_id=promo_id_by_code["HUMO15"])
            used_seat_ids.update(s[0] for s in az_seats)
        elif eid == 3:
            az_seats = [(r[0], r[1]) for r in all_seats if r[3] == "W2" and r[4] in (9, 10)]
            seed_order(4, eid, az_seats, "2026-12-05 18:05:12")
            used_seat_ids.update(s[0] for s in az_seats)
        elif eid in (12, 16):
            # Past attended concerts in Azizbek's 2026 history
            az_past = [(all_seats[10][0], all_seats[10][1]), (all_seats[11][0], all_seats[11][1])]
            ci = (ev_dt - timedelta(minutes=25)).strftime("%Y-%m-%d %H:%M:%S")
            seed_order(4, eid, az_past, random_order_ts(ev_date, ev_created, True), mark_used=True, checkin_ts=ci)
            used_seat_ids.update(s[0] for s in az_past)

        rows_map: dict[str, list[tuple[int, int, int]]] = {}
        for sid, price, _tier, rlbl, snum in all_seats:
            if sid in used_seat_ids:
                continue
            # Keep prime showcase adjacent seats open on upcoming flagship shows
            if eid == 1 and rlbl == "B" and snum in (6, 7, 8, 9, 10, 11):
                continue
            if eid == 2 and rlbl == "A" and snum in (6, 7, 8, 9):
                continue
            if eid == 3 and rlbl == "W1" and snum in (8, 9, 10, 11):
                continue
            rows_map.setdefault(rlbl, []).append((sid, price, snum))

        chunks: list[list[tuple[int, int]]] = []
        for _rlbl, rseats in rows_map.items():
            idx = 0
            while idx < len(rseats):
                csize = rng.choice([1, 2, 2, 2, 3, 4]) if eid != 8 else rng.choice([2, 3])
                slice_seats = [(x[0], x[1]) for x in rseats[idx:idx + csize]]
                if slice_seats:
                    chunks.append(slice_seats)
                idx += csize

        rng.shuffle(chunks)
        sold_so_far = len(used_seat_ids)
        pool_buyers = [uid for uid in active_customer_ids if uid != 4]

        # Event-appropriate historical or active promo campaigns
        promo_pool = {
            1: [promo_id_by_code["HUMO15"], promo_id_by_code["WINTER2027"], promo_id_by_code["WELCOME10"]],
            2: [promo_id_by_code["OPERA20"], promo_id_by_code["WELCOME10"]],
            3: [promo_id_by_code["DERBY15"], promo_id_by_code["WELCOME10"]],
            4: [promo_id_by_code["WINTER2027"], promo_id_by_code["WELCOME10"]],
            5: [promo_id_by_code["HUMO15"], promo_id_by_code["WINTER2027"]],
            6: [promo_id_by_code["WELCOME10"]],
            7: [promo_id_by_code["HUMO15"], promo_id_by_code["WINTER2027"]],
            8: [promo_id_by_code["WINTER2027"]],
            9: [promo_id_by_code["HUMO15"], promo_id_by_code["WELCOME10"]],
            10: [promo_id_by_code["DERBY15"], promo_id_by_code["WELCOME10"]],
            12: [promo_id_by_code["NAVRUZ26"]],
            14: [promo_id_by_code["SUMMER26"]],
            15: [promo_id_by_code["SUMMER26"]],
            16: [promo_id_by_code["INDEP26"]],
            17: [promo_id_by_code["OPERA20"]],
        }.get(eid, [promo_id_by_code["WELCOME10"]])

        for batch in chunks:
            if sold_so_far >= target_sold:
                break
            # For SOLD_OUT event #8, fill exact remaining seats cleanly
            if eid == 8 and sold_so_far + len(batch) > target_sold:
                batch = batch[:target_sold - sold_so_far]
            buyer = rng.choice(pool_buyers)
            ots = random_order_ts(ev_date, ev_created, is_completed)
            promo_choice = rng.choice(promo_pool) if (rng.random() < 0.16) else None
            if promo_choice is not None:
                p_row = conn.execute("SELECT used_count, max_uses FROM promo_codes WHERE promo_id = ?", (promo_choice,)).fetchone()
                if p_row[0] >= p_row[1] - 2:
                    promo_choice = None
            mark_used = (rng.random() < 0.93) if is_completed else False
            ci_ts = (ev_dt - timedelta(minutes=rng.randint(5, 55))).strftime("%Y-%m-%d %H:%M:%S") if mark_used else None
            seed_order(buyer, eid, batch, ots, promo_id=promo_choice, mark_used=mark_used, checkin_ts=ci_ts)
            sold_so_far += len(batch)

    # Refund all tickets for historical CANCELLED event #18 and mark event status
    conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE event_id = 18")
    conn.execute("UPDATE orders SET order_status = 'CANCELLED' WHERE event_id = 18")

    # Seed 8 realistic partial/single refunds across 2026 shows
    sample_refunds = conn.execute(
        """SELECT ticket_id FROM tickets
           WHERE event_id IN (1, 2, 3, 5, 11, 14, 16, 17)
             AND order_id IN (SELECT order_id FROM orders WHERE user_id IN (5, 6, 7, 11, 12, 13))
             AND ticket_status = 'VALID'
           GROUP BY event_id
           LIMIT 8"""
    ).fetchall()
    for (tid,) in sample_refunds:
        conn.execute("UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = ?", (tid,))

    # Transition historical & sold-out events to their true lifecycle status
    for idx, spec in enumerate(events_spec, start=1):
        final_status = spec[13]
        if final_status != "ON_SALE":
            conn.execute("UPDATE events SET status = ? WHERE event_id = ?", (final_status, idx))

    # Restore true historical expiry dates for past promos & keep FLASHPAUSE inactive
    for code, _pct, _mu, _iu, _texp, fexp, factive in promos_spec:
        conn.execute("UPDATE promo_codes SET expires_at = ?, is_active = ? WHERE code = ?", (fexp, factive, code))

    # Backfill audit_logs timestamps to match their originating ticket/order timestamps (true 12-month ledger!)
    conn.execute(
        """UPDATE audit_logs
           SET logged_at = COALESCE(
               (SELECT created_at FROM tickets WHERE ticket_id = audit_logs.record_id AND audit_logs.table_name = 'tickets'),
               logged_at
           )
           WHERE table_name = 'tickets'"""
    )

    # ------------------------------------------------------------------
    # 10. REVIEWS (72 authentic multi-language EN/UZ/RU verified reviews across 2026!)
    # ------------------------------------------------------------------
    curated_reviews = [
        (4, 1, 5, "Acoustic clarity at Humo Arena was unreal — the Interstellar organ finale gave goosebumps.", "2026-12-10 21:14:00"),
        (5, 1, 5, "VIP Floor view was crystal clear and instant QR scanning took 3 seconds at Gate B.", "2026-12-12 18:40:00"),
        (6, 1, 4, "Incredible orchestra performance, easy seat selection on the curved arena map.", "2026-12-14 20:05:00"),
        (11, 1, 5, "Humo Arenada akustika juda zo'r! Joy tanlash xaritasi aniq va tez ishladi.", "2026-12-16 15:30:00"),
        (12, 1, 5, "Потрясающая атмосфера, QR-билеты прошли на входе моментально без очереди!", "2026-12-18 19:12:00"),
        (4, 2, 5, "Alisher Navoi Opera Theatre looked majestic and the live pit orchestra was flawless.", "2026-12-08 22:00:00"),
        (7, 2, 5, "Royal side boxes offered an unforgettable ballet angle. Zero queue with digital passes.", "2026-12-11 21:30:00"),
        (14, 2, 5, "Alisher Navoiy teatrining lojalari juda qulay, chipta olish 1 daqiqa ham olmadi.", "2026-12-15 17:45:00"),
        (6, 3, 5, "Electric derby atmosphere at Milliy Stadium under the floodlights!", "2026-12-09 20:20:00"),
        (5, 3, 4, "West VIP Tribune had a perfect midfield view, super fast checkout with promo code.", "2026-12-13 13:10:00"),
        (15, 3, 5, "Paxtakor vs Bunyodkor derbisiga guruh bo'lib Split-Bill orqali oldik — juda qulay!", "2026-12-17 16:55:00"),
        (4, 4, 5, "Warm golden lighting and world-class saxophone improvisation at Magic City.", "2026-12-07 20:40:00"),
        (7, 4, 5, "Cozy amphitheater acoustics — almost sold out for a reason!", "2026-12-14 19:20:00"),
        (5, 5, 5, "Laser choreography + electric violins blew the roof off Turkiston Palace.", "2026-12-11 22:15:00"),
        (6, 6, 4, "Hilarious setlist, intimate theater seating, great Friday evening show.", "2026-12-16 23:05:00"),
        (4, 7, 5, "Magical New Year Eve orchestral arrangement — unforgettable finale!", "2026-12-19 18:10:00"),
        (7, 7, 5, "The blend of chamber strings and traditional maqom gave chills.", "2026-12-20 12:40:00"),
    ]

    historical_review_templates = [
        (5, "Flawless box-office experience from curved seat map to fast turnstile QR scan."),
        (5, "Zo'r tashkil etilgan tadbir! Hamyon orqali to'lov va QR chipta juda qulay."),
        (5, "Отличная организация и звук, обязательно пойдем еще раз через STAGEPASS."),
        (4, "Great energy and clear sightlines from the Lower Bowl; parking add-on saved 20 minutes."),
        (5, "Unforgettable Tashkent evening — the live acoustics exceeded every expectation."),
        (4, "Bilet narxlari shaffof, hech qanday yashirin komissiyasiz tez rasmiylashtirdik."),
        (5, "Booked 4 adjacent seats with friends using Split-Bill. Zero stress at the doors."),
        (5, "Best venue night of 2026! Worth every sum for the VIP tier experience."),
        (4, "Удобная 3D-карта зала — сразу видно угол обзора сцены перед покупкой."),
        (5, "Tashkent needed a modern ticketing platform like this. Instant delivery and crisp UI."),
    ]

    reviews_to_insert = list(curated_reviews)
    existing_pairs = {(u, e) for (u, e, _, _, _) in curated_reviews}

    # Add authentic historical reviews across events 1..17 (especially COMPLETED shows 11..17!)
    for eid in range(1, 18):
        spec = events_spec[eid - 1]
        ev_dt = datetime.strptime(spec[7], "%Y-%m-%d %H:%M")
        buyers = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT user_id FROM orders WHERE event_id = ? AND user_id IN (SELECT user_id FROM users WHERE is_active = 1)",
                (eid,),
            ).fetchall()
        ]
        rng.shuffle(buyers)
        target_reviews = 5 if eid >= 11 else 3
        added = 0
        for uid in buyers:
            if added >= target_reviews:
                break
            if (uid, eid) in existing_pairs:
                continue
            rating, comment = rng.choice(historical_review_templates)
            if eid >= 11:
                rev_dt = ev_dt + timedelta(hours=rng.randint(3, 72))
            else:
                rev_dt = datetime(2026, 12, rng.randint(5, 22), rng.randint(10, 22), rng.randint(0, 59))
            reviews_to_insert.append((uid, eid, rating, comment, rev_dt.strftime("%Y-%m-%d %H:%M:%S")))
            existing_pairs.add((uid, eid))
            added += 1

    conn.executemany(
        "INSERT INTO reviews (user_id, event_id, rating, comment, created_at) VALUES (?, ?, ?, ?, ?)",
        reviews_to_insert,
    )

    # ------------------------------------------------------------------
    # 12. SAVED_EVENTS (Customer Wishlist Bookmarks)
    # ------------------------------------------------------------------
    saved_pairs: set[tuple[int, int]] = {(4, 1), (4, 4), (4, 5), (5, 2), (5, 3), (6, 1), (6, 6)}
    for uid in active_customer_ids[4:30]:
        for eid in rng.sample(range(1, 11), rng.randint(1, 3)):
            saved_pairs.add((uid, eid))
    conn.executemany("INSERT INTO saved_events (user_id, event_id) VALUES (?, ?)", sorted(saved_pairs))

    # ------------------------------------------------------------------
    # 13. ADDONS & 14. ORDER_ADDONS
    # ------------------------------------------------------------------
    addons_data = [
        ("ADD-PARK", "VIP Venue Parking Pass", "Reserved covered parking 2 min from main entrance", 45000, "PARKING"),
        ("ADD-FAST", "Fast-Track Gate Entry", "Priority QR lane with zero queue at venue doors", 35000, "ENTRY"),
        ("ADD-PROG", "Collector's Program Booklet", "Full-color printed commemorative program at pickup desk", 30000, "MERCH"),
        ("ADD-LOUNGE", "Intermission VIP Lounge", "Private lounge refreshments, seating & coat check", 90000, "LOUNGE"),
    ]
    conn.executemany(
        "INSERT INTO addons (addon_code, name, description, price, category) VALUES (?, ?, ?, ?, ?)",
        addons_data,
    )
    addon_prices = {1: 45000, 2: 35000, 3: 30000, 4: 90000}

    sample_orders = [r[0] for r in conn.execute("SELECT order_id FROM orders WHERE order_status = 'CONFIRMED' ORDER BY order_id ASC LIMIT 120")]
    order_addons_rows: list[tuple[int, int, int, int]] = []
    if len(sample_orders) >= 3:
        order_addons_rows.extend([
            (sample_orders[0], 2, 1, 35000),
            (sample_orders[0], 1, 1, 45000),
            (sample_orders[1], 3, 1, 30000),
            (sample_orders[2], 4, 1, 90000),
        ])
    for oid in sample_orders[3:]:
        if rng.random() < 0.28:
            aid = rng.choice([1, 2, 3, 4])
            order_addons_rows.append((oid, aid, 1, addon_prices[aid]))
    conn.executemany(
        "INSERT OR IGNORE INTO order_addons (order_id, addon_id, quantity, unit_price) VALUES (?, ?, ?, ?)",
        order_addons_rows,
    )

    # ------------------------------------------------------------------
    # 16. RESALE_LISTINGS (6 ACTIVE incl. SOLD_OUT Event #8 + 12 historical SOLD resales!)
    # ------------------------------------------------------------------
    active_resale_candidates = conn.execute(
        """SELECT t.ticket_id, o.user_id, t.event_id, t.price_paid
           FROM tickets t
           JOIN orders o ON o.order_id = t.order_id
           WHERE t.ticket_status = 'VALID'
             AND o.user_id != 4
             AND t.event_id IN (1, 2, 3, 4, 5, 8)
           GROUP BY t.event_id
           ORDER BY t.event_id ASC"""
    ).fetchall()
    for tid, seller_id, eid, orig_price in active_resale_candidates:
        factor = 1.15 if eid == 8 else 1.08 if eid in (1, 4) else 0.95 if eid == 3 else 1.05
        asking = round_uzs(orig_price * factor)
        conn.execute(
            """INSERT INTO resale_listings (ticket_id, seller_id, event_id, original_price, asking_price, status, created_at)
               VALUES (?, ?, ?, ?, ?, 'ACTIVE', ?)""",
            (tid, seller_id, eid, orig_price, asking, f"2026-12-{rng.randint(15, 22):02d} {rng.randint(10, 21):02d}:15:00"),
        )

    # Second active resale ticket specifically on SOLD_OUT event #8
    extra_e8 = conn.execute(
        """SELECT t.ticket_id, o.user_id, t.price_paid
           FROM tickets t JOIN orders o ON o.order_id = t.order_id
           WHERE t.event_id = 8 AND t.ticket_status = 'VALID'
             AND t.ticket_id NOT IN (SELECT ticket_id FROM resale_listings)
           LIMIT 1"""
    ).fetchone()
    if extra_e8:
        tid, sid, orig = extra_e8
        conn.execute(
            """INSERT INTO resale_listings (ticket_id, seller_id, event_id, original_price, asking_price, status, created_at)
               VALUES (?, ?, 8, ?, ?, 'ACTIVE', '2026-12-21 17:45:00')""",
            (tid, sid, orig, round_uzs(orig * 1.10)),
        )

    # Historical SOLD fan resales across 2026 completed shows
    hist_resales = conn.execute(
        """SELECT t.ticket_id, o.user_id, t.event_id, t.price_paid, t.created_at
           FROM tickets t JOIN orders o ON o.order_id = t.order_id
           WHERE t.event_id IN (11, 12, 13, 14, 15, 16, 17)
             AND t.ticket_status = 'USED'
           GROUP BY t.event_id"""
    ).fetchall()
    for tid, seller_id, eid, orig_price, cts in hist_resales:
        asking = round_uzs(orig_price * rng.choice([1.0, 1.05, 1.10]))
        conn.execute(
            """INSERT INTO resale_listings (ticket_id, seller_id, event_id, original_price, asking_price, status, created_at, sold_at)
               VALUES (?, ?, ?, ?, ?, 'SOLD', ?, ?)""",
            (tid, seller_id, eid, orig_price, asking, cts, cts),
        )

    # ------------------------------------------------------------------
    # 17 & 18. SPLIT_GROUPS + SPLIT_SHARES (1 active SPL-401 for Azizbek + 5 historical COMPLETED splits)
    # ------------------------------------------------------------------
    split_seats = conn.execute(
        """SELECT seat_id, seat_price FROM vw_seat_availability
           WHERE event_id = 4 AND seat_status = 'AVAILABLE'
           ORDER BY display_order ASC, row_label ASC, seat_number ASC
           LIMIT 2"""
    ).fetchall()
    if len(split_seats) == 2:
        s1_id, s1_p = split_seats[0]
        s2_id, s2_p = split_seats[1]
        scur = conn.execute(
            """INSERT INTO split_groups (split_code, event_id, organizer_user_id, total_amount, status, created_at)
               VALUES ('SPL-401', 4, 5, ?, 'PENDING', '2026-12-22 18:10:00')""",
            (s1_p + s2_p + 24000,),
        )
        sid_grp = scur.lastrowid
        conn.execute(
            """INSERT INTO split_shares (split_id, user_id, seat_id, amount_due, status, paid_at)
               VALUES (?, 5, ?, ?, 'PAID', '2026-12-22 18:10:05')""",
            (sid_grp, s1_id, s1_p + 12000),
        )
        conn.execute(
            """INSERT INTO split_shares (split_id, user_id, seat_id, amount_due, status)
               VALUES (?, 4, ?, ?, 'PENDING')""",
            (sid_grp, s2_id, s2_p + 12000),
        )
        conn.execute(
            """INSERT INTO notifications (user_id, kind, title, body, ref_id, created_at)
               VALUES (4, 'SPLIT_INVITE', 'Split-Bill Invite from Malika',
                       'Malika Umarova reserved 2 seats for Magic City Golden Hour Jazz Night. Pay your share (' || ? || ' UZS) to confirm.', ?, '2026-12-22 18:10:06')""",
            (f"{s2_p + 12000:,}", sid_grp),
        )

    # 5 historical completed split-bill groups across 2026
    for sp_idx, hist_eid in enumerate([11, 12, 13, 14, 16], start=301):
        h_tickets = conn.execute(
            "SELECT seat_id, price_paid, created_at FROM tickets WHERE event_id = ? LIMIT 2",
            (hist_eid,),
        ).fetchall()
        if len(h_tickets) == 2:
            org_u, pal_u = active_customer_ids[sp_idx % 12], active_customer_ids[(sp_idx + 3) % 12]
            if pal_u == org_u:
                pal_u = active_customer_ids[(sp_idx + 4) % 12]
            tot = h_tickets[0][1] + h_tickets[1][1] + 20000
            ts = h_tickets[0][2]
            gcur = conn.execute(
                """INSERT INTO split_groups (split_code, event_id, organizer_user_id, total_amount, status, created_at)
                   VALUES (?, ?, ?, ?, 'COMPLETED', ?)""",
                (f"SPL-{sp_idx}", hist_eid, org_u, tot, ts),
            )
            gid = gcur.lastrowid
            conn.execute(
                "INSERT INTO split_shares (split_id, user_id, seat_id, amount_due, status, paid_at) VALUES (?, ?, ?, ?, 'PAID', ?)",
                (gid, org_u, h_tickets[0][0], h_tickets[0][1] + 10000, ts),
            )
            conn.execute(
                "INSERT INTO split_shares (split_id, user_id, seat_id, amount_due, status, paid_at) VALUES (?, ?, ?, ?, 'PAID', ?)",
                (gid, pal_u, h_tickets[1][0], h_tickets[1][1] + 10000, ts),
            )

    # ------------------------------------------------------------------
    # 19. NOTIFICATIONS (Realistic inbox across users)
    # ------------------------------------------------------------------
    conn.executemany(
        "INSERT INTO notifications (user_id, kind, title, body, ref_id, is_read, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        [
            (4, "LOYALTY_REWARD", "Silver Tier Unlocked (3% Off)", "You reached 920 STAGEPASS Points — redeem up to 90,000 UZS at checkout.", None, 0, "2026-12-18 11:20:00"),
            (4, "SYSTEM", "Welcome to STAGEPASS Tashkent", "Your 2026 season recap: 2 concerts attended across Humo Arena & Magic City.", None, 1, "2026-11-30 09:00:00"),
            (5, "LOYALTY_REWARD", "Gold VIP Status Active (5% Off)", "1,850 STAGEPASS Points active on your account with complimentary Fast-Track.", None, 0, "2026-12-19 14:00:00"),
            (6, "RESALE_SOLD", "Resale Payout Credited", "Your verified resale ticket sold cleanly; 95% payout credited to your wallet.", None, 1, "2026-10-12 16:30:00"),
            (7, "SYSTEM", "Waitlist Priority Active", "You are #1 in line for VIP Floor alerts on Hans Zimmer Tribute at Humo Arena.", 1, 0, "2026-12-20 10:15:00"),
        ],
    )

    # ------------------------------------------------------------------
    # 20. EVENT_WAITLIST (Nodira stays #1 FIFO on Event 1; plus 6 fans waiting on SOLD_OUT Event #8!)
    # ------------------------------------------------------------------
    waitlist_rows = [
        (1, 7, "VIP", "WAITING", "2026-12-15 11:00:00"),
        (2, 6, "VIP", "WAITING", "2026-12-16 14:20:00"),
        (4, 5, "ANY", "WAITING", "2026-12-18 09:45:00"),
        (8, 4, "VIP", "WAITING", "2026-12-19 19:00:00"),
        (8, 11, "ANY", "WAITING", "2026-12-19 20:15:00"),
        (8, 12, "LOWER", "WAITING", "2026-12-20 08:30:00"),
        (8, 13, "ANY", "WAITING", "2026-12-20 15:10:00"),
        (8, 14, "BALCONY", "WAITING", "2026-12-21 11:40:00"),
        (8, 15, "VIP", "WAITING", "2026-12-22 13:05:00"),
    ]
    conn.executemany(
        "INSERT INTO event_waitlist (event_id, user_id, tier_code, status, created_at) VALUES (?, ?, ?, ?, ?)",
        waitlist_rows,
    )

    # ------------------------------------------------------------------
    # 21. LOYALTY_LEDGER (Full 2026 point history across members)
    # ------------------------------------------------------------------
    loyalty_rows = [
        (4, 140, "Attended Navruz Open-Air Acoustic Festival", "2026-03-21 22:00:00"),
        (4, 210, "Attended Independence Day Philharmonic Symphony", "2026-09-01 22:30:00"),
        (4, 420, "Booked 2 VIP Floor passes — Hans Zimmer Tribute", "2026-11-18 19:22:10"),
        (4, 210, "Booked 2 Main Parterre passes — Swan Lake Gala", "2026-11-26 14:15:40"),
        (4, 150, "Booked 2 West VIP passes — Tashkent Football Derby", "2026-12-05 18:05:12"),
        (4, -210, "Redeemed loyalty discount at checkout", "2026-12-05 18:05:12"),
        (5, 950, "2026 Season bookings across Humo Arena & Navoi Opera", "2026-08-15 19:00:00"),
        (5, 900, "Verified early-bird Gold VIP supporter bonus", "2026-11-01 12:00:00"),
        (6, 310, "Matchday bookings at Milliy Stadium", "2026-05-09 20:00:00"),
        (6, 180, "Tashkent Comedy Club & Stand-Up passes", "2026-08-15 20:00:00"),
        (7, 620, "Classical ballet & jazz night reservations", "2026-10-24 19:00:00"),
    ]
    for uid in active_customer_ids[4:28]:
        pts = rng.choice([120, 240, 380, 560, 740, 1120, 1650])
        m = rng.randint(2, 12)
        loyalty_rows.append((uid, pts, "2026 Tashkent Box-Office Ticket Rewards", f"2026-{m:02d}-{rng.randint(1, 25):02d} 14:00:00"))

    conn.executemany(
        "INSERT INTO loyalty_ledger (user_id, points_delta, reason, created_at) VALUES (?, ?, ?, ?)",
        loyalty_rows,
    )

    # ------------------------------------------------------------------
    # 22. EVENT_SCHEDULE (Normalized Setlist & Timeline for all 18 events)
    # ------------------------------------------------------------------
    schedule_rows = [
        (1, "18:30", "Doors & Lounge Open", "QR gate entry, VIP parking shuttle, and foyer reception", 1),
        (1, "19:30", "Act I — Inception & Dune Suite", "80-piece orchestra opens with brass fanfare and live synth bass", 2),
        (1, "20:25", "Intermission", "20-minute break with Intermission VIP Lounge access", 3),
        (1, "20:45", "Act II — Gladiator & Interstellar Organ Finale", "Full choir, pipe organ, and synchronized arena lighting", 4),
        (2, "18:15", "Theatre Doors Open", "Historic foyer open; program booklets at pickup desk", 1),
        (2, "19:00", "Act I & II — Royal Courtyard & Lakeside", "Live pit orchestra and prima ballerina corps de ballet", 2),
        (2, "20:15", "Intermission", "25-minute foyer promenade", 3),
        (2, "20:40", "Act III & IV — Black Swan Pas de Deux & Finale", "Grand finale with full company curtain call", 4),
        (3, "18:30", "Stadium Gates Open", "North, South, East, and West VIP turnstiles open", 1),
        (3, "19:20", "Squad Warm-Up", "Pakhtakor and Bunyodkor take the pitch under floodlights", 2),
        (3, "20:00", "First Half Kickoff", "45 minutes of Tashkent Super League derby football", 3),
        (3, "21:00", "Second Half & Full Time", "Decisive second half and trophy presentation", 4),
        (4, "18:00", "Amphitheater Gates Open", "Golden hour seating and acoustic soundcheck", 1),
        (4, "19:00", "Set I — Silk Road Quartet", "Original Tashkent jazz standards and upright bass solos", 2),
        (4, "20:15", "Set II — Midnight Saxophone Jam", "Guest soloists under open night sky", 3),
        (5, "19:00", "Doors Open", "Lobby light installation and merch booth", 1),
        (5, "20:00", "Analog Prelude", "Modular synth warm-up and laser calibration", 2),
        (5, "20:30", "Main Set — Electric Strings & Visuals", "90-minute nonstop audiovisual performance", 3),
        (6, "19:30", "Doors & Seating", "Find seats early — no entry during live taping", 1),
        (6, "20:30", "Opening Comics (3 Sets)", "Local Tashkent and Almaty touring headliners", 2),
        (6, "21:30", "Main Headline Special", "60-minute uncut live comedy taping", 3),
        (7, "19:00", "Gala Doors Open", "Festive reception at Humo Arena", 1),
        (7, "20:00", "Viennese Waltzes & Uzbek Maqom", "Chamber orchestra festive program", 2),
        (7, "21:30", "New Year Finale Encore", "Full orchestral celebration and confetti drop", 3),
        (8, "18:30", "Candlelight Doors Open", "2,000-candle amphitheater lighting and foyer coffee bar", 1),
        (8, "19:30", "Acoustic Brass Overture", "Tashkent Brass Ensemble acoustic winter suite", 2),
        (8, "20:40", "Neo-Soul Encore", "Guest vocalists and intimate acoustic finale", 3),
        (9, "18:15", "Arena Doors Open", "Navruz cultural lobby showcase and hospitality lounges", 1),
        (9, "19:30", "Dutar & Symphony Overture", "Uzbek folk virtuosos with 70-piece philharmonic", 2),
        (9, "20:45", "360° Laser Spring Finale", "Synchronized arena projection mapping spectacle", 3),
        (10, "17:45", "Arena Gates & Fan Zone", "Meet-and-greet and merchandise stalls open", 1),
        (10, "19:00", "Champions Cup Tip-Off", "First half championship futsal showdown", 2),
        (10, "20:00", "Halftime Freestyle & Final Half", "Trophy ceremony and MVP awards", 3),
    ]
    for hist_eid in range(11, 19):
        spec = events_spec[hist_eid - 1]
        schedule_rows.extend([
            (hist_eid, spec[8], "Doors & QR Turnstiles", "Verified digital pass check-in at venue entrance", 1),
            (hist_eid, spec[7].split(" ")[1], f"Main Program — {spec[2]}", spec[1], 2),
        ])
    conn.executemany(
        "INSERT INTO event_schedule (event_id, slot_time, title, detail, display_order) VALUES (?, ?, ?, ?, ?)",
        schedule_rows,
    )

    conn.commit()

    if export_sql:
        with SEED_SQL_PATH.open("w", encoding="utf-8") as f:
            f.write("-- STAGEPASS Standalone SQLite Dump (22 Tables, 1-Year Production Seed, 4 Views, 8 Triggers)\n")
            for line in conn.iterdump():
                f.write(f"{line}\n")

    counts = {
        tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        for tbl in [
            "users", "venues", "venue_sections", "seats", "categories",
            "events", "promo_codes", "orders", "tickets", "reviews",
            "audit_logs", "saved_events", "addons", "order_addons",
            "seat_holds", "resale_listings", "split_groups", "split_shares",
            "notifications", "event_waitlist", "loyalty_ledger", "event_schedule",
        ]
    }
    conn.close()
    print("STAGEPASS 1-Year Production DB built successfully (22 tables, 8 triggers):", counts)


if __name__ == "__main__":
    build_database()
