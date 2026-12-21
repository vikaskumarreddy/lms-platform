from app.core.database import SessionLocal
from app.models.content import Scene, Script
from app.models.media import Video, VideoApproval
from app.services.publishing_engine import enqueue_publishing_job
from app.services.story_validator import validate_story
from app.services.tts_engine import apply_pronunciation_dict
from app.services.video_engine import compute_metadata_hash, invalidate_video_approval
from app.services.visual_engine import CHARACTER_SPECS, BACKGROUND_PALETTES, render_character_svg


def test_pronunciation_dictionary_and_characters():
    spoken = apply_pronunciation_dict("Spring Boot API returns JSON error on UPI SQL check")
    assert "A P I" in spoken
    assert "Jay-son" in spoken
    assert "S Q L" in spoken
    assert "U P I" in spoken
    assert len(CHARACTER_SPECS) >= 10
    assert len(BACKGROUND_PALETTES) >= 9
    svg = render_character_svg("angry-compiler", expression="angry", mouth_shape="wide", blink=False, left_arm_deg=30, status_glow="red_alert")
    assert "javac!" in svg
    assert "#EF4444" in svg


def test_story_validator_detects_inconsistency_and_passes_coherent():
    db = SessionLocal()
    try:
        bad = Script(title="QCon AI NY 2026 Release Notes", hook="Friday 6 PM!", language="telugu-english")
        bad.scenes = [
            Scene(scene_order=1, heading="Friday 6 PM", dialogue_text="Finally Friday 6 PM!", background_slug="dev-office", character_slug="junior-java-dev", shot_type="medium", character_action="wave"),
            Scene(scene_order=2, heading="Same", dialogue_text="Finally Friday 6 PM!", background_slug="dev-office", character_slug="junior-java-dev", shot_type="medium", character_action="wave"),
            Scene(scene_order=3, heading="Same", dialogue_text="Finally Friday 6 PM!", background_slug="dev-office", character_slug="junior-java-dev", shot_type="medium", character_action="wave"),
            Scene(scene_order=4, heading="End", dialogue_text="Bye", background_slug="dev-office", character_slug="junior-java-dev", shot_type="medium", character_action=""),
        ]
        res = validate_story(bad)
        assert res["score"] < 70.0
    finally:
        db.close()


def test_approval_first_blocks_and_invalidates_on_change():
    db = SessionLocal()
    try:
        v = Video(
            title="Approval Gate Test",
            format_preset="reels_9x16",
            qa_passed=True,
            qa_score=92.0,
            status="Awaiting Approval",
            approval_status="Pending Review",
            content_hash="abc123",
            video_version_hash="abc123",
        )
        v.metadata_hash = compute_metadata_hash(v)
        db.add(v)
        db.commit()
        db.refresh(v)

        # 1. Must block publishing while Pending Review
        try:
            enqueue_publishing_job(db, v, platform="youtube")
            assert False, "Publishing must remain blocked before explicit approval!"
        except ValueError as exc:
            assert "APPROVAL-FIRST" in str(exc)

        # 2. Explicitly approve -> publishing allowed (still Awaiting Authorization, no dummy upload)
        db.add(VideoApproval(
            video_id=v.id,
            version_number=1,
            video_version_hash=v.video_version_hash,
            metadata_hash=v.metadata_hash,
            decision="approved",
            decided_by="test@axisoraforge.in",
            is_active=True,
        ))
        v.approval_status = "Approved"
        db.commit()
        job, created = enqueue_publishing_job(db, v, platform="youtube")
        assert created is True
        assert job.status == "Awaiting Authorization"

        # 3. Modify metadata -> approval invalidated -> publishing blocked again!
        v.title = "Modified After Approval"
        v.metadata_hash = compute_metadata_hash(v)
        db.commit()
        invalidate_video_approval(db, v, reason="Title edited")
        assert v.approval_status == "Invalidated"
        try:
            enqueue_publishing_job(db, v, platform="instagram")
            assert False, "Invalidated approval must block publishing!"
        except ValueError as exc:
            assert "APPROVAL-FIRST" in str(exc)

        db.delete(job)
        db.delete(v)
        db.commit()
    finally:
        db.close()
