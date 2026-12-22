"""Upgraded animated video renderer: articulated multi-frame SVG characters, lip-sync, camera moves, independent audio mix & version hashing."""
import hashlib
import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Optional

from sqlalchemy.orm import Session

from app.models.content import Character, Scene, Script, VoiceProfile
from app.models.media import GeneratedAsset, Video, VideoApproval
from app.services.budget import record_usage
from app.services.content_engine import resolve_visual_mode
from app.services.cover_engine import generate_cover_suite
from app.services.notifications import create_notification
from app.services.qa_engine import run_quality_checks
from app.services.storage import get_storage, get_temp_dir
from app.services.story_validator import validate_story
from app.services.tts_engine import generate_bgm_bed, generate_sfx, probe_duration_sec, synthesize_scene_dialogue_lines
from app.services.visual_engine import compose_thumbnail, render_animated_scene_frames

logger = logging.getLogger(__name__)

FORMAT_PRESETS: dict[str, dict] = {
    "reels_9x16": {"width": 1080, "height": 1920, "fps": 30, "video_bitrate": "3600k", "audio_bitrate": "128k", "label": "Instagram Reels (9:16)"},
    "shorts_9x16": {"width": 1080, "height": 1920, "fps": 30, "video_bitrate": "3600k", "audio_bitrate": "128k", "label": "YouTube Shorts (9:16)"},
    "youtube_16x9": {"width": 1920, "height": 1080, "fps": 30, "video_bitrate": "4800k", "audio_bitrate": "192k", "label": "YouTube Landscape (16:9)"},
}


