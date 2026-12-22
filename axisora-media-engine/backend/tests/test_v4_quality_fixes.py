from app.services.visual_engine import _clean_caption_text, _window_caption_chunk


def test_clean_caption_strips_markdown_backticks_and_bold():
    raw = "చూడు, `git reset --soft HEAD~1` **వాడు**!"
    assert _clean_caption_text(raw) == "చూడు, git reset --soft HEAD~1 వాడు!"


def test_window_caption_chunk_balances_without_single_word_orphan():
    text = "Git force వాడితే నీ career కూడా reset అవుతుంది calm గా ఉండు."
    # 11 words -> balanced 4 + 4 + 3 (never 5 + 5 + 1 orphan!)
    seen = {
        _window_caption_chunk(text, 0.0, 3.0, t, max_words=5)
        for t in (0.1, 1.5, 2.8)
    }
    assert len(seen) == 3
    for chunk in seen:
        assert len(chunk.split()) >= 3
