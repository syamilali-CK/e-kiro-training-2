---
inclusion: always
---

# Tech

## Stack
- Present: PostgreSQL 16 (`postgres:16-alpine`), backend (FastAPI, SQLAlchemy, Alembic) and frontend (React, Vite, TanStack, Tailwind), all as Docker Compose services (`db`, `backend`, `frontend`).
- Add new features only from specs. Why: the specs define behavior, so guessing creates rework.

## Run (Docker with Compose v2 is the only requirement)
PowerShell:
```
Copy-Item .env.example .env
docker compose up -d
.\scripts\smoke-check.ps1
```
Bash (Linux, macOS, Codespaces):
```
cp .env.example .env
docker compose up -d
bash scripts/smoke-check.sh
```
- Smoke check passes when it prints one `OK` per check and ends with `PostgreSQL is healthy`. On failure it prints `FAIL` lines and exits 1.
- Stop: `docker compose down`. Stop and delete data: `docker compose down -v`. Ask the user before `-v`, because it destroys the database.

## Tests
With the stack running (`docker compose up -d`):
```
docker compose exec -T backend pytest
docker compose exec -T frontend npm run test -- --run
```

## Seed
```
docker compose exec -T backend python -m app.seed
```
Creates the fictional seed users. Passwords come from `SEED_*_PASSWORD` variables in `.env`.

## Rules
- All config comes from environment variables in `.env`. Why: the compose file fails fast if `POSTGRES_USER`, `POSTGRES_PASSWORD` or `POSTGRES_DB` is unset.
- Never commit or read `.env`. It is git-ignored and in `.kiroignore`. Put new variables in `.env.example` with fictional values.
- The database binds to 127.0.0.1 only. Keep it that way. Why: it must not be reachable from the network.
- If port 5432 is taken, change `POSTGRES_PORT` in `.env`, not the compose file.
- Codespaces forwards port 5173 only (frontend). The backend is reached through the Vite proxy, and 5432 is never forwarded. `.devcontainer` is optional, so nothing may depend on it.
- In Codespaces, set `FRONTEND_ORIGIN` in `.env` to the forwarded 5173 URL (`https://<codespace-name>-5173.app.github.dev`). Why: the backend only accepts requests from that origin.
