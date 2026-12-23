from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_active_account, get_current_user, require_roles
from app.models.user import Account, User
from app.core.database import get_db
from app.core.redis_client import get_queue
from app.models.content import ContentCategory, ResearchSource, Series, Topic
from app.models.operations import WorkflowExecution
from app.models.user import User
from app.services.analytics_engine import get_category_learning_boosts
from app.services.content_engine import generate_script_from_topic
from app.services.research_engine import run_research_cycle
from app.workers.jobs import job_run_research

router = APIRouter(prefix="/api/research", tags=["research"])


class TopicCreate(BaseModel):
    title: str
    summary: str = ""
    key_facts: list[str] = []
    source_url: str = ""
    source_name: str = "Manual Entry"
    category_id: Optional[int] = None
    series_id: Optional[int] = None


class SourceCreate(BaseModel):
    name: str
    source_type: str = "rss"
    url: str
    credibility_score: float = 0.8
    category_slug: str = "technology-trends"


class GenerateScriptReq(BaseModel):
    series_id: Optional[int] = None
    language: Optional[str] = None
    target_duration_sec: Optional[int] = None
    preferred_provider: str = "auto"


def _serialize_topic(t: Topic) -> dict:
    return {
        "id": t.id,
        "category_id": t.category_id,
        "series_id": t.series_id,
        "title": t.title,
        "summary": t.summary,
        "key_facts": t.key_facts,
        "source_url": t.source_url,
        "source_name": t.source_name,
        "corroborating_sources": t.corroborating_sources,
        "published_at": t.published_at.isoformat() if t.published_at else None,
        "verification_status": t.verification_status,
        "score_total": t.score_total,
        "score_relevance": t.score_relevance,
        "score_educational": t.score_educational,
        "score_entertainment": t.score_entertainment,
        "score_timeliness": t.score_timeliness,
        "score_shareability": t.score_shareability,
        "score_credibility": t.score_credibility,
        "duplicate_similarity": t.duplicate_similarity,
        "status": t.status,
        "created_by": t.created_by,
        "created_at": t.created_at.isoformat(),
    }


