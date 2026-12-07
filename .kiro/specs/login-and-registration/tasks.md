# Implementation Plan: Login and Registration

## Overview

Implementation order: scaffold and Compose first so every later step runs inside the containers, then database and backend authentication, backend cases, frontend authentication, frontend cases, and finally documentation and the end-to-end run-through. Backend is Python (FastAPI, SQLAlchemy, Alembic, pytest, Hypothesis). Frontend is TypeScript (React, Vite, TanStack Router and Query, Tailwind, Vitest, fast-check). All commands are non-interactive and run with `docker compose exec -T`. Add new code only under `/backend` and `/frontend`, and keep the existing `db` service, `.devcontainer/`, `scripts/` and `.env.example` content.

## Tasks

- [x] 1. Scaffold the services and the Compose environment
  - [x] 1.1 Create the backend skeleton under `/backend`
    - Add `Dockerfile` (python:3.12-slim), `requirements.txt` and `requirements-dev.txt` (fastapi, uvicorn, sqlalchemy, psycopg, alembic, pydantic, pydantic-settings, email-validator, argon2-cffi, pytest, httpx, hypothesis)
    - Add `app/config.py` with pydantic-settings that fails at start and names every missing required variable
    - Add `app/db.py`, `app/main.py` with `GET /api/health` (checks the database) and CORS limited to `FRONTEND_ORIGIN`
    - Add `entrypoint.sh` that runs `alembic upgrade head` and then `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`; initialise Alembic with `env.py` reading the settings
    - _Requirements: 15.3, 15.4, 15.5, 15.12, 15.15, 3.8_
  - [x] 1.2 Create the frontend skeleton under `/frontend`
    - Add `Dockerfile` (node:22-alpine), `package.json` with React, TypeScript, Vite, TanStack Router, TanStack Query, Tailwind CSS, React Hook Form, Zod, Vitest, React Testing Library, user-event, MSW, fast-check
    - Add `vite.config.ts` with `host: '0.0.0.0'`, `port: 5173`, `strictPort`, `allowedHosts: ['.app.github.dev']` and the `/api` proxy to `VITE_PROXY_TARGET` (default `http://backend:8000`)
    - Add Tailwind config, `index.html`, `src/main.tsx` and a Vitest setup file (jsdom)
    - _Requirements: 15.6, 15.9, 15.10, 15.16_
  - [x] 1.3 Extend `docker-compose.yml`, `.env.example`, `.devcontainer/devcontainer.json` and `.gitignore`
    - Add `backend` (build, `env_file`, `depends_on` db healthy, source mount, `expose` 8000 only, healthcheck on `/api/health`) and `frontend` (build, `depends_on` backend healthy, source mount, `node_modules` volume, port `5173:5173`, healthcheck); leave `db` unchanged
    - Add to `.env.example` with comments and fictional values: `POSTGRES_HOST`, `SESSION_SECRET`, `FRONTEND_ORIGIN`, `SESSION_IDLE_MINUTES`, `COOKIE_SECURE`, `APP_TIMEZONE`, the four `SEED_*_PASSWORD` values, `VITE_PROXY_TARGET`
    - Change `forwardPorts` to `[5173]` and remove the `8000` entry from `portsAttributes` in the same change
    - Confirm `.env` is ignored and add `node_modules/`, `__pycache__/`, `.pytest_cache/` if missing
    - _Requirements: 15.1, 15.2, 15.7, 15.8, 15.11, 15.12, 15.13, 15.14, 15.17_
  - [x] 1.4 Verify the stack starts
    - Copy `.env.example` to `.env` if absent, run `docker compose up -d --build`, and confirm `docker compose ps` shows `db`, `backend` and `frontend` healthy
    - Check that `http://localhost:5173/api/health` returns 200 through the proxy, that port 8000 is not published, and that a request with `Host: test-5173.app.github.dev` to port 5173 is accepted
    - _Requirements: 15.2, 15.7, 15.8, 15.9, 15.10_

