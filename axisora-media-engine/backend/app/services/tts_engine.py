"""Modular AI voice provider, emotion prosody, pronunciation dictionary, SFX & BGM mixer."""
import asyncio
import json
import logging
import math
import re
import subprocess
import wave
from pathlib import Path
from typing import Any, Optional

import numpy as np
from sqlalchemy.orm import Session

from app.models.content import PronunciationEntry, VoiceProfile
from app.services.budget import check_budget_allowed, estimate_cost_usd, record_usage
from app.services.lip_sync import extract_mouth_timeline

logger = logging.getLogger(__name__)

# Default Indian-tech pronunciation rules (extended dynamically by DB pronunciation_entries table)
DEFAULT_PRONUNCIATION_DICT = {
    "NullPointerException": "Null Pointer Exception",
    "Spring Boot": "Spring Boot",
    "API": "A P I",
    "APIs": "A P I s",
    "REST": "Rest",
    "SQL": "S Q L",
    "UPI": "U P I",
    "JWT": "J W T",
    "JVM": "J V M",
    "JSON": "Jay-son",
    "CORS": "Cores",
    "CI/CD": "C I, C D",
    "DB": "database",
    "DBA": "D B A",
    "PROD": "production",
    "env": "environment",
    "config": "configuration",
    "OAuth": "Oh Auth",
    "NaN": "not a number",
    "kubectl": "kube control",
    "Axisora": "Axe-ee-sora",
}

# Emotion -> (rate_delta_pct, pitch_delta_hz)
EMOTION_PROSODY: dict[str, tuple[int, int]] = {
    "neutral": (0, 0),
    "excited": (10, 6),
    "happy": (6, 4),
    "proud": (2, 2),
    "sarcastic": (-4, -3),
    "angry": (8, -8),
    "panicked": (16, 8),
    "shocked": (6, 10),
    "confused": (-4, 4),
    "whisper": (-12, -5),
    "sad": (-10, -6),
    "calm": (-2, -1),
}


# Native Telugu neural voices (speak Telugu Unicode + English tech terms naturally!)
TELUGU_MALE_VOICE = "te-IN-MohanNeural"
TELUGU_FEMALE_VOICE = "te-IN-ShrutiNeural"

# Automatic Romanized-Teluglish -> Native Telugu Unicode fixer for legacy scripts
# Prevents English TTS or mixed voices from spelling "ga" as "G A", "ra" as "R A", etc.!
TELUGLISH_TO_TELUGU_MAP: dict[str, str] = {
    "arey": "అరే",
    "anna": "అన్నా",
    "annaaa": "అన్నా!",
    "bro": "బ్రో",
    "ra": "రా",
    "ga": "గా",
    "lo": "లో",
    "ki": "కి",
    "ni": "ని",
    "tho": "తో",
    "nenu": "నేను",
    "nuvvu": "నువ్వు",
    "mana": "మన",
    "naa": "నా",
    "naake": "నాకే",
    "ayindi": "అయింది",
    "ayipoyindi": "అయిపోయింది",
    "ayipoyindaa": "అయిపోయిందా",
    "avvadu": "అవ్వదు",
    "avvandi": "అవ్వండి",
    "avthundo": "అవుతుందో",
    "chesa": "చేశా",
    "chesava": "చేశావా",
    "cheste": "చేస్తే",
    "chestava": "చేస్తావా",
    "cheddam": "చేద్దాం",
    "cheyali": "చేయాలి",
    "cheyandi": "చేయండి",
    "cheyyaku": "చెయ్యకు",
    "chesindi": "చేసింది",
    "chesukondi": "చేసుకోండి",
    "cheppalante": "చెప్పాలంటే",
    "chuddam": "చూద్దాం",
    "chudu": "చూడు",
    "telusa": "తెలుసా",
    "teliyadu": "తెలియదు",
    "aagu": "ఆగు",
    "aapey": "ఆపేయ్",
    "ayyo": "అయ్యో",
    "emi": "ఏమి",
    "evaru": "ఎవరు",
    "ento": "ఏంటో",
    "ela": "ఎలా",
    "idi": "ఇది",
    "adi": "అది",
    "anni": "అన్నీ",
    "anukunna": "అనుకున్నా",
    "marchipoyava": "మర్చిపోయావా",
    "ilanti": "ఇలాంటి",
    "kosam": "కోసం",
    "leda": "లేదా",
    "laga": "లాగా",
    "kuda": "కూడా",
    "undochu": "ఉండొచ్చు",
    "untunda": "ఉంటుందా",
    "aithe": "అయితే",
    "kaadu": "కాదు",
    "ippudu": "ఇప్పుడు",
    "eeroju": "ఈరోజు",
    "chala": "చాలా",
    "super": "సూపర్",
    "okati": "ఒకటి",
    "asalu": "అసలు",
    "maaney": "మానేయ్",
}

