"""Các endpoint HTTP của API; định nghĩa API cho vòng đời cuộc họp, transcript, tài sản và hỏi đáp."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import UTC, datetime, timedelta
import asyncio
from urllib.parse import unquote
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect, status
from fastapi.responses import Response, StreamingResponse
from starlette.concurrency import run_in_threadpool
from ai_runtime import diarization_capabilities
from ai_runtime.meeting_export import render_meeting_markdown

from core.config import settings
from dependencies import get_active_user, get_active_user_sse, identity_service, meeting_service, object_storage, project_service, rag_service
from infrastructure.events.hub import event_hub
from modules.identity.schemas import OrgVoiceProfileResponse, UserResponse, UserRole
from modules.media.policy import UploadPolicy, InvalidUpload, validate_media_signature, validate_upload_filename, validate_upload_size
from modules.meetings.lifecycle import InvalidMeetingTransition, MeetingStatus, transition
from modules.meetings.schemas import (
    ActionUpdateRequest,
    ActionCreateRequest,
    AssetResponse,
    AssignSpeakerRequest,
    ChatRequest,
    ChatResponse,
    CitationResponse,
    CreateMeetingRequest,
    DecisionCreateRequest,
    DiarizationRetryRequest,
    EnrollMeetingSpeakerRequest,
    MeetingVisibility,
    SpeakerIdentityResponse,
    SpeakerMergeRequest,
    SpeakerMergeResponse,
    SpeakerUtteranceCorrectionRequest,
    SpeakerUtteranceCorrectionResponse,
    ExportRequest,
    ExportResponse,
    MeetingListResponse,
    MeetingResponse,
    ProcessMeetingRequest,
    ProcessMeetingResponse,
    PipelineDispatchResponse,
    PipelineStageResponse,
    ReviewRequest,
    TranscriptResponse,
    UpdateMeetingRequest,
    UtteranceInput,
    UploadCompleteRequest,
    UploadSessionRequest,
    UploadSessionResponse,
)
from modules.meetings.service import MeetingAccessDenied, MeetingNotFound
from modules.intelligence.chat import ChatLlmError, answer_from_evidence
from modules.realtime.asr import RealtimeAsrError, realtime_asr

router = APIRouter()


def to_response(record) -> MeetingResponse:
    """Chuyển bản ghi cuộc họp nội bộ sang schema phản hồi công khai."""
    return MeetingResponse(
        meeting_id=record.meeting_id,
        title=record.title,
        anchor_datetime=record.anchor_datetime,
        operational_mode=record.operational_mode,
        status=record.status,
        pipeline_revision=record.pipeline_revision,
        organization_id=record.organization_id,
        project_id=record.project_id,
        department_id=record.department_id,
        visibility=MeetingVisibility(record.visibility),
        created_by=record.created_by,
    )


def to_asset_response(asset: dict[str, object]) -> AssetResponse:
    """Chuyển metadata tài sản lưu trữ sang schema phản hồi API."""
    return AssetResponse(**asset)


async def _record(meeting_id: str, actor: UserResponse):
    """Tải cuộc họp và xác thực quyền truy cập theo doanh nghiệp/dự án/phòng ban."""
    roles = await project_service.get_user_project_roles(actor)
    try:
        return await meeting_service.get_for_actor(
            meeting_id, actor, allowed_project_ids=set(roles.keys())
        )
    except (MeetingNotFound, ValueError):
        raise HTTPException(status_code=404, detail="meeting not found") from None
    except MeetingAccessDenied as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": exc.code, "message": exc.message},
        ) from None


@router.post("", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
async def create_meeting(
    request: CreateMeetingRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Tạo cuộc họp từ dữ liệu đầu vào thuộc doanh nghiệp/dự án của người dùng."""
    if current_user.role == UserRole.REVIEWER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MEETING_WRITE_FORBIDDEN",
                "message": "Vai trò Người xem không có quyền tạo cuộc họp mới.",
            },
        )
    if request.project_id:
        await project_service.require_project_access(
            current_user, request.project_id, require_write=True
        )
    depts = await identity_service.list_departments(current_user.organization_id)
    try:
        record = await meeting_service.create(
            request,
            actor=current_user,
            valid_department_ids={dept.id for dept in depts},
        )
    except ValueError as exc:
        code = str(exc)
        if code == "DEPARTMENT_NOT_FOUND":
            raise HTTPException(
                status_code=422,
                detail={"code": code, "message": "Phòng ban không thuộc doanh nghiệp này."},
            ) from None
        if code == "DEPARTMENT_REQUIRED":
            raise HTTPException(
                status_code=422,
                detail={"code": code, "message": "Cần chọn phòng ban cho cuộc họp phạm vi DEPARTMENT."},
            ) from None
        raise
    await event_hub.publish(record.meeting_id, "meeting.created", {"title": record.title})
    return to_response(record)


