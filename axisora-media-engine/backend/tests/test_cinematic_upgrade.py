"""Batch test for cinematic upgrade: hooks, covers, cutout, single-scene retry."""
from app.core.database import SessionLocal
from app.models.content import Script
from app.services.hook_engine import generate_hook_candidates


def test_hook_engine_generates_three_ranked_candidates():
    scr = Script(title="Friday 6 PM — Developer's Worst Nightmare", language="telugu-english", hook_style="problem_first")
    cands = generate_hook_candidates(scr, preferred_style="problem_first")
    assert len(cands) >= 3
    assert cands[0]["is_recommended"] is True
    assert cands[0]["score_total"] >= cands[1]["score_total"]
    assert "ayyo" in cands[0]["opening_dialogue"].lower() or "down" in cands[0]["opening_dialogue"].lower()
