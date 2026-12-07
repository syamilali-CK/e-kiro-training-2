# Design Document

## Overview

This design delivers login, role-based routing, and case registration for e-Faraid UC-01, plus the Docker Compose development environment that runs it. It adds two new top-level folders, `/backend` (FastAPI) and `/frontend` (React + Vite), and extends the existing `docker-compose.yml`, `.env.example` and `.devcontainer/devcontainer.json`. Nothing else in the repository changes, apart from recording the test commands in `.kiro/steering/tech.md`.

### Key decisions

| Decision | Choice | Why |
|---|---|---|
| Session mechanism | Server-side session. The browser holds a random opaque token in an HTTP-only cookie. The database stores only an HMAC-SHA256 hash of the token. | Logout and lockout take effect immediately because the server can delete the session. JavaScript cannot read the token, so an XSS bug cannot steal it. A JWT in `localStorage` would be readable by scripts, and a stateless JWT cannot be revoked on logout without extra storage. The cost is one indexed lookup per request, which is fine for a POC. |
| Cookie attributes | `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` from `COOKIE_SECURE` | `SameSite=Lax` blocks the cookie on cross-site POSTs, which covers CSRF for the state-changing endpoints (all are `POST` or `PUT`). `Secure` is configurable because local HTTP development cannot set it. |
| CSRF defence | `SameSite=Lax`, JSON-only bodies, CORS limited to `FRONTEND_ORIGIN` | A cross-site form cannot send JSON, and a cross-site script cannot pass the CORS preflight. No token plumbing is needed. |
| Password hashing | `argon2-cffi` (`PasswordHasher`, argon2id defaults) | Current OWASP-recommended algorithm. |
| Lockout state | Columns on `users` (`failed_attempts`, `locked_until`), updated under a row lock (`SELECT ... FOR UPDATE`) | Parallel guesses cannot skip the counter. State survives restarts. |
| Reference numbers | `case_sequences(year, last_value)` row, incremented inside the submit transaction | A rolled-back submit rolls back the increment, so numbers have no gaps and no reuse. The row lock serialises concurrent submits. A PostgreSQL `SEQUENCE` would skip values on rollback and cannot restart per year. |
| Draft versus submit API | One body shape, one `submit` flag, one transaction | The form's "Save as draft" and "Submit" buttons then share one endpoint and one validator. |
| Validation | Pydantic models on the Backend (authoritative). Zod schemas on the Frontend (fast feedback) | Requirement 7 needs the same rules in both places. Constants (states, relationships) are duplicated in both code bases. A Backend test and a Frontend test each assert the full lists given in Data Models, so a change to one side fails a test. |
| API access from the browser | Relative `/api` paths through the Vite proxy | Only port 5173 is opened. The browser sees one origin, so the cookie is first-party. |
| Email domain for seed users | `example.com` | `email-validator`, used by Pydantic's `EmailStr`, rejects the `.test` TLD. |
| Time zone for "today" | `Asia/Kuala_Lumpur` (configurable with `APP_TIMEZONE`) | A date of death is a calendar date. Using the user's legal time zone avoids rejecting "today" near midnight UTC. |

### Out of scope

Self sign-up, password reset, social login, document upload, AI extraction, officer validation, faraid calculation, investigation reports, estate distribution, production deployment.

## Architecture

```mermaid
flowchart LR
    Browser -->|"HTTP :5173"| Vite["frontend (Vite dev server)"]
    Vite -->|"/api proxy"| API["backend (FastAPI + uvicorn --reload)"]
    API -->|"SQLAlchemy"| DB[("db (PostgreSQL 16)")]
    Alembic["Alembic migrations on start"] --> DB
    Seed["python -m app.seed"] --> DB
```

Compose services and their start order:

```mermaid
flowchart TD
    db["db: healthy via pg_isready"] --> backend["backend: alembic upgrade head, then uvicorn"]
    backend -->|"healthy via GET /api/health"| frontend["frontend: npm run dev"]
```

