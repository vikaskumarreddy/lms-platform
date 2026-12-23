import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.redis_client import distributed_lock
from app.core.security import decrypt_secret, encrypt_secret
from app.models.media import Video, VideoApproval
from app.models.publishing import PlatformAccount, PublishingJob
from app.services.credentials import get_credential
from app.services.notifications import create_notification
from app.services.storage import get_storage

logger = logging.getLogger(__name__)

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

INSTAGRAM_SCOPES = [
    "instagram_basic",
    "instagram_content_publish",
    "instagram_manage_insights",
    "pages_show_list",
    "pages_read_engagement",
]


def make_idempotency_key(video_id: int, platform: str, account_id: Optional[int] = None) -> str:
    raw = f"axisora:{video_id}:{platform.lower()}:{account_id or 'default'}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def build_youtube_oauth_url(state: str, db: Optional[Session] = None) -> dict:
    yt_cid = get_credential(db, "YOUTUBE_CLIENT_ID")
    yt_sec = get_credential(db, "YOUTUBE_CLIENT_SECRET")
    yt_redir = get_credential(db, "YOUTUBE_REDIRECT_URI", settings.YOUTUBE_REDIRECT_URI)
    if not yt_cid or not yt_sec:
        return {
            "configured": False,
            "auth_url": None,
            "message": "Enter YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in Settings → Credentials (stored encrypted in PostgreSQL).",
        }
    params = {
        "client_id": yt_cid,
        "redirect_uri": yt_redir,
        "response_type": "code",
        "scope": " ".join(YOUTUBE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return {"configured": True, "auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"}


def exchange_youtube_code(db: Session, code: str) -> PlatformAccount:
    yt_cid = get_credential(db, "YOUTUBE_CLIENT_ID")
    yt_sec = get_credential(db, "YOUTUBE_CLIENT_SECRET")
    yt_redir = get_credential(db, "YOUTUBE_REDIRECT_URI", settings.YOUTUBE_REDIRECT_URI)
    if not yt_cid or not yt_sec:
        raise RuntimeError("YouTube OAuth client credentials are not configured in Settings → Credentials.")
    with httpx.Client(timeout=20.0) as client:
        tok_resp = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": yt_cid,
                "client_secret": yt_sec,
                "redirect_uri": yt_redir,
                "grant_type": "authorization_code",
            },
        )
        tok_resp.raise_for_status()
        tok = tok_resp.json()
        access_token = tok["access_token"]
        refresh_token = tok.get("refresh_token", "")
        expires_in = int(tok.get("expires_in", 3600))

        ch_resp = client.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet,statistics", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
        )
        ch_resp.raise_for_status()
        items = ch_resp.json().get("items", [])
        ch_id = items[0]["id"] if items else ""
        ch_name = items[0]["snippet"]["title"] if items else "YouTube Channel"

    acct = db.query(PlatformAccount).filter(PlatformAccount.platform == "youtube", PlatformAccount.external_account_id == ch_id).first()
    if not acct:
        acct = PlatformAccount(platform="youtube", external_account_id=ch_id)
        db.add(acct)
    acct.account_name = ch_name
    acct.access_token_enc = encrypt_secret(access_token)
    if refresh_token:
        acct.refresh_token_enc = encrypt_secret(refresh_token)
    acct.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    acct.scopes = YOUTUBE_SCOPES
    acct.status = "connected"
    acct.last_error = ""
    db.commit()
    db.refresh(acct)
    return acct


