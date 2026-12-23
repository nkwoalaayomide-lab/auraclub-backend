# Auraclub Backend

A compact FastAPI + PostgreSQL backend for Auraclub. Includes account registration/login,
profiles, friend search, direct and Circle messaging, message editing/deletion/reactions,
media presigned URLs for Cloudflare R2, receipts, notifications, blocking/reporting and
five-second presence heartbeats.

## Requirements

- Docker + Docker Compose (recommended), or Python 3.12+
- PostgreSQL for production
- Cloudflare R2 credentials for media upload/download

## Start locally with Docker

1. Copy `.env.example` to `.env`.
2. Set `SECRET_KEY` to a long random secret and change `POSTGRES_PASSWORD`.
3. Run `docker compose up --build`.
4. Open `http://localhost:8000/docs`.

R2 values can stay blank while developing non-media features. Media endpoints return
503 until R2 is configured. The health endpoint reports whether R2 is configured.

## Cloudflare R2 setup

Create an R2 bucket and an API token with Object Read & Write permissions scoped to
that bucket. Copy the Access Key ID and Secret Access Key into the deployment
environment. Set:

- `R2_ACCOUNT_ID`: Cloudflare account ID
- `R2_ACCESS_KEY_ID`: R2 access key ID
- `R2_SECRET_ACCESS_KEY`: R2 secret access key
- `R2_BUCKET_NAME`: bucket name
- `R2_ENDPOINT_URL`: `https://<account-id>.r2.cloudflarestorage.com`

Never commit `.env` or credentials to GitHub. `.env.example` is safe to commit.

## Authentication

Register at `POST /auth/register`, then send `Authorization: Bearer <access_token>`
on protected endpoints. Phone numbers are used as login identifiers; SMS verification
is not included in this first backend delivery.

## Media flow

1. Authenticated client calls `POST /media/presign-upload` with filename and content type.
2. Client uploads bytes directly to returned `upload_url` using HTTP PUT and the same
   `Content-Type`.
3. Client sends returned `key` with its message or profile update.
4. Authenticated client calls `POST /media/presign-download` for a short-lived download URL.

The browser must be allowed to PUT to the bucket from the frontend origin. Configure
R2 bucket CORS to allow the deployed frontend origin and PUT/GET/HEAD as required.
Do not make the bucket public.

## Presence

The frontend should call `POST /presence/heartbeat` every 5 seconds while active.
An account is considered online for 15 seconds after its latest heartbeat. This initial
version stores presence in PostgreSQL. WebSocket live delivery is intentionally deferred.

## API groups

- `/auth/*` authentication
- `/users/*` profiles, search, blocking
- `/messages/*` direct/Circle messages, reactions, receipts
- `/circles/*` Circle management
- `/media/*` R2 signed URLs
- `/presence/*` heartbeat and status
- `/notifications/*` notifications
- `/reports` reporting

Interactive OpenAPI docs are at `/docs`.

## Database schema / migration note

On startup, SQLAlchemy creates any missing current-schema tables and the backend records
schema baseline version `1` in `auraclub_schema_version`. Back up PostgreSQL before
deploying schema changes. This is a lightweight baseline migration mechanism, not a
full Alembic revision history; future production schema changes should be added as
ordered migrations before changing existing columns.

## Important limitations in this first delivery

- WebSockets and real-time push are not included, as agreed.
- Voice/video calling media is not included; WebRTC or LiveKit is a separate layer.
- SMS/OTP phone verification and email verification are not included.
- Notifications are persisted and retrievable by polling; push notifications require a provider.
- Media access checks currently restrict direct user media to its owner; Circle media access
  needs a membership-aware download authorization enhancement before Circle-shared files
  are used.
- Message receipt records are created for direct messages. Circle-wide per-member receipts
  can be added when the Circle read-state UX is finalized.
- This is a first deployable backend baseline; run security review and integration tests
  before production launch.
