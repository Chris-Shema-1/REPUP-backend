# Password Reset Flow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a user who forgot their password recover account access via a single-use, time-limited emailed token, per BACKEND_TODO.md item #2 (FR-AUTH-03).

**Architecture:** Two new endpoints (`POST /auth/password/forgot`, `POST /auth/password/reset`) backed by a new `password_reset_tokens` table and a `password_reset_service`. A pluggable `EmailSender` interface (console logger in dev, stdlib-`smtplib` sender when SMTP settings are configured) decouples the service from any specific email provider, matching the todo's "no-op in dev, real provider in prod" requirement without adding a new dependency.

**Tech Stack:** FastAPI, SQLAlchemy 2.0 async, Alembic, Pydantic v2, stdlib `smtplib`/`email.mime`, pytest.

**Spec:** `backend/BACKEND_TODO.md` item #2; PRD `FR-AUTH-03` ("Users shall be able to recover access to their accounts") in `# UP — Product Requirements Document.txt`. The PRD is terse here, so token TTL, single-use enforcement, and the anti-enumeration response shape are this plan's own decisions, not spec values — documented inline where chosen.

## Global Constraints

- Follow existing project conventions: `UUIDPKMixin`/`CreatedAtMixin` for new models (see `app/models/user.py::RefreshToken`), `APIError` subclasses for domain errors (`app/core/exceptions.py`), `success_response()` envelope for all endpoint returns (`app/core/response.py`).
- No new third-party dependencies — `requirements.txt` has no email library; use stdlib `smtplib`.
- Hand-written Alembic migrations in this repo follow `op.create_table` + explicit `op.create_index` style (see `alembic/versions/20261214_0001_initial_schema.py`), not raw autogenerate diffs left unreviewed.
- No DB-backed automated test fixtures exist yet (`tests/test_http_layer.py` only exercises HTTP routing without touching Postgres) — new automated tests must follow that same no-DB style; real end-to-end correctness is verified manually against the local Postgres instance, the same way BACKEND_TODO.md item #1 was verified.
- Password hashing/token conventions: opaque random tokens are stored only as a SHA-256 hash (never the raw token), matching `RefreshToken.token_hash` already in `app/models/user.py`.

## Review Focus

