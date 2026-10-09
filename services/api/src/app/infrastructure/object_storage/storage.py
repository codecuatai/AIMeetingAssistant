from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Protocol

import boto3
from botocore.exceptions import ClientError


class ObjectStorage(Protocol):
    def put(self, object_key: str, data: bytes, *, content_type: str) -> None: ...

    def get(self, object_key: str) -> bytes: ...

    def delete(self, object_key: str) -> None: ...

    def presign(self, object_key: str, *, expires_in: int) -> str: ...

    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str: ...


@dataclass(slots=True)
class MemoryObjectStorage:
    objects: dict[str, tuple[bytes, str]]

    def __init__(self) -> None:
        self.objects = {}

    def put(self, object_key: str, data: bytes, *, content_type: str) -> None:
        self.objects[object_key] = (data, content_type)

    def get(self, object_key: str) -> bytes:
        return self.objects[object_key][0]

    def delete(self, object_key: str) -> None:
        self.objects.pop(object_key, None)

    def presign(self, object_key: str, *, expires_in: int) -> str:
        return f"memory://{object_key}?expires={expires_in}"

    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str:
        return f"memory-put://{object_key}?contentType={content_type}&expires={expires_in}"

    def initialize(self) -> None:
        return None


class S3ObjectStorage:
    def __init__(self, *, endpoint: str, public_endpoint: str | None, access_key: str, secret_key: str, bucket: str, region: str) -> None:
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )
        self.presign_client = boto3.client(
            "s3",
            endpoint_url=public_endpoint or endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    def put(self, object_key: str, data: bytes, *, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=object_key, Body=data, ContentType=content_type)

    def initialize(self) -> None:
        for attempt in range(10):
            try:
                self.client.head_bucket(Bucket=self.bucket)
                return
            except ClientError:
                self.client.create_bucket(Bucket=self.bucket)
                return
            except Exception:
                if attempt == 9:
                    raise
                time.sleep(1)

    def get(self, object_key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return response["Body"].read()

    def delete(self, object_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=object_key)

    def presign(self, object_key: str, *, expires_in: int) -> str:
        return self.presign_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str:
        return self.presign_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": object_key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )


def build_object_storage(settings: object) -> ObjectStorage:
    if getattr(settings, "object_storage_backend") == "s3":
        return S3ObjectStorage(
            endpoint=getattr(settings, "s3_endpoint"),
            public_endpoint=getattr(settings, "s3_public_endpoint"),
            access_key=getattr(settings, "s3_access_key"),
            secret_key=getattr(settings, "s3_secret_key"),
            bucket=getattr(settings, "s3_bucket"),
            region=getattr(settings, "s3_region"),
        )
    return MemoryObjectStorage()
