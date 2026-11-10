"""S3-compatible private object storage backend (MinIO, Cloudflare R2, AWS S3)."""

from __future__ import annotations

import boto3
from botocore.config import Config as BotoConfig

from app.core.config import Settings
from app.providers.storage.base import StorageBackend


class S3StorageBackend(StorageBackend):
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.s3_bucket
        boto_cfg = BotoConfig(signature_version="s3v4", s3={"addressing_style": "path"})

        self._internal = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url or None,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=boto_cfg,
        )
        public_endpoint = settings.s3_public_endpoint_url or settings.s3_endpoint_url or None
        self._signer = boto3.client(
            "s3",
            endpoint_url=public_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=boto_cfg,
        )

    def put_bytes(self, object_key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        self._internal.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=data,
            ContentType=content_type,
        )
        return object_key

    def get_bytes(self, object_key: str) -> bytes:
        resp = self._internal.get_object(Bucket=self.bucket, Key=object_key)
        return resp["Body"].read()

    def get_signed_url(self, object_key: str, expires_in: int = 900) -> str:
        return self._signer.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    def delete_object(self, object_key: str) -> bool:
        self._internal.delete_object(Bucket=self.bucket, Key=object_key)
        return True

    def delete_prefix(self, prefix: str) -> int:
        deleted = 0
        paginator = self._internal.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            contents = page.get("Contents") or []
            if not contents:
                continue
            keys = [{"Key": obj["Key"]} for obj in contents]
            self._internal.delete_objects(Bucket=self.bucket, Delete={"Objects": keys})
            deleted += len(keys)
        return deleted