- [x] 2. Database models, migration and test infrastructure
  - [x] 2.1 Add SQLAlchemy models and the first Alembic migration
    - Implement `users`, `sessions`, `cases`, `declared_heirs` and `case_sequences` with the constraints and indexes from the design (`CHECK` on role and status, unique `lower(email)`, unique `reference_number`, submitted-case check)
    - Write `alembic/versions/0001_initial.py` and confirm it upgrades an empty database
    - _Requirements: 10.2, 11.1, 11.3, 15.4_
  - [x] 2.2 Add backend test infrastructure
    - In `tests/conftest.py`: create `${POSTGRES_DB}_test`, run Alembic migrations to head once per session, truncate tables between tests, provide `TestClient`, a `FakeClock` overriding the `Clock` dependency, user factories and a log-capture fixture
    - Add `pytest.ini` (Hypothesis `max_examples=100`, `deadline=None` profile)
    - _Requirements: 17.1, 17.5_

- [x] 3. Authentication backend
  - [x] 3.1 Implement security helpers and logging utilities
    - `security.py`: argon2id hashing and verify, dummy hash, `secrets.token_urlsafe(32)` token, HMAC-SHA256 token hash with `SESSION_SECRET`
    - `logging_utils.py`: `mask_ic` and a log filter that redacts IC patterns and the fields `password`, `password_hash` and `token`; never log request bodies
    - _Requirements: 1.12, 3.9, 3.10, 12.9, 16.1, 16.2, 16.3_
  - [x] 3.2 Implement the auth service
    - `login(email, password, now)` as designed: email normalisation, `FOR UPDATE` row lock, dummy verify for unknown emails, 5-failure lock for 15 minutes, expired-lock clearing, counter reset on success
    - Session creation, idle-expiry validation with `last_seen_at` touched at most once per 60 seconds, and revocation on logout
    - Commit counter changes before returning the generic 401
    - _Requirements: 1.7, 1.8, 1.9, 1.10, 2.1, 2.2, 2.3, 2.4, 2.5, 2.7, 2.8, 2.9, 3.6, 3.7_
  - [x] 3.3 Implement the auth router, dependencies and error handling
    - `POST /api/auth/login`, `POST /api/auth/logout` (204, idempotent), `GET /api/auth/me`; cookie with `HttpOnly`, `SameSite=Lax`, `Secure` from `COOKIE_SECURE`
    - `deps.py` with `current_user` (401) and `require_role` (403)
    - Custom `RequestValidationError` handler that returns `{detail, errors:[{field, message}]}`, a 423 body with `locked_until`, and a generic 500 handler that logs only the exception type and a request id
    - Reject unknown request fields (`extra="forbid"`); `EmailStr` for email
    - _Requirements: 1.5, 1.6, 1.7, 1.8, 1.9, 2.3, 2.5, 3.1, 3.4, 3.5, 3.7, 3.8, 14.7, 16.3_
  - [x] 3.4 Implement the seed script
    - `python -m app.seed` inserts four users (two applicants, one officer, one administrator, fictional names, `@example.com` emails) from `SEED_*_PASSWORD` variables, skips existing emails, prints emails and roles only
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6_
  - [x] 3.5 Write backend example tests for authentication
    - Login success for each role, response user fields, cookie attributes, 401 on unknown email and on wrong password (identical body), 422 on bad email and empty password
    - Lockout boundary: 5th wrong password returns 401 and sets the lock, 6th returns 423 with `locked_until`, correct password during the lock returns 423, login succeeds after the clock passes 15 minutes, success resets the count, unknown email never changes counters
    - Logout invalidates the session, `/auth/me` returns 401 without a session, CORS headers for the allowed origin and none for another origin, no sign-up route exists, settings loader names a missing variable, seed script creates the four users without printing passwords
    - _Requirements: 1.6, 1.7, 1.8, 1.9, 2.2, 2.3, 2.5, 2.7, 2.8, 2.9, 3.1, 3.4, 3.7, 3.8, 14.1, 14.2, 14.6, 14.7, 15.15, 17.1, 17.7_
  - [x] 3.6 Write property test for login indistinguishability
    - **Property 1: Login failures are indistinguishable**
    - **Validates: Requirements 1.8, 1.9, 1.10**
  - [x] 3.7 Write property test for lockout against a reference model
    - **Property 2: Lockout follows the reference model**
    - **Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.7, 2.8, 2.9, 17.7**
  - [x] 3.8 Write property test for session validity
    - **Property 3: Session validity follows idle time and logout**
    - **Validates: Requirements 3.5, 3.6, 3.7**
  - [x] 3.9 Write property test for password handling
    - **Property 4: Passwords are only stored as hashes and never logged**
    - **Validates: Requirements 1.12, 3.9, 3.10, 16.2, 16.3**
  - [x] 3.10 Write property test for seed idempotence
    - **Property 15: Seeding is idempotent**
    - **Validates: Requirements 14.5**