def _refresh_youtube_token(db: Session, acct: PlatformAccount) -> str:
    access_token = decrypt_secret(acct.access_token_enc)
    if acct.token_expires_at and acct.token_expires_at > datetime.now(timezone.utc) + timedelta(minutes=2) and access_token:
        return access_token
    refresh_token = decrypt_secret(acct.refresh_token_enc)
    yt_cid = get_credential(db, "YOUTUBE_CLIENT_ID")
    yt_sec = get_credential(db, "YOUTUBE_CLIENT_SECRET")
    if not refresh_token or not yt_cid:
        acct.status = "expired"
        acct.last_error = "Refresh token missing; administrator must re-authorize YouTube."
        db.commit()
        raise RuntimeError(acct.last_error)

    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": yt_cid,
                "client_secret": yt_sec,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
        resp.raise_for_status()
        tok = resp.json()
    new_access = tok["access_token"]
    acct.access_token_enc = encrypt_secret(new_access)
    acct.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(tok.get("expires_in", 3600)))
    acct.status = "connected"
    acct.last_error = ""
    db.commit()
    return new_access


def build_instagram_oauth_url(state: str, db: Optional[Session] = None) -> dict:
    ig_id = get_credential(db, "INSTAGRAM_APP_ID")
    ig_sec = get_credential(db, "INSTAGRAM_APP_SECRET")
    ig_cfg = get_credential(db, "INSTAGRAM_CONFIG_ID")
    ig_redir = get_credential(db, "INSTAGRAM_REDIRECT_URI", settings.INSTAGRAM_REDIRECT_URI)
    ig_ver = get_credential(db, "INSTAGRAM_GRAPH_VERSION", settings.INSTAGRAM_GRAPH_VERSION)
    # Modern Meta Unified Login (Facebook Login for Business) uses config_id instead of raw scope lists
    if ig_id and ig_cfg:
        params = {
            "client_id": ig_id,
            "redirect_uri": ig_redir,
            "config_id": ig_cfg,
            "response_type": "code",
            "override_default_response_type": "true",
            "state": state,
        }
        return {"configured": True, "auth_url": f"https://www.facebook.com/{ig_ver}/dialog/oauth?{urlencode(params)}"}
    if not ig_id or not ig_sec:
        return {
            "configured": False,
            "auth_url": None,
            "message": "Paste your INSTAGRAM_ACCESS_TOKEN right here in Publishing Studio (recommended for Meta Unified Login), OR add INSTAGRAM_APP_ID + INSTAGRAM_CONFIG_ID in Settings → Account & API Credentials.",
        }
    params = {
        "client_id": ig_id,
        "redirect_uri": ig_redir,
        "response_type": "code",
        "scope": ",".join(INSTAGRAM_SCOPES),
        "state": state,
    }
    return {"configured": True, "auth_url": f"https://www.facebook.com/{ig_ver}/dialog/oauth?{urlencode(params)}"}


def _discover_instagram_account(client: httpx.Client, ver: str, token: str, override_id: str = "") -> tuple[str, str]:
    """Discover Instagram Professional/Business Account ID + @username across:
    1) Meta Unified Login (System User): /me/assigned_instagram_accounts
    2) Explicit override account ID: /{ig_id}?fields=id,username
    3) Legacy Facebook Page link: /me/accounts?fields=instagram_business_account{id,username}
    4) Direct Instagram Graph host: graph.instagram.com/me?fields=id,username
    """
    errors: list[str] = []

    if override_id:
        try:
            r = client.get(f"https://graph.facebook.com/{ver}/{override_id}", params={"fields": "id,username,name", "access_token": token})
            if r.status_code == 200:
                d = r.json()
                return str(d["id"]), f"@{d.get('username') or d.get('name') or d['id']}"
            errors.append(f"id lookup HTTP {r.status_code}")
        except Exception as exc:
            errors.append(f"id lookup: {exc}")

    # 1. Unified Login endpoint (no Facebook Page required!)
    try:
        r = client.get(f"https://graph.facebook.com/{ver}/me/assigned_instagram_accounts", params={"fields": "id,username,name", "access_token": token})
        if r.status_code == 200:
            items = r.json().get("data") or []
            if items:
                it = items[0]
                return str(it["id"]), f"@{it.get('username') or it.get('name') or it['id']}"
        else:
            errors.append(f"assigned_instagram_accounts HTTP {r.status_code}")
    except Exception as exc:
        errors.append(f"assigned_instagram_accounts: {exc}")

    # 2. Legacy Facebook Page linked IG business account
    try:
        r = client.get(f"https://graph.facebook.com/{ver}/me/accounts", params={"fields": "id,name,instagram_business_account{id,username}", "access_token": token})
        if r.status_code == 200:
            for page in r.json().get("data") or []:
                iba = page.get("instagram_business_account")
                if iba and iba.get("id"):
                    return str(iba["id"]), f"@{iba.get('username', 'instagram')}"
        else:
            errors.append(f"me/accounts HTTP {r.status_code}")
    except Exception as exc:
        errors.append(f"me/accounts: {exc}")

    # 3. Direct Instagram User Token host (graph.instagram.com)
    try:
        r = client.get(f"https://graph.instagram.com/{ver}/me", params={"fields": "id,username", "access_token": token})
        if r.status_code == 200 and r.json().get("id"):
            d = r.json()
            return str(d["id"]), f"@{d.get('username', d['id'])}"
        errors.append(f"graph.instagram.com HTTP {r.status_code}")
    except Exception as exc:
        errors.append(f"graph.instagram.com: {exc}")

    raise RuntimeError(
        "Could not discover an Instagram Professional/Business account from this token "
        f"({'; '.join(errors)}). Ensure the token has instagram_basic & instagram_content_publish permissions, "
        "or enter the Instagram Business Account ID manually."
    )


