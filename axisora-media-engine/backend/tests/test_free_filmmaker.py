"""Unit tests for the Free AI Filmmaker Studio (prompt compiler, reference order, voice-lock, last-frame chaining)."""
from app.models.filmmaker import ReferenceSheet
from app.services.filmmaker_engine import FREE_MODEL_CATALOG, _build_free_notebook_json
from app.services.prompt_compiler import compile_shot_prompt


def _fake_sheet(idx: int, kind: str, name: str, slug: str) -> ReferenceSheet:
    return ReferenceSheet(
        id=idx,
        kind=kind,
        name=name,
        slug=slug,
        view_count=2 if kind == "location" else 3,
        single_face_lock=(kind == "character"),
        lighting_mood="dusk_office_warm_teal",
        outfit_or_prop_rules="Solid teal shirt",
        prompt_text="Test prompt",
    )


def test_dense_prompt_compiler_enforces_order_handheld_look_and_chaining():
    sheets = [
        _fake_sheet(1, "character", "Junior Dev", "sheet-junior-java-dev"),
        _fake_sheet(2, "prop", "Laptop Alert", "sheet-prop-laptop-alert"),
        _fake_sheet(3, "location", "IT Office", "sheet-loc-it-office"),
    ]
    dense, neg = compile_shot_prompt(
        title="The Quick Push",
        duration_sec=5.0,
        look_preset="handheld_phone",
        aspect_ratio="9:16",
        lighting_mood="dusk_office_warm_teal",
        camera_direction="handheld_medium",
        action_beats="Junior taps keyboard nervously then freezes",
        dialogue_text="Local lo run ayindi! Push cheddam!",
        speaker_name="Junior Dev",
        ordered_sheets=sheets,
        reference_indices=[1, 2, 3],
        voice_ref_shot_order=1,
        chain_from_last_frame=True,
    )
    assert "@shot1 CONTINUE seamlessly from the exact last frame" in dense
    assert "VOICE LOCK:" in dense and "@shot1" in dense
    assert "Image 1 = Junior Dev" in dense
    assert "Image 2 = Laptop Alert" in dense
    assert "Image 3 = IT Office" in dense
    assert "handheld smartphone video footage" in dense.lower()
    assert "sharp detailed background" in dense.lower()
    assert "glossy cgi sheen" in neg.lower()
    assert "Local lo run ayindi!" in dense


def test_all_catalog_models_are_zero_cost():
    assert len(FREE_MODEL_CATALOG) >= 3
    for m in FREE_MODEL_CATALOG:
        assert m["cost_inr"] == 0.0


def test_free_notebook_bundle_contains_all_open_source_templates():
    from app.models.filmmaker import FilmmakerProject
    proj = FilmmakerProject(
        id=99,
        title="Friday 6 PM Free Test",
        look_preset="handheld_phone",
        target_model="wan22_ti2v_5b_free",
        aspect_ratio="9:16",
        estimated_cost_inr=0.0,
    )
    nb = _build_free_notebook_json(proj)
    assert nb["nbformat"] == 4
    joined = "\n".join("".join(c["source"]) for c in nb["cells"])
    assert "LivePortrait" in joined
    assert "LTX-Video" in joined
    assert "Wan 2.2" in joined
    assert "last_frame" in joined or "prev_last" in joined