Login sequence:

```mermaid
sequenceDiagram
    participant U as Browser
    participant F as Frontend
    participant A as Auth_API
    participant D as PostgreSQL
    U->>F: Submit email and password
    F->>F: Zod validation
    F->>A: POST /api/auth/login
    A->>D: SELECT user FOR UPDATE
    alt unknown email or wrong password
        A->>D: update failed_attempts, locked_until
        A-->>F: 401 Invalid email or password
    else locked
        A-->>F: 423 locked_until
    else ok
        A->>D: reset counters, insert session (token hash)
        A-->>F: 200 user + Set-Cookie
        F->>F: navigate to role home
    end
```

### Repository layout

```
backend/
  Dockerfile
  entrypoint.sh              # waits nothing itself; runs alembic, then uvicorn
  pyproject.toml / requirements*.txt
  alembic.ini
  alembic/versions/0001_initial.py
  app/
    main.py                  # FastAPI app, CORS, error handlers, routers
    config.py                # pydantic-settings, fails fast naming missing vars
    db.py                    # engine, session dependency
    models.py                # SQLAlchemy models
    schemas.py               # Pydantic request/response models
    security.py              # hashing, token creation, HMAC
    deps.py                  # current_user, require_role
    routers/auth.py
    routers/cases.py
    services/auth_service.py # login, lockout, sessions
    services/case_service.py # create/update/submit, reference numbers
    logging_utils.py         # IC masking, log filter
    seed.py
  tests/
frontend/
  Dockerfile
  package.json, vite.config.ts, tsconfig.json, tailwind config
  index.html
  src/
    main.tsx, router.tsx
    api/client.ts            # fetch wrapper, ApiError
    api/auth.ts, api/cases.ts
    auth/session.ts          # meQueryOptions, useLogin, useLogout
    auth/routeGuard.ts       # pure decideRoute()
    components/Header.tsx
    pages/LoginPage.tsx, MyCasesPage.tsx, WorkQueuePage.tsx, AdminPage.tsx
    cases/CaseForm.tsx, caseSchema.ts, constants.ts
    test/
```

## Components and Interfaces

### Backend API

All paths are under `/api`. Bodies are JSON. Unknown fields in request bodies are rejected (`extra="forbid"`).

| Method and path | Role | Purpose | Success | Errors |
|---|---|---|---|---|
| `GET /health` | public | Healthcheck (also checks the database) | 200 | 503 |
| `POST /auth/login` | public | Log in | 200 `UserOut` + cookie | 401, 422, 423 |
| `POST /auth/logout` | any session | Invalidate session, clear cookie | 204 | none (idempotent, 204 even without a session) |
| `GET /auth/me` | any session | Current user | 200 `UserOut` | 401 |
| `POST /cases` | Applicant | Create a draft or a submitted case | 201 `CaseOut` | 401, 403, 422 |
| `PUT /cases/{id}` | Applicant, owner | Update a draft, or submit it | 200 `CaseOut` | 401, 403, 404, 409, 422 |
| `GET /cases` | Applicant | Own cases, newest first | 200 `CaseSummary[]` | 401, 403 |
| `GET /cases/{id}` | Applicant, owner | One own case (full detail, for editing drafts) | 200 `CaseOut` | 401, 403, 404 |
| `GET /work-queue` | Officer | Submitted cases, oldest submission first | 200 `QueueItem[]` | 401, 403 |

Rules:

- A missing, expired or unknown session returns 401 from the `current_user` dependency. A role mismatch returns 403 from `require_role(Role.X)`.
- A case that belongs to another applicant returns 404, never 403, so case ids do not leak.
- `PUT` on a case whose status is not `draft` returns 409 and does not touch the row.

#### Error format

```json
{ "detail": "Validation failed",
  "errors": [ { "field": "heirs.1.name", "message": "Name is required" } ] }
```

