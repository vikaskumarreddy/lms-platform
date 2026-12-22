"""Weighted 100-point QA Engine implementing the exact Part 15 Cinematic Rubric:
  - Hook & opening:                 20%
  - Character realism & animation:  20%
  - Story continuity:               15%
  - Scene composition:              15%
  - Audio & dialogue:               10%
  - Subtitles & readability:        10%
  - Branding & ending:               5%
  - Cover & thumbnail:               5%
Approval threshold: 80/100 + zero critical technical failures.
"""
import json
import logging
import re
import subprocess
from typing import Optional

from sqlalchemy.orm import Session

from app.models.content import Script
from app.models.media import QualityReport, Video, VideoCover
from app.services.content_engine import resolve_visual_mode
from app.services.storage import get_storage
from app.services.story_validator import validate_story
from app.services.visual_engine import has_3d_cast_asset

logger = logging.getLogger(__name__)
APPROVAL_THRESHOLD = 80.0


def _parse_srt_end_sec(srt_text: str) -> tuple[int, float]:
    matches = re.findall(r"(\d{2}):(\d{2}):(\d{2}),(\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2}),(\d{3})", srt_text)
    if not matches:
        return 0, 0.0
    last = matches[-1]
    return len(matches), int(last[4]) * 3600 + int(last[5]) * 60 + int(last[6]) + int(last[7]) / 1000.0


def _probe_media(path: str) -> dict:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, text=True, timeout=20, check=True,
    )
    return json.loads(res.stdout)


