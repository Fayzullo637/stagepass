"""
Database Inspector & Defense Lab Controller (STRICTLY ADMIN-ONLY).
Every endpoint requires an authenticated ADMIN token — completely hidden & locked from guests, customers, and organizers.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.core.config import settings
from backend.core.database import get_db, rows_to_dicts
from backend.core.security import require_roles
from backend.schemas.admin import AcidSimRequest, CustomSqlRequest, TriggerTestRequest
from backend.services.database_lab_service import (
    ALLOWED_SCHEMA_TABLES,
    FORBIDDEN_SQL_TOKENS,
    SCHEMA_TABLES,
    VIEWS_META,
    analyze_sql_plan,
    run_acid_simulation,
    run_trigger_sandbox,
)
from database.queries import QUERIES
from database.seed_data import build_database

router = APIRouter(
    prefix="/api/db",
    tags=["Database Inspector (ADMIN)"],
    dependencies=[Depends(require_roles("ADMIN"))],
)


@router.get("/schema")
def get_db_schema():
    result = []
    with get_db() as conn:
        for t in SCHEMA_TABLES:
            cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
            fks = conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()
            cnt = conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            result.append({
                "table": t,
                "row_count": cnt,
                "columns": [
                    {"name": c["name"], "type": c["type"], "notnull": bool(c["notnull"]), "pk": bool(c["pk"])}
                    for c in cols
                ],
                "foreign_keys": [
                    {"column": fk["from"], "ref_table": fk["table"], "ref_column": fk["to"], "on_delete": fk["on_delete"]}
                    for fk in fks
                ],
            })
    return {"tables": result, "total_tables": len(result)}


@router.get("/tables/{table_name}/preview")
def preview_schema_table(table_name: str, limit: int = Query(default=12, ge=1, le=50)):
    if table_name not in ALLOWED_SCHEMA_TABLES:
        raise HTTPException(status_code=404, detail=f"Unknown table '{table_name}'")
    with get_db() as conn:
        if table_name == "users":
            cur = conn.execute(
                "SELECT user_id, username, full_name, email, phone, role, wallet_balance, is_active, created_at FROM users ORDER BY user_id ASC LIMIT ?",
                (limit,),
            )
        else:
            cur = conn.execute(f"SELECT * FROM {table_name} LIMIT ?", (limit,))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        total = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()[0]
    return {"table": table_name, "total_rows": total, "columns": cols, "rows": rows}


@router.get("/queries")
def list_queries():
    return {"total": len(QUERIES), "queries": QUERIES}


@router.post("/queries/{query_id}/run")
def run_named_query(query_id: str):
    q = next((item for item in QUERIES if item["id"].upper() == query_id.upper()), None)
    if not q:
        raise HTTPException(status_code=404, detail=f"Query {query_id} not found")

    t0 = time.perf_counter()
    with get_db(isolation_level=None) as conn:
        if q["is_dml"]:
            conn.execute("BEGIN")
            cur = conn.execute(q["sqlite_sql"])
            affected = cur.rowcount
            vcur = conn.execute(q["verify_sql"])
            cols = [d[0] for d in vcur.description]
            rows = [dict(zip(cols, r)) for r in vcur.fetchall()]
            conn.execute("ROLLBACK")
            elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
            return {
                "query": q,
                "sandboxed_dml": True,
                "affected_rows": affected,
                "columns": cols,
                "rows": rows,
                "row_count": len(rows),
                "elapsed_ms": elapsed_ms,
                "note": "Executed live inside BEGIN ... ROLLBACK sandbox so DML effect is proven without mutating live data.",
            }
        cur = conn.execute(q["sqlite_sql"])
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "query": q,
            "sandboxed_dml": False,
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "elapsed_ms": elapsed_ms,
        }


@router.post("/queries/{query_id}/explain")
def explain_named_query(query_id: str):
    q = next((item for item in QUERIES if item["id"].upper() == query_id.upper()), None)
    if not q:
        raise HTTPException(status_code=404, detail=f"Query {query_id} not found")
    target_sql = q["verify_sql"] if q["is_dml"] else q["sqlite_sql"]
    analysis = analyze_sql_plan(target_sql)
    return {"query_id": q["id"], "title": q["title"], "explained_sql": target_sql, "is_dml": q["is_dml"], **analysis}


@router.get("/views")
def list_views():
    with get_db() as conn:
        out = []
        for vm in VIEWS_META:
            sql_def = conn.execute(
                "SELECT sql FROM sqlite_master WHERE type = 'view' AND name = ?",
                (vm["name"],),
            ).fetchone()
            cnt = conn.execute(f"SELECT COUNT(*) FROM {vm['name']}").fetchone()[0]
            out.append({**vm, "row_count": cnt, "sql": sql_def["sql"] if sql_def else ""})
    return {"views": out}


@router.get("/views/{view_name}")
def query_view(view_name: str, limit: int = Query(default=25, ge=1, le=200)):
    allowed = {v["name"] for v in VIEWS_META}
    if view_name not in allowed:
        raise HTTPException(status_code=404, detail="Unknown view")
    with get_db() as conn:
        cur = conn.execute(f"SELECT * FROM {view_name} LIMIT ?", (limit,))
        cols = [d[0] for d in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    return {"view_name": view_name, "columns": cols, "rows": rows, "row_count": len(rows)}


@router.get("/triggers")
def list_triggers():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT name, tbl_name AS table_name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name"
        ).fetchall()
    return {"triggers": rows_to_dicts(rows)}


@router.post("/triggers/test")
def test_trigger_live(body: TriggerTestRequest):
    return run_trigger_sandbox(body.scenario)


@router.post("/transactions/simulate")
def simulate_acid_transaction(body: AcidSimRequest):
    return run_acid_simulation(body.scenario)


@router.post("/custom-sql")
def run_custom_readonly_sql(body: CustomSqlRequest):
    raw = body.sql.strip().rstrip(";").strip()
    upper = raw.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH") or upper.startswith("EXPLAIN")):
        raise HTTPException(status_code=400, detail="Read-Only Console: Only SELECT, WITH, or EXPLAIN queries are permitted.")
    if any(tok in upper for tok in FORBIDDEN_SQL_TOKENS) or ";" in raw:
        raise HTTPException(status_code=400, detail="Read-Only Console: Multi-statement or write keywords are blocked.")

    t0 = time.perf_counter()
    ro_uri = f"file:{settings.DB_PATH.as_posix()}?mode=ro"
    conn = sqlite3.connect(ro_uri, uri=True, timeout=5)
    try:
        cur = conn.execute(raw)
        cols = [d[0] for d in cur.description] if cur.description else []
        all_rows = cur.fetchmany(101)
        truncated = len(all_rows) > 100
        rows = [dict(zip(cols, r)) for r in all_rows[:100]]
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        return {
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "elapsed_ms": elapsed_ms,
        }
    except sqlite3.Error as exc:
        raise HTTPException(status_code=400, detail=f"SQLite Error: {exc}")
    finally:
        conn.close()


@router.post("/custom-sql/explain")
def explain_custom_sql(body: CustomSqlRequest):
    raw = body.sql.strip().rstrip(";").strip()
    upper = raw.upper()
    if not (upper.startswith("SELECT") or upper.startswith("WITH")):
        raise HTTPException(status_code=400, detail="Only SELECT or WITH statements can be analyzed.")
    if any(tok in upper for tok in FORBIDDEN_SQL_TOKENS) or ";" in raw:
        raise HTTPException(status_code=400, detail="Write or multi-statement SQL is blocked.")
    return analyze_sql_plan(raw)


@router.get("/audit-logs")
def get_audit_logs(limit: int = Query(default=30, ge=1, le=200)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT a.log_id, a.table_name, a.record_id, a.action_type, a.summary, a.logged_at,
                      COALESCE(u.username, 'system') AS actor
               FROM audit_logs a
               LEFT JOIN users u ON u.user_id = a.actor_user_id
               ORDER BY a.log_id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return {"logs": rows_to_dicts(rows)}


@router.post("/reset")
def reset_database():
    build_database(settings.DB_PATH, export_sql=False)
    return {"status": "reset_complete", "message": "STAGEPASS database restored to initial 1-year baseline seed."}
