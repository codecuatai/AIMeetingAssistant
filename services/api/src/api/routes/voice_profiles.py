"""Các endpoint quản lý hồ sơ giọng nói nhân viên (voice enrollment & directory)."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import Response

from dependencies import voice_profile_service
from modules.voice_profiles.audio import InvalidVoiceSampleError
from modules.voice_profiles.models import VoiceProfileRecord, VoiceSampleRecord
from modules.voice_profiles.schemas import (
    VoiceProfileDetailResponse,
    VoiceProfileListResponse,
    VoiceProfileResponse,
    VoiceProfileUpdateRequest,
    VoiceSampleResponse,
)
from modules.voice_profiles.service import VoiceEmbedderUnavailable, VoiceProfileNotFound

router = APIRouter()


def _to_sample_response(sample: VoiceSampleRecord) -> VoiceSampleResponse:
    return VoiceSampleResponse(
        sample_id=sample.sample_id,
        voice_profile_id=sample.voice_profile_id,
        content_type=sample.content_type,
        byte_size=sample.byte_size,
        duration_seconds=sample.duration_seconds,
        rms=sample.rms,
        source_meeting_id=sample.source_meeting_id,
        source_speaker_label=sample.source_speaker_label,
        audio_url=f"/api/v1/voice-profiles/{sample.voice_profile_id}/samples/{sample.sample_id}/audio",
        created_at=sample.created_at,
    )


def to_profile_response(record: VoiceProfileRecord) -> VoiceProfileResponse:
    return VoiceProfileResponse(
        profile_id=record.profile_id,
        display_name=record.display_name,
        department=record.department,
        user_id=record.user_id,
        status=record.status,
        embedding_model=record.embedding_model,
        embedding_dim=record.embedding_dim,
        sample_count=record.sample_count,
        total_duration_seconds=record.total_duration_seconds,
        created_at=record.created_at,
        updated_at=record.updated_at,
        reviewed_at=record.reviewed_at,
    )


def to_profile_detail_response(record: VoiceProfileRecord) -> VoiceProfileDetailResponse:
    return VoiceProfileDetailResponse(
        profile_id=record.profile_id,
        display_name=record.display_name,
        department=record.department,
        user_id=record.user_id,
        status=record.status,
        embedding_model=record.embedding_model,
        embedding_dim=record.embedding_dim,
        sample_count=record.sample_count,
        total_duration_seconds=record.total_duration_seconds,
        created_at=record.created_at,
        updated_at=record.updated_at,
        reviewed_at=record.reviewed_at,
        samples=[_to_sample_response(sample) for sample in record.samples],
    )


@router.post(
    "/enroll",
    response_model=VoiceProfileDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
async def enroll_voice_profile(
    request: Request,
    suggested_name: str | None = Query(default=None, alias="suggestedName", max_length=160),
    department: str | None = Query(default=None, max_length=160),
    user_id: str | None = Query(default=None, alias="userId", max_length=100),
    activate_immediately: bool = Query(default=False, alias="activateImmediately"),
) -> VoiceProfileDetailResponse:
    """Nhân viên gửi đoạn thu âm giọng nói mẫu để tạo hồ sơ chờ quản lý duyệt/gán tên."""
    payload = await request.body()
    if not payload:
        raise HTTPException(status_code=422, detail="Vui lòng gửi tệp âm thanh hoặc bản thu giọng.")
    try:
        record = await voice_profile_service.enroll_audio(
            payload,
            suggested_name=suggested_name,
            department=department,
            user_id=user_id,
            activate_immediately=activate_immediately,
        )
    except InvalidVoiceSampleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except VoiceEmbedderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    return to_profile_detail_response(record)


@router.get("", response_model=VoiceProfileListResponse)
async def list_voice_profiles(
    profile_status: Literal["PENDING_REVIEW", "ACTIVE", "ARCHIVED"] | None = Query(
        default=None, alias="status"
    ),
    search: str | None = Query(default=None, max_length=160),
) -> VoiceProfileListResponse:
    """Liệt kê danh bạ hồ sơ giọng nói theo trạng thái và từ khóa."""
    records = await voice_profile_service.list_profiles(status=profile_status, search=search)
    return VoiceProfileListResponse(items=[to_profile_response(record) for record in records])


@router.get("/{profile_id}", response_model=VoiceProfileDetailResponse)
async def get_voice_profile(profile_id: str) -> VoiceProfileDetailResponse:
    """Xem chi tiết một hồ sơ giọng nói kèm danh sách các đoạn mẫu."""
    try:
        record = await voice_profile_service.get_profile(profile_id)
    except (VoiceProfileNotFound, ValueError):
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giọng nói.") from None
    return to_profile_detail_response(record)


@router.get("/{profile_id}/samples/{sample_id}/audio")
async def stream_voice_sample_audio(profile_id: str, sample_id: str) -> Response:
    """Phát trực tiếp file WAV mẫu để quản lý nghe kiểm tra trước khi gán tên."""
    try:
        data, content_type = await voice_profile_service.get_sample_audio(profile_id, sample_id)
    except (VoiceProfileNotFound, ValueError, KeyError):
        raise HTTPException(status_code=404, detail="Không tìm thấy đoạn âm thanh mẫu.") from None
    return Response(
        content=data,
        media_type=content_type,
        headers={
            "Content-Length": str(len(data)),
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
        },
    )


@router.patch("/{profile_id}", response_model=VoiceProfileDetailResponse)
async def update_voice_profile(
    profile_id: str, request: VoiceProfileUpdateRequest
) -> VoiceProfileDetailResponse:
    """Quản lý gán tên nhân viên, phòng ban và duyệt kích hoạt hồ sơ giọng nói."""
    try:
        record = await voice_profile_service.update_profile(
            profile_id,
            display_name=request.display_name,
            department=request.department,
            user_id=request.user_id,
            status=request.status,
        )
    except InvalidVoiceSampleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (VoiceProfileNotFound, ValueError):
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giọng nói.") from None
    return to_profile_detail_response(record)


@router.post("/{profile_id}/samples", response_model=VoiceProfileDetailResponse, status_code=status.HTTP_201_CREATED)
async def add_voice_profile_sample(profile_id: str, request: Request) -> VoiceProfileDetailResponse:
    """Bổ sung thêm mẫu thu âm mới vào hồ sơ sẵn có và cập nhật vector trung tâm."""
    payload = await request.body()
    if not payload:
        raise HTTPException(status_code=422, detail="Vui lòng gửi dữ liệu âm thanh mẫu.")
    try:
        record = await voice_profile_service.add_sample_audio(profile_id, payload)
    except InvalidVoiceSampleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (VoiceProfileNotFound, ValueError):
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giọng nói.") from None
    except VoiceEmbedderUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    return to_profile_detail_response(record)


@router.delete("/{profile_id}/samples/{sample_id}", response_model=VoiceProfileDetailResponse)
async def delete_voice_profile_sample(profile_id: str, sample_id: str) -> VoiceProfileDetailResponse:
    """Xóa một đoạn mẫu bị nhiễu khỏi hồ sơ và tính lại centroid."""
    try:
        record = await voice_profile_service.delete_sample(profile_id, sample_id)
    except InvalidVoiceSampleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except (VoiceProfileNotFound, ValueError):
        raise HTTPException(status_code=404, detail="Không tìm thấy mẫu giọng nói.") from None
    return to_profile_detail_response(record)


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_voice_profile(profile_id: str) -> None:
    """Xóa vĩnh viễn hồ sơ giọng nói và tệp âm thanh lưu trữ."""
    try:
        await voice_profile_service.delete_profile(profile_id)
    except (VoiceProfileNotFound, ValueError):
        raise HTTPException(status_code=404, detail="Không tìm thấy hồ sơ giọng nói.") from None
