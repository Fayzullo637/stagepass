"""
STAGEPASS — Publication-Grade TTPU LMS Documentation & Presentation Generator (v3)
Generates:
  1. docs/er_diagram.svg + docs/er_diagram.png (Crisp Vector Crow's Foot ER Diagram — 22 tables)
  2. docs/STAGEPASS_Database_Project_Report.pdf (A4 PDF covering all 12 TTPU LMS requirements)
  3. docs/STAGEPASS_Presentation.pptx (14-slide dark-obsidian executive deck + Uzbek Speaker Notes)
  4. docs/STAGEPASS_Presentation_Web.html (Interactive offline 16:9 web presentation + Presenter Script)
  5. docs/Defense_Playbook_2_Students.md (2-student live defense & slide-by-slide timing guide)
  6. LMS_SUBMISSION/ folder + STAGEPASS_LMS_Submission.zip
"""

from __future__ import annotations

import base64
import html
import json
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database.queries import QUERIES
from database.seed_data import DB_PATH

DOCS_DIR = ROOT / "docs"
SHOTS_DIR = DOCS_DIR / "screenshots"
LMS_DIR = ROOT / "LMS_SUBMISSION"

LIVE_URL = "https://stagepass-tashkent.onrender.com/"
GITHUB_URL = "https://github.com/Fayzullo637/stagepass"


def img_to_data_uri(path: Path) -> str:
    raw = path.read_bytes()
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


