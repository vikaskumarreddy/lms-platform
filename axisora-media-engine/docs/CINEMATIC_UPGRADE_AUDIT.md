# Axisora Forge — Cinematic 3D Animation, Hook-First & Cover Upgrade Audit

## 1. Existing Architecture Findings
Current stack in `axisora-media-engine/`:
- **Frontend:** Angular 17 standalone components behind Nginx (`http://localhost:4200`).
- **Backend:** FastAPI + SQLAlchemy 2.0 + Alembic (`0002_video_quality_upgrade`) + PostgreSQL 16 (29 tables).
- **Queue/Render:** Redis 7 + RQ (`worker-jobs`, `worker-render` with FFmpeg, CairoSVG, Pillow, Noto Telugu fonts, `edge-tts==7.4.2`).
- **Existing Video #5 (`reels_9x16.mp4`):** 55.09s, 1080×1920, 30 fps, H.264/AAC, real neural AI voices (`edge-tts==7.4.2`).

## 2. Specific Problems Identified in Reference Video (`reels_9x16 (1).mp4`)
1. **Flat 2D vector characters:** Simple geometric shapes lack human proportions, realistic eyes/hair/skin/clothing texture, shadows, and cinematic depth.
2. **Slow happy opening:** Starts with *"Finally! Friday 6 PM"* instead of immediately dropping viewers into the production crash crisis.
3. **Empty background panels:** Server racks and office window rectangles read as flat decorative shapes.
4. **No rewind/flashback storytelling beat:** Missing the `0–3s crisis → 3–6s curiosity → 6–9s rewind` viral retention loop.
5. **Small code panels:** Single-font code cards need larger red-vs-green diff highlighting optimized for phone viewing.
6. **Long outro:** Ending branding card lingered too long; should be ~2.5–3.5s punchy sign-off.
7. **Missing separate cover artwork:** No dedicated `1080×1920` Instagram Reel cover or `1280×720` YouTube thumbnail with editable headline concepts.
8. **No single-scene rerender API:** Modifying one scene required re-rendering the entire video.

## 3. Cinematic Upgrade Design (Budget: ₹0 / Video Runtime Cost)
- **Reusable 3D Animated Cast (`backend/app/assets/cast/`):** Generate cinema-grade, original, stylized-realistic 3D animated character PNGs **once** (no copyrighted characters), alpha-matted with clean border flood-fill and persisted as reusable versioned character profiles. Every episode reuses them at **₹0/video**!
- **Reusable Cinematic 3D Sets (`backend/app/assets/sets/`):** Rich depth-of-field lit environments (Indian IT office dusk/alert, dramatic red server room, recovered green server room, developer workstation).
- **Motion, Lip-Sync & Camera:** Layer cinematic 3D characters inside 3D environments with breathing motion, speech-reactive pulse/glow, recoil shake, guilty hand-raise/jump/slide choreography, dynamic rim lighting, ground shadows, **VHS freeze-frame & rewind transition**, and crisp burned-in mobile captions + large red/green code diffs.
- **Hook-First Engine (`hook_engine.py`):** Internally creates 3+ ranked hooks across 8 hook styles; opens directly at the crisis (`0–3s`).
- **Cover & Thumbnail Engine (`cover_engine.py`):** Generates **3 distinct concepts** for BOTH `1080×1920` Reel Covers (with 1:1/4:5 profile-grid safe-area preview) AND `1280×720` YouTube Thumbnails, persisted in `video_covers` with editable headlines and exports.
- **Single-Scene Retry (`rerender_single_scene`):** Re-synthesizes and re-encodes only the target scene clip, re-concats with FFmpeg `-c copy` in seconds, and auto-invalidates prior approval via version hash.
- **Part 15 Weighted QA Rubric:** Hook (20%), Character Realism & Animation (20%), Story Continuity (15%), Scene Composition (15%), Audio (10%), Subtitles (10%), Branding & Ending (5%), Cover & Thumbnail (5%) — 80/100 threshold + critical blocks.

## 4. Cost Analysis
| Asset / Stage | Ongoing Cost per Video | Notes |
|---|---|---|
| 3D Cast & Sets (one-time reusable library) | **₹0** | Persisted studio assets reused across every episode. |
| AI Voices (`edge-tts==7.4.2`, en-IN & te-IN) | **₹0** | Optional paid SLA: Azure Speech (`centralindia`) guarded by ₹1,000/mo hard cap. |
| Local FFmpeg + PIL compositing + Covers + QA | **₹0** | Runs locally on `worker-render`. |
| LLM Script/Hook Generation | **₹0** (free tier) or capped | Optional `GEMINI_API_KEY` / `GROQ_API_KEY`; hard cap enforced by `budget.py`. |
