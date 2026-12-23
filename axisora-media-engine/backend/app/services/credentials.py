"""Encrypted Database-Backed Credential Vault (replaces .env-only account credentials).

Stores YouTube, Instagram, AI, TTS, Search, S3 Storage, and Notification credentials
in PostgreSQL `system_settings` (prefixed `cred:<KEY>`), encrypted at rest with Fernet
(`app.core.security.encrypt_secret` / `decrypt_secret`).
Every read API returns ONLY masked previews — never plaintext secret values.
Falls back gracefully to `.env` defaults if a key has not yet been saved in the DB.
"""
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_secret, encrypt_secret, mask_secret
from app.models.operations import SystemSetting

CRED_PREFIX = "cred:"

# Ordered UI schema grouped cleanly for Settings -> Credentials
CREDENTIAL_SCHEMA: list[dict[str, Any]] = [
    # --- YouTube OAuth ---
    {"group": "youtube", "group_label": "YouTube Data API v3", "key": "YOUTUBE_CLIENT_ID", "label": "Client ID", "secret": False, "placeholder": "123456-abc.apps.googleusercontent.com"},
    {"group": "youtube", "group_label": "YouTube Data API v3", "key": "YOUTUBE_CLIENT_SECRET", "label": "Client Secret", "secret": True, "placeholder": "GOCSPX-..."},
    {"group": "youtube", "group_label": "YouTube Data API v3", "key": "YOUTUBE_REDIRECT_URI", "label": "OAuth Redirect URI", "secret": False, "placeholder": "https://studio.axisoraforge.in/api/publishing/oauth/youtube/callback"},
    # --- Instagram Graph API (Unified Login / Direct Token) ---
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_ACCESS_TOKEN", "label": "Access Token (System User / Unified Login Token — Fastest!)", "secret": True, "placeholder": "EAA... (generated from Meta Business Suite / App Dashboard)"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_CONFIG_ID", "label": "Unified Login Configuration ID (config_id)", "secret": False, "placeholder": "e.g., 1234567890123456"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_BUSINESS_ACCOUNT_ID", "label": "Instagram Business Account ID (Optional — Auto-discovered)", "secret": False, "placeholder": "17841400000000000"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_APP_ID", "label": "Meta App ID (Optional — for Unified Login Redirect)", "secret": False, "placeholder": "123456789012345"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_APP_SECRET", "label": "Meta App Secret (Optional — for OAuth Code Exchange)", "secret": True, "placeholder": "Meta App Secret"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_REDIRECT_URI", "label": "OAuth Redirect URI", "secret": False, "placeholder": "https://studio.axisoraforge.in/api/publishing/oauth/instagram/callback"},
    {"group": "instagram", "group_label": "Instagram Graph API (Reels)", "key": "INSTAGRAM_GRAPH_VERSION", "label": "Graph API Version", "secret": False, "placeholder": "v21.0"},
    # --- AI Providers ---
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "DEFAULT_AI_PROVIDER", "label": "Default Provider (auto/gemini/groq/ollama/openai)", "secret": False, "placeholder": "auto"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "GEMINI_API_KEY", "label": "Google Gemini API Key", "secret": True, "placeholder": "AIza..."},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "GEMINI_MODEL", "label": "Gemini Model", "secret": False, "placeholder": "gemini-3.5-flash"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "GROQ_API_KEY", "label": "Groq API Key", "secret": True, "placeholder": "gsk_..."},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "GROQ_MODEL", "label": "Groq Model", "secret": False, "placeholder": "llama-3.3-70b-versatile"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "OLLAMA_BASE_URL", "label": "Ollama Base URL (Local Free)", "secret": False, "placeholder": "http://host.docker.internal:11434"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "OLLAMA_MODEL", "label": "Ollama Model", "secret": False, "placeholder": "llama3.2"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "OPENAI_API_KEY", "label": "OpenAI / Compatible API Key", "secret": True, "placeholder": "sk-..."},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "OPENAI_BASE_URL", "label": "OpenAI Base URL", "secret": False, "placeholder": "https://api.openai.com/v1"},
    {"group": "ai", "group_label": "AI Script & Research Providers", "key": "OPENAI_MODEL", "label": "OpenAI Model", "secret": False, "placeholder": "gpt-4o-mini"},
    # --- Voice / TTS ---
    {"group": "tts", "group_label": "Voice / TTS Providers", "key": "DEFAULT_TTS_PROVIDER", "label": "Default TTS (auto/gemini_tts/elevenlabs/edge_tts/espeak_ng)", "secret": False, "placeholder": "auto"},
    {"group": "tts", "group_label": "Voice / TTS Providers", "key": "AZURE_SPEECH_KEY", "label": "Azure Speech Key", "secret": True, "placeholder": "Azure key"},
    {"group": "tts", "group_label": "Voice / TTS Providers", "key": "AZURE_SPEECH_REGION", "label": "Azure Region", "secret": False, "placeholder": "centralindia"},
    {"group": "tts", "group_label": "Voice / TTS Providers", "key": "ELEVENLABS_API_KEY", "label": "ElevenLabs API Key", "secret": True, "placeholder": "xi-..."},
    # --- Search Providers ---
    {"group": "search", "group_label": "Search Providers (Optional)", "key": "BRAVE_SEARCH_API_KEY", "label": "Brave Search API Key", "secret": True, "placeholder": "BSA..."},
    {"group": "search", "group_label": "Search Providers (Optional)", "key": "SERPER_API_KEY", "label": "Serper.dev API Key", "secret": True, "placeholder": "Serper key"},
    {"group": "search", "group_label": "Search Providers (Optional)", "key": "TAVILY_API_KEY", "label": "Tavily API Key", "secret": True, "placeholder": "tvly-..."},
    # --- Stock Footage & AI Video Providers ---
    {"group": "video_media", "group_label": "Stock Footage & AI Video Providers", "key": "PEXELS_API_KEY", "label": "Pexels API Key (Free Commercial Stock)", "secret": True, "placeholder": "Free key from pexels.com/api"},
    {"group": "video_media", "group_label": "Stock Footage & AI Video Providers", "key": "PIXABAY_API_KEY", "label": "Pixabay API Key (Free Stock + Music)", "secret": True, "placeholder": "Free key from pixabay.com/api/docs"},
    {"group": "video_media", "group_label": "Stock Footage & AI Video Providers", "key": "FAL_API_KEY", "label": "fal.ai API Key (Optional Paid — Budget Gated)", "secret": True, "placeholder": "Optional — disabled until key entered"},
    # --- Storage ---
    {"group": "storage", "group_label": "S3-Compatible Media Storage", "key": "S3_ENDPOINT_URL", "label": "S3 Endpoint URL", "secret": False, "placeholder": "https://s3.ap-south-1.amazonaws.com"},
    {"group": "storage", "group_label": "S3-Compatible Media Storage", "key": "S3_BUCKET", "label": "S3 Bucket Name", "secret": False, "placeholder": "axisora-media-prod"},
    {"group": "storage", "group_label": "S3-Compatible Media Storage", "key": "S3_REGION", "label": "S3 Region", "secret": False, "placeholder": "ap-south-1"},
    {"group": "storage", "group_label": "S3-Compatible Media Storage", "key": "S3_ACCESS_KEY_ID", "label": "S3 Access Key ID", "secret": True, "placeholder": "AKIA..."},
    {"group": "storage", "group_label": "S3-Compatible Media Storage", "key": "S3_SECRET_ACCESS_KEY", "label": "S3 Secret Access Key", "secret": True, "placeholder": "S3 secret"},
    # --- Notifications / SMTP ---
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "NOTIFICATION_WEBHOOK_URL", "label": "Webhook Alert URL (Discord/Slack/n8n)", "secret": True, "placeholder": "https://..."},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "SMTP_HOST", "label": "SMTP Host", "secret": False, "placeholder": "smtp.gmail.com"},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "SMTP_PORT", "label": "SMTP Port", "secret": False, "placeholder": "587"},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "SMTP_USER", "label": "SMTP Username", "secret": False, "placeholder": "alerts@axisoraforge.in"},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "SMTP_PASSWORD", "label": "SMTP App Password", "secret": True, "placeholder": "App password"},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "SMTP_FROM", "label": "From Email", "secret": False, "placeholder": "alerts@axisoraforge.in"},
    {"group": "notifications", "group_label": "Alerts, Webhook & SMTP", "key": "ADMIN_NOTIFICATION_EMAIL", "label": "Admin Alert Email", "secret": False, "placeholder": "admin@axisoraforge.in"},
]

