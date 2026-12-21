# Axisora Forge Media Engine — Architecture Audit & Video Quality Upgrade Plan

## 1. Existing Architecture Audit

Existing stack located at `axisora-media-engine/` (Docker Compose, 7 containers, all healthy, zero existing `lms-platform` files touched):

| Layer | Current Implementation | Files |
|---|---|---|
| **Frontend** | Angular 17 standalone components, Nginx reverse proxy, dark/light themes | `frontend/src/app/pages/*` (10 studios) |
| **Backend API** | FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 (27 tables incl. `alembic_version`) | `backend/app/api/*`, `backend/app/models/*` |
| **Queue & Workers** | Redis 7 + RQ (`worker-jobs` and `worker-render`) | `backend/app/workers/{jobs,worker}.py` |
| **Research** | Live public APIs/RSS (HN, Dev.to, GitHub, Spring, InfoQ, Python, AWS, GitHub Blog) | `backend/app/services/research_engine.py` |
| **Script Generation** | Multi-provider LLM adapter + `template_offline` fallback | `backend/app/services/ai_provider.py`, `content_engine.py` |
| **Characters & Sets** | 8 inline SVG vector characters (static pose), 6 SVG backgrounds | `backend/app/services/visual_engine.py` |
| **Voice / TTS** | `edge-tts==7.0.0` (hit HTTP 403) + `espeak-ng` fallback + procedural SFX/BGM | `backend/app/services/tts_engine.py` |
| **Video Rendering** | 1 static PNG per scene + FFmpeg `zoompan` Ken Burns + SRT sidecar | `backend/app/services/video_engine.py` |
| **QA Engine** | 14 technical checks (`ffprobe`, `volumedetect`, `silencedetect`, subtitle sync) | `backend/app/services/qa_engine.py` |
| **Publishing** | YouTube Data API v3 + Instagram Graph API v21.0 + SHA-256 idempotency | `backend/app/services/publishing_engine.py` |

## 2. Baseline Video Review (`videos/2/reels_9x16.mp4` — 51.98s, 1080×1920, 30 fps)

| Weakness Identified | Root Cause in Existing Code | Upgrade Design |
|---|---|---|
| **Static-looking characters** | `compose_scene_frame` rendered **1 single PNG per scene** and looped it with FFmpeg `zoompan`. Zero blinking, zero lip-sync, zero arm/head/body gestures. | **True multi-frame animated SVG/PIL sprite compositor**: renders real frame sequences (`anim_fps=12` composited at `30 fps`) with articulated arms/hands/head, **idle breathing bob**, **natural eye blinks**, **eyebrow shifts**, **audio-amplitude lip-sync (6 mouth shapes: closed, slight, open, wide, smile, surprise)**, and **18 action animations** (`idle, blink, talk, smile, laugh, angry, confused, shocked, cry, think, point, wave, walk, run, jump, celebrate, facepalm, shake_head`). |
| **Weak opening hook** | Scene 1 used generic news headline + static card. | **Hook-first story engine**: comedy episodes open with immediate visual/audio tension (e.g., ticking clock hitting 6:00 PM → laptop close → sudden flashing production alert). |
| **Storyline inconsistency** | `content_engine.py` stitched unrelated news topic title into a generic Friday-6-PM template (`"QCon AI NY 2026... | Git Comedy"`). | **Story-first pipeline** (`Topic → Story → Script → Storyboard → Validator`) + **central storyline validator** rejecting unrelated references, repeated dialogue, missing endings, or broken character continuity. |
| **Repeated scenes & static layout** | Single fixed portrait layout reused for 5–6 scenes. | **10 shot framings** (`wide_establishing, medium, closeup_reaction, over_shoulder, code_closeup, two_char, split_screen, dramatic_zoom, pan_shot, reaction_cut`) + **9 reusable vector backgrounds** (added `prod-monitoring`, `database-world`, `cloud-env`, `virtual-code`). |
| **Single-speaker robotic dialogue** | `espeak-ng` fallback triggered by `edge-tts 7.0.0` HTTP 403; no per-line dialogue list or emotion-driven prosody; no pronunciation dictionary. | Upgrade **`edge-tts==7.4.2`** (real Indian English & Telugu neural voices!) + **multi-line dialogue segments** per scene + **pronunciation dictionary** (`NullPointerException`, `JSON`, `UPI`, `SQL`, `API`, `JWT`, etc.) + **independent dialogue/BGM/SFX gain controls**. |
| **Small mobile readability** | Hardcoded small code fonts, un-highlighted SRT sidecar only (not burned into video frames!). | **Dynamic burned-in mobile captions** rendered directly per frame with high-contrast pill, Telugu Unicode support (`NotoSansTelugu`), **keyword highlighting**, **speaker-colored badge**, **4 subtitle styles** (`educational`, `comedy`, `word_emphasis`, `character_dialogue`), and larger syntax-highlighted code panels. |
| **Weak ending / missing punchline** | Branding card appeared directly after generic summary. | Mandatory **punchline / key-takeaway scene** before the animated closing **Axisora Forge — Learn. Build. Laugh. Grow.** end screen. |
| **Weak creative QA & approval-first gate** | QA score only checked technical MP4 properties; approval did not record version hash or invalidate on edit; publishing allowed scheduling without explicit approval. | **Weighted 100-pt Technical + Creative QA** (Story 20, Animation 20, Audio 15, Scene Variety 15, Subtitle Readability 10, Technical 10, Branding & Ending 10; threshold **80/100** + critical hard blocks). **Strict Approval-First Lock**: new `video_approvals` table storing `video_version_hash`, `metadata_hash`, approver, timestamp, status (`approved`, `rejected`, `changes_requested`). Editing script/scene/metadata or re-rendering **auto-invalidates** approval. Publishing strictly blocked until active approval matches current hashes. |

## 3. Risks & Mitigations
- **Render time**: Full 30fps CairoSVG per frame in Python would be slow. **Mitigation**: Pre-render reusable background + static code panel once per scene, composite articulated character sprite frames at **10–12 FPS animation cadence** (using fast vector→cached layer sprites + PIL affine transforms), then encode smooth 30 FPS H.264 with FFmpeg camera motion/transitions (`zoom`, `pan`, `shake`, `fade`). Keeps a 55s 1080×1920 animated cartoon episode rendering in ~25–60s on CPU!
- **₹1,000/month budget**: 100% of animation, SVG rigging, lip-sync envelope extraction, subtitle burn-in, SFX, BGM, and FFmpeg rendering runs locally at **₹0/video**. Paid LLM/TTS adapters remain strictly optional and hard-capped by `budget.py`.
- **Database safety**: Additive Alembic migration `0002_video_quality_upgrade.py` preserves all existing topics, scripts, scenes, videos, users, and audit history.
