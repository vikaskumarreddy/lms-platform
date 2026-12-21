"""Unit tests for the DB-backed encrypted credential vault (YouTube, Instagram, AI, TTS, Search, S3, SMTP)."""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.operations import SystemSetting
from app.services.credentials import (
    CRED_PREFIX,
    delete_credential,
    get_credential,
    list_credentials_masked,
    save_credentials,
)


def _mem_db():
    eng = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(eng, tables=[SystemSetting.__table__])
    return sessionmaker(bind=eng)()


def test_credentials_vault_encrypts_secrets_and_masks_previews():
    db = _mem_db()
    updated = save_credentials(db, {
        "YOUTUBE_CLIENT_ID": "123456-abc.apps.googleusercontent.com",
        "YOUTUBE_CLIENT_SECRET": "GOCSPX-super-secret-value-99",
        "INSTAGRAM_APP_ID": "987654321",
        "INSTAGRAM_APP_SECRET": "meta-secret-xyz-1234",
        "UNKNOWN_KEY_IGNORED": "should-not-persist",
    })
    assert "YOUTUBE_CLIENT_ID" in updated
    assert "YOUTUBE_CLIENT_SECRET" in updated
    assert "UNKNOWN_KEY_IGNORED" not in updated

    # Stored encrypted in DB (never plaintext!)
    row = db.query(SystemSetting).filter(SystemSetting.key == f"{CRED_PREFIX}YOUTUBE_CLIENT_SECRET").first()
    assert row is not None and row.is_secret is True
    assert "GOCSPX-super-secret" not in str(row.value_json["value"])

    # Runtime getter decrypts cleanly
    assert get_credential(db, "YOUTUBE_CLIENT_SECRET") == "GOCSPX-super-secret-value-99"
    assert get_credential(db, "YOUTUBE_CLIENT_ID") == "123456-abc.apps.googleusercontent.com"

    # Masked API listing never leaks plaintext secrets
    masked = list_credentials_masked(db)
    yt = next(g for g in masked["groups"] if g["group"] == "youtube")
    sec_field = next(f for f in yt["fields"] if f["key"] == "YOUTUBE_CLIENT_SECRET")
    assert sec_field["configured"] is True
    assert sec_field["source"] == "database"
    assert "super-secret" not in sec_field["value_preview"]

    # Saving masked placeholder must NOT overwrite stored secret
    save_credentials(db, {"YOUTUBE_CLIENT_SECRET": sec_field["value_preview"]})
    assert get_credential(db, "YOUTUBE_CLIENT_SECRET") == "GOCSPX-super-secret-value-99"

    # Deleting removes it cleanly
    assert delete_credential(db, "INSTAGRAM_APP_SECRET") is True
    assert get_credential(db, "INSTAGRAM_APP_SECRET") == ""