def load_live_stats() -> dict:
    """Query exact live 1-year production counts directly from stagepass.db."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

    table_order = [
        "users", "venues", "venue_sections", "seats", "categories",
        "events", "promo_codes", "orders", "tickets", "reviews",
        "audit_logs", "saved_events", "addons", "order_addons",
        "seat_holds", "resale_listings", "split_groups", "split_shares",
        "notifications", "event_waitlist", "loyalty_ledger", "event_schedule",
    ]
    table_meta = []
    counts: dict[str, int] = {}
    for t in table_order:
        cnt = int(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
        counts[t] = cnt
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        fks = conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()
        pk_cols = [c["name"] for c in cols if c["pk"]]
        fk_desc = [f"{f['from']} → {f['table']}.{f['to']}" for f in fks]
        table_meta.append((t, cnt, ", ".join(pk_cols), ", ".join(fk_desc) or "—", len(cols)))

    net_revenue = int(
        conn.execute(
            "SELECT COALESCE(SUM(price_paid), 0) FROM tickets WHERE ticket_status IN ('VALID','USED')"
        ).fetchone()[0]
    )
    gross_orders = int(
        conn.execute(
            "SELECT COALESCE(SUM(total_amount), 0) FROM orders WHERE order_status IN ('CONFIRMED','PARTIAL_REFUND')"
        ).fetchone()[0]
    )
    active_passes = int(
        conn.execute("SELECT COUNT(*) FROM tickets WHERE ticket_status IN ('VALID','USED')").fetchone()[0]
    )
    refunded_passes = int(
        conn.execute("SELECT COUNT(*) FROM tickets WHERE ticket_status = 'REFUNDED'").fetchone()[0]
    )
    occ_row = conn.execute(
        "SELECT ROUND(AVG(occupancy_pct), 1) FROM vw_organizer_revenue WHERE status != 'CANCELLED'"
    ).fetchone()
    avg_occupancy = float(occ_row[0]) if occ_row and occ_row[0] is not None else 0.0

    event_statuses = dict(conn.execute("SELECT status, COUNT(*) FROM events GROUP BY status").fetchall())
    role_counts = dict(conn.execute("SELECT role, COUNT(*) FROM users GROUP BY role").fetchall())
    suspended_users = int(conn.execute("SELECT COUNT(*) FROM users WHERE is_active = 0").fetchone()[0])
    views_rows = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='view' ORDER BY name"
    ).fetchall()
    triggers_rows = conn.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
    ).fetchall()
    indexes_count = int(
        conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='index' AND sql IS NOT NULL").fetchone()[0]
    )

    query_blocks = []
    for q in QUERIES:
        if q["is_dml"]:
            conn.execute("BEGIN")
            cur = conn.execute(q["sqlite_sql"])
            affected = cur.rowcount
            vcur = conn.execute(q["verify_sql"])
            cols = [d[0] for d in vcur.description]
            rows = [list(r) for r in vcur.fetchall()[:6]]
            conn.execute("ROLLBACK")
            note = f"Sandboxed DML ({affected} row(s) affected, rolled back after preview)"
        else:
            cur = conn.execute(q["sqlite_sql"])
            cols = [d[0] for d in cur.description]
            all_rows = cur.fetchall()
            rows = [list(r) for r in all_rows[:5]]
            note = f"Returned {len(all_rows)} row(s)" + (" (showing top 5)" if len(all_rows) > 5 else "")
        query_blocks.append((q, cols, rows, note))

    conn.close()
    return {
        "counts": counts,
        "table_meta": table_meta,
        "net_revenue": net_revenue,
        "gross_orders": gross_orders,
        "active_passes": active_passes,
        "refunded_passes": refunded_passes,
        "avg_occupancy": avg_occupancy,
        "event_statuses": event_statuses,
        "role_counts": role_counts,
        "suspended_users": suspended_users,
        "views_rows": views_rows,
        "triggers_rows": triggers_rows,
        "indexes_count": indexes_count,
        "query_blocks": query_blocks,
    }


# ---------------------------------------------------------------------------
# 1. Crisp Orthogonal Crow's Foot ER Diagram (SVG -> PNG via Chrome)
# ---------------------------------------------------------------------------
def build_er_diagram_svg() -> str:
    entities = [
        # Row 1: Core Reference Entities
        ("users", 40, 40, [
            ("PK", "user_id", "INT"),
            ("UQ", "username", "TEXT"),
            ("", "full_name", "TEXT"),
            ("UQ", "email", "TEXT"),
            ("CK", "role", "ADM|ORG|CUS"),
            ("CK", "wallet_balance", "INT >= 0"),
            ("CK", "is_active", "0 | 1"),
        ]),
        ("categories", 360, 40, [
            ("PK", "category_id", "INT"),
            ("UQ", "slug", "TEXT"),
            ("UQ", "name", "TEXT"),
            ("", "description", "TEXT"),
        ]),
        ("venues", 680, 40, [
            ("PK", "venue_id", "INT"),
            ("UQ", "venue_code", "TEXT"),
            ("", "name", "TEXT"),
            ("", "district", "TEXT"),
            ("CK", "capacity", "INT > 0"),
            ("CK", "venue_type", "TEXT"),
        ]),
        ("promo_codes", 1000, 40, [
            ("PK", "promo_id", "INT"),
            ("UQ", "code", "TEXT"),
            ("CK", "discount_pct", "1..80"),
            ("CK", "max_uses", "INT > 0"),
            ("CK", "used_count", "<= max"),
            ("", "expires_at", "TEXT"),
        ]),
        # Row 2: Event & Physical Seating Hierarchy
        ("reviews", 40, 320, [
            ("PK", "review_id", "INT"),
            ("FK", "user_id", "-> users"),
            ("FK", "event_id", "-> events"),
            ("CK", "rating", "1..5"),
            ("", "comment", "TEXT"),
        ]),
        ("events", 360, 290, [
            ("PK", "event_id", "INT"),
            ("UQ", "event_code", "TEXT"),
            ("FK", "venue_id", "-> venues"),
            ("FK", "category_id", "-> categories"),
            ("FK", "organizer_id", "-> users"),
            ("", "title / artist", "TEXT"),
            ("", "event_date", "TEXT"),
            ("CK", "base_price", "INT > 0"),
            ("CK", "status", "ON_SALE|..."),
        ]),
        ("venue_sections", 680, 290, [
            ("PK", "section_id", "INT"),
            ("FK", "venue_id", "-> venues"),
            ("", "section_name", "TEXT"),
            ("CK", "tier_code", "VIP|LOW|BAL"),
            ("CK", "price_multiplier", "REAL"),
            ("", "color_hex", "TEXT"),
        ]),
        ("seats", 1000, 290, [
            ("PK", "seat_id", "INT"),
            ("FK", "venue_id", "-> venues"),
            ("FK", "section_id", "-> sections"),
            ("", "row_label", "TEXT"),
            ("CK", "seat_number", "INT > 0"),
            ("", "x_pos, y_pos", "REAL"),
        ]),
        # Row 3: Transactional Core & Audit
        ("audit_logs", 40, 600, [
            ("PK", "log_id", "INT"),
            ("", "table_name", "TEXT"),
            ("", "record_id", "INT"),
            ("", "action_type", "TEXT"),
            ("FK", "actor_user_id", "-> users"),
            ("", "summary", "TEXT"),
        ]),
        ("orders", 360, 600, [
            ("PK", "order_id", "INT"),
            ("UQ", "order_code", "TEXT"),
            ("FK", "user_id", "-> users"),
            ("FK", "event_id", "-> events"),
            ("FK", "promo_id", "-> promos"),
            ("CK", "total_amount", "INT >= 0"),
            ("CK", "order_status", "CONFIRMED|..."),
        ]),
        ("tickets", 760, 600, [
            ("PK", "ticket_id", "INT"),
            ("UQ", "ticket_code", "TEXT"),
            ("FK", "order_id", "-> orders"),
            ("FK", "event_id", "-> events"),
            ("FK", "seat_id", "-> seats"),
            ("CK", "price_paid", "INT >= 0"),
            ("CK", "ticket_status", "VALID|USED|REF"),
        ]),
        ("saved_events", 1045, 580, [
            ("PK", "user_id", "FK -> users"),
            ("PK", "event_id", "FK -> events"),
            ("", "saved_at", "TEXT"),
        ]),
        ("order_addons", 1045, 700, [
            ("PK", "order_id", "FK -> orders"),
            ("PK", "addon_id", "FK -> addons"),
            ("CK", "quantity", "INT > 0"),
            ("CK", "unit_price", "INT >= 0"),
        ]),
        ("addons", 40, 770, [
            ("PK", "addon_id", "INT"),
            ("UQ", "addon_code", "TEXT"),
            ("", "name", "TEXT"),
            ("CK", "price", "INT >= 0"),
            ("CK", "category", "PARK|ENT|..."),
        ]),
        # Row 4: Live Platform Entities (Holds, Resale, Splits, Waitlist, Loyalty, Schedule)
        ("seat_holds", 40, 955, [
            ("PK", "hold_id", "INT"),
            ("FK", "event_id", "-> events"),
            ("FK", "seat_id", "-> seats"),
            ("FK", "user_id", "-> users"),
            ("", "expires_at", "TEXT (+5m)"),
        ]),
        ("resale_listings", 360, 955, [
            ("PK", "listing_id", "INT"),
            ("UQ", "ticket_id", "FK -> tickets"),
            ("FK", "seller_id", "-> users"),
            ("CK", "asking_price", "<= 120%"),
            ("CK", "status", "ACT|SOLD|CANC"),
        ]),
        ("split_groups", 680, 955, [
            ("PK", "split_id", "INT"),
            ("UQ", "split_code", "TEXT"),
            ("FK", "event_id", "-> events"),
            ("FK", "organizer_id", "-> users"),
            ("CK", "status", "PEND|COMP|CANC"),
        ]),
        ("split_shares", 1000, 955, [
            ("PK", "share_id", "INT"),
            ("FK", "split_id", "-> split_grp"),
            ("FK", "user_id", "-> users"),
            ("FK", "seat_id", "-> seats"),
            ("CK", "status", "PEND|PAID|DEC"),
        ]),
        ("notifications", 40, 1135, [
            ("PK", "notif_id", "INT"),
            ("FK", "user_id", "-> users"),
            ("CK", "kind", "SPLIT|WAIT|..."),
            ("", "title / body", "TEXT"),
            ("CK", "is_read", "0 | 1"),
        ]),
        ("event_waitlist", 360, 1135, [
            ("PK", "waitlist_id", "INT"),
            ("FK", "event_id", "-> events"),
            ("FK", "user_id", "-> users"),
            ("CK", "tier_code", "ANY|VIP|..."),
            ("CK", "status", "WAIT|NOTIF"),
        ]),
        ("loyalty_ledger", 680, 1135, [
            ("PK", "entry_id", "INT"),
            ("FK", "user_id", "-> users"),
            ("", "points_delta", "INT"),
            ("FK", "order_id", "-> orders"),
            ("", "reason", "TEXT"),
        ]),
        ("event_schedule", 1000, 1135, [
            ("PK", "schedule_id", "INT"),
            ("FK", "event_id", "-> events"),
            ("", "slot_time", "TEXT"),
            ("", "title", "TEXT"),
            ("", "display_order", "INT"),
        ]),
    ]

    box_w = 265
    row_h = 22
    hdr_h = 30

    svg_parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1320 1315" width="1320" height="1315" style="font-family: Inter, Segoe UI, Arial, sans-serif; background:#FAFAF9;">',
        '<defs>',
        '<marker id="one" markerWidth="12" markerHeight="12" refX="6" refY="6" orient="auto">',
        '  <line x1="6" y1="1" x2="6" y2="11" stroke="#475569" stroke-width="1.8"/>',
        '</marker>',
        '<marker id="many" markerWidth="14" markerHeight="14" refX="12" refY="7" orient="auto">',
        '  <path d="M 1 7 L 12 2 M 1 7 L 12 7 M 1 7 L 12 12" fill="none" stroke="#E11D48" stroke-width="1.7"/>',
        '</marker>',
        '</defs>',
        '<text x="40" y="24" font-size="14" font-weight="800" fill="#111827">STAGEPASS — Normalized 3NF Entity-Relationship Diagram (22 Tables · Crow\'s Foot Notation)</text>',
        '<text x="1265" y="24" text-anchor="end" font-size="11" font-weight="600" fill="#6B7280">PK = Primary Key · FK = Foreign Key · UQ = Unique · CK = Check</text>',
    ]

    rels = [
        ("M 172 232 L 172 320", "1 : N", 190, 276),
        ("M 40 120 L 18 120 L 18 680 L 40 680", "1 : N", 28, 520),
        ("M 305 140 L 332 140 L 332 390 L 360 390", "1 : N (organizes)", 320, 265),
        ("M 492 162 L 492 290", "1 : N", 514, 232),
        ("M 680 150 L 650 150 L 650 350 L 625 350", "1 : N", 652, 245),
        ("M 812 206 L 812 290", "1 : N (CASCADE)", 865, 252),
        ("M 945 380 L 1000 380", "1 : N", 972, 370),
        ("M 945 145 L 972 145 L 972 335 L 1000 335", "1 : N", 972, 245),
        ("M 360 410 L 305 410", "1 : N", 332, 400),
        ("M 492 522 L 492 600", "1 : N", 512, 565),
        ("M 172 465 L 172 558 L 415 558 L 415 600", "1 : N (places)", 295, 548),
        ("M 1132 206 L 1132 248 L 1285 248 L 1285 820 L 492 820 L 492 788", "0..1 : N (applies)", 890, 812),
        ("M 625 695 L 760 695", "1 : N (CASCADE)", 692, 685),
        ("M 625 465 L 692 465 L 692 655 L 760 655", "1 : N", 712, 560),
        ("M 1030 456 L 1030 580 L 892 580 L 892 600", "1 : N (booked)", 960, 570),
        ("M 625 505 L 1175 505 L 1175 580", "1 : N (saved)", 1140, 540),
        ("M 492 788 L 492 858 L 1175 858 L 1175 824", "1 : N (upgrades)", 835, 848),
        ("M 305 892 L 1220 892 L 1220 824", "1 : N", 760, 882),
        ("M 945 1030 L 1000 1030", "1 : N", 972, 1016),
        ("M 820 792 L 820 926 L 492 926 L 492 955", "1 : 0..1 (resale)", 660, 918),
        ("M 18 680 L 18 1205 L 40 1205", "1 : N", 20, 1110),
    ]

    for d, lbl, lx, ly in rels:
        svg_parts.append(
            f'<path d="{d}" fill="none" stroke="#94A3B8" stroke-width="1.6" marker-start="url(#one)" marker-end="url(#many)"/>'
        )
        svg_parts.append(
            f'<rect x="{lx-34}" y="{ly-10}" width="68" height="15" rx="4" fill="#FAFAF9" fill-opacity="0.92"/>'
            f'<text x="{lx}" y="{ly+1}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#475569">{html.escape(lbl)}</text>'
        )

    for name, x, y, cols in entities:
        h = hdr_h + len(cols) * row_h + 8
        svg_parts.append(
            f'<rect x="{x}" y="{y}" width="{box_w}" height="{h}" rx="10" fill="#FFFFFF" stroke="#D6D3D1" stroke-width="1.3"/>'
        )
        svg_parts.append(
            f'<path d="M {x+10} {y} L {x+box_w-10} {y} Q {x+box_w} {y} {x+box_w} {y+10} L {x+box_w} {y+hdr_h} L {x} {y+hdr_h} L {x} {y+10} Q {x} {y} {x+10} {y} Z" fill="#111827"/>'
        )
        svg_parts.append(
            f'<text x="{x+12}" y="{y+20}" font-size="12" font-weight="700" fill="#FFFFFF" font-family="Consolas, monospace">{name}</text>'
        )
        for idx, (tag, cname, ctype) in enumerate(cols):
            cy = y + hdr_h + 17 + idx * row_h
            if tag == "PK":
                svg_parts.append(f'<rect x="{x+10}" y="{cy-11}" width="22" height="14" rx="3" fill="#FEF3C7"/>')
                svg_parts.append(f'<text x="{x+21}" y="{cy-1}" text-anchor="middle" font-size="8.5" font-weight="800" fill="#92400E">PK</text>')
            elif tag == "FK":
                svg_parts.append(f'<rect x="{x+10}" y="{cy-11}" width="22" height="14" rx="3" fill="#E0F2FE"/>')
                svg_parts.append(f'<text x="{x+21}" y="{cy-1}" text-anchor="middle" font-size="8.5" font-weight="800" fill="#075985">FK</text>')
            elif tag == "UQ":
                svg_parts.append(f'<rect x="{x+10}" y="{cy-11}" width="22" height="14" rx="3" fill="#F3E8FF"/>')
                svg_parts.append(f'<text x="{x+21}" y="{cy-1}" text-anchor="middle" font-size="8.5" font-weight="800" fill="#6B21A8">UQ</text>')
            elif tag == "CK":
                svg_parts.append(f'<rect x="{x+10}" y="{cy-11}" width="22" height="14" rx="3" fill="#FFE4E6"/>')
                svg_parts.append(f'<text x="{x+21}" y="{cy-1}" text-anchor="middle" font-size="8.5" font-weight="800" fill="#9F1239">CK</text>')
            svg_parts.append(
                f'<text x="{x+38}" y="{cy}" font-size="11" font-weight="600" fill="#1F2937" font-family="Consolas, monospace">{html.escape(cname)}</text>'
            )
            svg_parts.append(
                f'<text x="{x+box_w-10}" y="{cy}" text-anchor="end" font-size="10" fill="#6B7280" font-family="Consolas, monospace">{html.escape(ctype)}</text>'
            )

    svg_parts.append("</svg>")
    return "\n".join(svg_parts)


# ---------------------------------------------------------------------------
# 2. A4 Academic Project Report PDF (Covering All 12 TTPU LMS Items)
# ---------------------------------------------------------------------------
def generate_er_and_pdf(stats: dict):
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    svg_str = build_er_diagram_svg()
    svg_path = DOCS_DIR / "er_diagram.svg"
    png_path = DOCS_DIR / "er_diagram.png"
    svg_path.write_text(svg_str, encoding="utf-8")

    c = stats["counts"]

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome")

        # 1. Rasterize ER diagram SVG at 2x retina PNG
        epage = browser.new_page(viewport={"width": 1360, "height": 1355}, device_scale_factor=2)
        epage.set_content(f'<html><body style="margin:0;padding:16px;background:#FAFAF9;">{svg_str}</body></html>')
        epage.screenshot(path=str(png_path), full_page=True)
        epage.close()

        # 2. Build clean HTML Report covering ALL 12 LMS Section 7 required items
        def render_result_table(cols, rows):
            if not rows:
                return "<p class='muted'>No rows returned.</p>"
            ths = "".join(f"<th>{html.escape(str(c_name))}</th>" for c_name in cols)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{html.escape('NULL' if v is None else str(v)[:44])}</td>" for v in r)
                trs.append(f"<tr>{tds}</tr>")
            return f"<table class='res-tbl'><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"

        queries_html = []
        for q, cols, rows, note in stats["query_blocks"]:
            queries_html.append(f"""
            <div class="q-card">
              <div class="q-head">
                <span class="badge">{q['id']}</span>
                <span class="q-title">{html.escape(q['title'])}</span>
                <span class="q-cat">{html.escape(q['category'])}</span>
              </div>
              <p class="q-desc">{html.escape(q['purpose'])} <em>({html.escape(note)})</em></p>
              <pre class="sql">{html.escape(q['sqlite_sql'])}</pre>
              {render_result_table(cols, rows)}
            </div>
            """)

        views_html = "".join(
            f"<div class='q-card'><div class='q-head'><span class='badge'>VIEW</span><span class='q-title'>{html.escape(v['name'])}</span></div><pre class='sql'>{html.escape(v['sql'])}</pre></div>"
            for v in stats["views_rows"]
        )
        triggers_html = "".join(
            f"<div class='q-card'><div class='q-head'><span class='badge'>TRIGGER</span><span class='q-title'>{html.escape(tr['name'])}</span><span class='q-cat'>ON {html.escape(tr['tbl_name'])}</span></div><pre class='sql'>{html.escape(tr['sql'])}</pre></div>"
            for tr in stats["triggers_rows"]
        )

        tables_rows_html = "".join(
            f"<tr><td><code>{t}</code></td><td>{cnt:,}</td><td><code>{pk}</code></td><td><code>{html.escape(fk)}</code></td><td>{ncols}</td></tr>"
            for t, cnt, pk, fk, ncols in stats["table_meta"]
        )

        shots_html = ""
        shot_items = [
            ("01_home_desktop.png", "Figure 1 — Production Public Storefront (Zero Debug Clutter, EN/UZ/RU, Live Search & Sold-Out Indicators)"),
            ("01b_calendar_view.png", "Figure 2 — Verified Fan-to-Fan Resale Exchange (120% Anti-Scalper Cap & Atomic QR Rotation)"),
            ("01c_tashkent_map.png", "Figure 3 — Real-GPS Tashkent Venues Interactive Map (MapLibre GL) & Sold-Out Waitlist Show"),
            ("02_seatmap_checkout.png", "Figure 4 — Humo Arena 3D Seat Map, Live WebSocket Holds (05:00 Timer), Loyalty & Promo Checkout"),
            ("02b_stadium_seatmap.png", "Figure 5 — Milliy Stadium 4-Sided Football Pitch Seat Map"),
            ("02c_opera_seatmap.png", "Figure 6 — Alisher Navoi Opera Theatre + Orchestra Pit & Royal Side Boxes"),
            ("03_my_tickets.png", "Figure 7 — My Tickets: ISO-18004 QR Passes, 1-Click VIP Upgrade, P2P Resale, Split-Bills & Refund"),
            ("04_organizer_studio.png", "Figure 8 — Organizer Studio: 502M+ UZS KPIs & 12-Month Box-Office Revenue Trend (Jan–Dec 2026)"),
            ("08_admin_users.png", "Figure 9 — Admin-Only Users & Roles Console (Provision Staff, Assign RBAC Roles, Suspend & Wallet Adjust)"),
            ("09_gate_promos.png", "Figure 10 — Live Camera QR Turnstile Scanner & Promo Campaign Pause/Resume Controls"),
            ("05_sql_lab.png", "Figure 11 — Admin-Only Database Inspector (22 Queries, EXPLAIN QUERY PLAN & SQLite/Oracle APEX Toggle)"),
            ("06_triggers_proof.png", "Figure 12 — Live 8-Trigger Sandbox Proof (trg_resale_anti_scalper 120% Cap Trigger Blocked)"),
        ]
        for fname, caption in shot_items:
            fp = SHOTS_DIR / fname
            if fp.exists():
                shots_html += f"""
                <figure class="shot-card">
                  <img src="{img_to_data_uri(fp)}" alt="{html.escape(caption)}" />
                  <figcaption>{html.escape(caption)}</figcaption>
                </figure>
                """

        raw_schema = (ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
        cut_marker = "-- 5. CATEGORIES"
        idx_cut = raw_schema.find(cut_marker)
        schema_excerpt = (
            raw_schema[:idx_cut].rstrip() if idx_cut > 0 else raw_schema[:3200]
        ) + (
            "\n\n-- ... (Complete 22-table DDL, 4 Views, 8 Triggers, 10 Indexes & 1-year seed provided in\n"
            "-- database/schema.sql, database/seed.sql & database/oracle_apex_full.sql)"
        )

        report_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  @page {{ size: A4; margin: 13mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #111827; font-size: 9.4pt; line-height: 1.48; margin: 0; }}
  .cover {{
    min-height: 255mm; display: flex; flex-direction: column; justify-content: space-between;
    padding: 18mm 12mm; border: 1.5px solid #E7E5E4; border-radius: 14px; background: #FAFAF9;
    page-break-after: always;
  }}
  .pill {{ display: inline-block; background: #FFE4E6; color: #BE123C; font-weight: 700; font-size: 8.5pt; padding: 4px 10px; border-radius: 999px; letter-spacing: 0.06em; text-transform: uppercase; }}
  .cover h1 {{ font-size: 32pt; line-height: 1.1; margin: 14px 0 8px; letter-spacing: -0.02em; }}
  .cover h2 {{ font-size: 13pt; font-weight: 500; color: #4B5563; margin: 0 0 18px; }}
  .stat-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 18px 0; }}
  .stat-box {{ background: #FFFFFF; border: 1px solid #E7E5E4; border-radius: 10px; padding: 11px; }}
  .stat-num {{ font-size: 17pt; font-weight: 800; color: #E11D48; }}
  .stat-lbl {{ font-size: 7.8pt; color: #6B7280; font-weight: 600; text-transform: uppercase; margin-top: 2px; }}
  .live-bar {{ background: #111827; color: #F9FAFB; border-radius: 10px; padding: 11px 14px; font-size: 8.6pt; margin-top: 14px; line-height: 1.6; }}
  .live-bar code {{ background: #1F2937; color: #FDA4AF; padding: 2px 6px; }}
  h1.sec {{ font-size: 14.5pt; color: #111827; border-bottom: 2px solid #E11D48; padding-bottom: 4px; margin: 18px 0 10px; page-break-after: avoid; }}
  h2.sub {{ font-size: 11pt; color: #1F2937; margin: 12px 0 6px; page-break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 8.2pt; }}
  th {{ background: #111827; color: #FFFFFF; text-align: left; padding: 6px 8px; font-weight: 600; }}
  td {{ border-bottom: 1px solid #E5E7EB; padding: 5px 8px; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #FAFAF9; }}
  code {{ font-family: Consolas, 'JetBrains Mono', monospace; font-size: 7.9pt; background: #F3F4F6; padding: 1px 4px; border-radius: 4px; }}
  pre.sql {{
    background: #0F172A; color: #E2E8F0; padding: 8px 10px; border-radius: 8px;
    font-family: Consolas, monospace; font-size: 7.3pt; line-height: 1.4;
    white-space: pre-wrap; word-break: break-word; margin: 5px 0 7px;
  }}
  .q-card {{ border: 1px solid #E7E5E4; border-radius: 10px; padding: 9px 11px; margin-bottom: 10px; break-inside: avoid; background: #FFFFFF; }}
  .q-head {{ display: flex; align-items: center; gap: 7px; margin-bottom: 4px; flex-wrap: wrap; }}
  .badge {{ background: #E11D48; color: #FFF; font-family: Consolas, monospace; font-size: 7.8pt; font-weight: 700; padding: 2px 7px; border-radius: 5px; }}
  .q-title {{ font-weight: 700; font-size: 9.4pt; color: #111827; }}
  .q-cat {{ margin-left: auto; font-size: 7.5pt; font-weight: 600; color: #6B7280; background: #F3F4F6; padding: 2px 7px; border-radius: 999px; }}
  .q-desc {{ margin: 0 0 5px; font-size: 8.2pt; color: #4B5563; }}
  .res-tbl {{ font-size: 7.3pt; margin: 4px 0 0; }}
  .res-tbl th {{ background: #334155; padding: 4px 6px; }}
  .res-tbl td {{ padding: 3.5px 6px; }}
  .er-box {{ border: 1px solid #E7E5E4; border-radius: 10px; padding: 8px; background: #FAFAF9; text-align: center; break-inside: avoid; }}
  .er-box img {{ width: 100%; height: auto; display: block; }}
  .shot-card {{ border: 1px solid #E7E5E4; border-radius: 10px; padding: 8px; margin: 0 0 12px; break-inside: avoid; background: #FFFFFF; }}
  .shot-card img {{ width: 100%; height: auto; border-radius: 6px; border: 1px solid #F3F4F6; display: block; }}
  .shot-card figcaption {{ font-size: 8.3pt; font-weight: 600; color: #4B5563; margin-top: 6px; text-align: center; }}
  .page-break {{ page-break-before: always; }}
  ul {{ margin: 4px 0 10px; padding-left: 18px; }}
  li {{ margin-bottom: 3px; }}
</style>
</head>
<body>

<section class="cover">
  <div>
    <span class="pill">TTPU · [SE-26-II] Databases Course Project · Production v3</span>
    <h1>STAGEPASS</h1>
    <h2>Live Event Ticketing, Multi-Venue 2D/3D Box-Office &amp; ACID Relational Database Platform for Tashkent</h2>
    <p style="color:#374151; max-width:94%;">
      A production-deployed relational database platform serving Tashkent's premier venues
      (Humo Arena, Alisher Navoi Opera &amp; Ballet Theatre, Milliy Stadium, Magic City Amphitheater, and Turkiston Palace)
      seeded with a realistic <strong>12-month box-office history (Jan 2026 – Mar 2027)</strong>.
      Demonstrates 3NF modeling across <strong>22 tables</strong>, <strong>978 mapped seats</strong>,
      <strong>{c['orders']:,} orders</strong>, <strong>{c['tickets']:,} tickets</strong> ({stats['net_revenue']:,} UZS net revenue),
      <strong>22 distinct SQL queries</strong> (SQLite 3 + Oracle APEX), <strong>4 views</strong>, <strong>8 triggers</strong>,
      <strong>6 explicit ACID <code>SAVEPOINT</code> transactions</strong>, Clean Layered Architecture, and strict 3-tier RBAC.
    </p>
    <div class="stat-grid">
      <div class="stat-box"><div class="stat-num">22</div><div class="stat-lbl">3NF Tables</div></div>
      <div class="stat-box"><div class="stat-num">22</div><div class="stat-lbl">SQL Queries</div></div>
      <div class="stat-box"><div class="stat-num">4 / 8</div><div class="stat-lbl">Views / Triggers</div></div>
      <div class="stat-box"><div class="stat-num">6 / 3</div><div class="stat-lbl">ACID / Roles</div></div>
      <div class="stat-box"><div class="stat-num">{c['orders']:,}</div><div class="stat-lbl">1-Yr Orders</div></div>
      <div class="stat-box"><div class="stat-num">{c['tickets']:,}</div><div class="stat-lbl">Issued Passes</div></div>
      <div class="stat-box"><div class="stat-num">{c['users']}</div><div class="stat-lbl">User Accounts</div></div>
      <div class="stat-box"><div class="stat-num">{c['audit_logs']:,}</div><div class="stat-lbl">Audit Entries</div></div>
    </div>
    <div class="live-bar">
      <strong>Live Production App:</strong> <code>{LIVE_URL}</code><br/>
      <strong>Source Code (GitHub):</strong> <code>{GITHUB_URL}</code><br/>
      <strong>Architecture:</strong> Clean Layered Backend (<code>core</code> · <code>schemas</code> · <code>services</code> · <code>routers</code>) · Raw Parameterized SQL · Docker &amp; GitHub Actions CI
    </div>
  </div>
  <div style="border-top:1px solid #D6D3D1; padding-top:14px; display:flex; justify-content:space-between; font-size:9pt; color:#4B5563;">
    <div>
      <strong>University:</strong> Turin Polytechnic University in Tashkent (TTPU)<br/>
      <strong>Program:</strong> B.Sc. Software Engineering (Year 2)<br/>
      <strong>Course:</strong> [SE-26-II] Databases
    </div>
    <div style="text-align:right;">
      <strong>Team:</strong> Fayzulla Lutfullaev &amp; Partner (2 Students)<br/>
      <strong>Stack:</strong> FastAPI · SQLite 3 WAL · Oracle APEX · React 18 / TS<br/>
      <strong>Year:</strong> 2026
    </div>
  </div>
</section>

<h1 class="sec">1. Project Title, Problem Description &amp; Clean Layered Architecture</h1>
<p>
  <strong>Project Title:</strong> STAGEPASS — Tashkent Live Event Ticketing, Interactive Multi-Venue Box-Office &amp; ACID Relational Database Platform.<br/>
  <strong>Problem Statement:</strong> Live entertainment ticketing in Tashkent faces four critical relational data challenges:
  (1) <em>concurrent seat double-booking</em> during high-demand drops at Humo Arena or Milliy Stadium;
  (2) <em>promo-code over-redemption</em> beyond campaign ceilings or expiration dates;
  (3) <em>partial payment / partial refund inconsistencies</em> when wallet balances fail mid-checkout or a customer returns one seat from a multi-seat order; and
  (4) <em>production security &amp; role separation</em> between anonymous visitors, ticket buyers, event organizers, and platform administrators.
  STAGEPASS enforces every invariant directly inside the relational database engine using PK/FK integrity,
  <code>CHECK</code> and <code>UNIQUE</code> constraints, partial unique indexes, 8 triggers, 4 views, WebSocket seat holds, and 6 explicit <code>BEGIN IMMEDIATE / SAVEPOINT / ROLLBACK TO / COMMIT</code> transactions.
</p>
<table>
  <thead><tr><th>Backend Layer</th><th>Files</th><th>Responsibility (ASP.NET Core / C# Equivalent)</th></tr></thead>
  <tbody>
    <tr><td><code>backend/main.py</code></td><td>85-line Composition Root</td><td>Bootstraps DB, CORS, registers 7 routers, WebSocket hub &amp; React SPA (<code>Program.cs</code>)</td></tr>
    <tr><td><code>backend/core/</code></td><td><code>config.py</code>, <code>database.py</code>, <code>security.py</code>, <code>realtime.py</code></td><td>Environment config, raw SQLite WAL/FK connection factory, <code>PBKDF2-HMAC-SHA256</code> + RBAC guards, WebSocket rooms</td></tr>
    <tr><td><code>backend/schemas/</code></td><td><code>auth.py</code>, <code>events.py</code>, <code>orders.py</code>, <code>admin.py</code></td><td>Pydantic Request/Response DTO validation</td></tr>
    <tr><td><code>backend/services/</code></td><td><code>checkout_service.py</code>, <code>marketplace_service.py</code>, <code>database_lab_service.py</code></td><td>Multi-statement ACID <code>SAVEPOINT</code> Unit-of-Work transactions &amp; sandboxed DB proofs</td></tr>
    <tr><td><code>backend/routers/</code></td><td><code>auth</code>, <code>catalog</code>, <code>orders</code>, <code>marketplace</code>, <code>studio</code>, <code>admin</code>, <code>database_lab</code></td><td>Thin bounded HTTP controllers with strict <code>require_roles(...)</code> authorization</td></tr>
  </tbody>
</table>

<h1 class="sec">2. Requirements &amp; Business Rules</h1>
<ul>
  <li><strong>BR-01 (Anti-Double-Booking):</strong> A physical seat at a given event can have at most one active ticket (<code>VALID</code> or <code>USED</code>). Enforced via <code>seat_holds</code> 5-min WebSocket locks, partial unique index <code>idx_tickets_no_double_booking</code>, and trigger <code>trg_prevent_double_seat_booking</code>.</li>
  <li><strong>BR-02 (Non-Negative Wallet):</strong> Every user's UZS wallet balance is protected by <code>CHECK (wallet_balance &gt;= 0)</code>; insufficient funds trigger full ACID rollback releasing locked seats. New customer registrations begin at <code>0 UZS</code> + 100 welcome loyalty points.</li>
  <li><strong>BR-03 (Promo Campaign Ceiling &amp; Expiry):</strong> Promo codes enforce <code>discount_pct BETWEEN 1 AND 80</code>, <code>used_count &lt;= max_uses</code>, live pause/resume (<code>is_active</code>), and trigger <code>trg_prevent_promo_overuse</code> blocks expired, paused, or exhausted codes (e.g., <code>VIP50</code> at 2/2).</li>
  <li><strong>BR-04 (Cancelled/Completed Event Lock):</strong> Trigger <code>trg_prevent_cancelled_event_order</code> blocks any new order for <code>CANCELLED</code> or <code>COMPLETED</code> events.</li>
  <li><strong>BR-05 (Automatic Refund Sync &amp; Seat Release):</strong> Marking a ticket <code>REFUNDED</code> automatically fires <code>trg_ticket_refund_audit</code>, logs to <code>audit_logs</code>, updates parent <code>orders.order_status</code> (<code>PARTIAL_REFUND</code> or <code>REFUNDED</code>), and immediately frees the seat on <code>vw_seat_availability</code>.</li>
  <li><strong>BR-06 (3NF Normalization &amp; Strict RBAC):</strong> Zero transitive dependencies across 22 tables. Three roles (<code>CUSTOMER</code>, <code>ORGANIZER</code>, <code>ADMIN</code>) + <code>users.is_active</code> suspension flag enforce least-privilege access across every UI screen and API route.</li>
  <li><strong>BR-07 (Anti-Scalper P2P Resale &amp; QR Rotation):</strong> Trigger <code>trg_resale_anti_scalper</code> blocks any resale listing priced above 120% of face value; every completed resale atomically pays the seller 95% and rotates the ticket's QR code so the seller's old QR is voided.</li>
  <li><strong>BR-08 (Waitlist FIFO Auto-Notify &amp; Loyalty Ledger):</strong> Trigger <code>trg_waitlist_notify_on_refund</code> automatically notifies the earliest waiting fan in <code>notifications</code> when any ticket is refunded; <code>loyalty_ledger</code> tracks Bronze/Silver/Gold points.</li>
  <li><strong>BR-09 (Production Security &amp; Read-Only SQL Console):</strong> Passwords use per-user salted <code>PBKDF2-HMAC-SHA256</code> (120,000 iterations). Zero demo credentials exist in frontend code. <code>/api/admin/*</code> and <code>/api/db/*</code> require <code>ADMIN</code>; Custom SQL runs over an OS-enforced <code>file:...?mode=ro</code> URI.</li>
</ul>

<h1 class="sec">3. Entity-Relationship (ER) Diagram</h1>
<div class="er-box">
  <img src="{img_to_data_uri(png_path)}" alt="STAGEPASS Crow's Foot ER Diagram" />
</div>

<h1 class="sec page-break">4. Relational Schema &amp; 5. Tables, Primary Keys &amp; Foreign Keys</h1>
<p><strong>Normalized Relational Notation (3NF — Primary Keys underlined via PK, Foreign Keys noted):</strong></p>
<ul>
  <li><code>users(<u>user_id</u>, username UQ, full_name, email UQ, phone, password_hash, role CK, wallet_balance CK &gt;= 0, is_active CK 0|1, created_at)</code></li>
  <li><code>venues(<u>venue_id</u>, venue_code UQ, name, district, address, capacity CK, venue_type CK)</code></li>
  <li><code>venue_sections(<u>section_id</u>, venue_id FK, section_name, tier_code CK, price_multiplier CK, color_hex, display_order)</code></li>
  <li><code>seats(<u>seat_id</u>, venue_id FK, section_id FK, row_label, seat_number CK, x_pos, y_pos, is_accessible)</code></li>
  <li><code>categories(<u>category_id</u>, slug UQ, name UQ, description)</code></li>
  <li><code>events(<u>event_id</u>, event_code UQ, title, artist, description, venue_id FK, category_id FK, organizer_id FK, event_date, doors_open, base_price CK, service_fee CK, poster_url, is_featured, status CK)</code></li>
  <li><code>promo_codes(<u>promo_id</u>, code UQ, discount_pct CK, max_uses CK, used_count CK, expires_at, is_active)</code></li>
  <li><code>orders(<u>order_id</u>, order_code UQ, user_id FK, event_id FK, promo_id FK, subtotal_amount, discount_amount, service_fee_total, total_amount, order_status CK, created_at)</code></li>
  <li><code>tickets(<u>ticket_id</u>, ticket_code UQ, order_id FK, event_id FK, seat_id FK, holder_name, price_paid, ticket_status CK, checked_in_at, created_at)</code> — resolves M:N between <code>orders/events</code> and <code>seats</code></li>
  <li><code>reviews(<u>review_id</u>, user_id FK, event_id FK, rating CK 1..5, comment, created_at)</code> — <code>UNIQUE(user_id, event_id)</code></li>
  <li><code>audit_logs(<u>log_id</u>, table_name, record_id, action_type, actor_user_id FK, summary, logged_at)</code></li>
  <li><code>saved_events(<u>user_id FK, event_id FK</u>, saved_at)</code> — composite PK resolving M:N customer wishlists</li>
  <li><code>addons(<u>addon_id</u>, addon_code UQ, name, description, price CK &gt;= 0, category CK)</code></li>
  <li><code>order_addons(<u>order_id FK, addon_id FK</u>, quantity CK &gt; 0, unit_price CK &gt;= 0)</code> — M:N checkout upgrades</li>
  <li><code>seat_holds(<u>hold_id</u>, event_id FK, seat_id FK, user_id FK, expires_at, created_at)</code> — <code>UNIQUE(event_id, seat_id)</code> live 5-min WebSocket lock</li>
  <li><code>resale_listings(<u>listing_id</u>, ticket_id UQ FK, seller_id FK, event_id FK, original_price, asking_price, status CK, created_at, sold_at)</code></li>
  <li><code>split_groups(<u>split_id</u>, split_code UQ, event_id FK, organizer_user_id FK, total_amount, status CK, created_at)</code></li>
  <li><code>split_shares(<u>share_id</u>, split_id FK, user_id FK, seat_id FK, amount_due, status CK, paid_at)</code></li>
  <li><code>notifications(<u>notif_id</u>, user_id FK, kind CK, title, body, ref_id, is_read CK, created_at)</code></li>
  <li><code>event_waitlist(<u>waitlist_id</u>, event_id FK, user_id FK, tier_code CK, status CK, created_at)</code></li>
  <li><code>loyalty_ledger(<u>entry_id</u>, user_id FK, points_delta, reason, order_id FK, created_at)</code></li>
  <li><code>event_schedule(<u>schedule_id</u>, event_id FK, slot_time, title, detail, display_order)</code></li>
</ul>

<table>
  <thead><tr><th>Table Name</th><th>1-Year Rows</th><th>Primary Key</th><th>Foreign Keys</th><th>Cols</th></tr></thead>
  <tbody>{tables_rows_html}</tbody>
</table>

<h1 class="sec">6. Database Creation &amp; Sample Data SQL Script (Excerpt)</h1>
<p>Complete executable scripts are supplied in <code>database/schema.sql</code>, <code>database/seed.sql</code> (full 1-year production dump: {c['orders']:,} orders &amp; {c['tickets']:,} tickets), and Oracle APEX PL/SQL <code>database/oracle_apex_full.sql</code>.</p>
<pre class="sql">{html.escape(schema_excerpt)}</pre>

<h1 class="sec page-break">7. Twenty-Two (22) Distinct SQL Queries with Purpose &amp; Live Results</h1>
<p>All 22 queries exceed the 20-query rubric, execute live against the 1-year production database, and include both SQLite 3 and Oracle APEX syntax plus <code>EXPLAIN QUERY PLAN</code> inside the Admin-only <strong>Database Inspector</strong>.</p>
{''.join(queries_html)}

<h1 class="sec page-break">8. Advanced Database Features — 4 Views &amp; 8 Triggers</h1>
<h2 class="sub">8.1 Four Database Views</h2>
{views_html}
<h2 class="sub">8.2 Eight Automated Database Triggers</h2>
{triggers_html}

<h1 class="sec page-break">9. Six ACID Transaction Flows (BEGIN IMMEDIATE / SAVEPOINT / ROLLBACK TO / COMMIT)</h1>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-1</span><span class="q-title">Multi-Seat Checkout with Promo, Add-Ons &amp; Loyalty (SAVEPOINT sp_seats_locked)</span></div>
  <p class="q-desc">Locks selected arena seats, validates promo campaign via trigger, deducts wallet balance protected by CHECK &gt;= 0, awards loyalty points, and rolls back completely on failure.</p>
  <pre class="sql">BEGIN IMMEDIATE;
INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
VALUES ('ORD-DEMO01', 7, 1, 1, 792000, 158400, 30000, 663600);
INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
VALUES ('SP-DEMO1', last_insert_rowid(), 1, 24, 'Azizbek Tursunov', 316800, 'VALID');
SAVEPOINT sp_seats_locked;
UPDATE users SET wallet_balance = wallet_balance - 663600 WHERE user_id = 7; -- CHECK (wallet_balance &gt;= 0)
-- On payment failure: ROLLBACK TO sp_seats_locked; ROLLBACK;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-2</span><span class="q-title">Partial Ticket Refund &amp; Immediate Seat Release (SAVEPOINT sp_before_refund)</span></div>
  <p class="q-desc">Marks one ticket REFUNDED (firing trg_ticket_refund_audit + trg_waitlist_notify_on_refund) and credits the exact UZS amount back to the buyer atomically.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_before_refund;
UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = :tid AND ticket_status = 'VALID';
UPDATE users SET wallet_balance = wallet_balance + :price_paid WHERE user_id = :uid;
-- On error: ROLLBACK TO sp_before_refund; ROLLBACK;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-3</span><span class="q-title">Atomic Event Cancellation &amp; Bulk Wallet Refund (SAVEPOINT sp_event_cancel)</span></div>
  <p class="q-desc">Cancels an event and refunds every valid ticket holder's wallet inside a single atomic transaction — zero partial refunds on failure.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_event_cancel;
UPDATE events SET status = 'CANCELLED' WHERE event_id = :eid;
UPDATE orders SET order_status = 'CANCELLED' WHERE event_id = :eid;
UPDATE tickets SET ticket_status = 'REFUNDED' WHERE event_id = :eid AND ticket_status = 'VALID';
-- Credit each buyer's SUM(price_paid) to users.wallet_balance
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-4</span><span class="q-title">Verified Fan-to-Fan P2P Resale Swap &amp; QR Rotation (SAVEPOINT sp_resale_swap)</span></div>
  <p class="q-desc">Debits buyer, credits seller 95% (5% platform fee), transfers ticket ownership, marks listing SOLD, and rotates ticket_code so the seller's old QR is voided.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_resale_swap;
UPDATE users SET wallet_balance = wallet_balance - :asking WHERE user_id = :buyer_id;
UPDATE users SET wallet_balance = wallet_balance + :seller_payout WHERE user_id = :seller_id;
UPDATE tickets SET order_id = :new_ord, holder_name = :buyer_name, ticket_code = :rotated_qr WHERE ticket_id = :tid;
UPDATE resale_listings SET status = 'SOLD', sold_at = datetime('now') WHERE listing_id = :lid;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-5</span><span class="q-title">1-Click Tier Seat Upgrade (SAVEPOINT sp_seat_upgrade)</span></div>
  <p class="q-desc">Charges only the UZS price delta between Balcony/Lower and an available VIP seat, updates seat_id atomically, and broadcasts live WebSocket updates.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_seat_upgrade;
UPDATE users SET wallet_balance = wallet_balance - :delta WHERE user_id = :uid;
UPDATE tickets SET seat_id = :new_seat_id, price_paid = price_paid + :delta WHERE ticket_id = :tid;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-6</span><span class="q-title">Group Split-Bill Settlement (SAVEPOINT sp_split_pay)</span></div>
  <p class="q-desc">Collects individual friend shares; when the final share pays, atomically creates the order, issues individual QR passes, and clears seat holds.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_split_pay;
UPDATE users SET wallet_balance = wallet_balance - :share_due WHERE user_id = :friend_id;
UPDATE split_shares SET status = 'PAID', paid_at = datetime('now') WHERE share_id = :sid;
-- When 0 PENDING shares remain: INSERT orders + tickets &amp; UPDATE split_groups SET status = 'COMPLETED'
COMMIT;</pre>
</div>

<div style="break-inside: avoid;">
<h1 class="sec">10. Access Control (Production 3-Tier RBAC + Guest Matrix)</h1>
<p>Passwords are stored with per-user salted <code>PBKDF2-HMAC-SHA256</code> (120,000 iterations). Zero credentials exist in frontend code. Suspending an account (<code>users.is_active = 0</code>) immediately revokes logins and existing Bearer tokens with <code>HTTP 403</code>.</p>
<table>
  <thead><tr><th>Feature / API Endpoint</th><th>Guest (Anon)</th><th>CUSTOMER</th><th>ORGANIZER</th><th>ADMIN</th></tr></thead>
  <tbody>
    <tr><td>Browse Catalog, 2D/3D Seat Maps, Tashkent GPS Map &amp; Resale</td><td>Allowed</td><td>Allowed</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Self-Register (<code>0 UZS</code> + 100 pts), Top-Up, Checkout, QR Pass, Upgrade, Split-Bill</td><td>Sign In Req.</td><td>Allowed</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Organizer Studio: 12-Month Analytics, Heatmap, Surge Pricing, Event Create/Edit</td><td>HTTP 401</td><td>HTTP 403</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Live Gate Camera QR Turnstile Scanner, CSV Manifest &amp; Promo Create/Toggle</td><td>HTTP 401</td><td>HTTP 403</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Hard-Delete Event/Promo (FK-Protected) &amp; Reset Seed DB</td><td>HTTP 401</td><td>HTTP 403</td><td>HTTP 403</td><td>Allowed</td></tr>
    <tr><td>Admin Console (<code>/api/admin/users</code>: Provision Staff, Roles, Suspend, Wallet)</td><td>HTTP 401</td><td>HTTP 403</td><td>HTTP 403</td><td>Allowed</td></tr>
    <tr><td>Database Inspector (<code>/api/db/*</code>: 22 Queries, EXPLAIN, Read-Only SQL Console)</td><td>HTTP 401</td><td>HTTP 403</td><td>HTTP 403</td><td>Allowed</td></tr>
  </tbody>
</table>
</div>

<h1 class="sec page-break">11. Screenshots of the Working Production Web Application</h1>
{shots_html}

</body>
</html>
"""
        html_path = DOCS_DIR / "report_source.html"
        pdf_path = DOCS_DIR / "STAGEPASS_Database_Project_Report.pdf"
        html_path.write_text(report_html, encoding="utf-8")

        rpage = browser.new_page(viewport={"width": 1200, "height": 1600})
        rpage.goto(html_path.as_uri(), wait_until="networkidle")
        rpage.pdf(
            path=str(pdf_path),
            format="A4",
            print_background=True,
            margin={"top": "12mm", "bottom": "12mm", "left": "13mm", "right": "13mm"},
        )
        rpage.close()
        browser.close()
    print(f"Generated ER diagram ({png_path.stat().st_size:,}B) & PDF ({pdf_path.stat().st_size:,}B)")


