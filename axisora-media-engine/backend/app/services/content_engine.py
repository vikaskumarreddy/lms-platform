import logging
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
   - `code_snippet`: 4–6 SHORT, complete, untruncated lines (keep every line ≤ 38 chars so it NEVER wraps mid-flag on a mobile screen!).
   - Return strictly valid JSON matching the exact schema requested.
"""


def _build_prompt(
    topic: Topic,
    category: Optional[ContentCategory],
    series: Optional[Series],
    language: str,
    target_duration_sec: int,
    characters: list[Character],
) -> str:
    char_list = ", ".join([f"{c.slug} ({c.name}: {c.personality})" for c in characters])
    series_instr = series.prompt_template if series else "Create an original, hilarious, technically accurate Axisora Forge episode."
    facts_text = "\n".join(f"- {f}" for f in (topic.key_facts or [])) or f"- {topic.summary}"
    scene_count = 6

    return f"""Series: {series.name if series else 'Axisora Forge Original'}
Category: {category.name if category else 'Technology'}
Series instructions: {series_instr}
Topic title: {topic.title}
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
) -> dict[str, Any]:
    """Deterministic, high-quality, original Axisora Forge structured script composer
    used when no external LLM API key is configured. Clearly recorded as 'template'.
    """
    cat_slug = category.slug if category else "technology-trends"
    series_name = series.name if series else "Axisora Forge"
    short_title = topic.title[:70].strip()
    fact_line = (topic.key_facts[0] if topic.key_facts else topic.summary or short_title)[:180]
    fact_line_2 = (topic.key_facts[1] if len(topic.key_facts) > 1 else f"Simple ga cheppalante, real-world engineering teams ee problem ni structured ga solve chestaru.")[:180]

    is_te_mode = language in ("telugu-english", "telugu")
    per_scene = max(4.0, round(target_duration_sec / 6.5, 1))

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
    characters = db.query(Character).filter(Character.is_active.is_(True)).all()
    char_voice_map = {c.slug: c.voice_profile_id for c in characters}
    default_voice = db.query(VoiceProfile).filter(VoiceProfile.is_active.is_(True)).first()

    prompt = _build_prompt(topic, category, series, lang, dur, characters)
    parsed, ai_res = generate_structured_json(
        db=db,
        prompt=prompt,
        system_prompt=SYSTEM_PROMPT,
        preferred_provider=preferred_provider,
        operation="script_generation",
    )

    # Guard against lazy 3-scene LLM outputs: auto-retry ONCE demanding all 6 detailed scenes!
    if parsed and len(parsed.get("scenes") or []) < 5:
        logger.warning("LLM returned only %d scenes for topic #%s; retrying once for full 6-scene detail", len(parsed.get("scenes") or []), topic.id)
        retry_prompt = (
            prompt
            + f"\n\nIMPORTANT RETRY: Your previous answer only had {len(parsed.get('scenes') or [])} scenes. "
            "That is TOO SHORT and skips the step-by-step explanation! "
            "You MUST return ALL 6 distinct scenes (Scene 1..6), with complete step-by-step commands/verification in Scenes 3, 4, and 5, "
            "and at least 3 different background_slug values!"
        )
        parsed2, ai_res2 = generate_structured_json(
            db=db,
            prompt=retry_prompt,
            system_prompt=SYSTEM_PROMPT,
            preferred_provider=preferred_provider,
            operation="script_generation_retry",
        )
        if parsed2 and len(parsed2.get("scenes") or []) >= len(parsed.get("scenes") or []):
            parsed, ai_res = parsed2, ai_res2

    if not parsed or not parsed.get("scenes"):
        payload = _offline_compose_script(topic, category, series, lang, dur)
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
        metadata_pack=payload.get("metadata_pack") or {},
        current_version=1,
        ai_provider_used=provider_label,
        status="draft",
    )
    db.add(script)
    db.flush()

    for idx, sdata in enumerate(scenes_data, start=1):
        cslug = str(sdata.get("character_slug") or "senior-dev")
        vpid = char_voice_map.get(cslug) or (default_voice.id if default_voice else None)
        raw_dlines = sdata.get("dialogue_lines") if isinstance(sdata.get("dialogue_lines"), list) else []
        dlines = []
        for item in raw_dlines:
            if not isinstance(item, dict):
                continue
            tx = str(item.get("text") or item.get("line") or "").replace("`", "").replace("**", "").strip()
            if not tx:
                continue
            sp = str(item.get("speaker_id") or item.get("character") or cslug).strip()
            dlines.append({
                "speaker_id": sp,
                "text": tx,
                "emotion": str(item.get("emotion") or sdata.get("emotion") or "neutral"),
                "pause_after_ms": int(item.get("pause_after_ms") or 180),
            })
        joined_text = " ".join(x["text"] for x in dlines) if dlines else ""
        # Always prefer actual spoken dialogue lines over visual action summaries!
        scene_dialogue = (joined_text or str(sdata.get("dialogue_text") or "")).replace("`", "").replace("**", "").strip()
        # Ensure secondary_character_slug is populated whenever 2 speakers share a scene!
        sec_slug = str(sdata.get("secondary_character_slug") or "").strip()
        if not sec_slug and dlines:
            other_speakers = [x["speaker_id"] for x in dlines if x["speaker_id"] != cslug and x["speaker_id"] in char_voice_map]
            if other_speakers:
                sec_slug = other_speakers[0]
        scene = Scene(
            script_id=script.id,
            scene_order=int(sdata.get("scene_order") or idx),
            heading=str(sdata.get("heading") or f"Scene {idx}")[:180],
            description=str(sdata.get("description") or ""),
            visual_instructions=str(sdata.get("visual_instructions") or ""),
            background_slug=str(sdata.get("background_slug") or (series.default_background_slug if series else "dev-office")),
            character_slug=cslug,
            secondary_character_slug=sec_slug,
            expression=str(sdata.get("expression") or "neutral"),
            emotion=str(sdata.get("emotion") or "neutral"),
            character_action=str(sdata.get("character_action") or "talk"),
            shot_type=str(sdata.get("shot_type") or "medium"),
            camera_direction=str(sdata.get("camera_direction") or sdata.get("animation_preset") or "zoom_in"),
            animation_preset=str(sdata.get("animation_preset") or "slide_up"),
            visual_type=str(sdata.get("visual_type") or "character"),
            code_snippet=str(sdata.get("code_snippet") or ""),
            on_screen_text=str(sdata.get("on_screen_text") or "")[:140],
            dialogue_lines=dlines,
            dialogue_text=scene_dialogue,
            voice_instructions=str(sdata.get("voice_instructions") or ""),
            voice_profile_id=vpid,
            sound_effect=str(sdata.get("sound_effect") or "pop"),
            music_cue=str(sdata.get("music_cue") or ""),
            subtitle_text=str(sdata.get("subtitle_text") or scene_dialogue or ""),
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