TELUGLISH_DETECT_WORDS = {
    "arey", "anna", "ayyo", "ayindi", "ayipoyindi", "cheste", "chesava", "cheyali",
    "cheyandi", "avvandi", "avvadu", "avthundo", "telusa", "nuvvu", "nenu", "cheddam",
    "chesukondi", "marchipoyava", "ilanti", "kosam", "chesindi", "cheyyaku", "aapey",
}


def _has_telugu_unicode(text: str) -> bool:
    return any("\u0c00" <= ch <= "\u0c7f" for ch in (text or ""))


def _looks_like_teluglish(text: str) -> bool:
    tokens = re.findall(r"[a-zA-Z]+", (text or "").lower())
    hits = sum(1 for t in tokens if t in TELUGLISH_DETECT_WORDS)
    return hits >= 2 or (hits >= 1 and any(t in ("ga", "ra", "lo", "ki") for t in tokens))


def normalize_telugu_script_for_tts(text: str) -> tuple[str, bool]:
    """Convert Romanized Teluglish particles/verbs to real Telugu Unicode so native
    te-IN neural TTS pronounces them cleanly (fixes 'ga' -> 'G A', 'lo' -> 'low', word splitting!).
    Returns (normalized_text, should_use_telugu_voice).
    """
    raw = (text or "").strip()
    if _has_telugu_unicode(raw):
        return raw, True
    if not _looks_like_teluglish(raw):
        return raw, False

    def _repl(m: re.Match) -> str:
        w = m.group(0)
        return TELUGLISH_TO_TELUGU_MAP.get(w.lower(), w)

    converted = re.sub(r"\b[A-Za-z]+\b", _repl, raw)
    return converted, True


def apply_pronunciation_dict(text: str, db: Optional[Session] = None, lang: str = "en") -> str:
    """Normalize tricky tech terms so Indian English & Telugu TTS speak smoothly without splitting words."""
    out = text or ""
    rules = dict(DEFAULT_PRONUNCIATION_DICT)
    if lang.startswith("te"):
        # Avoid letter-spacing acronyms for Telugu voices (te-IN pronounces API/SQL/UPI more fluidly as words!)
        for skip_k in ("API", "APIs", "SQL", "UPI", "JWT", "JVM", "DBA", "CI/CD", "config"):
            rules.pop(skip_k, None)
    if db is not None:
        try:
            for row in db.query(PronunciationEntry).filter(PronunciationEntry.is_active.is_(True)).all():
                rep = row.phonetic_te if (lang.startswith("te") and row.phonetic_te) else (row.phonetic_en or row.phonetic_te)
                if rep:
                    rules[row.term] = rep
        except Exception:
            pass
    for term, replacement in sorted(rules.items(), key=lambda kv: len(kv[0]), reverse=True):
        out = re.sub(rf"\b{re.escape(term)}\b", replacement, out)
    return out


def _combine_rate(base: str, delta: int) -> str:
    try:
        b = int((base or "+0%").replace("%", "").replace("+", ""))
    except Exception:
        b = 0
    val = max(-30, min(40, b + delta))
    return f"{val:+d}%"