# ---------------------------------------------------------------------------
# 3. Executive 14-Slide PowerPoint Deck (PPTX) + Interactive Web Presentation
# ---------------------------------------------------------------------------
def build_presentations(stats: dict):
    c = stats["counts"]
    net_m = f"{stats['net_revenue'] / 1_000_000:.1f}M+"

    # Shared 14-slide content + Uzbek/English Presenter Speaker Notes
    speaker_notes = [
        # Slide 1
        "STUDENT 1 (Fayzulla — 25s):\n"
        "Assalomu alaykum! Bugun biz 2 kishilik jamoamiz bilan TTPU [SE-26-II] Databases fani uchun ishlab chiqqan STAGEPASS loyihamizni taqdim etamiz.\n"
        "Bu oddiy CRUD sayt emas — Toshkentning 5 ta yirik konsert va sport arenalari (Humo Arena, Navoiy Teatri, Milliy Stadion, Magic City, Turkiston Saroyi) uchun real production darajasida ishlaydigan, 1 yillik tarixiy ma'lumotlar bazasiga ega jonli chiptalar platformasi.\n"
        "Loyiha hozir Render.com da onlayn ishlab turibdi va 22 ta 3NF jadval, 22 ta SQL so'rov, 4 ta view, 8 ta trigger va 6 ta ACID SAVEPOINT tranzaksiyasini o'z ichiga oladi.",

        # Slide 2
        "STUDENT 1 (Fayzulla — 35s):\n"
        "Nega aynan chiptalar (Event Ticketing) sohasi? Chunki bu soha Relational Database ning eng qiyin 4 ta muammosini real hayotda hal qilishni talab qiladi:\n"
        "1) Concurrency va Double-Booking — ikki foydalanuvchi bir soniyada Humo Arenadagi bitta VIP o'rindiqni bossa, hech qachon ikkalasiga chipta berilmasligi kerak.\n"
        "2) Promo-kod va narx cheklovlari — muddati o'tgan yoki limiti tugagan kod (VIP50) ishlamasligi shart.\n"
        "3) Qisman qaytarish va atomik to'lov — hamyon balansi yetmasa, hamma o'rindiqlar 100% ROLLBACK bo'lishi kerak.\n"
        "4) Qat'iy RBAC xavfsizligi — mehmon, oddiy mijoz, organizator va admin huquqlari API va baza darajasida ajratilgan.",

        # Slide 3
        "STUDENT 1 (Fayzulla — 40s):\n"
        "Loyiha arxitekturasini kelajakda bemalol rivojlantirish uchun Clean Layered Architecture asosida 4 qatlamga ajratdik — xuddi C# ASP.NET Core loyihalaridek:\n"
        "- main.py: 85 qatorli Composition Root (Program.cs).\n"
        "- core/: konfiguratsiya, raw SQLite WAL/FK ulanish fabrikasi, PBKDF2-HMAC-SHA256 xavfsizlik va WebSocket EventHub.\n"
        "- schemas/: Pydantic DTO modellari.\n"
        "- services/: 6 ta ACID SAVEPOINT tranzaksiyasi jamlangan Unit-of-Work qatlami.\n"
        "- routers/: 7 ta alohida domain kontrolleri.\n"
        "Eng muhimi — ORM ishlatmasdan 100% raw parameterized SQL yozdik va barcha jadvallarni Oracle APEX (oracle_apex_full.sql) da ham 1-to-1 dublikat qildik.",

        # Slide 4
        "STUDENT 1 (Fayzulla — 45s):\n"
        "Mana bizning 22 ta jadvaldan iborat 3NF Crow's Foot ER Diagrammamiz.\n"
        "Jadvallar 5 ta mantiqiy domenga bo'lingan:\n"
        "1) Identity & Access: users (is_active bloklash flagi bilan), notifications, loyalty_ledger.\n"
        "2) Venue Geometry: venues -> venue_sections -> seats (978 ta aniq (x,y) koordinatali jismoniy o'rindiq).\n"
        "3) Box-Office Commerce: events, event_schedule, promo_codes, orders, tickets, addons, order_addons.\n"
        "4) Concurrency & Social: seat_holds (5 daqiqalik qulf), resale_listings, split_groups, split_shares, event_waitlist, saved_events, reviews.\n"
        "5) Compliance: audit_logs (triggerlar avtomatik to'ldiradigan 2,795+ yozuvli jurnal).",

        # Slide 5
        "STUDENT 1 (Fayzulla — 45s):\n"
        "Schema integrity va 3NF isboti:\n"
        "- 1NF: barcha ustunlar atomar (jadval ichida vergul bilan ro'yxat saqlanmaydi; schedule va addons alohida jadvallarda).\n"
        "- 2NF: kompozit PK li jadvallarda (saved_events, order_addons) qisman bog'liqlik yo'q.\n"
        "- 3NF: seats jadvalida narx saqlanmaydi — narx events.base_price * venue_sections.price_multiplier orqali hisoblanadi.\n"
        "- 4 ta M:N bog'lanish junction jadvallar bilan yechilgan (tickets, order_addons, saved_events, split_shares).\n"
        "- Nega Partial Unique Index? Chunki oddiy UNIQUE qo'ysak, REFUNDED bo'lgan o'rindiqni qayta sotib bo'lmasdi! Bizning indeksimiz faqat WHERE ticket_status IN ('VALID','USED') holatida unikallikni majburlaydi.",

        # Slide 6
        "STUDENT 2 (Partner — 45s):\n"
        "Endi foydalanuvchi ko'radigan jonli xarid va Data Entry oqimiga o'tamiz.\n"
        "Biz Toshkentning 3 xil arxitekturali arenasi uchun 978 ta o'rindiqni real koordinatalar bilan chizdik: Humo Arena (taqa shakli), Navoiy Opera Teatri (orkestr va qirollik lojalari) va Milliy Stadion (4 tomonlama futbol maydoni).\n"
        "Foydalanuvchi o'rindiqni bosganda, WebSocket (/ws/events/{id}) orqali seat_holds jadvaliga 5 daqiqalik lock yoziladi va boshqa barcha brauzer oynalarida o'sha o'rindiq darhol sariq 'Held' holatiga o'tadi.\n"
        "Checkout oynasida esa promokod (TTPU20), Loyalty ballari, qo'shimcha xizmatlar (Add-ons) va Do'stlar bilan bo'lib to'lash (Split-Bill) birgalikda ishlaydi.",

        # Slide 7
        "STUDENT 2 (Partner — 45s):\n"
        "Kurs talabida kamida 2 ta tranzaksiya so'ralgan — biz 6 ta to'liq ACID SAVEPOINT tranzaksiyasini amalga oshirdik, har biri BEGIN IMMEDIATE bilan yozish qulfini oladi:\n"
        "1) sp_seats_locked: ko'p o'rindiqli checkout + hamyon yechish (balans yetmasa 100% ROLLBACK).\n"
        "2) sp_before_refund: bitta chiptani qisman qaytarish va o'rindiqni darhol bo'shatish.\n"
        "3) sp_event_cancel: tadbirni bekor qilib barcha xaridorlarga ommaviy pul qaytarish.\n"
        "4) sp_resale_swap: Fan-to-Fan P2P qayta sotish — sotuvchiga 95% o'tkaziladi va QR kod atomik aylanadi (eski QR bekor bo'ladi!).\n"
        "5) sp_seat_upgrade: Balcony dan VIP ga faqat narx farqini to'lab 1 klikda o'tish.\n"
        "6) sp_split_pay: do'stlar ulushini to'lab bo'lganda barcha QR chiptalarni avtomatik chiqarish.",

        # Slide 8
        "STUDENT 1 (Fayzulla — 45s):\n"
        "SQL Query talabi (minimum 20 ta) bo'yicha biz 22 ta har xil murakkablikdagi SQL so'rovini yozdik — har biri ham SQLite 3, ham Oracle APEX sintaksisida tayyor:\n"
        "- Q01–Q03: filtr, tartiblash va hisoblangan VIP narxlar.\n"
        "- Q04–Q08: GROUP BY, agregatlar va HAVING (60%+ bandlik, 4.5+ reyting).\n"
        "- Q09–Q11: 4 dan 7 tagacha jadval JOIN (VIP boarding manifest).\n"
        "- Q12–Q15: Nested va Correlated subqueries (NOT EXISTS).\n"
        "- Q16–Q19: UNION ALL, INTERSECT, EXCEPT/MINUS va Window funksiyalar (RANK() OVER).\n"
        "- Q20–Q22: Sandboxed INSERT, UPDATE, DELETE DML isbotlari.\n"
        "Shuningdek, ustoz istagan SQL ni jonli tekshirishi uchun OS-level Read-Only (?mode=ro) Custom SQL Console va EXPLAIN QUERY PLAN tahlilchisi bor!",

        # Slide 9
        "STUDENT 1 (Fayzulla — 45s):\n"
        "Biznes qoidalari faqat backend kodida emas, to'g'ridan-to'g'ri baza ichida 4 ta View va 8 ta Trigger bilan himoyalangan:\n"
        "- 4 ta View: vw_event_catalog, vw_organizer_revenue (moliyaviy hisobot), vw_seat_availability (978 o'rindiq), va vw_customer_public_events (xavfsizlik view — ichki ma'lumotlarni yashiradi).\n"
        "- 8 ta Trigger: double-booking bloklash, bekor qilingan tadbirga buyurtmani to'xtatish, VIP50 limiti tugagan promokodni bloklash, avtomatik audit_logs yozish, refund holatini orders bilan sinxronlash, 120% anti-scalper P2P cheklovi, va refund bo'lganda #1 FIFO waitlist mijoziga avtomatik bildirishnoma yuborish!",

        # Slide 10
        "STUDENT 2 (Partner — 40s):\n"
        "Bazani bo'sh ko'rinmasligi va real hisobotlar berishi uchun 2026-yilning barcha 12 oyi bo'yicha realistik tarix bilan to'ldirdik:\n"
        "- 18 ta tadbir (9 ta ON_SALE, 1 ta SOLD_OUT, 7 ta COMPLETED, 1 ta CANCELLED).\n"
        "- 1,147 ta buyurtma va 2,564 ta chipta, jami 502 million so'mdan ortiq sof tushum!\n"
        "Organizer Studio da 12 oylik daromad grafigi, sektorlar bo'yicha ulush, Venue Demand Heatmap, Dynamic Surge Pricing (+10%/+20%) va CSV ro'yxat eksporti jonli ishlaydi.",

        # Slide 11
        "STUDENT 2 (Partner — 35s):\n"
        "Tadbir kuni eshikda (Gate Turnstile) ishlash uchun haqiqiy ISO/IEC 18004 standartidagi QR skaner qo'shdik.\n"
        "Kamera yoki kod orqali skaner qilinganda chipta statusi VALID -> USED ga o'zgaradi va 'ENTRY GRANTED' yozuvi chiqadi; xuddi shu chipta 2-marta ko'rsatilsa darhol qizil 'ACCESS DENIED' bloklaydi.\n"
        "O'ng tarafda esa Promo Campaigns boshqaruvi — yangi promokod qo'shish, FLASHPAUSE kabi kampaniyani pauza/davom ettirish (PATCH) va kvotani +25 ga oshirish mumkin.",

        # Slide 12
        "STUDENT 2 (Partner — 40s):\n"
        "Xavfsizlik va Access Control (RBAC) to'liq production standartida:\n"
        "- Frontendda bitta ham hardcoded parol yoki demo-tugma yo'q; mehmonlar anonim ko'radi, yangi mijoz 0 UZS balans bilan ro'yxatdan o'tadi.\n"
        "- Parollar PBKDF2-HMAC-SHA256 (120,000 iteratsiya) bilan xeshlangan.\n"
        "- Admin-only 'Users & Roles' panelida (58 ta akkaunt) yangi xodim (ORGANIZER/ADMIN) ochish, rolni almashtirish, balansni audit bilan o'zgartirish va akkauntni bloklash (is_active = 0 -> HTTP 403 darhol!) mumkin.\n"
        "- Database Inspector (/api/db/*) ham qat'iy faqat ADMIN uchun ochiq.",

        # Slide 13
        "BOTH STUDENTS (Transition to Live Demo — 20s):\n"
        "Endi slaydlarimizni yakunlab, kurs talabidagi Section 8 tartibi bo'yicha jonli tizimimizni (https://stagepass-tashkent.onrender.com/) ko'rsatamiz:\n"
        "1) 22-table struktura va ER (Admin -> DB Inspector)\n"
        "2) Jonli Data Entry: 2 oynada WebSocket Seat Lock + 3D Arena + Checkout + Event yaratish\n"
        "3) 22 ta SQL Query, EXPLAIN QUERY PLAN va Custom SQL Console\n"
        "4) 4 ta View va 8 ta Trigger jonli xato chiqarish isboti\n"
        "5) ACID SAVEPOINT Rollback Labs + Refund/Upgrade/Resale\n"
        "6) RBAC: Customer HTTP 403 -> Organizer Studio -> Admin Users & FK Delete himoyasi!",

        # Slide 14
        "BOTH STUDENTS (Closing & Q&A — 20s):\n"
        "Xulosa qilib aytganda, STAGEPASS kursning har bir talabini 2 barobardan 4 barobargacha oshirib bajardi — 22 jadval, 22 SQL query, 4 view, 8 trigger, 6 ACID SAVEPOINT, 3 RBAC rol, Oracle APEX skripti va onlayn Render.com deploy.\n"
        "E'tiboringiz uchun rahmat! Endi jonli namoyish va savollaringizga javob berishga tayyormiz.",
    ]

    # -------------------------
    # A. Build PPTX (14 Slides)
    # -------------------------
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    BG_DARK = RGBColor(0x09, 0x09, 0x0B)
    CARD_BG = RGBColor(0x13, 0x15, 0x1C)
    CARD_ALT = RGBColor(0x18, 0x1A, 0x24)
    BORDER = RGBColor(0x27, 0x27, 0x2F)
    WHITE = RGBColor(0xFA, 0xFA, 0xFA)
    SILVER = RGBColor(0xCB, 0xD5, 0xE1)
    MUTED = RGBColor(0x94, 0xA3, 0xB8)
    ROSE = RGBColor(0xFF, 0x2E, 0x54)
    EMERALD = RGBColor(0x10, 0xB9, 0x81)
    AMBER = RGBColor(0xF5, 0x9E, 0x0B)
    SKY = RGBColor(0x38, 0xBD, 0xF8)
    VIOLET = RGBColor(0xA7, 0x8B, 0xFA)
    PAPER = RGBColor(0xFA, 0xFA, 0xF9)
    INK = RGBColor(0x11, 0x18, 0x27)

    FONT = "Segoe UI"
    MONO = "Consolas"

    def set_bg(slide, color):
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def add_notes(slide, idx: int):
        notes_slide = slide.notes_slide
        notes_slide.notes_text_frame.text = speaker_notes[idx]

    def add_rect(slide, left, top, width, height, fill_rgb, border_rgb=None, radius=True):
        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
        sh = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
        if radius:
            sh.adjustments[0] = 0.06
        sh.fill.solid()
        sh.fill.fore_color.rgb = fill_rgb
        if border_rgb:
            sh.line.color.rgb = border_rgb
            sh.line.width = Pt(1)
        else:
            sh.line.fill.background()
        return sh

    def add_header(slide, slide_num: int, kicker: str, title: str, role_badge: str, light: bool = False):
        # Top subtle accent bar
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.06))
        bar.fill.solid()
        bar.fill.fore_color.rgb = ROSE
        bar.line.fill.background()

        # Kicker
        tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.32), Inches(8.6), Inches(0.32))
        p = tb.text_frame.paragraphs[0]
        p.text = kicker.upper()
        p.font.name = FONT
        p.font.size = Pt(10.5)
        p.font.bold = True
        p.font.color.rgb = ROSE

        # Role badge pill (top right)
        badge_bg = RGBColor(0x22, 0x16, 0x20) if not light else RGBColor(0xFF, 0xE4, 0xE6)
        badge_bd = ROSE
        pill = add_rect(slide, 9.75, 0.30, 2.93, 0.34, badge_bg, badge_bd, radius=True)
        pill.adjustments[0] = 0.45
        ptf = pill.text_frame
        ptf.word_wrap = False
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = ptf.paragraphs[0]
        pp.text = role_badge
        pp.alignment = PP_ALIGN.CENTER
        pp.font.name = FONT
        pp.font.size = Pt(9.5)
        pp.font.bold = True
        pp.font.color.rgb = ROSE if light else WHITE

        # Main Slide Title
        tb2 = slide.shapes.add_textbox(Inches(0.65), Inches(0.66), Inches(12.0), Inches(0.58))
        p2 = tb2.text_frame.paragraphs[0]
        p2.text = title
        p2.font.name = FONT
        p2.font.size = Pt(25)
        p2.font.bold = True
        p2.font.color.rgb = INK if light else WHITE

        # Divider line
        line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.28), Inches(12.03), Inches(0.015))
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(0xD6, 0xD3, 0xD1) if light else BORDER
        line.line.fill.background()

        # Footer
        ft = slide.shapes.add_textbox(Inches(0.65), Inches(7.08), Inches(9.5), Inches(0.28))
        fp = ft.text_frame.paragraphs[0]
        fp.text = f"STAGEPASS · TTPU [SE-26-II] Databases  |  {LIVE_URL}"
        fp.font.name = FONT
        fp.font.size = Pt(9)
        fp.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        fn = slide.shapes.add_textbox(Inches(11.3), Inches(7.08), Inches(1.38), Inches(0.28))
        fnp = fn.text_frame.paragraphs[0]
        fnp.text = f"{slide_num:02d} / 14"
        fnp.alignment = PP_ALIGN.RIGHT
        fnp.font.name = MONO
        fnp.font.size = Pt(9.5)
        fnp.font.bold = True
        fnp.font.color.rgb = ROSE

    def add_fitted_image(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float, frame_bg=CARD_BG, border_rgb=BORDER):
        if not img_path.exists():
            return
        with Image.open(img_path) as im:
            iw, ih = im.size
        aspect = iw / ih
        pad = 0.08
        avail_w = max_w - 2 * pad
        avail_h = max_h - 2 * pad
        if avail_w / avail_h > aspect:
            draw_h = avail_h
            draw_w = draw_h * aspect
        else:
            draw_w = avail_w
            draw_h = draw_w / aspect
        box_w = draw_w + 2 * pad
        box_h = draw_h + 2 * pad
        bx = left + (max_w - box_w) / 2
        by = top + (max_h - box_h) / 2
        add_rect(slide, bx, by, box_w, box_h, frame_bg, border_rgb, radius=True)
        slide.shapes.add_picture(str(img_path), Inches(bx + pad), Inches(by + pad), width=Inches(draw_w), height=Inches(draw_h))

    def add_card(slide, left, top, width, height, title, lines, accent=ROSE, title_size=13, body_size=11.5):
        add_rect(slide, left, top, width, height, CARD_BG, BORDER, radius=True)
        stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left + 0.02), Inches(top + 0.14), Inches(0.06), Inches(height - 0.28))
        stripe.fill.solid()
        stripe.fill.fore_color.rgb = accent
        stripe.line.fill.background()

        tb = slide.shapes.add_textbox(Inches(left + 0.20), Inches(top + 0.12), Inches(width - 0.30), Inches(height - 0.22))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = title
        p0.font.name = FONT
        p0.font.size = Pt(title_size)
        p0.font.bold = True
        p0.font.color.rgb = WHITE
        p0.space_after = Pt(5)
        for line in lines:
            p = tf.add_paragraph()
            p.text = line
            p.font.name = FONT
            p.font.size = Pt(body_size)
            p.font.color.rgb = SILVER
            p.space_after = Pt(3)

    def add_bullets(slide, left, top, width, height, items, font_size=13.5, accent=ROSE):
        tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, (head, body) in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(11)
            r0 = p.add_run()
            r0.text = "▸ "
            r0.font.name = FONT
            r0.font.size = Pt(font_size)
            r0.font.bold = True
            r0.font.color.rgb = accent
            r1 = p.add_run()
            r1.text = head + " "
            r1.font.name = FONT
            r1.font.size = Pt(font_size)
            r1.font.bold = True
            r1.font.color.rgb = WHITE
            r2 = p.add_run()
            r2.text = body
            r2.font.name = FONT
            r2.font.size = Pt(font_size - 0.5)
            r2.font.color.rgb = SILVER

    # ==================== SLIDE 1: COVER ====================
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, BG_DARK)
    add_notes(s1, 0)

    bar1 = s1.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar1.fill.solid()
    bar1.fill.fore_color.rgb = ROSE
    bar1.line.fill.background()

    k1 = add_rect(s1, 0.75, 0.75, 6.2, 0.38, RGBColor(0x24, 0x11, 0x19), ROSE, radius=True)
    k1.adjustments[0] = 0.45
    kp = k1.text_frame.paragraphs[0]
    kp.text = "TURIN POLYTECHNIC UNIVERSITY IN TASHKENT · [SE-26-II] DATABASES"
    kp.alignment = PP_ALIGN.CENTER
    kp.font.name = FONT
    kp.font.size = Pt(10.5)
    kp.font.bold = True
    kp.font.color.rgb = ROSE

    t1 = s1.shapes.add_textbox(Inches(0.75), Inches(1.35), Inches(11.8), Inches(1.15))
    tp1 = t1.text_frame.paragraphs[0]
    tp1.text = "STAGEPASS"
    tp1.font.name = FONT
    tp1.font.size = Pt(60)
    tp1.font.bold = True
    tp1.font.color.rgb = WHITE

    sub1 = s1.shapes.add_textbox(Inches(0.75), Inches(2.55), Inches(11.2), Inches(0.95))
    sub1.text_frame.word_wrap = True
    sp1 = sub1.text_frame.paragraphs[0]
    sp1.text = "Tashkent Live Event Ticketing, Multi-Venue 2D/3D Box-Office & ACID Relational Database Platform"
    sp1.font.name = FONT
    sp1.font.size = Pt(21)
    sp1.font.color.rgb = SILVER

    # 8 KPI Chips (2 rows x 4 cols)
    kpis = [
        ("22", "3NF Normalized Tables", ROSE),
        ("22", "SQLite + Oracle Queries", SKY),
        ("4 / 8", "Views / Auto Triggers", EMERALD),
        ("6 / 3", "ACID Flows / RBAC Roles", AMBER),
        (f"{c['orders']:,}", "1-Year Production Orders", VIOLET),
        (f"{c['tickets']:,}", "Issued Venue Passes", ROSE),
        (net_m, "Net Revenue (UZS)", EMERALD),
        ("978", "Mapped 2D/3D Arena Seats", SKY),
    ]
    for idx, (num, lbl, col) in enumerate(kpis):
        row = idx // 4
        col_i = idx % 4
        lx = 0.75 + col_i * 3.02
        ty = 3.72 + row * 1.18
        box = add_rect(s1, lx, ty, 2.82, 1.00, CARD_BG, BORDER, radius=True)
        btf = box.text_frame
        btf.margin_left = Inches(0.18)
        btf.margin_top = Inches(0.12)
        p_n = btf.paragraphs[0]
        p_n.text = num
        p_n.font.name = FONT
        p_n.font.size = Pt(24)
        p_n.font.bold = True
        p_n.font.color.rgb = col
        p_l = btf.add_paragraph()
        p_l.text = lbl
        p_l.font.name = FONT
        p_l.font.size = Pt(10.5)
        p_l.font.color.rgb = MUTED

    # Team & Live URL strip
    strip = add_rect(s1, 0.75, 6.22, 11.88, 0.85, CARD_ALT, BORDER, radius=True)
    stf = strip.text_frame
    stf.margin_left = Inches(0.22)
    stf.margin_top = Inches(0.13)
    sp_a = stf.paragraphs[0]
    sp_a.text = "Team: Fayzulla Lutfullaev & Partner (Year 2 Software Engineering)   ·   Stack: FastAPI · SQLite 3 WAL · Oracle APEX · React 18 / TS"
    sp_a.font.name = FONT
    sp_a.font.size = Pt(12)
    sp_a.font.bold = True
    sp_a.font.color.rgb = WHITE
    sp_b = stf.add_paragraph()
    sp_b.text = f"Live Production: {LIVE_URL}     |     GitHub: {GITHUB_URL}"
    sp_b.font.name = MONO
    sp_b.font.size = Pt(10.5)
    sp_b.font.color.rgb = EMERALD

    # ==================== SLIDE 2: PROBLEM & DOMAIN ====================
    s2 = prs.slides.add_slide(blank)
    set_bg(s2, BG_DARK)
    add_header(s2, 2, "01 · Problem Statement & Domain", "Why Live Ticketing Demands Strict Relational Integrity", "STUDENT 1 · 35s")
    add_notes(s2, 1)

    add_bullets(s2, 0.65, 1.55, 5.45, 5.2, [
        ("Real Tashkent Ecosystem:", "5 iconic venues — Humo Arena, Navoi Opera Theatre, Milliy Stadium, Magic City Amphitheater & Turkiston Palace (978 seats)."),
        ("Double-Booking Crisis:", "Two fans clicking VIP Row A #9 in the same millisecond must NEVER receive two valid tickets."),
        ("Promo & Price Integrity:", "Expired, paused, or exhausted promo campaigns (VIP50 at 2/2) and scalper resales (>120%) must be rejected by the DB engine."),
        ("Atomic Wallet & Refunds:", "Partial refund of 1 seat from a 4-seat order must sync order_status, release the seat, and credit UZS atomically."),
        ("Zero-Trust RBAC:", "Guests, Customers, Organizers, and Admins see strictly scoped views & APIs — zero debug clutter."),
    ], font_size=13)
    add_fitted_image(s2, SHOTS_DIR / "01_home_desktop.png", 6.28, 1.50, 6.40, 5.30)

    # ==================== SLIDE 3: CLEAN LAYERED ARCHITECTURE ====================
    s3 = prs.slides.add_slide(blank)
    set_bg(s3, BG_DARK)
    add_header(s3, 3, "02 · System Engineering", "Clean Layered Architecture (1-to-1 Enterprise / C# Pattern)", "STUDENT 1 · 40s")
    add_notes(s3, 2)

    layers = [
        ("PRESENTATION LAYER (SPA)", SKY, "React 18 + TypeScript + Vite + Tailwind CSS",
         "• 2D/3D SVG Venue Seat Maps, Recharts 12-Mo Analytics, MapLibre GPS Map\n• Live WebSocket Client (/ws/events/{id}) + jsQR Camera Turnstile Scanner\n• EN / UZ / RU i18n · Zero embedded passwords or debug toggles"),
        ("HTTP CONTROLLERS & DTOs", VIOLET, "backend/routers/ (7 files)  +  backend/schemas/ (4 Pydantic DTOs)",
         "• Bounded routers: auth, catalog, orders, marketplace, studio, admin, database_lab\n• Strict Depends(require_roles(...)) RBAC checks + OpenAPI /docs\n• Thin controllers — zero complex transaction SQL inside route handlers"),
        ("APPLICATION SERVICES (ACID)", ROSE, "backend/services/ (checkout, marketplace, database_lab)",
         "• Explicit BEGIN IMMEDIATE -> SAVEPOINT -> ROLLBACK TO / COMMIT\n• 6 Unit-of-Work flows: Checkout, Refund, Cancel, Resale, Upgrade, Split-Bill\n• 100% raw parameterized SQL (? placeholders — zero SQL injection)"),
        ("CORE & DUAL RELATIONAL DB", EMERALD, "backend/core/ (config, database, security, realtime)  ->  SQLite WAL + Oracle APEX",
         "• Per-user salted PBKDF2-HMAC-SHA256 (120k iters) + HMAC-SHA256 Bearer tokens\n• SQLite 3 WAL + PRAGMA foreign_keys = ON  |  1-to-1 Oracle 19c PL/SQL mirror\n• Docker Multi-Stage Build + Render.com Live Deploy + GitHub Actions CI"),
    ]
    for i, (tag, col, sub, body) in enumerate(layers):
        ty = 1.50 + i * 1.34
        add_rect(s3, 0.65, ty, 12.03, 1.20, CARD_BG, BORDER, radius=True)
        badge = add_rect(s3, 0.85, ty + 0.16, 2.75, 0.88, CARD_ALT, col, radius=True)
        btf = badge.text_frame
        btf.word_wrap = True
        btf.vertical_anchor = MSO_ANCHOR.MIDDLE
        bp = btf.paragraphs[0]
        bp.text = tag
        bp.alignment = PP_ALIGN.CENTER
        bp.font.name = FONT
        bp.font.size = Pt(11.5)
        bp.font.bold = True
        bp.font.color.rgb = col

        tb = slide_tb = s3.shapes.add_textbox(Inches(3.82), Inches(ty + 0.10), Inches(8.65), Inches(1.02))
        tf = slide_tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = sub
        p0.font.name = MONO
        p0.font.size = Pt(11)
        p0.font.bold = True
        p0.font.color.rgb = WHITE
        p0.space_after = Pt(4)
        for ln in body.split("\n"):
            p = tf.add_paragraph()
            p.text = ln
            p.font.name = FONT
            p.font.size = Pt(10.5)
            p.font.color.rgb = SILVER

    # ==================== SLIDE 4: 22-TABLE ER DIAGRAM ====================
    s4 = prs.slides.add_slide(blank)
    set_bg(s4, PAPER)
    add_header(s4, 4, "03 · Relational Architecture", "22 Normalized Tables in 3NF (Crow's Foot ER Diagram)", "STUDENT 1 · 45s", light=True)
    add_notes(s4, 3)

    add_fitted_image(s4, DOCS_DIR / "er_diagram.png", 0.65, 1.38, 8.75, 5.56, frame_bg=RGBColor(0xFF, 0xFF, 0xFF), border_rgb=RGBColor(0xD6, 0xD3, 0xD1))

    domains = [
        ("1. Identity & Security (3)", ROSE, "users (is_active, role, wallet >= 0), notifications, loyalty_ledger"),
        ("2. Venue Geometry (4)", SKY, "venues -> venue_sections -> seats (978 coords), categories"),
        ("3. Box-Office Commerce (7)", EMERALD, "events, event_schedule, promo_codes, orders, tickets, addons, order_addons"),
        ("4. Real-Time & Social (7)", VIOLET, "seat_holds, resale_listings, split_groups, split_shares, event_waitlist, saved_events, reviews"),
        ("5. Compliance Ledger (1)", AMBER, f"audit_logs ({c['audit_logs']:,} auto-logged trigger & admin rows)"),
    ]
    for i, (d_title, d_col, d_txt) in enumerate(domains):
        ty = 1.44 + i * 1.10
        box = add_rect(s4, 9.55, ty, 3.13, 0.98, RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0xD6, 0xD3, 0xD1), radius=True)
        bar = s4.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.57), Inches(ty + 0.12), Inches(0.06), Inches(0.74))
        bar.fill.solid()
        bar.fill.fore_color.rgb = d_col
        bar.line.fill.background()
        tb = s4.shapes.add_textbox(Inches(9.72), Inches(ty + 0.08), Inches(2.88), Inches(0.84))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        p0.text = d_title
        p0.font.name = FONT
        p0.font.size = Pt(11)
        p0.font.bold = True
        p0.font.color.rgb = INK
        p0.space_after = Pt(2)
        p1 = tf.add_paragraph()
        p1.text = d_txt
        p1.font.name = FONT
        p1.font.size = Pt(9.5)
        p1.font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # ==================== SLIDE 5: 3NF & INTEGRITY CONSTRAINTS ====================
    s5 = prs.slides.add_slide(blank)
    set_bg(s5, BG_DARK)
    add_header(s5, 5, "04 · Schema Design & Integrity", "3NF Proofs, M:N Resolution, Partial Unique Index & Oracle Parity", "STUDENT 1 · 45s")
    add_notes(s5, 4)

    add_card(s5, 0.65, 1.52, 5.85, 2.55, "Third Normal Form (1NF -> 2NF -> 3NF)", [
        "• 1NF: Strictly atomic columns (event_schedule & order_addons separated).",
        "• 2NF: Composite PK tables (saved_events, order_addons) have zero partial dependencies.",
        "• 3NF: Seat prices are NOT stored in seats; computed dynamically via events.base_price × venue_sections.price_multiplier.",
        "• Audit snapshot: tickets.price_paid preserves exact paid amount for refunds even after surge pricing.",
    ], accent=ROSE, title_size=13.5, body_size=11)

    add_card(s5, 6.82, 1.52, 5.85, 2.55, "Four M:N Junction Tables & Partial Unique Index", [
        "• events ↔ seats resolved via tickets; orders ↔ addons via order_addons.",
        "• users ↔ events resolved via saved_events; split_groups ↔ users/seats via split_shares.",
        "• Why Partial Unique Index on tickets(event_id, seat_id) WHERE ticket_status IN ('VALID','USED')?",
        "  -> Blocks double-booking while allowing REFUNDED seats to be re-sold instantly!",
    ], accent=SKY, title_size=13.5, body_size=11)

    add_card(s5, 0.65, 4.30, 5.85, 2.55, "CHECK Constraints & Referential Integrity", [
        "• CHECK (wallet_balance >= 0), CHECK (is_active IN (0, 1)), CHECK (rating BETWEEN 1 AND 5).",
        "• CHECK (discount_pct BETWEEN 1 AND 80), CHECK (used_count <= max_uses).",
        "• ON DELETE CASCADE: venues -> sections -> seats, orders -> order_addons.",
        "• ON DELETE RESTRICT: events -> orders/tickets (Admin delete on booked event -> HTTP 409!).",
    ], accent=EMERALD, title_size=13.5, body_size=11)

    add_card(s5, 6.82, 4.30, 5.85, 2.55, "10 Indexes & Full Oracle APEX 19c Mirror", [
        "• 10 strategic B-Tree & partial indexes cover JOIN/WHERE hot paths (Q09: 0 full table scans).",
        "• database/oracle_apex_full.sql mirrors all 22 tables, SEQUENCEs, 4 views & 8 PL/SQL triggers.",
        "• Exact dialect parity: AUTOINCREMENT -> SEQUENCE, EXCEPT -> MINUS, RAISE(ABORT) -> RAISE_APPLICATION_ERROR.",
        "• Live SQLite 3 / Oracle APEX syntax toggle inside Database Inspector.",
    ], accent=AMBER, title_size=13.5, body_size=11)

    # ==================== SLIDE 6: DATA ENTRY & 2D/3D SEAT MAP ====================
    s6 = prs.slides.add_slide(blank)
    set_bg(s6, BG_DARK)
    add_header(s6, 6, "05 · Live Data Entry & Concurrency", "3D Multi-Venue Seat Maps & Real-Time 05:00 WebSocket Holds", "STUDENT 2 · 45s")
    add_notes(s6, 5)

    add_fitted_image(s6, SHOTS_DIR / "02_seatmap_checkout.png", 0.65, 1.50, 7.80, 5.30)
    add_bullets(s6, 8.65, 1.62, 4.05, 5.10, [
        ("3 Venue Topologies:", "Humo Arena Horseshoe, Navoi Opera Royal Boxes & Milliy 4-Sided Football Pitch (978 seats)."),
        ("WebSocket Room Sync:", "/ws/events/{id} locks seats in seat_holds (UNIQUE(event_id, seat_id)) & turns them Held across all tabs."),
        ("05:00 Hold Timer:", "Expired holds auto-clean atomically before every seat query and checkout."),
        ("Rich Checkout Flow:", "Promo validation (TTPU20), Loyalty point redemption, Venue Add-ons & Purple Verified Resale seats on map."),
    ], font_size=12.5, accent=ROSE)

    # ==================== SLIDE 7: 6 ACID SAVEPOINT TRANSACTIONS ====================
    s7 = prs.slides.add_slide(blank)
    set_bg(s7, BG_DARK)
    add_header(s7, 7, "06 · ACID Transaction Management", "Six Explicit BEGIN IMMEDIATE + SAVEPOINT Unit-of-Work Flows", "STUDENT 2 · 45s")
    add_notes(s7, 6)

    txs = [
        ("TX-1 · sp_seats_locked", ROSE, "Multi-seat checkout + promo + add-ons + loyalty + wallet deduction (CHECK >= 0 rollback)."),
        ("TX-2 · sp_before_refund", SKY, "Single-seat partial refund -> audit log + parent order sync + instant seat release + waitlist notify."),
        ("TX-3 · sp_event_cancel", AMBER, "Organizer/Admin cancels event -> bulk refunds every valid holder in one atomic commit."),
        ("TX-4 · sp_resale_swap", VIOLET, "P2P resale -> buyer debit, 95% seller payout, ownership transfer & atomic QR code rotation."),
        ("TX-5 · sp_seat_upgrade", EMERALD, "1-Click Balcony/Lower -> VIP swap charging only the exact UZS tier price difference."),
        ("TX-6 · sp_split_pay", ROSE, "Group Split-Bill -> friends pay shares; final share auto-issues all individual QR passes."),
    ]
    for i, (t_head, t_col, t_desc) in enumerate(txs):
        ty = 1.48 + i * 0.90
        add_card(s7, 0.65, ty, 5.75, 0.80, t_head, [t_desc], accent=t_col, title_size=11.5, body_size=10)

    add_fitted_image(s7, SHOTS_DIR / "03_my_tickets.png", 6.60, 1.48, 6.08, 5.36)

    # ==================== SLIDE 8: 22 SQL QUERIES & EXPLAIN PLAN ====================
    s8 = prs.slides.add_slide(blank)
    set_bg(s8, BG_DARK)
    add_header(s8, 8, "07 · SQL Mastery & Query Optimization", "22 Distinct SQL Queries, EXPLAIN QUERY PLAN & Read-Only Console", "STUDENT 1 · 45s")
    add_notes(s8, 7)

    add_fitted_image(s8, SHOTS_DIR / "05_sql_lab.png", 0.65, 1.50, 7.65, 5.30)
    add_bullets(s8, 8.52, 1.58, 4.18, 5.20, [
        ("Q01–Q03 Filtering & Calc:", "Dynamic VIP 1.8× UZS prices, promo utilization %, high-balance VIP wallets."),
        ("Q04–Q08 GROUP BY & HAVING:", "Category & tier revenue, venue capacity, HAVING occupancy >= 60% & rating >= 4.5."),
        ("Q09–Q11 Multi-Table JOIN:", "4-to-7 table joins (VIP boarding manifest, full organizer portfolio)."),
        ("Q12–Q15 Subqueries:", "Nested IN & correlated NOT EXISTS (unbooked VIP seats per show)."),
        ("Q16–Q19 Sets & Windows:", "UNION ALL, INTERSECT, EXCEPT/MINUS & RANK() OVER partitions."),
        ("Q20–Q22 Sandboxed DML:", "INSERT, UPDATE & DELETE proofs + OS-enforced ?mode=ro SQL Console."),
    ], font_size=11.8, accent=SKY)

    # ==================== SLIDE 9: 4 VIEWS & 8 TRIGGERS ====================
    s9 = prs.slides.add_slide(blank)
    set_bg(s9, BG_DARK)
    add_header(s9, 9, "08 · Automated Database Engine", "4 Views & 8 Triggers Enforcing Real Business Rules", "STUDENT 1 · 45s")
    add_notes(s9, 8)

    add_fitted_image(s9, SHOTS_DIR / "06_triggers_proof.png", 0.65, 1.50, 7.50, 5.30)
    add_card(s9, 8.35, 1.50, 4.33, 2.05, "4 Reporting & Security Views", [
        "• vw_event_catalog: storefront metrics & min/max pricing.",
        "• vw_organizer_revenue: net UZS, refunds, occupancy %.",
        "• vw_seat_availability: live 978-seat map & tier pricing.",
        "• vw_customer_public_events: restricts hidden/cancelled PII.",
    ], accent=SKY, title_size=12.5, body_size=10.5)

    add_card(s9, 8.35, 3.72, 4.33, 3.08, "8 Automated SQLite + Oracle Triggers", [
        "1. trg_prevent_double_seat_booking (BEFORE INSERT)",
        "2. trg_prevent_cancelled_event_order (BEFORE INSERT)",
        "3. trg_prevent_promo_overuse (expiry/pause/max_uses)",
        "4. trg_promo_increment_usage (auto counter + audit)",
        "5. trg_ticket_booking_audit (auto audit_logs)",
        "6. trg_ticket_refund_audit (syncs PARTIAL_REFUND)",
        "7. trg_resale_anti_scalper (blocks >120% face value!)",
        "8. trg_waitlist_notify_on_refund (FIFO auto-alert)",
    ], accent=ROSE, title_size=12.5, body_size=10.2)

    # ==================== SLIDE 10: 1-YEAR ANALYTICS & STUDIO ====================
    s10 = prs.slides.add_slide(blank)
    set_bg(s10, BG_DARK)
    add_header(s10, 10, "09 · Organizer Studio & 1-Year History", "12-Month Box-Office Revenue Trend, Heatmaps & Dynamic Pricing", "STUDENT 2 · 40s")
    add_notes(s10, 9)

    add_fitted_image(s10, SHOTS_DIR / "04_organizer_studio.png", 0.65, 1.48, 7.65, 5.38)
    add_bullets(s10, 8.52, 1.58, 4.18, 5.20, [
        ("12 Months of Live Data:", f"{c['orders']:,} orders & {c['tickets']:,} passes spanning Jan–Dec 2026 ({stats['net_revenue']:,} UZS net revenue)."),
        ("All 4 Event Lifecycles:", f"{stats['event_statuses'].get('ON_SALE', 0)} ON_SALE, {stats['event_statuses'].get('SOLD_OUT', 0)} SOLD_OUT, {stats['event_statuses'].get('COMPLETED', 0)} COMPLETED, {stats['event_statuses'].get('CANCELLED', 0)} CANCELLED."),
        ("Venue Demand Heatmap:", "Section-level occupancy % & live Dynamic Surge Pricing (+10%, +20%, -15%)."),
        ("Full Event CRUD & CSV:", "Publish new shows, edit dates/prices, export CSV attendee manifests & bulk cancel-refund."),
    ], font_size=12.5, accent=EMERALD)

    # ==================== SLIDE 11: GATE QR TURNSTILE & PROMOS ====================
    s11 = prs.slides.add_slide(blank)
    set_bg(s11, BG_DARK)
    add_header(s11, 11, "10 · Live Operations & Campaigns", "ISO-18004 Camera QR Turnstile & Live Promo Controls", "STUDENT 2 · 35s")
    add_notes(s11, 10)

    add_fitted_image(s11, SHOTS_DIR / "09_gate_promos.png", 0.65, 1.50, 7.65, 5.30)
    add_bullets(s11, 8.52, 1.62, 4.18, 5.10, [
        ("Webcam QR Check-In:", "Real ISO-18004 QR passes scanned via jsQR + audio chime; marks VALID -> USED with checked_in_at."),
        ("Anti-Reentry Guard:", "Second scan of any USED pass or rotated seller resale QR triggers immediate red ACCESS DENIED."),
        ("Live Promo Lifecycle:", f"{c['promo_codes']} campaigns (WELCOME10, TTPU20, HUMO15, VIP50 full, FLASHPAUSE paused)."),
        ("Instant Pause / Quota:", "PATCH /api/promos/{id} toggles is_active live or adds +25 quota without downtime."),
    ], font_size=12.5, accent=AMBER)

    # ==================== SLIDE 12: RBAC & ADMIN USERS CONSOLE ====================
    s12 = prs.slides.add_slide(blank)
    set_bg(s12, BG_DARK)
    add_header(s12, 12, "11 · Production Security & Access Control", "3-Tier RBAC, PBKDF2 Auth & Admin-Only Users/Roles Console", "STUDENT 2 · 40s")
    add_notes(s12, 11)

    add_fitted_image(s12, SHOTS_DIR / "08_admin_users.png", 0.65, 1.48, 7.55, 5.35)
    add_card(s12, 8.38, 1.48, 4.30, 2.55, "Production Auth & Suspension", [
        "• Per-user salted PBKDF2-HMAC-SHA256 (120k rounds).",
        "• Zero hardcoded credentials or quick-switchers in UI.",
        "• New Customer signup starts at 0 UZS + 100 pts.",
        "• Suspending user (is_active = 0) revokes tokens immediately with HTTP 403 (e.g. scalper_bot99).",
    ], accent=ROSE, title_size=12.5, body_size=10.8)

    add_card(s12, 8.38, 4.22, 4.30, 2.61, "Strict Least-Privilege Boundaries", [
        "• Guest: Browse catalog, maps, resale (Sign In to buy).",
        "• CUSTOMER: Checkout, QR passes, Upgrade, Resale, Splits. Studio & DB Inspector -> HTTP 403.",
        "• ORGANIZER: Studio Analytics, Heatmap, Events, Gate QR, Promos. Admin & DB Inspector -> HTTP 403.",
        "• ADMIN: Users & Roles Console, FK-Protected Delete, DB Inspector (/api/db/*).",
    ], accent=VIOLET, title_size=12.5, body_size=10.4)

    # ==================== SLIDE 13: LIVE DEMO ROADMAP (SECTION 8) ====================
    s13 = prs.slides.add_slide(blank)
    set_bg(s13, BG_DARK)
    add_header(s13, 13, "12 · Live System Demonstration", "7-Step Live Defense Flow (Exact TTPU Section 8 Sequence)", "BOTH · 6 MIN DEMO")
    add_notes(s13, 12)

    steps_demo = [
        ("1. Database Structure", "Student 1", "Sign in as Admin -> DB Inspector -> 22-Table Schema, live row counts (1,147 orders / 2,564 passes) & ER."),
        ("2. Live Data Entry & Concurrency", "Student 2", "Open Event #1 in 2 tabs -> Find Best 2 -> watch instant WebSocket Held lock + 3D map -> book with TTPU20."),
        ("3. 22 SQL Queries & EXPLAIN", "Student 1", "Run Q09 (7-table JOIN), Q19 (RANK OVER), click Analyze Query Plan (0 table scans) & run live Read-Only SQL."),
        ("4. 4 Views & Oracle APEX", "Student 1", "Compare vw_customer_public_events vs vw_organizer_revenue; toggle SQLite 3 <-> Oracle APEX syntax."),
        ("5. 8 Triggers Live Proof", "Student 1", "Fire Double-Booking, Exhausted Promo VIP50 & Anti-Scalper 120% Cap -> exact SQLite IntegrityError!"),
        ("6. ACID SAVEPOINT Flows", "Student 2", "Run 3 ACID Rollback Labs + live Ticket Upgrade / Resale / Refund (watch #1 waitlist auto-notified!)."),
        ("7. Access Control (RBAC)", "Student 2", "Prove Customer HTTP 403 on Studio/DB Inspector -> Admin Users & Roles -> FK-Protected Event Delete (409)."),
    ]
    for i, (st_title, owner, st_desc) in enumerate(steps_demo):
        ty = 1.46 + i * 0.78
        add_rect(s13, 0.65, ty, 12.03, 0.68, CARD_BG, BORDER, radius=True)
        col = ROSE if owner == "Student 1" else SKY
        pill = add_rect(s13, 0.80, ty + 0.14, 1.28, 0.40, CARD_ALT, col, radius=True)
        pill.adjustments[0] = 0.45
        ptf = pill.text_frame
        ptf.vertical_anchor = MSO_ANCHOR.MIDDLE
        pp = ptf.paragraphs[0]
        pp.text = owner.upper()
        pp.alignment = PP_ALIGN.CENTER
        pp.font.name = FONT
        pp.font.size = Pt(9.5)
        pp.font.bold = True
        pp.font.color.rgb = col

        tb = s13.shapes.add_textbox(Inches(2.25), Inches(ty + 0.10), Inches(10.25), Inches(0.50))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        r1 = p.add_run()
        r1.text = st_title + "  —  "
        r1.font.name = FONT
        r1.font.size = Pt(12.5)
        r1.font.bold = True
        r1.font.color.rgb = WHITE
        r2 = p.add_run()
        r2.text = st_desc
        r2.font.name = FONT
        r2.font.size = Pt(11.5)
        r2.font.color.rgb = SILVER

    # ==================== SLIDE 14: SCORECARD & Q&A ====================
    s14 = prs.slides.add_slide(blank)
    set_bg(s14, BG_DARK)
    add_header(s14, 14, "13 · Course Compliance & Q&A", "Every TTPU Databases Requirement Exceeded — Live & Ready", "BOTH · Q&A")
    add_notes(s14, 13)

    rows_score = [
        ("Related 3NF Tables", "6 min", "22 tables", "3.7× — Full 1-year Tashkent box-office domain"),
        ("Distinct SQL Queries", "20 min", "22 queries", "SQLite 3 + Oracle APEX + EXPLAIN + Read-Only Console"),
        ("Database Views", "2 min", "4 views", "Catalog, Revenue, 978-Seat Map & Public Security View"),
        ("Automated Triggers", "2 min", "8 triggers", "Double-booking, Promo, Anti-Scalper 120%, Waitlist FIFO"),
        ("ACID Transactions", "2 min", "6 flows", "Explicit BEGIN IMMEDIATE + SAVEPOINT + ROLLBACK proofs"),
        ("User Roles (RBAC)", "2 min", "3 roles + Guest", "PBKDF2 Auth, Account Suspension, Admin Users Console"),
        ("Production & Tests", "Bonus", "Live + 8/8 CI", "Render.com Live App, Docker, GitHub CI & Oracle PL/SQL"),
    ]
    # Header row
    add_rect(s14, 0.65, 1.50, 12.03, 0.46, ROSE, None, radius=True)
    col_x = [0.85, 3.85, 5.25, 7.15]
    headers = ["Rubric Criterion", "Required", "STAGEPASS", "Highlights"]
    for hx, htxt in zip(col_x, headers):
        htb = s14.shapes.add_textbox(Inches(hx), Inches(1.56), Inches(3.2), Inches(0.32))
        hp = htb.text_frame.paragraphs[0]
        hp.text = htxt.upper()
        hp.font.name = FONT
        hp.font.size = Pt(10.5)
        hp.font.bold = True
        hp.font.color.rgb = WHITE

    for idx, (crit, req, deliv, note) in enumerate(rows_score):
        ry = 2.04 + idx * 0.54
        bg = CARD_BG if idx % 2 == 0 else CARD_ALT
        add_rect(s14, 0.65, ry, 12.03, 0.48, bg, BORDER, radius=True)
        vals = [(crit, WHITE, True), (req, MUTED, False), (deliv, EMERALD, True), (note, SILVER, False)]
        widths = [2.9, 1.3, 1.8, 5.4]
        for vx, vw, (vtxt, vcol, vbold) in zip(col_x, widths, vals):
            vtb = s14.shapes.add_textbox(Inches(vx), Inches(ry + 0.09), Inches(vw), Inches(0.32))
            vp = vtb.text_frame.paragraphs[0]
            vp.text = vtxt
            vp.font.name = FONT
            vp.font.size = Pt(11)
            vp.font.bold = vbold
            vp.font.color.rgb = vcol

    cta = add_rect(s14, 0.65, 5.95, 12.03, 0.92, RGBColor(0x16, 0x18, 0x22), EMERALD, radius=True)
    ctf = cta.text_frame
    ctf.margin_left = Inches(0.25)
    ctf.margin_top = Inches(0.14)
    cp1 = ctf.paragraphs[0]
    cp1.text = "Thank You! Questions & Live Demonstration Ready."
    cp1.font.name = FONT
    cp1.font.size = Pt(16)
    cp1.font.bold = True
    cp1.font.color.rgb = WHITE
    cp2 = ctf.add_paragraph()
    cp2.text = f"Live App: {LIVE_URL}    ·    GitHub: {GITHUB_URL}"
    cp2.font.name = MONO
    cp2.font.size = Pt(11.5)
    cp2.font.color.rgb = EMERALD

    pptx_path = DOCS_DIR / "STAGEPASS_Presentation.pptx"
    prs.save(str(pptx_path))
    print(f"Generated 14-slide PPTX with Speaker Notes: {pptx_path} ({pptx_path.stat().st_size:,}B)")

    # ---------------------------------------------------------
    # B. Build Interactive Offline 14-Slide HTML5 Presentation
    # ---------------------------------------------------------
    def shot_uri(fname: str) -> str:
        fp = DOCS_DIR / fname if fname == "er_diagram.png" else SHOTS_DIR / fname
        return img_to_data_uri(fp) if fp.exists() else ""

    web_slides = [
        {
            "kicker": "TTPU · [SE-26-II] Databases Course Project · Live Production v3",
            "role": "STUDENT 1 · 25s",
            "title": "STAGEPASS",
            "subtitle": "Tashkent Live Event Ticketing, Multi-Venue 2D/3D Box-Office & ACID Relational Database Platform",
            "type": "cover",
            "kpis": [
                ("22", "3NF Tables", "#FF2E54"),
                ("22", "SQL Queries", "#38BDF8"),
                ("4 / 8", "Views / Triggers", "#10B981"),
                ("6 / 3", "ACID / RBAC Roles", "#F59E0B"),
                (f"{c['orders']:,}", "1-Year Orders", "#A78BFA"),
                (f"{c['tickets']:,}", "Issued Passes", "#FF2E54"),
                (net_m, "Net UZS Revenue", "#10B981"),
                ("978", "2D/3D Arena Seats", "#38BDF8"),
            ],
            "notes": speaker_notes[0],
        },
        {
            "kicker": "01 · Problem Statement & Domain",
            "role": "STUDENT 1 · 35s",
            "title": "Why Live Ticketing Demands Strict Relational Integrity",
            "type": "split_right",
            "img": shot_uri("01_home_desktop.png"),
            "bullets": [
                ("Real Tashkent Venues:", "Humo Arena, Navoi Opera Theatre, Milliy Stadium, Magic City Amphitheater & Turkiston Palace (978 seats)."),
                ("Double-Booking Crisis:", "Two fans clicking VIP Row A #9 in the same millisecond must NEVER receive two valid tickets."),
                ("Promo & Scalper Rules:", "Expired, paused, or exhausted promo codes (VIP50 at 2/2) and >120% resales are blocked at DB engine level."),
                ("Atomic Wallet & Refunds:", "Partial refund of 1 seat syncs parent order_status, releases the seat, and credits UZS atomically."),
                ("Zero-Trust RBAC:", "Guests, Customers, Organizers, and Admins see strictly scoped views & APIs — zero debug clutter."),
            ],
            "notes": speaker_notes[1],
        },
        {
            "kicker": "02 · System Engineering",
            "role": "STUDENT 1 · 40s",
            "title": "Clean Layered Architecture (1-to-1 ASP.NET Core / C# Pattern)",
            "type": "layers",
            "layers": [
                ("PRESENTATION SPA", "#38BDF8", "React 18 + TypeScript + Vite + Tailwind CSS", "2D/3D SVG Seat Maps · Recharts 12-Month Analytics · MapLibre GPS Map · WebSocket Client · jsQR Camera Turnstile · EN/UZ/RU"),
                ("ROUTERS & DTOs", "#A78BFA", "backend/routers/ (7 controllers) + backend/schemas/ (4 Pydantic DTOs)", "Bounded domains: auth, catalog, orders, marketplace, studio, admin, database_lab · Strict Depends(require_roles(...)) RBAC"),
                ("ACID SERVICES", "#FF2E54", "backend/services/ (checkout, marketplace, database_lab)", "6 explicit BEGIN IMMEDIATE -> SAVEPOINT -> ROLLBACK TO / COMMIT Unit-of-Work flows · 100% raw parameterized SQL"),
                ("CORE & DUAL DB", "#10B981", "backend/core/ (config, database, security, realtime) -> SQLite WAL + Oracle APEX", "Salted PBKDF2-HMAC-SHA256 (120k iters) · SQLite 3 WAL + FK=ON · 1-to-1 Oracle 19c PL/SQL mirror · Docker + Render + GitHub CI"),
            ],
            "notes": speaker_notes[2],
        },
        {
            "kicker": "03 · Relational Architecture",
            "role": "STUDENT 1 · 45s",
            "title": "22 Normalized Tables in 3NF (Crow's Foot ER Diagram)",
            "type": "er",
            "img": shot_uri("er_diagram.png"),
            "domains": [
                ("1. Identity & Security (3)", "#FF2E54", "users (is_active, role, wallet >= 0), notifications, loyalty_ledger"),
                ("2. Venue Geometry (4)", "#38BDF8", "venues -> venue_sections -> seats (978 coords), categories"),
                ("3. Box-Office Commerce (7)", "#10B981", "events, event_schedule, promo_codes, orders, tickets, addons, order_addons"),
                ("4. Real-Time & Social (7)", "#A78BFA", "seat_holds, resale_listings, split_groups, split_shares, event_waitlist, saved_events, reviews"),
                ("5. Compliance Ledger (1)", "#F59E0B", f"audit_logs ({c['audit_logs']:,} auto-logged trigger & admin rows)"),
            ],
            "notes": speaker_notes[3],
        },
        {
            "kicker": "04 · Schema Design & Integrity",
            "role": "STUDENT 1 · 45s",
            "title": "3NF Proofs, M:N Resolution, Partial Unique Index & Oracle Parity",
            "type": "cards4",
            "cards": [
                ("Third Normal Form (1NF -> 2NF -> 3NF)", "#FF2E54", [
                    "1NF: Atomic columns (event_schedule & order_addons separated).",
                    "2NF: Composite PK tables (saved_events, order_addons) have zero partial dependencies.",
                    "3NF: Seat price computed dynamically via events.base_price × venue_sections.price_multiplier.",
                    "tickets.price_paid stores exact paid snapshot so refunds remain accurate after dynamic pricing.",
                ]),
                ("Four M:N Junctions & Partial Unique Index", "#38BDF8", [
                    "events ↔ seats -> tickets; orders ↔ addons -> order_addons.",
                    "users ↔ events -> saved_events; split_groups ↔ users/seats -> split_shares.",
                    "Partial Unique Index on tickets(event_id, seat_id) WHERE ticket_status IN ('VALID','USED'):",
                    "Prevents double-booking while letting REFUNDED seats be re-sold immediately!",
                ]),
                ("CHECK Constraints & Referential Integrity", "#10B981", [
                    "CHECK (wallet_balance >= 0), CHECK (is_active IN (0, 1)), CHECK (rating BETWEEN 1 AND 5).",
                    "CHECK (discount_pct BETWEEN 1 AND 80), CHECK (used_count <= max_uses).",
                    "ON DELETE CASCADE: venues -> sections -> seats, orders -> order_addons.",
                    "ON DELETE RESTRICT: events -> orders/tickets (Admin delete on booked show -> HTTP 409!).",
                ]),
                ("10 Indexes & Full Oracle APEX 19c Mirror", "#F59E0B", [
                    "10 B-Tree & partial indexes eliminate full table scans on hot JOIN/WHERE paths (Q09: 0 scans).",
                    "database/oracle_apex_full.sql mirrors all 22 tables, SEQUENCEs, 4 views & 8 PL/SQL triggers.",
                    "Dialect parity: AUTOINCREMENT -> SEQUENCE, EXCEPT -> MINUS, RAISE(ABORT) -> RAISE_APPLICATION_ERROR.",
                    "Live SQLite 3 / Oracle APEX toggle inside Admin Database Inspector.",
                ]),
            ],
            "notes": speaker_notes[4],
        },
        {
            "kicker": "05 · Live Data Entry & Concurrency",
            "role": "STUDENT 2 · 45s",
            "title": "3D Multi-Venue Seat Maps & Real-Time 05:00 WebSocket Holds",
            "type": "split_left",
            "img": shot_uri("02_seatmap_checkout.png"),
            "bullets": [
                ("3 Venue Topologies:", "Humo Arena Horseshoe, Navoi Opera Royal Boxes & Milliy 4-Sided Football Pitch (978 seats)."),
                ("WebSocket Room Sync:", "/ws/events/{id} writes seat_holds (UNIQUE(event_id, seat_id)) & turns seats Held across all tabs."),
                ("05:00 Hold Countdown:", "Expired holds auto-clean atomically before every seat map read and checkout."),
                ("Complete Checkout:", "Promo validation (TTPU20), Loyalty points redemption, Venue Add-ons & Purple Verified Resale seats."),
            ],
            "notes": speaker_notes[5],
        },
        {
            "kicker": "06 · ACID Transaction Management",
            "role": "STUDENT 2 · 45s",
            "title": "Six Explicit BEGIN IMMEDIATE + SAVEPOINT Unit-of-Work Flows",
            "type": "tx_split",
            "img": shot_uri("03_my_tickets.png"),
            "txs": [
                ("TX-1 · sp_seats_locked", "#FF2E54", "Multi-seat checkout + promo + add-ons + loyalty + wallet deduction (CHECK >= 0 rollback)."),
                ("TX-2 · sp_before_refund", "#38BDF8", "Single-seat partial refund -> audit log + parent order sync + instant seat release + waitlist notify."),
                ("TX-3 · sp_event_cancel", "#F59E0B", "Event cancellation -> bulk refunds every valid holder in one atomic commit."),
                ("TX-4 · sp_resale_swap", "#A78BFA", "P2P resale -> buyer debit, 95% seller payout, ownership transfer & atomic QR code rotation."),
                ("TX-5 · sp_seat_upgrade", "#10B981", "1-Click Balcony/Lower -> VIP swap paying only the exact UZS price difference."),
                ("TX-6 · sp_split_pay", "#FF2E54", "Group Split-Bill -> friends pay shares; final share auto-issues all QR passes."),
            ],
            "notes": speaker_notes[6],
        },
        {
            "kicker": "07 · SQL Mastery & Query Optimization",
            "role": "STUDENT 1 · 45s",
            "title": "22 Distinct SQL Queries, EXPLAIN QUERY PLAN & Read-Only Console",
            "type": "split_left",
            "img": shot_uri("05_sql_lab.png"),
            "bullets": [
                ("Q01–Q03 Filtering & Calc:", "Dynamic VIP 1.8× UZS prices, promo utilization %, high-balance VIP wallets."),
                ("Q04–Q08 GROUP BY & HAVING:", "Category & tier revenue, venue capacity, HAVING occupancy >= 60% & rating >= 4.5."),
                ("Q09–Q11 Multi-Table JOIN:", "4-to-7 table joins (VIP boarding manifest, full organizer portfolio)."),
                ("Q12–Q15 Subqueries:", "Nested IN & correlated NOT EXISTS (unbooked VIP seats per event)."),
                ("Q16–Q19 Sets & Windows:", "UNION ALL, INTERSECT, EXCEPT/MINUS & RANK() OVER partitions."),
                ("Q20–Q22 Sandboxed DML:", "INSERT, UPDATE & DELETE proofs + OS-enforced ?mode=ro SQL Console."),
            ],
            "notes": speaker_notes[7],
        },
        {
            "kicker": "08 · Automated Database Engine",
            "role": "STUDENT 1 · 45s",
            "title": "4 Views & 8 Triggers Enforcing Real Business Rules",
            "type": "split_left",
            "img": shot_uri("06_triggers_proof.png"),
            "bullets": [
                ("4 Views:", "vw_event_catalog, vw_organizer_revenue, vw_seat_availability & security-restricted vw_customer_public_events."),
                ("Booking & Promo Guards:", "trg_prevent_double_seat_booking, trg_prevent_cancelled_event_order & trg_prevent_promo_overuse."),
                ("Auto Audit & Sync:", "trg_promo_increment_usage, trg_ticket_booking_audit & trg_ticket_refund_audit (PARTIAL_REFUND sync)."),
                ("Anti-Scalper 120% Cap:", "trg_resale_anti_scalper raises ABORT on any fan resale listing above 120% of face value."),
                ("Waitlist FIFO Auto-Notify:", "trg_waitlist_notify_on_refund alerts the #1 queued fan in notifications on any refund."),
            ],
            "notes": speaker_notes[8],
        },
        {
            "kicker": "09 · Organizer Studio & 1-Year History",
            "role": "STUDENT 2 · 40s",
            "title": "12-Month Box-Office Revenue Trend, Heatmaps & Dynamic Pricing",
            "type": "split_left",
            "img": shot_uri("04_organizer_studio.png"),
            "bullets": [
                ("12 Months of Live Data:", f"{c['orders']:,} orders & {c['tickets']:,} passes spanning Jan–Dec 2026 ({stats['net_revenue']:,} UZS net revenue)."),
                ("All 4 Event Lifecycles:", f"{stats['event_statuses'].get('ON_SALE', 0)} ON_SALE, {stats['event_statuses'].get('SOLD_OUT', 0)} SOLD_OUT, {stats['event_statuses'].get('COMPLETED', 0)} COMPLETED, {stats['event_statuses'].get('CANCELLED', 0)} CANCELLED."),
                ("Venue Demand Heatmap:", "Section-level occupancy % & live Dynamic Surge Pricing (+10%, +20%, -15%)."),
                ("Event CRUD & CSV Export:", "Publish new shows, edit dates/prices, export CSV manifests & bulk cancel-refund."),
            ],
            "notes": speaker_notes[9],
        },
        {
            "kicker": "10 · Live Operations & Campaigns",
            "role": "STUDENT 2 · 35s",
            "title": "ISO-18004 Camera QR Turnstile & Live Promo Controls",
            "type": "split_left",
            "img": shot_uri("09_gate_promos.png"),
            "bullets": [
                ("Webcam QR Check-In:", "ISO-18004 QR passes scanned via jsQR + audio chime; marks VALID -> USED with checked_in_at."),
                ("Anti-Reentry Guard:", "Second scan of any USED pass or rotated seller resale QR triggers immediate red ACCESS DENIED."),
                ("Live Promo Lifecycle:", f"{c['promo_codes']} campaigns (WELCOME10, TTPU20, HUMO15, VIP50 full, FLASHPAUSE paused)."),
                ("Instant Pause / Quota:", "PATCH /api/promos/{id} toggles is_active live or adds +25 quota without downtime."),
            ],
            "notes": speaker_notes[10],
        },
        {
            "kicker": "11 · Production Security & Access Control",
            "role": "STUDENT 2 · 40s",
            "title": "3-Tier RBAC, PBKDF2 Auth & Admin-Only Users/Roles Console",
            "type": "split_left",
            "img": shot_uri("08_admin_users.png"),
            "bullets": [
                ("PBKDF2-HMAC-SHA256:", "Per-user salted 120k-iteration password hashing + zero hardcoded credentials in frontend."),
                ("Instant Suspension:", "Setting users.is_active = 0 (e.g. scalper_bot99) immediately rejects logins & Bearer tokens with HTTP 403."),
                ("Guest & Customer:", "Guests browse anonymously; Customers sign up with 0 UZS + 100 pts; Studio/DB Inspector -> HTTP 403."),
                ("Organizer vs Admin:", "Organizers run Studio & Gate; only ADMIN accesses Users & Roles Console + Database Inspector (/api/db/*)."),
            ],
            "notes": speaker_notes[11],
        },
        {
            "kicker": "12 · Live System Demonstration",
            "role": "BOTH · 6 MIN DEMO",
            "title": "7-Step Live Defense Flow (Exact TTPU Section 8 Sequence)",
            "type": "demo",
            "steps": steps_demo,
            "notes": speaker_notes[12],
        },
        {
            "kicker": "13 · Course Compliance & Q&A",
            "role": "BOTH · Q&A",
            "title": "Every TTPU Databases Requirement Exceeded — Live & Ready",
            "type": "scorecard",
            "rows": rows_score,
            "notes": speaker_notes[13],
        },
    ]

    slides_json = json.dumps(web_slides, ensure_ascii=False)
    web_html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>STAGEPASS — TTPU Databases Defense Presentation (14 Slides)</title>
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    background: #050507; color: #FAFAFA; font-family: 'Segoe UI', Inter, system-ui, sans-serif;
    height: 100vh; overflow: hidden; display: flex; flex-direction: column;
  }}
  .stage {{
    flex: 1; display: flex; align-items: center; justify-content: center; padding: 14px 20px 10px;
    min-height: 0; container-type: size; overflow: hidden;
  }}
  .slide {{
    width: min(calc(100cqw - 40px), calc((100cqh - 24px) * 16 / 9));
    aspect-ratio: 16 / 9;
    background: #09090B; border: 1px solid #27272F; border-radius: 14px;
    box-shadow: 0 28px 80px rgba(0,0,0,0.75); position: relative; overflow: hidden;
    display: flex; flex-direction: column; padding: 24px 38px 18px;
  }}
  .slide.light {{ background: #FAFAF9; color: #111827; border-color: #D6D3D1; }}
  .top-bar {{ position: absolute; top: 0; left: 0; right: 0; height: 5px; background: #FF2E54; }}
  .hdr {{ display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; border-bottom: 1px solid #27272F; padding-bottom: 12px; margin-bottom: 16px; }}
  .slide.light .hdr {{ border-color: #D6D3D1; }}
  .kicker {{ font-size: 11px; font-weight: 800; letter-spacing: 0.1em; text-transform: uppercase; color: #FF2E54; margin-bottom: 4px; }}
  .title {{ font-size: clamp(20px, 2.15vw, 31px); font-weight: 800; letter-spacing: -0.02em; line-height: 1.15; }}
  .role-pill {{
    background: #221620; border: 1px solid #FF2E54; color: #FAFAFA; font-size: 11px; font-weight: 700;
    padding: 6px 14px; border-radius: 999px; white-space: nowrap; flex-shrink: 0; margin-top: 2px;
  }}
  .slide.light .role-pill {{ background: #FFE4E6; color: #BE123C; }}
  .body {{ flex: 1; min-height: 0; display: flex; flex-direction: column; justify-content: center; overflow: hidden; }}
  .ftr {{ display: flex; justify-content: space-between; align-items: center; padding-top: 10px; font-size: 11px; color: #94A3B8; }}
  .ftr a {{ color: #10B981; text-decoration: none; font-family: Consolas, monospace; }}
  .ftr .num {{ color: #FF2E54; font-family: Consolas, monospace; font-weight: 700; }}

  /* Cover */
  .cover-title {{ font-size: clamp(44px, 5vw, 72px); font-weight: 900; letter-spacing: -0.03em; margin: 8px 0 6px; }}
  .cover-sub {{ font-size: clamp(16px, 1.55vw, 22px); color: #CBD5E1; max-width: 88%; line-height: 1.35; margin-bottom: 22px; }}
  .kpi-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin-bottom: 18px; }}
  .kpi {{ background: #13151C; border: 1px solid #27272F; border-radius: 10px; padding: 12px 16px; }}
  .kpi-val {{ font-size: clamp(20px, 2vw, 28px); font-weight: 800; }}
  .kpi-lbl {{ font-size: 11.5px; color: #94A3B8; margin-top: 2px; }}
  .cover-strip {{ background: #181A24; border: 1px solid #27272F; border-radius: 10px; padding: 12px 18px; font-size: 12.5px; line-height: 1.6; }}
  .cover-strip code {{ color: #10B981; font-family: Consolas, monospace; }}

  /* Split Layouts */
  .split {{ display: grid; gap: 22px; height: 100%; align-items: center; }}
  .split.right {{ grid-template-columns: 0.92fr 1.15fr; }}
  .split.left {{ grid-template-columns: 1.32fr 0.78fr; }}
  .split.er {{ grid-template-columns: 1.48fr 0.56fr; }}
  .img-frame {{
    background: #13151C; border: 1px solid #27272F; border-radius: 10px; padding: 7px;
    height: 100%; display: flex; align-items: center; justify-content: center; overflow: hidden;
  }}
  .slide.light .img-frame {{ background: #FFFFFF; border-color: #D6D3D1; }}
  .img-frame img {{ max-width: 100%; max-height: 100%; object-fit: contain; border-radius: 6px; display: block; }}
  .bullets {{ list-style: none; display: flex; flex-direction: column; gap: 12px; }}
  .bullets li {{ font-size: clamp(12px, 1.05vw, 15px); line-height: 1.42; color: #CBD5E1; }}
  .bullets li strong {{ color: #FAFAFA; }}
  .bullets li::before {{ content: "▸ "; color: #FF2E54; font-weight: 800; }}

  /* Layers */
  .layers {{ display: flex; flex-direction: column; gap: 11px; }}
  .layer-row {{
    display: grid; grid-template-columns: 220px 1fr; gap: 16px; align-items: center;
    background: #13151C; border: 1px solid #27272F; border-radius: 10px; padding: 12px 16px;
  }}
  .layer-tag {{
    background: #181A24; border: 1px solid currentColor; border-radius: 8px; padding: 14px 10px;
    text-align: center; font-weight: 800; font-size: 12px; letter-spacing: 0.04em;
  }}
  .layer-sub {{ font-family: Consolas, monospace; font-size: 12.5px; font-weight: 700; color: #FAFAFA; margin-bottom: 4px; }}
  .layer-txt {{ font-size: 12.5px; color: #CBD5E1; line-height: 1.4; }}

  /* 4 Cards */
  .cards4 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; height: 100%; }}
  .card {{
    background: #13151C; border: 1px solid #27272F; border-left: 4px solid #FF2E54;
    border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 6px;
  }}
  .card h3 {{ font-size: 14px; font-weight: 800; color: #FAFAFA; margin-bottom: 2px; }}
  .card p {{ font-size: 12px; color: #CBD5E1; line-height: 1.38; }}

  /* Domains (ER sidebar) */
  .domains {{ display: flex; flex-direction: column; gap: 9px; }}
  .dom-card {{
    background: #FFFFFF; border: 1px solid #D6D3D1; border-left: 4px solid #FF2E54;
    border-radius: 8px; padding: 9px 11px;
  }}
  .dom-card h4 {{ font-size: 12px; font-weight: 800; color: #111827; margin-bottom: 2px; }}
  .dom-card p {{ font-size: 10.5px; color: #475569; line-height: 1.35; }}

  /* TX list */
  .tx-list {{ display: flex; flex-direction: column; gap: 8px; }}
  .tx-item {{
    background: #13151C; border: 1px solid #27272F; border-left: 4px solid #FF2E54;
    border-radius: 8px; padding: 8px 12px;
  }}
  .tx-item b {{ font-family: Consolas, monospace; font-size: 12px; color: #FAFAFA; display: block; margin-bottom: 2px; }}
  .tx-item span {{ font-size: 11px; color: #CBD5E1; line-height: 1.32; display: block; }}

  /* Demo Steps */
  .demo-list {{ display: flex; flex-direction: column; gap: 8px; }}
  .demo-row {{
    display: flex; align-items: center; gap: 14px; background: #13151C;
    border: 1px solid #27272F; border-radius: 9px; padding: 10px 14px;
  }}
  .demo-badge {{
    font-size: 10.5px; font-weight: 800; padding: 5px 10px; border-radius: 999px;
    border: 1px solid currentColor; min-width: 96px; text-align: center;
  }}
  .demo-text {{ font-size: 12.8px; color: #CBD5E1; }}
  .demo-text strong {{ color: #FAFAFA; }}

  /* Scorecard */
  table.score {{ width: 100%; border-collapse: separate; border-spacing: 0 6px; }}
  table.score th {{ background: #FF2E54; color: #FFF; text-align: left; padding: 9px 12px; font-size: 11px; text-transform: uppercase; }}
  table.score th:first-child {{ border-radius: 8px 0 0 8px; }}
  table.score th:last-child {{ border-radius: 0 8px 8px 0; }}
  table.score td {{ background: #13151C; border-top: 1px solid #27272F; border-bottom: 1px solid #27272F; padding: 8px 12px; font-size: 12px; color: #CBD5E1; }}
  table.score td:first-child {{ border-left: 1px solid #27272F; border-radius: 8px 0 0 8px; font-weight: 700; color: #FAFAFA; }}
  table.score td:last-child {{ border-right: 1px solid #27272F; border-radius: 0 8px 8px 0; }}
  table.score td.good {{ color: #10B981; font-weight: 800; }}
  .cta-box {{
    margin-top: 12px; background: #161822; border: 1px solid #10B981; border-radius: 10px;
    padding: 12px 18px; display: flex; justify-content: space-between; align-items: center;
  }}

  /* Control Dock & Presenter Notes Drawer */
  .dock {{
    height: 54px; background: #0C0D12; border-top: 1px solid #27272F;
    display: flex; align-items: center; justify-content: space-between; padding: 0 22px; gap: 12px;
  }}
  .btn {{
    background: #181A24; color: #FAFAFA; border: 1px solid #2E303D; border-radius: 8px;
    padding: 7px 14px; font-size: 12.5px; font-weight: 600; cursor: pointer;
  }}
  .btn:hover {{ border-color: #FF2E54; }}
  .btn.active {{ background: #FF2E54; border-color: #FF2E54; color: #FFF; }}
  .progress {{ flex: 1; max-width: 360px; height: 6px; background: #1E202B; border-radius: 999px; overflow: hidden; }}
  .progress-bar {{ height: 100%; background: #FF2E54; transition: width 0.2s ease; }}
  .notes-drawer {{
    display: none; background: #11131A; border-top: 2px solid #FF2E54;
    padding: 14px 28px; max-height: 220px; overflow-y: auto; font-size: 13px; line-height: 1.55; color: #E2E8F0;
    white-space: pre-wrap;
  }}
  .notes-drawer.open {{ display: block; }}
  .notes-label {{ font-size: 10.5px; font-weight: 800; color: #FF2E54; text-transform: uppercase; letter-spacing: 0.08em; margin-bottom: 5px; }}
</style>
</head>
<body>
  <div class="stage"><div id="slide" class="slide"></div></div>
  <div id="notesDrawer" class="notes-drawer">
    <div class="notes-label">Presenter Script (Uzbek + Key English Terms — Press N to hide)</div>
    <div id="notesText"></div>
  </div>
  <div class="dock">
    <div style="display:flex;gap:8px;align-items:center;">
      <button class="btn" onclick="prev()">← Prev</button>
      <button class="btn" onclick="next()">Next →</button>
      <span id="counter" style="font-family:Consolas,monospace;font-size:12.5px;color:#94A3B8;margin-left:6px;">01 / 14</span>
    </div>
    <div class="progress"><div id="pbar" class="progress-bar"></div></div>
    <div style="display:flex;gap:8px;align-items:center;">
      <button id="notesBtn" class="btn" onclick="toggleNotes()">Speaker Script (N)</button>
      <button class="btn" onclick="toggleFull()">Fullscreen (F)</button>
      <a class="btn" href="{LIVE_URL}" target="_blank" style="text-decoration:none;border-color:#10B981;color:#10B981;">Open Live App ↗</a>
    </div>
  </div>
<script>
const SLIDES = {slides_json};
let idx = 0;

function esc(s) {{ return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;'); }}

function render() {{
  const s = SLIDES[idx];
  const el = document.getElementById('slide');
  el.className = 'slide' + (s.type === 'er' ? ' light' : '');
  let body = '';

  if (s.type === 'cover') {{
    const kpis = s.kpis.map(([v,l,c]) => `<div class="kpi"><div class="kpi-val" style="color:${{c}}">${{esc(v)}}</div><div class="kpi-lbl">${{esc(l)}}</div></div>`).join('');
    el.innerHTML = `
      <div class="top-bar"></div>
      <div class="body" style="justify-content:space-between;padding-top:10px;">
        <div>
          <span class="role-pill" style="display:inline-block;margin-bottom:10px;">${{esc(s.kicker)}}</span>
          <div class="cover-title">${{esc(s.title)}}</div>
          <div class="cover-sub">${{esc(s.subtitle)}}</div>
          <div class="kpi-grid">${{kpis}}</div>
        </div>
        <div class="cover-strip">
          <strong>Team:</strong> Fayzulla Lutfullaev &amp; Partner (Year 2 Software Engineering) · FastAPI · SQLite 3 WAL · Oracle APEX · React 18 / TS<br/>
          <strong>Live App:</strong> <code>{LIVE_URL}</code> &nbsp;|&nbsp; <strong>GitHub:</strong> <code>{GITHUB_URL}</code>
        </div>
      </div>`;
  }} else {{
    if (s.type === 'split_right') {{
      const bl = s.bullets.map(([h,b]) => `<li><strong>${{esc(h)}}</strong> ${{esc(b)}}</li>`).join('');
      body = `<div class="split right"><ul class="bullets">${{bl}}</ul><div class="img-frame"><img src="${{s.img}}"/></div></div>`;
    }} else if (s.type === 'split_left') {{
      const bl = s.bullets.map(([h,b]) => `<li><strong>${{esc(h)}}</strong> ${{esc(b)}}</li>`).join('');
      body = `<div class="split left"><div class="img-frame"><img src="${{s.img}}"/></div><ul class="bullets">${{bl}}</ul></div>`;
    }} else if (s.type === 'layers') {{
      const ls = s.layers.map(([t,c,sub,txt]) => `<div class="layer-row"><div class="layer-tag" style="color:${{c}}">${{esc(t)}}</div><div><div class="layer-sub">${{esc(sub)}}</div><div class="layer-txt">${{esc(txt)}}</div></div></div>`).join('');
      body = `<div class="layers">${{ls}}</div>`;
    }} else if (s.type === 'er') {{
      const ds = s.domains.map(([t,c,txt]) => `<div class="dom-card" style="border-left-color:${{c}}"><h4>${{esc(t)}}</h4><p>${{esc(txt)}}</p></div>`).join('');
      body = `<div class="split er"><div class="img-frame"><img src="${{s.img}}"/></div><div class="domains">${{ds}}</div></div>`;
    }} else if (s.type === 'cards4') {{
      const cs = s.cards.map(([t,c,lines]) => `<div class="card" style="border-left-color:${{c}}"><h3>${{esc(t)}}</h3>${{lines.map(l => `<p>• ${{esc(l)}}</p>`).join('')}}</div>`).join('');
      body = `<div class="cards4">${{cs}}</div>`;
    }} else if (s.type === 'tx_split') {{
      const ts = s.txs.map(([h,c,d]) => `<div class="tx-item" style="border-left-color:${{c}}"><b>${{esc(h)}}</b><span>${{esc(d)}}</span></div>`).join('');
      body = `<div class="split right"><div class="tx-list">${{ts}}</div><div class="img-frame"><img src="${{s.img}}"/></div></div>`;
    }} else if (s.type === 'demo') {{
      const ds = s.steps.map(([t,o,d]) => {{
        const c = o === 'Student 1' ? '#FF2E54' : '#38BDF8';
        return `<div class="demo-row"><span class="demo-badge" style="color:${{c}}">${{esc(o.toUpperCase())}}</span><div class="demo-text"><strong>${{esc(t)}} — </strong>${{esc(d)}}</div></div>`;
      }}).join('');
      body = `<div class="demo-list">${{ds}}</div>`;
    }} else if (s.type === 'scorecard') {{
      const rs = s.rows.map(([a,b,c,d]) => `<tr><td>${{esc(a)}}</td><td>${{esc(b)}}</td><td class="good">${{esc(c)}}</td><td>${{esc(d)}}</td></tr>`).join('');
      body = `<table class="score"><thead><tr><th>Rubric Criterion</th><th>Required</th><th>STAGEPASS</th><th>Highlights</th></tr></thead><tbody>${{rs}}</tbody></table>
      <div class="cta-box"><div><strong style="font-size:15px;">Thank You! Ready for Live Demonstration &amp; Q&amp;A</strong></div><div style="font-family:Consolas,monospace;font-size:12px;color:#10B981;">{LIVE_URL}</div></div>`;
    }}
    el.innerHTML = `
      <div class="top-bar"></div>
      <div class="hdr">
        <div><div class="kicker">${{esc(s.kicker)}}</div><div class="title">${{esc(s.title)}}</div></div>
        <div class="role-pill">${{esc(s.role)}}</div>
      </div>
      <div class="body">${{body}}</div>
      <div class="ftr">
        <span>STAGEPASS · TTPU [SE-26-II] Databases &nbsp;|&nbsp; <a href="{LIVE_URL}" target="_blank">{LIVE_URL}</a></span>
        <span class="num">${{String(idx+1).padStart(2,'0')}} / 14</span>
      </div>`;
  }}

  document.getElementById('counter').textContent = `${{String(idx+1).padStart(2,'0')}} / ${{SLIDES.length}}`;
  document.getElementById('pbar').style.width = `${{((idx+1)/SLIDES.length)*100}}%`;
  document.getElementById('notesText').textContent = s.notes;
}}

function next() {{ if (idx < SLIDES.length - 1) {{ idx++; render(); }} }}
function prev() {{ if (idx > 0) {{ idx--; render(); }} }}
function toggleNotes() {{
  document.getElementById('notesDrawer').classList.toggle('open');
  document.getElementById('notesBtn').classList.toggle('active');
}}
function toggleFull() {{
  if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(()=>{{}});
  else document.exitFullscreen().catch(()=>{{}});
}}
document.addEventListener('keydown', (e) => {{
  if (e.key === 'ArrowRight' || e.key === ' ' || e.key === 'PageDown') {{ e.preventDefault(); next(); }}
  else if (e.key === 'ArrowLeft' || e.key === 'PageUp') {{ e.preventDefault(); prev(); }}
  else if (e.key.toLowerCase() === 'n') toggleNotes();
  else if (e.key.toLowerCase() === 'f') toggleFull();
}});
render();
</script>
</body>
</html>
"""
    web_path = DOCS_DIR / "STAGEPASS_Presentation_Web.html"
    web_path.write_text(web_html, encoding="utf-8")
    print(f"Generated interactive 14-slide HTML presentation: {web_path} ({web_path.stat().st_size:,}B)")


# ---------------------------------------------------------------------------
# 4. 2-Student Defense Playbook + Clean LMS ZIP Bundle
# ---------------------------------------------------------------------------
def build_playbook_and_zip(stats: dict):
    c = stats["counts"]
    playbook = f"""# STAGEPASS — 2 Kishilik Himoya Rejasi va Prezentatsiya Ssenariysi (v3 Production)

Ushbu qo'llanma **TTPU `[SE-26-II] Databases`** kurs loyihasining **Section 8 (Project Demonstration)** tartibiga 100% mos:
> **Database structure → data entry → queries/reports → views → trigger execution → transaction example → access control.**

- **Live Production App:** `{LIVE_URL}` (Render.com — istalgan kompyuterdan ochiladi!)
- **Local Fallback:** `http://localhost:8000` (`uvicorn backend.main:app --host 0.0.0.0 --port 8000`)
- **GitHub Repository:** `{GITHUB_URL}`
- **Prezentatsiya fayllari:**
  - `02_STAGEPASS_Presentation.pptx` — 14 slaydlik PowerPoint (**har bir slaydda tayyor Uzbek/English Speaker Notes yozilgan!** PowerPoint Presenter View'da ochsangiz, ekranda faqat slayd, noutbukda esa nutqingiz ko'rinadi).
  - `02b_STAGEPASS_Presentation_Web.html` — Brauzerda ochiladigan interaktiv 16:9 slaydlar (`←/→` almashtirish, `N` — o'zbekcha nutq matni, `F` — fullscreen).

---

## 1-Qism: Slaydlar Bo'yicha Taqsimot (~6 daqiqa)

| Slayd | Mavzu | Kim gapiradi | Vaqt | Asosiy urg'u |
| :---: | --- | :---: | :---: | --- |
| 01 | Cover & Live KPIs | **Student 1 (Fayzulla)** | 25s | 22 jadval, {c['orders']:,} buyurtma, {c['tickets']:,} chipta, {stats['net_revenue']:,} UZS, jonli Render URL |
| 02 | Problem Statement | **Student 1 (Fayzulla)** | 35s | Double-booking, promo overuse, partial refund, RBAC muammolari |
| 03 | Clean Layered Architecture | **Student 1 (Fayzulla)** | 40s | `core` / `schemas` / `services` / `routers` (C# ASP.NET Core 1-to-1) + Raw SQL |
| 04 | 22-Table ER Diagram | **Student 1 (Fayzulla)** | 45s | 5 ta domen, `users.is_active`, 978 o'rindiq, `{c['audit_logs']:,}` audit logs |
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
- 22 ta 3NF jadvalning jonli satr sonlarini ko'rsat (`orders: {c['orders']:,}`, `tickets: {c['tickets']:,}`, `audit_logs: {c['audit_logs']:,}`, `seats: 978`, `users: {c['users']}`).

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
  - **`Studio → Revenue & Analytics`**: 12 oylik 2026 daromad grafigi (`{stats['net_revenue']:,} UZS`).
  - **`Studio → Users & Roles`**: 58 foydalanuvchi, **`scalper_bot99` (`SUSPENDED`)**, yangi Organizer ochish yoki balansni sozlash.
  - **`Studio → Live Gate & Promos`**: `FLASHPAUSE` promokodni 1 klikda yoqish/pauza qilish + QR Turnstile skanerlash.
  - **`Studio → Managed Events`**: `EVT-101` da Delete bos → **`HTTP 409 FOREIGN KEY PROTECTED`** (sotilgan chiptalari bor tadbirni o'chirib bo'lmaydi!).

---

## Himoyaga Tayyorgarlik Uchun Qo'shimcha Fayl
- `09_TTPU_30_Hard_DB_QA.md` — Ustoz so'rashi mumkin bo'lgan 30 ta eng qiyin nazariy va amaliy savolga 15 soniyalik tayyor javoblar!
- `08_STAGEPASS_DEMO_CHEATSHEET.txt` — Barcha test akkauntlar, parollar va 12 ta promokod ro'yxati.
"""
    pb_path = DOCS_DIR / "Defense_Playbook_2_Students.md"
    pb_path.write_text(playbook, encoding="utf-8")

    # Assemble clean LMS_SUBMISSION/ folder
    if LMS_DIR.exists():
        shutil.rmtree(LMS_DIR)
    LMS_DIR.mkdir(parents=True)

    copies = [
        (DOCS_DIR / "STAGEPASS_Database_Project_Report.pdf", LMS_DIR / "01_STAGEPASS_Project_Report.pdf"),
        (DOCS_DIR / "STAGEPASS_Presentation.pptx", LMS_DIR / "02_STAGEPASS_Presentation.pptx"),
        (DOCS_DIR / "STAGEPASS_Presentation_Web.html", LMS_DIR / "02b_STAGEPASS_Presentation_Web.html"),
        (DOCS_DIR / "er_diagram.png", LMS_DIR / "03_STAGEPASS_ER_Diagram.png"),
        (DOCS_DIR / "er_diagram.svg", LMS_DIR / "03_STAGEPASS_ER_Diagram.svg"),
        (ROOT / "database" / "schema.sql", LMS_DIR / "04_schema_sqlite.sql"),
        (ROOT / "database" / "seed.sql", LMS_DIR / "05_seed_full_sqlite.sql"),
        (ROOT / "database" / "oracle_apex_full.sql", LMS_DIR / "06_oracle_apex_full.sql"),
        (pb_path, LMS_DIR / "07_Defense_Playbook_2_Students.md"),
        (ROOT / "STAGEPASS_DEMO_CHEATSHEET.txt", LMS_DIR / "08_STAGEPASS_DEMO_CHEATSHEET.txt"),
        (DOCS_DIR / "TTPU_30_Hard_DB_QA.md", LMS_DIR / "09_TTPU_30_Hard_DB_QA.md"),
        (ROOT / "ARCHITECTURE.md", LMS_DIR / "10_ARCHITECTURE.md"),
        (ROOT / "README.md", LMS_DIR / "README.md"),
    ]
    for src, dst in copies:
        if src.exists():
            shutil.copy2(src, dst)

    zip_path = ROOT / "STAGEPASS_LMS_Submission.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(LMS_DIR.iterdir()):
            zf.write(f, arcname=f"STAGEPASS_LMS_Submission/{f.name}")
    print(f"Created LMS ZIP: {zip_path} ({zip_path.stat().st_size:,}B, {len(list(LMS_DIR.iterdir()))} files)")


if __name__ == "__main__":
    live_stats = load_live_stats()
    generate_er_and_pdf(live_stats)
    build_presentations(live_stats)
    build_playbook_and_zip(live_stats)