SCHEMA_BY_KEY: dict[str, dict[str, Any]] = {item["key"]: item for item in CREDENTIAL_SCHEMA}


def get_credential(db: Optional[Session], key: str, default: str = "", user_id: Optional[int] = None) -> str:
    """Resolve credential value: User-scoped PostgreSQL encrypted vault first, then legacy global DB row, then `.env` fallback."""
    if db is not None:
        db_key = f"{CRED_PREFIX}{key}"
        row = None
        if user_id is not None:
            row = db.query(SystemSetting).filter(SystemSetting.user_id == user_id, SystemSetting.key == db_key).first()
        if row is None and user_id is None:
            row = db.query(SystemSetting).filter(SystemSetting.key == db_key).order_by(SystemSetting.id.asc()).first()
        if row and isinstance(row.value_json, dict):
            raw = str(row.value_json.get("value") or "")
            if raw:
                return decrypt_secret(raw) if row.is_secret else raw
    env_val = getattr(settings, key, None)
    if env_val is None or str(env_val) == "":
        return default
    return str(env_val)


def list_credentials_masked(db: Session, user_id: Optional[int] = None) -> dict[str, Any]:
    """Return grouped user-level credentials schema with masked previews & source ('database' | 'env' | 'unset')."""
    q = db.query(SystemSetting).filter(SystemSetting.key.like(f"{CRED_PREFIX}%"))
    if user_id is not None:
        q = q.filter(SystemSetting.user_id == user_id)
    db_rows = {r.key[len(CRED_PREFIX):]: r for r in q.all()}
    groups: dict[str, dict[str, Any]] = {}
    for spec in CREDENTIAL_SCHEMA:
        k = spec["key"]
        row = db_rows.get(k)
        source = "unset"
        plaintext = ""
        if row and isinstance(row.value_json, dict) and str(row.value_json.get("value") or ""):
            raw = str(row.value_json["value"])
            plaintext = decrypt_secret(raw) if row.is_secret else raw
            if plaintext:
                source = "database"
        if not plaintext:
            ev = getattr(settings, k, "")
            if ev is not None and str(ev) != "":
                plaintext = str(ev)
                source = "env"

        display = mask_secret(plaintext) if (spec["secret"] and plaintext) else plaintext
        g = spec["group"]
        if g not in groups:
            groups[g] = {"group": g, "label": spec["group_label"], "fields": []}
        groups[g]["fields"].append({
            "key": k,
            "label": spec["label"],
            "secret": spec["secret"],
            "placeholder": spec["placeholder"],
            "configured": bool(plaintext),
            "source": source,
            "value_preview": display,
        })
    return {"groups": list(groups.values())}