def _combine_pitch(base: str, delta: int) -> str:
    try:
        b = int((base or "+0Hz").replace("Hz", "").replace("+", ""))
    except Exception:
        b = 0
    val = max(-25, min(25, b + delta))
    return f"{val:+d}Hz"


def probe_duration_sec(audio_path: Path) -> float:
    try:
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(audio_path)],
            capture_output=True, text=True, timeout=15, check=True,
        )
        return max(0.2, float(json.loads(res.stdout).get("format", {}).get("duration", 0.0)))
    except Exception as exc:
        logger.warning("ffprobe duration check failed for %s: %s", audio_path, exc)
        return 2.5


def _convert_to_wav(src: Path, dest: Path, sample_rate: int = 44100) -> Path:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-ar", str(sample_rate), "-ac", "1", "-c:a", "pcm_s16le", str(dest)],
        capture_output=True, check=True, timeout=30,
    )
    return dest


async def _run_edge_tts(text: str, voice_id: str, rate: str, pitch: str, out_mp3: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice_id, rate=rate or "+0%", pitch=pitch or "+0Hz")
    await comm.save(str(out_mp3))


def _synthesize_espeak(text: str, voice_code: str, out_wav: Path, rate_wpm: int = 165) -> None:
    lang = "te" if voice_code.startswith("te") else ("en-in" if "en-IN" in voice_code else "en")
    try:
        subprocess.run(["espeak-ng", "-v", lang, "-s", str(rate_wpm), "-w", str(out_wav), text], capture_output=True, check=True, timeout=30)
    except Exception:
        subprocess.run(["espeak-ng", "-v", "en", "-s", str(rate_wpm), "-w", str(out_wav), text], capture_output=True, check=True, timeout=30)


def _synthesize_tone_speech_fallback(text: str, out_wav: Path, sample_rate: int = 44100) -> None:
    words = max(4, len(text.split()))
    dur = min(10.0, max(1.5, words * 0.34))
    t = np.linspace(0, dur, int(sample_rate * dur), endpoint=False)
    envelope = 0.5 + 0.5 * np.sin(2 * math.pi * 4.2 * t)
    sig = 0.14 * envelope * (np.sin(2 * math.pi * 220 * t) + 0.45 * np.sin(2 * math.pi * 440 * t))
    _write_pcm(out_wav, sig, sample_rate)


