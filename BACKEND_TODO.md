# UP Backend — Progress & Punch List

Tracking what's done and what's left to call the backend complete. Tick items as they land. Spec references point to the documents in the repository root.

Last updated: 2026-12-18

---

## Status snapshot

| Area | State |
|---|---|
| Framework + modular structure | Done |
| Database schema + Alembic migration (22 tables) | Done |
| JWT auth + Argon2 passwords + refresh-token rotation | Done |
| Password reset (FR-AUTH-03) + pluggable email sender | Done |
| 29 `/api/v1/*` endpoints across 10 modules | Done |
| Server-authoritative scoring engine | Done |
| Weekly competition periods + tie-breaking | Done |
| Daily activity + streak tracking | Done |
| Idempotent workout submission | Done |
| Seed script + Docker Compose | Done |
| Unit + HTTP-layer tests (34 passing) | Done |
| End-to-end against real Postgres | Done |

---

## MVP-critical (must land before "fully functional")

### 1. End-to-end run against Postgres — DONE (2026-12-18)
- [x] Install Docker (or a local Postgres + Redis) and start the stack — used local Postgres 18; Redis not yet wired into any code path, so not needed for this pass
- [x] Run `alembic upgrade head`
- [x] Run `python -m app.scripts.seed`
- [x] Exercise the full scenario from `Database Design` Doc 05 §24.3:
  - [x] Register a user
  - [x] Authenticate
  - [x] Retrieve supported exercises
  - [x] Submit a verified push-up workout
  - [x] Confirm the workout score
  - [x] Retrieve workout history
  - [x] Confirm global competition aggregation
  - [x] Join a private league
  - [x] Confirm private league aggregation
  - [x] Submit the same workout again (idempotent — no extra points)
- [x] Fix any schema / query bugs that surface — two bugs found and fixed:
  - `ALLOWED_ORIGINS` (`app/core/config.py`): pydantic-settings tried to JSON-decode the comma-separated env value before the `field_validator` ran, raising `SettingsError` on startup. Fixed by annotating the field `NoDecode` so the validator's comma-split runs as intended.
  - `UserPublic` in auth responses (`app/services/auth_service.py::_issue_tokens`): `UserPublic.model_validate(user)` failed because `display_name` lives on `UserProfile`, not `User`. Fixed by loading the profile's `display_name` and constructing `UserPublic` explicitly, matching the pattern already used in `user_service.get_me`. Affects register, login, and refresh — all three now issue tokens correctly.
- All 24 existing unit/HTTP tests still pass after the fixes.