- [x] 4. Checkpoint: authentication backend
  - Run `docker compose exec -T backend pytest` and make sure all tests pass. Ask the user if questions arise.

- [x] 5. Case backend
  - [x] 5.1 Implement the case schemas
    - `schemas.py`: `CaseIn` with `submit` flag and a model validator applying draft rules (only `deceased_name` required, present values validated) or strict rules (all fields, 1 to 50 heirs); IC regex `^\d{6}-\d{2}-\d{4}$`; date of death not after today in `APP_TIMEZONE`; enums for state and relationship; name lengths 1 to 200; `extra="forbid"`
    - Response models `CaseOut`, `CaseSummary`, `QueueItem` with `status_label`; summaries carry no IC
    - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.8, 7.9, 7.10, 7.11, 8.4, 8.5, 12.9_
  - [x] 5.2 Implement the case service
    - `save` with ownership check (404), status check (409), heir replace-as-set, `created_by` taken from the session, `created_at` and `created_by` never updated
    - `next_reference(year)` using `INSERT ... ON CONFLICT DO NOTHING` then `UPDATE ... RETURNING` inside the submit transaction; format `EF-{year}-{n:04d}`; set `status`, `reference_number` and `submitted_at` together
    - _Requirements: 9.1, 9.2, 9.5, 9.6, 10.1, 10.2, 10.3, 10.4, 10.6, 10.7, 10.8, 11.1, 11.2, 11.3_
  - [x] 5.3 Implement the cases router
    - `POST /api/cases` (201), `PUT /api/cases/{id}`, `GET /api/cases` (newest first, own only), `GET /api/cases/{id}` (own only, 404 otherwise), `GET /api/work-queue` (Officer, submitted only, oldest submission first); role checks with `require_role`
    - Log only event names and ids, with IC masked
    - _Requirements: 9.3, 12.1, 12.4, 12.7, 12.8, 13.1, 13.4, 13.5, 13.7, 16.1_
  - [x] 5.4 Write backend example tests for cases
    - Case validation: invalid IC formats, date of death today versus tomorrow, missing state or relationship, zero heirs on submit, 50 versus 51 heirs, unknown fields, 422 error naming `heirs.N.name`, draft accepted with only a name
    - Ownership: applicant B gets 404 for applicant A's case and an empty list, officer and administrator get 403 on applicant endpoints, applicant gets 403 on `/work-queue`, officer sees the submitted case and no drafts
    - Submit flow: two heirs, reference number `EF-<year>-0001`, second submit `0002`, `PUT` on a submitted case returns 409, creator comes from the session even if the body names another user (rejected as unknown field)
    - Settings: `.env.example` lists every variable the settings class requires
    - _Requirements: 7.8, 7.9, 7.10, 7.11, 8.4, 8.5, 9.6, 10.1, 10.2, 10.6, 10.7, 11.2, 12.1, 12.7, 12.8, 13.1, 13.4, 13.5, 15.13, 17.1_
  - [x] 5.5 Write property test for submit validation
    - **Property 6: Submit validation matches the reference rules and leaves no trace on rejection**
    - **Validates: Requirements 7.8, 7.9, 7.11, 8.5**
  - [x] 5.6 Write property test for draft validation
    - **Property 7: Draft validation requires only the name and valid values**
    - **Validates: Requirements 7.10**
  - [x] 5.7 Write property test for the draft round trip
    - **Property 8: Saved drafts round trip**
    - **Validates: Requirements 9.1, 9.2, 9.4, 11.1**
  - [x] 5.8 Write property test for immutability of submitted cases
    - **Property 9: Submitted cases are immutable**
    - **Validates: Requirements 9.6, 10.7, 11.3**
  - [x] 5.9 Write property test for reference numbers
    - **Property 10: Reference numbers are well formed, unique and gapless**
    - **Validates: Requirements 10.1, 10.2, 10.4, 10.8**
  - [x] 5.10 Write property test for case ownership
    - **Property 11: Applicants see only their own cases, newest first**
    - **Validates: Requirements 12.1, 12.4, 12.7, 18.5**
  - [x] 5.11 Write property test for IC exposure
    - **Property 12: IC numbers are never exposed in lists or logs**
    - **Validates: Requirements 12.9, 16.1**
  - [x] 5.12 Write property test for the work queue
    - **Property 13: The work queue is the set of submitted cases, oldest first**
    - **Validates: Requirements 13.1, 13.4, 13.7**