def _synthesize_gemini_tts(
    text: str,
    api_key: str,
    out_wav: Path,
    voice_name: str = "Puck",
    emotion: str = "neutral",
    speaker_hint: str = "",
) -> bool:
    """Synthesize expressive Telugu-English / Indian English dialogue via Google Gemini TTS.
    Uses existing GEMINI_API_KEY (free tier quota) — returns raw 24kHz PCM converted to WAV.
    """
    import base64
    import httpx

    style = f"Deliver in a natural, conversational Hyderabad Indian Telugu-English tone ({emotion})."
    if speaker_hint:
        style += f" Character style: {speaker_hint}."
    prompt = f"{style} Read ONLY the exact line below naturally with human acting, no preamble:\n{text}"

    models = ["gemini-2.5-flash-preview-tts", "gemini-3.1-flash-tts-preview"]
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {"voiceName": voice_name}
                    }
                },
            },
        }
        try:
            with httpx.Client(timeout=35.0) as client:
                r = client.post(url, params={"key": api_key}, json=payload)
                if r.status_code != 200:
                    logger.warning("Gemini TTS %s HTTP %s: %s", model, r.status_code, r.text[:160])
                    continue
                parts = r.json()["candidates"][0]["content"]["parts"]
                audio_part = next((p for p in parts if "inlineData" in p), None)
                if not audio_part:
                    continue
                pcm = base64.b64decode(audio_part["inlineData"]["data"])
                mime = audio_part["inlineData"].get("mimeType", "audio/L16;rate=24000")
                sr_m = re.search(r"rate=(\d+)", mime)
                sr = int(sr_m.group(1)) if sr_m else 24000
                tmp_pcm = out_wav.with_suffix(".gemini.pcm")
                tmp_pcm.write_bytes(pcm)
                subprocess.run(
                    ["ffmpeg", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", str(tmp_pcm), "-ar", "44100", "-ac", "1", str(out_wav)],
                    capture_output=True, check=True, timeout=30,
                )
                tmp_pcm.unlink(missing_ok=True)
                return out_wav.exists() and out_wav.stat().st_size > 1000
        except Exception as exc:
            logger.warning("Gemini TTS %s failed: %s", model, exc)
            continue
    return False


def _synthesize_elevenlabs(
    text: str,
    api_key: str,
    out_mp3: Path,
    voice_id: str = "pNInz6obpgDQGcFmaJgB",
    emotion: str = "neutral",
) -> bool:
    """Real ElevenLabs API call (replaces the old stub that routed back to edge-tts!)."""
    import httpx

    # Pick natural multilingual voices (Adam / Antoni / Rachel / Josh fallbacks)
    el_voice = voice_id if (voice_id and len(voice_id) >= 18 and "Neural" not in voice_id) else "pNInz6obpgDQGcFmaJgB"
    stability = 0.35 if emotion in ("panicked", "excited", "angry", "shocked") else 0.55
    style = 0.65 if emotion in ("panicked", "excited", "angry", "sarcastic", "shocked") else 0.30
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{el_voice}"
    headers = {"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"}
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {"stability": stability, "similarity_boost": 0.78, "style": style, "use_speaker_boost": True},
    }
    try:
        with httpx.Client(timeout=35.0) as client:
            r = client.post(url, headers=headers, json=payload)
            if r.status_code != 200:
                logger.warning("ElevenLabs HTTP %s: %s", r.status_code, r.text[:180])
                return False
            out_mp3.write_bytes(r.content)
            return out_mp3.exists() and out_mp3.stat().st_size > 1000
    except Exception as exc:
        logger.warning("ElevenLabs synthesis failed: %s", exc)
        return False


# Explicitly known male characters (prevents ever assigning a female voice like Kore to male devs!)
MALE_CHARACTER_SLUGS = {
    "junior-java-dev", "senior-dev", "dba-hero", "cloud-engineer",
    "eng-student", "interviewer", "angry-compiler", "production-server",
    "git-conflict", "spring-boot-app",
}


def _pick_gemini_voice_name(voice_profile: Optional[VoiceProfile], character_slug: str = "") -> tuple[str, str]:
    cslug = (character_slug or "").lower()
    slug = ((voice_profile.slug if voice_profile else "") or "").lower()
    gender = ((voice_profile.gender if voice_profile else "") or "").lower()
    if "senior" in cslug or "mentor" in cslug or "dba" in cslug or "lead" in cslug or "senior" in slug or "lead" in slug:
        return "Charon", "calm deep deadpan senior Indian male tech lead"
    if "compiler" in cslug or "bot" in cslug or "server" in cslug or "conflict" in cslug:
        return "Fenrir", "dramatic comedic booming male voice"
    if "junior" in cslug or "student" in cslug:
        return "Puck", "expressive young nervous Indian male junior developer"
    if gender == "female" and cslug not in MALE_CHARACTER_SLUGS:
        return "Kore", "bright natural female Indian developer"
    return "Puck", "expressive young Indian male developer"