A custom `RequestValidationError` handler converts Pydantic errors into this shape. `field` is the dotted path without `body`. Heir rows use their zero-based index. A login lockout returns `{"detail": "Account locked", "locked_until": "<ISO 8601 UTC>"}` with status 423. A failed login returns `{"detail": "Invalid email or password"}` with status 401. Both are built by one function so the two 401 causes are byte-identical.

#### Auth service (`services/auth_service.py`)

`login(email, password, now)` runs in one transaction:

1. Normalise the email (trim, lower case). Load the user with `FOR UPDATE`.
2. If the user does not exist, verify the password against a precomputed dummy argon2 hash (equalises response time), change nothing, return the generic 401.
3. If `locked_until > now`, return 423 with `locked_until`. Do not verify the password.
4. If `locked_until <= now`, set `locked_until = NULL` and `failed_attempts = 0`.
5. Verify the password. On failure: `failed_attempts += 1`. If it reaches 5, set `locked_until = now + 15 minutes`. Commit, then return the generic 401. The 5th failure still returns 401; the 6th attempt returns 423.
6. On success: set `failed_attempts = 0`, create a session, commit, set the cookie.

`now` is a parameter supplied by a `Clock` dependency, so tests can move time without sleeping.

Session handling:

- Token: `secrets.token_urlsafe(32)`. Stored value: `HMAC-SHA256(SESSION_SECRET, token)` as hex in `sessions.token_hash`.
- A session is valid when it is not revoked and `last_seen_at >= now - SESSION_IDLE_MINUTES`. Each valid request updates `last_seen_at` if it is more than 60 seconds old.
- Logout sets `revoked_at` and sends a cookie with `Max-Age=0`.

#### Case service (`services/case_service.py`)

- `save(user, case_id | None, payload)` loads the case with `FOR UPDATE` when updating. It checks ownership (404), status (409), then applies the payload. When `payload.submit` is true it validates in strict mode, calls `next_reference(year)` and sets `status = submitted`, `reference_number`, `submitted_at`.
- `next_reference(year)`: `INSERT ... ON CONFLICT DO NOTHING` the year row, then `UPDATE case_sequences SET last_value = last_value + 1 WHERE year = :y RETURNING last_value`. Format `EF-{year}-{n:04d}`. The year comes from the submission time in `APP_TIMEZONE`. The `UPDATE` holds a row lock until the transaction ends, so concurrent submits queue up and rolled-back submits release the number.
- `creator` always comes from the session user. The request schema has no creator field and rejects unknown fields.

Two validation modes share one Pydantic model family:

- `CaseDraftIn`: every field optional except `deceased_name`. A value that is present must still be valid (IC format, date not in the future, enum membership, lengths). Heir rows may have missing `name` or `relationship`, but present values are validated.
- `CaseSubmitIn`: every field required, at least one heir, each heir row complete.

`CaseIn` is a single model with `submit: bool`. A `model_validator` applies the draft or strict rules based on the flag. Both modes enforce at most 50 heirs and the length limits.

#### Logging (`logging_utils.py`)

- `mask_ic("900101-14-5678") -> "******-**-5678"`.
- A logging filter redacts any string matching the IC pattern and any field named `password`, `password_hash` or `token`.
- Request bodies are never logged. Auth events log `event=login_failed|account_locked|login_ok` and `user_id` only.
- `CaseSummary` and `QueueItem` carry no IC. The requirement for list responses (12.9) is met by omitting the number from those lists. Only `CaseOut` (owner detail view, used to edit drafts) contains the full IC.

#### Seed script (`app/seed.py`)

Run with `docker compose exec backend python -m app.seed`. It reads `SEED_APPLICANT_PASSWORD`, `SEED_APPLICANT2_PASSWORD`, `SEED_OFFICER_PASSWORD`, `SEED_ADMIN_PASSWORD`, then inserts missing users by email. Existing users are left unchanged. Output lists emails and roles, never passwords.