def connect_instagram_with_token(
    db: Session,
    access_token: str,
    account_id_override: str = "",
    config_id: str = "",
) -> PlatformAccount:
    """Connect Instagram directly via Meta Unified Login / Business Integration System User Access Token."""
    from app.services.credentials import save_credentials

    token = (access_token or "").strip()
    if not token:
        raise ValueError("Instagram access token is required.")
    ver = get_credential(db, "INSTAGRAM_GRAPH_VERSION", settings.INSTAGRAM_GRAPH_VERSION)
    ov_id = (account_id_override or get_credential(db, "INSTAGRAM_BUSINESS_ACCOUNT_ID") or "").strip()

    with httpx.Client(timeout=20.0) as client:
        ig_id, ig_name = _discover_instagram_account(client, ver, token, override_id=ov_id)

    # Save encrypted token + optional config_id into credential vault too
    to_save = {"INSTAGRAM_ACCESS_TOKEN": token, "INSTAGRAM_BUSINESS_ACCOUNT_ID": ig_id}
    if config_id and config_id.strip():
        to_save["INSTAGRAM_CONFIG_ID"] = config_id.strip()
    save_credentials(db, to_save)

    acct = db.query(PlatformAccount).filter(PlatformAccount.platform == "instagram", PlatformAccount.external_account_id == ig_id).first()
    if not acct:
        acct = PlatformAccount(platform="instagram", external_account_id=ig_id)
        db.add(acct)
    acct.account_name = ig_name
    acct.access_token_enc = encrypt_secret(token)
    # System User tokens from Unified Login are long-lived/non-expiring; track 60-day review check
    acct.token_expires_at = datetime.now(timezone.utc) + timedelta(days=60)
    acct.scopes = ["instagram_basic", "instagram_content_publish", "unified_login_token"]
    acct.status = "connected"
    acct.last_error = ""
    db.commit()
    db.refresh(acct)
    return acct


