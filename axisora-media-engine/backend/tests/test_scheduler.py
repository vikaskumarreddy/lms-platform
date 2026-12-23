from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.database import SessionLocal
from app.models.content import ContentCategory, Series, Topic
from app.models.media import Video
from app.models.operations import SystemSetting, WorkflowExecution
from app.models.publishing import PublishingJob
from app.models.user import Account, Role, User
from app.services.scheduler import run_scheduler_tick

IST = ZoneInfo("Asia/Kolkata")


def test_ist_scheduler_slot_matching_idempotency_and_due_publish():
    db = SessionLocal()
    enqueued = []

    def fake_enqueue(queue_name, fn, *args, **kwargs):
        enqueued.append((queue_name, fn.__name__, args))
        return f"fake-rq-{len(enqueued)}"

    email_a = "test_sched_a@axisora.local"
    email_b = "test_sched_b@axisora.local"
    created_wf_ids = []
    created_pj_ids = []
    created_vid_ids = []
    created_topic_ids = []
    created_series_ids = []
    created_cat_ids = []
    created_acct_ids = []
    created_user_ids = []
    created_setting_ids = []

    try:
        role = db.query(Role).first()
        u_a = User(email=email_a, full_name="Sched A", password_hash="x", role_id=role.id, is_active=True)
        u_b = User(email=email_b, full_name="Sched B", password_hash="x", role_id=role.id, is_active=True)
        db.add_all([u_a, u_b])
        db.flush()
        created_user_ids = [u_a.id, u_b.id]

        a1 = Account(user_id=u_a.id, slug="sched-acct-a", name="Sched Channel A", is_default=True, is_active=True)
        b1 = Account(user_id=u_b.id, slug="sched-acct-b", name="Sched Channel B", is_default=True, is_active=True)
        db.add_all([a1, b1])
        db.flush()
        created_acct_ids = [a1.id, b1.id]

        cat = ContentCategory(account_id=a1.id, slug="sched-cat", name="Sched Cat")
        db.add(cat)
        db.flush()
        created_cat_ids.append(cat.id)

        ser = Series(
            account_id=a1.id,
            category_id=cat.id,
            slug="sched-docker-test",
            name="Docker Test",
            default_language="telugu-english",
            default_duration_sec=55,
            is_active=True,
        )
        db.add(ser)
        db.flush()
        created_series_ids.append(ser.id)

        t1 = Topic(
            account_id=a1.id,
            category_id=cat.id,
            series_id=ser.id,
            title="D01 — Docker Test Topic",
            summary="Visual explainer",
            status="approved",
        )
        db.add(t1)
        db.flush()
        created_topic_ids.append(t1.id)

        s_cfg = SystemSetting(
            user_id=u_a.id,
            key="daily_track_schedule",
            value_json={
                "timezone": "Asia/Kolkata",
                "tracks": [
                    {
                        "series_slug": "sched-docker-test",
                        "name": "Docker Test",
                        "time_ist": "08:00",
                        "language": "telugu-english",
                        "duration_sec": 55,
                        "enabled": True,
                    }
                ],
            },
        )
        db.add(s_cfg)
        db.flush()
        created_setting_ids.append(s_cfg.id)

        # Create 1 due approved PublishingJob and 1 future PublishingJob
        vid = Video(account_id=a1.id, title="Sched Test Video", status="Awaiting Approval", approval_status="Approved")
        db.add(vid)
        db.flush()
        created_vid_ids.append(vid.id)

        t_before = datetime(2026, 12, 23, 7, 55, tzinfo=IST).astimezone(timezone.utc)
        t_after = datetime(2026, 12, 23, 8, 5, tzinfo=IST).astimezone(timezone.utc)

        pj_due = PublishingJob(
            account_id=a1.id,
            video_id=vid.id,
            platform="youtube",
            idempotency_key="sched-test-due-key-1",
            title="Due Job",
            status="Scheduled",
            paused=False,
            scheduled_for=t_before - timedelta(minutes=1),
        )
        pj_future = PublishingJob(
            account_id=a1.id,
            video_id=vid.id,
            platform="instagram",
            idempotency_key="sched-test-future-key-1",
            title="Future Job",
            status="Scheduled",
            paused=False,
            scheduled_for=t_after + timedelta(hours=2),
        )
        db.add_all([pj_due, pj_future])
        db.commit()
        created_pj_ids = [pj_due.id, pj_future.id]

        # 1. At 07:55 IST: docker slot must NOT fire yet, only pj_due fires on 'publishing' queue
        res1 = run_scheduler_tick(db, now_utc=t_before, use_redis_lock=False, enqueue_fn=fake_enqueue)
        assert not [x for x in res1["tracks_triggered"] if x["series_slug"] == "sched-docker-test"]
        due_hits = [x for x in res1["pub_jobs_triggered"] if x["publishing_job_id"] == pj_due.id]
        future_hits = [x for x in res1["pub_jobs_triggered"] if x["publishing_job_id"] == pj_future.id]
        assert len(due_hits) == 1
        assert len(future_hits) == 0
        assert any(q == "publishing" and fn == "job_publish_video" and args == (pj_due.id,) for q, fn, args in enqueued)

        # 2. At 08:05 IST: docker slot MUST fire ONCE for u_a/a1 on 'render' queue
        res2 = run_scheduler_tick(db, now_utc=t_after, use_redis_lock=False, enqueue_fn=fake_enqueue)
        hits2 = [x for x in res2["tracks_triggered"] if x["series_slug"] == "sched-docker-test"]
        assert len(hits2) == 1
        assert hits2[0]["account_id"] == a1.id
        assert hits2[0]["topic_id"] == t1.id
        created_wf_ids.append(hits2[0]["execution_id"])
        assert any(q == "render" and fn == "job_run_scheduled_track" for q, fn, _ in enqueued)

        # 3. Running again at 08:10 IST on the SAME day MUST skip via DB idempotency (even without Redis lock!)
        t_repeat = datetime(2026, 12, 23, 8, 10, tzinfo=IST).astimezone(timezone.utc)
        res3 = run_scheduler_tick(db, now_utc=t_repeat, use_redis_lock=False, enqueue_fn=fake_enqueue)
        hits3 = [x for x in res3["tracks_triggered"] if x["series_slug"] == "sched-docker-test"]
        assert len(hits3) == 0
        assert any(
            x["series_slug"] == "sched-docker-test" and x["reason"] == "already_ran_today"
            for x in res3["tracks_skipped"]
        )
    finally:
        if created_pj_ids:
            db.query(PublishingJob).filter(PublishingJob.id.in_(created_pj_ids)).delete(synchronize_session=False)
        if created_wf_ids:
            db.query(WorkflowExecution).filter(WorkflowExecution.id.in_(created_wf_ids)).delete(synchronize_session=False)
        if created_vid_ids:
            db.query(Video).filter(Video.id.in_(created_vid_ids)).delete(synchronize_session=False)
        if created_topic_ids:
            db.query(Topic).filter(Topic.id.in_(created_topic_ids)).delete(synchronize_session=False)
        if created_series_ids:
            db.query(Series).filter(Series.id.in_(created_series_ids)).delete(synchronize_session=False)
        if created_cat_ids:
            db.query(ContentCategory).filter(ContentCategory.id.in_(created_cat_ids)).delete(synchronize_session=False)
        if created_setting_ids:
            db.query(SystemSetting).filter(SystemSetting.id.in_(created_setting_ids)).delete(synchronize_session=False)
        if created_acct_ids:
            db.query(Account).filter(Account.id.in_(created_acct_ids)).delete(synchronize_session=False)
        if created_user_ids:
            db.query(User).filter(User.id.in_(created_user_ids)).delete(synchronize_session=False)
        db.commit()
        db.close()