def compute_metadata_hash(video: Video) -> str:
    payload = json.dumps({"title": video.title, "metadata_pack": video.metadata_pack or {}}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def invalidate_video_approval(db: Session, video: Video, reason: str = "Content or metadata modified") -> None:
    """Enforce Approval-First: any edit after approval invalidates prior approval records."""
    if video.approval_status == "Approved":
        db.query(VideoApproval).filter(VideoApproval.video_id == video.id, VideoApproval.is_active.is_(True)).update({"is_active": False})
        video.approval_status = "Invalidated"
        video.approved_at = None
        video.approved_by = ""
        db.add(VideoApproval(
            video_id=video.id,
            version_number=video.version_number,
            video_version_hash=video.video_version_hash,
            metadata_hash=video.metadata_hash,
            decision="invalidated",
            notes=reason,
            decided_by="system",
            is_active=False,
        ))
        db.commit()


def _fmt_srt_time(seconds: float) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"


def _write_srt(cues: list[tuple[float, float, str]], out_srt: Path) -> Path:
    lines = []
    for idx, (start, end, text) in enumerate(cues, start=1):
        lines.append(f"{idx}\n{_fmt_srt_time(start)} --> {_fmt_srt_time(end)}\n{(text or '').strip().replace(chr(10), ' ')}\n")
    out_srt.write_text("\n".join(lines), encoding="utf-8")
    return out_srt


def _camera_filter(camera_direction: str, width: int, height: int, fps: int, duration_sec: float) -> str:
    # Camera parallax & subtle push-in now run INSIDE visual_engine.py on the scene layer ONLY,
    # keeping subtitle chrome, logo, hook banner & watermark 100% locked and uncropped!
    _ = (camera_direction, duration_sec)
    return f"fps={fps},scale={width}:{height},eq=contrast=1.04:saturation=1.05,noise=alls=2.2:allf=t,format=yuv420p"


def _encode_animated_scene_clip(
    frames_dir: Path,
    audio_path: Path,
    duration_sec: float,
    out_mp4: Path,
    width: int,
    height: int,
    fps: int,
    anim_fps: int,
    video_bitrate: str,
    camera_direction: str = "zoom_in",
) -> Path:
    vf = _camera_filter(camera_direction, width, height, fps, duration_sec)
    cmd = [
        "ffmpeg", "-y",
        "-framerate", str(anim_fps),
        "-i", str(frames_dir / "f_%04d.jpg"),
        "-i", str(audio_path),
        "-vf", vf,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-b:v", video_bitrate,
        "-maxrate", video_bitrate,
        "-bufsize", "6000k",
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        "-t", f"{duration_sec:.3f}",
        "-shortest",
        str(out_mp4),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg animated scene encode failed: {res.stderr[-500:]}")
    return out_mp4


def _register_asset(
    db: Session,
    script_id: Optional[int],
    scene_id: Optional[int],
    asset_type: str,
    storage_key: str,
    mime_type: str,
    size_bytes: int,
    sha256_hash: str,
    backend_name: str,
    meta: Optional[dict] = None,
) -> GeneratedAsset:
    a = GeneratedAsset(
        script_id=script_id, scene_id=scene_id, asset_type=asset_type,
        storage_backend=backend_name, storage_key=storage_key, mime_type=mime_type,
        size_bytes=size_bytes, sha256_hash=sha256_hash, meta=meta or {},
    )
    db.add(a)
    return a


def _build_scene_dialogue_lines(scene: Scene) -> list[dict]:
    if scene.dialogue_lines and isinstance(scene.dialogue_lines, list) and len(scene.dialogue_lines) > 0:
        return scene.dialogue_lines
    return [{
        "speaker_id": scene.character_slug or "senior-dev",
        "text": scene.dialogue_text or scene.subtitle_text or scene.heading,
        "emotion": scene.emotion or "neutral",
        "action": scene.character_action or "talk",
        "expression": scene.expression or "neutral",
        "pause_after_ms": scene.pause_after_ms or 220,
    }]


def render_video_from_script(
    db: Session,
    script: Script,
    format_preset: str = "reels_9x16",
    existing_video: Optional[Video] = None,
    include_bgm: bool = True,
    anim_fps: int = 15,
) -> Video:
    """Full upgraded animated rendering pipeline: Story Check -> Multi-Speaker AI Voice -> Lip-Sync -> Articulated Frames -> Camera -> Audio Mix -> QA."""
    preset = FORMAT_PRESETS.get(format_preset, FORMAT_PRESETS["reels_9x16"])
    width, height, fps = preset["width"], preset["height"], preset["fps"]
    storage = get_storage()
    backend_name = storage.__class__.__name__.replace("StorageBackend", "").lower()

    # Refresh story consistency validation before rendering
    story_val = validate_story(script)
    script.story_validation = story_val
    db.commit()

    video = existing_video or Video(
        script_id=script.id,
        title=script.title,
        format_preset=format_preset,
        width=width,
        height=height,
        fps=fps,
        status="Generating",
        approval_status="Pending Review",
        metadata_pack=script.metadata_pack or {},
    )
    if not existing_video:
        db.add(video)
        db.flush()
    else:
        invalidate_video_approval(db, video, reason="Video re-rendered with new version.")
        video.version_number += 1

    video.status = "Generating"
    video.render_attempts += 1
    video.error_message = ""
    video.render_progress_pct = 5.0
    video.render_stage = "Preparing voices & story validation"
    video.width = width
    video.height = height
    video.fps = fps
    video.format_preset = format_preset
    db.commit()
    db.refresh(video)

    work_dir = get_temp_dir(f"render_anim_v{video.id}_try_{video.render_attempts}")

    try:
        scenes = sorted(script.scenes, key=lambda s: s.scene_order)
        if not scenes:
            raise ValueError("Script contains no scenes to render.")
        visual_mode = resolve_visual_mode(script.series, script.category)
        show_char = (visual_mode == "sitcom_cast")
        series_slug = (script.series.slug if script.series else "") or ""

        voice_by_id = {vp.id: vp for vp in db.query(VoiceProfile).all()}
        default_vp = next(iter(voice_by_id.values()), None)
        char_voice_map: dict[str, VoiceProfile] = {}
        for ch in db.query(Character).all():
            if ch.voice_profile_id and ch.voice_profile_id in voice_by_id:
                char_voice_map[ch.slug] = voice_by_id[ch.voice_profile_id]

        mix_cfg = script.audio_mix or {"dialogue_gain": 1.0, "bgm_gain": 0.16, "sfx_gain": 0.42}
        total_scenes = len(scenes)
        clip_paths: list[Path] = []
        audio_paths: list[Path] = []
        sfx_events: list[tuple[float, Path]] = []
        srt_cues: list[tuple[float, float, str]] = []
        cursor_sec = 0.0

        # Step 0 (Workflow Thumbnail): Generate high-CTR platform covers FIRST so we can
        # attach the matching cover as the opening 0.85s frame inside the MP4 (crucial for Shorts swipe feed!)
        video.render_stage = "Generating high-CTR thumbnail & covers"
        video.render_progress_pct = 6.0
        db.commit()
        cover_intro_dur = 0.0
        chosen_cover_key = ""
        try:
            covers = generate_cover_suite(db, video, visual_mode=visual_mode, series_slug=series_slug)
            target_fmt = "reel_cover_9x16" if height >= width else "youtube_thumb_16x9"
            sel = next((c for c in covers if c.platform_format == target_fmt and c.is_selected), None) or next((c for c in covers if c.platform_format == target_fmt), None)
            if sel and sel.storage_key and storage.exists(sel.storage_key):
                chosen_cover_key = sel.storage_key
                cover_png = storage.get_local_path(sel.storage_key)
                cover_intro_dur = 0.85
                intro_wav = work_dir / "intro_cover.wav"
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{cover_intro_dur:.2f}", "-c:a", "pcm_s16le", str(intro_wav)],
                    capture_output=True, check=True, timeout=30,
                )
                intro_mp4 = work_dir / "clip_00_cover_intro.mp4"
                n_intro_frames = max(12, int(round(cover_intro_dur * fps)))
                # Subtle energetic zoom-in 1.00 -> 1.04 so the opening 0.85s thumbnail feels alive & intentional!
                vf_intro = (
                    f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},"
                    f"zoompan=z='min(1.04,1+0.04*on/{n_intro_frames})':d={n_intro_frames}:s={width}x{height}:fps={fps},"
                    f"eq=contrast=1.04:saturation=1.06,format=yuv420p"
                )
                res_in = subprocess.run(
                    [
                        "ffmpeg", "-y", "-loop", "1", "-t", f"{cover_intro_dur:.2f}", "-i", str(cover_png),
                        "-i", str(intro_wav), "-vf", vf_intro,
                        "-c:v", "libx264", "-preset", "veryfast", "-b:v", preset["video_bitrate"],
                        "-maxrate", preset["video_bitrate"], "-bufsize", "6000k",
                        "-c:a", "aac", "-ar", "44100", "-ac", "2", "-b:a", "128k",
                        "-t", f"{cover_intro_dur:.2f}", "-shortest", str(intro_mp4),
                    ],
                    capture_output=True, text=True, timeout=90,
                )
                if res_in.returncode == 0 and intro_mp4.exists():
                    clip_paths.append(intro_mp4)
                    audio_paths.append(intro_wav)
                    intro_sfx = generate_sfx("whoosh", work_dir / "sfx_cover_intro.wav")
                    if intro_sfx:
                        sfx_events.append((0.02, intro_sfx))
                    cursor_sec += cover_intro_dur
                    logger.info("Embedded %.2fs high-CTR cover intro into video #%s (%s)", cover_intro_dur, video.id, target_fmt)
                else:
                    logger.warning("Cover intro encode failed (%s); continuing without intro frame", res_in.stderr[-250:])
                    cover_intro_dur = 0.0
        except Exception as exc:
            logger.warning("Pre-render cover generation skipped: %s", exc)
            cover_intro_dur = 0.0

        for idx, scene in enumerate(scenes, start=1):
            video.render_stage = f"Animating scene {idx}/{total_scenes}: {scene.heading}"
            video.render_progress_pct = round(8.0 + ((idx - 1) / total_scenes) * 70.0, 1)
            db.commit()

            lines = _build_scene_dialogue_lines(scene)
            scene_wav = work_dir / f"scene_{idx:02d}.wav"
            tts_bundle = synthesize_scene_dialogue_lines(
                db=db,
                lines=lines,
                out_wav=scene_wav,
                char_voice_map=char_voice_map,
                default_voice=voice_by_id.get(scene.voice_profile_id) or default_vp,
                video_id=video.id,
            )
            actual_dur = max(1.8, tts_bundle["duration_sec"])
            scene.actual_audio_sec = actual_dur
            scene.lip_sync_data = tts_bundle["lip_sync_data"]

            aud_key, aud_size, aud_hash = storage.put_file(scene_wav, f"videos/{video.id}/audio/scene_{idx:02d}.wav", "audio/wav")
            scene.audio_path = aud_key
            _register_asset(db, script.id, scene.id, "audio", aud_key, "audio/wav", aud_size, aud_hash, backend_name, {"providers": tts_bundle["providers_used"]})

            # Generate fresh photorealistic 9:16/16:9 office scene keyframe via Gemini Image API ONLY for sitcom_cast mode
            ai_photo_path = None
            if show_char and scene.visual_type == "character" and idx != total_scenes:
                try:
                    from app.services.media_providers.gemini_image import generate_photoreal_scene_image
                    ar = "9:16" if height >= width else "16:9"
                    ai_photo_path = generate_photoreal_scene_image(
                        db=db,
                        scene_description=scene.description or scene.heading,
                        visual_instructions=scene.visual_instructions or "",
                        expression=scene.expression or "neutral",
                        aspect_ratio=ar,
                    )
                except Exception as exc:
                    logger.warning("Gemini photoreal keyframe skipped for scene %s: %s", idx, exc)

            # Render real multi-frame animated sequence for this scene
            frames_dir = work_dir / f"frames_{idx:02d}"
            _, poster_png = render_animated_scene_frames(
                out_dir=frames_dir,
                width=width,
                height=height,
                duration_sec=actual_dur,
                background_slug=scene.background_slug,
                character_slug=scene.character_slug,
                heading=scene.heading,
                subtitle_text=scene.subtitle_text or scene.dialogue_text,
                line_timings=tts_bundle["line_timings"],
                lip_sync_data=tts_bundle["lip_sync_data"],
                visual_type=scene.visual_type,
                expression=scene.expression,
                character_action=scene.character_action or "talk",
                secondary_character_slug=scene.secondary_character_slug,
                secondary_character_action=scene.secondary_character_action or "idle",
                shot_type=scene.shot_type or "medium",
                code_snippet=scene.code_snippet,
                on_screen_text=scene.on_screen_text,
                highlight_keywords=scene.highlight_keywords or None,
                subtitle_style=script.subtitle_style or "comedy",
                series_badge="AXISORA FORGE",
                brand_tagline="Learn. Build. Laugh. Grow.",
                scene_index=idx,
                total_scenes=total_scenes,
                is_end_screen=False,
                is_rewind_flashback=bool(scene.is_rewind_flashback),
                anim_fps=anim_fps,
                scene_photo_path=ai_photo_path,
                visual_mode=visual_mode,
                show_character=show_char,
                series_slug=series_slug,
            )

            img_key, img_size, img_hash = storage.put_file(poster_png, f"videos/{video.id}/frames/scene_{idx:02d}.png", "image/png")
            scene.frame_path = img_key
            _register_asset(db, script.id, scene.id, "image", img_key, "image/png", img_size, img_hash, backend_name)

            # Prepare SFX
            if scene.sound_effect and scene.sound_effect.lower() != "none":
                sfx_wav = work_dir / f"sfx_{idx:02d}.wav"
                sfx_file = generate_sfx(scene.sound_effect, sfx_wav)
                if sfx_file:
                    sfx_events.append((cursor_sec, sfx_file))

            # Encode animated sequence + FFmpeg camera move + audio
            clip_mp4 = work_dir / f"clip_{idx:02d}.mp4"
            _encode_animated_scene_clip(
                frames_dir=frames_dir,
                audio_path=scene_wav,
                duration_sec=actual_dur,
                out_mp4=clip_mp4,
                width=width,
                height=height,
                fps=fps,
                anim_fps=anim_fps,
                video_bitrate=preset["video_bitrate"],
                camera_direction=scene.camera_direction or "zoom_in",
            )
            clip_key, _, _ = storage.put_file(clip_mp4, f"videos/{video.id}/clips/scene_{idx:02d}.mp4", "video/mp4")
            scene.scene_clip_path = clip_key
            clip_paths.append(clip_mp4)
            audio_paths.append(scene_wav)

            # Exact per-line SRT cues
            for lt in tts_bundle["line_timings"]:
                srt_cues.append((cursor_sec + lt["start"], cursor_sec + lt["end"] - 0.04, lt["text"]))
            cursor_sec += actual_dur

            # Free frame JPEG folder immediately to keep disk lean
            shutil.rmtree(frames_dir, ignore_errors=True)

        # Append a dedicated SHORT (2.6s) Axisora Forge brand outro AFTER the final punchline scene
        # so the last dialogue scene shows its real characters & punchline instead of a static logo!
        outro_dur = 2.6
        outro_frames = work_dir / "frames_outro"
        outro_wav = work_dir / "outro_silent.wav"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", f"{outro_dur:.2f}", "-c:a", "pcm_s16le", str(outro_wav)],
            capture_output=True, check=True, timeout=30,
        )
        render_animated_scene_frames(
            out_dir=outro_frames, width=width, height=height, duration_sec=outro_dur,
            background_slug="dev-office", character_slug="senior-dev", heading="Axisora Forge",
            subtitle_text="", line_timings=[], lip_sync_data=[], visual_type="title_card",
            expression="happy", shot_type="medium", on_screen_text="",
            series_badge="AXISORA FORGE", brand_tagline="Learn. Build. Laugh. Grow.",
            scene_index=total_scenes + 1, total_scenes=total_scenes + 1,
            is_end_screen=True, anim_fps=anim_fps,
        )
        outro_mp4 = work_dir / "clip_outro.mp4"
        _encode_animated_scene_clip(
            frames_dir=outro_frames, audio_path=outro_wav, duration_sec=outro_dur,
            out_mp4=outro_mp4, width=width, height=height, fps=fps, anim_fps=anim_fps,
            video_bitrate=preset["video_bitrate"], camera_direction="zoom_in",
        )
        outro_ding = work_dir / "sfx_outro.wav"
        ding_file = generate_sfx("ding", outro_ding)
        if ding_file:
            sfx_events.append((cursor_sec + 0.05, ding_file))
        clip_paths.append(outro_mp4)
        audio_paths.append(outro_wav)
        cursor_sec += outro_dur
        shutil.rmtree(outro_frames, ignore_errors=True)

        db.commit()

        video.render_stage = "Compositing timeline & mixing audio tracks"
        video.render_progress_pct = 82.0
        db.commit()

        concat_list = work_dir / "clips.txt"
        concat_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in clip_paths), encoding="utf-8")
        raw_concat = work_dir / "concat_raw.mp4"
        res_cat = subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(raw_concat)],
            capture_output=True, text=True, timeout=180,
        )
        if res_cat.returncode != 0:
            raise RuntimeError(f"FFmpeg concat failed: {res_cat.stderr[-500:]}")

        aud_list = work_dir / "audios.txt"
        aud_list.write_text("\n".join(f"file '{p.as_posix()}'" for p in audio_paths), encoding="utf-8")
        vo_master = work_dir / "voiceover_master.wav"
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(aud_list), "-c", "copy", str(vo_master)], capture_output=True, check=True, timeout=60)

        # Independent Dialogue / BGM / SFX gain mixing (audible warm bed including brand outro!)
        final_audio = work_dir / "audio_master.wav"
        d_gain = float(mix_cfg.get("dialogue_gain", 1.0))
        b_gain = float(mix_cfg.get("bgm_gain", 0.36))
        s_gain = float(mix_cfg.get("sfx_gain", 0.45))

        if include_bgm or sfx_events:
            inputs = ["-i", str(vo_master)]
            filter_parts = [f"[0:a]volume={d_gain:.2f}[vo]"]
            mix_labels = ["[vo]"]
            input_idx = 1

            if include_bgm:
                bgm_wav = work_dir / "bgm.wav"
                generate_bgm_bed(bgm_wav, duration_sec=cursor_sec, mood=scenes[0].music_cue or "comedy")
                inputs += ["-i", str(bgm_wav)]
                filter_parts.append(f"[{input_idx}:a]volume={b_gain:.2f}[bgm]")
                mix_labels.append("[bgm]")
                input_idx += 1

            for s_i, (start_sec, sfx_path) in enumerate(sfx_events[:14]):
                delay_ms = max(0, int(round(start_sec * 1000)))
                inputs += ["-i", str(sfx_path)]
                filter_parts.append(f"[{input_idx}:a]adelay={delay_ms}|{delay_ms},volume={s_gain:.2f}[sfx{s_i}]")
                mix_labels.append(f"[sfx{s_i}]")
                input_idx += 1

            filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2:normalize=0,loudnorm=I=-13.0:TP=-0.8:LRA=6,alimiter=limit=0.92[aout]")
            mix_res = subprocess.run(
                ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filter_parts), "-map", "[aout]", "-ar", "44100", "-ac", "2", str(final_audio)],
                capture_output=True, text=True, timeout=120,
            )
            if mix_res.returncode != 0:
                logger.warning("Audio mix failed (%s); falling back to dialogue master", mix_res.stderr[-250:])
                shutil.copy2(vo_master, final_audio)
        else:
            shutil.copy2(vo_master, final_audio)

        final_mp4 = work_dir / "final.mp4"
        mux_res = subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(raw_concat), "-i", str(final_audio),
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", preset["audio_bitrate"], "-ar", "44100", "-ac", "2",
                "-shortest", "-movflags", "+faststart", str(final_mp4),
            ],
            capture_output=True, text=True, timeout=180,
        )
        if mux_res.returncode != 0:
            raise RuntimeError(f"FFmpeg final mux failed: {mux_res.stderr[-500:]}")

        srt_path = _write_srt(srt_cues, work_dir / "subtitles.srt")
        if chosen_cover_key and storage.exists(chosen_cover_key):
            thm_key = chosen_cover_key
            thm_size = storage.get_local_path(chosen_cover_key).stat().st_size
            thm_hash = hashlib.sha256(storage.get_local_path(chosen_cover_key).read_bytes()).hexdigest()
        else:
            thumb_path = work_dir / "thumbnail.png"
            compose_thumbnail(
                out_png=thumb_path, width=width, height=height,
                title=script.title, character_slug=scenes[0].character_slug or "junior-java-dev",
                expression="shocked", badge_text="AXISORA FORGE",
            )
            thm_key, thm_size, thm_hash = storage.put_file(thumb_path, f"videos/{video.id}/thumbnail.png", "image/png")

        vid_key, vid_size, vid_hash = storage.put_file(final_mp4, f"videos/{video.id}/{format_preset}.mp4", "video/mp4")
        sub_key, sub_size, sub_hash = storage.put_file(srt_path, f"videos/{video.id}/subtitles.srt", "text/plain; charset=utf-8")
        am_key, _, _ = storage.put_file(final_audio, f"videos/{video.id}/audio_master.wav", "audio/wav")

        _register_asset(db, script.id, None, "video", vid_key, "video/mp4", vid_size, vid_hash, backend_name, {"preset": format_preset, "version": video.version_number})
        _register_asset(db, script.id, None, "subtitle", sub_key, "text/plain", sub_size, sub_hash, backend_name)
        _register_asset(db, script.id, None, "thumbnail", thm_key, "image/png", thm_size, thm_hash, backend_name)

        actual_video_dur = probe_duration_sec(final_mp4)
        video.video_storage_key = vid_key
        video.subtitle_storage_key = sub_key
        video.thumbnail_storage_key = thm_key
        video.audio_storage_key = am_key
        video.file_size_bytes = vid_size
        video.content_hash = vid_hash
        video.video_version_hash = vid_hash
        video.metadata_hash = compute_metadata_hash(video)
        video.duration_sec = round(actual_video_dur, 2)
        video.render_progress_pct = 94.0
        video.render_stage = "Running technical & creative QA"
        video.status = "Quality Check"
        video.approval_status = "Pending Review"
        video.render_cost_inr = 0.0
        db.commit()

        record_usage(
            db, provider="ffmpeg_local", service_type="video", operation="animated_video_render",
            model=format_preset, units=actual_video_dur, video_id=video.id, script_id=script.id,
            meta={"size_bytes": vid_size, "scenes": total_scenes, "anim_fps": anim_fps},
        )

        # Cover suite already generated & embedded as 0.85s intro frame; only regenerate if missing
        if not chosen_cover_key:
            video.render_stage = "Generating Reel covers & YouTube thumbnails"
            video.render_progress_pct = 90.0
            db.commit()
            try:
                generate_cover_suite(db, video, visual_mode=visual_mode, series_slug=series_slug)
            except Exception as exc:
                logger.warning("Cover suite generation skipped: %s", exc)

        # Mandatory Technical + Creative QA (80/100 threshold)
        report = run_quality_checks(db, video, script)
        video.qa_score = report.overall_score
        video.qa_passed = report.passed
        video.render_progress_pct = 100.0
        video.render_stage = "Complete"
        video.status = "Awaiting Approval" if report.passed else "Failed"
        if not report.passed:
            video.error_message = "; ".join(report.failures[:4])
            create_notification(db, f"QA Blocked Video #{video.id}", f"'{video.title}' scored {report.overall_score:.1f}/100 (need 80+). {video.error_message}", level="warning", category="qa")
        else:
            script.status = "rendered"
            create_notification(db, f"Animated Video Ready for Approval (#{video.id})", f"'{video.title}' ({actual_video_dur:.1f}s) passed QA ({report.overall_score:.1f}/100).", level="success", category="qa")
        db.commit()
        db.refresh(video)
        return video
    except Exception as exc:
        logger.exception("Animated video rendering failed for video #%s", video.id)
        video.status = "Failed"
        video.render_stage = "Failed"
        video.error_message = str(exc)[:500]
        db.commit()
        create_notification(db, f"Render Failed (#{video.id})", f"'{video.title}': {video.error_message}", level="error", category="qa")
        raise
    finally:
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)


