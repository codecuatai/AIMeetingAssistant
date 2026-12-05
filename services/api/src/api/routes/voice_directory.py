"""Endpoint Danh bạ giọng nói nội bộ: cho phép tự thêm tên & mẫu giọng người nói mà không cần tạo tài khoản riêng."""

from __future__ import annotations

from contextlib import suppress
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from core.config import settings
from dependencies import identity_service, object_storage, require_meeting_manager
from modules.identity.schemas import (
    OrgVoiceProfileResponse,
    UpdateOrgVoiceProfileRequest,
    UserResponse,
)
from modules.voice.enrollment import (
    VoiceEnrollmentError,
    enroll_voice_sample,
    extract_multipart_audio_and_fields,
)

router = APIRouter()


@router.get(
    "",
    response_model=list[OrgVoiceProfileResponse],
    summary="Liệt kê Danh bạ giọng nói của tổ chức",
)
async def list_voice_directory(
    current_user: UserResponse = Depends(require_meeting_manager),
) -> list[OrgVoiceProfileResponse]:
    """Trả danh sách toàn bộ hồ sơ người nói đã lưu trong tổ chức hiện tại (chỉ ADMIN hoặc MANAGER)."""
    return await identity_service.list_org_voice_profiles(current_user.organization_id)


@router.post(
    "",
    response_model=OrgVoiceProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Thêm người nói mới vào Danh bạ giọng nói (không cần tạo tài khoản)",
)
async def create_voice_directory_entry(
    request: Request,
    display_name: str | None = Query(default=None, alias="displayName"),
    department_id: str | None = Query(default=None, alias="departmentId"),
    note: str | None = Query(default=None),
    current_user: UserResponse = Depends(require_meeting_manager),
) -> OrgVoiceProfileResponse:
    """Nhận file ghi âm (multipart hoặc raw audio) kèm tên người nói, trích xuất WeSpeaker và lưu vào Danh bạ."""
    content_type = request.headers.get("content-type", "application/octet-stream")
    raw_body = await request.body()
    try:
        audio_payload, fields = extract_multipart_audio_and_fields(raw_body, content_type)
    except VoiceEnrollmentError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from None

    resolved_name = (display_name or fields.get("displayName") or fields.get("display_name") or "").strip()
    if not resolved_name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "DISPLAY_NAME_REQUIRED", "message": "Vui lòng nhập tên người nói."},
        )
    resolved_dept = (department_id or fields.get("departmentId") or fields.get("department_id") or "").strip() or None
    resolved_note = (note or fields.get("note") or "").strip() or None

    try:
        enrolled = await enroll_voice_sample(
            audio_payload,
            embed_url=settings.realtime_speaker_embed_url,
            timeout_seconds=max(10.0, settings.realtime_speaker_embed_timeout_seconds),
        )
    except VoiceEnrollmentError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from None

    profile_id = str(uuid4())
    object_key = f"voice-directory/{current_user.organization_id}/{profile_id}.wav"
    object_storage.put(object_key, enrolled.normalized_wav, content_type="audio/wav")

    try:
        return await identity_service.create_org_voice_profile(
            current_user.organization_id,
            profile_id=profile_id,
            display_name=resolved_name,
            department_id=resolved_dept,
            note=resolved_note,
            created_by=current_user.id,
            sample_object_key=object_key,
            embedding=enrolled.embedding,
            embedding_model=enrolled.embedding_model,
            duration_seconds=enrolled.duration_seconds,
            rms=enrolled.rms,
        )
    except Exception:
        with suppress(Exception):
            object_storage.delete(object_key)
        raise


@router.get(
    "/{profile_id}/sample",
    summary="Nghe lại mẫu giọng nói của hồ sơ trong Danh bạ",
)
async def stream_voice_directory_sample(
    profile_id: str,
    current_user: UserResponse = Depends(require_meeting_manager),
) -> Response:
    """Phát lại file WAV mẫu giọng nói thuộc cùng tổ chức (chỉ ADMIN hoặc MANAGER)."""
    object_key = await identity_service.get_org_voice_sample_key(current_user.organization_id, profile_id)
    try:
        audio_bytes = object_storage.get(object_key)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "VOICE_SAMPLE_NOT_FOUND", "message": "Không tìm thấy tệp âm thanh mẫu trên kho lưu trữ."},
        ) from None
    return Response(
        content=audio_bytes,
        media_type="audio/wav",
        headers={
            "Content-Disposition": 'inline; filename="voice-sample.wav"',
            "Cache-Control": "private, no-store, max-age=0",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch(
    "/{profile_id}",
    response_model=OrgVoiceProfileResponse,
    summary="Cập nhật tên, phòng ban hoặc ghi chú của hồ sơ giọng nói",
)
async def update_voice_directory_entry(
    profile_id: str,
    request: UpdateOrgVoiceProfileRequest,
    current_user: UserResponse = Depends(require_meeting_manager),
) -> OrgVoiceProfileResponse:
    """Cập nhật thông tin hiển thị cho hồ sơ trong Danh bạ giọng nói."""
    return await identity_service.update_org_voice_profile(
        current_user.organization_id,
        profile_id,
        request,
        actor=current_user,
    )


@router.delete(
    "/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa hồ sơ giọng nói khỏi Danh bạ",
)
async def delete_voice_directory_entry(
    profile_id: str,
    current_user: UserResponse = Depends(require_meeting_manager),
) -> None:
    """Xóa hồ sơ trong DB và dọn file âm thanh mẫu trên object storage."""
    object_key = await identity_service.delete_org_voice_profile(
        current_user.organization_id,
        profile_id,
        actor=current_user,
    )
    if object_key:
        with suppress(Exception):
            object_storage.delete(object_key)