| Name (fictional) | Email | Role |
|---|---|---|
| Siti Aminah binti Rahman | `applicant1@example.com` | Applicant |
| Ahmad Faizal bin Hassan | `applicant2@example.com` | Applicant |
| Nurul Huda binti Karim | `officer@example.com` | Officer |
| Lim Wei Jian | `admin@example.com` | Administrator |

### Frontend

#### Routing and session state

Routes are defined with TanStack Router in code (`router.tsx`). The router context holds the `QueryClient`.

| Route | Access |
|---|---|
| `/login` | public (redirects away when a session exists) |
| `/` | redirect only |
| `/my-cases` | Applicant |
| `/work-queue` | Officer |
| `/admin` | Administrator |

- `meQueryOptions` is `useQuery({ queryKey: ['me'], queryFn: getMe })`. `getMe` returns `null` on 401 instead of throwing. This query is the session state, so a refresh re-reads the cookie-backed session.
- Each route's `beforeLoad` calls `queryClient.ensureQueryData(meQueryOptions)` and passes `{ user, path }` to the pure function `decideRoute(user, path)`. It returns `{ allow }` or `{ redirect: path }`. The router performs the redirect. While the loader is pending, the router's `pendingComponent` shows "Loading…" and no protected component renders.
- `decideRoute` rules: no user and path not `/login` gives `/login`. User and path `/login` or `/` gives the role home. User and path owned by another role gives the role home. Otherwise allow.
- Role homes: Applicant `/my-cases`, Officer `/work-queue`, Administrator `/admin`.
- The API client turns any 401 on a non-login request into `queryClient.setQueryData(['me'], null)` and a navigation to `/login`.
- Logout calls `POST /api/auth/logout`. In `onSettled` (success or failure) it clears the `me` query, clears the rest of the query cache and navigates to `/login`. Because the cache is cleared and every route re-checks `me`, the Back button cannot show protected content.

#### Pages and components

- `LoginPage`: React Hook Form with a Zod resolver. Email must be a valid address and password must be non-empty. Field errors render below each input (`role="alert"`). A form-level error area shows the generic 401 message or the lockout message ("This account is locked. Try again after 14:32."). The server's 422 `errors` list is mapped to fields with `setError`.
- `Header`: shows `user.name` and a "Log out" button while `me` is set.
- `MyCasesPage`: a "Register a new case" button, a table (reference number or "-", deceased name, status label, date) and an empty-state message. Clicking a draft row opens the same form pre-filled from `GET /cases/{id}`.
- `CaseForm` (modal dialog): fields as in Requirement 6. Heir rows use `useFieldArray` with "Add heir" and "Remove". "Save as draft" posts with `submit: false`. "Submit" validates with the strict Zod schema first, posts with `submit: true`, then shows the reference number and status in a confirmation panel. On 422 the `errors` list is applied to the fields (`heirs.1.name` maps directly to the field-array path).
- `WorkQueuePage`: read-only table (reference number, deceased name, applicant name, status label, submission date) and an empty-state message.
- `AdminPage`: static placeholder text.
- Status labels: `draft` → "Draft", `submitted` → "Submitted - awaiting documents".

#### Zod schema (`caseSchema.ts`)

Mirrors the Backend strict rules: `deceased_name` 1-200 characters, `deceased_ic` matches `/^\d{6}-\d{2}-\d{4}$/`, `date_of_death` is a valid ISO date not after today (local date), `state` and relationships come from the constants, `heirs` has 1-50 rows each with a 1-200 character name and a relationship. Draft mode relaxes everything except `deceased_name`.

### Compose, Vite and environment

Compose additions (the `db` service is untouched):

