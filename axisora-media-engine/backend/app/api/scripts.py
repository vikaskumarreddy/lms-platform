from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.models.user import Account, User
from app.core.database import get_db
from app.models.content import Character, ContentCategory, Scene, Script, Series, Topic
from app.models.user import User
from app.services.content_engine import generate_script_from_topic, save_script_version
from app.services.hook_engine import generate_hook_candidates
from app.services.story_validator import validate_story

router = APIRouter(prefix="/api/scripts", tags=["scripts"])


class SceneUpdate(BaseModel):
    heading: Optional[str] = None
    description: Optional[str] = None
    visual_instructions: Optional[str] = None
    location: Optional[str] = None
    background_slug: Optional[str] = None
    character_slug: Optional[str] = None
    secondary_character_slug: Optional[str] = None
    expression: Optional[str] = None
    character_action: Optional[str] = None
    secondary_character_action: Optional[str] = None
    character_position: Optional[str] = None
    shot_type: Optional[str] = None
    camera_direction: Optional[str] = None
    animation_preset: Optional[str] = None
    transition_out: Optional[str] = None
    visual_type: Optional[str] = None
    code_snippet: Optional[str] = None
    on_screen_text: Optional[str] = None
    dialogue_text: Optional[str] = None
    dialogue_lines: Optional[list] = None
    voice_instructions: Optional[str] = None
    voice_profile_id: Optional[int] = None
    emotion: Optional[str] = None
    sound_effect: Optional[str] = None
    music_cue: Optional[str] = None
    subtitle_text: Optional[str] = None
    highlight_keywords: Optional[list] = None
    pause_after_ms: Optional[int] = None
    duration_sec: Optional[float] = None


class ScriptUpdate(BaseModel):
    title: Optional[str] = None
    language: Optional[str] = None
    target_duration_sec: Optional[int] = None
    hook: Optional[str] = None
    full_dialogue: Optional[str] = None
    closing_statement: Optional[str] = None
    cta: Optional[str] = None
    subtitle_style: Optional[str] = None
    audio_mix: Optional[dict] = None
    metadata_pack: Optional[dict] = None
    status: Optional[str] = None
    change_summary: str = "Manual edit"


class RegenerateReq(BaseModel):
    language: Optional[str] = None
    target_duration_sec: Optional[int] = None
    preferred_provider: str = "auto"


def _serialize_scene(sc: Scene) -> dict:
    return {
        "id": sc.id,
        "scene_order": sc.scene_order,
        "heading": sc.heading,
        "description": sc.description,
        "visual_instructions": sc.visual_instructions,
        "location": sc.location,
        "background_slug": sc.background_slug,
        "character_slug": sc.character_slug,
        "secondary_character_slug": sc.secondary_character_slug,
        "expression": sc.expression,
        "character_action": sc.character_action,
        "secondary_character_action": sc.secondary_character_action,
        "character_position": sc.character_position,
        "shot_type": sc.shot_type,
        "camera_direction": sc.camera_direction,
        "animation_preset": sc.animation_preset,
        "transition_out": sc.transition_out,
        "visual_type": sc.visual_type,
        "code_snippet": sc.code_snippet,
        "on_screen_text": sc.on_screen_text,
        "dialogue_text": sc.dialogue_text,
        "dialogue_lines": sc.dialogue_lines or [],
        "voice_instructions": sc.voice_instructions,
        "voice_profile_id": sc.voice_profile_id,
        "emotion": sc.emotion,
        "sound_effect": sc.sound_effect,
        "music_cue": sc.music_cue,
        "subtitle_text": sc.subtitle_text,
        "highlight_keywords": sc.highlight_keywords or [],
        "pause_after_ms": sc.pause_after_ms,
        "duration_sec": sc.duration_sec,
        "actual_audio_sec": sc.actual_audio_sec,
        "lip_sync_segments": len(sc.lip_sync_data or []),
        "is_rewind_flashback": bool(sc.is_rewind_flashback),
        "audio_url": f"/api/media/stream/{sc.audio_path}" if sc.audio_path else None,
        "frame_url": f"/api/media/stream/{sc.frame_path}" if sc.frame_path else None,
    }


