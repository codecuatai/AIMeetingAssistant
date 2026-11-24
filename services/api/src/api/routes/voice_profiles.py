"""Endpoint đăng ký, xem trạng thái và xóa hồ sơ giọng nói (Voice Enrollment) của nhân viên."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from core.config import settings
from dependencies import get_current_user, identity_service, object_storage
from modules.identity.schemas import UserResponse, VoiceProfileResponse
from modules.voice.enrollment import (
    VoiceEnrollmentError,
    enroll_voice_sample,
    extract_audio_payload,
)

router = APIRouter()


@router.get(
    "/me/voice-profile",
    response_model=VoiceProfileResponse,
    summary="Xem trạng thái hồ sơ giọng nói của tài khoản hiện tại",
)
async def get_my_voice_profile(
    current_user: UserResponse = Depends(get_current_user),
) -> VoiceProfileResponse:
    """Trả thông tin trạng thái đã thu mẫu giọng nói hay chưa (không trả raw vector)."""
    return await identity_service.get_voice_profile(current_user)


@router.post(
    "/me/voice-profile",
    response_model=VoiceProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Tải lên hoặc cập nhật mẫu giọng nói để nhận diện người nói",
)
async def enroll_my_voice_profile(
    request: Request,
    current_user: UserResponse = Depends(get_current_user),
) -> VoiceProfileResponse:
    """Chuẩn hóa audio mẫu sang PCM16 16kHz, trích xuất vector WeSpeaker và lưu vào DB."""
    content_type = request.headers.get("content-type", "application/octet-stream")
    raw_body = await request.body()
    try:
        audio_payload = extract_audio_payload(raw_body, content_type)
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

    object_key = f"voice-samples/{current_user.organization_id}/{current_user.id}.wav"
    object_storage.put(object_key, enrolled.normalized_wav, content_type="audio/wav")

    return await identity_service.save_voice_profile(
        current_user,
        sample_object_key=object_key,
        embedding=enrolled.embedding,
        embedding_model=enrolled.embedding_model,
        duration_seconds=enrolled.duration_seconds,
        rms=enrolled.rms,
    )


@router.delete(
    "/me/voice-profile",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Xóa hồ sơ giọng nói hiện tại của tài khoản",
)
async def delete_my_voice_profile(
    current_user: UserResponse = Depends(get_current_user),
) -> None:
    """Xóa vector giọng nói trong DB và dọn file mẫu trên object storage (nếu có)."""
    object_key = await identity_service.delete_voice_profile(current_user)
    if object_key:
        object_storage.delete(object_key)