```yaml
  backend:
    build: ./backend
    env_file: .env          # plus explicit environment: for POSTGRES_HOST, FRONTEND_ORIGIN
    depends_on:
      db: { condition: service_healthy }
    volumes:
      - ./backend:/app
    expose: ["8000"]        # internal only, no ports:
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request,sys; urllib.request.urlopen('http://localhost:8000/api/health', timeout=3)"]
      interval: 5s
      timeout: 4s
      retries: 20
      start_period: 15s
  frontend:
    build: ./frontend
    depends_on:
      backend: { condition: service_healthy }
    ports:
      - "5173:5173"
    volumes:
      - ./frontend:/app
      - frontend_node_modules:/app/node_modules
    environment:
      VITE_PROXY_TARGET: http://backend:8000
    healthcheck:
      test: ["CMD", "node", "-e", "fetch('http://localhost:5173/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"]
      interval: 5s
      timeout: 4s
      retries: 20
      start_period: 15s
volumes:
  frontend_node_modules:
```

- Backend `entrypoint.sh`: `alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`. Compose's `depends_on: service_healthy` covers "wait for db healthy".
- `config.py` uses `pydantic-settings`. A missing required variable raises an error that lists the variable names, then the process exits non-zero before uvicorn serves anything. Required: `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `SESSION_SECRET`, `FRONTEND_ORIGIN`. Defaults: `SESSION_IDLE_MINUTES=30`, `COOKIE_SECURE=false`, `APP_TIMEZONE=Asia/Kuala_Lumpur`.
- `vite.config.ts`:
  ```ts
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    allowedHosts: ['.app.github.dev'],
    proxy: { '/api': { target: process.env.VITE_PROXY_TARGET ?? 'http://backend:8000', changeOrigin: false } },
  }
  ```
  The leading dot in `allowedHosts` matches `app.github.dev` and every subdomain. `localhost` and IP hosts are always allowed by Vite.
- CORS: `CORSMiddleware(allow_origins=[FRONTEND_ORIGIN], allow_credentials=True, allow_methods=["GET","POST","PUT"], allow_headers=["Content-Type"])`. In Codespaces, set `FRONTEND_ORIGIN` in `.env` to the forwarded URL of port 5173.
- `.env.example` additions (fictional values, with comments): `POSTGRES_HOST=db`, `SESSION_SECRET=change-me-training-only-32-chars-min`, `FRONTEND_ORIGIN=http://localhost:5173`, `SESSION_IDLE_MINUTES=30`, `COOKIE_SECURE=false`, `APP_TIMEZONE=Asia/Kuala_Lumpur`, and the four `SEED_*_PASSWORD` values. The frontend receives no variables except `VITE_PROXY_TARGET`, which is a URL and not a secret. No `VITE_` variable carries a secret.
- `.devcontainer/devcontainer.json`: `forwardPorts` becomes `[5173]`, and the `8000` entry is removed from `portsAttributes`, because the backend port is no longer published. This keeps the file and `docker-compose.yml` in step as required. `tech.md` currently says Codespaces forwards 8000. Update that line in the same change.
- The existing `.gitignore` already excludes `.env`. The tasks verify this and add `node_modules/`, `__pycache__/` and `.pytest_cache/` if missing.

