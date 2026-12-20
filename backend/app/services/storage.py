"""Cloudflare R2 document storage."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.config import get_settings

logger = logging.getLogger(__name__)


class StorageService:
    """Private document storage via S3-compatible Cloudflare R2."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._client = None

    @property
    def client(self):
        if self._client is None:
            if not self.settings.r2_endpoint_url:
                return None
            self._client = boto3.client(
                "s3",
                endpoint_url=self.settings.r2_endpoint_url,
                aws_access_key_id=self.settings.cloudflare_r2_access_key_id,
                aws_secret_access_key=self.settings.cloudflare_r2_secret_access_key,
                config=Config(signature_version="s3v4"),
                region_name="auto",
            )
        return self._client

    def _local_path(self, key: str) -> Path:
        base = Path("/tmp/careeros_storage")
        path = base / key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def upload(
        self,
        *,
        data: bytes,
        user_id: str,
        category: str,
        filename: str,
        content_type: str = "application/octet-stream",
    ) -> tuple[str, str, int]:
        """Upload bytes. Returns (storage_key, checksum, size)."""
        ext = Path(filename).suffix.lower()
        key = f"{user_id}/{category}/{uuid4().hex}{ext}"
        checksum = hashlib.sha256(data).hexdigest()
        size = len(data)

        client = self.client
        if client is None:
            # Local fallback for development without R2
            path = self._local_path(key)
            path.write_bytes(data)
            logger.warning("R2 not configured — stored locally at %s", path)
            return key, checksum, size

        client.put_object(
            Bucket=self.settings.cloudflare_r2_bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
            Metadata={"checksum": checksum, "uploaded_at": datetime.now(timezone.utc).isoformat()},
        )
        return key, checksum, size

    def download(self, key: str) -> bytes:
        client = self.client
        if client is None:
            path = self._local_path(key)
            if not path.exists():
                raise FileNotFoundError(f"Local file not found: {key}")
            return path.read_bytes()
        try:
            obj = client.get_object(Bucket=self.settings.cloudflare_r2_bucket, Key=key)
            return obj["Body"].read()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("NoSuchKey", "404", "NotFound"):
                raise FileNotFoundError(f"R2 object not found: {key}") from exc
            logger.error("R2 download failed for %s (%s): %s", key, code, exc)
            raise

    def generate_signed_url(self, key: str, expires_in: int = 3600) -> str:
        client = self.client
        if client is None:
            return f"/api/v1/documents/local/{key}"
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.settings.cloudflare_r2_bucket, "Key": key},
            ExpiresIn=expires_in,
        )

    def delete(self, key: str) -> None:
        client = self.client
        if client is None:
            path = self._local_path(key)
            if path.exists():
                path.unlink()
            return
        try:
            client.delete_object(Bucket=self.settings.cloudflare_r2_bucket, Key=key)
        except ClientError:
            logger.exception("Failed to delete R2 object %s", key)


storage_service = StorageService()
