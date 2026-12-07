# e-Faraid Inheritance Module (POC UC-01)

A training prototype for MAIS officers and applicants. An applicant registers an inheritance case and submits documents, AI extracts and checks the document fields, and an officer validates every case.

The repository holds a PostgreSQL 16 container, a backend (FastAPI, SQLAlchemy, Alembic) and a frontend (React, Vite, TanStack, Tailwind). All data is fictional. Never put real names, IC numbers or documents in this repo.

## Requirements
Docker with Compose v2. Nothing else is needed.

## Run
Linux, macOS, Codespaces:
```
cp .env.example .env
docker compose up -d
bash scripts/smoke-check.sh
```
Windows PowerShell:
```
Copy-Item .env.example .env
docker compose up -d
.\scripts\smoke-check.ps1
```
A successful check prints one `OK` line per check and ends with `PostgreSQL is healthy`. On failure it prints `FAIL` lines and exits with code 1.

If host port 5432 is already in use, change `POSTGRES_PORT` in `.env`. The database listens on 127.0.0.1 only.

Stop: `docker compose down`. Stop and delete the data: `docker compose down -v`.

## Start, seed and test
```
docker compose up -d
docker compose exec -T backend python -m app.seed
docker compose exec -T backend pytest
docker compose exec -T frontend npm run test -- --run
```
The app is at http://localhost:5173. Seeded accounts (passwords are set by the `SEED_*_PASSWORD` variables in `.env`):
- applicant1@example.com (applicant)
- applicant2@example.com (applicant)
- officer@example.com (officer)
- admin@example.com (administrator)

## Configuration
All settings come from environment variables, read from `.env` (git-ignored, and listed in `.kiroignore`). `.env.example` lists them with fictional values.

## Codespaces
`.devcontainer/devcontainer.json` is optional. It adds Docker-in-Docker, forwards port 5173 (frontend) only and opens it in the browser. It never forwards 5432 or 8000. In Codespaces, set `FRONTEND_ORIGIN` in `.env` to the forwarded 5173 URL. Nothing in the project depends on it.