def synthesize_dialogue(
    db: Optional[Session],
    text: str,
    out_wav: Path,
    voice_profile: Optional[VoiceProfile] = None,
    override_rate: Optional[str] = None,
    override_pitch: Optional[str] = None,
    emotion: str = "neutral",
    pause_after_ms: int = 200,
    video_id: Optional[int] = None,
    character_slug: str = "",
) -> dict:
    """Synthesize a single dialogue line using REAL expressive AI providers first:
    Gemini TTS (native Telugu acting!) -> ElevenLabs (if key + non-Telugu/configured) -> Edge TTS (te-IN neural) -> espeak-ng.
    Applies dead-air silence trimming & YouTube Shorts loudness (-14 LUFS).
    """
    from app.services.credentials import get_credential

    language = voice_profile.language if voice_profile else "en-IN"
    raw_text = re.sub(r"[`*_]{1,3}", "", (text or "")).strip() or "Axisora Forge!"
    normalized_text, use_telugu_voice = normalize_telugu_script_for_tts(raw_text)
    if use_telugu_voice:
        language = "te-IN"
    spoken_text = apply_pronunciation_dict(normalized_text, db=db, lang=language)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_raw = out_wav.with_suffix(".raw.mp3")
    tmp_norm = out_wav.with_suffix(".norm.wav")

    default_prov = (get_credential(db, "DEFAULT_TTS_PROVIDER", "auto") or "auto").lower()
    gem_key = get_credential(db, "GEMINI_API_KEY")
    el_key = get_credential(db, "ELEVENLABS_API_KEY")
    provider = voice_profile.provider if voice_profile else default_prov
    if default_prov == "auto" and provider in ("edge_tts", "auto", ""):
        provider = "auto"

    voice_id = voice_profile.voice_id if voice_profile else "en-IN-PrabhatNeural"
    if use_telugu_voice and not voice_id.startswith("te-IN-"):
        is_female = bool(voice_profile and (voice_profile.gender or "").lower() == "female")
        voice_id = TELUGU_FEMALE_VOICE if is_female else TELUGU_MALE_VOICE
    r_delta, p_delta = EMOTION_PROSODY.get((emotion or "neutral").lower(), (0, 0))
    rate = _combine_rate(override_rate or (voice_profile.speaking_rate if voice_profile else "+6%"), r_delta)
    pitch = _combine_pitch(override_pitch or (voice_profile.pitch if voice_profile else "+0Hz"), p_delta)
    provider_used = provider

    synthesized = False
    try:
        if provider == "espeak_ng":
            _synthesize_espeak(spoken_text, language, tmp_norm)
            provider_used = "espeak_ng"
            synthesized = True

        # 1. Expressive Gemini TTS (excellent native Telugu acting using existing GEMINI_API_KEY!)
        if not synthesized and gem_key and provider in ("auto", "gemini_tts", "gemini"):
            g_voice, g_hint = _pick_gemini_voice_name(voice_profile, character_slug=character_slug)
            if _synthesize_gemini_tts(spoken_text, gem_key, tmp_norm, voice_name=g_voice, emotion=emotion, speaker_hint=g_hint):
                provider_used = f"gemini_tts:{g_voice}"
                synthesized = True

        # 2. Real ElevenLabs API call (note: eleven_multilingual_v2 handles English/Hindi well; Telugu prefers Gemini TTS or te-IN Edge!)
        if not synthesized and el_key and provider in ("elevenlabs", "auto") and not use_telugu_voice:
            if db is not None:
                est_usd = estimate_cost_usd("elevenlabs", units=len(spoken_text))
                check_budget_allowed(db, "elevenlabs", est_usd * 85.0)
            if _synthesize_elevenlabs(spoken_text, el_key, tmp_raw, voice_id=voice_id, emotion=emotion):
                _convert_to_wav(tmp_raw, tmp_norm)
                provider_used = "elevenlabs"
                synthesized = True

        # 3. Reliable free Neural Edge TTS (native te-IN-MohanNeural / te-IN-ShrutiNeural!)
        if not synthesized:
            asyncio.run(_run_edge_tts(spoken_text, voice_id if "Neural" in voice_id else (TELUGU_MALE_VOICE if use_telugu_voice else "en-IN-PrabhatNeural"), rate, pitch, tmp_raw))
            _convert_to_wav(tmp_raw, tmp_norm)
            provider_used = "edge_tts"
            synthesized = True
    except Exception as exc:
        logger.warning("Primary TTS (%s/%s) failed: %s; falling back to espeak-ng", provider, voice_id, exc)
        try:
            _synthesize_espeak(spoken_text, language, tmp_norm)
            provider_used = "espeak_ng_fallback"
        except Exception:
            _synthesize_tone_speech_fallback(spoken_text, tmp_norm)
            provider_used = "tone_fallback"

    # Trim leading, trailing, AND oversized internal dead-air pauses from Edge TTS (>0.22s -> 0.22s!),
    # normalize to YouTube Shorts (-14 LUFS), and append a snappy conversational beat (60–160ms).
    pad_sec = max(0.06, min(0.16, (pause_after_ms or 110) / 1000.0))
    af_chain = (
        "silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.04:"
        "stop_periods=-1:stop_duration=0.22:stop_threshold=-38dB:stop_silence=0.18,"
        "areverse,silenceremove=start_periods=1:start_threshold=-40dB:start_silence=0.04,areverse,"
        f"loudnorm=I=-13.5:TP=-0.9:LRA=6,apad=pad_dur={pad_sec:.3f}"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-i", str(tmp_norm),
            "-af", af_chain,
            "-ar", "44100", "-ac", "1", "-c:a", "pcm_s16le", str(out_wav),
        ],
        capture_output=True, check=True, timeout=30,
    )
    for tmp in (tmp_raw, tmp_norm):
        tmp.unlink(missing_ok=True)

    duration = probe_duration_sec(out_wav)
    if db is not None:
        record_usage(
            db,
            provider="espeak_ng" if "espeak" in provider_used else ("edge_tts" if "edge" in provider_used else provider_used),
            service_type="tts",
            operation="dialogue_synthesis",
            model=voice_id,
            units=float(len(spoken_text)),
            video_id=video_id,
            meta={"duration_sec": round(duration, 2), "emotion": emotion, "provider_used": provider_used},
        )
    return {
        "path": str(out_wav),
        "duration_sec": round(duration, 3),
        "provider_used": provider_used,
        "voice_id": voice_id,
    }


