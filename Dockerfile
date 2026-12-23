# ============================================================================
# STAGEPASS — Production Multi-Stage Dockerfile (Render.com / Docker Ready)
# Stage 1: Build React + TypeScript + Vite SPA
# Stage 2: Run Python FastAPI + SQLite3 + WebSocket Server
# ============================================================================

FROM node:22-alpine AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STAGEPASS_APP_ENV=production \
    STAGEPASS_REGISTER_BALANCE=0

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ ./backend/
COPY database/schema.sql database/queries.py database/seed_data.py database/oracle_apex_full.sql ./database/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Pre-build clean 1-year production database inside image if persistent disk isn't mounted
RUN python database/seed_data.py

EXPOSE 8000

# Respect Render's dynamic $PORT environment variable (defaults to 8000 locally)
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
