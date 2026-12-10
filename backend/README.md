# Backend

## Local development
```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
Copy `.env.example` to `.env`. SQLite is the local default; configure a production database and secure cookies behind HTTPS before deployment.

## Current endpoints
- GET /api/health
- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/logout (requires X-CSRF-Token)
- GET /api/auth/me
- GET/POST /api/projects
- GET/POST /api/conversations
- GET/POST /api/conversations/{id}/messages

Register/login return a CSRF token. Cookie-authenticated writes require it in X-CSRF-Token. The session cookie is HttpOnly; only a hash of the session token is stored.

Alembic migrations, rate limiting, email verification, recovery, and operational monitoring are required before public launch.
