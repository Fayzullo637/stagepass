# Contributing to STAGEPASS

Thank you for your interest in improving **STAGEPASS**! This guide covers local setup, code organization, database parity rules, and pull request checks.

## Local Development Setup

### Prerequisites
- Python 3.11+
- Node.js 20+

### 1. Backend & Database
```bash
pip install -r requirements.txt
python database/seed_data.py
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Open Swagger API docs at `http://localhost:8000/docs`.

### 2. Frontend
```bash
cd frontend
npm install
npm run dev       # Vite dev server (proxies /api & /ws to :8000)
# or build production bundle served directly by FastAPI:
npm run build
```

## Architectural Rules
1. **Keep `backend/main.py` thin:** Add new routes in `backend/routers/`, request/response models in `backend/schemas/`, and multi-step ACID transactions in `backend/services/`.
2. **Always parameterize SQL:** Never interpolate user input into SQL strings. Keep `PRAGMA foreign_keys = ON` intact via `get_db()`.
3. **Maintain SQLite ↔ Oracle APEX parity:** Any table, view, or trigger added to `database/schema.sql` must also be mirrored in `database/oracle_apex_full.sql`.
4. **Never leak secrets or demo credentials into `frontend/`:** All staff and admin flows must authenticate through `/api/auth/login` with strict backend RBAC checks.

## Verification Checklist Before Opening a PR
```bash
# 1. Automated backend, RBAC, Trigger & ACID test suite
pytest tests/test_api.py -v

# 2. Frontend TypeScript & production build check
cd frontend && npx tsc --noEmit && npm run build
```
Both checks run automatically via GitHub Actions (`.github/workflows/ci.yml`).
