# Axisora Forge — Autonomous AI Media Engine

> **Learn. Build. Laugh. Grow.**

A production-grade, modular autonomous AI content research, scripting, voiceover, character animation, FFmpeg video rendering, automated QA, publishing, analytics, and budget-guardrail platform for **Axisora Forge**.

---

## Architecture

| Service | Technology | Port | Responsibility |
|---|---|---|---|
| **Frontend** | Angular 17 (standalone, dark/light themes) + Nginx | `4200` | Responsive SaaS command center across 10 studios |
| **Backend API** | Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic | `8000` | Auth/RBAC, research, scripts, TTS, QA, publishing, analytics, budget |
| **PostgreSQL** | PostgreSQL 16 Alpine | `5433` (host) | 24 relational tables (media stored separately on disk/S3) |
| **Redis** | Redis 7 Alpine | `6380` (host) | RQ job queues, distributed locks, rate limiting |
| **Job Worker** | Python RQ (`default`, `research`, `publishing`, `analytics`) | — | Async background coordination & retries |
| **Render Worker** | Python RQ (`render`, `audio`, `qa`) + FFmpeg + CairoSVG + Noto Telugu Fonts | — | Local ₹0 MP4 rendering (1080×1920 & 1920×1080) |
| **Automation** | n8n | `5678` | Scheduled cron coordination calling HMAC-signed FastAPI webhooks |

---

## Quick Start (Docker Compose)

```bash
cd axisora-media-engine
cp .env.example .env
# Edit .env to set strong random passwords & optional API keys
docker compose up --build -d
```

Services will automatically:
1. Wait for PostgreSQL and Redis health checks.
2. Run **Alembic database migrations** (`alembic upgrade head`).
3. Run the **idempotent seed** (`python -m app.seed`): roles, admin user, 4 categories, 12 series, 8 SVG characters, 6 backgrounds, 6 voice profiles, 8 free public research sources, budget guardrails, and brand/schedule defaults.
4. Start the API, RQ workers, n8n, and Angular frontend.

### Local URLs
- **Production Dashboard:** `https://studio.axisoraforge.in`
- **Production API Docs:** `https://studio.axisoraforge.in/docs`
- **Health Endpoint:** `https://studio.axisoraforge.in/api/health`
- *(Local dev overrides: `http://localhost:4200` / `http://localhost:8000/api/health`)*
- **n8n Orchestrator:** `http://localhost:5678`

### Default Dev Login (change immediately in `.env`)
- Email: `SEED_ADMIN_EMAIL` (default `admin@axisoraforge.in`)
- Password: `SEED_ADMIN_PASSWORD` (default dev value set in `docker-compose.yml` — **override in `.env`**)

---

## Content Categories & Series Seeded

1. **Developer Comedy** — Git Comedy, Java Comedy, Spring Boot Comedy, Database Comedy, Angular Comedy, IT Office Situations
2. **How Technology Works** — Payment & UPI Architecture, Database & Concurrency Internals, APIs/Auth/JVM Internals
3. **Technology Trends** — Verified Tech Trends (source-backed, fact-checked)
4. **Career & Placement** — Fresher IT Job Reality, Interview Mistakes & Prep

---

## Export Presets

- `reels_9x16` — `1080 × 1920`, 30 fps, H.264 / AAC (Instagram Reels)
- `shorts_9x16` — `1080 × 1920`, 30 fps, H.264 / AAC (YouTube Shorts)
- `youtube_16x9` — `1920 × 1080`, 30 fps, H.264 / AAC (YouTube Landscape)

---

## Running Tests

```bash
docker compose exec backend pytest -v
```

---

## Backups

- Linux/macOS: `./scripts/backup.sh`
- Windows PowerShell: `.\scripts\backup.ps1`

---

## Importing n8n Workflows

Open `http://localhost:5678`, complete initial n8n setup, and import the ready-made JSON workflows from `n8n/workflows/`:
- `daily_research.json` (07:00 IST)
- `daily_content_pipeline.json` (08:30 IST)
- `analytics_collection.json` (22:00 IST)

All webhook calls are authenticated with HMAC-SHA256 using `N8N_WEBHOOK_SECRET`.

---

## Credentials, Quotas & Budget

See [docs/CREDENTIALS_AND_COSTS.md](docs/CREDENTIALS_AND_COSTS.md) for the exact ₹1,000/month cost breakdown and step-by-step Google/Meta OAuth setup.

## Production AWS Deployment (`studio.axisoraforge.in`)

- Run behind Nginx/Caddy with TLS (HTTPS) termination.
- Set `APP_ENV=production`, strong `JWT_SECRET_KEY`, `TOKEN_ENCRYPTION_KEY`, `N8N_WEBHOOK_SECRET`, and `SEED_ADMIN_PASSWORD`.
- Switch `STORAGE_BACKEND=s3` with S3-compatible object storage (required for Instagram Reels HTTPS `video_url`).
- Do **not** alter existing production DNS records until staging is verified.