def synthesize_scene_dialogue_lines(
    db: Session,
    lines: list[dict[str, Any]],
    out_wav: Path,
    char_voice_map: dict[str, VoiceProfile],
    default_voice: Optional[VoiceProfile],
    video_id: Optional[int] = None,
) -> dict[str, Any]:
    """Synthesize multi-character dialogue lines for a scene, returning combined WAV,
    line timings, and RMS lip-sync mouth-shape timeline.
    """
    work_dir = out_wav.parent
    seg_wavs: list[Path] = []
    line_timings: list[dict[str, Any]] = []
    lip_timeline: list[dict[str, Any]] = []
    cursor = 0.0
    providers_used: set[str] = set()

    for idx, line in enumerate(lines, start=1):
        speaker = str(line.get("speaker_id") or "senior-dev")
        text = str(line.get("text") or "").strip()
        if not text:
            continue
        emotion = str(line.get("emotion") or "neutral")
        pause_ms = int(line.get("pause_after_ms", 200))
        vp = char_voice_map.get(speaker) or default_voice
        seg_path = work_dir / f"{out_wav.stem}_line{idx:02d}.wav"
        meta = synthesize_dialogue(
            db=db,
            text=text,
            out_wav=seg_path,
            voice_profile=vp,
            override_rate=line.get("speed"),
            override_pitch=line.get("pitch"),
            emotion=emotion,
            pause_after_ms=pause_ms,
            video_id=video_id,
            character_slug=speaker,
        )
        providers_used.add(meta["provider_used"])
        dur = meta["duration_sec"]
        line_timings.append({
            "speaker_id": speaker,
            "text": text,
            "emotion": emotion,
            "action": line.get("action") or "",
            "expression": line.get("expression") or "",
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
            "voice_id": meta["voice_id"],
            "provider_used": meta["provider_used"],
        })
        lip_timeline.extend(
            extract_mouth_timeline(seg_path, speaker_id=speaker, emotion=emotion, time_offset_sec=cursor, window_ms=70)
        )
        seg_wavs.append(seg_path)
        cursor += dur

    if not seg_wavs:
        meta = synthesize_dialogue(db, "Axisora Forge!", out_wav, voice_profile=default_voice, video_id=video_id)
        return {
            "duration_sec": meta["duration_sec"],
            "line_timings": [{"speaker_id": "senior-dev", "text": "Axisora Forge!", "start": 0.0, "end": meta["duration_sec"]}],
            "lip_sync_data": extract_mouth_timeline(out_wav, "senior-dev"),
            "providers_used": [meta["provider_used"]],
        }

    if len(seg_wavs) == 1:
        seg_wavs[0].replace(out_wav)
    else:
        clist = work_dir / f"{out_wav.stem}_concat.txt"
        clist.write_text("\n".join(f"file '{p.as_posix()}'" for p in seg_wavs), encoding="utf-8")
        subprocess.run(
            ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(clist), "-c", "copy", str(out_wav)],
            capture_output=True, check=True, timeout=60,
        )
        for p in seg_wavs:
            p.unlink(missing_ok=True)
        clist.unlink(missing_ok=True)

    return {
        "duration_sec": round(probe_duration_sec(out_wav), 3),
        "line_timings": line_timings,
        "lip_sync_data": lip_timeline,
        "providers_used": sorted(providers_used),
    }


