from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_roles
from app.core.database import get_db
from app.core.redis_client import get_queue
from app.core.security import verify_webhook_signature
from app.models.operations import SystemSetting, WorkflowExecution
from app.models.user import User
from app.workers.jobs import (
    job_collect_analytics,
    job_daily_autonomous_pipeline,
    job_run_research,
)

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


@router.get("/executions")
def list_executions(limit: int = Query(50, le=200), db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    rows = db.query(WorkflowExecution).order_by(WorkflowExecution.created_at.desc()).limit(limit).all()
    return [
        {
            "id": w.id,
            "workflow_name": w.workflow_name,
            "trigger_source": w.trigger_source,
            "rq_job_id": w.rq_job_id,
            "status": w.status,
            "input_payload": w.input_payload,
            "result_payload": w.result_payload,
            "error_message": w.error_message,
            "started_at": w.started_at.isoformat() if w.started_at else None,
            "finished_at": w.finished_at.isoformat() if w.finished_at else None,
            "created_at": w.created_at.isoformat(),
        }
        for w in rows
    ]


@router.get("/schedule")
def get_schedule(db: Session = Depends(get_db), _: User = Depends(get_current_user)):
    s = db.query(SystemSetting).filter(SystemSetting.key == "automation_schedule").first()
    return s.value_json if s else {}


@router.put("/schedule")
def update_schedule(body: dict, db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    s = db.query(SystemSetting).filter(SystemSetting.key == "automation_schedule").first()
    if not s:
        s = SystemSetting(key="automation_schedule", value_json=body, description="Daily autonomous schedule")
        db.add(s)
    else:
        s.value_json = body
    db.commit()
    return s.value_json


@router.post("/trigger/{workflow_name}", status_code=202)
def trigger_workflow_manual(
    workflow_name: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    return _enqueue_workflow(db, workflow_name, trigger_source="manual", payload={})


@router.post("/webhook/{workflow_name}", status_code=202)
async def n8n_webhook(
    workflow_name: str,
    request: Request,
    x_axisora_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    """HMAC-SHA256 authenticated webhook endpoint called by n8n workflows."""
    raw = await request.body()
    if not verify_webhook_signature(raw, x_axisora_signature):
        raise HTTPException(status_code=401, detail="Invalid webhook HMAC signature")
    payload = {}
    if raw:
        try:
            import json
            payload = json.loads(raw.decode("utf-8"))
        except Exception:
            payload = {}
    return _enqueue_workflow(db, workflow_name, trigger_source="n8n", payload=payload)


def _enqueue_workflow(db: Session, workflow_name: str, trigger_source: str, payload: dict) -> dict:
    exec_rec = WorkflowExecution(
        workflow_name=workflow_name,
        trigger_source=trigger_source,
        status="queued",
        input_payload=payload,
    )
    db.add(exec_rec)
    db.commit()
    db.refresh(exec_rec)

    if workflow_name == "research_cycle":
        rq_job = get_queue("research").enqueue(job_run_research, exec_rec.id, int(payload.get("max_per_source", 8)))
    elif workflow_name == "daily_pipeline":
        rq_job = get_queue("default").enqueue(job_daily_autonomous_pipeline, exec_rec.id, payload.get("format_preset", "reels_9x16"), job_timeout=1800)
    elif workflow_name == "analytics_sync":
        rq_job = get_queue("analytics").enqueue(job_collect_analytics, exec_rec.id, bool(payload.get("build_weekly", False)))
    else:
        exec_rec.status = "failed"
        exec_rec.error_message = f"Unknown workflow: {workflow_name}"
        db.commit()
        raise HTTPException(status_code=400, detail=f"Unknown workflow: {workflow_name}")

    exec_rec.rq_job_id = rq_job.id
    db.commit()
    return {"execution_id": exec_rec.id, "rq_job_id": rq_job.id, "workflow_name": workflow_name, "status": "queued"}