def _serialize_script(s: Script, include_details: bool = False) -> dict:
    out = {
        "id": s.id,
        "topic_id": s.topic_id,
        "category_id": s.category_id,
        "series_id": s.series_id,
        "title": s.title,
        "target_audience": s.target_audience,
        "content_objective": s.content_objective,
        "language": s.language,
        "target_duration_sec": s.target_duration_sec,
        "hook": s.hook,
        "closing_statement": s.closing_statement,
        "cta": s.cta,
        "subtitle_style": s.subtitle_style,
        "audio_mix": s.audio_mix,
        "story_arc": s.story_arc or {},
        "story_validation": s.story_validation or {},
        "hook_style": s.hook_style,
        "hook_candidates": s.hook_candidates or [],
        "selected_hook_index": s.selected_hook_index,
        "supporting_sources": s.supporting_sources,
        "metadata_pack": s.metadata_pack,
        "current_version": s.current_version,
        "ai_provider_used": s.ai_provider_used,
        "status": s.status,
        "scenes_count": len(s.scenes),
        "created_at": s.created_at.isoformat(),
        "updated_at": s.updated_at.isoformat(),
    }
    if include_details:
        out["full_dialogue"] = s.full_dialogue
        out["scenes"] = [_serialize_scene(sc) for sc in s.scenes]
        out["versions"] = [
            {
                "id": v.id,
                "version_number": v.version_number,
                "change_summary": v.change_summary,
                "created_by": v.created_by,
                "created_at": v.created_at.isoformat(),
                "snapshot": v.snapshot,
            }
            for v in s.versions
        ]
    return out


@router.get("")
def list_scripts(
    status: Optional[str] = None,
    limit: int = Query(50, le=200),
    db: Session = Depends(get_db),
    acct: Account = Depends(get_active_account),
):
    q = db.query(Script).filter(Script.account_id == acct.id)
    if status:
        q = q.filter(Script.status == status)
    return [_serialize_script(s) for s in q.order_by(Script.updated_at.desc()).limit(limit).all()]


