"""Lưu trữ tệp và URL truy cập tệp; đọc, ghi và cấp quyền truy cập object storage."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Protocol

import boto3
from botocore.exceptions import ClientError


class ObjectStorage(Protocol):
    """Định nghĩa giao diện cho đối tượng lưu trữ kho lưu trữ để thay thế adapter mà không đổi nghiệp vụ."""
    # Lưu put trong kho dữ liệu của thành phần.
    def put(self, object_key: str, data: bytes, *, content_type: str) -> None: ...

    # Xử lý get cho đối tượng lưu trữ kho lưu trữ.
    def get(self, object_key: str) -> bytes: ...

    # Xử lý delete cho đối tượng lưu trữ kho lưu trữ.
    def delete(self, object_key: str) -> None: ...

    # Xử lý presign cho đối tượng lưu trữ kho lưu trữ.
    def presign(self, object_key: str, *, expires_in: int) -> str: ...

    # Xử lý presign put cho đối tượng lưu trữ kho lưu trữ.
    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str: ...


@dataclass(slots=True)
class MemoryObjectStorage:
    """Định nghĩa memory đối tượng lưu trữ kho lưu trữ cho thành phần này."""
    objects: dict[str, tuple[bytes, str]]

    def __init__(self) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.objects = {}

    def put(self, object_key: str, data: bytes, *, content_type: str) -> None:
        """Lưu put trong kho dữ liệu của thành phần."""
        self.objects[object_key] = (data, content_type)

    def get(self, object_key: str) -> bytes:
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại bộ nhớ."""
        return self.objects[object_key][0]

    def delete(self, object_key: str) -> None:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository tại bộ nhớ."""
        self.objects.pop(object_key, None)

    def presign(self, object_key: str, *, expires_in: int) -> str:
        """Tạo URL tải xuống có chữ ký và thời hạn sử dụng."""
        return f"memory://{object_key}?expires={expires_in}"

    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str:
        """Tạo URL tải lên có chữ ký cho kiểu nội dung đã khai báo."""
        return f"memory-put://{object_key}?contentType={content_type}&expires={expires_in}"

    def initialize(self) -> None:
        """Chuẩn bị kho checkpoint trước khi chạy các giai đoạn pipeline."""
        return None


class S3ObjectStorage:
    """Định nghĩa s3 đối tượng lưu trữ kho lưu trữ cho thành phần này."""
    def __init__(self, *, endpoint: str, public_endpoint: str | None, access_key: str, secret_key: str, bucket: str, region: str) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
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
        """Lưu put trong kho dữ liệu của thành phần."""
        self.client.put_object(Bucket=self.bucket, Key=object_key, Body=data, ContentType=content_type)

    def initialize(self) -> None:
        """Chuẩn bị kho checkpoint trước khi chạy các giai đoạn pipeline."""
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
        """Đọc bản ghi theo định danh và trả None nếu không tìm thấy tại S3."""
        response = self.client.get_object(Bucket=self.bucket, Key=object_key)
        return response["Body"].read()

    def delete(self, object_key: str) -> None:
        """Xóa bản ghi và dữ liệu phụ thuộc theo chính sách của repository tại S3."""
        self.client.delete_object(Bucket=self.bucket, Key=object_key)

    def presign(self, object_key: str, *, expires_in: int) -> str:
        """Tạo URL tải xuống có chữ ký và thời hạn sử dụng."""
        return self.presign_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": object_key},
            ExpiresIn=expires_in,
        )

    def presign_put(self, object_key: str, *, content_type: str, expires_in: int) -> str:
        """Tạo URL tải lên có chữ ký cho kiểu nội dung đã khai báo."""
        return self.presign_client.generate_presigned_url(
            "put_object",
            Params={"Bucket": self.bucket, "Key": object_key, "ContentType": content_type},
            ExpiresIn=expires_in,
        )


def build_object_storage(settings: object) -> ObjectStorage:
    """Tạo đối tượng lưu trữ kho lưu trữ từ dữ liệu đầu vào."""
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