def _write_pcm(path: Path, samples: np.ndarray, sr: int = 44100) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.int16(np.clip(samples, -1.0, 1.0) * 32767)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def generate_sfx(effect_name: str, out_wav: Path, sr: int = 44100) -> Optional[Path]:
    """Synthesize original royalty-free cartoon & tech SFX locally (₹0 cost)."""
    name = (effect_name or "").lower().strip()
    if not name or name == "none":
        return None

    if name in ("notification_alert", "alert", "slack_ping"):
        dur = 0.42
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sig = np.zeros_like(t)
        for s0, f0 in [(0.0, 1046.5), (0.13, 1396.9)]:
            m = t >= s0
            dt = t[m] - s0
            sig[m] += 0.42 * np.exp(-dt * 12) * np.sin(2 * math.pi * f0 * dt)
        return _write_pcm(out_wav, sig, sr)

    if name in ("dramatic_hit", "vine_boom", "boom"):
        dur = 0.65
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        freq = 120 * np.exp(-t * 4.5) + 42
        sig = 0.72 * np.exp(-t * 5.0) * np.sin(2 * math.pi * freq * t)
        return _write_pcm(out_wav, sig, sr)

    if name in ("clock_tick", "tick"):
        dur = 0.85
        sig = np.zeros(int(sr * dur))
        for pos in (0.05, 0.45):
            i0 = int(pos * sr)
            ln = int(0.03 * sr)
            ct = np.linspace(0, 0.03, ln, endpoint=False)
            sig[i0 : i0 + ln] += 0.45 * np.exp(-ct * 150) * np.sin(2 * math.pi * 1800 * ct)
        return _write_pcm(out_wav, sig, sr)

    if name in ("surprise_gasp", "surprise"):
        dur = 0.35
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        freq = 360 + 620 * (t / dur)
        env = np.sin(np.pi * t / dur)
        return _write_pcm(out_wav, 0.35 * env * np.sin(2 * math.pi * freq * t), sr)

    if name in ("celebration", "success", "fanfare"):
        dur = 0.75
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sig = np.zeros_like(t)
        for s0, f0 in [(0.0, 523.25), (0.12, 659.25), (0.24, 783.99), (0.36, 1046.5)]:
            m = t >= s0
            dt = t[m] - s0
            sig[m] += 0.28 * np.exp(-dt * 6.5) * np.sin(2 * math.pi * f0 * dt)
        return _write_pcm(out_wav, sig, sr)

    if name == "sad_trombone":
        dur = 0.9
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sig = np.zeros_like(t)
        for s0, l0, f0 in [(0.0, 0.22, 293.66), (0.22, 0.22, 277.18), (0.44, 0.22, 261.63), (0.66, 0.24, 246.94)]:
            m = (t >= s0) & (t < s0 + l0)
            dt = t[m] - s0
            sig[m] += 0.26 * np.sin(2 * math.pi * (f0 - (6 if s0 > 0.6 else 0) * dt) * dt) * np.exp(-dt * 2.5)
        return _write_pcm(out_wav, sig, sr)

    if name == "whoosh":
        dur = 0.32
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        noise = np.random.default_rng(42).normal(0, 1, len(t))
        env = np.sin(np.pi * t / dur) ** 1.5
        sweep = np.sin(2 * math.pi * (140 + 480 * t / dur) * t)
        return _write_pcm(out_wav, 0.28 * env * (0.55 * noise + 0.45 * sweep), sr)

    if name == "pop":
        dur = 0.14
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        freq = 340 + 560 * np.exp(-t * 28)
        return _write_pcm(out_wav, 0.42 * np.exp(-t * 26) * np.sin(2 * math.pi * freq * t), sr)

    if name in ("error_buzz", "alarm"):
        dur = 0.48
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sq = np.sign(np.sin(2 * math.pi * 165 * t)) + 0.5 * np.sign(np.sin(2 * math.pi * 124 * t))
        env = np.where(t < 0.36, 1.0, np.exp(-(t - 0.36) * 28))
        return _write_pcm(out_wav, 0.20 * env * sq, sr)

    if name in ("typing", "mouse_click"):
        dur = 0.60
        sig = np.zeros(int(sr * dur))
        rng = np.random.default_rng(7)
        for pos in [0.02, 0.09, 0.17, 0.25, 0.33, 0.42, 0.51]:
            i0 = int(pos * sr)
            ln = int(0.024 * sr)
            if i0 + ln < len(sig):
                ct = np.linspace(0, 0.024, ln, endpoint=False)
                sig[i0 : i0 + ln] += rng.normal(0, 0.6, ln) * np.exp(-ct * 180)
        return _write_pcm(out_wav, 0.34 * sig, sr)

    if name == "laugh_sting":
        dur = 0.55
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)
        sig = np.zeros_like(t)
        for s0, f0 in [(0.0, 293.66), (0.14, 392.0), (0.28, 523.25)]:
            m = t >= s0
            dt = t[m] - s0
            sig[m] += 0.30 * np.exp(-dt * 9) * np.sin(2 * math.pi * f0 * dt)
        return _write_pcm(out_wav, sig, sr)

    # default ding
    dur = 0.42
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    return _write_pcm(out_wav, 0.32 * np.exp(-t * 7.5) * (np.sin(2 * math.pi * 880 * t) + 0.35 * np.sin(2 * math.pi * 1318.5 * t)), sr)


