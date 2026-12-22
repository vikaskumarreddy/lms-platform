from app.services.publishing_engine import _sanitize_youtube_text


def test_sanitize_youtube_removes_angle_brackets_and_conflict_markers():
    raw = (
        "Commands:\n"
        "1. Resolve (<<<<<<< HEAD)\n"
        "2. git add <filename>\n"
        "3. git push origin <branch>\n"
        "4. end >>>>>>> feature\x07"
    )
    out = _sanitize_youtube_text(raw)
    assert "<" not in out
    assert ">" not in out
    assert "\x07" not in out
    assert "[filename]" in out
    assert "[branch]" in out
    assert "[[conflict start]]" in out
    assert "[[conflict end]]" in out


def test_sanitize_youtube_respects_utf8_byte_limit_for_telugu():
    telugu = "అరే బ్రో! " * 600  # > 10k bytes in UTF-8
    out = _sanitize_youtube_text(telugu, max_bytes=4900, max_chars=4900)
    assert len(out.encode("utf-8")) <= 4900
    assert "<" not in out and ">" not in out
