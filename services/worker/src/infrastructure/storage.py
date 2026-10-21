"""Kết nối trạng thái, sự kiện và dữ liệu của worker; đọc, ghi và cấp quyền truy cập object storage."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class ObjectStore(Protocol):
    """Định nghĩa giao diện cho đối tượng lưu trữ store để thay thế adapter mà không đổi nghiệp vụ."""
    # Xử lý get cho đối tượng lưu trữ store.
    def get(self, object_key: str) -> bytes: ...

    # Lưu put trong kho dữ liệu của thành phần.
    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None: ...

    # Xử lý exists cho đối tượng lưu trữ store.
    def exists(self, object_key: str) -> bool: ...


@dataclass(slots=True)
class MemoryObjectStore:
    """Triển khai memory đối tượng lưu trữ store và quản lý các thao tác liên quan."""
    objects: dict[str, tuple[bytes, str]]

    def __init__(self) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.objects = {}

    def get(self, object_key: str) -> bytes:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại bộ nhớ."""
        return self.objects[object_key][0]

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        """Lưu put trong kho dữ liệu của thành phần."""
        self.objects[object_key] = (payload, content_type)

    def exists(self, object_key: str) -> bool:
        """Kiểm tra object key có tồn tại trong kho lưu trữ hay không tại bộ nhớ."""
        return object_key in self.objects


class FileObjectStore:
    """Filesystem object store for deterministic local tests."""

    def __init__(self, root: str) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, object_key: str) -> Path:
        """Tạo đường dẫn tệp an toàn từ object key trong kho local."""
        path = (self.root / object_key).resolve()
        if self.root.resolve() not in path.parents:
            raise ValueError("object key escapes the storage root")
        return path

    def get(self, object_key: str) -> bytes:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại thư mục local."""
        return self._path(object_key).read_bytes()

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        """Lưu put trong kho dữ liệu của thành phần."""
        path = self._path(object_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)

    def exists(self, object_key: str) -> bool:
        """Kiểm tra object key có tồn tại trong kho lưu trữ hay không tại thư mục local."""
        return self._path(object_key).is_file()


class S3ObjectStore:
    """Triển khai s3 đối tượng lưu trữ store và quản lý các thao tác liên quan."""
    def __init__(self, *, endpoint: str, access_key: str, secret_key: str, bucket: str, region: str) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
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
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại S3."""
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return response["Body"].read()

    def put(self, object_key: str, payload: bytes, *, content_type: str) -> None:
        """Lưu put trong kho dữ liệu của thành phần."""
        self.client.put_object(Bucket=self.bucket, Key=object_key, Body=payload, ContentType=content_type)

    def exists(self, object_key: str) -> bool:
        """Kiểm tra object key có tồn tại trong kho lưu trữ hay không tại S3."""
        try:
            self.client.head_object(Bucket=self.bucket, Key=object_key)
            return True
        except Exception:
            return False

    def initialize(self) -> None:
        """Chuẩn bị kho checkpoint trước khi chạy các giai đoạn pipeline."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except Exception:
            self.client.create_bucket(Bucket=self.bucket)


def build_object_store(settings: object) -> ObjectStore:
    """Tạo đối tượng lưu trữ store từ dữ liệu đầu vào."""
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
