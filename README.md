# UP Backend

Backend API for **UP** — a social fitness competition platform.

- **Framework:** FastAPI (Python 3.10+)
- **Database:** PostgreSQL (SQLAlchemy 2.0 async + Alembic)
- **Cache:** Redis
- **Auth:** JWT access + rotating refresh tokens, Argon2id password hashing
- **API:** REST at `/api/v1/*`, OpenAPI docs at `/docs`

See the UP documentation (in the repository root) for product, architecture, and database specs.

---

## Project structure

```
backend/
├── alembic/              # Database migrations
├── app/
│   ├── api/v1/
│   │   ├── endpoints/    # Per-module FastAPI routers
│   │   ├── deps.py       # Shared FastAPI dependencies (current user, etc.)
│   │   └── router.py
│   ├── core/             # Config, DB, security, response helpers, time helpers
│   ├── models/           # SQLAlchemy ORM models (one module per domain)
│   ├── schemas/          # Pydantic request/response models
│   ├── services/         # Business logic (orchestrates DB + rules)
│   ├── scripts/          # One-off scripts (seed, etc.)
│   └── main.py           # FastAPI application entry point
├── tests/                # pytest tests
├── docker-compose.yml    # Postgres + Redis + API for local dev
├── Dockerfile
├── requirements.txt
└── alembic.ini
```

---

## Running locally (Docker)

```powershell
copy .env.example .env
docker compose up --build
```

API available at <http://localhost:8000/docs>.

After the services are healthy, run the migrations and seed:

```powershell
docker compose exec api alembic upgrade head
docker compose exec api python -m app.scripts.seed
```

---

## Running locally (bare metal)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Make sure PostgreSQL and Redis are running with the URLs matching `.env`.

```powershell
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --reload
```

---

## Running tests

```powershell
pytest -q
```

The included unit tests cover the scoring engine (weights, bonuses, plausibility), security (JWT + Argon2), and time helpers (weekly bounds, timezone-local dates). Database integration tests are added as models stabilize.

---

## API overview

All endpoints live under `/api/v1/`. Every response follows the standard envelope:

```json
{"success": true, "data": ..., "error": null, "meta": null}
```

Errors return:

```json
{"success": false, "data": null, "error": {"code": "...", "message": "..."}, "meta": null}
```

### Core endpoints

| Area          | Endpoints |
|---------------|-----------|
| Auth          | `POST /auth/register`, `/auth/login`, `/auth/refresh`, `/auth/logout` |
| Users         | `GET/PATCH /users/me`, `GET /users/{id}` |
| Exercises     | `GET /exercises` |
| Workouts      | `POST /workouts` (with `Idempotency-Key`), `GET /workouts`, `GET /workouts/{id}`, `GET /workouts/{id}/score` |
| Leaderboards  | `GET /leaderboards/global`, `/global/me`, `/leagues/{id}`, `/leagues/{id}/me` |
| Leagues       | `POST /leagues`, `GET /leagues`, `GET /leagues/{id}`, `GET /leagues/{id}/members`, `POST /leagues/{id}/invitations`, `POST /leagues/join`, `POST /leagues/{id}/leave` |
| Streaks       | `GET /streaks/me` |
| Activity      | `GET /activity/me?start_date&end_date` |
| Achievements  | `GET /achievements`, `/achievements/me` |
| Notifications | `GET /notifications`, `PATCH /notifications/{id}/read`, `GET/PATCH /notifications/preferences` |

### Scoring

Scoring is **server-authoritative** — the server never trusts a client-submitted score. On workout submission:

1. Request idempotency is enforced (`Idempotency-Key` header, and per-user `client_workout_id`).
2. Submitted data is validated against plausibility rules (duration / rep-rate limits per exercise).
3. Repetitions are accepted as verified (future: cross-check against integrity metadata).
4. The active `ScoringVersion` is loaded, the per-exercise `points_per_rep` is applied, and a `WorkoutScore` is written.
5. `DailyActivity` is updated for the user's local calendar date.
6. `CompetitionScore` rows are recomputed for the user across the current period (global + each active league).
7. `UserStreak` is updated if the day qualifies.

### Competition week

Monday 00:00 UTC through the following Monday 00:00 UTC (half-open). Tie-breaking:

1. Higher `total_points`
2. Higher `performance_points`
3. More `qualifying_days`
4. Earlier `first_scored_at`

### Exercise weights (seed v1.0)

| Exercise | Points per verified rep |
|----------|------------------------:|
| Squat    | 0.50 |
| Push-up  | 1.00 |
| Dip      | 1.50 |
| Pull-up  | 2.00 |

Weights, bonus schedules, and improvement rules are stored in `scoring_versions` and `scoring_rules` so they can be updated without a code change.

### Bonuses (seed v1.0)

- **Consistency** (up to 10%): 0 / 2 / 5 / 7 / 10 for 1 / 2 / 3 / 4 / 5+ qualifying days.
- **Diversity** (up to 5%): 0 / 2 / 5 for 1 / 2 / 3–4 distinct exercises in the week.
- **Improvement** (up to 5%): placeholder (baseline comparison to be finalized per OD-012).
- **Combined cap** 20% of weekly performance points; proportional scaling if the raw bonuses exceed the cap.

---

## Environment variables

See `.env.example`. Critical ones for production:

- `JWT_SECRET_KEY` — set to a strong random value.
- `DATABASE_URL`, `DATABASE_URL_SYNC` — PostgreSQL (async + sync for Alembic).
- `REDIS_URL` — Redis for caching (not yet used for leaderboard cache in MVP).
- `ACCESS_TOKEN_EXPIRE_MINUTES` / `REFRESH_TOKEN_EXPIRE_DAYS`
- `QUALIFYING_DAY_MIN_REPS` / `QUALIFYING_DAY_MIN_POINTS` — threshold for a day to count toward streaks and consistency (open decision OD-004).

---

## Remaining work (post-MVP backend)

- Background workers for notification delivery (FCM/APNS) and leaderboard reconciliation.
- Improvement-bonus baseline calculation (OD-012).
- Rate-limiting middleware (Redis-backed).
- Automatic achievement awarding on events.
- Streak freeze / protection (OD-005).
- Account deletion flow.
- Audit log table for administrative actions.
- Integration tests against a real Postgres (in CI).
