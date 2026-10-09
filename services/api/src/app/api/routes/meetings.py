from fastapi import APIRouter, HTTPException, status

from app.infrastructure.database.in_memory import InMemoryMeetingRepository
from app.modules.meetings.schemas import CreateMeetingRequest, MeetingResponse, ProcessMeetingRequest, ProcessMeetingResponse
from app.modules.meetings.lifecycle import InvalidMeetingTransition
from app.modules.meetings.service import MeetingApplicationService, MeetingNotFound

router = APIRouter()
service = MeetingApplicationService(InMemoryMeetingRepository())


def to_response(record) -> MeetingResponse:
    return MeetingResponse(
        meeting_id=record.meeting_id,
        title=record.title,
        anchor_datetime=record.anchor_datetime,
        operational_mode=record.operational_mode,
        status=record.status,
        pipeline_revision=record.pipeline_revision,
    )


@router.post("", response_model=MeetingResponse, status_code=status.HTTP_201_CREATED)
async def create_meeting(request: CreateMeetingRequest) -> MeetingResponse:
    return to_response(service.create(request))


@router.get("/{meeting_id}", response_model=MeetingResponse)
async def get_meeting(meeting_id: str) -> MeetingResponse:
    try:
        return to_response(service.get(meeting_id))
    except MeetingNotFound as exc:
        raise HTTPException(status_code=404, detail="meeting not found") from exc


@router.post("/{meeting_id}/process", response_model=ProcessMeetingResponse)
async def process_meeting(meeting_id: str, request: ProcessMeetingRequest) -> ProcessMeetingResponse:
    try:
        record = service.process(meeting_id, request)
    except MeetingNotFound as exc:
        raise HTTPException(status_code=404, detail="meeting not found") from exc
    except InvalidMeetingTransition as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ProcessMeetingResponse(meeting=to_response(record), output=record.summary or {}, rejected_items=record.rejected_items)


@router.get("/{meeting_id}/summary")
async def get_summary(meeting_id: str) -> dict[str, object]:
    try:
        record = service.get(meeting_id)
    except MeetingNotFound as exc:
        raise HTTPException(status_code=404, detail="meeting not found") from exc
    if record.summary is None:
        raise HTTPException(status_code=409, detail="meeting has not been processed")
    return record.summary