def generate_bgm_bed(out_wav: Path, duration_sec: float, mood: str = "comedy", sr: int = 44100) -> Path:
    dur = max(2.0, duration_sec + 1.0)
    t = np.linspace(0, dur, int(sr * dur), endpoint=False)
    if mood == "tension":
        chords = [(146.83, 174.61, 220.0), (138.59, 164.81, 207.65)]
        bar = 1.8
    elif mood == "comedy":
        chords = [(261.63, 329.63, 392.0), (293.66, 349.23, 440.0), (220.0, 261.63, 329.63), (196.0, 246.94, 293.66)]
        bar = 2.0
    else:
        chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
        bar = 2.6

    sig = np.zeros_like(t)
    idx = (np.floor(t / bar).astype(int)) % len(chords)
    for c_i, chord in enumerate(chords):
        mask = idx == c_i
        if not np.any(mask):
            continue
        tm = t[mask]
        local_t = tm % bar
        pad_env = np.sin(np.pi * np.clip(local_t / bar, 0, 1)) ** 0.45
        sig[mask] = 0.09 * pad_env * (sum(np.sin(2 * math.pi * f * tm) for f in chord) / 3.0)

    beat = 0.5 + 0.5 * np.sin(2 * math.pi * (2.6 if mood == "tension" else 1.85) * t)
    sig *= 0.78 + 0.22 * beat
    fade_in = int(min(0.6, dur * 0.1) * sr)
    fade_out = int(min(1.4, dur * 0.15) * sr)
    sig[:fade_in] *= np.linspace(0, 1, fade_in)
    sig[-fade_out:] *= np.linspace(1, 0, fade_out)
    return _write_pcm(out_wav, sig, sr)