def _measure_volume_db(path: str) -> tuple[Optional[float], Optional[float]]:
    res = subprocess.run(["ffmpeg", "-i", path, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True, timeout=30)
    mean_m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", res.stderr)
    max_m = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", res.stderr)
    return (float(mean_m.group(1)) if mean_m else None, float(max_m.group(1)) if max_m else None)


def _measure_silence_ratio(path: str, total_dur: float) -> float:
    if total_dur <= 0:
        return 1.0
    res = subprocess.run(["ffmpeg", "-i", path, "-af", "silencedetect=noise=-42dB:d=1.2", "-f", "null", "-"], capture_output=True, text=True, timeout=30)
    durs = [float(x) for x in re.findall(r"silence_duration:\s*(\d+(?:\.\d+)?)", res.stderr)]
    return min(1.0, sum(durs) / total_dur)


def _detect_black_frames(path: str, total_dur: float) -> float:
    if total_dur <= 0:
        return 1.0
    res = subprocess.run(["ffmpeg", "-i", path, "-vf", "blackdetect=d=0.5:pix_th=0.05", "-an", "-f", "null", "-"], capture_output=True, text=True, timeout=30)
    durs = [float(x) for x in re.findall(r"black_duration:(\d+(?:\.\d+)?)", res.stderr)]
    return min(1.0, sum(durs) / total_dur)


def run_quality_checks(db: Session, video: Video, script: Optional[Script] = None) -> QualityReport:
    storage = get_storage()
    checks: list[dict] = []
    failures: list[str] = []
    warnings: list[str] = []
    ffprobe_summary: dict = {}

    def add(name: str, category: str, passed: bool, weight: int, detail: str, critical: bool = False, earned: Optional[float] = None):
        item = {"name": name, "category": category, "passed": passed, "weight": weight, "critical": critical, "detail": detail}
        if earned is not None:
            item["earned_override"] = round(earned, 1)
        checks.append(item)
        if not passed:
            (failures if critical else warnings).append(f"{name}: {detail}")

    # Hard file check
    if not video.video_storage_key or not storage.exists(video.video_storage_key):
        add("file_exists", "technical", False, 10, "Final MP4 missing", critical=True)
        report = QualityReport(video_id=video.id, overall_score=0.0, passed=False, checks=checks, failures=failures, warnings=warnings, ffprobe_summary={})
        db.add(report)
        db.commit()
        db.refresh(report)
        return report

    local_mp4 = storage.get_local_path(video.video_storage_key)
    file_size = local_mp4.stat().st_size
    probe = None
    try:
        probe = _probe_media(str(local_mp4))
    except Exception as exc:
        add("container_integrity", "technical", False, 5, f"Corrupted media: {exc}", critical=True)

    video_stream = None
    audio_stream = None
    actual_dur = 0.0
    if probe:
        streams = probe.get("streams", [])
        video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
        actual_dur = float(probe.get("format", {}).get("duration", 0.0))
        ffprobe_summary = {
            "duration_sec": round(actual_dur, 2),
            "size_bytes": file_size,
            "video_codec": video_stream.get("codec_name") if video_stream else None,
            "width": video_stream.get("width") if video_stream else None,
            "height": video_stream.get("height") if video_stream else None,
            "fps": video_stream.get("r_frame_rate") if video_stream else None,
            "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
            "audio_channels": audio_stream.get("channels") if audio_stream else None,
        }
        add("resolution_and_container", "technical", bool(video_stream and int(video_stream.get("width", 0)) == video.width and int(video_stream.get("height", 0)) == video.height and file_size >= 50_000), 0, f"{ffprobe_summary.get('width')}x{ffprobe_summary.get('height')} MP4 ({file_size} bytes)", critical=True)
        add("duration_bounds", "technical", 10.0 <= actual_dur <= 600.0, 0, f"{actual_dur:.1f}s", critical=True)
        black_ratio = _detect_black_frames(str(local_mp4), actual_dur)
        add("no_black_frames", "technical", black_ratio < 0.08, 0, f"Black frames: {black_ratio * 100:.1f}%", critical=(black_ratio >= 0.25))

    visual_mode = resolve_visual_mode(script.series, script.category) if script else "sitcom_cast"
    is_visual_only = visual_mode in ("diagram_only", "code_focus")

    # 1. HOOK & OPENING (20 pts)
    if script and script.scenes:
        first = sorted(script.scenes, key=lambda x: x.scene_order)[0]
        hook_dur = float(first.actual_audio_sec or first.duration_sec or 0.0)
        crisis_words = (
            "ayyo", "down", "alert", "crash", "error", "who", "evaru", "stop", "fail", "destroy", "panic", "deploy",
            "why", "how", "what", "vs", "never", "secret", "mistake", "trap", "slow", "vanish", "enduku", "ela",
        )
        hook_text = f"{first.heading} {first.dialogue_text} {first.on_screen_text}".lower()
        is_crisis_first = any(k in hook_text for k in crisis_words)
        has_candidates = len(script.hook_candidates or []) >= 3
        hook_pts = (10 if is_crisis_first else 5) + (5 if hook_dur <= 11.0 else 3) + (5 if has_candidates else 3)
        add("hook_and_opening", "hook", hook_pts >= 15, 20, f"Hook-first={is_crisis_first}, dur={hook_dur:.1f}s, {len(script.hook_candidates or [])} hook options", earned=hook_pts)
    else:
        add("hook_and_opening", "hook", False, 20, "Missing opening scene metadata")

    # 2. CHARACTER REALISM & ANIMATION (20 pts) — or VISUAL DIAGRAM/CODE QUALITY for no-person tracks!
    if script and script.scenes:
        scenes = script.scenes
        if is_visual_only:
            viz_scenes = sum(1 for s in scenes if s.visual_type in ("diagram", "code", "terminal"))
            rich_code = sum(1 for s in scenes if s.code_snippet and len(s.code_snippet.strip()) >= 12)
            viz_pts = (10 if viz_scenes >= max(1, len(scenes) - 1) else 6) + (10 if rich_code >= max(1, len(scenes) - 2) else 5)
            add("character_realism_and_animation", "animation", viz_pts >= 15, 20, f"Visual-only mode ({visual_mode}): {viz_scenes}/{len(scenes)} diagram/code scenes, {rich_code}/{len(scenes)} rich cards", earned=viz_pts)
        else:
            lip_scenes = sum(1 for s in scenes if s.lip_sync_data and len(s.lip_sync_data) > 0)
            action_scenes = sum(1 for s in scenes if s.character_action and s.character_action != "static")
            cast_3d = sum(1 for s in scenes if has_3d_cast_asset(s.character_slug))
            realism_pts = (8 if cast_3d >= max(1, len(scenes) // 2) else 5) + (6 if lip_scenes >= len(scenes) - 1 else 3) + (6 if action_scenes == len(scenes) else 3)
            add("character_realism_and_animation", "animation", realism_pts >= 15, 20, f"3D CGI cast scenes={cast_3d}/{len(scenes)}, lip-sync={lip_scenes}/{len(scenes)}, animated actions={action_scenes}/{len(scenes)}", earned=realism_pts)
    else:
        add("character_realism_and_animation", "animation", False, 20, "Missing animation data")

    # 3. STORY CONTINUITY (15 pts)
    if script:
        sv = validate_story(script)
        script.story_validation = sv
        db.commit()
        s_pts = round((sv["score"] / 100.0) * 15.0, 1)
        is_offline_tpl = (script.ai_provider_used or "") == "template_offline"
        if is_offline_tpl:
            s_pts = min(s_pts, 5.0)
        add(
            "story_continuity",
            "story",
            (sv["score"] >= 75.0) and (not is_offline_tpl),
            15,
            ("OFFLINE FALLBACK TEMPLATE — click Re-Script & Re-Render for real AI content! " if is_offline_tpl else "")
            + f"Story score {sv['score']}/100 ({len(sv['warnings'])} warn, {len(sv['issues'])} issues)",
            earned=s_pts,
        )
    else:
        add("story_continuity", "story", False, 15, "No script linked")

    # 4. SCENE COMPOSITION (15 pts)
    if script and script.scenes:
        shots = len({s.shot_type for s in script.scenes})
        bgs = len({s.background_slug for s in script.scenes})
        cams = len({s.camera_direction for s in script.scenes})
        comp_pts = min(15, (5 if shots >= 3 else 3) + (5 if bgs >= 2 else 3) + (5 if cams >= 3 else 3))
        add("scene_composition", "composition", comp_pts >= 12, 15, f"{shots} shot framings, {bgs} sets, {cams} camera styles", earned=comp_pts)
    else:
        add("scene_composition", "composition", False, 15, "Missing composition metadata")

    # 5. AUDIO & DIALOGUE (10 pts)
    mean_db, max_db = _measure_volume_db(str(local_mp4)) if audio_stream else (None, None)
    silence_ratio = _measure_silence_ratio(str(local_mp4), actual_dur) if audio_stream else 1.0
    aud_ok = bool(audio_stream and mean_db is not None and mean_db > -40.0)
    mix_ok = bool(aud_ok and (max_db is None or max_db <= -0.1) and silence_ratio < 0.35)
    add("audio_track_exists", "audio", aud_ok, 5, f"Mean {mean_db:.1f} dB" if mean_db is not None else "Missing audio", critical=True)
    add("audio_mix_quality", "audio", mix_ok, 5, f"Peak {max_db:.1f} dB, silence {silence_ratio * 100:.1f}%" if max_db is not None else "N/A")

    # 6. SUBTITLES & READABILITY (10 pts)
    sub_ok = False
    sub_detail = "Missing subtitles"
    last_end = 0.0
    if video.subtitle_storage_key and storage.exists(video.subtitle_storage_key):
        srt_text = storage.get_local_path(video.subtitle_storage_key).read_text(encoding="utf-8", errors="ignore")
        cues, last_end = _parse_srt_end_sec(srt_text)
        diff = abs(last_end - actual_dur) if actual_dur > 0 else 999.0
        # Account for the dedicated 2.6s Axisora Forge brand outro appended after the last dialogue cue
        sub_ok = cues >= 1 and diff <= 4.0
        sub_detail = f"{cues} cues, ends {last_end:.1f}s vs {actual_dur:.1f}s (diff {diff:.1f}s incl. brand outro)"
    add("subtitles_and_readability", "subtitles", sub_ok, 10, sub_detail, critical=True)

    # 7. BRANDING & ENDING (5 pts)
    end_ok = False
    outro_len = 0.0
    has_dedicated_outro = bool(actual_dur > 0 and last_end > 0 and 1.5 <= (actual_dur - last_end) <= 4.2)
    if script and script.scenes:
        last_s = sorted(script.scenes, key=lambda x: x.scene_order)[-1]
        outro_len = round(actual_dur - last_end, 1) if has_dedicated_outro else float(last_s.actual_audio_sec or last_s.duration_sec or 0.0)
        branded_text = f"{last_s.heading} {last_s.dialogue_text} {last_s.subtitle_text} {script.cta or ''} {script.closing_statement or ''}".lower()
        end_ok = has_dedicated_outro or ("axisora" in branded_text and outro_len <= 9.0)
    add("branding_and_ending", "branding", end_ok, 5, f"Dedicated brand outro={has_dedicated_outro}, len={outro_len:.1f}s")

    # 8. COVER & THUMBNAIL (5 pts)
    covers = db.query(VideoCover).filter(VideoCover.video_id == video.id).all()
    has_reel = any(c.platform_format == "reel_cover_9x16" and c.storage_key for c in covers)
    has_yt = any(c.platform_format == "youtube_thumb_16x9" and c.storage_key for c in covers)
    cov_pts = (2.5 if has_reel else 0.0) + (2.5 if has_yt else 0.0)
    add("cover_and_thumbnail", "cover", has_reel and has_yt, 5, f"Reel cover={has_reel}, YouTube thumb={has_yt}, concepts={len(covers)}", earned=cov_pts)

    total_w = sum(c["weight"] for c in checks) or 1
    earned = sum(c.get("earned_override", c["weight"] if c["passed"] else 0.0) for c in checks)
    overall = round((earned / total_w) * 100.0, 1)

    tech_cats = [c for c in checks if c["category"] in ("technical", "audio", "subtitles")]
    creat_cats = [c for c in checks if c["category"] in ("hook", "animation", "story", "composition", "branding", "cover")]
    video.technical_qa_score = round((sum(c.get("earned_override", c["weight"] if c["passed"] else 0.0) for c in tech_cats) / max(1, sum(c["weight"] for c in tech_cats))) * 100.0, 1)
    video.creative_qa_score = round((sum(c.get("earned_override", c["weight"] if c["passed"] else 0.0) for c in creat_cats) / max(1, sum(c["weight"] for c in creat_cats))) * 100.0, 1)

    passed = len(failures) == 0 and overall >= APPROVAL_THRESHOLD
    report = QualityReport(
        video_id=video.id, overall_score=overall, passed=passed,
        checks=checks, failures=failures, warnings=warnings, ffprobe_summary=ffprobe_summary,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
