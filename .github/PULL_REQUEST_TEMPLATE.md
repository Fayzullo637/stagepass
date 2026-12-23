## Summary
- Describe what changed and why.

## Checklist
- [ ] Backend follows Clean Layered Architecture (`core/`, `schemas/`, `services/`, `routers/`)
- [ ] Any SQLite schema/trigger changes are mirrored in `database/oracle_apex_full.sql`
- [ ] No secrets or hardcoded credentials added to `frontend/`
- [ ] `pytest tests/test_api.py -v` passes cleanly
- [ ] `cd frontend && npx tsc --noEmit && npm run build` passes cleanly
