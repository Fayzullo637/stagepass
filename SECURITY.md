# Security Policy

## Security Controls Built Into STAGEPASS

- **Password Storage:** Per-user salted `PBKDF2-HMAC-SHA256` (`120,000` runtime iterations) with constant-time digest comparison.
- **Role-Based Access Control (RBAC):** Strict backend enforcement across `CUSTOMER`, `ORGANIZER`, and `ADMIN` roles; `/api/admin/*` and `/api/db/*` require an active `ADMIN` token.
- **Immediate Session Revocation:** Suspending a user (`users.is_active = 0`) immediately invalidates existing Bearer tokens on the next request.
- **OS-Enforced Read-Only SQL Console:** Admin custom SQL queries execute against a dedicated SQLite read-only URI (`?mode=ro`) with write-keyword rejection.
- **Zero Client-Side Secrets:** No demo passwords, admin shortcuts, or signing keys are embedded in the frontend bundle.

## Reporting a Vulnerability

If you discover a security issue, please open a private security advisory on GitHub or contact the maintainer directly rather than posting exploit details in public issues.
