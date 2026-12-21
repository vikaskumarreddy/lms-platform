from app.services.budget import BudgetExceededError, check_budget_allowed, estimate_cost_usd, record_usage
from app.services.publishing_engine import enqueue_publishing_job, make_idempotency_key
from app.services.research_engine import _jaccard, _score_topic, _tokenize
from app.core.database import SessionLocal
from app.models.media import Video
from app.models.operations import ApiUsage, BudgetLimit


def test_research_scoring_and_duplicate_penalty():
    tok_a = _tokenize("How UPI Payment Architecture Handles Concurrency in Java Spring Boot")
    tok_b = _tokenize("UPI Payment Architecture and Concurrency in Spring Boot")
    sim = _jaccard(tok_a, tok_b)
    assert sim > 0.55

    fresh_score = _score_topic(
        "How UPI Payment Architecture Works",
        "Deep dive guide into REST APIs, database row locking, and Spring Boot",
        published_at=None,
        credibility=0.92,
        corroborated_count=2,
        duplicate_sim=0.1,
        learning_boosts={},
        category_slug="how-tech-works",
    )
    dup_score = _score_topic(
        "How UPI Payment Architecture Works",
        "Deep dive guide into REST APIs, database row locking, and Spring Boot",
        published_at=None,
        credibility=0.92,
        corroborated_count=2,
        duplicate_sim=0.80,
        learning_boosts={},
        category_slug="how-tech-works",
    )
    assert fresh_score["total"] > dup_score["total"] + 25


def test_budget_estimate_and_hard_stop():
    usd = estimate_cost_usd("openai", tokens_in=1_000_000, tokens_out=1_000_000)
    assert round(usd, 2) == 0.75

    db = SessionLocal()
    try:
        # Ensure global cap triggers when estimated cost exceeds remaining budget
        lim = db.query(BudgetLimit).filter(BudgetLimit.scope == "global").first()
        assert lim is not None
        orig_limit = lim.monthly_limit_inr
        lim.monthly_limit_inr = 10.0
        lim.hard_stop = True
        db.commit()
        try:
            check_budget_allowed(db, "openai", estimated_cost_inr=25.0)
            assert False, "Expected BudgetExceededError"
        except BudgetExceededError:
            pass
        finally:
            lim.monthly_limit_inr = orig_limit
            db.commit()
    finally:
        db.close()


def test_publishing_idempotency_key_stable():
    k1 = make_idempotency_key(7, "youtube", 1)
    k2 = make_idempotency_key(7, "youtube", 1)
    k3 = make_idempotency_key(7, "instagram", 1)
    assert k1 == k2
    assert k1 != k3


def test_qa_gate_blocks_unpassed_video_from_publishing():
    db = SessionLocal()
    try:
        v = Video(title="QA Failed Test", format_preset="reels_9x16", qa_passed=False, qa_score=30.0, status="Failed")
        db.add(v)
        db.commit()
        db.refresh(v)
        try:
            enqueue_publishing_job(db, v, platform="youtube")
            assert False, "QA-failed video must not be queued for publishing"
        except ValueError as exc:
            assert "QA" in str(exc)
        finally:
            db.delete(v)
            db.commit()
    finally:
        db.close()