- **Email enumeration via response shape** — `POST /auth/password/forgot` must return the identical success response whether or not the email belongs to a real account; a reasonable attacker will diff responses to probe which emails are registered.
- **Expired token accepted** — a reset token past `expires_at` must be rejected, not silently honored, or a leaked old token becomes a permanent backdoor.
- **Token reuse** — a token already consumed once (`used_at` set) must be rejected on a second `POST /auth/password/reset`, otherwise a single leaked link grants repeated password changes.
- **Stale sessions survive a reset** — on successful reset, all of the user's existing refresh tokens must be revoked; otherwise an attacker who already stole a session keeps it even after the legitimate user "recovers" the account.
- **Malformed/unknown token crashes the endpoint** — a garbage or unknown `token` value on `POST /auth/password/reset` must produce a clean 4xx `APIError`, not an unhandled exception (the same class of bug found and fixed in BACKEND_TODO.md item #1).

---

## Task 1: Pluggable email sender + config

**Files:**
- Modify: `app/core/config.py`
- Create: `app/core/email.py`
- Test: `tests/test_email.py`

**Interfaces:**
- Produces: `app/core/email.py::EmailSender` (ABC with `async def send(self, to: str, subject: str, body_text: str) -> None`), `ConsoleEmailSender` (logs via `logging.getLogger("app.email")`, never raises), `SmtpEmailSender` (sends via `smtplib.SMTP`/`starttls` using the new `SMTP_*` settings), `get_email_sender() -> EmailSender` (factory: returns `SmtpEmailSender` when `settings.EMAIL_PROVIDER == "smtp"`, else `ConsoleEmailSender`).
- Consumes: `app.core.config.settings` (new fields below).

- [ ] **Step 1: Add settings fields to `Settings` in `app/core/config.py`**

  Add, with these exact names and defaults: `EMAIL_PROVIDER: str = "console"`, `EMAIL_FROM: str = "no-reply@up.app"`, `FRONTEND_URL: str = "http://localhost:3000"`, `SMTP_HOST: str = ""`, `SMTP_PORT: int = 587`, `SMTP_USERNAME: str = ""`, `SMTP_PASSWORD: str = ""`, `SMTP_USE_TLS: bool = True`, `PASSWORD_RESET_TOKEN_TTL_MINUTES: int = 30`. Also add the same keys (commented or with blank/dev defaults) to `.env.example` so the pattern matches existing documented settings there.

- [ ] **Step 2: Write the failing test for the factory**

```python
# tests/test_email.py
from app.core.email import ConsoleEmailSender, SmtpEmailSender, get_email_sender
from app.core.config import settings

def test_default_provider_is_console(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "console")
    assert isinstance(get_email_sender(), ConsoleEmailSender)

def test_smtp_provider_selected(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp")
    assert isinstance(get_email_sender(), SmtpEmailSender)

async def test_console_sender_does_not_raise(caplog):
    sender = ConsoleEmailSender()
    await sender.send("user@example.com", "Subject", "Body")
```

- [ ] **Step 3: Run test to verify it fails**

  Run: `.venv/Scripts/pytest.exe tests/test_email.py -v`
  Expected: FAIL with `ModuleNotFoundError: No module named 'app.core.email'`

- [ ] **Step 4: Implement `app/core/email.py`**

  `EmailSender` as an `abc.ABC` with the abstract async `send` method above. `ConsoleEmailSender.send` logs `to`/`subject`/`body_text` at INFO level and returns — never touches the network. `SmtpEmailSender.send` opens `smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT)`, calls `starttls()` when `settings.SMTP_USE_TLS`, logs in with `SMTP_USERNAME`/`SMTP_PASSWORD` when both are non-empty, and sends an `email.mime.text.MIMEText` message `From: settings.EMAIL_FROM` using stdlib's blocking API wrapped in `asyncio.to_thread` (keeps the function a real `async def` without blocking the event loop). `get_email_sender()` is the plain `if/else` factory described above.

- [ ] **Step 5: Run test to verify it passes**

  Run: `.venv/Scripts/pytest.exe tests/test_email.py -v`
  Expected: 3 passed

- [ ] **Step 6: Commit**

```bash
git add app/core/email.py app/core/config.py .env.example tests/test_email.py
git commit -m "feat: add pluggable email sender for password reset"
```

## Task 2: Shared opaque-token hashing helper

**Files:**
- Modify: `app/core/security.py`
- Modify: `app/services/auth_service.py`
- Test: `tests/test_security.py`

**Interfaces:**
- Produces: `app/core/security.py::generate_opaque_token() -> str` (returns `secrets.token_urlsafe(32)`), `app/core/security.py::hash_token(token: str) -> str` (SHA-256 hex digest, same algorithm `auth_service._hash_token` already uses).
- Consumes: nothing new; this task only removes duplication so Task 4's service can reuse `hash_token`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_security.py (append)
from app.core.security import generate_opaque_token, hash_token

def test_generate_opaque_token_is_random_and_url_safe():
    a, b = generate_opaque_token(), generate_opaque_token()
    assert a != b
    assert len(a) >= 32

def test_hash_token_is_deterministic_sha256():
    token = "fixed-value"
    import hashlib
    assert hash_token(token) == hashlib.sha256(token.encode("utf-8")).hexdigest()
```

- [ ] **Step 2: Run test to verify it fails**

  Run: `.venv/Scripts/pytest.exe tests/test_security.py -v -k "opaque_token or hash_token"`
  Expected: FAIL with `ImportError: cannot import name 'generate_opaque_token'`

- [ ] **Step 3: Implement both functions in `app/core/security.py`**

  Add `import secrets` and `import hashlib` at the top. `generate_opaque_token` and `hash_token` as described above — identical body to the existing private `_hash_token` in `app/services/auth_service.py`.

- [ ] **Step 4: Replace `auth_service._hash_token` with the shared helper**

  In `app/services/auth_service.py`: delete the local `_hash_token` function, `from app.core.security import hash_token` (add to the existing `app.core.security` import line), and replace both call sites (`_hash_token(refresh_token)` in `_issue_tokens`, `_hash_token(payload.refresh_token)` in `refresh_tokens`) with `hash_token(...)`.

- [ ] **Step 5: Run test to verify it passes, and confirm no regression**

  Run: `.venv/Scripts/pytest.exe tests/test_security.py -v` → all pass
  Run: `.venv/Scripts/pytest.exe -q` → still 24+3 passed, no failures (auth refresh/login flows are unaffected since `hash_token` is byte-identical to the old `_hash_token`)

- [ ] **Step 6: Commit**

```bash
git add app/core/security.py app/services/auth_service.py tests/test_security.py
git commit -m "refactor: share token hashing helper between auth and password reset"
```

## Task 3: `password_reset_tokens` table

**Files:**
- Modify: `app/models/user.py`
- Modify: `app/models/__init__.py`
- Create: `alembic/versions/20261218_0002_password_reset_tokens.py`

**Interfaces:**
- Produces: `app/models/user.py::PasswordResetToken` (`id: UUID` PK, `user_id: UUID` FK → `users.id` ON DELETE CASCADE indexed, `token_hash: str` (Text, not unique — collisions are cryptographically negligible and uniqueness isn't load-bearing here), `expires_at: datetime` (tz-aware, not null), `used_at: datetime | None`, `created_at` via `CreatedAtMixin`). Table name `password_reset_tokens`.
- Consumes: `UUIDPKMixin`, `CreatedAtMixin` from `app.models._mixins`; `User` for the relationship target.

- [ ] **Step 1: Add the model to `app/models/user.py`**

  Append a `PasswordResetToken(UUIDPKMixin, CreatedAtMixin, Base)` class after `RefreshToken`, mirroring its column style exactly (see `RefreshToken` for the `user_id`/FK/index pattern). Add an index on `token_hash` (`index=True` on the column) since every reset lookup filters by it.

- [ ] **Step 2: Register the model**

  Add `PasswordResetToken` to the import and `__all__` list in `app/models/__init__.py`.

- [ ] **Step 3: Write the migration**

  Create `alembic/versions/20261218_0002_password_reset_tokens.py` with `revision = "0002_password_reset_tokens"`, `down_revision = "0001_initial"`. `upgrade()` creates the table with the same column shapes as `refresh_tokens` in `20261214_0001_initial_schema.py` (UUID PK, FK with `ondelete="CASCADE"`, `token_hash` Text, `expires_at`/`used_at` `DateTime(timezone=True)`, `created_at` with `server_default=sa.func.now()`), plus `op.create_index("ix_password_reset_tokens_user_id", ...)` and `op.create_index("ix_password_reset_tokens_token_hash", ...)`. `downgrade()` drops the indexes then the table.

- [ ] **Step 4: Apply and verify against the local Postgres instance**

  Run: `.venv/Scripts/alembic.exe upgrade head`
  Expected: `Running upgrade 0001_initial -> 0002_password_reset_tokens` with no errors; then `psql -U up_user -d up_db -c "\d password_reset_tokens"` shows the expected columns and both indexes.

- [ ] **Step 5: Commit**

```bash
git add app/models/user.py app/models/__init__.py alembic/versions/20261218_0002_password_reset_tokens.py
git commit -m "feat: add password_reset_tokens table"
```

## Task 4: Password reset service + endpoints

**Files:**
- Modify: `app/schemas/auth.py`
- Create: `app/services/password_reset_service.py`
- Modify: `app/api/v1/endpoints/auth.py`
- Test: `tests/test_password_reset.py`

**Interfaces:**
- Produces: `app/schemas/auth.py::ForgotPasswordRequest(email: EmailStr)`, `ResetPasswordRequest(token: str = Field(min_length=1, max_length=256), new_password: str = Field(min_length=8, max_length=128))`. `app/services/password_reset_service.py::request_password_reset(db: AsyncSession, payload: ForgotPasswordRequest) -> None` and `confirm_password_reset(db: AsyncSession, payload: ResetPasswordRequest) -> None`. New exception `app/core/exceptions.py::InvalidResetTokenError(APIError)` with `status_code = 400`, `code = "INVALID_RESET_TOKEN"`.
- Consumes: `generate_opaque_token`/`hash_token` from Task 2, `get_email_sender` from Task 1, `PasswordResetToken`/`User`/`RefreshToken` models, `hash_password` from `app.core.security`.

- [ ] **Step 1: Add the exception**

  In `app/core/exceptions.py`, add `InvalidResetTokenError` next to the other `APIError` subclasses as described above, message `"This password reset link is invalid or has expired."`.

- [ ] **Step 2: Add the two request schemas to `app/schemas/auth.py`**

  As specified in Interfaces above; place them near `LoginRequest`.

- [ ] **Step 3: Write the failing HTTP-layer tests**

```python
# tests/test_password_reset.py
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_forgot_password_validates_email_shape():
    response = client.post("/api/v1/auth/password/forgot", json={"email": "not-an-email"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"

def test_reset_password_validates_payload_shape():
    response = client.post("/api/v1/auth/password/reset", json={"token": "x"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
```

  (These two are DB-free, matching `tests/test_http_layer.py`'s style; the full forgot→email→reset→login round trip is verified manually in Task 5 against the real local Postgres, since no DB test fixtures exist yet in this repo — see Global Constraints.)

- [ ] **Step 4: Run tests to verify they fail**

  Run: `.venv/Scripts/pytest.exe tests/test_password_reset.py -v`
  Expected: FAIL with 404 (routes don't exist yet)

- [ ] **Step 5: Implement `app/services/password_reset_service.py`**

  `request_password_reset`: normalize the email (reuse the same lowering/stripping as `auth_service._normalize_email` — either import it or inline the one-liner), look up the `User`. If found: invalidate any of that user's existing unused tokens by setting `used_at = now()` on rows where `used_at IS NULL` (prevents an old link from staying valid alongside a new one), create a new `PasswordResetToken` with `expires_at = now() + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_TTL_MINUTES)`, commit, then call `get_email_sender().send(...)` with a body containing `f"{settings.FRONTEND_URL}/reset-password?token={raw_token}"`. If not found: do nothing. Either way, the function returns `None` and never raises — the endpoint's response is identical regardless (Review Focus: email enumeration).

  `confirm_password_reset`: hash the incoming token with `hash_token`, look up a `PasswordResetToken` where `token_hash` matches, `used_at IS NULL`, and `expires_at > now()`. If none found, raise `InvalidResetTokenError` (covers unknown, expired, and already-used tokens — Review Focus items 2, 3, 5). Otherwise: load the `User`, set `user.password_hash = hash_password(payload.new_password)`, set the token's `used_at = now()`, revoke all of that user's refresh tokens (`UPDATE refresh_tokens SET revoked_at = now() WHERE user_id = :id AND revoked_at IS NULL` — Review Focus item 4), commit.

- [ ] **Step 6: Wire the endpoints in `app/api/v1/endpoints/auth.py`**

```python
@router.post("/password/forgot")
async def forgot_password(payload: ForgotPasswordRequest, db: DbSession):
    await password_reset_service.request_password_reset(db, payload)
    return success_response({"message": "If an account exists for this email, a reset link has been sent."})

@router.post("/password/reset")
async def reset_password(payload: ResetPasswordRequest, db: DbSession):
    await password_reset_service.confirm_password_reset(db, payload)
    return success_response({"message": "Password has been reset."})
```

  Add the matching imports (`ForgotPasswordRequest`, `ResetPasswordRequest`, `password_reset_service`).

- [ ] **Step 7: Run tests to verify they pass**

  Run: `.venv/Scripts/pytest.exe tests/test_password_reset.py -v` → 2 passed
  Run: `.venv/Scripts/pytest.exe -q` → full suite still green

- [ ] **Step 8: Commit**

```bash
git add app/core/exceptions.py app/schemas/auth.py app/services/password_reset_service.py app/api/v1/endpoints/auth.py tests/test_password_reset.py
git commit -m "feat: add password reset forgot/reset endpoints"
```

## Task 5: Manual end-to-end verification + todo update

**Files:**
- Modify: `BACKEND_TODO.md`

- [ ] **Step 1: Start the API against the local Postgres instance**

  Run: `.venv/Scripts/uvicorn.exe app.main:app --host 127.0.0.1 --port 8000` (background)

- [ ] **Step 2: Walk the real flow with curl, using the existing E2E test user from item #1**

  `POST /api/v1/auth/password/forgot` with that user's email → confirm the generic success message, and confirm (via the console log, since `EMAIL_PROVIDER=console` in dev) that a reset link with a token was logged.
  `POST /api/v1/auth/password/reset` with that token and a new password → confirm success.
  `POST /api/v1/auth/login` with the OLD password → confirm `401 INVALID_CREDENTIALS`.
  `POST /api/v1/auth/login` with the NEW password → confirm success.
  Re-run `POST /api/v1/auth/password/reset` with the SAME token again → confirm `400 INVALID_RESET_TOKEN` (proves single-use, Review Focus item 3).
  `POST /api/v1/auth/password/reset` with a random, never-issued token string → confirm `400 INVALID_RESET_TOKEN`, not a 500 (Review Focus item 5).
  Request a fresh forgot/reset token, then via `psql` run `UPDATE password_reset_tokens SET expires_at = now() - interval '1 minute' WHERE id = '<id>';` before calling reset with it → confirm `400 INVALID_RESET_TOKEN` (Review Focus item 2).
  `POST /api/v1/auth/password/forgot` with an email that does not exist → confirm the response body is byte-for-byte identical to the real-user case (Review Focus item 1).

- [ ] **Step 3: Update `BACKEND_TODO.md` item #2**

  Check off every sub-item, and add a short note of what was verified manually (mirroring how item #1's note was written) plus the TTL/design defaults chosen (30 minutes, single-use, generic anti-enumeration response).
