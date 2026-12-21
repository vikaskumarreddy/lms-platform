import hashlib
import logging
import mimetypes
import shutil
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import BinaryIO, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class StorageBackend(ABC):
    @abstractmethod
    def put_file(self, local_path: Path, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        """Store file and return (storage_key, size_bytes, sha256_hash)."""

    @abstractmethod
    def put_bytes(self, data: bytes, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        """Store raw bytes and return (storage_key, size_bytes, sha256_hash)."""

    @abstractmethod
    def get_local_path(self, storage_key: str) -> Path:
        """Return a readable local Path (downloading to temp if S3)."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        pass

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        pass

    @abstractmethod
    def public_url(self, storage_key: str) -> str:
        pass


class LocalStorageBackend(StorageBackend):
    def __init__(self, root_dir: str):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, storage_key: str) -> Path:
        clean = storage_key.lstrip("/").replace("\\", "/")
        if ".." in clean.split("/"):
            raise ValueError("Invalid storage key: path traversal rejected")
        resolved = (self.root / clean).resolve()
        if not str(resolved).startswith(str(self.root)):
            raise ValueError("Invalid storage key: escapes storage root")
        return resolved

    def put_file(self, local_path: Path, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        dest = self._resolve(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if local_path.resolve() != dest:
            shutil.copy2(local_path, dest)
        return storage_key.lstrip("/"), dest.stat().st_size, sha256_file(dest)

    def put_bytes(self, data: bytes, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        dest = self._resolve(storage_key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return storage_key.lstrip("/"), len(data), hashlib.sha256(data).hexdigest()

    def get_local_path(self, storage_key: str) -> Path:
        return self._resolve(storage_key)

    def exists(self, storage_key: str) -> bool:
        return self._resolve(storage_key).is_file()

    def delete(self, storage_key: str) -> None:
        p = self._resolve(storage_key)
        if p.is_file():
            p.unlink()

    def public_url(self, storage_key: str) -> str:
        return f"/api/media/stream/{storage_key.lstrip('/')}"


class S3StorageBackend(StorageBackend):
    def __init__(self):
        import boto3

        kwargs = {
            "region_name": settings.S3_REGION or "ap-south-1",
            "aws_access_key_id": settings.S3_ACCESS_KEY_ID,
            "aws_secret_access_key": settings.S3_SECRET_ACCESS_KEY,
        }
        if settings.S3_ENDPOINT_URL:
            kwargs["endpoint_url"] = settings.S3_ENDPOINT_URL
        self.client = boto3.client("s3", **kwargs)
        self.bucket = settings.S3_BUCKET
        self.cache_dir = Path(settings.TEMP_STORAGE_PATH) / "s3_cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def put_file(self, local_path: Path, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        clean = storage_key.lstrip("/")
        ctype = content_type or mimetypes.guess_type(local_path.name)[0] or "application/octet-stream"
        self.client.upload_file(str(local_path), self.bucket, clean, ExtraArgs={"ContentType": ctype})
        return clean, local_path.stat().st_size, sha256_file(local_path)

    def put_bytes(self, data: bytes, storage_key: str, content_type: Optional[str] = None) -> tuple[str, int, str]:
        clean = storage_key.lstrip("/")
        ctype = content_type or "application/octet-stream"
        self.client.put_object(Bucket=self.bucket, Key=clean, Body=data, ContentType=ctype)
        return clean, len(data), hashlib.sha256(data).hexdigest()

    def get_local_path(self, storage_key: str) -> Path:
        clean = storage_key.lstrip("/")
        local = self.cache_dir / clean
        local.parent.mkdir(parents=True, exist_ok=True)
        if not local.exists():
            self.client.download_file(self.bucket, clean, str(local))
        return local

    def exists(self, storage_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=storage_key.lstrip("/"))
            return True
        except Exception:
            return False

    def delete(self, storage_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=storage_key.lstrip("/"))

    def public_url(self, storage_key: str) -> str:
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": storage_key.lstrip("/")},
            ExpiresIn=3600,
        )


def get_storage() -> StorageBackend:
    if settings.STORAGE_BACKEND.lower() == "s3" and settings.S3_BUCKET:
        return S3StorageBackend()
    return LocalStorageBackend(settings.LOCAL_STORAGE_PATH)


def get_temp_dir(subdir: str = "") -> Path:
    base = Path(settings.TEMP_STORAGE_PATH)
    target = base / subdir if subdir else base
    target.mkdir(parents=True, exist_ok=True)
    return target


def cleanup_temp_files(retention_days: Optional[int] = None) -> int:
    days = retention_days if retention_days is not None else settings.MEDIA_RETENTION_DAYS_TEMP
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    base = Path(settings.TEMP_STORAGE_PATH)
    removed = 0
    if not base.exists():
        return 0
    for item in base.rglob("*"):
        if item.is_file():
            mtime = datetime.fromtimestamp(item.stat().st_mtime, tz=timezone.utc)
            if mtime < cutoff:
                try:
                    item.unlink()
                    removed += 1
                except Exception as exc:
                    logger.warning("Failed to delete temp file %s: %s", item, exc)
    return removed
