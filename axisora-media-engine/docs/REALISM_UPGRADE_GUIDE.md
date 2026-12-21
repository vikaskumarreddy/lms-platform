# Realism & Lip-Sync Upgrade Guide — Axisora Forge Media Engine

This guide explains how our **₹0.00/video local cinematic facial rig** works today, what it intentionally does **not** pretend to do, and the exact optional adapter path if you later want neural talking-head or full 3D skeletal video rendering.

---

## 1. Current Local Production Engine (₹0.00 / video, CPU-only)

Implemented in `backend/app/services/facial_rig.py`, `backend/app/services/visual_engine.py`, `backend/app/services/lip_sync.py`, and `backend/app/services/video_engine.py`:

| Layer | Technique | Real Benefit |
|---|---|---|
| **Lip-sync driving** | Audio RMS energy envelope from synthesized `edge-tts==7.4.2` dialogue WAV (`mouth_shape_at`) | Real syllable timing synced to actual generated voiceover |
| **Human mouth animation** | Pixel-calibrated Gaussian bilinear lip/jaw warp directly on real 3D CGI cutouts (`base_open=True` pinches shut on silence; `base_open=False` parts lips along exact smile angle with tapered inner occlusion, ivory teeth edge & soft tongue) | Preserves real skin pores, beard stubble, lighting & 3D shading |
| **Natural eyelid blinking** | Smooth ~0.22 s sweeping upper-eyelid curve (`0.55 → 1.0 → 0.45 → 0.0`) every ~3.2–3.7 s, staggered per character, luminance-masked to protect glasses frames | Eliminates stiff "staring" mannequin feel |
| **Bot expressions & siren** | Luminance-weighted LED mouth glow pulse, feathered ellipse blink, and continuous sinusoidal red beacon flash | Keeps Angry Compiler & Production Server alive in every beat |
| **Edge defringing & rim light** | Cached 1–2 px white-halo cleanup + scene-matched ambient bounce & directional rim lighting (`office`, `alert`, `recovery`) | Characters sit inside the 3D set instead of looking pasted |
| **2.5D motion & finishing** | Oversized background parallax drift opposite foreground sway, cubic ease-out entrances (`walk`/`run`), continuous breathing, syllable-synced head micro-nods, `anim_fps=15` (output `30 fps` H.264), and subtle film contrast + ultra-fine grain (`eq`, `noise`) | Noticeably smoother, filmic motion instead of plastic AI slideshow cuts |

### Honest Current Limitations
- **Not phoneme-level (`viseme`) lip-sync:** Mouth openness tracks real audio amplitude (`closed`, `slight`, `open`, `wide`, `surprise`) rather than exact `p/b/m`, `f/v`, `oo`, or `ee` visemes.
- **Cutout-based upper-body acting:** Hands, shoulders, and torsos move via whole-cutout transforms (recoil, breath, tilt, walk ease-out, micro-nods) and expression pose switching (`shocked` ↔ `guilty`, `calm` ↔ `explaining`) — not full 3D skeletal arm/finger articulation.
- **No dynamic gaze tracking or head-turn yaw:** Eyes blink and stay focused in the pose direction.

---

## 2. Optional Future Upgrade Paths (Adapter-Ready)

Because `visual_engine.py` isolates frame generation behind `load_character_visual()` and `animate_3d_cast_frame()`, you can later plug in any of the following without rewriting scripts, audio, QA, covers, or Approval-First publishing:

### Option A: Open-Source Local GPU Neural Rig (Best quality/cost if you have an NVIDIA GPU)
- **LivePortrait / EchoMimic / Hallo / SadTalker:** Drives head pose, eyebrows, blinks, and full phoneme-accurate mouth motion from a single 3D portrait + our `scene_XX.wav`.
- **Hardware needed:** NVIDIA GPU with ≥ 8–12 GB VRAM (slow on CPU-only Docker).
- **Cost:** **₹0 / video** API cost (only electricity / GPU instance cost if cloud-hosted).
- **Watch out for:** Glasses reflections and exaggerated stylized 3D proportions; always verify likeness on `senior-dev` and `junior-java-dev` first.

### Option B: Audio-Aligned Phoneme Visemes (CPU-friendly upgrade)
- Pair `edge-tts` word boundary metadata or **Rhubarb Lip Sync** (open-source CLI, ~50 MB) to map dialogue WAV directly into Preston Blair 9-viseme shapes (`A-H`, `X`), then drive wider/rounded horizontal lip warps inside `facial_rig.py`.
- **Cost:** **₹0 / video**, runs easily on CPU.

### Option C: Paid Cloud Talking-Head / Video APIs (Only if budget increases)
- Providers like **Hedra**, **HeyGen**, **D-ID**, or **Kling / Runway** produce fluid full-body/lip-synced clips, **but** typically cost ₹15–₹120+ per 50–60 s video (exceeding the ₹1,000/month cap after ~8–60 videos).
- Under the locked **₹1,000/month hard cap**, paid text-to-video APIs remain **disabled by default** and must only be enabled with explicit admin credentials and budget verification.