### 2. Password reset flow — FR-AUTH-03 — DONE (2026-12-18)
- [x] `password_reset_tokens` table (user_id, token_hash, expires_at, used_at)
- [x] `POST /api/v1/auth/password/forgot` (issues a token, emails the link)
- [x] `POST /api/v1/auth/password/reset` (consumes token, sets new hash, revokes refresh tokens)
- [x] Email sender interface (pluggable; no-op in dev, real provider in prod) — `app/core/email.py`: `ConsoleEmailSender` (dev default, logs the email) / `SmtpEmailSender` (stdlib `smtplib`, used when `EMAIL_PROVIDER=smtp`), selected by `get_email_sender()`. No new dependency added.
- The PRD's FR-AUTH-03 is terse ("users shall be able to recover access"), so these design defaults were chosen here rather than specified: 30-minute token TTL (`PASSWORD_RESET_TOKEN_TTL_MINUTES`), single-use tokens, and a response from `/password/forgot` that's identical whether or not the email exists (prevents account enumeration).
- Verified manually against the real local Postgres instance (same approach as item #1, since no DB-backed test fixtures exist yet): forgot→email→reset→login round trip; old password rejected after reset; all refresh tokens revoked on reset; reused token rejected; unknown token rejected cleanly (400, not 500); expired token rejected (confirmed by backdating `expires_at` directly in Postgres); forgot-password response byte-identical for a real vs. nonexistent email.
- Bug found and fixed during verification: `app/main.py` had no logging configuration at all, so `ConsoleEmailSender`'s `logger.info(...)` was silently dropped by Python's default root logger (WARNING level, no handler) — the reset link was never actually visible in dev. Fixed with a `logging.basicConfig(...)` gated on `settings.DEBUG`. (The SQLAlchemy engine's own query logging was unaffected by this, since `echo=True` sets that specific logger's level directly, independent of root config — which is why it kept appearing and masked the gap at first.)
- New HTTP-layer tests in `tests/test_password_reset.py` (validation-only, matching the project's current no-DB test style) plus new unit tests for `generate_opaque_token`/`hash_token` in `tests/test_security.py` and the email factory in `tests/test_email.py`.
- Final whole-branch review (fresh `opus` subagent, full plan at `docs/superpowers/plans/2026-12-18-password-reset-flow.md`) found all 5 Review Focus items genuinely covered, but caught a real gap the manual verification couldn't reach (console-sender verification can't exercise an SMTP failure path): a failing email send was unguarded, so in the real `smtp` provider a delivery error produced a 500 for a real account vs. a 200 for an unknown one — the exact enumeration oracle the generic response was meant to prevent — and the send was synchronous on the request path with no connect timeout, so response *timing* leaked the same thing even when it didn't error. Fixed by:
  - Dispatching the email send as a background `asyncio.create_task` with exceptions caught and logged (`password_reset_service._deliver_reset_email`/`_dispatch_reset_email`) — `/password/forgot` now returns the same fast, generic response regardless of delivery outcome. Verified manually: with `EMAIL_PROVIDER=smtp` pointed at a black-holed host, both a real and a nonexistent account returned the identical 200 in ~100ms, and the background send's eventual timeout (10s later) was caught and logged, never surfacing to the client.
  - `SmtpEmailSender` now passes `timeout=10` to `smtplib.SMTP` instead of blocking forever.
  - `EMAIL_PROVIDER` is now `Literal["console", "smtp"]` so a typo'd/unsupported value fails fast at settings load instead of silently degrading to the console sender (and sending nothing) in prod.
  - Tightened `tests/test_email.py::test_console_sender_logs_the_email` to actually assert the email content was logged (the original version only checked that no exception was raised).
- Full suite after the fix pass: 34 passed.
- Deferred as minors (not fixed, tracked for later): double-logged SQL lines in dev from `echo=True`'s own handler plus the new `basicConfig` (cosmetic only); `confirm_password_reset`'s `scalar_one()` on the user lookup could theoretically raise `NoResultFound` instead of a clean 4xx (practically unreachable — FK cascade deletes tokens with the user in the same transaction); `used_at` is overloaded to mean both "consumed" and "superseded by a newer request" (an incident investigation can't distinguish them from this column alone); `_normalize_email` is duplicated between `auth_service.py` and `password_reset_service.py`; no row lock on the token lookup in `confirm_password_reset` (low impact — attacker already needs the token); no `account_status` check in the reset flow (unlike login) so a suspended user could still complete a reset; `/password/forgot` and `/password/reset` aren't asserted into `tests/test_http_layer.py`'s OpenAPI-path check; `PASSWORD_RESET_TOKEN_TTL_MINUTES` isn't validated as positive.
- Recommendations for later (not this item's scope): rate-limit `/password/forgot` once item #8 lands — `RATE_LIMIT_ENABLED`/`RATE_LIMIT_PER_MINUTE` exist in config but nothing reads them anywhere yet, so this endpoint is currently an unthrottled "send mail to this address" trigger, and the invalidate-previous-token design means repeatedly hitting it against a victim's email is a cheap denial-of-recovery; port the manual verification matrix into the real integration suite once item #9 lands; add audit logging for reset requests/completions; send a "your password was changed" notification email on success.

### 3. Email verification
- [ ] `email_verification_tokens` table
- [ ] `POST /api/v1/auth/verify-email/request` (resend link)
- [ ] `POST /api/v1/auth/verify-email/confirm` (sets `users.email_verified_at`)
- [ ] Decide OD-001-style policy: block competition submissions until verified? (Open decision in Doc 05 §26.1)

### 4. Automatic achievement awarding
- [ ] Achievement evaluator service, triggered after workout verification and streak updates
- [ ] Rules engine reads `achievements.criteria` JSON and awards matches
- [ ] Emits a `notification` of type `achievement_earned`
- [ ] Seed covers: first workout, 10 / 100 workouts, 3 / 7 / 30-day streaks, diversity all-four, per-exercise PRs — logic to award these is missing

### 5. Notification event generation — FR-NOTIFY
- [ ] Event emitter in scoring service: `overtaken`, `overtook`, `entered_top_three`, `league_first_place`
- [ ] Streak-at-risk reminder (FR-NOTIFY-07) — background worker job
- [ ] Respect `notification_preferences` + quiet hours before persisting / pushing
- [ ] Anti-spam: dedupe identical events within a short window

### 6. League administration
- [ ] `DELETE /api/v1/leagues/{league_id}/members/{user_id}` — admin-only, writes audit entry
- [ ] `POST /api/v1/leagues/{league_id}/transfer` — owner hands ownership to another active member
- [ ] `PATCH /api/v1/leagues/{league_id}` — rename, description, member_limit (admin-only)
- [ ] `DELETE /api/v1/leagues/{league_id}` — owner archives the league

### 7. Account deletion — FR-SETTINGS-08
- [ ] `DELETE /api/v1/users/me` initiates soft-delete (account_status = `deactivated`, revokes refresh tokens)
- [ ] Retention policy: historical workouts and competition scores kept for leaderboard integrity, but profile goes private and PII is scrubbed
- [ ] Hard-delete background job after N days (configurable)

### 8. Rate limiting — NFR-SEC-05
- [ ] Redis-backed middleware
- [ ] Per-IP on `/auth/register`, `/auth/login`, `/auth/password/*`, `/auth/verify-email/*`
- [ ] Per-user on `/workouts` POST
- [ ] Returns 429 with the standard error envelope

### 9. Integration test suite against Postgres
- [ ] pytest fixtures that spin up a disposable Postgres (Testcontainers or a docker-compose service)
- [ ] Full happy path
- [ ] Idempotency / duplicate submission
- [ ] Scoring correctness across the 4-exercise matrix
- [ ] Private league isolation (member can't see other leagues' members)
- [ ] Tie-breaking correctness
- [ ] CI workflow (GitHub Actions) running the suite on every push

---

## Important (should land, can slip to v1.1)

### 10. Improvement-bonus baseline — OD-012
- [ ] Rolling 4-week per-exercise baseline (max verified reps / avg points)
- [ ] Bonus calculation using the baseline
- [ ] Skip the first workout (no baseline yet)
- [ ] Prevent repeat rewards for unchanged performance (FR-SCORE-16)

### 11. Push notification delivery (FCM)
- [ ] Device token table (`user_id`, `platform`, `token`, `last_seen_at`)
- [ ] `POST /api/v1/notifications/devices` to register / refresh a token
- [ ] FCM client wrapper
- [ ] Delivery job (background worker)

### 12. Background worker
- [ ] Pick: RQ or Arq (Arq fits async stack better)
- [ ] Jobs: push delivery, streak-at-risk reminder, leaderboard reconciliation, weekly period rollover, hard-delete sweep
- [ ] Deploy as its own container in `docker-compose.yml`

### 13. Redis leaderboard cache — NFR-PERF-03
- [ ] Cache top-N global and per-league pages, keyed by period + league_id + page
- [ ] Invalidate on workout verification for the affected user's leaderboards
- [ ] Postgres remains the source of truth; cache miss recomputes

### 14. Streak freeze / protection — FR-STREAK-06, OD-005
- [ ] `user_streak_freezes` table (user_id, granted_at, used_at, source)
- [ ] Monthly / weekly replenishment policy
- [ ] Apply automatically when a user misses a qualifying day and has a freeze available
- [ ] Surface freeze count in `GET /streaks/me`

### 15. Admin endpoints
- [ ] Role column / separate `admins` table
- [ ] `GET /admin/workouts?status=review_required` — review queue
- [ ] `POST /admin/workouts/{id}/decision` — approve / reject with reason
- [ ] `POST /admin/users/{id}/suspend` + unsuspend
- [ ] All admin actions write to `audit_logs`

---

## Nice-to-have (explicitly deferred or post-MVP)

- [ ] Audit log table + writes from admin and sensitive flows
- [ ] Weekly challenges (FR-GAME-05, deferred in PRD)
- [ ] Server-side workout interruption / resume (US-EX-010 — mostly mobile)
- [ ] Social auth (open decision OD-005 in Doc 05 §26.3)
- [ ] Country-based leaderboards (Doc 01 §5.2)
- [ ] Lifetime competitive ranking (OD-002 — deferred)
- [ ] Profile pictures via object storage (Doc 05 §26.12)

---

## Open product decisions blocking implementation

These are decisions **not** mine to make — they come from product. Current defaults in the code are flagged here so we remember to revisit:

| ID | Decision | Current default in code |
|---|---|---|
| OD-004 | Qualifying day threshold | `QUALIFYING_DAY_MIN_REPS=10` + `QUALIFYING_DAY_MIN_POINTS=10` in `.env` |
| OD-005 | Streak freeze rules | Not implemented |
| OD-006 | Exercise validation thresholds | Plausibility guards in `scoring_service.MAX_REPS_PER_MINUTE` and `MIN_SECONDS_PER_REP` |
| OD-007 | Max private league size | `member_limit` defaults to 50, capped at 500 |
| OD-008 | Invitation expiration | Caller-supplied, 1–720 hours |
| OD-012 | Improvement baseline | Not implemented; bonus always 0 |

---

## Recommended order

Knock out **1 → 9** in order. #1 (Postgres bring-up and real E2E) comes first — any schema or query bugs should surface before we build more on top. Then password reset + email verification, then the two engagement features (achievement awarding + notification events), then league admin, then deletion + rate limiting, and finish with the integration test suite in CI.

Items 10–15 can be scheduled after we have a green E2E and a CI pipeline.