def save_credentials(db: Session, values: dict[str, Any], user_id: Optional[int] = None) -> list[str]:
    """Encrypt and persist allowlisted user-level credentials in PostgreSQL. Returns list of updated key names."""
    updated: list[str] = []
    for k, v in (values or {}).items():
        spec = SCHEMA_BY_KEY.get(k)
        if not spec:
            continue
        if v is None:
            continue
        sval = str(v).strip()
        if not sval or (spec["secret"] and (sval == "****" or "..." in sval and len(sval) <= 15)):
            continue
        db_key = f"{CRED_PREFIX}{k}"
        stored_val = encrypt_secret(sval) if spec["secret"] else sval
        q = db.query(SystemSetting).filter(SystemSetting.key == db_key)
        if user_id is not None:
            q = q.filter(SystemSetting.user_id == user_id)
        row = q.first()
        if not row:
            row = SystemSetting(
                user_id=user_id,
                key=db_key,
                value_json={"value": stored_val, "group": spec["group"]},
                is_secret=bool(spec["secret"]),
                description=f"{spec['group_label']} — {spec['label']}",
            )
            db.add(row)
        else:
            row.value_json = {"value": stored_val, "group": spec["group"]}
            row.is_secret = bool(spec["secret"])
        updated.append(k)
    if updated:
        db.commit()
    return updated


def delete_credential(db: Session, key: str, user_id: Optional[int] = None) -> bool:
    if key not in SCHEMA_BY_KEY:
        return False
    q = db.query(SystemSetting).filter(SystemSetting.key == f"{CRED_PREFIX}{key}")
    if user_id is not None:
        q = q.filter(SystemSetting.user_id == user_id)
    row = q.first()
    if not row:
        return False
    db.delete(row)
    db.commit()
    return True