@router.get("/{script_id}")
def get_script(script_id: int, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    s = db.query(Script).filter(Script.id == script_id, Script.account_id == acct.id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    return _serialize_script(s, include_details=True)


@router.post("/{script_id}/validate-story")
def validate_script_story(script_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(Script).filter(Script.id == script_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    result = validate_story(s)
    s.story_validation = result
    db.commit()
    return result


@router.post("/{script_id}/hooks/generate")
def generate_hooks_endpoint(script_id: int, preferred_style: Optional[str] = None, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(Script).filter(Script.id == script_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    if preferred_style:
        s.hook_style = preferred_style
    candidates = generate_hook_candidates(s, preferred_style=preferred_style)
    s.hook_candidates = candidates
    s.selected_hook_index = 0
    if candidates:
        s.hook = candidates[0]["opening_dialogue"]
    db.commit()
    return {"script_id": s.id, "hook_style": s.hook_style, "hook_candidates": candidates}


@router.post("/{script_id}/hooks/select")
def select_hook_endpoint(script_id: int, index: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(Script).filter(Script.id == script_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    cands = s.hook_candidates or []
    chosen = next((c for c in cands if c.get("index") == index), None)
    if not chosen:
        raise HTTPException(status_code=404, detail="Hook candidate not found")
    s.selected_hook_index = index
    s.hook_style = chosen["style"]
    s.hook = chosen["opening_dialogue"]
    if s.scenes:
        first = sorted(s.scenes, key=lambda x: x.scene_order)[0]
        first.dialogue_text = chosen["opening_dialogue"]
        first.subtitle_text = chosen["opening_dialogue"]
        first.on_screen_text = chosen["headline"]
        first.dialogue_lines = [{"speaker_id": first.character_slug, "text": chosen["opening_dialogue"], "emotion": "shocked", "action": "shocked", "expression": "shocked", "pause_after_ms": 200}]
    db.commit()
    return {"script_id": s.id, "selected": chosen}


@router.patch("/{script_id}")
def update_script(
    script_id: int,
    body: ScriptUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    s = db.query(Script).filter(Script.id == script_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    data = body.model_dump(exclude_unset=True)
    summary = data.pop("change_summary", "Manual edit")
    for k, v in data.items():
        setattr(s, k, v)
    db.commit()
    save_script_version(db, s, summary=summary, created_by=user.email)
    s.story_validation = validate_story(s)
    db.commit()
    db.refresh(s)
    return _serialize_script(s, include_details=True)


@router.patch("/{script_id}/scenes/{scene_id}")
def update_scene(
    script_id: int,
    scene_id: int,
    body: SceneUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    sc = db.query(Scene).filter(Scene.id == scene_id, Scene.script_id == script_id).first()
    if not sc:
        raise HTTPException(status_code=404, detail="Scene not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(sc, k, v)
    db.commit()
    script = db.query(Script).filter(Script.id == script_id).first()
    if script:
        script.full_dialogue = "\n".join(f"[{x.character_slug}] {x.dialogue_text}" for x in script.scenes)
        script.story_validation = validate_story(script)
        save_script_version(db, script, summary=f"Updated scene #{sc.scene_order}", created_by=user.email)
    db.refresh(sc)
    return _serialize_scene(sc)


@router.post("/{script_id}/regenerate", status_code=201)
def regenerate_script(
    script_id: int,
    body: RegenerateReq,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
):
    old = db.query(Script).filter(Script.id == script_id).first()
    if not old:
        raise HTTPException(status_code=404, detail="Script not found")
    topic = db.query(Topic).filter(Topic.id == old.topic_id).first() if old.topic_id else None
    if not topic:
        topic = Topic(title=old.title, summary=old.content_objective, category_id=old.category_id, series_id=old.series_id, status="approved")
        db.add(topic)
        db.commit()
        db.refresh(topic)
    new_script = generate_script_from_topic(
        db=db, topic=topic, series_id=old.series_id,
        language=body.language or old.language,
        target_duration_sec=body.target_duration_sec or old.target_duration_sec,
        preferred_provider=body.preferred_provider,
        created_by=user.email,
    )
    return _serialize_script(new_script, include_details=True)


@router.post("/{script_id}/approve")
def approve_script(script_id: int, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(Script).filter(Script.id == script_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Script not found")
    s.story_validation = validate_story(s)
    s.status = "approved"
    db.commit()
    return {"id": s.id, "status": s.status, "story_validation": s.story_validation}


@router.post("/create-sample-friday-episode", status_code=201)
def create_sample_friday_episode(db: Session = Depends(get_db), user: User = Depends(require_roles("admin", "editor"))):
    """Create the complete 9-scene animated comedy episode:
    'Friday 6 PM — The Developer's Worst Nightmare' with multi-character AI voices,
    articulated actions, camera variety, lip-sync, code diff fix, and punchline.
    """
    cat = db.query(ContentCategory).filter(ContentCategory.slug == "developer-comedy").first()
    ser = db.query(Series).filter(Series.slug == "dev-office-life").first()
    char_voice = {c.slug: c.voice_profile_id for c in db.query(Character).all()}

    topic = Topic(
        title="Friday 6 PM — The Developer's Worst Nightmare",
        summary="A junior developer tries to leave at 6 PM on Friday after a tiny change — until Angry Compiler and Production Server crash the party over a missing config value.",
        key_facts=["Even valid code fails to start in production when required configuration properties are missing."],
        source_name="Axisora Forge Original Comedy",
        source_url="https://axisoraforge.in",
        category_id=cat.id if cat else None,
        series_id=ser.id if ser else None,
        verification_status="evergreen",
        score_total=95.0,
        status="scripted",
        created_by=user.email,
    )
    db.add(topic)
    db.flush()

    script = Script(
        topic_id=topic.id,
        category_id=cat.id if cat else None,
        series_id=ser.id if ser else None,
        title="Friday 6 PM — The Developer's Worst Nightmare",
        target_audience="Indian engineering students, freshers, and software developers",
        content_objective="Entertain with classic Friday evening production deployment comedy while teaching why environment configuration matters.",
        language="telugu-english",
        target_duration_sec=50,
        subtitle_style="comedy",
        audio_mix={"dialogue_gain": 1.0, "bgm_gain": 0.14, "sfx_gain": 0.45},
        hook="Finally! Friday 6 PM. Weekend, here I come!",
        closing_statement="Good. Next time Friday evening lo deploy cheyyaku!",
        cta="Learn. Build. Laugh. Grow. Follow Axisora Forge for more developer comedy!",
        story_arc={
            "central_premise": "Junior dev makes one tiny change before leaving at 6 PM Friday and misses a required config property.",
            "hook": "Clock hits Friday 6:00 PM; Junior celebrates weekend.",
            "conflict": "Sudden production alert arrives.",
            "escalation": "Angry Compiler attacks & Production Server flashes red.",
            "resolution": "Senior Dev calmly points out missing config in application.properties.",
            "punchline": "Senior warns Junior never to deploy on Friday evening.",
        },
        supporting_sources=[{"name": "Axisora Forge Original Script", "url": "https://axisoraforge.in"}],
        metadata_pack={
            "youtube_title": "Friday 6 PM — The Developer's Worst Nightmare | Axisora Forge #Shorts",
            "instagram_caption": "Friday 6 PM... laptop close chesaaru... sudden ga PROD ALERT! 😱💻\nTag that friend who says 'just one small change'!\n\nLearn. Build. Laugh. Grow.\nFollow @axisoraforge",
            "description": "Every developer knows this pain: Friday 6 PM, one tiny change, and production goes down over a missing config value!\n\nLearn. Build. Laugh. Grow. — Axisora Forge",
            "hashtags": ["#AxisoraForge", "#DeveloperComedy", "#TeluguTech", "#FridayDeploy", "#JavaDeveloper", "#SpringBoot", "#ITLifeIndia", "#Shorts"],
            "tags": ["friday deployment comedy", "developer comedy telugu", "spring boot config error", "axisora forge", "indian it office"],
        },
        ai_provider_used="axisora_curated_test_episode",
        status="approved",
    )
    db.add(script)
    db.flush()

    episode_scenes = [
        {
            "order": 1, "heading": "PRODUCTION DOWN!", "loc": "Production Server Room",
            "bg": "prod-monitoring", "char": "junior-java-dev", "sec": "",
            "expr": "shocked", "act": "shocked", "shot": "closeup_reaction", "cam": "shake",
            "vtype": "character", "on_screen": "ONE SMALL CHANGE. PRODUCTION DOWN!", "code": "",
            "sfx": "dramatic_hit", "music": "tension", "emotion": "panicked", "rewind": False,
            "lines": [{"speaker_id": "junior-java-dev", "text": "Ayyo! Production down ayipoyindi!", "emotion": "panicked", "action": "shocked", "expression": "shocked", "pause_after_ms": 180}],
            "kw": ["ayyo", "production", "down"],
        },
        {
            "order": 2, "heading": "Who Deployed?", "loc": "Modern IT Office",
            "bg": "dev-office", "char": "senior-dev", "sec": "junior-java-dev",
            "expr": "calm", "act": "talk", "shot": "two_char", "cam": "zoom_in",
            "vtype": "character", "on_screen": "WHO DEPLOYED FRIDAY 6 PM?", "code": "",
            "sfx": "notification_alert", "music": "tension", "emotion": "sarcastic", "rewind": False,
            "lines": [
                {"speaker_id": "senior-dev", "text": "Friday evening deploy chesindi evaru?", "emotion": "sarcastic", "action": "talk", "expression": "calm", "pause_after_ms": 200},
                {"speaker_id": "junior-java-dev", "text": "Nene anna... just one small change.", "emotion": "confused", "action": "facepalm", "expression": "guilty", "pause_after_ms": 180},
            ],
            "kw": ["friday", "deploy", "evaru", "small", "change"],
        },
        {
            "order": 3, "heading": "Rewind 5:58 PM", "loc": "IT Office Flashback",
            "bg": "dev-office", "char": "junior-java-dev", "sec": "",
            "expr": "guilty", "act": "idle", "shot": "medium", "cam": "zoom_out",
            "vtype": "character", "on_screen": "5:58 PM FLASHBACK", "code": "",
            "sfx": "whoosh", "music": "comedy", "emotion": "calm", "rewind": True,
            "lines": [{"speaker_id": "senior-dev", "text": "Let's see how one small change destroyed his weekend.", "emotion": "calm", "action": "talk", "expression": "calm", "pause_after_ms": 180}],
            "kw": ["one", "small", "change", "weekend"],
        },
        {
            "order": 4, "heading": "The Quick Push", "loc": "Developer Workstation",
            "bg": "dev-office", "char": "junior-java-dev", "sec": "",
            "expr": "happy", "act": "talk", "shot": "code_closeup", "cam": "zoom_in",
            "vtype": "code", "on_screen": "", "code": "// Friday 5:58 PM IST\ngit add .\ngit commit -m \"tiny fix\"\ngit push origin main --force",
            "sfx": "typing", "music": "comedy", "emotion": "excited", "rewind": False,
            "lines": [{"speaker_id": "junior-java-dev", "text": "Local lo run ayindi! Quick ga production ki push cheddam!", "emotion": "excited", "action": "talk", "expression": "happy", "pause_after_ms": 200}],
            "kw": ["local", "production", "push"],
        },
        {
            "order": 5, "heading": "Compiler Strikes Back", "loc": "Server Room",
            "bg": "prod-monitoring", "char": "angry-compiler", "sec": "production-server",
            "expr": "angry", "act": "angry", "shot": "two_char", "cam": "shake",
            "vtype": "terminal", "on_screen": "ERROR: APP CRASHED!", "code": "ERROR [PROD-500] Startup failed!\n- Missing: spring.datasource.url\nStatus: WEEKEND CANCELLED",
            "sfx": "error_buzz", "music": "tension", "emotion": "angry", "rewind": False,
            "lines": [
                {"speaker_id": "angry-compiler", "text": "Error! Error! Nuvvu code rayadam aapey!", "emotion": "angry", "action": "angry", "expression": "angry", "pause_after_ms": 160},
                {"speaker_id": "production-server", "text": "Application failed to start!", "emotion": "panicked", "action": "shocked", "expression": "shocked", "pause_after_ms": 200},
            ],
            "kw": ["error", "application", "failed", "start"],
        },
        {
            "order": 6, "heading": "Senior Investigates", "loc": "Developer Workstation",
            "bg": "dev-office", "char": "senior-dev", "sec": "junior-java-dev",
            "expr": "explaining", "act": "point", "shot": "two_char", "cam": "pan_right",
            "vtype": "character", "on_screen": "", "code": "",
            "sfx": "pop", "music": "upbeat", "emotion": "calm", "rewind": False,
            "lines": [
                {"speaker_id": "senior-dev", "text": "Configuration check chesava?", "emotion": "calm", "action": "point", "expression": "explaining", "pause_after_ms": 160},
                {"speaker_id": "junior-java-dev", "text": "Configuration aa? Adi kuda untunda?", "emotion": "confused", "action": "idle", "expression": "guilty", "pause_after_ms": 180},
            ],
            "kw": ["configuration", "check"],
        },
        {
            "order": 7, "heading": "The Missing Config Fix", "loc": "Code Inspection",
            "bg": "developer-workstation", "char": "senior-dev", "sec": "",
            "expr": "explaining", "act": "point", "shot": "code_closeup", "cam": "zoom_in",
            "vtype": "code", "on_screen": "", "code": "# application-prod.properties\n- spring.datasource.url=???  ERROR\n+ spring.datasource.url=jdbc:pg://prod\n+ status=ONLINE 200 OK",
            "sfx": "ding", "music": "upbeat", "emotion": "proud", "rewind": False,
            "lines": [{"speaker_id": "senior-dev", "text": "Code correct undochu. Configuration wrong aithe application start avvadu!", "emotion": "proud", "action": "point", "expression": "explaining", "pause_after_ms": 200}],
            "kw": ["code", "correct", "configuration", "wrong", "start"],
        },
        {
            "order": 8, "heading": "Back Online!", "loc": "Server Room Recovery",
            "bg": "database-world", "char": "production-server", "sec": "junior-java-dev",
            "expr": "happy", "act": "celebrate", "shot": "medium", "cam": "zoom_out",
            "vtype": "character", "on_screen": "FIXED: BACK ONLINE!", "code": "",
            "sfx": "celebration", "music": "upbeat", "emotion": "excited", "rewind": False,
            "lines": [{"speaker_id": "junior-java-dev", "text": "Anna! Production back online!", "emotion": "excited", "action": "celebrate", "expression": "happy", "pause_after_ms": 180}],
            "kw": ["production", "online"],
        },
        {
            "order": 9, "heading": "The Punchline", "loc": "Modern IT Office",
            "bg": "dev-office", "char": "senior-dev", "sec": "junior-java-dev",
            "expr": "calm", "act": "shake_head", "shot": "two_char", "cam": "pan_left",
            "vtype": "character", "on_screen": "NO FRIDAY DEPLOYS!", "code": "",
            "sfx": "laugh_sting", "music": "comedy", "emotion": "sarcastic", "rewind": False,
            "lines": [{"speaker_id": "senior-dev", "text": "Good. Next time Friday evening lo deploy cheyyaku!", "emotion": "sarcastic", "action": "shake_head", "expression": "calm", "pause_after_ms": 200}],
            "kw": ["friday", "evening", "deploy"],
        },
        {
            "order": 10, "heading": "Axisora Forge", "loc": "Outro",
            "bg": "digital-tech", "char": "senior-dev", "sec": "",
            "expr": "happy", "act": "wave", "shot": "wide_establishing", "cam": "zoom_in",
            "vtype": "title_card", "on_screen": "", "code": "",
            "sfx": "pop", "music": "upbeat", "emotion": "excited", "rewind": False,
            "lines": [{"speaker_id": "senior-dev", "text": "Learn. Build. Laugh. Grow. Axisora Forge!", "emotion": "excited", "action": "wave", "expression": "happy", "pause_after_ms": 200}],
            "kw": ["axisora", "forge"],
        },
    ]

    full_lines = []
    for sd in episode_scenes:
        combined = " ".join(x["text"] for x in sd["lines"])
        for x in sd["lines"]:
            full_lines.append(f"[{x['speaker_id']}] {x['text']}")
        db.add(Scene(
            script_id=script.id,
            scene_order=sd["order"],
            heading=sd["heading"],
            description=f"{sd['loc']} — {sd['heading']}",
            location=sd["loc"],
            background_slug=sd["bg"],
            character_slug=sd["char"],
            secondary_character_slug=sd["sec"],
            expression=sd["expr"],
            character_action=sd["act"],
            secondary_character_action="facepalm" if sd["order"] == 8 else ("idle" if sd["sec"] else "idle"),
            shot_type=sd["shot"],
            camera_direction=sd["cam"],
            visual_type=sd["vtype"],
            code_snippet=sd["code"],
            on_screen_text=sd["on_screen"],
            dialogue_text=combined,
            dialogue_lines=sd["lines"],
            emotion=sd["emotion"],
            voice_profile_id=char_voice.get(sd["char"]),
            sound_effect=sd["sfx"],
            music_cue=sd["music"],
            subtitle_text=combined,
            highlight_keywords=sd["kw"],
            is_rewind_flashback=bool(sd.get("rewind", False)),
            pause_after_ms=200,
            duration_sec=4.5,
        ))

    script.full_dialogue = "\n".join(full_lines)
    script.hook_candidates = generate_hook_candidates(script, preferred_style="problem_first")
    script.hook_style = "problem_first"
    script.selected_hook_index = 0
    db.flush()
    db.refresh(script)
    script.story_validation = validate_story(script)
    save_script_version(db, script, summary="Hook-first 10-scene cinematic Friday 6 PM test episode", created_by=user.email)
    db.commit()
    db.refresh(script)
    return _serialize_script(script, include_details=True)