def rerender_single_scene(db: Session, video: Video, scene_order: int, anim_fps: int = 15) -> Video:
    """Re-render ONLY the specified scene clip, re-concat with cached clips,
    invalidate prior approval, update hashes, and re-run automated QA.
    """
    if not video.script_id:
        raise ValueError("Video has no linked script.")
    script = db.query(Script).filter(Script.id == video.script_id).first()
    if not script:
        raise ValueError("Linked script not found.")
    scenes = sorted(script.scenes, key=lambda s: s.scene_order)
    target = next((s for s in scenes if s.scene_order == scene_order), None)
    if not target:
        raise ValueError(f"Scene #{scene_order} not found.")

    storage = get_storage()
    preset = FORMAT_PRESETS.get(video.format_preset, FORMAT_PRESETS["reels_9x16"])
    width, height, fps = preset["width"], preset["height"], preset["fps"]
    work_dir = get_temp_dir(f"rerender_v{video.id}_s{scene_order}")

    try:
        invalidate_video_approval(db, video, reason=f"Scene #{scene_order} regenerated.")
        video.version_number += 1
        video.render_stage = f"Regenerating scene #{scene_order}: {target.heading}"
        video.render_progress_pct = 35.0
        db.commit()

        voice_by_id = {vp.id: vp for vp in db.query(VoiceProfile).all()}
        default_vp = next(iter(voice_by_id.values()), None)
        char_voice_map = {c.slug: voice_by_id[c.voice_profile_id] for c in db.query(Character).all() if c.voice_profile_id in voice_by_id}

        scene_wav = work_dir / f"scene_{scene_order:02d}.wav"
        tts_bundle = synthesize_scene_dialogue_lines(
            db=db, lines=_build_scene_dialogue_lines(target), out_wav=scene_wav,
            char_voice_map=char_voice_map, default_voice=voice_by_id.get(target.voice_profile_id) or default_vp,
            video_id=video.id,
        )
        actual_dur = max(1.8, tts_bundle["duration_sec"])
        target.actual_audio_sec = actual_dur
        target.lip_sync_data = tts_bundle["lip_sync_data"]
        aud_key, _, _ = storage.put_file(scene_wav, f"videos/{video.id}/audio/scene_{scene_order:02d}.wav", "audio/wav")
        target.audio_path = aud_key

        frames_dir = work_dir / "frames"
        _, poster_png = render_animated_scene_frames(
            out_dir=frames_dir, width=width, height=height, duration_sec=actual_dur,
            background_slug=target.background_slug, character_slug=target.character_slug,
            heading=target.heading, subtitle_text=target.subtitle_text or target.dialogue_text,
            line_timings=tts_bundle["line_timings"], lip_sync_data=tts_bundle["lip_sync_data"],
            visual_type=target.visual_type, expression=target.expression,
            character_action=target.character_action or "talk",
            secondary_character_slug=target.secondary_character_slug,
            secondary_character_action=target.secondary_character_action or "idle",
            shot_type=target.shot_type or "medium", code_snippet=target.code_snippet,
            on_screen_text=target.on_screen_text, highlight_keywords=target.highlight_keywords or None,
            subtitle_style=script.subtitle_style or "comedy", scene_index=scene_order,
            total_scenes=len(scenes), is_end_screen=False,
            is_rewind_flashback=bool(target.is_rewind_flashback), anim_fps=anim_fps,
            visual_mode=resolve_visual_mode(script.series, script.category),
            show_character=(resolve_visual_mode(script.series, script.category) == "sitcom_cast"),
            series_slug=(script.series.slug if script.series else "") or "",
        )
        img_key, _, _ = storage.put_file(poster_png, f"videos/{video.id}/frames/scene_{scene_order:02d}.png", "image/png")
        target.frame_path = img_key

        clip_mp4 = work_dir / f"clip_{scene_order:02d}.mp4"
        _encode_animated_scene_clip(
            frames_dir=frames_dir, audio_path=scene_wav, duration_sec=actual_dur, out_mp4=clip_mp4,
            width=width, height=height, fps=fps, anim_fps=anim_fps,
            video_bitrate=preset["video_bitrate"], camera_direction=target.camera_direction or "zoom_in",
        )
        clip_key, _, _ = storage.put_file(clip_mp4, f"videos/{video.id}/clips/scene_{scene_order:02d}.mp4", "video/mp4")
        target.scene_clip_path = clip_key
        db.commit()

        # Re-concat ALL existing cached clips with this updated clip (super fast -c copy!)
        clip_paths = []
        srt_cues = []
        cursor = 0.0
        for sc in scenes:
            if not sc.scene_clip_path or not storage.exists(sc.scene_clip_path):
                raise RuntimeError(f"Cached clip missing for scene #{sc.scene_order}; run full render once.")
            clip_paths.append(storage.get_local_path(sc.scene_clip_path))
            sd = float(sc.actual_audio_sec or sc.duration_sec or 4.0)
            srt_cues.append((cursor, cursor + sd - 0.04, sc.dialogue_text or sc.subtitle_text))
            cursor += sd

        clist = work_dir / "clips.txt"
        clist.write_text("\n".join(f"file '{p.as_posix()}'" for p in clip_paths), encoding="utf-8")
        final_mp4 = work_dir / "final_patched.mp4"
        res = subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(clist), "-c", "copy", "-movflags", "+faststart", str(final_mp4)],
            capture_output=True, text=True, timeout=120,
        )
        if res.returncode != 0:
            raise RuntimeError(f"Concat after single-scene retry failed: {res.stderr[-400:]}")

        srt_path = _write_srt(srt_cues, work_dir / "subtitles.srt")
        vid_key, vid_size, vid_hash = storage.put_file(final_mp4, f"videos/{video.id}/{video.format_preset}.mp4", "video/mp4")
        sub_key, _, _ = storage.put_file(srt_path, f"videos/{video.id}/subtitles.srt", "text/plain; charset=utf-8")
        video.video_storage_key = vid_key
        video.subtitle_storage_key = sub_key
        video.file_size_bytes = vid_size
        video.content_hash = vid_hash
        video.video_version_hash = vid_hash
        video.metadata_hash = compute_metadata_hash(video)
        video.duration_sec = round(probe_duration_sec(final_mp4), 2)
        video.approval_status = "Pending Review"
        video.render_progress_pct = 100.0
        video.render_stage = f"Scene #{scene_order} updated"
        db.commit()

        report = run_quality_checks(db, video, script)
        video.qa_score = report.overall_score
        video.qa_passed = report.passed
        video.status = "Awaiting Approval" if report.passed else "Failed"
        db.commit()
        db.refresh(video)
        return video
    finally:
        if work_dir.exists():
            shutil.rmtree(work_dir, ignore_errors=True)
