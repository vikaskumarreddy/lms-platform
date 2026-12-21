"""Hook-First Storytelling Engine: generates and scores 3+ hook candidates across 8 styles."""
from typing import Any, Optional

from app.models.content import Script

HOOK_STYLES = [
    "problem_first",
    "unexpected_incident",
    "funny_reaction",
    "before_after",
    "common_mistake",
    "question_based",
    "dramatic_failure",
    "office_situation",
]


def _score_hook(hook_text: str, style: str, has_visual_crisis: bool = True, curiosity: bool = True) -> dict[str, Any]:
    tl = (hook_text or "").lower()
    clarity = 90.0 if len(hook_text) <= 95 else 72.0
    curiosity_score = 92.0 if ("?" in hook_text or curiosity or any(k in tl for k in ("why", "how", "evaru", "ela", "one small"))) else 68.0
    emotion = 94.0 if any(k in tl for k in ("ayyo", "down", "crash", "error", "alert", "panic", "fail", "destroy", "friday")) else 74.0
    visual_potential = 95.0 if has_visual_crisis else 70.0
    relevance = 92.0 if style in ("problem_first", "dramatic_failure", "unexpected_incident", "common_mistake", "office_situation") else 84.0
    audience_fit = 93.0
    accuracy = 92.0
    total = round(
        clarity * 0.16 + curiosity_score * 0.18 + emotion * 0.18
        + visual_potential * 0.18 + relevance * 0.12 + audience_fit * 0.10 + accuracy * 0.08,
        1,
    )
    return {
        "total": total,
        "clarity": clarity,
        "curiosity": curiosity_score,
        "emotion": emotion,
        "visual_potential": visual_potential,
        "relevance": relevance,
        "audience_fit": audience_fit,
        "accuracy": accuracy,
    }


def generate_hook_candidates(script: Script, preferred_style: Optional[str] = None) -> list[dict[str, Any]]:
    """Generate 3 distinct, non-clickbait, story-accurate opening hook candidates
    ranked by immediate scroll-stopping clarity, curiosity, emotion, and visual potential.
    """
    title = (script.title or "Production Failure").strip()
    is_te = script.language in ("telugu-english", "telugu")
    pref = (preferred_style or script.hook_style or "problem_first").lower()

    if "friday" in title.lower() or "prod" in title.lower() or "deploy" in title.lower() or "config" in title.lower():
        raw = [
            {
                "style": "problem_first",
                "label": "Crisis First (Recommended)",
                "headline": "ONE SMALL CHANGE. PRODUCTION DOWN!",
                "opening_dialogue": "Ayyo! Production down ayipoyindi!" if is_te else "Oh no! Production just went completely down!",
                "curiosity_line": "Friday evening deploy chesindi evaru?" if is_te else "Who deployed on Friday evening?",
                "rewind_line": "Let's see how one small change destroyed his weekend.",
                "visual_direction": "Red flashing server room, close-up shocked Junior Developer clutching head.",
                "sfx": "dramatic_hit",
            },
            {
                "style": "question_based",
                "label": "Curiosity Question",
                "headline": "WHY DID PROD CRASH?",
                "opening_dialogue": "Code 100% correct... mari production enduku start avvaledu?" if is_te else "The code compiled fine — so why did production crash?",
                "curiosity_line": "One missing line destroyed Friday evening!",
                "rewind_line": "Rewind to 5:58 PM before the deploy.",
                "visual_direction": "Split monitor showing green local build vs red production alert.",
                "sfx": "notification_alert",
            },
            {
                "style": "funny_reaction",
                "label": "Guilty Confession Comedy",
                "headline": "WHO PUSHED ON FRIDAY?",
                "opening_dialogue": "Senior: Friday 6 PM deploy chesindi evaru?" if is_te else "Senior: Who pushed to production at 6 PM Friday?",
                "curiosity_line": "Junior slowly raises his hand while sweating!",
                "rewind_line": "Here is what actually went wrong ten minutes earlier.",
                "visual_direction": "Two-shot office confrontation with nervous guilty hand-raise.",
                "sfx": "surprise_gasp",
            },
        ]
    else:
        short = title.split("|")[0].strip()[:58]
        raw = [
            {
                "style": "problem_first",
                "label": "Problem-First Crisis",
                "headline": short.upper()[:38],
                "opening_dialogue": f"Ayyo! {short} lo pedda twist vachindi!" if is_te else f"Stop! {short} just broke everything!",
                "curiosity_line": "Idi real production lo ela jarugutundo chuddam." if is_te else "Here is why this happens in real production.",
                "rewind_line": "Let's rewind and break it down step by step.",
                "visual_direction": "Shocked close-up with glowing alert overlay.",
                "sfx": "dramatic_hit",
            },
            {
                "style": "common_mistake",
                "label": "Common Developer Mistake",
                "headline": "STOP MAKING THIS MISTAKE!",
                "opening_dialogue": "90% freshers ee okka mistake chestaru!" if is_te else "Most developers miss this one critical detail!",
                "curiosity_line": f"Especially when working with {short[:30]}.",
                "rewind_line": "Watch what happens under the hood.",
                "visual_direction": "Red warning stamp over code panel.",
                "sfx": "error_buzz",
            },
            {
                "style": "question_based",
                "label": "Curiosity Question",
                "headline": "HOW DOES THIS REALLY WORK?",
                "opening_dialogue": f"{short} venakala real engineering secret enti?" if is_te else f"What really happens behind {short}?",
                "curiosity_line": "60 seconds lo crystal clear ga ardham chesukundam.",
                "rewind_line": "Start from the exact moment the request fires.",
                "visual_direction": "Dramatic zoom into architecture flow.",
                "sfx": "whoosh",
            },
        ]

    candidates = []
    for idx, item in enumerate(raw):
        scores = _score_hook(item["opening_dialogue"], item["style"], has_visual_crisis=True, curiosity=True)
        # Small tie-break bonus if matching user's preferred style
        if item["style"] == pref:
            scores["total"] = round(min(99.0, scores["total"] + 2.0), 1)
        candidates.append({"index": idx, **item, "scores": scores, "score_total": scores["total"]})

    candidates.sort(key=lambda c: c["score_total"], reverse=True)
    for i, c in enumerate(candidates):
        c["index"] = i
        c["is_recommended"] = (i == 0)
    return candidates
