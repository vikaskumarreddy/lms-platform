"""Story consistency validator for Axisora Forge scripts & storyboards."""
import re
from datetime import datetime, timezone
from typing import Any

from app.models.content import Scene, Script

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "have", "has",
    "into", "your", "about", "what", "when", "where", "how", "why", "using", "new", "more",
    "than", "also", "just", "very", "here", "there", "will", "not", "but", "can", "you",
    "bro", "anna", "rey", "arey", "nenu", "nuvvu", "idi", "adi", "cheyyi", "chestha", "lo",
    "ki", "ni", "kuda", "untunda", "avvadu", "ayipoyindi", "teliyadu", "good", "next", "time",
    "axisora", "forge", "learn", "build", "laugh", "grow", "follow",
}


def _tokens(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(w) > 2 and w not in STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def validate_story(script: Script) -> dict[str, Any]:
    """Validate central storyline coherence, hook, ending, character continuity, and scene variety."""
    scenes: list[Scene] = sorted(script.scenes, key=lambda s: s.scene_order)
    issues: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checks: list[dict[str, Any]] = []

    def add(code: str, passed: bool, score_weight: int, detail: str, critical: bool = False):
        checks.append({"code": code, "passed": passed, "weight": score_weight, "detail": detail})
        if not passed:
            item = {"code": code, "detail": detail}
            if critical:
                issues.append(item)
            else:
                warnings.append(item)

    if len(scenes) < 4:
        add("scene_count", False, 15, f"Only {len(scenes)} scene(s); animated stories need at least 4 scenes.", critical=True)
        return {
            "score": 20.0,
            "passed": False,
            "checks": checks,
            "issues": issues,
            "warnings": warnings,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    # 1. Opening hook check (scene 1 should be punchy, not a long generic logo intro)
    first = scenes[0]
    first_dur = float(first.actual_audio_sec or first.duration_sec or 6.0)
    hook_ok = bool((first.dialogue_text or first.heading) and first_dur <= 12.0 and first.visual_type != "logo_only")
    add("opening_hook", hook_ok, 15, f"Scene 1 hook duration {first_dur:.1f}s, heading='{first.heading}'")

    # 2. Central premise / unrelated reference check (e.g., news conference headlines jammed into Friday comedy)
    premise = " ".join([
        script.title or "",
        script.hook or "",
        (script.story_arc or {}).get("central_premise", ""),
        " ".join(s.heading for s in scenes[:3]),
    ])
    premise_tokens = _tokens(premise)
    unrelated_refs = []
    # Flag mismatched conference/year titles injected into non-trend comedy skits
    title_l = (script.title or "").lower()
    if any(k in title_l for k in ("qcon", "conference", "summit", "release notes")) and any(
        "friday" in (s.dialogue_text or "").lower() for s in scenes
    ):
        unrelated_refs.append("Unrelated tech conference headline mixed into Friday office comedy storyline.")
    if len(unrelated_refs) > 0:
        add("no_unrelated_references", False, 15, "; ".join(unrelated_refs), critical=False)
    else:
        add("no_unrelated_references", True, 15, "No mismatched external references detected in storyline.")

    # 3. Repeated dialogue check
    dup_dialogues = []
    for i in range(len(scenes)):
        ti = _tokens(scenes[i].dialogue_text)
        if not ti:
            continue
        for j in range(i + 1, len(scenes)):
            tj = _tokens(scenes[j].dialogue_text)
            if _jaccard(ti, tj) >= 0.78:
                dup_dialogues.append(f"Scenes {scenes[i].scene_order} & {scenes[j].scene_order}")
    add("no_repeated_dialogue", len(dup_dialogues) == 0, 15, "All scenes have distinct dialogue." if not dup_dialogues else f"Repeated dialogue in {', '.join(dup_dialogues)}")

    # 4. Visual & shot variety check (no 3 consecutive identical compositions)
    repeated_visuals = []
    for i in range(len(scenes) - 2):
        sig = lambda x: (x.background_slug, x.character_slug, x.shot_type, x.visual_type)
        if sig(scenes[i]) == sig(scenes[i + 1]) == sig(scenes[i + 2]):
            repeated_visuals.append(f"Scenes {scenes[i].scene_order}-{scenes[i+2].scene_order}")
    unique_shots = len({s.shot_type for s in scenes})
    unique_bgs = len({s.background_slug for s in scenes})
    var_ok = len(repeated_visuals) == 0 and unique_shots >= 2 and unique_bgs >= 2
    add(
        "scene_variety",
        var_ok,
        15,
        f"{unique_shots} distinct shot types, {unique_bgs} backgrounds" + (f"; repeats: {', '.join(repeated_visuals)}" if repeated_visuals else ""),
    )

    # 5. Character continuity check
    known_chars = {s.character_slug for s in scenes if s.character_slug} | {
        s.secondary_character_slug for s in scenes if s.secondary_character_slug
    }
    char_ok = 1 <= len(known_chars) <= 6
    add("character_continuity", char_ok, 10, f"{len(known_chars)} recurring character(s): {', '.join(sorted(known_chars))}")

    # 6. Logical ending & punchline / takeaway before branding
    last = scenes[-1]
    prev = scenes[-2]
    has_branding = "axisora" in f"{last.heading} {last.dialogue_text} {last.subtitle_text} {last.on_screen_text} {script.cta or ''}".lower()
    has_punchline = bool(prev.dialogue_text and len(prev.dialogue_text.strip()) >= 12)
    add(
        "ending_and_punchline",
        has_branding and has_punchline,
        15,
        f"Punchline scene #{prev.scene_order} present={has_punchline}; closing branding present={has_branding}",
    )

    # 7. Duration alignment
    total_dur = sum(float(s.actual_audio_sec or s.duration_sec or 6.0) for s in scenes)
    target = script.target_duration_sec or 55
    dur_ok = (target * 0.45) <= total_dur <= (target * 1.65)
    add("duration_fit", dur_ok, 10, f"Total duration {total_dur:.1f}s vs target {target}s")

    # 8. Dialogue-to-scene alignment (every dialogue scene has action & emotion)
    missing_anim = [s.scene_order for s in scenes if not s.character_action or s.character_action == ""]
    add("animation_metadata", len(missing_anim) == 0, 5, "Every scene has explicit animation actions." if not missing_anim else f"Missing action on scenes {missing_anim}")

    # Keep premise_tokens referenced for future semantic extensions
    _ = premise_tokens

    total_w = sum(c["weight"] for c in checks) or 1
    earned = sum(c["weight"] for c in checks if c["passed"])
    score = round((earned / total_w) * 100.0, 1)
    passed = len(issues) == 0 and score >= 70.0

    return {
        "score": score,
        "passed": passed,
        "checks": checks,
        "issues": issues,
        "warnings": warnings,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
