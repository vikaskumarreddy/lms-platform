"""Audio-amplitude lip-sync adapter emitting mouth-shape intervals for character animation.

Note: This is a practical RMS energy-based mouth-shape adapter (6 shapes:
closed, slight, open, wide, smile, surprise), NOT phoneme-perfect viseme alignment.
It exposes a clean interface so Rhubarb/Whisper/Wav2Vec2 phoneme engines can plug in later.
"""
import wave
from pathlib import Path
from typing import Any

import numpy as np


def extract_mouth_timeline(
    wav_path: Path,
    speaker_id: str,
    emotion: str = "neutral",
    time_offset_sec: float = 0.0,
    window_ms: int = 75,
) -> list[dict[str, Any]]:
    """Analyze PCM WAV energy envelope and return mouth-shape segments."""
    if not wav_path.is_file():
        return []
    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            n_ch = wf.getnchannels()
            sw = wf.getsampwidth()
            raw = wf.readframes(wf.getnframes())
    except Exception:
        return []

    if sw != 2 or not raw:
        return []

    samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if n_ch > 1:
        samples = samples.reshape(-1, n_ch).mean(axis=1)

    win = max(1, int(sr * window_ms / 1000.0))
    n_wins = len(samples) // win
    if n_wins == 0:
        return []

    rms_vals = np.array([
        float(np.sqrt(np.mean(samples[i * win : (i + 1) * win] ** 2)))
        for i in range(n_wins)
    ])
    peak = max(float(np.percentile(rms_vals, 96)) if len(rms_vals) else 0.1, 0.04)
    rest_shape = "smile" if emotion in ("happy", "proud", "excited") else ("surprise" if emotion in ("shocked", "panicked") else "closed")

    segments: list[dict[str, Any]] = []
    for i, rms in enumerate(rms_vals):
        ratio = rms / peak
        if ratio < 0.14:
            shape = rest_shape
        elif ratio < 0.34:
            shape = "slight"
        elif ratio < 0.68:
            shape = "open"
        else:
            shape = "surprise" if emotion in ("shocked", "panicked", "angry") else "wide"

        t0 = round(time_offset_sec + i * (window_ms / 1000.0), 3)
        t1 = round(t0 + (window_ms / 1000.0), 3)
        if segments and segments[-1]["shape"] == shape and segments[-1]["speaker_id"] == speaker_id:
            segments[-1]["end"] = t1
        else:
            segments.append({"start": t0, "end": t1, "shape": shape, "speaker_id": speaker_id})
    return segments


def mouth_shape_at(timeline: list[dict[str, Any]], t_sec: float, speaker_id: str, default: str = "closed") -> str:
    for seg in timeline:
        if seg.get("speaker_id") == speaker_id and seg["start"] <= t_sec <= seg["end"]:
            return seg["shape"]
    return default
