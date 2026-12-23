"""
STAGEPASS — Publication-Grade LMS Documentation & Presentation Generator
Generates:
  1. docs/er_diagram.svg + docs/er_diagram.png (Crisp Vector Crow's Foot ER Diagram — 22 tables)
  2. docs/STAGEPASS_Database_Project_Report.pdf (HTML -> Headless Chrome A4 PDF covering all 12 LMS items)
  3. docs/STAGEPASS_Presentation.pptx (10-slide presentation deck with real dark-theme v3 app screenshots)
  4. docs/Defense_Playbook_2_Students.md (2-student live presentation script & professor Q&A)
  5. LMS_SUBMISSION/ folder + STAGEPASS_LMS_Submission.zip
"""

from __future__ import annotations

import base64
import html
import os
import shutil
import sqlite3
import sys
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from database.queries import QUERIES
from database.seed_data import DB_PATH

DOCS_DIR = ROOT / "docs"
SHOTS_DIR = DOCS_DIR / "screenshots"
LMS_DIR = ROOT / "LMS_SUBMISSION"


def img_to_data_uri(path: Path) -> str:
    raw = path.read_bytes()
    ext = path.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else "image/png"
    return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"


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
            ("CK", "role", "TEXT"),
            ("CK", "wallet_balance", "INT >= 0"),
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
        # Row 4: v3 Live Platform Entities (Holds, Resale, Splits, Waitlist, Loyalty, Schedule)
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
        # Subtle Title & Legend Bar
        '<text x="40" y="24" font-size="14" font-weight="800" fill="#111827">STAGEPASS — Normalized 3NF Entity-Relationship Diagram (22 Tables · Crow\'s Foot Notation)</text>',
        '<text x="1265" y="24" text-anchor="end" font-size="11" font-weight="600" fill="#6B7280">PK = Primary Key · FK = Foreign Key · UQ = Unique · CK = Check</text>',
    ]

    # Orthogonal relationship connectors (drawn underneath table cards)
    # (path_d, label, lx, ly)
    rels = [
        # users 1:N reviews
        ("M 172 206 L 172 320", "1 : N", 190, 265),
        # users 1:N audit_logs (left rail)
        ("M 40 120 L 18 120 L 18 680 L 40 680", "1 : N", 28, 520),
        # users 1:N events (organizer)
        ("M 305 140 L 332 140 L 332 390 L 360 390", "1 : N (organizes)", 320, 265),
        # categories 1:N events
        ("M 492 162 L 492 290", "1 : N", 514, 232),
        # venues 1:N events
        ("M 680 150 L 650 150 L 650 350 L 625 350", "1 : N", 652, 245),
        # venues 1:N venue_sections
        ("M 812 206 L 812 290", "1 : N (CASCADE)", 865, 252),
        # venue_sections 1:N seats
        ("M 945 380 L 1000 380", "1 : N", 972, 370),
        # venues 1:N seats (top bridge)
        ("M 945 145 L 972 145 L 972 335 L 1000 335", "1 : N", 972, 245),
        # events 1:N reviews
        ("M 360 410 L 305 410", "1 : N", 332, 400),
        # events 1:N orders
        ("M 492 522 L 492 600", "1 : N", 512, 565),
        # users 1:N orders (routed below reviews)
        ("M 172 465 L 172 558 L 415 558 L 415 600", "1 : N (places)", 295, 548),
        # promo_codes 1:N orders (right-center corridor)
        ("M 1132 206 L 1132 248 L 1285 248 L 1285 820 L 492 820 L 492 788", "0..1 : N (applies)", 890, 812),
        # orders 1:N tickets
        ("M 625 695 L 760 695", "1 : N (CASCADE)", 692, 685),
        # events 1:N tickets
        ("M 625 465 L 692 465 L 692 655 L 760 655", "1 : N", 712, 560),
        # seats 1:N tickets (M:N resolution!)
        ("M 1030 456 L 1030 580 L 892 580 L 892 600", "1 : N (booked)", 960, 570),
        # events 1:N saved_events
        ("M 625 505 L 1175 505 L 1175 580", "1 : N (saved)", 1140, 540),
        # orders 1:N order_addons
        ("M 492 788 L 492 858 L 1175 858 L 1175 824", "1 : N (upgrades)", 835, 848),
        # addons 1:N order_addons
        ("M 305 892 L 1220 892 L 1220 824", "1 : N", 760, 882),
        # split_groups 1:N split_shares
        ("M 945 1030 L 1000 1030", "1 : N", 972, 1016),
        # tickets 1:0..1 resale_listings
        ("M 820 792 L 820 926 L 492 926 L 492 955", "1 : 0..1 (resale)", 660, 918),
        # users 1:N notifications (left rail continuation)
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

    # Render Entity Cards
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


def generate_er_and_pdf():
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    svg_str = build_er_diagram_svg()
    svg_path = DOCS_DIR / "er_diagram.svg"
    png_path = DOCS_DIR / "er_diagram.png"
    svg_path.write_text(svg_str, encoding="utf-8")

    # Collect live query outputs & schema metadata directly from stagepass.db
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")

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

    views_rows = conn.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='view' ORDER BY name"
    ).fetchall()
    triggers_rows = conn.execute(
        "SELECT name, tbl_name, sql FROM sqlite_master WHERE type='trigger' ORDER BY name"
    ).fetchall()

    table_order = [
        "users", "venues", "venue_sections", "seats", "categories",
        "events", "promo_codes", "orders", "tickets", "reviews",
        "audit_logs", "saved_events", "addons", "order_addons",
        "seat_holds", "resale_listings", "split_groups", "split_shares",
        "notifications", "event_waitlist", "loyalty_ledger", "event_schedule",
    ]
    table_meta = []
    for t in table_order:
        cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        fks = conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()
        pk_cols = [c["name"] for c in cols if c["pk"]]
        fk_desc = [f"{f['from']} → {f['table']}.{f['to']}" for f in fks]
        table_meta.append((t, cnt, ", ".join(pk_cols), ", ".join(fk_desc) or "—", len(cols)))
    conn.close()

    # Render ER PNG & HTML-to-PDF using Chrome
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome")

        # 1. Rasterize ER diagram SVG at 2x retina PNG for PPTX & embedding
        epage = browser.new_page(viewport={"width": 1360, "height": 1355}, device_scale_factor=2)
        epage.set_content(f'<html><body style="margin:0;padding:16px;background:#FAFAF9;">{svg_str}</body></html>')
        epage.screenshot(path=str(png_path), full_page=True)
        epage.close()

        # 2. Build clean HTML Report covering ALL 12 LMS Section 7 required items
        def render_result_table(cols, rows):
            if not rows:
                return "<p class='muted'>No rows returned.</p>"
            ths = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
            trs = []
            for r in rows:
                tds = "".join(f"<td>{html.escape('NULL' if v is None else str(v)[:44])}</td>" for v in r)
                trs.append(f"<tr>{tds}</tr>")
            return f"<table class='res-tbl'><thead><tr>{ths}</tr></thead><tbody>{''.join(trs)}</tbody></table>"

        queries_html = []
        for q, cols, rows, note in query_blocks:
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
            for v in views_rows
        )
        triggers_html = "".join(
            f"<div class='q-card'><div class='q-head'><span class='badge'>TRIGGER</span><span class='q-title'>{html.escape(tr['name'])}</span><span class='q-cat'>ON {html.escape(tr['tbl_name'])}</span></div><pre class='sql'>{html.escape(tr['sql'])}</pre></div>"
            for tr in triggers_rows
        )

        tables_rows_html = "".join(
            f"<tr><td><code>{t}</code></td><td>{cnt}</td><td><code>{pk}</code></td><td><code>{html.escape(fk)}</code></td><td>{ncols}</td></tr>"
            for t, cnt, pk, fk, ncols in table_meta
        )

        shots_html = ""
        shot_items = [
            ("01_home_desktop.png", "Figure 1 — Dark Editorial Storefront, Live Notification Bell & Wishlist"),
            ("01b_calendar_view.png", "Figure 2 — Verified Fan-to-Fan Resale Exchange (120% Anti-Scalper Cap)"),
            ("01c_tashkent_map.png", "Figure 3 — Dark-Tinted Real-GPS Tashkent Venues Interactive Map (MapLibre GL)"),
            ("02_seatmap_checkout.png", "Figure 4 — Humo Arena 3D Seat Map, Live WebSocket Holds & 05:00 Countdown"),
            ("02b_stadium_seatmap.png", "Figure 5 — Milliy Stadium 4-Sided Football Pitch Seat Map"),
            ("02c_opera_seatmap.png", "Figure 6 — Alisher Navoi Opera Theatre + Orchestra Pit & Royal Boxes"),
            ("03_my_tickets.png", "Figure 7 — My Tickets: 3D Holographic Pass, Seat Upgrade, Resale & Split-Bills"),
            ("04_organizer_studio.png", "Figure 8 — Organizer Portal Analytics, CSV Export & Gate Pass Verifier"),
            ("05_sql_lab.png", "Figure 9 — Database Inspector (22 Queries + SQLite / Oracle APEX Console)"),
            ("06_triggers_proof.png", "Figure 10 — Live 8-Trigger Sandbox Proof (trg_resale_anti_scalper 120% Cap)"),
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
        schema_excerpt = (raw_schema[:idx_cut].rstrip() if idx_cut > 0 else raw_schema[:3200]) + "\n\n-- ... (Full 22-table DDL, 4 Views, 8 Triggers & 978-seat seed provided in database/schema.sql, database/seed.sql & database/oracle_apex_full.sql)"

        report_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8" />
<style>
  @page {{ size: A4; margin: 13mm 14mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: 'Segoe UI', Inter, Arial, sans-serif; color: #111827; font-size: 9.5pt; line-height: 1.48; margin: 0; }}
  .cover {{
    min-height: 255mm; display: flex; flex-direction: column; justify-content: space-between;
    padding: 18mm 12mm; border: 1.5px solid #E7E5E4; border-radius: 14px; background: #FAFAF9;
    page-break-after: always;
  }}
  .pill {{ display: inline-block; background: #FFE4E6; color: #BE123C; font-weight: 700; font-size: 8.5pt; padding: 4px 10px; border-radius: 999px; letter-spacing: 0.06em; text-transform: uppercase; }}
  .cover h1 {{ font-size: 30pt; line-height: 1.1; margin: 14px 0 8px; letter-spacing: -0.02em; }}
  .cover h2 {{ font-size: 13pt; font-weight: 500; color: #4B5563; margin: 0 0 22px; }}
  .stat-grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 22px 0; }}
  .stat-box {{ background: #FFFFFF; border: 1px solid #E7E5E4; border-radius: 10px; padding: 12px; }}
  .stat-num {{ font-size: 18pt; font-weight: 800; color: #E11D48; }}
  .stat-lbl {{ font-size: 8pt; color: #6B7280; font-weight: 600; text-transform: uppercase; margin-top: 2px; }}
  h1.sec {{ font-size: 14.5pt; color: #111827; border-bottom: 2px solid #E11D48; padding-bottom: 4px; margin: 18px 0 10px; page-break-after: avoid; }}
  h2.sub {{ font-size: 11pt; color: #1F2937; margin: 12px 0 6px; page-break-after: avoid; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8px 0 12px; font-size: 8.3pt; }}
  th {{ background: #111827; color: #FFFFFF; text-align: left; padding: 6px 8px; font-weight: 600; }}
  td {{ border-bottom: 1px solid #E5E7EB; padding: 5px 8px; vertical-align: top; }}
  tr:nth-child(even) td {{ background: #FAFAF9; }}
  code {{ font-family: Consolas, 'JetBrains Mono', monospace; font-size: 8pt; background: #F3F4F6; padding: 1px 4px; border-radius: 4px; }}
  pre.sql {{
    background: #0F172A; color: #E2E8F0; padding: 8px 10px; border-radius: 8px;
    font-family: Consolas, monospace; font-size: 7.4pt; line-height: 1.4;
    white-space: pre-wrap; word-break: break-word; margin: 5px 0 7px;
  }}
  .q-card {{ border: 1px solid #E7E5E4; border-radius: 10px; padding: 9px 11px; margin-bottom: 10px; break-inside: avoid; background: #FFFFFF; }}
  .q-head {{ display: flex; align-items: center; gap: 7px; margin-bottom: 4px; flex-wrap: wrap; }}
  .badge {{ background: #E11D48; color: #FFF; font-family: Consolas, monospace; font-size: 7.8pt; font-weight: 700; padding: 2px 7px; border-radius: 5px; }}
  .q-title {{ font-weight: 700; font-size: 9.5pt; color: #111827; }}
  .q-cat {{ margin-left: auto; font-size: 7.5pt; font-weight: 600; color: #6B7280; background: #F3F4F6; padding: 2px 7px; border-radius: 999px; }}
  .q-desc {{ margin: 0 0 5px; font-size: 8.3pt; color: #4B5563; }}
  .res-tbl {{ font-size: 7.4pt; margin: 4px 0 0; }}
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
    <span class="pill">TTPU · [SE-26-II] Databases Course Project</span>
    <h1>STAGEPASS</h1>
    <h2>Live Event Ticketing, Curved Arena Seat-Reservation &amp; ACID Transaction Relational Database Platform for Tashkent</h2>
    <p style="color:#374151; max-width:92%;">
      A complete relational database system integrated with a full-stack web application serving Tashkent's premier venues
      (Humo Arena, Alisher Navoi Opera &amp; Ballet Theatre, Milliy Stadium, Magic City Amphitheater, and Turkiston Palace).
      Demonstrates 3NF relational modeling across 22 tables, 978 mapped multi-venue seats, 22 distinct SQL queries (SQLite &amp; Oracle APEX),
      4 reporting/security views, 8 automated business-rule triggers, real-time WebSocket seat holds, Fan-to-Fan P2P resale, group split-bill,
      1-click seat upgrades, waitlist auto-notify, loyalty rewards, and 3-tier RBAC.
    </p>
    <div class="stat-grid">
      <div class="stat-box"><div class="stat-num">22</div><div class="stat-lbl">3NF Tables</div></div>
      <div class="stat-box"><div class="stat-num">22</div><div class="stat-lbl">SQL Queries</div></div>
      <div class="stat-box"><div class="stat-num">4 / 8</div><div class="stat-lbl">Views / Triggers</div></div>
      <div class="stat-box"><div class="stat-num">6 / 3</div><div class="stat-lbl">ACID / Roles</div></div>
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
      <strong>Stack:</strong> FastAPI · SQLite 3 · Oracle APEX · React/TypeScript<br/>
      <strong>Year:</strong> 2026
    </div>
  </div>
</section>

<h1 class="sec">1. Project Title &amp; Problem Description</h1>
<p>
  <strong>Project Title:</strong> STAGEPASS — Live Event Ticketing &amp; Interactive Arena Seat-Reservation Database Platform.<br/>
  <strong>Problem Statement:</strong> Live entertainment ticketing in Tashkent faces four critical relational data challenges:
  (1) <em>concurrent seat double-booking</em> during high-demand drops at Humo Arena or Milliy Stadium;
  (2) <em>promo-code over-redemption</em> beyond campaign ceilings or expiration dates;
  (3) <em>partial payment / partial refund inconsistencies</em> when wallet balances fail mid-checkout or a customer returns one seat from a multi-seat order; and
  (4) <em>role separation</em> between public ticket buyers, event organizers, and platform administrators.
  STAGEPASS enforces every business rule directly inside the relational database engine using primary/foreign keys,
  <code>CHECK</code> and <code>UNIQUE</code> constraints, 8 triggers, 4 views, WebSocket seat holds, and explicit <code>BEGIN IMMEDIATE / SAVEPOINT / ROLLBACK TO / COMMIT</code> transactions.
</p>

<h1 class="sec">2. Requirements &amp; Business Rules</h1>
<ul>
  <li><strong>BR-01 (Anti-Double-Booking):</strong> A physical seat at a given event can have at most one active ticket (<code>VALID</code> or <code>USED</code>). Enforced via both partial unique index <code>idx_tickets_no_double_booking</code> and trigger <code>trg_prevent_double_seat_booking</code>.</li>
  <li><strong>BR-02 (Non-Negative Wallet):</strong> Every user's UZS wallet balance is protected by <code>CHECK (wallet_balance &gt;= 0)</code>; insufficient funds trigger full ACID rollback releasing locked seats.</li>
  <li><strong>BR-03 (Promo Campaign Ceiling &amp; Expiry):</strong> Promo codes enforce <code>discount_pct BETWEEN 1 AND 80</code>, <code>used_count &lt;= max_uses</code>, and trigger <code>trg_prevent_promo_overuse</code> blocks expired or exhausted codes (e.g., <code>VIP50</code> at 2/2).</li>
  <li><strong>BR-04 (Cancelled Event Booking Lock):</strong> Trigger <code>trg_prevent_cancelled_event_order</code> blocks any new order for <code>CANCELLED</code> or <code>COMPLETED</code> events.</li>
  <li><strong>BR-05 (Automatic Refund Sync &amp; Seat Release):</strong> Marking a ticket <code>REFUNDED</code> automatically fires <code>trg_ticket_refund_audit</code>, logs to <code>audit_logs</code>, updates parent <code>orders.order_status</code> (<code>PARTIAL_REFUND</code> or <code>REFUNDED</code>), and immediately frees the seat on <code>vw_seat_availability</code>.</li>
  <li><strong>BR-06 (3NF Normalization &amp; RBAC):</strong> Zero transitive dependencies across 22 tables. Three roles (<code>CUSTOMER</code>, <code>ORGANIZER</code>, <code>ADMIN</code>) enforce least-privilege access across UI and API endpoints.</li>
  <li><strong>BR-07 (Anti-Scalper P2P Resale &amp; QR Rotation):</strong> Trigger <code>trg_resale_anti_scalper</code> blocks any resale listing priced above 120% of face value; every completed resale atomically pays the seller 95% and rotates the ticket's QR code so the seller's old QR is voided.</li>
  <li><strong>BR-08 (Waitlist FIFO Auto-Notify &amp; Loyalty Ledger):</strong> Trigger <code>trg_waitlist_notify_on_refund</code> automatically notifies the earliest waiting fan in <code>notifications</code> when any ticket is refunded; <code>loyalty_ledger</code> tracks Bronze/Silver/Gold points and checkout redemptions.</li>
</ul>

<h1 class="sec">3. Entity-Relationship (ER) Diagram</h1>
<div class="er-box">
  <img src="{img_to_data_uri(png_path)}" alt="STAGEPASS Crow's Foot ER Diagram" />
</div>

<h1 class="sec page-break">4. Relational Schema &amp; 5. Tables, Primary Keys &amp; Foreign Keys</h1>
<p><strong>Normalized Relational Notation (3NF — Primary Keys underlined via PK, Foreign Keys noted):</strong></p>
<ul>
  <li><code>users(<u>user_id</u>, username UQ, full_name, email UQ, phone, password_hash, role CK, wallet_balance CK &gt;= 0, created_at)</code></li>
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
  <thead><tr><th>Table Name</th><th>Seed Rows</th><th>Primary Key</th><th>Foreign Keys</th><th>Cols</th></tr></thead>
  <tbody>{tables_rows_html}</tbody>
</table>

<h1 class="sec">6. Database Creation &amp; Sample Data SQL Script (Excerpt)</h1>
<p>Complete executable scripts are supplied in <code>database/schema.sql</code>, <code>database/seed.sql</code>, and Oracle APEX PL/SQL <code>database/oracle_apex_full.sql</code>.</p>
<pre class="sql">{html.escape(schema_excerpt)}</pre>

<h1 class="sec page-break">7. Twenty-Two (22) Distinct SQL Queries with Purpose &amp; Live Results</h1>
<p>All 22 queries exceed the 20-query rubric and include both SQLite 3 and Oracle APEX syntax inside <code>database/queries.py</code> and the live <strong>SQL Lab</strong> UI.</p>
{''.join(queries_html)}

<h1 class="sec page-break">8. Advanced Database Features — 4 Views &amp; 8 Triggers</h1>
<h2 class="sub">8.1 Four Database Views</h2>
{views_html}
<h2 class="sub">8.2 Eight Automated Database Triggers</h2>
{triggers_html}

<h1 class="sec page-break">9. ACID Transaction Examples (BEGIN / SAVEPOINT / ROLLBACK TO / COMMIT)</h1>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-1</span><span class="q-title">Multi-Seat Checkout with Promo &amp; Wallet Settlement (SAVEPOINT sp_seats_locked)</span></div>
  <p class="q-desc">Locks selected arena seats, validates promo campaign via trigger, saves state before wallet deduction, and rolls back completely if payment fails or wallet balance would become negative.</p>
  <pre class="sql">BEGIN IMMEDIATE;
INSERT INTO orders (order_code, user_id, event_id, promo_id, subtotal_amount, discount_amount, service_fee_total, total_amount)
VALUES ('ORD-DEMO01', 4, 1, 1, 792000, 158400, 30000, 663600);
INSERT INTO tickets (ticket_code, order_id, event_id, seat_id, holder_name, price_paid, ticket_status)
VALUES ('SP-DEMO1', last_insert_rowid(), 1, 24, 'Azizbek Tursunov', 316800, 'VALID');
SAVEPOINT sp_seats_locked;
UPDATE users SET wallet_balance = wallet_balance - 663600 WHERE user_id = 4; -- CHECK (wallet_balance &gt;= 0)
-- On simulated gateway error: ROLLBACK TO sp_seats_locked; ROLLBACK;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-2</span><span class="q-title">Partial Ticket Refund &amp; Immediate Physical Seat Release (SAVEPOINT sp_before_refund)</span></div>
  <p class="q-desc">Marks a single ticket REFUNDED (trigger logs audit &amp; updates parent order to PARTIAL_REFUND) and credits the exact UZS amount back to the buyer wallet atomically.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_before_refund;
UPDATE tickets SET ticket_status = 'REFUNDED' WHERE ticket_id = :tid AND ticket_status = 'VALID';
UPDATE users SET wallet_balance = wallet_balance + :price_paid WHERE user_id = :uid;
-- On simulated reversal outage: ROLLBACK TO sp_before_refund; ROLLBACK;
COMMIT;</pre>
</div>
<div class="q-card">
  <div class="q-head"><span class="badge">TX-3</span><span class="q-title">Atomic Event Cancellation &amp; Bulk Wallet Refund (SAVEPOINT sp_event_cancel)</span></div>
  <p class="q-desc">Organizer/Admin cancels an event and refunds every valid ticket buyer's wallet in a single atomic transaction — zero partial refunds on failure.</p>
  <pre class="sql">BEGIN IMMEDIATE;
SAVEPOINT sp_event_cancel;
UPDATE events SET status = 'CANCELLED' WHERE event_id = :eid;
-- Credit each buyer's SUM(price_paid) to users.wallet_balance
UPDATE orders SET order_status = 'CANCELLED' WHERE event_id = :eid;
UPDATE tickets SET ticket_status = 'REFUNDED' WHERE event_id = :eid AND ticket_status = 'VALID';
COMMIT;</pre>
</div>

<div style="break-inside: avoid;">
<h1 class="sec">10. Access Control (3-Tier RBAC Matrix)</h1>
<table>
  <thead><tr><th>Feature / API Endpoint</th><th>CUSTOMER (customer/user123)</th><th>ORGANIZER (organizer/org123)</th><th>ADMIN (admin/admin123)</th></tr></thead>
  <tbody>
    <tr><td>Browse Catalog, Curved Seat Map &amp; Checkout</td><td>Allowed</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>View Own QR Passes &amp; Self-Refund</td><td>Allowed</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Organizer Studio Analytics (<code>/api/studio/overview</code>)</td><td>HTTP 403 Blocked</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Publish / Edit Events, Gate QR Check-In, Bulk Cancel</td><td>HTTP 403 Blocked</td><td>Allowed</td><td>Allowed</td></tr>
    <tr><td>Hard-Delete Events / Promos &amp; Reset Demo DB</td><td>HTTP 403 Blocked</td><td>HTTP 403 Blocked</td><td>Allowed</td></tr>
  </tbody>
</table>
</div>

<h1 class="sec page-break">11. Screenshots of the Working Web Application</h1>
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
    print(f"Generated ER diagram ({png_path.stat().st_size}B) & PDF ({pdf_path.stat().st_size}B)")


# ---------------------------------------------------------------------------
# 2. 10-Slide Startup-Grade PowerPoint Presentation (PPTX)
# ---------------------------------------------------------------------------
def build_pptx():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    BG_LIGHT = RGBColor(0xFA, 0xFA, 0xF9)
    BG_DARK = RGBColor(0x0B, 0x0F, 0x19)
    INK = RGBColor(0x11, 0x18, 0x27)
    MUTED = RGBColor(0x6B, 0x72, 0x80)
    ROSE = RGBColor(0xE1, 0x1D, 0x48)
    WHITE = RGBColor(0xFF, 0xFF, 0xFF)
    CARD_BORDER = RGBColor(0xE7, 0xE5, 0xE4)

    def set_bg(slide, color):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = color

    def add_header(slide, kicker, title, dark=False):
        tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.42), Inches(11.8), Inches(0.35))
        p = tb.text_frame.paragraphs[0]
        p.text = kicker.upper()
        p.font.size = Pt(11)
        p.font.bold = True
        p.font.color.rgb = ROSE

        tb2 = slide.shapes.add_textbox(Inches(0.65), Inches(0.72), Inches(12.0), Inches(0.65))
        p2 = tb2.text_frame.paragraphs[0]
        p2.text = title
        p2.font.size = Pt(28)
        p2.font.bold = True
        p2.font.color.rgb = WHITE if dark else INK

    def add_bullets(slide, left, top, width, height, items, font_size=15, dark=False):
        tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        for i, item in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"•  {item}"
            p.space_after = Pt(10)
            p.font.size = Pt(font_size)
            p.font.color.rgb = WHITE if dark else INK

    # Slide 1: Cover (Dark Dramatic)
    s1 = prs.slides.add_slide(blank)
    set_bg(s1, BG_DARK)
    tb = s1.shapes.add_textbox(Inches(0.8), Inches(1.4), Inches(11.5), Inches(0.4))
    p = tb.text_frame.paragraphs[0]
    p.text = "TURIN POLYTECHNIC UNIVERSITY IN TASHKENT · [SE-26-II] DATABASES"
    p.font.size = Pt(13)
    p.font.bold = True
    p.font.color.rgb = ROSE

    tb2 = s1.shapes.add_textbox(Inches(0.8), Inches(1.95), Inches(11.5), Inches(1.4))
    p2 = tb2.text_frame.paragraphs[0]
    p2.text = "STAGEPASS"
    p2.font.size = Pt(58)
    p2.font.bold = True
    p2.font.color.rgb = WHITE

    tb3 = s1.shapes.add_textbox(Inches(0.8), Inches(3.25), Inches(10.5), Inches(1.0))
    tf3 = tb3.text_frame
    tf3.word_wrap = True
    p3 = tf3.paragraphs[0]
    p3.text = "Live Event Ticketing, Curved Arena Seat-Reservation & ACID Transaction Relational Database Platform for Tashkent"
    p3.font.size = Pt(22)
    p3.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)

    for idx, (num, lbl) in enumerate([("22", "3NF Tables"), ("978", "Mapped Venue Seats"), ("22", "SQL Queries"), ("4 / 8 / 6", "Views / Triggers / ACID")]):
        left = 0.8 + idx * 2.95
        card = s1.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(4.75), Inches(2.7), Inches(1.2))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(0x16, 0x1E, 0x2E)
        card.line.color.rgb = RGBColor(0x33, 0x41, 0x55)
        tf = card.text_frame
        tf.paragraphs[0].text = num
        tf.paragraphs[0].font.size = Pt(26)
        tf.paragraphs[0].font.bold = True
        tf.paragraphs[0].font.color.rgb = ROSE
        p_sub = tf.add_paragraph()
        p_sub.text = lbl
        p_sub.font.size = Pt(12)
        p_sub.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    tb_f = s1.shapes.add_textbox(Inches(0.8), Inches(6.5), Inches(11.5), Inches(0.5))
    pf = tb_f.text_frame.paragraphs[0]
    pf.text = "Team: Fayzulla Lutfullaev & Partner (2nd-Year Software Engineering)  ·  FastAPI + SQLite 3 + Oracle APEX + React"
    pf.font.size = Pt(13)
    pf.font.color.rgb = RGBColor(0x94, 0xA3, 0xB8)

    # Slide 2: Problem & Real-World Domain (Student 1)
    s2 = prs.slides.add_slide(blank)
    set_bg(s2, BG_LIGHT)
    add_header(s2, "01 · Problem & Domain (Student 1)", "Why Ticketing Demands Strict Relational Integrity")
    add_bullets(s2, 0.7, 1.65, 5.6, 5.2, [
        "Real Tashkent venues: Humo Arena, Alisher Navoi Opera Theatre, Milliy Stadium, Magic City Amphitheater, Turkiston Palace.",
        "Double-booking crisis: two fans clicking VIP Row B Seat 14 at the same millisecond must never both get valid passes.",
        "Atomic payment & refunds: deducting wallet funds, applying promo codes, and locking seats must commit or rollback as one unit.",
        "Strict Role Separation (RBAC): Customers cannot see organizer revenue, publish events, or delete records.",
    ], font_size=15)
    if (SHOTS_DIR / "01_home_desktop.png").exists():
        s2.shapes.add_picture(str(SHOTS_DIR / "01_home_desktop.png"), Inches(6.55), Inches(1.6), width=Inches(6.2))

    # Slide 3: ER Diagram (Student 1)
    s3 = prs.slides.add_slide(blank)
    set_bg(s3, BG_LIGHT)
    add_header(s3, "02 · Relational Architecture (Student 1)", "22 Normalized Tables in 3NF (Crow's Foot ER Diagram)")
    if (DOCS_DIR / "er_diagram.png").exists():
        s3.shapes.add_picture(str(DOCS_DIR / "er_diagram.png"), Inches(2.15), Inches(1.42), height=Inches(5.8))

    # Slide 4: Normalization & Integrity Constraints (Student 1)
    s4 = prs.slides.add_slide(blank)
    set_bg(s4, BG_LIGHT)
    add_header(s4, "03 · Schema Integrity (Student 1)", "Primary Keys, Foreign Keys, CHECK, UNIQUE & 3NF")
    add_bullets(s4, 0.7, 1.65, 11.8, 5.2, [
        "3NF Decomposition: Venues → Venue Sections (pricing tiers) → 978 physical Seats across 3 venue layouts eliminates repeated tier prices & coordinates.",
        "M:N Resolution: tickets table cleanly resolves orders/events ↔ physical seats with partial unique index on (event_id, seat_id) WHERE ticket_status IN ('VALID','USED').",
        "Domain Constraints: CHECK(wallet_balance >= 0), CHECK(discount_pct BETWEEN 1 AND 80), CHECK(used_count <= max_uses), CHECK(rating BETWEEN 1 AND 5).",
        "Referential Integrity: ON DELETE CASCADE for venue → sections → seats; FK RESTRICT protects events/promos with historical sales.",
        "Full Oracle APEX compatibility: database/oracle_apex_full.sql mirrors every table, sequence, view, and PL/SQL trigger.",
    ], font_size=16)

    # Slide 5: Interactive Curved Arena Seat Map (Student 2)
    s5 = prs.slides.add_slide(blank)
    set_bg(s5, BG_LIGHT)
    add_header(s5, "04 · Consumer Storefront & Seat Map (Student 2)", "3D Arena Map, Real-Time WebSocket Holds & 05:00 Timer")
    if (SHOTS_DIR / "02_seatmap_checkout.png").exists():
        s5.shapes.add_picture(str(SHOTS_DIR / "02_seatmap_checkout.png"), Inches(0.65), Inches(1.55), width=Inches(7.7))
    add_bullets(s5, 8.6, 1.7, 4.2, 5.0, [
        "Live WebSocket room (/ws/events/{id}) syncs seat holds in real time across tabs with a 5-min countdown.",
        "2D | 3D isometric arena tilt + click-to-zoom numbered seats & By Section picker.",
        "Purple Verified Resale seats clickable directly on the arena map.",
        "Split-Bill with friends + Loyalty Points redemption + Promo validation (TTPU20).",
    ], font_size=14)

    # Slide 6: Digital QR Passes & Partial Refund (Student 2)
    s6 = prs.slides.add_slide(blank)
    set_bg(s6, BG_LIGHT)
    add_header(s6, "05 · ACID Transactions & Live Platform (Student 2)", "Checkout, P2P Resale Swap, Seat Upgrade & Split-Bill")
    if (SHOTS_DIR / "03_my_tickets.png").exists():
        s6.shapes.add_picture(str(SHOTS_DIR / "03_my_tickets.png"), Inches(0.65), Inches(1.55), width=Inches(7.3))
    add_bullets(s6, 8.2, 1.65, 4.6, 5.2, [
        "TX-1 Checkout & TX-2 Partial Refund: SAVEPOINT rollback guarantees zero lost seats or wallet drift.",
        "P2P Resale (sp_resale_swap): Buyer pays, seller gets 95%, QR rotates atomically so old QR is void.",
        "1-Click Seat Upgrade (sp_seat_upgrade): Swap Balcony/Lower → VIP paying only the price difference.",
        "Group Split-Bill: Friends pay individual shares via live Bell invites; passes auto-issue when final share clears.",
    ], font_size=13.5)

    # Slide 7: 4 Views & 6 Triggers Live Proof (Student 1)
    s7 = prs.slides.add_slide(blank)
    set_bg(s7, BG_LIGHT)
    add_header(s7, "06 · Automated Database Engine (Student 1)", "8 Triggers & 4 Views Enforcing Real Business Rules")
    if (SHOTS_DIR / "06_triggers_proof.png").exists():
        s7.shapes.add_picture(str(SHOTS_DIR / "06_triggers_proof.png"), Inches(0.65), Inches(1.55), width=Inches(7.4))
    add_bullets(s7, 8.3, 1.65, 4.5, 5.2, [
        "trg_prevent_double_seat_booking & trg_prevent_promo_overuse: BEFORE INSERT abort on conflict.",
        "trg_resale_anti_scalper: BEFORE INSERT blocks fan resale listings >120% face value.",
        "trg_waitlist_notify_on_refund: AFTER UPDATE auto-notifies #1 FIFO waitlist user on refund.",
        "trg_ticket_refund_audit + 4 Views: auto-syncs order_status & writes audit_logs.",
    ], font_size=14)

    # Slide 8: 22 SQL Queries Lab (Student 1 & 2)
    s8 = prs.slides.add_slide(blank)
    set_bg(s8, BG_LIGHT)
    add_header(s8, "07 · SQL Query Mastery (Student 1 & 2)", "22 Distinct Queries (SQLite 3 + Oracle APEX Toggle)")
    if (SHOTS_DIR / "05_sql_lab.png").exists():
        s8.shapes.add_picture(str(SHOTS_DIR / "05_sql_lab.png"), Inches(0.65), Inches(1.55), width=Inches(7.5))
    add_bullets(s8, 8.4, 1.65, 4.4, 5.2, [
        "Q01–Q03: Filtering, sorting & calculated VIP UZS pricing.",
        "Q04–Q08: Aggregates, GROUP BY & HAVING sellout/rating filters.",
        "Q09–Q11: 4-to-7 table JOINs (VIP boarding manifest, organizer portfolio).",
        "Q12–Q15: Nested IN & correlated NOT EXISTS subqueries.",
        "Q16–Q19: UNION ALL, INTERSECT, EXCEPT/MINUS & Window RANK/SUM OVER.",
        "Q20–Q22: Sandboxed INSERT, UPDATE, DELETE DML proofs.",
    ], font_size=13.5)

    # Slide 9: Organizer Studio & 3-Tier RBAC (Student 2)
    s9 = prs.slides.add_slide(blank)
    set_bg(s9, BG_LIGHT)
    add_header(s9, "08 · Organizer Studio & RBAC (Student 2)", "Live Revenue Analytics, Event CRUD & Role Permissions")
    if (SHOTS_DIR / "04_organizer_studio.png").exists():
        s9.shapes.add_picture(str(SHOTS_DIR / "04_organizer_studio.png"), Inches(0.65), Inches(1.55), width=Inches(7.5))
    add_bullets(s9, 8.4, 1.65, 4.4, 5.2, [
        "CUSTOMER (customer): Storefront, seat map checkout, QR passes, transfer & self-refund; HTTP 403 on Studio.",
        "ORGANIZER (organizer): Live box-office KPIs (187M+ UZS), create/edit events, CSV manifest, gate QR verifier, bulk cancel.",
        "ADMIN (admin): Hard-delete (proves FK protection on booked events) + 1-click Reset Demo DB.",
    ], font_size=14)

    # Slide 10: Live Demo Roadmap & Q&A
    s10 = prs.slides.add_slide(blank)
    set_bg(s10, BG_DARK)
    add_header(s10, "09 · Live System Demonstration", "7-Step Defense Flow (Exactly Matching Course Rubric)", dark=True)
    add_bullets(s10, 0.8, 1.75, 11.6, 5.0, [
        "1. Database Structure → Open DB Inspector → 22-Table Schema & Crow's Foot ER Diagram.",
        "2. Live Concurrency & 3D Map → Open Event #1 in 2 browser tabs → pick seat in Tab 1 → watch it turn Held in Tab 2 via WebSocket + 05:00 timer!",
        "3. Queries & Views → Run Q09 (7-table JOIN), Q19 (RANK OVER), Custom SQL Console + Oracle APEX toggle + 4 Views.",
        "4. 8 Triggers Live Proof → Fire Double-Booking, Exhausted Promo VIP50, and Anti-Scalper 120% Cap in Triggers tab.",
        "5. ACID Flows → Checkout with Loyalty + Promo, Split-Bill Pay Share (SPL-401 via Bell), 1-Click VIP Seat Upgrade, P2P Resale QR Rotation.",
        "6. Waitlist Trigger → Refund a pass & show #1 waitlist user auto-notified in notifications table.",
        "7. Access Control (RBAC) → Switch Customer → Organizer → Admin to prove live HTTP 403 & FK Delete Protection.",
    ], font_size=14.5, dark=True)

    pptx_path = DOCS_DIR / "STAGEPASS_Presentation.pptx"
    prs.save(str(pptx_path))
    print(f"Generated 10-slide PPTX: {pptx_path} ({pptx_path.stat().st_size}B)")


# ---------------------------------------------------------------------------
# 3. 2-Student Defense Playbook + LMS ZIP Bundle
# ---------------------------------------------------------------------------
def build_playbook_and_zip():
    playbook = """# STAGEPASS — 2 Kishilik Himoya Rejasi (TTPU Databases Defense Playbook)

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
        (DOCS_DIR / "er_diagram.png", LMS_DIR / "03_STAGEPASS_ER_Diagram.png"),
        (DOCS_DIR / "er_diagram.svg", LMS_DIR / "03_STAGEPASS_ER_Diagram.svg"),
        (ROOT / "database" / "schema.sql", LMS_DIR / "04_schema_sqlite.sql"),
        (ROOT / "database" / "seed.sql", LMS_DIR / "05_seed_full_sqlite.sql"),
        (ROOT / "database" / "oracle_apex_full.sql", LMS_DIR / "06_oracle_apex_full.sql"),
        (pb_path, LMS_DIR / "07_Defense_Playbook_2_Students.md"),
        (ROOT / "STAGEPASS_DEMO_CHEATSHEET.txt", LMS_DIR / "08_STAGEPASS_DEMO_CHEATSHEET.txt"),
        (DOCS_DIR / "TTPU_30_Hard_DB_QA.md", LMS_DIR / "09_TTPU_30_Hard_DB_QA.md"),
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
    print(f"Created LMS ZIP: {zip_path} ({zip_path.stat().st_size}B)")


if __name__ == "__main__":
    generate_er_and_pdf()
    build_pptx()
    build_playbook_and_zip()
