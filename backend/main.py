"""
STAGEPASS — Clean FastAPI Composition Root (Equivalent to ASP.NET Core Program.cs).

Architecture:
  backend/core/      -> Config (.env), SQLite3 connection factory, PBKDF2 + HMAC RBAC, WebSocket Hub
  backend/schemas/   -> Pydantic Request/Response DTOs
  backend/services/  -> Explicit ACID SAVEPOINT/ROLLBACK/COMMIT business transactions
  backend/routers/   -> Thin HTTP controllers grouped by bounded domain
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import urllib.request
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.config import FRONTEND_DIST, settings
from backend.core.database import init_db_pragmas
from backend.core.realtime import event_hub
from backend.routers import admin, auth, catalog, database_lab, marketplace, orders, studio
from database.seed_data import build_database

logger = logging.getLogger("stagepass.keepalive")

# Auto-bootstrap database on fresh deploy (e.g., Render / Docker container startup)
if not settings.DB_PATH.exists():
    build_database(settings.DB_PATH, export_sql=False)
init_db_pragmas()


async def _render_keepalive_loop(base_url: str, interval_sec: int = 540) -> None:
    """Send a lightweight external HTTPS GET to /ping every 9 minutes on Render."""
    ping_url = f"{base_url.rstrip('/')}/ping"

    def _do_ping() -> int:
        req = urllib.request.Request(ping_url, headers={"User-Agent": "stagepass-keepalive/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            return int(resp.status)

    while True:
        await asyncio.sleep(interval_sec)
        try:
            code = await asyncio.to_thread(_do_ping)
            logger.info("Keep-alive ping %s -> HTTP %s", ping_url, code)
        except Exception as exc:
            logger.warning("Keep-alive ping failed (%s): %s", ping_url, exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    keepalive_task = None
    render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if render_url and os.getenv("STAGEPASS_DISABLE_SELF_PING", "").lower() not in ("1", "true"):
        interval = max(180, int(os.getenv("STAGEPASS_KEEPALIVE_SECONDS", "540")))
        keepalive_task = asyncio.create_task(_render_keepalive_loop(render_url, interval))
    try:
        yield
    finally:
        if keepalive_task is not None:
            keepalive_task.cancel()
            try:
                await keepalive_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.APP_NAME,
    description="Tashkent Live Event Ticketing, Multi-Venue Interactive Seat-Map & Relational Database Platform",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register Modular Domain Routers
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(orders.router)
app.include_router(marketplace.router)
app.include_router(studio.router)
app.include_router(admin.router)
app.include_router(database_lab.router)


# Real-Time WebSocket Seat-Hold & Booking Room
@app.websocket("/ws/events/{event_id}")
async def ws_event_room(websocket: WebSocket, event_id: int):
    await event_hub.connect(event_id, websocket)
    try:
        await websocket.send_json(
            {"type": "connected", "event_id": event_id, "viewers": len(event_hub.rooms.get(event_id, set()))}
        )
        while True:
            await websocket.receive_text()
    except (WebSocketDisconnect, Exception):
        event_hub.disconnect(event_id, websocket)


# Static SPA Frontend Hosting (Built React Vite dist + Posters)
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    posters_dir = FRONTEND_DIST / "posters"
    if posters_dir.exists():
        app.mount("/posters", StaticFiles(directory=str(posters_dir)), name="posters")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
