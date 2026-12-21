"""Regression tests for Telugu TTS native routing, silence/script quality fixes & dynamic captions."""
from app.models.content import ContentCategory, Topic
from app.services.content_engine import _offline_compose_script
from app.services.tts_engine import apply_pronunciation_dict, normalize_telugu_script_for_tts
from app.services.visual_engine import _window_caption_chunk


def test_teluglish_auto_converts_to_native_telugu_unicode():
    out, use_te = normalize_telugu_script_for_tts("Anna, local lo super ga run ayindi!")
    assert use_te is True
    assert "గా" in out
    assert "లో" in out
    assert "అన్నా" in out
    assert "అయింది" in out
    # Ensure raw 'ga' is NOT left behind to be spelled 'G A'
    assert " ga " not in f" {out.lower()} "


def test_native_telugu_unicode_keeps_te_voice_and_unmodified_text():
    line = "అన్నా! నా laptop లో సూపర్ గా run అయింది!"
    out, use_te = normalize_telugu_script_for_tts(line)
    assert use_te is True
    assert out == line


def test_english_line_stays_english_voice():
    out, use_te = normalize_telugu_script_for_tts("Production server is down after Friday push!")
    assert use_te is False
    assert out == "Production server is down after Friday push!"


def test_telugu_pronunciation_dict_does_not_spell_out_api():
    out = apply_pronunciation_dict("API config check cheyandi", db=None, lang="te-IN")
    assert "A P I" not in out
    assert "API" in out


def test_offline_comedy_script_never_splices_unrelated_headline_and_uses_telugu_unicode():
    cat = ContentCategory(name="Developer Comedy", slug="developer-comedy")
    topic = Topic(
        title="Billy Debug: a game born from a typo",
        summary="A quirky browser game made from a typo.",
        key_facts=["I wanted to write BeeLadybug and wrote billydebug instead."],
    )
    script = _offline_compose_script(topic, cat, None, language="telugu-english", target_duration_sec=45)
    joined = " ".join(s["dialogue_text"] + " " + s["code_snippet"] for s in script["scenes"])
    assert "billy debug" not in joined.lower()
    assert "beeladybug" not in joined.lower()
    assert any("\u0c00" <= ch <= "\u0c7f" for ch in joined)
    assert script["scenes"][0].get("on_screen_text")


def test_dynamic_caption_chunking_advances_over_time():
    txt = "One two three four five six seven eight nine ten"
    c0 = _window_caption_chunk(txt, 0.0, 5.0, 0.2, max_words=5)
    c1 = _window_caption_chunk(txt, 0.0, 5.0, 4.5, max_words=5)
    assert c0 == "One two three four five"
    assert c1 == "six seven eight nine ten"