@router.get("", response_model=MeetingListResponse)
async def list_meetings(
    limit: int = 50,
    offset: int = 0,
    project_id: str | None = None,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingListResponse:
    """Kiểm tra tham số phân trang rồi trả danh sách cuộc họp trong phạm vi quyền xem."""
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(status_code=422, detail="limit must be 1..100 and offset must be non-negative")
    if project_id:
        await project_service.require_project_access(current_user, project_id)
    roles = await project_service.get_user_project_roles(current_user)
    records = await meeting_service.list(
        limit=limit,
        offset=offset,
        actor=current_user,
        project_id=project_id,
        allowed_project_ids=set(roles.keys()),
    )
    return MeetingListResponse(items=[to_response(record) for record in records], limit=limit, offset=offset)


@router.get("/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Trả về cuộc họp từ nguồn dữ liệu hiện hành."""
    return to_response(await _record(meeting_id, current_user))


@router.patch("/{meeting_id}", response_model=MeetingResponse)
async def update_meeting(
    meeting_id: str,
    request: UpdateMeetingRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Cập nhật tiêu đề hoặc gắn/chuyển cuộc họp vào một Dự án."""
    record = await _record(meeting_id, current_user)
    if record.project_id:
        await project_service.require_project_access(
            current_user, record.project_id, require_write=True
        )
    fields = request.model_fields_set
    if "project_id" in fields and request.project_id:
        await project_service.require_project_access(
            current_user, request.project_id, require_write=True
        )
    updated = await meeting_service.update_metadata(
        meeting_id,
        title=request.title.strip() if request.title is not None else None,
        project_id_provided="project_id" in fields,
        project_id=request.project_id or None,
    )
    return to_response(updated)


@router.get("/{meeting_id}/pipeline/stages", response_model=list[PipelineStageResponse])
async def list_pipeline_stages(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> list[PipelineStageResponse]:
    """Trả tiến trình từng giai đoạn pipeline của cuộc họp."""
    await _record(meeting_id, current_user)
    return [PipelineStageResponse(**row) for row in await meeting_service.stage_runs(meeting_id)]


@router.delete("/{meeting_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_meeting(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> None:
    """Xóa tài sản lưu trữ và dữ liệu cuộc họp (chỉ người tạo, Manager dự án hoặc Quản trị viên)."""
    record = await _record(meeting_id, current_user)
    is_org_admin = current_user.role in {UserRole.OWNER, UserRole.ADMIN}
    is_creator = record.created_by == current_user.id
    if record.project_id:
        _, project_role = await project_service.require_project_access(
            current_user, record.project_id, require_write=True
        )
        if not (is_org_admin or is_creator or project_role.value == "MANAGER"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "MEETING_DELETE_FORBIDDEN",
                    "message": "Chỉ người tạo cuộc họp, Manager dự án hoặc Quản trị viên mới được xóa cuộc họp này.",
                },
            )
    elif not (is_org_admin or is_creator):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "MEETING_DELETE_FORBIDDEN",
                "message": "Chỉ người tạo cuộc họp hoặc Quản trị viên mới được xóa cuộc họp này.",
            },
        )
    assets = await meeting_service.assets(meeting_id)
    for asset in assets:
        object_storage.delete(str(asset["objectKey"]))
    await meeting_service.delete(meeting_id)
    await event_hub.publish(meeting_id, "meeting.deleted", {"assetCount": len(assets)})


@router.post("/{meeting_id}/recording/start", response_model=MeetingResponse)
async def start_recording(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Chuyển cuộc họp sang trạng thái ghi âm và công bố thay đổi."""
    record = await _record(meeting_id, current_user)
    try:
        record.status = transition(record.status, MeetingStatus.RECORDING)
    except InvalidMeetingTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await meeting_service.save(record)
    await event_hub.publish(meeting_id, "meeting.recording.started", {})
    return to_response(record)


@router.post("/{meeting_id}/recording/stop", response_model=ProcessMeetingResponse)
async def stop_recording(
    meeting_id: str,
    request: ProcessMeetingRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProcessMeetingResponse:
    """Dừng ghi âm và xử lý nội dung đã ghi theo yêu cầu."""
    return await process_meeting(meeting_id, request, current_user=current_user)


@router.post("/{meeting_id}/process", response_model=ProcessMeetingResponse)
async def process_meeting(
    meeting_id: str,
    request: ProcessMeetingRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ProcessMeetingResponse:
    """Kiểm tra và lưu đầu ra cuộc họp từ dữ liệu đầu vào có bằng chứng."""
    await _record(meeting_id, current_user)
    try:
        record = await meeting_service.process(meeting_id, request)
    except MeetingNotFound as exc:
        raise HTTPException(status_code=404, detail="meeting not found") from exc
    except InvalidMeetingTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await event_hub.publish(meeting_id, "pipeline.stage.completed", {"stage": "INTELLIGENCE", "percent": 100})
    await event_hub.publish(meeting_id, "summary.verified", {"rejectedItems": record.rejected_items})
    return ProcessMeetingResponse(meeting=to_response(record), output=record.summary or {}, rejected_items=record.rejected_items)


@router.post("/{meeting_id}/pipeline", response_model=PipelineDispatchResponse, status_code=status.HTTP_202_ACCEPTED)
async def dispatch_pipeline(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> PipelineDispatchResponse:
    """Đưa cuộc họp vào hàng đợi xử lý batch và trả trạng thái dispatch."""
    record = await _record(meeting_id, current_user)
    previous_status, previous_revision = record.status, record.pipeline_revision
    preview = await meeting_service.transcript_preview(meeting_id)
    recovering_stream = (record.status == MeetingStatus.RECORDING
                         and preview.get("protocolVersion") == 2
                         and not (preview.get("isFinal") and preview.get("coverageComplete")))
    if recovering_stream or record.status in {MeetingStatus.TRANSCRIPT_READY, MeetingStatus.VERIFIED_READY, MeetingStatus.EXPORTED, MeetingStatus.FAILED}:
        # Lệnh xử lý TOÀN BỘ dùng revision mới; retry tóm tắt có endpoint riêng.
        record.pipeline_revision += 1
        record.status = MeetingStatus.UPLOADING
        await meeting_service.save(record)
    try:
        from celery import Celery

        celery = Celery("ai-meeting-assistant-api", broker=settings.redis_url, backend=settings.redis_url)
        task = celery.send_task(
            "tasks.dispatch_pipeline",
            args=[meeting_id, record.pipeline_revision],
            queue="meeting-processing",
        )
    except Exception as exc:
        record.status, record.pipeline_revision = previous_status, previous_revision
        await meeting_service.save(record)
        raise HTTPException(status_code=503, detail="Chưa thể gửi pipeline tới worker") from exc
    await event_hub.publish(meeting_id, "pipeline.queued", {"taskId": task.id, "revision": record.pipeline_revision})
    return PipelineDispatchResponse(meeting_id=meeting_id, revision=record.pipeline_revision, status="QUEUED", task_id=task.id)


@router.post("/{meeting_id}/summary/retry", response_model=PipelineDispatchResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_summary(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> PipelineDispatchResponse:
    """Tạo biên bản từ bản ghi đã có hoặc chạy lại bước AI gặp lỗi."""
    record = await _record(meeting_id, current_user)
    stages = {row["stage"]: row["status"] for row in await meeting_service.stage_runs(meeting_id)}
    can_start = record.status == MeetingStatus.TRANSCRIPT_READY and stages.get("INTELLIGENCE") not in {"RUNNING", "COMPLETED"}
    can_retry = record.status == MeetingStatus.FAILED and stages.get("INTELLIGENCE") == "FAILED"
    if not (can_start or can_retry) or stages.get("SPEAKER_DIARIZATION") != "COMPLETED":
        raise HTTPException(status_code=409, detail="Cần bản ghi đã hoàn tất và bước AI chưa chạy hoặc đã gặp lỗi.")

    # Dùng lại checkpoint ASR/diarization, chỉ bổ sung phần AI còn thiếu.
    # Đổi trạng thái trước khi gửi tác vụ để ngăn yêu cầu trùng khi người dùng tải lại.
    previous_status = record.status
    record.status = transition(record.status, MeetingStatus.EXTRACTING_LLM)
    await meeting_service.save(record)
    try:
        from celery import Celery

        celery = Celery("ai-meeting-assistant-api", broker=settings.redis_url, backend=settings.redis_url)
        task = celery.send_task(
            "tasks.dispatch_pipeline",
            args=[meeting_id, record.pipeline_revision],
            queue="meeting-processing",
        )
    except Exception as exc:
        record.status = previous_status
        await meeting_service.save(record)
        raise HTTPException(status_code=503, detail="Chưa thể gửi yêu cầu xử lý. Vui lòng thử lại.") from exc

    await event_hub.publish(meeting_id, "summary.retry.queued", {"taskId": task.id, "revision": record.pipeline_revision})
    return PipelineDispatchResponse(meeting_id=meeting_id, revision=record.pipeline_revision, status="QUEUED", task_id=task.id)


@router.post("/{meeting_id}/diarization/retry", response_model=PipelineDispatchResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_diarization(
    meeting_id: str,
    request: DiarizationRetryRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> PipelineDispatchResponse:
    """Run the selected diarizer again, reusing saved audio and ASR."""
    capabilities = diarization_capabilities(settings.diarization_provider)
    if not capabilities["canRetry"]:
        raise HTTPException(status_code=409, detail="Hãy bật pyannote hoặc Nemotron để nhận diện lại người nói.")
    if not capabilities["supportsSpeakerBounds"] and (request.min_speakers is not None or request.max_speakers is not None):
        raise HTTPException(status_code=422, detail="Nemotron tự nhận diện số người; không hỗ trợ khoảng số người.")
    if request.min_speakers is not None and request.max_speakers is not None and request.min_speakers > request.max_speakers:
        raise HTTPException(status_code=422, detail="minSpeakers must not exceed maxSpeakers")
    record = await _record(meeting_id, current_user)
    stages = {row["stage"]: row["status"] for row in await meeting_service.stage_runs(meeting_id)}
    if stages.get("SPEECH_TO_TEXT") != "COMPLETED":
        raise HTTPException(status_code=409, detail="ASR checkpoint is required before diarization retry")
    if record.status == MeetingStatus.ALIGNING_SPEAKERS:
        raise HTTPException(status_code=409, detail="Speaker diarization is already running")
    previous_status = record.status
    record.status = MeetingStatus.ALIGNING_SPEAKERS
    await meeting_service.save(record)
    try:
        from celery import Celery

        celery = Celery("ai-meeting-assistant-api", broker=settings.redis_url, backend=settings.redis_url)
        task = celery.send_task(
            "tasks.rerun_diarization",
            args=[meeting_id, record.pipeline_revision, request.min_speakers, request.max_speakers],
            queue="speech-processing",
        )
    except Exception as exc:
        record.status = previous_status
        await meeting_service.save(record)
        raise HTTPException(status_code=503, detail="Could not queue diarization retry") from exc
    await event_hub.publish(meeting_id, "diarization.retry.queued", {"taskId": task.id, "minSpeakers": request.min_speakers, "maxSpeakers": request.max_speakers})
    return PipelineDispatchResponse(meeting_id=meeting_id, revision=record.pipeline_revision, status="QUEUED", task_id=task.id)


@router.get("/{meeting_id}/summary")
async def get_summary(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> dict[str, object]:
    """Trả biên bản hiện tại của cuộc họp nếu đã được tạo."""
    record = await _record(meeting_id, current_user)
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")
    return record.summary


@router.get("/{meeting_id}/transcript/preview")
async def transcript_preview(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> dict:
    """Provisional ASR text, separate from citeable diarized utterances."""
    await _record(meeting_id, current_user)
    return await meeting_service.transcript_preview(meeting_id)


@router.get("/{meeting_id}/transcript", response_model=TranscriptResponse)
async def get_transcript(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> TranscriptResponse:
    """Trả các phát ngôn đã nhận dạng cùng mốc thời gian và speaker."""
    await _record(meeting_id, current_user)
    rows = await meeting_service.utterances(meeting_id)
    return TranscriptResponse(
        meeting_id=meeting_id,
        utterances=[
            UtteranceInput(
                source_id=str(row["sourceId"]),
                start_time=float(row["startTime"]),
                end_time=float(row["endTime"]),
                speaker_label=str(row.get("speakerLabel") or "SPEAKER_00"),
                text=str(row["text"]),
                speaker_display_name=str(row["speakerDisplayName"]) if row.get("speakerDisplayName") else None,
                speaker_user_id=str(row["speakerUserId"]) if row.get("speakerUserId") else None,
                identity_source=str(row["identitySource"]) if row.get("identitySource") else None,
                match_score=float(row["matchScore"]) if row.get("matchScore") is not None else None,
            )
            for row in rows
        ],
    )


@router.get("/{meeting_id}/speakers", response_model=list[SpeakerIdentityResponse])
async def list_speakers(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> list[SpeakerIdentityResponse]:
    """Liệt kê các nhãn người nói và danh tính nhân viên được nhận diện/gán trong cuộc họp."""
    await _record(meeting_id, current_user)
    rows = await meeting_service.list_speakers(meeting_id)
    return [SpeakerIdentityResponse(**row) for row in rows]


@router.post("/{meeting_id}/speakers/{speaker_label}/assign", response_model=SpeakerIdentityResponse)
async def assign_speaker(
    meeting_id: str,
    speaker_label: str,
    request: AssignSpeakerRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> SpeakerIdentityResponse:
    """Gán thủ công một nhãn speaker (SPEAKER_XX) tới nhân viên, hồ sơ Danh bạ giọng nói hoặc tên hiển thị."""
    await _record(meeting_id, current_user)
    display_name = request.display_name.strip() if request.display_name else None
    user_id = request.user_id
    if request.voice_profile_id:
        profile = await identity_service.get_org_voice_profile_record(
            current_user.organization_id, request.voice_profile_id
        )
        if profile is None:
            raise HTTPException(
                status_code=422,
                detail={"code": "VOICE_PROFILE_NOT_FOUND", "message": "Không tìm thấy hồ sơ trong Danh bạ giọng nói."},
            )
        if not display_name:
            display_name = profile.display_name
        if not user_id and profile.linked_user_id:
            user_id = profile.linked_user_id
    if user_id:
        member = await identity_service.get_member_in_organization(current_user.organization_id, user_id)
        if member is None:
            raise HTTPException(
                status_code=422,
                detail={"code": "MEMBER_NOT_FOUND", "message": "Nhân viên không thuộc doanh nghiệp này."},
            )
        if not display_name:
            display_name = member.display_name
    if not display_name:
        raise HTTPException(
            status_code=422,
            detail={"code": "DISPLAY_NAME_REQUIRED", "message": "Cần chọn nhân viên hoặc nhập tên hiển thị."},
        )
    assigned = await meeting_service.assign_speaker(
        meeting_id,
        speaker_label,
        user_id=user_id,
        display_name=display_name,
    )
    await event_hub.publish(meeting_id, "transcript.speaker.assigned", assigned)
    return SpeakerIdentityResponse(**assigned)


@router.post(
    "/{meeting_id}/speakers/{speaker_label}/enroll-voice",
    response_model=OrgVoiceProfileResponse,
    status_code=status.HTTP_201_CREATED,
)
async def enroll_meeting_speaker_voice(
    meeting_id: str,
    speaker_label: str,
    request: EnrollMeetingSpeakerRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> OrgVoiceProfileResponse:
    """Trích đoạn âm thanh của một nhãn người nói trong cuộc họp để lưu vào Danh bạ giọng nói và gán tên ngay."""
    from contextlib import suppress

    from modules.voice.enrollment import (
        VoiceEnrollmentError,
        enroll_voice_sample,
        extract_speaker_segments_wav,
    )

    await _record(meeting_id, current_user)
    utterances = await meeting_service.utterances(meeting_id)
    segments: list[tuple[float, float]] = [
        (float(row["startTime"]), float(row["endTime"]))
        for row in utterances
        if str(row.get("speakerLabel") or "").split(" · ")[0] == speaker_label
    ]
    if not segments:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "SPEAKER_SEGMENTS_NOT_FOUND",
                "message": f"Không tìm thấy đoạn thoại nào của nhãn {speaker_label} trong cuộc họp.",
            },
        )

    assets = await meeting_service.assets(meeting_id)
    preferred = next((a for a in reversed(assets) if a.get("kind") == "NORMALIZED_AUDIO"), None)
    if preferred is None:
        preferred = next((a for a in reversed(assets) if a.get("kind") == "ORIGINAL_MEDIA"), None)
    if preferred is None or not preferred.get("objectKey"):
        raise HTTPException(
            status_code=422,
            detail={
                "code": "MEETING_AUDIO_NOT_FOUND",
                "message": "Cuộc họp này chưa có tệp âm thanh gốc để trích mẫu giọng nói.",
            },
        )

    try:
        meeting_audio = object_storage.get(str(preferred["objectKey"]))
    except Exception:
        raise HTTPException(
            status_code=404,
            detail={"code": "MEETING_AUDIO_NOT_FOUND", "message": "Không đọc được tệp âm thanh cuộc họp."},
        ) from None

    try:
        snippet_wav = await run_in_threadpool(extract_speaker_segments_wav, meeting_audio, segments)
        enrolled = await enroll_voice_sample(
            snippet_wav,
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
        profile = await identity_service.create_org_voice_profile(
            current_user.organization_id,
            profile_id=profile_id,
            display_name=request.display_name,
            department_id=request.department_id,
            note=request.note,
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

    assigned = await meeting_service.assign_speaker(
        meeting_id,
        speaker_label,
        user_id=None,
        display_name=profile.display_name,
    )
    await event_hub.publish(meeting_id, "transcript.speaker.assigned", assigned)
    return profile


@router.post("/{meeting_id}/speakers/merge", response_model=SpeakerMergeResponse)
async def merge_speakers(
    meeting_id: str,
    request: SpeakerMergeRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> SpeakerMergeResponse:
    await _record(meeting_id, current_user)
    try:
        count = await meeting_service.merge_speakers(meeting_id, request.source_speaker, request.target_speaker)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    await event_hub.publish(meeting_id, "transcript.speakers.merged", {
        "sourceSpeaker": request.source_speaker, "targetSpeaker": request.target_speaker,
        "updatedUtterances": count,
    })
    return SpeakerMergeResponse(meeting_id=meeting_id, source_speaker=request.source_speaker,
                                target_speaker=request.target_speaker, updated_utterances=count)


@router.patch("/{meeting_id}/transcript/speaker", response_model=SpeakerUtteranceCorrectionResponse)
async def correct_utterance_speaker(
    meeting_id: str,
    request: SpeakerUtteranceCorrectionRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> SpeakerUtteranceCorrectionResponse:
    await _record(meeting_id, current_user)
    try:
        await meeting_service.correct_utterance_speaker(meeting_id, request.source_id, request.speaker_label)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    await event_hub.publish(meeting_id, "transcript.speaker.corrected", {
        "sourceId": request.source_id, "speakerLabel": request.speaker_label,
    })
    return SpeakerUtteranceCorrectionResponse(meeting_id=meeting_id, source_id=request.source_id,
                                               speaker_label=request.speaker_label)


@router.get("/{meeting_id}/assets", response_model=list[AssetResponse])
async def list_assets(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> list[AssetResponse]:
    """Liệt kê các tệp âm thanh và bản xuất của cuộc họp."""
    await _record(meeting_id, current_user)
    assets = await meeting_service.assets(meeting_id)
    responses: list[AssetResponse] = []
    for asset in assets:
        asset["downloadUrl"] = object_storage.presign(
            str(asset["objectKey"]), expires_in=settings.signed_url_ttl_seconds
        )
        responses.append(to_asset_response(asset))
    return responses


@router.post("/{meeting_id}/assets", response_model=AssetResponse, status_code=status.HTTP_201_CREATED)
async def upload_asset(
    meeting_id: str,
    request: Request,
    current_user: UserResponse = Depends(get_active_user),
) -> AssetResponse:
    """Nhận media tải lên, kiểm tra chính sách và lưu tệp gốc."""
    await _record(meeting_id, current_user)
    filename = request.headers.get("x-filename", "meeting.wav")
    if filename.startswith("UTF-8''"):
        try:
            filename = unquote(filename[len("UTF-8''"):], encoding="utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="invalid UTF-8 filename") from exc
    content_type = request.headers.get("content-type", "application/octet-stream").split(";", 1)[0]
    payload = await request.body()
    try:
        validate_upload_filename(filename)
        validate_upload_size(len(payload), policy=UploadPolicy(max_bytes=settings.max_upload_bytes))
        detected_format = validate_media_signature(payload, filename)
    except InvalidUpload as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    asset_id = str(uuid4())
    object_key = f"meetings/{meeting_id}/original/{asset_id}.{detected_format}"
    object_storage.put(object_key, payload, content_type=content_type)
    asset = {
        "assetId": asset_id,
        "meetingId": meeting_id,
        "kind": "ORIGINAL_MEDIA",
        "objectKey": object_key,
        "contentType": content_type,
        "byteSize": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "downloadUrl": object_storage.presign(object_key, expires_in=settings.signed_url_ttl_seconds),
    }
    await meeting_service.add_asset(meeting_id, asset)
    await event_hub.publish(meeting_id, "meeting.upload.received", {"assetId": asset_id, "byteSize": len(payload)})
    return to_asset_response(asset)


@router.post("/{meeting_id}/upload-session", response_model=UploadSessionResponse)
async def create_upload_session(
    meeting_id: str,
    request: UploadSessionRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> UploadSessionResponse:
    """Tạo phiên tải lên và URL ký trước cho media của cuộc họp."""
    await _record(meeting_id, current_user)
    try:
        validate_upload_filename(request.filename)
        validate_upload_size(request.byte_size, policy=UploadPolicy(max_bytes=settings.max_upload_bytes))
    except InvalidUpload as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    asset_id = str(uuid4())
    extension = request.filename.rsplit(".", 1)[-1].casefold()
    object_key = f"meetings/{meeting_id}/original/{asset_id}.{extension}"
    placeholder = {
        "assetId": asset_id,
        "meetingId": meeting_id,
        "kind": "ORIGINAL_MEDIA",
        "objectKey": object_key,
        "contentType": request.content_type,
        "byteSize": request.byte_size,
        "sha256": "pending".ljust(64, "0"),
    }
    await meeting_service.add_asset(meeting_id, placeholder)
    expires_at = datetime.now(UTC) + timedelta(seconds=settings.signed_url_ttl_seconds)
    return UploadSessionResponse(
        asset_id=asset_id,
        object_key=object_key,
        upload_url=object_storage.presign_put(object_key, content_type=request.content_type, expires_in=settings.signed_url_ttl_seconds),
        expires_at=expires_at,
    )


@router.post("/{meeting_id}/upload-complete", response_model=AssetResponse)
async def complete_upload(
    meeting_id: str,
    request: UploadCompleteRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> AssetResponse:
    """Xác nhận tệp đã tải lên và gắn metadata vào cuộc họp."""
    await _record(meeting_id, current_user)
    asset = await meeting_service.get_asset(meeting_id, request.asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="upload session not found")
    asset = await meeting_service.update_asset_sha256(meeting_id, request.asset_id, request.sha256)
    if asset is None:
        raise HTTPException(status_code=404, detail="upload session not found")
    await event_hub.publish(meeting_id, "meeting.upload.completed", {"assetId": request.asset_id})
    return to_asset_response(asset)


@router.post("/{meeting_id}/review", response_model=MeetingResponse)
async def review_summary(
    meeting_id: str,
    request: ReviewRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Ghi nhận chỉnh sửa của người duyệt đối với biên bản."""
    record = await _record(meeting_id, current_user)
    if record.summary is None or record.status not in {MeetingStatus.VERIFIED_READY, MeetingStatus.EXPORTED}:
        raise HTTPException(status_code=409, detail="verified summary is required before review")
    groups = record.summary.get("executiveSummary8Groups", {})
    if request.decision == "CONFIRM" and groups.get("unassignedAlerts"):
        raise HTTPException(status_code=409, detail="all unassigned action items require an explicit human decision")
    record.review_status = "CONFIRMED" if request.decision == "CONFIRM" else "REJECTED"
    if request.decision == "CONFIRM" and record.status == MeetingStatus.VERIFIED_READY:
        record.status = MeetingStatus.EXPORTED
    elif request.decision == "REJECT" and record.status == MeetingStatus.VERIFIED_READY:
        record.status = MeetingStatus.FAILED
    await meeting_service.save(record)
    await event_hub.publish(meeting_id, "review.action.confirmed", {"decision": request.decision})
    return to_response(record)


@router.post("/{meeting_id}/confirm", response_model=MeetingResponse)
async def confirm_summary(
    meeting_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> MeetingResponse:
    """Chốt biên bản khi các điều kiện xác nhận được đáp ứng."""
    return await review_summary(meeting_id, ReviewRequest(decision="CONFIRM"), current_user=current_user)


@router.patch("/{meeting_id}/actions/{task_id}")
@router.patch("/{meeting_id}/action-items/{task_id}")
async def update_action(
    meeting_id: str,
    task_id: str,
    request: ActionUpdateRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> dict[str, object]:
    """Cập nhật một việc cần làm của cuộc họp theo yêu cầu người dùng."""
    record = await _record(meeting_id, current_user)
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")
    groups = record.summary.get("executiveSummary8Groups", {})
    items = [*groups.get("actionItems", []), *groups.get("unassignedAlerts", [])]
    matches = [row for row in items if row.get("taskId") == task_id]
    item = matches[0] if matches else None
    if item is None:
        raise HTTPException(status_code=404, detail="action item not found")
    if request.status is not None:
        for match in matches:
            match["status"] = request.status.value
    if request.assignee is not None:
        for match in matches:
            match["assignee"] = request.assignee
            match["isUnassigned"] = False
            match.pop("alertBadge", None)
        groups["unassignedAlerts"] = [row for row in groups.get("unassignedAlerts", []) if row.get("taskId") != task_id]
    record.summary["executiveSummary8Groups"] = groups
    await meeting_service.save(record)
    await event_hub.publish(meeting_id, "review.action.updated", {"taskId": task_id})
    return item


@router.post("/{meeting_id}/actions")
@router.post("/{meeting_id}/action-items")
async def create_action(
    meeting_id: str,
    request: ActionCreateRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> dict[str, object]:
    """Tạo việc cần làm thủ công trong biên bản cuộc họp."""
    record = await _record(meeting_id, current_user)
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")

    groups = record.summary.setdefault("executiveSummary8Groups", {})
    task_id = f"manual-{uuid4()}"
    item = {
        "taskId": task_id,
        "taskDescription": request.task_description.strip(),
        "assignee": request.assignee.strip() if request.assignee else None,
        "isUnassigned": not bool(request.assignee and request.assignee.strip()),
        "priority": request.priority,
        "category": request.category.strip(),
        "deadlineIso": request.deadline_iso.isoformat() if request.deadline_iso else None,
        "status": "CONFIRMED_BY_HUMAN" if request.assignee else "UNASSIGNED_ALERT",
        "sourceIds": [],
        "exactQuote": "Được thêm thủ công sau cuộc họp.",
        "startTime": 0,
        "endTime": 0,
        "verificationScore": 1,
    }
    groups.setdefault("actionItems", []).append(item)
    if item["isUnassigned"]:
        groups.setdefault("unassignedAlerts", []).append(item)
    record.summary["executiveSummary8Groups"] = groups
    await meeting_service.save(record)
    await event_hub.publish(meeting_id, "review.action.created", {"taskId": task_id})
    return item


@router.post("/{meeting_id}/decisions")
async def create_decision(
    meeting_id: str,
    request: DecisionCreateRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> dict[str, object]:
    """Tạo quyết định hoặc điểm bỏ ngỏ thủ công trong biên bản cuộc họp."""
    record = await _record(meeting_id, current_user)
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")

    groups = record.summary.setdefault("executiveSummary8Groups", {})
    decision_id = f"manual-dec-{uuid4()}"
    rationale = (request.rationale or "").strip() or "Được bổ sung thủ công sau cuộc họp."
    item = {
        "decisionId": decision_id,
        "title": request.title.strip(),
        "statement": request.title.strip(),
        "status": request.status,
        "rationale": rationale,
        "sourceIds": [],
        "exactQuote": rationale,
        "startTime": 0,
        "endTime": 0,
        "verificationScore": 1,
    }
    target_key = (
        "finalDecisions"
        if request.status == "FINAL"
        else "tentativeDecisions"
        if request.status == "TENTATIVE"
        else "unresolvedIssues"
    )
    groups.setdefault(target_key, []).append(item)
    record.summary["executiveSummary8Groups"] = groups
    await meeting_service.save(record)
    await event_hub.publish(meeting_id, "review.decision.created", {"decisionId": decision_id})
    return item


def _rank_citations(question: str, rows: list[dict[str, object]], limit: int) -> list[dict[str, object]]:
    """Xếp hạng đoạn bằng chứng phù hợp nhất với câu hỏi."""
    terms = {term.casefold() for term in question.split() if len(term) >= 2}
    ranked: list[tuple[int, dict[str, object]]] = []
    for row in rows:
        text = str(row.get("text") or "")
        score = sum(1 for term in terms if term in text.casefold())
        if score:
            ranked.append((score, row))
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    if not ranked and rows:
        return [{**row, "score": 0.5} for row in rows[:limit]]
    return [{**row, "score": min(1.0, score / max(len(terms), 1))} for score, row in ranked[:limit]]


async def _answer_from_citations(question: str, citations: list[dict[str, object]]) -> tuple[str, list[dict[str, object]]]:
    """Gọi LLM ngoài vòng lặp async; trả lỗi rõ ràng nếu provider không hoạt động."""
    try:
        return await run_in_threadpool(answer_from_evidence, question, citations, settings)
    except ChatLlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{meeting_id}/chat", response_model=ChatResponse)
async def chat(
    meeting_id: str,
    request: ChatRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ChatResponse:
    """Trả lời câu hỏi từ các đoạn transcript qua luồng RAG Pro."""
    await _record(meeting_id, current_user)
    rows = await meeting_service.utterances(meeting_id)
    try:
        answer, citations = await rag_service.answer(
            meeting_id=meeting_id,
            question=request.question,
            utterances=rows,
            limit=request.limit or 6,
            settings=settings,
        )
    except ChatLlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    citation_responses = []
    for row in citations:
        source_ids = row.get("sourceIds") or [str(row.get("sourceId", "s1"))]
        citation_responses.append(
            CitationResponse(
                source_ids=[str(sid) for sid in source_ids],
                quote=str(row.get("text", "")),
                start_time=float(row.get("startTime", 0.0)),
                end_time=float(row.get("endTime", 0.0)),
                score=float(row.get("score", 0.5)),
            )
        )
    return ChatResponse(answer=answer, citations=citation_responses)


@router.get("/{meeting_id}/chat/stream")
async def chat_stream(
    meeting_id: str,
    question: str,
    limit: int = 6,
    current_user: UserResponse = Depends(get_active_user_sse),
) -> StreamingResponse:
    """Trả lời câu hỏi theo luồng sự kiện SSE qua luồng RAG Pro."""
    await _record(meeting_id, current_user)
    rows = await meeting_service.utterances(meeting_id)
    try:
        answer, citations = await rag_service.answer(
            meeting_id=meeting_id,
            question=question,
            utterances=rows,
            limit=limit,
            settings=settings,
        )
    except ChatLlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    async def events():
        """Trả các sự kiện tiến trình đã lưu để client phát lại."""
        yield f"event: message.start\ndata: {json.dumps({'meetingId': meeting_id})}\n\n"
        for word in answer.split(" "):
            yield f"event: message.delta\ndata: {json.dumps({'text': word + ' '}, ensure_ascii=False)}\n\n"
        for row in citations:
            source_ids = row.get("sourceIds") or [str(row.get("sourceId", "s1"))]
            citation_data = {
                "sourceIds": [str(sid) for sid in source_ids],
                "quote": str(row.get("text", "")),
                "startTime": float(row.get("startTime", 0.0)),
                "endTime": float(row.get("endTime", 0.0)),
                "score": float(row.get("score", 0.5)),
            }
            yield f"event: citation\ndata: {json.dumps(citation_data, ensure_ascii=False)}\n\n"
        yield f"event: message.done\ndata: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/{meeting_id}/export", response_model=ExportResponse)
@router.post("/{meeting_id}/exports", response_model=ExportResponse)
async def export_meeting(
    meeting_id: str,
    request: ExportRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ExportResponse:
    """Tạo bản xuất cuộc họp theo định dạng được yêu cầu."""
    record = await _record(meeting_id, current_user)
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")
    if request.format == "json":
        body = json.dumps(record.summary, ensure_ascii=False, indent=2).encode("utf-8")
        extension, content_type = "json", "application/json"
    else:
        body, extension, content_type = render_meeting_markdown(
            {"title": record.title}, record.summary,
        ), "md", "text/markdown"
    asset_id = str(uuid4())
    object_key = f"meetings/{meeting_id}/exports/{asset_id}.{extension}"
    object_storage.put(object_key, body, content_type=content_type)
    asset = {
        "assetId": asset_id,
        "meetingId": meeting_id,
        "kind": "EXPORT",
        "objectKey": object_key,
        "contentType": content_type,
        "byteSize": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "downloadUrl": object_storage.presign(object_key, expires_in=settings.signed_url_ttl_seconds),
    }
    await meeting_service.add_asset(meeting_id, asset)
    await event_hub.publish(meeting_id, "export.completed", {"assetId": asset_id, "format": request.format})
    return ExportResponse(asset=to_asset_response(asset))


@router.get("/{meeting_id}/exports/{export_id}", response_model=AssetResponse)
async def get_export(
    meeting_id: str,
    export_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> AssetResponse:
    """Trả metadata của bản xuất đã tạo."""
    await _record(meeting_id, current_user)
    asset = await meeting_service.get_asset(meeting_id, export_id)
    if asset is None or asset.get("kind") != "EXPORT":
        raise HTTPException(status_code=404, detail="export not found")
    asset["downloadUrl"] = object_storage.presign(str(asset["objectKey"]), expires_in=settings.signed_url_ttl_seconds)
    return to_asset_response(asset)


@router.get("/{meeting_id}/exports/{export_id}/download")
async def download_export(
    meeting_id: str,
    export_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> Response:
    """Tải nội dung bản xuất của cuộc họp."""
    record = await _record(meeting_id, current_user)
    asset = await meeting_service.get_asset(meeting_id, export_id)
    if asset is None or asset.get("kind") != "EXPORT":
        raise HTTPException(status_code=404, detail="export not found")
    content_type = str(asset.get("contentType") or "application/octet-stream")
    extension = "json" if content_type == "application/json" else "md"
    filename = f"meeting-{record.meeting_id}.{extension}"
    return Response(
        content=object_storage.get(str(asset["objectKey"])),
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{meeting_id}/events")
async def replay_events(
    meeting_id: str,
    after_event_id: str | None = None,
    current_user: UserResponse = Depends(get_active_user),
) -> dict[str, object]:
    """Phát lại sự kiện sau một ID để client đồng bộ tiến trình."""
    await _record(meeting_id, current_user)
    return {"items": event_hub.replay(meeting_id, after_event_id=after_event_id)}


@router.websocket("/{meeting_id}/stream")
async def meeting_stream(websocket: WebSocket, meeting_id: str) -> None:
    """Duy trì WebSocket để gửi sự kiện cuộc họp theo thời gian thực."""
    try:
        await meeting_service.get(meeting_id)
    except MeetingNotFound:
        await websocket.close(code=4404)
        return
    await websocket.accept()
    await websocket.send_json({"type": "connected", "meetingId": meeting_id})
    subscription = event_hub.subscribe(meeting_id)
    audio_buffer = bytearray()
    chunk_count = 0
    latest_duration_seconds = 0.0
    pending_segment = None
    preview = await meeting_service.transcript_preview(meeting_id)
    if preview.get("protocolVersion") == 2:
        await websocket.close(code=4409)
        return
    preview_text = str(preview.get("text", "")) if preview.get("source") == "recording" else ""
    preview_end = float(preview.get("endSeconds", 0)) if preview.get("source") == "recording" else 0.0
    preview_segments = list(preview.get("segments", [])) if preview.get("source") == "recording" else []

    async def publish_live_transcript(*, final: bool) -> None:
        """Phát sự kiện tiến trình tới người theo dõi cuộc họp."""
        if not audio_buffer:
            return
        try:
            result = await realtime_asr.transcribe(
                bytes(audio_buffer), duration_seconds=latest_duration_seconds
            )
        except RealtimeAsrError as exc:
            event = await event_hub.publish(meeting_id, "realtime.error", {"message": str(exc)})
            await websocket.send_json(event)
            return
        event = await event_hub.publish(
            meeting_id,
            "transcript.finalized" if final else "transcript.partial",
            {
                "text": result.text,
                "segments": result.segments,
                "durationSeconds": result.duration_seconds,
                "isFinal": final,
            },
        )
        await websocket.send_json(event)

    async def forward_events() -> None:
        """Chuyển sự kiện tiến trình từ hub tới WebSocket đang mở."""
        async for event in subscription:
            await websocket.send_json(event)

    forwarder = asyncio.create_task(forward_events())
    try:
        while True:
            message = await websocket.receive()
            binary_payload = message.get("bytes")
            if binary_payload:
                if pending_segment is not None:
                    offset, duration, sequence = pending_segment
                    pending_segment = None
                    if len(binary_payload) > 4_000_000:
                        await websocket.send_json({"eventType": "realtime.error", "payload": {"message": "Đoạn ghi âm xem trước quá lớn."}})
                        continue
                    record = await meeting_service.get(meeting_id)
                    if record.status != MeetingStatus.RECORDING or offset < preview_end - 0.2:
                        await websocket.send_json({"type": "audio.ack", "sequence": sequence})
                        continue
                    processing_snapshot = {
                        "text": preview_text,
                        "segments": preview_segments,
                        "isFinal": False,
                        "processingStatus": "RUNNING",
                        "source": "recording",
                        "endSeconds": preview_end,
                    }
                    await meeting_service.save_recording_preview(meeting_id, processing_snapshot)
                    await event_hub.publish(meeting_id, "transcript.processing", processing_snapshot)
                    try:
                        result = await realtime_asr.transcribe(binary_payload, duration_seconds=duration)
                        preview_text = " ".join(filter(None, [preview_text, result.text]))
                        preview_end = offset + duration
                        for index, segment in enumerate(result.segments, start=1):
                            text = str(segment.get("text", "")).strip()
                            if not text:
                                continue
                            local_start = min(duration, max(0.0, float(segment.get("startTime", 0.0))))
                            local_end = min(duration, max(local_start, float(segment.get("endTime", duration))))
                            preview_segments.append({
                                "sourceId": f"recording-{sequence}-{index}",
                                "startTime": offset + local_start,
                                "endTime": offset + min(duration, local_end),
                                "text": text,
                                # Streaming ASR providers in the current project do not diarize.
                                # Do not expose their placeholder speaker as a real assignment.
                                "speakerLabel": "SPEAKER_UNKNOWN",
                                "isFinal": False,
                            })
                        if result.text and not result.segments:
                            preview_segments.append({
                                "sourceId": f"recording-{sequence}-1",
                                "startTime": offset,
                                "endTime": offset + duration,
                                "text": result.text,
                                "speakerLabel": "SPEAKER_UNKNOWN",
                                "isFinal": False,
                            })
                        snapshot = {
                            "text": preview_text,
                            "segments": preview_segments,
                            "isFinal": False,
                            "processingStatus": "IDLE",
                            "source": "recording",
                            "endSeconds": preview_end,
                        }
                        await meeting_service.save_recording_preview(meeting_id, snapshot)
                        await event_hub.publish(meeting_id, "transcript.preview", snapshot)
                    except RealtimeAsrError:
                        processing_snapshot["processingStatus"] = "IDLE"
                        await meeting_service.save_recording_preview(meeting_id, processing_snapshot)
                        await event_hub.publish(meeting_id, "transcript.processing", processing_snapshot)
                        await event_hub.publish(meeting_id, "realtime.error", {"message": "Chưa nhận dạng được đoạn mới. Bản thu đầy đủ vẫn được giữ để xử lý khi dừng."})
                    await websocket.send_json({"type": "audio.ack", "sequence": sequence})
                    continue
                if len(audio_buffer) + len(binary_payload) > 20_000_000:
                    await websocket.close(code=1009)
                    break
                audio_buffer.extend(binary_payload)
                chunk_count += 1
                # The first two MediaRecorder chunks establish a valid WebM
                # container. After that, re-transcribe the growing buffer for
                # low-latency partial results instead of waiting five seconds.
                if chunk_count >= 2:
                    await publish_live_transcript(final=False)
                continue
            raw_text = message.get("text")
            if not raw_text:
                continue
            message = json.loads(raw_text)
            message_type = message.get("type")
            if message_type == "audio.segment":
                offset, duration = float(message.get("offsetSeconds", 0)), float(message.get("durationSeconds", 0))
                if not math.isfinite(offset) or not math.isfinite(duration) or offset < 0 or not 0 < duration <= 60:
                    await websocket.close(code=1003)
                    break
                pending_segment = (offset, duration, message.get("sequence"))
            elif message_type == "audio.chunk":
                latest_duration_seconds = max(
                    latest_duration_seconds,
                    float(message.get("durationSeconds", 0.0) or 0.0),
                )
                await websocket.send_json({"type": "audio.ack", "sequence": message.get("sequence")})
            elif message_type == "client.ack":
                continue
            elif message_type == "stream.stop":
                await publish_live_transcript(final=True)
                await event_hub.publish(meeting_id, "meeting.recording.stop.requested", {})
                break
    except (WebSocketDisconnect, RuntimeError, ValueError, TypeError):
        pass
    finally:
        forwarder.cancel()
