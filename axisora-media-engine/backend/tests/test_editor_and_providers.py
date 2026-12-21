"""Unit tests for the Multi-Track Studio Editor & interchangeable media/stock provider adapters."""
from app.models.editor import EditorClip
from app.services.editor_renderer import _build_effect_vf
from app.services.media_providers import fal_video_provider


def test_effect_filter_applies_color_grade_blur_vignette_and_fades():
    clip = EditorClip(
        duration_sec=5.0,
        scale=1.15,
        transition_in="fade",
        fade_in_sec=0.4,
        fade_out_sec=0.5,
        effect_config={"exposure": 0.08, "contrast": 1.12, "saturation": 1.2, "temperature": 0.3, "blur": 1.5, "vignette": True},
    )
    vf = _build_effect_vf(clip, 1080, 1920, 30)
    assert "eq=brightness=0.080:contrast=1.120:saturation=1.200" in vf
    assert "colorbalance=" in vf
    assert "gblur=sigma=1.50" in vf
    assert "vignette=PI/4" in vf
    assert "fade=t=in:st=0:d=0.40" in vf
    assert "fade=t=out:st=4.50:d=0.50" in vf


def test_fal_provider_disabled_by_default_and_reports_inr_costs():
    status = fal_video_provider.get_provider_status(None)
    assert status["enabled_by_default"] is False
    assert status["configured"] is False
    est = fal_video_provider.estimate_cost_inr("wan_flash", 5.0)
    assert est > 0
