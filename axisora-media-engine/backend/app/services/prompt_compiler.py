"""Dense Chronological Prompt Compiler (Free open-model optimized).

Translates every Axisora Forge storyboard scene into a structured, high-adherence
`dense_chronological_caption` prompt matching the exact realism rules:
  1. Strict 1-based reference ordering (`Image 1`, `Image 2`, ...) matching uploaded sheets.
  2. Look preset control — default `handheld_phone` (slight organic camera shake + sharp deep-focus
     background to eliminate glossy synthetic AI look!).
  3. Directed chronological action beats (0-1.5s -> 1.5-3.5s -> end).
  4. `@shotN` cross-clip voice lock + `continue from last frame` chaining instructions.
  5. Strong negative prompt preventing morphing, extra fingers, duplicate faces, and text glitches.
"""
from typing import Optional

from app.models.filmmaker import ReferenceSheet

LOOK_PRESETS: dict[str, dict[str, str]] = {
    "handheld_phone": {
        "label": "Handheld Phone (Most Realistic / Anti-AI)",
        "style": (
            "Raw natural handheld smartphone video footage, subtle organic micro-camera shake, "
            "deep focus with sharp detailed background (avoid heavy artificial bokeh), "
            "realistic ambient lighting, natural skin pores, unpolished candid acting, no glossy commercial grading."
        ),
        "neg": "glossy CGI sheen, heavy bokeh blur, plastic skin, overly symmetric studio light, slow motion",
    },
    "cinematic_3d": {
        "label": "Cinematic 3D Animated Short (Axisora Cast)",
        "style": (
            "High-end stylized 3D animated film shot, rich subsurface skin shading, expressive eyes and eyebrows, "
            "natural cloth folds, dynamic rim lighting matching the set, smooth 24fps filmic motion."
        ),
        "neg": "flat 2D cartoon, static PNG, stiff jaw, floating silhouette, white cutout halo, low-poly",
    },
    "cinematic_film": {
        "label": "Cinematic 35mm Live-Action",
        "style": (
            "35mm cinema lens live-action shot, fine natural film grain, practical monitor & tungsten lighting, "
            "authentic micro-expressions, steady dolly or subtle handheld breathing."
        ),
        "neg": "artificial neon wash, waxy airbrushed face, cartoonish exaggeration, flickering geometry",
    },
}

BASE_NEGATIVE = (
    "blurry, distorted face, changing outfit, inconsistent hair, extra fingers, mutated hands, "
    "duplicate people, random text overlays, subtitles baked into frame, watermarks, abrupt jump morph, silent lip freeze"
)


def compile_shot_prompt(
    title: str,
    duration_sec: float,
    look_preset: str,
    aspect_ratio: str,
    lighting_mood: str,
    camera_direction: str,
    action_beats: str,
    dialogue_text: str,
    speaker_name: str,
    ordered_sheets: list[ReferenceSheet],
    reference_indices: list[int],
    voice_ref_shot_order: Optional[int] = None,
    chain_from_last_frame: bool = False,
) -> tuple[str, str]:
    """Return (dense_chronological_caption, negative_prompt) tuned for Wan 2.2 / LTX-Video / LivePortrait."""
    look = LOOK_PRESETS.get(look_preset, LOOK_PRESETS["handheld_phone"])
    dur = max(2.0, round(float(duration_sec), 1))
    mid = round(dur * 0.45, 1)

    lines: list[str] = []

    # 1. Cross-clip @ reference tags FIRST (same trick as tutorial!)
    if chain_from_last_frame and voice_ref_shot_order:
        lines.append(f"@shot{voice_ref_shot_order} CONTINUE seamlessly from the exact last frame of Shot {voice_ref_shot_order}. Keep identical room geometry, lighting, outfits, and positions.")
    elif chain_from_last_frame and len(lines) == 0:
        lines.append("CONTINUE seamlessly from the previous shot's exact last frame, preserving lighting and character posture.")
    if voice_ref_shot_order:
        lines.append(f"VOICE LOCK: Use the exact same speaking voice timbre, accent, and pitch established in @shot{voice_ref_shot_order}.")

    # 2. Strict ordered Reference Sheet mapping (1-based index!)
    ref_parts = []
    for idx_1based in reference_indices:
        if 1 <= idx_1based <= len(ordered_sheets):
            sh = ordered_sheets[idx_1based - 1]
            role_note = "single-face + outfit lock" if sh.kind == "character" else ("exact count/no-text prop" if sh.kind == "prop" else "empty location & lighting lock")
            ref_parts.append(f"Image {idx_1based} = {sh.name} ({sh.kind}, {role_note})")
    if ref_parts:
        lines.append("REFERENCES (STRICT ORDER): " + "; ".join(ref_parts) + ".")

    # 3. Shot header & anti-AI look
    lines.append(f"SHOT: {title} | FORMAT: {aspect_ratio} | DURATION: {dur}s | LIGHTING: {lighting_mood}.")
    lines.append(f"STYLE: {look['style']}")
    lines.append(f"CAMERA: {camera_direction.replace('_', ' ')}.")

    # 4. Dense Chronological Action Timeline
    beats = (action_beats or "Natural reactive posture, realistic eye blinks, head micro-movement, expressive hands.").strip()
    lines.append(f"[0.0s–{mid}s] Establish framing immediately in motion; {beats}")
    if dialogue_text.strip():
        lines.append(
            f"[{mid}s–{dur}s] {speaker_name or 'Main character'} speaks naturally with exact lip synchronization and matching facial emotion: "
            f"\"{dialogue_text.strip()}\" — listening characters react subtly with nods and blinking."
        )
    else:
        lines.append(f"[{mid}s–{dur}s] Hold natural reaction beat with subtle breathing and environmental motion until clean cut.")

    lines.append("AUDIO CUES: Clear close-mic natural voice, subtle room tone matching location, no overpowered music, no robotic cadence.")
    negative = f"{BASE_NEGATIVE}, {look['neg']}"
    return "\n".join(lines), negative