- [x] 6. Checkpoint: case backend
  - Run `docker compose exec -T backend pytest` and make sure all tests pass. Ask the user if questions arise.

- [x] 7. Frontend authentication
  - [x] 7.1 Implement the API client, session state, route guard and router
    - `api/client.ts` fetch wrapper (`credentials: 'same-origin'`, JSON, `ApiError` with `errors`), `api/auth.ts`, `auth/session.ts` with `meQueryOptions` (returns `null` on 401), login and logout mutations
    - `auth/routeGuard.ts` with the pure `decideRoute(user, path)` and role homes; `router.tsx` with `beforeLoad` using `ensureQueryData`, a pending component that renders no protected content, and a global 401 handler that clears `me` and goes to `/login`
    - Keep no password, token or session id in `localStorage` or `sessionStorage`
    - _Requirements: 3.2, 3.3, 4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9, 4.10_
  - [x] 7.2 Implement the login page, header and admin placeholder
    - `LoginPage` with React Hook Form and Zod: field errors next to the fields, form-level generic 401 message, lock message with the retry time on 423, 422 `errors` mapped to fields, role redirect on success
    - `Header` showing the user's name and a "Log out" button; logout clears the whole query cache in `onSettled` and navigates to `/login` even if the request fails
    - `AdminPage` placeholder message
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.11, 2.6, 4.1, 4.2, 4.3, 4.11, 5.1, 5.2, 5.3, 5.4_
  - [x] 7.3 Write frontend tests for the login form and session behavior
    - Empty and malformed email and empty password show errors next to the fields and send no request; 401 shows the generic message; 423 shows the lock message; success redirects each role to its home; logout clears state and the Back button does not show protected content; no credentials in browser storage; the loading state renders no protected content
    - _Requirements: 1.2, 1.3, 1.4, 1.11, 2.6, 3.2, 4.1, 4.2, 4.3, 4.6, 5.2, 5.3, 5.4, 17.2_
  - [x] 7.4 Write property test for route decisions
    - **Property 5: Route decisions follow the access table**
    - **Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.7, 4.8, 4.9**

