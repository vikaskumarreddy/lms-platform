import logging
import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.content import (
    Character,
    ContentCategory,
    Scene,
    Script,
    ScriptVersion,
    Series,
    Topic,
    VoiceProfile,
)
from app.services.ai_provider import generate_structured_json

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are the head comedy writer, sitcom director, and senior software educator for **Axisora Forge** ("Learn. Build. Laugh. Grow.").
Target audience: Indian engineering students, freshers, and IT developers (Hyderabad / Bengaluru culture) watching YouTube Shorts & Instagram Reels.

CORE STORYTELLING & COMEDY QUALITY BAR (WRITE LIKE A HIT SHORT FILM, NOT A SLIDE DECK!):
1. **ONE coherent real-life tech story** with **multi-character office banter** (Junior Dev panicking + Teammate/Friend reacting + calm deadpan Senior Tech Lead holding coffee!).
2. **NO single-speaker monologues!** Put 2–4 punchy rapid-fire lines inside `dialogue_lines` per scene (interruption, excuse, comeback, reaction, punchline!).
3. **LANGUAGE RULE (CRITICAL FOR REAL ACCENT):**
   - For `"telugu-english"` or `"telugu"`: write ALL Telugu dialogue words in **REAL NATIVE TELUGU UNICODE (తెలుగు లిపి)** using natural spoken Hyderabad/Andhra office slang (`"అరే!"`, `"ఏమైంది రా?"`, `"చిన్న technical issue"`, `"కాఫీ తాగడానికి ముందు నిన్ను తాగాలనిపిస్తుంది రా!"`, `"అంత ఈజీగా మర్చిపోదు!"`) and keep standard tech terms/commands in English (`merge conflict`, `git push --force`, `git reflog`, `HEAD`, `production`).
   - **NEVER** use Romanized Teluglish (`"ga"`, `"ra"`, `"lo"`, `"cheste"`, `"ayindi"`).
   - For `"english"`: crisp, witty Indian English sitcom banter.
4. **STRUCTURE — PROBLEM FIRST → IMMEDIATE COMPLETE SOLUTION (45–60s):**
   - **Scene 1 (0–6s, HOOK):** Open *immediately* inside the real problem/mistake with an iconic reaction + bold `on_screen_text` (e.g., `"3 DAYS OF CODE DELETED"`).
   - **Scene 2 (Immediate Root Cause & Warning):** Immediately explain *why* the naive panic command (`git push --force`, skipping secret rotation, deleting files blindly) makes it worse — and start the real fix right away!
   - **Scenes 3–5 (COMPLETE END-TO-END SOLUTION — NEVER HALF-BAKED!):**
     - **CRITICAL:** **NEVER** just mention one command (`"use git reset --soft HEAD~1"`) and stop! ALWAYS explain **what happens next** step-by-step until the issue is **100% resolved and verified**:
       - *Undo a bad commit:* `git reset --soft HEAD~1` (keeps changes staged) → **modify/fix the file** → `git add [file]` → `git commit -m "fix: ..."` → `git push --force-with-lease` (never raw `--force`, only on safe branch!).
       - *Leaked API key / secret pushed:* **Step 1 MUST be revoke & rotate the key IMMEDIATELY** in the provider dashboard (resetting Git does NOT un-leak a pushed secret!) → remove secret into `.env` + add to `.gitignore` → clean commit/history → push safely.
       - *Force-push deleted teammate code:* `git reflog` → `git show [sha]` → `git branch recovery-branch [sha]` → verify code → `git push origin recovery-branch`.
     - Every command shown in `code_snippet` MUST match the exact scenario (NEVER write `'Fixed typo'` when removing a leaked secret!).
   - **Final scene:** Memorable sitcom punchline + short Axisora Forge CTA.