def exchange_instagram_code(db: Session, code: str) -> PlatformAccount:
    ig_app_id = get_credential(db, "INSTAGRAM_APP_ID")
    ig_app_sec = get_credential(db, "INSTAGRAM_APP_SECRET")
    ig_redir = get_credential(db, "INSTAGRAM_REDIRECT_URI", settings.INSTAGRAM_REDIRECT_URI)
    if not ig_app_id or not ig_app_sec:
        raise RuntimeError("Instagram App ID & Secret are not configured. You can connect directly using your Access Token in Publishing Studio instead!")
    ver = get_credential(db, "INSTAGRAM_GRAPH_VERSION", settings.INSTAGRAM_GRAPH_VERSION)
    with httpx.Client(timeout=20.0) as client:
        r1 = client.get(
            f"https://graph.facebook.com/{ver}/oauth/access_token",
            params={
                "client_id": ig_app_id,
                "redirect_uri": ig_redir,
                "client_secret": ig_app_sec,
                "code": code,
            },
        )
        r1.raise_for_status()
        short_tok = r1.json()["access_token"]

        # Exchange for long-lived token when supported (System User tokens already come long-lived!)
        long_tok = short_tok
        expires_in = 60 * 86400
        try:
            r2 = client.get(
                f"https://graph.facebook.com/{ver}/oauth/access_token",
                params={
                    "grant_type": "fb_exchange_token",
                    "client_id": ig_app_id,
                    "client_secret": ig_app_sec,
                    "fb_exchange_token": short_tok,
                },
            )
            if r2.status_code == 200 and r2.json().get("access_token"):
                long_data = r2.json()
                long_tok = long_data["access_token"]
                expires_in = int(long_data.get("expires_in", 60 * 86400))
        except Exception:
            pass

        ig_id, ig_name = _discover_instagram_account(client, ver, long_tok, override_id=get_credential(db, "INSTAGRAM_BUSINESS_ACCOUNT_ID"))

    acct = db.query(PlatformAccount).filter(PlatformAccount.platform == "instagram", PlatformAccount.external_account_id == ig_id).first()
    if not acct:
        acct = PlatformAccount(platform="instagram", external_account_id=ig_id)
        db.add(acct)
    acct.account_name = ig_name
    acct.access_token_enc = encrypt_secret(long_tok)
    acct.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
    acct.scopes = INSTAGRAM_SCOPES
    acct.status = "connected"
    acct.last_error = ""
    db.commit()
    db.refresh(acct)
    return acct


def _assert_video_approved(db: Session, video: Video) -> None:
    """Enforce strict APPROVAL-FIRST gate with version hash matching."""
    if not video.qa_passed:
        raise ValueError("Video has not passed mandatory automated QA checks (80/100 threshold) and cannot be published.")
    if video.approval_status != "Approved":
        raise ValueError(f"APPROVAL-FIRST BLOCK: Video approval status is '{video.approval_status}'. Explicit human approval is required before publishing.")
    active = (
        db.query(VideoApproval)
        .filter(
            VideoApproval.video_id == video.id,
            VideoApproval.is_active.is_(True),
            VideoApproval.decision == "approved",
        )
        .order_by(VideoApproval.decided_at.desc())
        .first()
    )
    if not active:
        raise ValueError("APPROVAL-FIRST BLOCK: No active approval record found for this video version.")
    if active.video_version_hash != video.video_version_hash or active.metadata_hash != video.metadata_hash:
        raise ValueError("APPROVAL-FIRST BLOCK: Video or metadata changed after approval. Re-approve the latest version before publishing.")


