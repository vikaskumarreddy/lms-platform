from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.deps import get_active_account
from app.core.database import SessionLocal
from app.models.content import ContentCategory, Series, Topic
from app.models.user import Account, Role, User
from app.services.credentials import delete_credential, get_credential, save_credentials


def test_user_scoped_credentials_and_account_isolation():
    db = SessionLocal()
    try:
        role = db.query(Role).first()
        u_a = db.query(User).filter(User.email == "test_iso_a@axisora.local").first()
        if not u_a:
            u_a = User(email="test_iso_a@axisora.local", full_name="Iso A", password_hash="x", role_id=role.id, is_active=True)
            db.add(u_a)
            db.flush()
        u_b = db.query(User).filter(User.email == "test_iso_b@axisora.local").first()
        if not u_b:
            u_b = User(email="test_iso_b@axisora.local", full_name="Iso B", password_hash="x", role_id=role.id, is_active=True)
            db.add(u_b)
            db.flush()

        a1 = db.query(Account).filter(Account.user_id == u_a.id, Account.slug == "iso-ch-1").first()
        if not a1:
            a1 = Account(user_id=u_a.id, slug="iso-ch-1", name="Iso Channel 1", is_default=True)
            db.add(a1); db.flush()
        a2 = db.query(Account).filter(Account.user_id == u_a.id, Account.slug == "iso-ch-2").first()
        if not a2:
            a2 = Account(user_id=u_a.id, slug="iso-ch-2", name="Iso Channel 2", is_default=False)
            db.add(a2); db.flush()
        b1 = db.query(Account).filter(Account.user_id == u_b.id, Account.slug == "iso-ch-b").first()
        if not b1:
            b1 = Account(user_id=u_b.id, slug="iso-ch-b", name="Iso Channel B", is_default=True)
            db.add(b1); db.flush()
        db.commit()

        # 1. User-level credentials are shared across u_a's accounts, isolated from u_b!
        save_credentials(db, {"GEMINI_MODEL": "gemini-user-a-test"}, user_id=u_a.id)
        save_credentials(db, {"GEMINI_MODEL": "gemini-user-b-test"}, user_id=u_b.id)
        assert get_credential(db, "GEMINI_MODEL", user_id=u_a.id) == "gemini-user-a-test"
        assert get_credential(db, "GEMINI_MODEL", user_id=u_b.id) == "gemini-user-b-test"

        # 2. Cross-user X-Account-Id is strictly rejected with 403!
        fake_req_ok = SimpleNamespace(headers={"X-Account-Id": str(a2.id)}, query_params={})
        assert get_active_account(fake_req_ok, user=u_a, db=db).id == a2.id

        fake_req_forbidden = SimpleNamespace(headers={"X-Account-Id": str(a1.id)}, query_params={})
        with pytest.raises(HTTPException) as exc:
            get_active_account(fake_req_forbidden, user=u_b, db=db)
        assert exc.value.status_code == 403

        # 3. Same slug allowed across DIFFERENT accounts!
        c1 = db.query(ContentCategory).filter(ContentCategory.account_id == a1.id, ContentCategory.slug == "iso-cat").first()
        if not c1:
            c1 = ContentCategory(account_id=a1.id, slug="iso-cat", name="Cat A1")
            db.add(c1)
        c2 = db.query(ContentCategory).filter(ContentCategory.account_id == a2.id, ContentCategory.slug == "iso-cat").first()
        if not c2:
            c2 = ContentCategory(account_id=a2.id, slug="iso-cat", name="Cat A2")
            db.add(c2)
        db.commit()
        assert c1.id != c2.id

        # 4. Topics isolated per account
        t1 = Topic(account_id=a1.id, category_id=c1.id, title="Only in A1", summary="x")
        db.add(t1); db.commit()
        assert db.query(Topic).filter(Topic.account_id == a1.id, Topic.title == "Only in A1").count() == 1
        assert db.query(Topic).filter(Topic.account_id == a2.id, Topic.title == "Only in A1").count() == 0
        assert db.query(Topic).filter(Topic.account_id == b1.id, Topic.title == "Only in A1").count() == 0

        # Cleanup test fixtures cleanly
        delete_credential(db, "GEMINI_MODEL", user_id=u_a.id)
        delete_credential(db, "GEMINI_MODEL", user_id=u_b.id)
        db.delete(u_a); db.delete(u_b)
        db.commit()
    finally:
        db.close()