5. **STRICT QUALITY RULES:**
   - **NEVER** include raw Markdown backticks (`` ` ``), `**`, or `__` inside `dialogue_lines`, `dialogue_text`, or `subtitle_text`! Write clean natural spoken text.
   - **ALWAYS** set `secondary_character_slug` whenever **two** characters speak inside the same scene (never leave one character alone while a second voice talks!).
   - **NEVER** include third-party URLs, website names, blog links, or copyrighted memes in prompts, `visual_instructions`, or dialogue.
   - **NEVER** use `<` or `>` characters in `metadata_pack.youtube_title` or `metadata_pack.description` (YouTube Data API rejects them with `invalidDescription`; use `[filename]` or `my-branch` instead!).
   - **NEVER** splice unrelated RSS headlines into a comedy plot.
   - **ONE concept per episode — NEVER** mix unrelated technologies (e.g. Docker + Spring Boot, MySQL + Git) into the same script.
   - `code_snippet`: 4–6 SHORT, complete, untruncated lines (keep every line ≤ 38 chars so it NEVER wraps mid-flag on a mobile screen!).
   - Return strictly valid JSON matching the exact schema requested.
"""


DIAGRAM_CODE_SYSTEM_PROMPT = """You are a world-class visual software engineering educator for **Axisora Forge** ("Learn. Build. Laugh. Grow."), crafting ultra-clear, zero-fluff animated explainer shorts (inspired by ByteByteGo & Fireship style).
Target audience: Indian engineering students, freshers, and backend developers watching YouTube Shorts & Instagram Reels.

CRITICAL FORMAT RULES (NO PERSONS ON SCREEN!):
1. **SINGLE CALM NARRATOR (`senior-dev`).** NO cartoon characters, NO office banter, NO multi-character skits, NO jokes distracting from the concept!
2. **ONE SINGLE CONCEPT PER EPISODE (STRICT!):**
   - **NEVER** mix unrelated technologies (e.g., NEVER mix Docker with Spring Boot, MySQL with Git, or Java basics with unrelated news headlines).
   - Every single scene MUST build directly on the exact topic title from start to finish.
3. **VISUAL-FIRST EXPLANATION:**
   - Every content scene (Scenes 1–5) MUST include a crisp, accurate, mobile-readable `code_snippet` or structured flow diagram!
   - For `diagram_only` tracks (Docker, MySQL/DB): use arrow flow lines (`A -> B -> C`), layer stacks, or `- bad` / `+ good` comparisons so our renderer draws animated step-by-step boxes & arrows!
   - For `code_focus` tracks (Java, Spring Boot): use clean, real, compilable, minimal code lines + expected output (`// Output: ...` or `- wrong` / `+ right`).
   - Keep EVERY `code_snippet` line **<= 34 characters** (4–7 lines per card) so it looks huge and crisp on a mobile screen!
4. **LANGUAGE RULE (CRITICAL FOR NATURAL VOICE):**
   - For `"telugu-english"` or `"telugu"`: write ALL Telugu words in **REAL NATIVE TELUGU UNICODE (తెలుగు లిపి)** using clear, calm mentor phrasing (`"సింపుల్ గా అర్థం చేసుకుందాం"`, `"ఇక్కడ అసలు magic జరుగుతుంది"`, `"ఇది never మర్చిపోకండి"`), while keeping ALL technical terms, keywords, commands, and annotations in English (`Docker`, `Container`, `JVM`, `SELECT`, `@RestController`, `Index`).
   - **NEVER** use Romanized Teluglish (`"ga"`, `"ra"`, `"lo"`, `"cheste"`).
   - For `"english"`: clear, crisp, natural Indian English teaching tone.
5. **COMPLETE END-TO-END 6-SCENE STRUCTURE (45–60s):**
   - Scene 1: Problem / Curiosity Hook (real bug or confusion + bold `on_screen_text`)
   - Scene 2: Big-Picture Mental Model / Visual Analogy (`visual_type: "diagram"`)
   - Scene 3: Step 1 — Core Concept / Syntax (`visual_type: "diagram"` or `"code"`)
   - Scene 4: Step 2 — Internal Execution / How It Works (`visual_type: "diagram"` or `"code"`)
   - Scene 5: Common Mistake vs Best Practice (`- wrong` / `+ right` comparison)
   - Scene 6: Crisp 1-line Key Takeaway & Axisora Forge CTA
6. **STRICT CLEANLINESS:**
   - **NEVER** put raw Markdown backticks (`` ` ``), `**`, or `__` in `dialogue_lines`, `dialogue_text`, or `subtitle_text`!
   - **NEVER** use `<` or `>` characters inside `metadata_pack.youtube_title` or `metadata_pack.description` (use `[name]` or `→` instead).
   - Return strictly valid JSON matching the requested schema.
"""

SPEAKER_ALIASES: dict[str, str] = {
    "junior": "junior-java-dev",
    "jr": "junior-java-dev",
    "junior-dev": "junior-java-dev",
    "junior_dev": "junior-java-dev",
    "junior-java-dev": "junior-java-dev",
    "senior": "senior-dev",
    "sr": "senior-dev",
    "lead": "senior-dev",
    "tech-lead": "senior-dev",
    "narrator": "senior-dev",
    "mentor": "senior-dev",
    "senior-dev": "senior-dev",
    "compiler": "angry-compiler",
    "angry-compiler": "angry-compiler",
    "javac": "angry-compiler",
    "dba": "dba-hero",
    "dba-hero": "dba-hero",
    "git": "git-conflict",
    "git-conflict": "git-conflict",
    "spring": "spring-boot-app",
    "spring-boot": "spring-boot-app",
    "spring-boot-app": "spring-boot-app",
    "server": "production-server",
    "prod": "production-server",
    "production-server": "production-server",
    "student": "eng-student",
    "eng-student": "eng-student",
    "interviewer": "interviewer",
    "hr": "interviewer",
    "cloud": "cloud-engineer",
    "cloud-engineer": "cloud-engineer",
}

DIAGRAM_ONLY_SLUGS = {"docker-visual", "mysql-basics"}
CODE_FOCUS_SLUGS = {"java-basics", "spring-boot-basics"}


def resolve_visual_mode(series: Optional[Series], category: Optional[ContentCategory] = None) -> str:
    """Determine rendering mode for a series/category:
    - 'diagram_only': zero persons on screen; full-center animated flow/table/layer diagrams
    - 'code_focus':   zero persons on screen; full-center large syntax-highlighted code editor
    - 'sitcom_cast':  multi-character animated cast (default for comedy & office memes)
    """
    if series:
        tpl = (series.prompt_template or "").lower()
        slug = (series.slug or "").lower()
        if "[visual_mode:diagram_only]" in tpl or slug in DIAGRAM_ONLY_SLUGS:
            return "diagram_only"
        if "[visual_mode:code_focus]" in tpl or slug in CODE_FOCUS_SLUGS:
            return "code_focus"
        if "[visual_mode:sitcom_cast]" in tpl or slug == "office-memes":
            return "sitcom_cast"
    if category and (category.slug or "").lower() == "developer-comedy":
        return "sitcom_cast"
    return "sitcom_cast"


def _normalize_speaker_slug(raw: str, valid_slugs: set[str], fallback: str = "senior-dev") -> str:
    key = (raw or "").strip().lower().replace("_", "-").replace(" ", "-")
    if key in valid_slugs:
        return key
    mapped = SPEAKER_ALIASES.get(key)
    if mapped and mapped in valid_slugs:
        return mapped
    for alias, target in SPEAKER_ALIASES.items():
        if alias in key and target in valid_slugs:
            return target
    return fallback if fallback in valid_slugs else (next(iter(valid_slugs), "senior-dev"))


def extract_episode_part(title: str) -> tuple[Optional[int], str]:
    """Parse episode part code like 'D01 — Why Docker?' -> (1, 'D01')."""
    t = (title or "").strip()
    m = re.search(r"\b(?:D|DAY|EP|PART|P)\s*0*(\d{1,3})\b", t, flags=re.IGNORECASE)
    if m:
        num = int(m.group(1))
        return num, f"D{num:02d}"
    return None, ""


def enrich_metadata_with_series(
    meta: dict[str, Any],
    topic_title: str,
    series: Optional[Series],
    category: Optional[ContentCategory],
) -> dict[str, Any]:
    """Always inject clean Series name + Part number into YouTube title, YouTube description,
    Instagram caption, hashtags & tags so episodes stay neatly numbered and organized!
    """
    out = dict(meta or {})
    part_num, ep_code = extract_episode_part(topic_title)
    series_name = series.name if series else (category.name if category else "Axisora Forge")
    series_slug = series.slug if series else "axisora-forge"
    part_tag = f"Part {part_num}" if part_num else ""
    header_line = f"{part_tag} | {series_name} Series" if part_tag else f"Series: {series_name}"
    next_line = f"Next: Part {part_num + 1} coming next in the {series_name} playlist!" if part_num else f"Follow the full {series_name} playlist!"

    yt_title = str(out.get("youtube_title") or topic_title).strip()
    if part_tag and part_tag.lower() not in yt_title.lower():
        clean_base = re.sub(r"^D\d{1,3}\s*[—–-]\s*", "", yt_title).strip()
        suffix = f" | {part_tag} | {series_name[:18]}"
        yt_title = f"{clean_base[:max(20, 96 - len(suffix))]}{suffix}"
    out["youtube_title"] = yt_title

    desc = str(out.get("description") or "").strip()
    if series_name.lower() not in desc.lower() or (part_tag and part_tag.lower() not in desc.lower()):
        desc = f"{header_line}\n{next_line}\n\n{desc}\n\nAxisora Forge — Learn. Build. Laugh. Grow."
    out["description"] = desc

    ig = str(out.get("instagram_caption") or "").strip()
    if series_name.lower() not in ig.lower() or (part_tag and part_tag.lower() not in ig.lower()):
        ig = f"{header_line}\n\n{ig}\n\nSave & follow @axisoraforge for {part_tag + ' → ' + f'Part {part_num + 1}' if part_num else 'more daily episodes'}!"
    out["instagram_caption"] = ig

    series_hash = "#" + re.sub(r"[^A-Za-z0-9]", "", series_name)
    hashes = list(out.get("hashtags") or [])
    for h in [series_hash, f"#Part{part_num}" if part_num else "", "#AxisoraForge"]:
        if h and h not in hashes:
            hashes.append(h)
    out["hashtags"] = hashes[:12]

    tags = list(out.get("tags") or [])
    for tg in [series_name.lower(), f"part {part_num}" if part_num else "", "axisora forge"]:
        if tg and tg not in tags:
            tags.append(tg)
    out["tags"] = tags[:25]

    out["series_name"] = series_name
    out["series_slug"] = series_slug
    out["part_number"] = part_num
    out["episode_code"] = ep_code
    return out


def _clean_spoken_text(text: str) -> str:
    return (text or "").replace("`", "").replace("**", "").replace("__", "").strip()


def _build_prompt(
    topic: Topic,
    category: Optional[ContentCategory],
    series: Optional[Series],
    language: str,
    target_duration_sec: int,
    characters: list[Character],
    visual_mode: str = "sitcom_cast",
) -> str:
    char_list = ", ".join([f"{c.slug} ({c.name}: {c.personality})" for c in characters])
    series_instr = series.prompt_template if series else "Create an original, hilarious, technically accurate Axisora Forge episode."
    facts_text = "\n".join(f"- {f}" for f in (topic.key_facts or [])) or f"- {topic.summary}"
    if visual_mode in ("diagram_only", "code_focus"):
        default_bg = series.default_background_slug if series else ("database-world" if "mysql" in (topic.title or "").lower() else "digital-tech")
        mode_label = "DIAGRAM-ONLY VISUAL EXPLAINER (NO PERSONS)" if visual_mode == "diagram_only" else "CODE-FOCUS VISUAL TUTORIAL (NO PERSONS)"
        return f"""Mode: {mode_label}
Series: {series.name if series else 'Axisora Forge Visual Track'}
Category: {category.name if category else 'Technology'}
Series instructions: {series_instr}
Topic title (STAY 100% ON THIS ONE CONCEPT!): {topic.title}
Topic summary: {topic.summary}
Verified key facts:
{facts_text}
Language: {language}
Target duration: {target_duration_sec} seconds (MANDATORY: EXACTLY 6 PROGRESSIVE SCENES!):
  Scene 1: Problem / Curiosity Hook (visual comparison or bug in `code_snippet`, bold `on_screen_text`)
  Scene 2: Big-Picture Mental Model (`visual_type: "diagram"`, arrow flow `A -> B -> C` in `code_snippet`)
  Scene 3: Step 1 — Core Concept or Syntax (`visual_type: "{'diagram' if visual_mode == 'diagram_only' else 'code'}"`, non-empty `code_snippet`)
  Scene 4: Step 2 — Internal Execution / How It Works (`visual_type: "{'diagram' if visual_mode == 'diagram_only' else 'code'}"`, non-empty `code_snippet`)
  Scene 5: Mistake vs Best Practice (`- bad` / `+ good` lines in `code_snippet`)
  Scene 6: Crisp Takeaway + Axisora Forge CTA
Use ONLY `character_slug: "senior-dev"` and `secondary_character_slug: ""` (voice narrator only — NO persons appear on screen!).
Use `background_slug` from: {default_bg}, digital-tech, developer-workstation, database-world, cloud-env.
Use AT LEAST 3 DIFFERENT `shot_type` / `camera_direction` values and 2 DIFFERENT `background_slug` values!
Keep EVERY line of `code_snippet` <= 34 characters (4–7 lines per card).
Include `"hook_candidates"` with 3 alternative opening hooks!
Available sound_effect: notification_alert, whoosh, pop, typing, ding, celebration, error_buzz, none

Return strictly valid JSON:
{{
  "title": "{topic.title[:90]}",
  "target_audience": "Indian engineering students, freshers & software developers",
  "content_objective": "Teach ONE concept visually and completely from zero to clarity",
  "hook": "Opening problem/curiosity line",
  "hook_candidates": [
    {{"style": "problem_first", "hook_line": "Alternative hook 1", "score": 92}},
    {{"style": "curiosity", "hook_line": "Alternative hook 2", "score": 89}},
    {{"style": "mistake", "hook_line": "Alternative hook 3", "score": 86}}
  ],
  "closing_statement": "One crisp memorable takeaway line",
  "cta": "Follow Axisora Forge for daily tech mastery!",
  "metadata_pack": {{
    "youtube_title": "SEO title under 90 chars (no < or >)",
    "instagram_caption": "Clean IG caption with line breaks and takeaway",
    "description": "YouTube description with exact steps/commands (no < or >)",
    "hashtags": ["#AxisoraForge", "#TeluguTech", "#CodingIndia"],
    "tags": ["keyword1", "keyword2"]
  }},
  "scenes": [
    {{
      "scene_order": 1,
      "heading": "Why This Matters",
      "on_screen_text": "SHORT BOLD HOOK",
      "description": "Visual description of diagram or code card",
      "visual_instructions": "Animated step-by-step boxes / code highlight",
      "background_slug": "{default_bg}",
      "character_slug": "senior-dev",
      "secondary_character_slug": "",
      "expression": "explaining",
      "emotion": "calm",
      "character_action": "explain",
      "shot_type": "code_closeup",
      "camera_direction": "zoom_in",
      "animation_preset": "zoom_in",
      "visual_type": "{'diagram' if visual_mode == 'diagram_only' else 'code'}",
      "code_snippet": "Client -> App -> DB\\n- Slow without fix\\n+ Fast with pattern",
      "dialogue_lines": [
        {{"speaker_id": "senior-dev", "text": "Clear spoken explanation in requested language", "emotion": "explaining", "pause_after_ms": 180}}
      ],
      "dialogue_text": "Same spoken explanation",
      "voice_instructions": "Clear calm confident mentor narrator",
      "sound_effect": "whoosh",
      "music_cue": "clean_tech_ambient",
      "subtitle_text": "Short punchy subtitle",
      "pause_after_ms": 180,
      "duration_sec": 8.0
    }}
  ]
}}"""

    return f"""Series: {series.name if series else 'Axisora Forge Original'}
Category: {category.name if category else 'Technology'}
Series instructions: {series_instr}
Topic title (STAY 100% ON THIS ONE CONCEPT — NEVER MIX UNRELATED TOPICS!): {topic.title}
Topic summary: {topic.summary}
Verified key facts:
{facts_text}
Language: {language}
Target duration: {target_duration_sec} seconds (MANDATORY: EXACTLY 6 DETAILED SCENES — NEVER compress into 3 scenes!):
  Scene 1: Problem Hook (instant disaster + bold on_screen_text)
  Scene 2: Root Cause & Why Naive Fix Fails (e.g., why --force or skipping key rotation destroys prod)
  Scene 3: Step 1 — First Real Command/Action & WHY it works (`visual_type: "terminal"` or `"code"`, non-empty `code_snippet`)
  Scene 4: Step 2 — Modify/Inspect/Verify File or Output (`visual_type: "code"` or `"terminal"`, non-empty `code_snippet`)
  Scene 5: Step 3 — Complete Final Fix & Safe Push/Verification (`visual_type: "terminal"`, non-empty `code_snippet`)
  Scene 6: Victory Reaction, Memorable Punchline & Axisora Forge CTA
Use AT LEAST 3 DIFFERENT `background_slug` values and 4 different `shot_type` / `camera_direction` values across the 6 scenes!
Include `"hook_candidates"` with 3 alternative opening hooks!
Available characters (use exact slug): {char_list}
Available backgrounds: dev-office, college-classroom, developer-workstation, server-room, prod-monitoring, interview-room, digital-tech
Available visual_type: character, code, diagram, terminal, browser, title_card
Available shot_type: wide_establishing, medium, closeup_reaction, dramatic_zoom, two_char, code_closeup
Available sound_effect: notification_alert, dramatic_hit, error_buzz, typing, whoosh, pop, laugh_sting, celebration, ding, none
Available expressions: neutral, happy, shocked, angry, thinking, confused, proud, panic, guilty

Return JSON with this exact structure (include rich multi-speaker `dialogue_lines` in every scene AND `image_prompt` describing a photorealistic 9:16 Indian IT office shot with consistent outfits & ZERO text/URLs!):
{{
  "title": "Catchy episode title",
  "target_audience": "Indian engineering students, freshers & software developers",
  "content_objective": "Entertain + teach one practical real-world engineering skill safely",
  "hook": "Opening scroll-stopping problem line",
  "hook_candidates": [
    {{"style": "problem_first", "hook_line": "Alternative hook 1", "score": 92}},
    {{"style": "curiosity", "hook_line": "Alternative hook 2", "score": 88}},
    {{"style": "funny_reaction", "hook_line": "Alternative hook 3", "score": 85}}
  ],
  "closing_statement": "Funny memorable punchline takeaway",
  "cta": "Follow Axisora Forge for more Tech Comedy!",
  "metadata_pack": {{
    "youtube_title": "SEO title under 90 chars",
    "instagram_caption": "Engaging IG caption with line breaks",
    "description": "YouTube description with exact commands/takeaways",
    "hashtags": ["#AxisoraForge", "#TeluguTech", "#TechComedy"],
    "tags": ["keyword1", "keyword2"]
  }},
  "scenes": [
    {{
      "scene_order": 1,
      "heading": "The Disaster",
      "on_screen_text": "3 DAYS OF CODE DELETED",
      "description": "Junior typing furiously, red error screen flashes, hands on head in panic.",
      "visual_instructions": "Candid cinematic 9:16 shot of panicked young Indian dev in navy shirt with glasses under red monitor glow at dusk IT office; NO text overlays, NO URLs.",
      "background_slug": "dev-office",
      "character_slug": "junior-java-dev",
      "secondary_character_slug": "",
      "expression": "shocked",
      "emotion": "panicked",
      "character_action": "panic",
      "shot_type": "closeup_reaction",
      "camera_direction": "zoom_in",
      "animation_preset": "zoom_in",
      "visual_type": "character",
      "code_snippet": "",
      "dialogue_lines": [
        {{"speaker_id": "junior-java-dev", "text": "Native Telugu Unicode + English tech term", "emotion": "panicked", "pause_after_ms": 180}},
        {{"speaker_id": "senior-dev", "text": "Sharp comeback or reaction line", "emotion": "sarcastic", "pause_after_ms": 220}}
      ],
      "dialogue_text": "Combined scene lines for fallback display",
      "voice_instructions": "Frantic comedic panic then deadpan calm",
      "sound_effect": "error_buzz",
      "music_cue": "tense_comedy_groove",
      "subtitle_text": "Short punchy subtitle",
      "pause_after_ms": 160,
      "duration_sec": 7.5
    }}
  ]
}}"""


def _offline_compose_script(
    topic: Topic,
    category: Optional[ContentCategory],
    series: Optional[Series],
    language: str,
    target_duration_sec: int,
    visual_mode: str = "sitcom_cast",
) -> dict[str, Any]:
    """Deterministic, high-quality, original Axisora Forge structured script composer
    used when no external LLM API key is configured. Clearly recorded as 'template'.
    """
    cat_slug = category.slug if category else "technology-trends"
    series_name = series.name if series else "Axisora Forge"
    short_title = topic.title[:70].strip()
    fact_line = (topic.key_facts[0] if topic.key_facts else topic.summary or short_title)[:180]
    fact_line_2 = (topic.key_facts[1] if len(topic.key_facts) > 1 else "Step by step clarity makes real-world engineering simple and reliable.")[:180]

    is_te_mode = language in ("telugu-english", "telugu")
    per_scene = max(4.0, round(target_duration_sec / 6.5, 1))

    if visual_mode in ("diagram_only", "code_focus"):
        bg_main = (series.default_background_slug if series else None) or ("database-world" if "mysql" in short_title.lower() else "digital-tech")
        vt = "diagram" if visual_mode == "diagram_only" else "code"
        if is_te_mode:
            d_lines = [
                ("ప్రధాన సమస్య", f"ఈరోజు concept: {short_title}. ఇది ఎందుకు ముఖ్యమో step-by-step visual గా చూద్దాం!"),
                ("Big Picture", f"{fact_line}"),
                ("Core Step 1", f"ముందు ఈ main flow ని గుర్తు పెట్టుకోండి: {short_title} ఎలా connect అవుతుందో చూడండి."),
                ("Core Step 2", f"{fact_line_2}"),
                ("Mistake vs Fix", "చాలా మంది చేసే common mistake ని avoid చేసి clean best practice follow అవ్వండి."),
                ("Key Takeaway", "మరిన్ని visual tech shorts కోసం Axisora Forge ను ఫాలో అవ్వండి!"),
            ]
        else:
            d_lines = [
                ("Why It Matters", f"Today's concept: {short_title}. Let's understand it visually step by step!"),
                ("Big Picture", fact_line),
                ("Core Step 1", f"First, trace how {short_title} works under the hood from input to output."),
                ("Core Step 2", fact_line_2),
                ("Mistake vs Fix", "Avoid the common beginner trap and always follow the clean production pattern."),
                ("Key Takeaway", "Learn. Build. Laugh. Grow. Follow Axisora Forge for daily tech mastery!"),
            ]
        scenes = [
            {"scene_order": 1, "heading": d_lines[0][0], "on_screen_text": short_title[:30].upper(), "description": "Visual problem hook card", "visual_instructions": "Bold diagram hook", "background_slug": bg_main, "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "explaining", "shot_type": "code_closeup", "camera_direction": "zoom_in", "animation_preset": "zoom_in", "visual_type": vt, "code_snippet": f"- Problem: Confusing setup\n+ Solution: {short_title[:24]}", "dialogue_text": d_lines[0][1], "voice_instructions": "calm clear hook", "sound_effect": "whoosh", "subtitle_text": d_lines[0][1], "pause_after_ms": 180, "duration_sec": per_scene},
            {"scene_order": 2, "heading": d_lines[1][0], "on_screen_text": "BIG PICTURE FLOW", "description": "Architecture flow diagram", "visual_instructions": "Stacked animated nodes", "background_slug": "digital-tech", "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "explaining", "shot_type": "medium", "camera_direction": "pan_up", "animation_preset": "slide_up", "visual_type": "diagram", "code_snippet": f"Input -> Core Engine -> Output\n{fact_line[:32]}", "dialogue_text": d_lines[1][1], "voice_instructions": "clear calm narrator", "sound_effect": "pop", "subtitle_text": d_lines[1][1], "pause_after_ms": 180, "duration_sec": per_scene},
            {"scene_order": 3, "heading": d_lines[2][0], "on_screen_text": "STEP 1 — CORE CONCEPT", "description": "Step 1 visual breakdown", "visual_instructions": "Focused visual card", "background_slug": bg_main, "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "explaining", "shot_type": "code_closeup", "camera_direction": "zoom_in", "animation_preset": "slide_left", "visual_type": vt, "code_snippet": f"// {series_name}\nStep 1 -> Define clearly\nStep 2 -> Execute safely\nStep 3 -> Verify output", "dialogue_text": d_lines[2][1], "voice_instructions": "clear mentor pace", "sound_effect": "typing", "subtitle_text": d_lines[2][1], "pause_after_ms": 180, "duration_sec": per_scene},
            {"scene_order": 4, "heading": d_lines[3][0], "on_screen_text": "HOW IT WORKS", "description": "Internal execution visual", "visual_instructions": "Highlighted execution flow", "background_slug": "developer-workstation", "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "explaining", "shot_type": "dramatic_zoom", "camera_direction": "zoom_out", "animation_preset": "bounce_in", "visual_type": "diagram", "code_snippet": f"Request -> Validate -> Process\nResult -> Reliable Response\n{fact_line_2[:32]}", "dialogue_text": d_lines[3][1], "voice_instructions": "clear authoritative pace", "sound_effect": "ding", "subtitle_text": d_lines[3][1], "pause_after_ms": 180, "duration_sec": per_scene},
            {"scene_order": 5, "heading": d_lines[4][0], "on_screen_text": "MISTAKE VS BEST PRACTICE", "description": "Before vs after comparison", "visual_instructions": "Red vs green comparison", "background_slug": bg_main, "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "explaining", "shot_type": "medium", "camera_direction": "zoom_in", "animation_preset": "slide_up", "visual_type": vt, "code_snippet": "- Wrong: Skip core checks\n- Result: Hard-to-debug bugs\n+ Right: Clean visual design\n+ Result: Fast & safe systems", "dialogue_text": d_lines[4][1], "voice_instructions": "clear encouraging tone", "sound_effect": "celebration", "subtitle_text": d_lines[4][1], "pause_after_ms": 180, "duration_sec": per_scene},
            {"scene_order": 6, "heading": d_lines[5][0], "on_screen_text": "REMEMBER THIS", "description": "Summary takeaway card", "visual_instructions": "Clean summary", "background_slug": "digital-tech", "character_slug": "senior-dev", "secondary_character_slug": "", "expression": "happy", "shot_type": "medium", "camera_direction": "fade_in", "animation_preset": "fade_in", "visual_type": "diagram", "code_snippet": f"Concept -> {short_title[:24]}\n+ Practice daily with Axisora", "dialogue_text": d_lines[5][1], "voice_instructions": "upbeat closing", "sound_effect": "pop", "subtitle_text": d_lines[5][1], "pause_after_ms": 160, "duration_sec": 3.5},
        ]
        full_dialogue = "\n".join(f"[senior-dev] {s['dialogue_text']}" for s in scenes)
        return {
            "title": f"{short_title} | {series_name}",
            "target_audience": category.target_audience if category else "Indian engineering students & developers",
            "content_objective": f"Explain '{short_title}' visually from zero to clarity.",
            "hook": scenes[0]["dialogue_text"],
            "full_dialogue": full_dialogue,
            "closing_statement": scenes[-2]["dialogue_text"],
            "cta": scenes[-1]["dialogue_text"],
            "metadata_pack": {
                "youtube_title": f"{short_title[:70]} | Axisora Forge #Shorts",
                "instagram_caption": f"{scenes[0]['dialogue_text']}\n\n{fact_line}\n\nFollow @axisoraforge — Learn. Build. Laugh. Grow.",
                "description": f"{topic.summary}\n\nKey takeaway: {fact_line_2}\n\nAxisora Forge — Learn. Build. Laugh. Grow.",
                "hashtags": ["#AxisoraForge", "#TeluguTech", "#CodingIndia", "#LearnBuildLaughGrow"],
                "tags": ["axisora forge", "telugu tech", series_name.lower()],
            },
            "scenes": scenes,
        }

    if cat_slug == "developer-comedy":
        # NEVER splice unrelated RSS news headlines into a Friday deploy comedy story!
        # Keep ONE coherent, genuinely relatable Indian developer comedy arc using native Telugu Unicode!
        bg = "server-room"
        if is_te_mode:
            lines = [
                ("PROD DOWN!", "అయ్యో! శుక్రవారం 6 PM కి చిన్న change push చేశా… production డౌన్ అయింది!"),
                ("Local Works!", "అన్నా! నా laptop లో సూపర్ గా run అయింది! Config అంతా correct అనుకున్నా!"),
                ("Compiler Fury", "ఆగు! Edge case మర్చిపోయావా? Rollback లేకుండా directly push చేస్తావా?"),
                ("Server Panic", "అలర్ట్! Server హీట్ అయిపోయింది! Slack messages నాన్‌స్టాప్!"),
                ("Senior Fix", "సింపుల్ రూల్ రా! Logs చెక్ చేసి missing config fix చెయ్ — Friday deploy మానేయ్!"),
                ("Axisora Forge", "కోడింగ్ నేర్చుకోండి, నవ్వండి, ఎదగండి! Axisora Forge ను ఫాలో అవ్వండి!"),
            ]
        else:
            lines = [
                ("PROD DOWN!", "Friday 6 PM. One tiny push. Production is completely down!"),
                ("Local Works!", "Senior, I swear it worked on my laptop ten minutes ago!"),
                ("Compiler Fury", "No edge-case test and zero rollback plan on a Friday evening?"),
                ("Server Panic", "Alert! Error 500 spike detected. Manager is typing on Slack!"),
                ("Senior Fix", "Check the logs, fix the missing config, and never deploy on Friday!"),
                ("Axisora Forge", "Learn, build, laugh, and grow. Follow Axisora Forge!"),
            ]
        scenes = [
            {
                "scene_order": 1,
                "heading": lines[0][0],
                "on_screen_text": "FRIDAY 6 PM. PROD DOWN!",
                "description": "Dramatic zoom-in on Junior Dev panicking in red server room.",
                "visual_instructions": "Bold hook banner + Junior Dev shocked.",
                "background_slug": bg,
                "character_slug": "junior-java-dev",
                "secondary_character_slug": "",
                "expression": "shocked",
                "shot_type": "closeup_reaction",
                "animation_preset": "zoom_in",
                "visual_type": "character",
                "code_snippet": "",
                "dialogue_text": lines[0][1],
                "voice_instructions": "panicked hook, fast pace",
                "sound_effect": "notification_alert",
                "subtitle_text": lines[0][1],
                "pause_after_ms": 90,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 2,
                "heading": lines[1][0],
                "on_screen_text": "IT WORKED LOCALLY!",
                "description": "Junior Dev nervously defending his quick push.",
                "visual_instructions": "Terminal card with clean untruncated git push command.",
                "background_slug": "dev-office",
                "character_slug": "junior-java-dev",
                "secondary_character_slug": "",
                "expression": "guilty",
                "shot_type": "medium",
                "animation_preset": "bounce_in",
                "visual_type": "code",
                "code_snippet": "# Friday 17:58 IST\ngit add application-prod.properties\ngit commit -m \"tiny friday fix\"\ngit push origin main --force",
                "dialogue_text": lines[1][1],
                "voice_instructions": "nervous, hopeful",
                "sound_effect": "typing",
                "subtitle_text": lines[1][1],
                "pause_after_ms": 100,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 3,
                "heading": lines[2][0],
                "on_screen_text": "BUILD FAILED!",
                "description": "Angry Compiler roars with red error log.",
                "visual_instructions": "Shake entrance, red terminal log.",
                "background_slug": "server-room",
                "character_slug": "angry-compiler",
                "secondary_character_slug": "",
                "expression": "angry",
                "shot_type": "dramatic_zoom",
                "animation_preset": "shake",
                "visual_type": "terminal",
                "code_snippet": "ERROR [PROD-500] Startup failed!\n- Missing: spring.datasource.url\nStatus: WEEKEND CANCELLED",
                "dialogue_text": lines[2][1],
                "voice_instructions": "stern comic anger",
                "sound_effect": "error_buzz",
                "subtitle_text": lines[2][1],
                "pause_after_ms": 100,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 4,
                "heading": lines[3][0],
                "on_screen_text": "SLACK EXPLODING!",
                "description": "Production Server panicking next to Junior Dev.",
                "visual_instructions": "Two-character panic framing.",
                "background_slug": "server-room",
                "character_slug": "production-server",
                "secondary_character_slug": "junior-java-dev",
                "expression": "panic",
                "shot_type": "two_char",
                "animation_preset": "slide_left",
                "visual_type": "character",
                "code_snippet": "",
                "dialogue_text": lines[3][1],
                "voice_instructions": "fast panicked energy",
                "sound_effect": "dramatic_hit",
                "subtitle_text": lines[3][1],
                "pause_after_ms": 100,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 5,
                "heading": lines[4][0],
                "on_screen_text": "FIX: CHECK LOGS FIRST!",
                "description": "Senior Developer calmly points to the missing config fix.",
                "visual_instructions": "Red-vs-green config diff card + calm mentor.",
                "background_slug": "dev-office",
                "character_slug": "senior-dev",
                "secondary_character_slug": "",
                "expression": "explaining",
                "shot_type": "medium",
                "animation_preset": "slide_up",
                "visual_type": "code",
                "code_snippet": "# application-prod.properties\n- spring.datasource.url=???  ERROR\n+ spring.datasource.url=jdbc:pg://prod\n+ status=ONLINE 200 OK",
                "dialogue_text": lines[4][1],
                "voice_instructions": "calm confident mentor",
                "sound_effect": "celebration",
                "subtitle_text": lines[4][1],
                "pause_after_ms": 120,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 6,
                "heading": lines[5][0],
                "on_screen_text": "",
                "description": "Crisp short Axisora Forge end card.",
                "visual_instructions": "Logo + tagline, no speaker badge.",
                "background_slug": "dev-office",
                "character_slug": "senior-dev",
                "secondary_character_slug": "",
                "expression": "happy",
                "shot_type": "medium",
                "animation_preset": "fade_in",
                "visual_type": "title_card",
                "code_snippet": "",
                "dialogue_text": lines[5][1],
                "voice_instructions": "upbeat sign-off",
                "sound_effect": "pop",
                "subtitle_text": "",
                "pause_after_ms": 100,
                "duration_sec": 3.0,
            },
        ]
    else:
        bg = "digital-tech" if cat_slug == "technology-trends" else ("interview-room" if cat_slug == "career-placement" else "developer-workstation")
        lead_char = "eng-student" if cat_slug == "career-placement" else "senior-dev"
        if is_te_mode:
            lines = [
                ("ప్రధాన ప్రశ్న", f"ఈరోజు topic: {short_title}. ఇది real-world లో ఎలా work అవుతుందో 45 seconds లో చూద్దాం!"),
                ("సులభమైన ఉదాహరణ", "రోజువారీ UPI payment లేదా railway ticket booking లాగా సింపుల్ గా ఆలోచించండి."),
                ("ముఖ్యమైన విషయం", fact_line),
                ("టెక్నికల్ బ్రేక్‌డౌన్", fact_line_2),
                ("గుర్తుంచుకోండి", "Interview లో definition కాదు — trade-offs మరియు architecture clarity ముఖ్యం!"),
                ("Axisora Forge", "మరిన్ని తెలుగు tech videos కోసం Axisora Forge ను ఫాలో అవ్వండి!"),
            ]
        else:
            lines = [
                ("The Hook", f"Here is why {short_title} matters in real-world software engineering."),
                ("Simple Analogy", "Think of it like a busy railway ticket counter handling thousands of requests at once."),
                ("Core Fact", fact_line),
                ("How It Works", fact_line_2),
                ("Pro Tip", "In interviews and real projects, focus on trade-offs, reliability, and clear design."),
                ("Axisora Forge", "Learn. Build. Laugh. Grow. Follow Axisora Forge for practical tech shorts!"),
            ]
        scenes = [
            {
                "scene_order": 1,
                "heading": lines[0][0],
                "description": "High-contrast Axisora Forge topic hook card.",
                "visual_instructions": "Animated headline card with brand accent.",
                "background_slug": bg,
                "character_slug": lead_char,
                "secondary_character_slug": "",
                "expression": "shocked",
                "animation_preset": "zoom_in",
                "visual_type": "title_card",
                "code_snippet": "",
                "dialogue_text": lines[0][1],
                "voice_instructions": "curious, energetic hook",
                "sound_effect": "whoosh",
                "subtitle_text": lines[0][1],
                "pause_after_ms": 200,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 2,
                "heading": lines[1][0],
                "description": "Visual analogy connecting tech concept to daily Indian life.",
                "visual_instructions": "Browser/app mockup illustration.",
                "background_slug": "college-classroom" if cat_slug == "career-placement" else bg,
                "character_slug": lead_char,
                "secondary_character_slug": "",
                "expression": "thinking",
                "animation_preset": "slide_up",
                "visual_type": "browser",
                "code_snippet": f"axisoraforge.in/learn\nTopic: {short_title[:42]}\nAnalogy: Real-world concurrency",
                "dialogue_text": lines[1][1],
                "voice_instructions": "friendly conversational tone",
                "sound_effect": "pop",
                "subtitle_text": lines[1][1],
                "pause_after_ms": 220,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 3,
                "heading": lines[2][0],
                "description": "Architecture diagram card highlighting the main verified fact.",
                "visual_instructions": "Step-by-step flow blocks.",
                "background_slug": bg,
                "character_slug": "senior-dev",
                "secondary_character_slug": "",
                "expression": "proud",
                "animation_preset": "slide_left",
                "visual_type": "diagram",
                "code_snippet": f"Client -> API Gateway -> Service\nCore: {fact_line[:65]}\nVerified: {topic.source_name or 'Source'}",
                "dialogue_text": lines[2][1],
                "voice_instructions": "clear authoritative pace",
                "sound_effect": "ding",
                "subtitle_text": lines[2][1],
                "pause_after_ms": 230,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 4,
                "heading": lines[3][0],
                "description": "Code/terminal visual breaking down practical implementation.",
                "visual_instructions": "Dark editor card with syntax highlights.",
                "background_slug": "developer-workstation",
                "character_slug": "junior-java-dev",
                "secondary_character_slug": "",
                "expression": "confused",
                "animation_preset": "bounce_in",
                "visual_type": "code",
                "code_snippet": f"// Axisora Forge Breakdown\n// Series: {series_name}\nconst takeaway = \"Measure, test, verify!\";",
                "dialogue_text": lines[3][1],
                "voice_instructions": "engaging explainer",
                "sound_effect": "typing",
                "subtitle_text": lines[3][1],
                "pause_after_ms": 230,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 5,
                "heading": lines[4][0],
                "description": "Senior mentor summarizes actionable takeaway.",
                "visual_instructions": "Highlight banner with bullet check.",
                "background_slug": "interview-room",
                "character_slug": "senior-dev",
                "secondary_character_slug": "eng-student",
                "expression": "happy",
                "animation_preset": "slide_up",
                "visual_type": "character",
                "code_snippet": "",
                "dialogue_text": lines[4][1],
                "voice_instructions": "encouraging mentor tone",
                "sound_effect": "ding",
                "subtitle_text": lines[4][1],
                "pause_after_ms": 220,
                "duration_sec": per_scene,
            },
            {
                "scene_order": 6,
                "heading": lines[5][0],
                "description": "Branded Axisora Forge end screen with logo and CTA.",
                "visual_instructions": "Logo + tagline + subscribe callout.",
                "background_slug": "digital-tech",
                "character_slug": "senior-dev",
                "secondary_character_slug": "",
                "expression": "happy",
                "animation_preset": "fade_in",
                "visual_type": "title_card",
                "code_snippet": "",
                "dialogue_text": lines[5][1],
                "voice_instructions": "upbeat closing",
                "sound_effect": "pop",
                "subtitle_text": lines[5][1],
                "pause_after_ms": 300,
                "duration_sec": per_scene,
            },
        ]

    full_dialogue = "\n".join(f"[{s['character_slug']}] {s['dialogue_text']}" for s in scenes)
    source_line = f"\nSource: {topic.source_name} — {topic.source_url}" if topic.source_url else ""

    return {
        "title": f"{short_title} | {series_name}",
        "target_audience": category.target_audience if category else "Indian engineering students & developers",
        "content_objective": f"Explain and entertain around '{short_title}' with practical accuracy.",
        "hook": scenes[0]["dialogue_text"],
        "full_dialogue": full_dialogue,
        "closing_statement": scenes[-2]["dialogue_text"],
        "cta": scenes[-1]["dialogue_text"],
        "metadata_pack": {
            "youtube_title": f"{short_title[:70]} | Axisora Forge #Shorts",
            "instagram_caption": f"{scenes[0]['dialogue_text']}\n\n{fact_line}\n\nFollow @axisoraforge — Learn. Build. Laugh. Grow.{source_line}",
            "description": f"{topic.summary}\n\nKey takeaway: {scenes[-2]['dialogue_text']}{source_line}\n\nAxisora Forge — Learn. Build. Laugh. Grow.",
            "hashtags": ["#AxisoraForge", "#TeluguTech", "#SoftwareEngineering", "#CodingIndia", "#DevLife", "#LearnBuildLaughGrow"],
            "tags": ["axisora forge", "indian developers", "telugu tech", cat_slug.replace("-", " "), series_name.lower()],
        },
        "scenes": scenes,
    }


def _snapshot_script(script: Script) -> dict[str, Any]:
    return {
        "title": script.title,
        "language": script.language,
        "target_duration_sec": script.target_duration_sec,
        "hook": script.hook,
        "full_dialogue": script.full_dialogue,
        "closing_statement": script.closing_statement,
        "cta": script.cta,
        "metadata_pack": script.metadata_pack,
        "scenes": [
            {
                "scene_order": sc.scene_order,
                "heading": sc.heading,
                "background_slug": sc.background_slug,
                "character_slug": sc.character_slug,
                "expression": sc.expression,
                "visual_type": sc.visual_type,
                "dialogue_text": sc.dialogue_text,
                "subtitle_text": sc.subtitle_text,
                "sound_effect": sc.sound_effect,
                "duration_sec": sc.duration_sec,
            }
            for sc in script.scenes
        ],
    }


def generate_script_from_topic(
    db: Session,
    topic: Topic,
    series_id: Optional[int] = None,
    language: Optional[str] = None,
    target_duration_sec: Optional[int] = None,
    preferred_provider: str = "auto",
    created_by: str = "content_engine",
    user_feedback: str = "",
    user_id: Optional[int] = None,
) -> Script:
    category = db.query(ContentCategory).filter(ContentCategory.id == topic.category_id).first() if topic.category_id else None
    series = None
    if series_id:
        series = db.query(Series).filter(Series.id == series_id).first()
    elif topic.series_id:
        series = db.query(Series).filter(Series.id == topic.series_id).first()
    if series and not category:
        category = db.query(ContentCategory).filter(ContentCategory.id == series.category_id).first()

    lang = language or (series.default_language if series else (category.default_language if category else "telugu-english"))
    dur = target_duration_sec or (series.default_duration_sec if series else 55)
    visual_mode = resolve_visual_mode(series, category)
    characters = db.query(Character).filter(Character.is_active.is_(True)).all()
    char_voice_map = {c.slug: c.voice_profile_id for c in characters}
    valid_slugs = set(char_voice_map.keys())
    default_voice = db.query(VoiceProfile).filter(VoiceProfile.is_active.is_(True)).first()

    active_sys_prompt = DIAGRAM_CODE_SYSTEM_PROMPT if visual_mode in ("diagram_only", "code_focus") else SYSTEM_PROMPT
    prompt = _build_prompt(topic, category, series, lang, dur, characters, visual_mode=visual_mode)
    if user_feedback and user_feedback.strip():
        prompt = (
            f"IMPORTANT REVIEWER FEEDBACK (MUST FIX EVERYTHING BELOW!):\n{user_feedback.strip()}\n"
            "Do NOT use generic filler phrases like 'Define clearly', 'Execute safely', or 'Clean visual design'. "
            "Include REAL, concrete, accurate code, annotations, commands, and specific real-world explanation!\n\n"
            + prompt
        )
    parsed, ai_res = generate_structured_json(
        db=db,
        prompt=prompt,
        system_prompt=active_sys_prompt,
        preferred_provider=preferred_provider,
        operation="script_generation",
        user_id=user_id,
    )

    # Guard against lazy 3-scene LLM outputs: auto-retry ONCE demanding all 6 detailed scenes!
    if parsed and len(parsed.get("scenes") or []) < 5:
        logger.warning("LLM returned only %d scenes for topic #%s; retrying once for full 6-scene detail", len(parsed.get("scenes") or []), topic.id)
        retry_prompt = (
            prompt
            + f"\n\nIMPORTANT RETRY: Your previous answer only had {len(parsed.get('scenes') or [])} scenes. "
            "That is TOO SHORT and skips the step-by-step explanation! "
            "You MUST return ALL 6 distinct scenes (Scene 1..6), with complete step-by-step diagrams/code/verification in Scenes 3, 4, and 5, "
            "and at least 2 different background_slug values!"
        )
        parsed2, ai_res2 = generate_structured_json(
            db=db,
            prompt=retry_prompt,
            system_prompt=active_sys_prompt,
            preferred_provider=preferred_provider,
            operation="script_generation_retry",
            user_id=user_id,
        )
        if parsed2 and len(parsed2.get("scenes") or []) >= len(parsed.get("scenes") or []):
            parsed, ai_res = parsed2, ai_res2

    if not parsed or not parsed.get("scenes"):
        payload = _offline_compose_script(topic, category, series, lang, dur, visual_mode=visual_mode)
        provider_label = "template_offline"
        logger.warning("Content Engine fell back to template_offline for topic #%s: %s", topic.id, getattr(ai_res, "error", ""))
    else:
        payload = parsed
        provider_label = f"{ai_res.provider}:{ai_res.model}"

    sources = []
    if topic.source_url:
        sources.append({"name": topic.source_name, "url": topic.source_url, "published_at": topic.published_at.isoformat() if topic.published_at else None})
    for corr in (topic.corroborating_sources or []):
        sources.append(corr)

    scenes_data = payload.get("scenes", [])
    full_dialogue_lines = []
    for s in scenes_data:
        dl = s.get("dialogue_lines")
        if isinstance(dl, list) and dl:
            for item in dl:
                sp = item.get("speaker_id") or item.get("character") or s.get("character_slug", "senior-dev")
                tx = item.get("text") or item.get("line") or ""
                if tx:
                    full_dialogue_lines.append(f"[{sp}] {tx}")
        else:
            full_dialogue_lines.append(f"[{s.get('character_slug', 'senior-dev')}] {s.get('dialogue_text', '')}")
    full_dialogue = payload.get("full_dialogue") or "\n".join(full_dialogue_lines)

    raw_hooks = payload.get("hook_candidates") if isinstance(payload.get("hook_candidates"), list) else []
    if len(raw_hooks) < 3 and payload.get("hook"):
        raw_hooks = [
            {"style": "problem_first", "hook_line": str(payload.get("hook")), "score": 92},
            {"style": "curiosity", "hook_line": f"Why does {topic.title[:50]} break in real teams?", "score": 87},
            {"style": "funny_reaction", "hook_line": f"Junior devs vs {topic.title[:45]}!", "score": 84},
        ]

    script = Script(
        account_id=topic.account_id,
        topic_id=topic.id,
        category_id=category.id if category else None,
        series_id=series.id if series else None,
        title=str(payload.get("title") or topic.title)[:255],
        target_audience=str(payload.get("target_audience") or "Indian engineering students & developers")[:255],
        content_objective=str(payload.get("content_objective") or ""),
        language=lang,
        target_duration_sec=dur,
        hook=str(payload.get("hook") or ""),
        hook_candidates=raw_hooks,
        full_dialogue=full_dialogue,
        closing_statement=str(payload.get("closing_statement") or ""),
        cta=str(payload.get("cta") or "Follow @axisoraforge — Learn. Build. Laugh. Grow."),
        supporting_sources=sources,
        metadata_pack=enrich_metadata_with_series(payload.get("metadata_pack") or {}, topic.title, series, category),
        current_version=1,
        ai_provider_used=provider_label,
        status="draft",
    )
    db.add(script)
    db.flush()

    for idx, sdata in enumerate(scenes_data, start=1):
        raw_cslug = str(sdata.get("character_slug") or "senior-dev")
        cslug = "senior-dev" if visual_mode in ("diagram_only", "code_focus") else _normalize_speaker_slug(raw_cslug, valid_slugs, fallback="senior-dev")
        raw_dlines = sdata.get("dialogue_lines") if isinstance(sdata.get("dialogue_lines"), list) else []
        dlines = []
        for item in raw_dlines:
            if not isinstance(item, dict):
                continue
            tx = _clean_spoken_text(str(item.get("text") or item.get("line") or ""))
            if not tx:
                continue
            raw_sp = str(item.get("speaker_id") or item.get("character") or cslug).strip()
            sp = "senior-dev" if visual_mode in ("diagram_only", "code_focus") else _normalize_speaker_slug(raw_sp, valid_slugs, fallback=cslug)
            dlines.append({
                "speaker_id": sp,
                "text": tx,
                "emotion": str(item.get("emotion") or sdata.get("emotion") or "neutral"),
                "pause_after_ms": int(item.get("pause_after_ms") or 180),
            })

        if visual_mode == "sitcom_cast" and dlines:
            cslug = dlines[0]["speaker_id"]

        vpid = char_voice_map.get(cslug) or (default_voice.id if default_voice else None)
        joined_text = " ".join(x["text"] for x in dlines) if dlines else ""
        scene_dialogue = _clean_spoken_text(joined_text or str(sdata.get("dialogue_text") or ""))

        if visual_mode in ("diagram_only", "code_focus"):
            sec_slug = ""
            vtype = str(sdata.get("visual_type") or ("diagram" if visual_mode == "diagram_only" else "code"))
            if vtype not in ("diagram", "code", "terminal"):
                vtype = "diagram" if visual_mode == "diagram_only" else "code"
        else:
            raw_sec = str(sdata.get("secondary_character_slug") or "").strip()
            sec_slug = _normalize_speaker_slug(raw_sec, valid_slugs, fallback="") if raw_sec else ""
            if sec_slug == cslug:
                sec_slug = ""
            if not sec_slug and dlines:
                other_speakers = [x["speaker_id"] for x in dlines if x["speaker_id"] != cslug and x["speaker_id"] in valid_slugs]
                if other_speakers:
                    sec_slug = other_speakers[0]
            vtype = str(sdata.get("visual_type") or "character")

        scene = Scene(
            script_id=script.id,
            scene_order=idx,
            heading=str(sdata.get("heading") or f"Scene {idx}")[:180],
            description=str(sdata.get("description") or ""),
            visual_instructions=str(sdata.get("visual_instructions") or ""),
            background_slug=str(sdata.get("background_slug") or (series.default_background_slug if series else "dev-office")),
            character_slug=cslug,
            secondary_character_slug=sec_slug,
            expression=str(sdata.get("expression") or "neutral"),
            emotion=str(sdata.get("emotion") or "neutral"),
            character_action=str(sdata.get("character_action") or ("explain" if visual_mode != "sitcom_cast" else "talk")),
            shot_type=str(sdata.get("shot_type") or ("code_closeup" if visual_mode != "sitcom_cast" else "medium")),
            camera_direction=str(sdata.get("camera_direction") or sdata.get("animation_preset") or "zoom_in"),
            animation_preset=str(sdata.get("animation_preset") or "slide_up"),
            visual_type=vtype,
            code_snippet=str(sdata.get("code_snippet") or ""),
            on_screen_text=str(sdata.get("on_screen_text") or "")[:140],
            dialogue_lines=dlines,
            dialogue_text=scene_dialogue,
            voice_instructions=str(sdata.get("voice_instructions") or ""),
            voice_profile_id=vpid,
            sound_effect=str(sdata.get("sound_effect") or "pop"),
            music_cue=str(sdata.get("music_cue") or ""),
            subtitle_text=_clean_spoken_text(str(sdata.get("subtitle_text") or scene_dialogue or "")),
            pause_after_ms=int(sdata.get("pause_after_ms") or 180),
            duration_sec=float(sdata.get("duration_sec") or 7.0),
        )
        db.add(scene)

    db.flush()
    db.refresh(script)

    ver = ScriptVersion(
        script_id=script.id,
        version_number=1,
        change_summary=f"Initial generation via {provider_label}",
        snapshot=_snapshot_script(script),
        created_by=created_by,
    )
    db.add(ver)

    topic.status = "scripted"
    db.commit()
    db.refresh(script)
    return script


def save_script_version(db: Session, script: Script, summary: str, created_by: str = "admin") -> ScriptVersion:
    script.current_version += 1
    db.flush()
    db.refresh(script)
    ver = ScriptVersion(
        script_id=script.id,
        version_number=script.current_version,
        change_summary=summary[:255],
        snapshot=_snapshot_script(script),
        created_by=created_by,
    )
    db.add(ver)
    db.commit()
    db.refresh(ver)
    return ver