def enqueue_publishing_job(
    db: Session,
    video: Video,
    platform: str,
    title: Optional[str] = None,
    description: Optional[str] = None,
    hashtags: Optional[list[str]] = None,
    tags: Optional[list[str]] = None,
    privacy_status: str = "private",
    scheduled_for: Optional[datetime] = None,
    platform_account_id: Optional[int] = None,
) -> tuple[PublishingJob, bool]:
    """Create an idempotent publishing job. STRICTLY enforces Approval-First gate."""
    _assert_video_approved(db, video)

    platform = platform.lower()
    if platform not in ("youtube", "instagram"):
        raise ValueError("Platform must be 'youtube' or 'instagram'.")

    acct = None
    if platform_account_id:
        acct = db.query(PlatformAccount).filter(PlatformAccount.id == platform_account_id, PlatformAccount.platform == platform, PlatformAccount.account_id == video.account_id).first()
    else:
        acct = db.query(PlatformAccount).filter(PlatformAccount.platform == platform, PlatformAccount.status == "connected", PlatformAccount.account_id == video.account_id).first()

    idem_key = make_idempotency_key(video.id, platform, acct.id if acct else None)
    existing = db.query(PublishingJob).filter(PublishingJob.idempotency_key == idem_key).first()
    if existing:
        return existing, False

    meta = video.metadata_pack or {}
    default_title = meta.get("youtube_title") if platform == "youtube" else video.title
    default_desc = meta.get("description") if platform == "youtube" else meta.get("instagram_caption", "")

    status = "Scheduled" if acct and acct.status == "connected" else "Awaiting Authorization"
    job = PublishingJob(
        video_id=video.id,
        platform_account_id=acct.id if acct else None,
        platform=platform,
        idempotency_key=idem_key,
        title=(title or default_title or video.title)[:255],
        description=description if description is not None else (default_desc or ""),
        hashtags=hashtags if hashtags is not None else (meta.get("hashtags") or []),
        tags=tags if tags is not None else (meta.get("tags") or []),
        privacy_status=privacy_status,
        scheduled_for=scheduled_for or datetime.now(timezone.utc),
        status=status,
        last_error="" if acct else f"No authorized {platform.title()} account connected. Connect in Publishing Studio.",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, True


def _sanitize_youtube_text(text: str, max_bytes: int = 4900, max_chars: int = 4900) -> str:
    """YouTube Data API v3 strictly forbids '<' and '>' in title/description and enforces UTF-8 byte limits."""
    import re
    s = str(text or "")
    # Strip disallowed ASCII control chars (keep \n and \t)
    s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
    # Replace angle brackets cleanly so developer placeholders like <filename> stay readable
    s = s.replace("<<<<<<<", "[[conflict start]]").replace(">>>>>>>", "[[conflict end]]")
    s = s.replace("<", "[").replace(">", "]")
    s = s[:max_chars]
    # Trim safely to UTF-8 byte budget (Telugu Unicode chars take 3 bytes each!)
    encoded = s.encode("utf-8")
    if len(encoded) > max_bytes:
        s = encoded[:max_bytes].decode("utf-8", errors="ignore")
    return s.strip()


def _publish_youtube_real(db: Session, job: PublishingJob, video: Video, acct: PlatformAccount) -> dict:
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    access_token = _refresh_youtube_token(db, acct)
    refresh_token = decrypt_secret(acct.refresh_token_enc)
    creds = Credentials(
        token=access_token,
        refresh_token=refresh_token or None,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=get_credential(db, "YOUTUBE_CLIENT_ID"),
        client_secret=get_credential(db, "YOUTUBE_CLIENT_SECRET"),
        scopes=YOUTUBE_SCOPES,
    )
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    storage = get_storage()
    local_mp4 = storage.get_local_path(video.video_storage_key)

    desc_full = job.description or ""
    meta_pack = video.metadata_pack or {}
    ser_name = str(meta_pack.get("series_name") or "").strip()
    part_num = meta_pack.get("part_number")
    if ser_name and ser_name.lower() not in desc_full.lower():
        header = f"Part {part_num} | {ser_name} Series" if part_num else f"Series: {ser_name}"
        next_ln = f"Subscribe for Part {int(part_num) + 1} in the {ser_name} playlist!" if part_num else ""
        desc_full = f"{header}\n{next_ln}\n\n{desc_full}".strip()
    if job.hashtags:
        desc_full = f"{desc_full}\n\n{' '.join(job.hashtags)}"
    raw_title = str(job.title or "").replace("| Axisora Forge", "").replace("— Axisora Forge", "").strip()
    safe_title = _sanitize_youtube_text(raw_title, max_bytes=100, max_chars=98) or "Axisora Forge Tech Short"
    safe_desc = _sanitize_youtube_text(desc_full, max_bytes=4900, max_chars=4900)
    safe_tags: list[str] = []
    tags_total = 0
    for t in (job.tags or [])[:30]:
        st = _sanitize_youtube_text(str(t).lstrip("#"), max_bytes=60, max_chars=40)
        if st and tags_total + len(st) + 1 <= 480:
            safe_tags.append(st)
            tags_total += len(st) + 1

    # Detect audio language so YouTube does NOT mis-label Indian English as Hindi Devanagari!
    has_telugu = any("\u0c00" <= ch <= "\u0c7f" for ch in f"{job.title or ''} {job.description or ''}")
    script_lang = (video.script.language if getattr(video, "script", None) else "en-IN") or "en-IN"
    audio_lang = "te" if (has_telugu or "telugu" in script_lang.lower()) else "en-IN"

    status_body: dict = {"privacyStatus": job.privacy_status, "selfDeclaredMadeForKids": False}
    if job.scheduled_for and job.scheduled_for > datetime.now(timezone.utc) + timedelta(minutes=5):
        status_body["privacyStatus"] = "private"
        status_body["publishAt"] = job.scheduled_for.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    body = {
        "snippet": {
            "title": safe_title,
            "description": safe_desc,
            "tags": safe_tags,
            "categoryId": "28",  # Science & Technology
            "defaultLanguage": audio_lang,
            "defaultAudioLanguage": audio_lang,
        },
        "status": status_body,
    }
    media = MediaFileUpload(str(local_mp4), mimetype="video/mp4", chunksize=4 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = req.next_chunk()

    yt_video_id = response["id"]
    thumb_uploaded = False
    # Prefer selected Cover Studio YouTube 16:9 thumbnail, else fallback to video.thumbnail_storage_key;
    # ALWAYS convert to compressed JPEG (< 1.5 MB) because YouTube rejects PNGs > 2 MB!
    chosen_thumb_key = video.thumbnail_storage_key
    try:
        from app.models.media import VideoCover
        sel_cov = (
            db.query(VideoCover)
            .filter(VideoCover.video_id == video.id, VideoCover.platform_format == "youtube_thumb_16x9", VideoCover.is_selected.is_(True))
            .first()
        )
        if sel_cov and sel_cov.storage_key and storage.exists(sel_cov.storage_key):
            chosen_thumb_key = sel_cov.storage_key
    except Exception:
        pass

    if chosen_thumb_key and storage.exists(chosen_thumb_key):
        try:
            from PIL import Image
            src_path = storage.get_local_path(chosen_thumb_key)
            jpg_path = src_path.with_suffix(".yt_upload.jpg")
            im = Image.open(src_path).convert("RGB")
            if im.width > 1280 or im.height > 720:
                im.thumbnail((1280, 1280), Image.LANCZOS)
            im.save(jpg_path, format="JPEG", quality=88, optimize=True)
            yt.thumbnails().set(
                videoId=yt_video_id,
                media_body=MediaFileUpload(str(jpg_path), mimetype="image/jpeg"),
            ).execute()
            thumb_uploaded = True
            logger.info("YouTube thumbnail uploaded cleanly for %s (%d bytes JPEG)", yt_video_id, jpg_path.stat().st_size)
        except Exception as exc:
            logger.warning("YouTube thumbnail upload skipped for %s: %s", yt_video_id, exc)

    # Best-effort upload of clean SRT captions to prevent YouTube auto-guessing wrong language (e.g. Hindi)!
    if video.subtitle_storage_key and storage.exists(video.subtitle_storage_key):
        try:
            srt_path = storage.get_local_path(video.subtitle_storage_key)
            yt.captions().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": yt_video_id,
                        "language": audio_lang,
                        "name": "Axisora Forge Subtitles",
                        "isDraft": False,
                    }
                },
                media_body=MediaFileUpload(str(srt_path), mimetype="application/x-subrip"),
            ).execute()
            logger.info("YouTube SRT captions uploaded for %s (%s)", yt_video_id, audio_lang)
        except Exception as exc:
            logger.warning("YouTube caption upload skipped for %s (check youtube.force-ssl scope): %s", yt_video_id, exc)

    # Best-effort auto-add uploaded video into its dedicated Series YouTube Playlist so the channel stays organized!
    playlist_id = None
    if ser_name:
        try:
            playlist_title = f"{ser_name} — Axisora Forge"
            existing_pls = yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])
            match = next((pl for pl in existing_pls if (pl.get("snippet", {}).get("title") or "").strip().lower() == playlist_title.lower()), None)
            if match:
                playlist_id = match["id"]
            else:
                created_pl = yt.playlists().insert(
                    part="snippet,status",
                    body={
                        "snippet": {
                            "title": playlist_title,
                            "description": f"Complete step-by-step {ser_name} series by Axisora Forge — Learn. Build. Laugh. Grow.",
                        },
                        "status": {"privacyStatus": "public"},
                    },
                ).execute()
                playlist_id = created_pl.get("id")
            if playlist_id:
                yt.playlistItems().insert(
                    part="snippet",
                    body={
                        "snippet": {
                            "playlistId": playlist_id,
                            "resourceId": {"kind": "youtube#video", "videoId": yt_video_id},
                        }
                    },
                ).execute()
                logger.info("Added YouTube video %s to playlist '%s' (%s)", yt_video_id, playlist_title, playlist_id)
        except Exception as exc:
            logger.warning("YouTube playlist sync skipped for %s (reconnect with youtube.force-ssl scope): %s", yt_video_id, exc)

    return {
        "external_video_id": yt_video_id,
        "external_url": f"https://youtube.com/watch?v={yt_video_id}",
        "thumbnail_uploaded": thumb_uploaded,
        "playlist_id": playlist_id,
        "raw": response,
    }