- [x] 8. Frontend cases
  - [x] 8.1 Add constants and the case schema
    - `cases/constants.ts` with the 16 states and 12 relationships from the design, and status labels
    - `cases/caseSchema.ts` with strict and draft Zod schemas mirroring the backend rules (date compared with the local date)
    - _Requirements: 6.4, 6.5, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 7.10, 8.4_
  - [x] 8.2 Implement the case form
    - Modal `CaseForm` with all fields, `useFieldArray` heir rows starting with one empty row, "Add heir", "Remove", "Save as draft" (`submit: false`) and "Submit" (`submit: true`), errors next to fields, 422 mapping to field paths, confirmation panel with reference number and status, pre-fill from `GET /cases/{id}` for drafts, removal of the last heir allowed when saving a draft
    - _Requirements: 6.2, 6.3, 6.6, 6.7, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 9.3, 9.4, 10.5_
  - [x] 8.3 Implement the My cases and Work queue pages
    - `MyCasesPage`: "Register a new case" button, table with reference number or "-", deceased name, status label, date, newest first, empty-state message, opens drafts in the form, invalidates the list query after save or submit
    - `WorkQueuePage`: read-only table with reference number, deceased name, applicant name, status label, submission date, empty-state message, no change controls
    - _Requirements: 6.1, 6.2, 9.3, 9.4, 12.2, 12.3, 12.4, 12.5, 12.6, 13.2, 13.3, 13.6_
  - [x] 8.4 Write frontend tests for the case form
    - Errors next to a bad IC number, a future date of death, a missing state, a missing relationship, an empty heir name, and the "at least one heir" error; add and remove heir rows; submit with two heirs shows the reference number and status; draft save closes the form; 422 errors map to fields; the states and relationships lists equal the design lists
    - _Requirements: 6.4, 6.5, 6.7, 7.1, 7.2, 7.3, 7.4, 7.5, 7.6, 7.7, 8.1, 8.2, 8.3, 9.3, 10.5, 17.2_
  - [x] 8.5 Write property test for heir row operations
    - **Property 14: Heir row add and remove behave as list operations**
    - **Validates: Requirements 8.1, 8.2**

- [x] 9. Documentation and end-to-end verification
  - [x] 9.1 Record commands in the steering file and README
    - Update `.kiro/steering/tech.md`: replace "No test suite exists yet" with `docker compose exec -T backend pytest` and `docker compose exec -T frontend npm run test -- --run`; add the seed command `docker compose exec -T backend python -m app.seed`; mark frontend and backend as present; change the Codespaces ports line to 5173 only; add the `FRONTEND_ORIGIN` note for Codespaces
    - Add a short section to `README.md` with the start, seed and test commands and the seeded emails (no passwords)
    - _Requirements: 15.11, 17.3, 17.4, 17.6_
  - [x] 9.2 Run the full stack and the acceptance scenarios
    - Run `docker compose up -d --build`, seed, run both test suites in the containers, then walk through the "Done when" list: each role logs in, lands on its page, survives a refresh and logs out; wrong password shows the generic error and the 6th attempt shows the lock; applicant registers a case with two heirs and sees it after a refresh; the second applicant does not see it; the officer sees it in the work queue; invalid IC and future date show errors next to the fields
    - _Requirements: 15.2, 15.7, 17.3, 17.4, 18.1, 18.2, 18.3, 18.4, 18.5, 18.6, 18.7_

- [ ] 10. Final checkpoint
  - Make sure both test suites pass inside the containers and `docker compose ps` shows all services healthy. Ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional property-based tests. The example tests in tasks 3.5, 5.4, 7.3 and 8.4 are required and cover the test areas named in the brief.
- Each property test carries the comment `Feature: login-and-registration, Property N: <title>` and runs at least 100 cases.
- Never commit `.env`. Use fictional names, emails and IC numbers in all code, tests and fixtures.

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1", "1.2"] },
    { "id": 1, "tasks": ["1.3", "2.1", "3.1", "7.1", "8.1"] },
    { "id": 2, "tasks": ["1.4", "2.2", "3.2", "5.1", "7.2", "8.2"] },
    { "id": 3, "tasks": ["3.3", "5.2", "7.3", "7.4", "8.3", "8.4", "8.5"] },
    { "id": 4, "tasks": ["3.4", "3.5", "3.6", "3.7", "3.8", "3.9", "5.3"] },
    { "id": 5, "tasks": ["3.10", "5.4", "5.5", "5.6", "5.7", "5.8", "5.9", "5.10", "5.11", "5.12"] },
    { "id": 6, "tasks": ["4", "6", "9.1"] },
    { "id": 7, "tasks": ["9.2"] },
    { "id": 8, "tasks": ["10"] }
  ]
}
```