## Data Models

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o{ cases : creates
    cases ||--|{ declared_heirs : has
    users {
        uuid id PK
        text email UK "lower case"
        text name
        text role "applicant|officer|administrator"
        text password_hash
        int failed_attempts
        timestamptz locked_until "nullable"
        timestamptz created_at
    }
    sessions {
        uuid id PK
        uuid user_id FK
        text token_hash UK
        timestamptz created_at
        timestamptz last_seen_at
        timestamptz revoked_at "nullable"
    }
    cases {
        uuid id PK
        text reference_number UK "nullable until submit"
        text status "draft|submitted"
        text deceased_name
        text deceased_ic "nullable in draft"
        date date_of_death "nullable in draft"
        text state_of_residence "nullable in draft"
        text applicant_relationship "nullable in draft"
        uuid created_by FK
        timestamptz created_at
        timestamptz updated_at
        timestamptz submitted_at "nullable"
    }
    declared_heirs {
        uuid id PK
        uuid case_id FK
        int position
        text name "nullable in draft"
        text relationship "nullable in draft"
    }
    case_sequences {
        int year PK
        int last_value
    }
```

- Constraints: `CHECK (role IN (...))`, `CHECK (status IN ('draft','submitted'))`, `CHECK (status = 'draft' OR (reference_number IS NOT NULL AND submitted_at IS NOT NULL))`, unique index on `lower(email)`, index on `cases(created_by, created_at DESC)` and on `cases(status, submitted_at)`.
- `created_by` and `created_at` are set on insert and never updated. The service layer never assigns them on update. A database trigger is not added, to keep the POC simple.
- Heir rows are replaced as a set on every save (delete then insert with new `position` values). Position preserves the form order.
- `deceased_ic` is stored as entered, and lists never expose it. Only the owner's detail response includes it.
- Relationship values: `spouse, son, daughter, father, mother, brother, sister, grandfather, grandmother, grandson, granddaughter, other`. State values: Johor, Kedah, Kelantan, Melaka, Negeri Sembilan, Pahang, Perak, Perlis, Pulau Pinang, Sabah, Sarawak, Selangor, Terengganu, Kuala Lumpur, Labuan, Putrajaya.

### Response models

```text
UserOut      { id, name, email, role }
CaseOut      { id, reference_number|null, status, status_label, deceased_name, deceased_ic|null,
               date_of_death|null, state_of_residence|null, applicant_relationship|null,
               heirs: [{ name|null, relationship|null }], created_at, updated_at, submitted_at|null }
CaseSummary  { id, reference_number|null, deceased_name, status, status_label, created_at, submitted_at|null }
QueueItem    { id, reference_number, deceased_name, applicant_name, status, status_label, submitted_at }
```

The "date" shown on My cases is `submitted_at` for submitted cases and `created_at` for drafts.

## Error Handling

| Situation | Backend | Frontend |
|---|---|---|
| Invalid login input | 422 with `errors` | Field error next to the field |
| Unknown email or wrong password | 401 `Invalid email or password` | Form-level message |
| Locked account | 423 with `locked_until` | Lock message with the retry time |
| No or expired session | 401 | Clear `me`, go to `/login` |
| Wrong role | 403 | Route guard prevents the visit. If the API still returns 403, show "You do not have access" |
| Another user's case | 404 | "Case not found" |
| Editing a non-draft | 409 | "This case can no longer be edited" and refresh the list |
| Case validation failure | 422 with `errors` | Errors mapped to fields, form stays open and keeps its values |
| Database failure on save | 500 generic body, nothing partially stored (single transaction) | Form-level "Could not save. Try again." |
| Missing environment variable | Process exits with the variable name | Compose shows the backend as unhealthy |
| Network error | n/a | Form-level "Cannot reach the server" |

Unhandled exceptions return `{"detail": "Internal server error"}` with no stack trace or request body. The exception handler logs the exception type and a request id only.

## Testing Strategy

Tests run inside the containers. The exact commands go into `.kiro/steering/tech.md`:

```
docker compose exec -T backend pytest
docker compose exec -T frontend npm run test -- --run
```

**Backend** (pytest, pytest-asyncio not needed because the app uses sync SQLAlchemy, `httpx` via FastAPI `TestClient`, and Hypothesis for property tests):

- The test session creates a separate database `${POSTGRES_DB}_test` (the Compose Postgres user is a superuser), applies Alembic migrations to it once, and truncates all tables between tests. The development database is never touched.
- A `FakeClock` fixture replaces the `Clock` dependency to test lockout expiry and session idle expiry without sleeping.
- Hypothesis settings: `max_examples=100` minimum, `deadline=None`. Property tests use database-backed fixtures and therefore reset state inside each example.
- Example and edge tests cover: each seeded role's login, the 5th/6th attempt boundary, lock expiry, 403 role matrix, 409 on submitted cases, CORS headers for an allowed and a disallowed origin, cookie attributes, the `.env` loader naming a missing variable, and Alembic upgrade on an empty database.

**Frontend** (Vitest, React Testing Library, user-event, MSW for the API, `fast-check` for property tests):

- Login form: shows errors next to empty or malformed fields and sends no request, shows the generic message on 401, shows the lock message on 423, navigates by role on success.
- Case form: shows an error next to a bad IC number, a future date of death, a missing relationship and an empty heir name, adds and removes heir rows, submits two heirs, shows the reference number, maps 422 errors to fields.
- Route guard: example tests for loading, redirect and role mismatch, plus the property below.
- A constants test asserts the exact state and relationship lists from Data Models.

**Not property-tested** (chosen test type instead): UI rendering and layout (component tests), Compose, Vite proxy, healthchecks, Codespaces host allow-list and `.devcontainer` changes (a smoke script, `docker compose ps`, and a `curl` of `/api/health` through port 5173 with a `*.app.github.dev` Host header), environment files and `.gitignore` (static checks), the Header and Admin placeholder (component examples).

A short manual run-through of the "Done when" list closes the work (Requirement 18).

## Correctness Properties

A property is a statement that holds for every valid input in its domain. Each property below maps to exactly one property-based test. Criteria classified as examples, edge cases or integration checks in the prework are covered by the example tests, component tests and smoke checks listed in the Testing Strategy.

**Libraries and settings:** Backend uses Hypothesis. Frontend uses fast-check. Every property test runs at least 100 generated cases (`max_examples=100`, `numRuns: 100`). Each test carries a comment in the form `Feature: login-and-registration, Property N: <title>`.

### Property 1: Login failures are indistinguishable

*For any* email that is not registered and any password, and *for any* registered email with a wrong password, the login response has the same status code, the same body and the same set of headers except the date, and equals status 401 with "Invalid email or password".

**Validates: Requirements 1.8, 1.9, 1.10**

### Property 2: Lockout follows the reference model

*For any* sequence of login attempts (each with the correct or a wrong password, for a registered or unregistered email) separated by any time gaps, the Auth_API outcome of each attempt equals the outcome of a reference model. In the model, the 5th consecutive wrong password sets a lock lasting 15 minutes, every attempt during the lock returns 423 with no session even with the correct password, a successful login resets the count to 0, an expired lock clears before the password check, and attempts on unregistered emails change nothing.

**Validates: Requirements 2.1, 2.2, 2.3, 2.4, 2.7, 2.8, 2.9, 17.7**

### Property 3: Session validity follows idle time and logout

*For any* idle gap after the last request, a session cookie is accepted if and only if the gap does not exceed `SESSION_IDLE_MINUTES` and the session was not logged out. A request with no cookie or an unknown cookie always returns 401.

**Validates: Requirements 3.5, 3.6, 3.7**

### Property 4: Passwords are only stored as hashes and never logged

*For any* password string, the stored value differs from the password, verifies against it with the hasher, and does not verify against any different password. After any login attempt with that password (success, wrong, or locked), no captured log line and no response body contains the password, the stored hash or the session token.

**Validates: Requirements 1.12, 3.9, 3.10, 16.2, 16.3**

### Property 5: Route decisions follow the access table

*For any* combination of session state (none, Applicant, Officer, Administrator) and path (`/`, `/login`, `/my-cases`, `/work-queue`, `/admin`, or any other string), `decideRoute` returns the destination from the table: no session sends every non-`/login` path to `/login`; a session sends `/`, `/login` and paths of other roles to the home of its Role; its own role paths are allowed.

**Validates: Requirements 4.1, 4.2, 4.3, 4.4, 4.5, 4.7, 4.8, 4.9**

### Property 6: Submit validation matches the reference rules and leaves no trace on rejection

*For any* generated submit payload with independently varied fields (name length, IC string, date of death, state, relationships, heir count from 0 to 51, heir fields, extra unknown fields), the Case_API accepts it if and only if a reference validator accepts it. When it rejects, the status is 422, the `errors` list names every invalid field (with the heir row index), and the number of cases and heirs in the database is unchanged.

**Validates: Requirements 7.8, 7.9, 7.11, 8.5**

### Property 7: Draft validation requires only the name and valid values

*For any* generated draft payload, the Case_API accepts it if and only if `deceased_name` is present and valid and every other field that is present is valid. Missing optional fields and incomplete heir rows never cause a rejection.

**Validates: Requirements 7.10**

### Property 8: Saved drafts round trip

*For any* valid draft payload sent by an Applicant, `GET /cases/{id}` returns the same field values and the same heir rows in the same order, with status `draft`, no reference number, `created_by` equal to the session user, and a creation time within the request window.

**Validates: Requirements 9.1, 9.2, 9.4, 11.1**

### Property 9: Submitted cases are immutable

*For any* submitted case and any update payload, `PUT /cases/{id}` returns 409 and every stored column of the case and its heirs, including `created_by` and `created_at`, is identical before and after.

**Validates: Requirements 9.6, 10.7, 11.3**

### Property 10: Reference numbers are well formed, unique and gapless

*For any* set of valid submissions by any applicants, including submissions made concurrently and submissions that fail midway, the reference numbers match `EF-YYYY-NNNN`, are all distinct, and for each year they form the sequence 1..n with no gap and no reuse. Every submitted case has status "submitted" and a submission time.

**Validates: Requirements 10.1, 10.2, 10.4, 10.8**

### Property 11: Applicants see only their own cases, newest first

*For any* set of cases created by several applicants, `GET /cases` for one applicant returns exactly that applicant's cases ordered newest first, and `GET /cases/{id}` for a case of another applicant returns 404.

**Validates: Requirements 12.1, 12.4, 12.7, 18.5**

### Property 12: IC numbers are never exposed in lists or logs

*For any* valid IC number stored in a case, the list responses (`/cases`, `/work-queue`) do not contain the full IC number, and no log line written during create, update, list or submit contains it. `mask_ic` keeps only the last four digits.

**Validates: Requirements 12.9, 16.1**

### Property 13: The work queue is the set of submitted cases, oldest first

*For any* mix of draft and submitted cases from any applicants, `GET /work-queue` for an Officer returns exactly the submitted cases, none of the drafts, ordered by submission time with the oldest first.

**Validates: Requirements 13.1, 13.4, 13.7**

### Property 14: Heir row add and remove behave as list operations

*For any* list of heir rows and any valid index, adding a row yields the old rows plus one empty row at the end, and removing the row at the index yields the old rows without that row, in the original order with their values unchanged.

**Validates: Requirements 8.1, 8.2**

### Property 15: Seeding is idempotent

*For any* number of repeated seed runs (1 to 5), the `users` table contains the same four users with the same ids, password hashes and fields as after the first run.

**Validates: Requirements 14.5**

## Requirements Coverage

| Requirements | Covered by |
|---|---|
| 1, 2, 3 | Auth_API and auth service, Login_Page, Properties 1-4 |
| 4, 5 | Route guard, Header, Property 5 and component tests |
| 6, 7, 8 | Case_Form, Zod schema, `CaseIn` models, Properties 6, 7, 14 |
| 9, 10, 11 | Case service, reference sequence, Properties 8-10 |
| 12, 13 | `GET /cases`, `GET /work-queue`, Properties 11-13 |
| 14 | Seed script, Property 15 |
| 15 | Compose, Vite config, `.env.example`, devcontainer, smoke checks |
| 16 | `logging_utils.py`, Properties 4 and 12 |
| 17 | Testing Strategy |
| 18 | Final manual run-through plus Properties 11 and 13 |