def _publish_instagram_real(db: Session, job: PublishingJob, video: Video, acct: PlatformAccount) -> dict:
    """Publish a Reel via official Instagram Graph API.
    Requires a publicly reachable HTTPS video URL (e.g. S3 presigned URL or reverse-proxied media endpoint).
    """
    token = decrypt_secret(acct.access_token_enc)
    if not token:
        raise RuntimeError("Instagram access token missing or corrupted; re-authorize account.")
    if acct.token_expires_at and acct.token_expires_at <= datetime.now(timezone.utc):
        acct.status = "expired"
        db.commit()
        raise RuntimeError("Instagram access token has expired; administrator must re-authorize.")

    storage = get_storage()
    video_url = storage.public_url(video.video_storage_key)
    if video_url.startswith("/"):
        if settings.API_PUBLIC_URL.startswith("https://"):
            video_url = f"{settings.API_PUBLIC_URL.rstrip('/')}{video_url}"
        else:
            raise RuntimeError(
                "Instagram Graph API requires a publicly reachable HTTPS video_url. "
                "Configure S3_BUCKET (with presigned URLs) or an HTTPS API_PUBLIC_URL before publishing Reels."
            )

    ver = get_credential(db, "INSTAGRAM_GRAPH_VERSION", settings.INSTAGRAM_GRAPH_VERSION)
    caption = job.description
    if job.hashtags:
        caption = f"{caption}\n\n{' '.join(job.hashtags)}"

    with httpx.Client(timeout=30.0) as client:
        # Step 1: Create Reel container
        c_resp = client.post(
            f"https://graph.facebook.com/{ver}/{acct.external_account_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption[:2200],
                "share_to_feed": "true",
                "access_token": token,
            },
        )
        c_resp.raise_for_status()
        container_id = c_resp.json()["id"]
        job.container_id = container_id
        db.commit()

        # Step 2: Poll processing status
        for _ in range(18):
            st_resp = client.get(
                f"https://graph.facebook.com/{ver}/{container_id}",
                params={"fields": "status_code,status", "access_token": token},
            )
            st_resp.raise_for_status()
            sc = st_resp.json().get("status_code")
            if sc == "FINISHED":
                break
            if sc == "ERROR":
                raise RuntimeError(f"Instagram container processing failed: {st_resp.json()}")
            time.sleep(5)
        else:
            raise RuntimeError("Instagram container processing timed out.")

        # Step 3: Publish Reel
        p_resp = client.post(
            f"https://graph.facebook.com/{ver}/{acct.external_account_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
        )
        p_resp.raise_for_status()
        media_id = p_resp.json()["id"]

        # Retrieve permalink if available
        link = ""
        try:
            lr = client.get(f"https://graph.facebook.com/{ver}/{media_id}", params={"fields": "permalink", "access_token": token})
            if lr.status_code == 200:
                link = lr.json().get("permalink", "")
        except Exception:
            pass

    return {"external_video_id": media_id, "external_url": link, "raw": {"container_id": container_id, "media_id": media_id}}


