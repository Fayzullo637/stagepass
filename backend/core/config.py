"""
STAGEPASS Application Configuration (Equivalent to ASP.NET Core appsettings.json + IOptions).
All runtime secrets and paths can be overridden via environment variables for Render/Docker deployment.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"


class Settings:
    APP_NAME: str = "STAGEPASS API"
    APP_VERSION: str = "3.0.0"
    APP_ENV: str = os.getenv("STAGEPASS_APP_ENV", "production").lower()

    # HMAC signing secret (always set STAGEPASS_SECRET_KEY in production env vars!)
    SECRET_KEY: bytes = os.getenv(
        "STAGEPASS_SECRET_KEY",
        "stagepass-ttpu-se26-hmac-secret-change-in-prod",
    ).encode("utf-8")

    # Token lifetime in seconds (default 7 days)
    TOKEN_TTL_SECONDS: int = int(os.getenv("STAGEPASS_TOKEN_TTL_SECONDS", str(86400 * 7)))

    # Database file path (mount a persistent disk at /var/data/stagepass.db on Render if desired)
    DB_PATH: Path = Path(os.getenv("STAGEPASS_DB_PATH", str(ROOT_DIR / "database" / "stagepass.db")))

    # Starting wallet balance for newly self-registered CUSTOMER accounts (0 UZS in production)
    REGISTER_WELCOME_BALANCE: int = int(os.getenv("STAGEPASS_REGISTER_BALANCE", "0"))

    # Comma-separated CORS origins (default '*' for single-origin Render + LAN mobile access)
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv("STAGEPASS_CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ]


settings = Settings()