class TopicUpdate(BaseModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    key_facts: Optional[list[str]] = None
    status: Optional[str] = None
    series_id: Optional[int] = None


@router.get("/topics")
def list_topics(
    status: Optional[str] = None,
    category_id: Optional[int] = None,
    series_id: Optional[int] = None,
    search: Optional[str] = None,
    limit: int = Query(100, le=300),
    db: Session = Depends(get_db),
    acct: Account = Depends(get_active_account),
):
    q = db.query(Topic).filter(Topic.account_id == acct.id)
    if status:
        q = q.filter(Topic.status == status)
    if category_id:
        q = q.filter(Topic.category_id == category_id)
    if series_id:
        q = q.filter(Topic.series_id == series_id)
    if search:
        q = q.filter(Topic.title.ilike(f"%{search}%"))
    if series_id:
        rows = q.order_by(Topic.title.asc(), Topic.id.asc()).limit(limit).all()
    else:
        rows = q.order_by(Topic.score_total.desc(), Topic.created_at.desc()).limit(limit).all()
    return [_serialize_topic(t) for t in rows]


@router.patch("/topics/{topic_id}")
def update_topic(
    topic_id: int,
    body: TopicUpdate,
    db: Session = Depends(get_db),
    acct: Account = Depends(get_active_account),
):
    t = db.query(Topic).filter(Topic.id == topic_id, Topic.account_id == acct.id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Topic not found")
    if body.title is not None and body.title.strip():
        t.title = body.title.strip()[:300]
    if body.summary is not None:
        t.summary = body.summary.strip()
    if body.key_facts is not None:
        t.key_facts = body.key_facts
    if body.status is not None:
        if body.status not in ("discovered", "approved", "rejected", "scripted", "published", "duplicate"):
            raise HTTPException(status_code=400, detail="Invalid topic status")
        t.status = body.status
    if body.series_id is not None:
        t.series_id = body.series_id
    db.commit()
    db.refresh(t)
    return _serialize_topic(t)


@router.post("/topics", status_code=201)
def create_manual_topic(body: TopicCreate, db: Session = Depends(get_db), acct: Account = Depends(get_active_account)):
    topic = Topic(
        account_id=acct.id,
        title=body.title.strip(),
        summary=body.summary.strip(),
        key_facts=body.key_facts or ([body.summary.strip()] if body.summary.strip() else []),
        source_url=body.source_url.strip(),
        source_name=body.source_name.strip(),
        category_id=body.category_id,
        series_id=body.series_id,
        verification_status="evergreen" if not body.source_url else "partial",
        score_total=78.0,
        score_relevance=85.0,
        score_educational=75.0,
        score_entertainment=75.0,
        score_timeliness=80.0,
        score_shareability=75.0,
        score_credibility=80.0,
        status="approved",
        created_by="manual",
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return _serialize_topic(topic)


@router.patch("/topics/{topic_id}/status")
def update_topic_status(topic_id: int, status: str, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    if status not in ("discovered", "approved", "rejected", "scripted", "published", "duplicate"):
        raise HTTPException(status_code=400, detail="Invalid topic status")
    t = db.query(Topic).filter(Topic.id == topic_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Topic not found")
    t.status = status
    db.commit()
    db.refresh(t)
    return _serialize_topic(t)


@router.post("/topics/{topic_id}/generate-script", status_code=201)
def generate_script_endpoint(
    topic_id: int,
    body: GenerateScriptReq,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("admin", "editor")),
    acct: Account = Depends(get_active_account),
):
    topic = db.query(Topic).filter(Topic.id == topic_id, Topic.account_id == acct.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Topic not found")
    script = generate_script_from_topic(
        db=db,
        topic=topic,
        series_id=body.series_id,
        language=body.language,
        target_duration_sec=body.target_duration_sec,
        preferred_provider=body.preferred_provider,
        created_by=user.email,
    )
    if not script.account_id:
        script.account_id = acct.id
        db.commit()
    return {"script_id": script.id, "title": script.title, "scenes_count": len(script.scenes), "ai_provider_used": script.ai_provider_used}


@router.get("/sources")
def list_sources(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    return [
        {
            "id": s.id,
            "name": s.name,
            "source_type": s.source_type,
            "url": s.url,
            "credibility_score": s.credibility_score,
            "category_slug": s.category_slug,
            "is_active": s.is_active,
            "last_fetched_at": s.last_fetched_at.isoformat() if s.last_fetched_at else None,
            "last_error": s.last_error,
        }
        for s in db.query(ResearchSource).order_by(ResearchSource.id).all()
    ]


@router.post("/sources", status_code=201)
def create_source(body: SourceCreate, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Source URL must use http/https")
    if db.query(ResearchSource).filter(ResearchSource.url == body.url).first():
        raise HTTPException(status_code=400, detail="Source URL already exists")
    s = ResearchSource(**body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "name": s.name, "url": s.url}


@router.patch("/sources/{source_id}")
def toggle_source(source_id: int, is_active: bool, db: Session = Depends(get_db), _: User = Depends(require_roles("admin", "editor"))):
    s = db.query(ResearchSource).filter(ResearchSource.id == source_id).first()
    if not s:
        raise HTTPException(status_code=404, detail="Source not found")
    s.is_active = is_active
    db.commit()
    return {"id": s.id, "is_active": s.is_active}


@router.post("/run")
def trigger_research(
    async_mode: bool = False,
    max_per_source: int = 8,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin", "editor")),
):
    exec_rec = WorkflowExecution(
        workflow_name="research_cycle",
        trigger_source="manual",
        status="queued" if async_mode else "running",
        input_payload={"max_per_source": max_per_source},
    )
    db.add(exec_rec)
    db.commit()
    db.refresh(exec_rec)

    if async_mode:
        try:
            q = get_queue("research")
            job = q.enqueue(job_run_research, exec_rec.id, max_per_source)
            exec_rec.rq_job_id = job.id
            db.commit()
            return {"mode": "async", "execution_id": exec_rec.id, "rq_job_id": job.id, "status": "queued"}
        except Exception:
            # Run synchronously if Redis queue enqueue fails
            pass

    boosts = get_category_learning_boosts(db)
    result = run_research_cycle(db, max_per_source=max_per_source, learning_boosts=boosts)
    exec_rec.status = "succeeded"
    exec_rec.result_payload = result
    db.commit()
    return {"mode": "sync", "execution_id": exec_rec.id, **result}