def execute_publishing_job(db: Session, job_id: int) -> PublishingJob:
    """Execute one publishing job safely with distributed lock, idempotency, and bounded retries."""
    with distributed_lock(f"publish_job:{job_id}", ttl_seconds=600) as locked:
        job = db.query(PublishingJob).filter(PublishingJob.id == job_id).first()
        if not job:
            raise ValueError(f"Publishing job #{job_id} not found")
        if not locked:
            return job
        if job.status in ("Published", "Cancelled") or job.paused:
            return job
        if job.attempts >= job.max_attempts:
            job.status = "Failed"
            job.last_error = f"Max attempts ({job.max_attempts}) reached."
            db.commit()
            return job

        video = db.query(Video).filter(Video.id == job.video_id).first()
        if not video:
            job.status = "Failed"
            job.last_error = "Linked video missing."
            db.commit()
            return job
        try:
            _assert_video_approved(db, video)
        except ValueError as exc:
            job.status = "Awaiting Approval"
            job.last_error = str(exc)
            db.commit()
            return job

        acct = None
        if job.platform_account_id:
            acct = db.query(PlatformAccount).filter(PlatformAccount.id == job.platform_account_id).first()
        if not acct:
            acct = db.query(PlatformAccount).filter(PlatformAccount.platform == job.platform, PlatformAccount.status == "connected").first()
        if not acct or acct.status != "connected":
            job.status = "Awaiting Authorization"
            job.last_error = (
                f"No authorized {job.platform.title()} account connected. "
                f"Configure OAuth credentials and authorize your account in Publishing Studio."
            )
            db.commit()
            return job

        job.platform_account_id = acct.id
        job.status = "Publishing"
        job.attempts += 1
        db.commit()

        try:
            if job.platform == "youtube":
                res = _publish_youtube_real(db, job, video, acct)
            else:
                res = _publish_instagram_real(db, job, video, acct)

            job.external_video_id = res["external_video_id"]
            job.external_url = res["external_url"]
            job.response_meta = res["raw"]
            job.published_at = datetime.now(timezone.utc)
            job.status = "Published"
            job.last_error = ""
            video.status = "Published"
            db.commit()

            create_notification(
                db,
                f"Published to {job.platform.title()}!",
                f"'{job.title}' is live ({job.external_url or job.external_video_id}).",
                level="success",
                category="publish",
                meta={"job_id": job.id, "video_id": video.id, "platform": job.platform},
            )
        except Exception as exc:
            err = str(exc)[:500]
            job.last_error = err
            job.status = "Failed"
            db.commit()
            logger.warning("Publishing job #%s failed (attempt %d/%d): %s", job.id, job.attempts, job.max_attempts, err)
            create_notification(
                db,
                f"{job.platform.title()} Publish Failed (#{job.id})",
                f"Attempt {job.attempts}/{job.max_attempts}: {err}",
                level="error",
                category="publish",
                meta={"job_id": job.id, "video_id": video.id},
            )
        db.refresh(job)
        return job
