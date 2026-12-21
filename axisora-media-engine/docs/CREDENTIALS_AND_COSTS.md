# Axisora Forge — Credentials, Quotas & ₹1,000/Month Budget Guide

Axisora Forge is engineered so that **core production runs at ₹0/video** by default using open-source tools, local FFmpeg rendering, original SVG assets, and permitted free public feeds.

> **Important:** Always verify current pricing and free-tier quotas on each provider's official pricing page before enabling paid billing.

---

## 1. Cost Breakdown (Default Zero/Low-Cost Stack)

| Layer | Default Provider | Estimated AI Cost | Notes |
|---|---|---|---|
| **Research** | Hacker News Firebase API, Dev.to API, GitHub Search API, Spring / InfoQ / Python / AWS / GitHub RSS | **₹0** | Free, public, permitted feeds. Zero scraping of paywalled sites. |
| **Script Writing** | Google Gemini Free Tier (`GEMINI_API_KEY`) or Groq Free Tier (`GROQ_API_KEY`) or local Ollama | **₹0** within free quotas | If no API key is configured, the backend transparently uses the offline structured composer (`template_offline`) so development works immediately. |
| **Paid LLM Backup (Optional)** | OpenAI (`gpt-4o-mini`) | Guarded by ₹1,000/mo cap | Enforced in code via `budget.py` before every paid request. |
| **Voiceover / TTS** | `edge-tts` (`en-IN-PrabhatNeural`, `en-IN-NeerjaNeural`, `te-IN-MohanNeural`, `te-IN-ShrutiNeural`) + `espeak-ng` offline fallback | **₹0** | Note: `edge-tts` uses Microsoft's public endpoint with **no commercial SLA**. For production SLA, configure Azure AI Speech (`centralindia` region) or another licensed TTS provider. |
| **Visuals & Characters** | Original Axisora Forge SVG Library + CairoSVG + Pillow | **₹0** | 8 consistent recurring characters + 6 reusable vector backgrounds + code/terminal/browser/diagram cards. |
| **Music & SFX** | Locally synthesized procedural audio (`numpy` + `wave`) | **₹0** | 100% original royalty-free chimes, whooshes, pops, typing, error buzzes, comedy stings, and lo-fi ambient bed. |
| **Video Rendering** | Local Python + FFmpeg (`libx264` + `aac`) | **₹0** | Outputs 1080×1920 (Reels/Shorts) & 1920×1080 (YouTube). No paid text-to-video API required. |
| **Publishing** | YouTube Data API v3 + Instagram Graph API v21.0 | **₹0** (API quota) | Requires administrator OAuth setup below. |

---

## 2. Administrator Actions Required for Live Integrations

The platform **never fakes publishing or analytics**. When credentials aren't present, the UI displays `Credentials Missing` / `Awaiting Authorization`.

### A. Free AI Script Generation (Recommended)
1. **Google Gemini API**: Create an API key in Google AI Studio and set `GEMINI_API_KEY` in `.env`.
2. **Groq API (optional fast backup)**: Create a key in Groq Console and set `GROQ_API_KEY`.
3. **Ollama (100% local)**: Run Ollama locally and set `OLLAMA_BASE_URL=http://host.docker.internal:11434`.

### B. YouTube Data API v3 (OAuth 2.0)
1. Go to [Google Cloud Console](https://console.cloud.google.com/) and create a project.
2. Enable **YouTube Data API v3** (and optionally **YouTube Analytics API**).
3. Create an **OAuth 2.0 Client ID** (Web Application).
4. Add authorized redirect URI:
   - Local: `http://localhost:8000/api/publishing/oauth/youtube/callback`
   - Production: `https://studio.axisoraforge.in/api/publishing/oauth/youtube/callback`
5. Set `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET` in `.env` and restart `backend`.
6. Open **Publishing Studio** → click **Connect YouTube Channel**.

### C. Instagram Graph API (Reels)
1. Confirm your Instagram account is a **Professional (Creator or Business)** account linked to a **Facebook Page**.
2. Create a Meta Developer App with **Instagram Graph API** permissions (`instagram_basic`, `instagram_content_publish`, `instagram_manage_insights`, `pages_show_list`).
3. Add redirect URI:
   - Local: `http://localhost:8000/api/publishing/oauth/instagram/callback`
   - Production: `https://studio.axisoraforge.in/api/publishing/oauth/instagram/callback`
4. Configure **publicly reachable HTTPS video hosting** (required by Meta's Reels container API):
   - Recommended: Configure `S3_BUCKET`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` (e.g., Cloudflare R2 or AWS S3 with presigned URLs), **OR** set an HTTPS `API_PUBLIC_URL`.
5. Set `INSTAGRAM_APP_ID` and `INSTAGRAM_APP_SECRET` in `.env` and restart `backend`.
6. Open **Publishing Studio** → click **Connect Instagram Account**.

---

## 3. Hard Budget Enforcement

- Monthly global cap defaults to **₹1,000** (`MONTHLY_BUDGET_INR=1000.0`).
- Daily global cap defaults to **₹50** (`DAILY_BUDGET_INR=50.0`).
- Paid provider calls (OpenAI, Azure Speech, ElevenLabs, paid search) are **blocked automatically** before execution if they would exceed the cap, and an alert notification is logged.
- The daily autonomous pipeline automatically pauses when `monthly_spend_inr >= monthly_limit_inr`.
