from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ObjectStore(Protocol):
    def get(self, object_key: str) -> bytes: ...

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None: ...

    def exists(self, object_key: str) -> bool: ...


@dataclass(slots=True)
class MemoryObjectStore:
    objects: dict[str, tuple[bytes, str]]

    def __init__(self) -> None:
        self.objects = {}

    def get(self, object_key: str) -> bytes:
        return self.objects[object_key][0]

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        self.objects[object_key] = (payload, content_type)

    def exists(self, object_key: str) -> bool:
        return object_key in self.objects


class FileObjectStore:
    """Filesystem object store for deterministic local tests."""

    def __init__(self, root: str) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_key: str) -> Path:
        path = (self.root / object_key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("object key escapes the storage root")
        return path

    def get(self, object_key: str) -> bytes:
        return self._path(object_key).read_bytes()

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        path = self._path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    def exists(self, object_key: str) -> bool:
        return self._path(object_key).is_file()


class S3ObjectStore:
    def __init__(self, *, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str) -> None:
        import boto3

        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    def get(self, object_key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return response["Body"].read()

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        self.client.put_object(Bucket=self.bucket, Key=object_key, Body=payload, ContentType=content_type)

    def exists(self, object_key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=object_key)
            return True
        except Exception:
            return False

    def initialize(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)


def build_object_store(settings: object) -> ObjectStore:
    backend = getattr(settings, "object_storage_backend", "s3")
    if backend == "memory":
        return MemoryObjectStore()
    if backend == "filesystem":
        return FileObjectStore(getattr(settings, "workspace_dir", "/tmp/meeting-worker"))
    store = S3ObjectStore(
        endpoint=getattr(settings, "s3_endpoint"),
        access_key=getattr(settings, "s3_access_key"),
        secret_key=getattr(settings, "s3_secret_key"),
        bucket=getattr(settings, "s3_bucket"),
        region=getattr(settings, "s3_region"),
    )
    store.initialize()
    return store
