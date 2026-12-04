"""PCM recording protocol v2, separate from legacy WebM preview."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect

from core.config import settings
from dependencies import (
    _authenticate_token,
    get_active_user,
    identity_service,
    meeting_service,
    project_service,
    require_meeting_manager,
)
from modules.meetings.service import MeetingAccessDenied, MeetingNotFound
from modules.realtime.gemini_live import LiveAsrError
from modules.realtime.session import recording_sessions
from modules.realtime.speaker_tracker import build_enrolled_profiles

router = APIRouter()


@router.websocket("/{meeting_id}/recording/stream")
async def recording_stream(
    websocket: WebSocket,
    meeting_id: str,
    token: str | None = Query(default=None),
) -> None:
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.web_origins:
        await websocket.close(code=4403)
        return
    await websocket.accept()
    session = None
    owner = 0
    writer = None
    receive = None
    try:
        hello = await asyncio.wait_for(websocket.receive_json(), 10)
        if hello.get("type") != "session.start" or hello.get("protocolVersion") != 2:
            raise LiveAsrError("Client cần protocol ghi âm v2.")
        raw_token = token or (hello.get("token") if isinstance(hello.get("token"), str) else None)
        if origin or raw_token:
            try:
                user = await _authenticate_token(raw_token)
                active_user = await get_active_user(user)
                await require_meeting_manager(active_user)
                roles = await project_service.get_user_project_roles(active_user)
                record = await meeting_service.get_for_actor(
                    meeting_id, active_user, allowed_project_ids=set(roles.keys())
                )
            except (HTTPException, MeetingAccessDenied, MeetingNotFound):
                await websocket.close(code=4403)
                return
        else:
            record = await meeting_service.get(meeting_id)
        session_id = str(UUID(hello["sessionId"]))
        if record.status.value != "RECORDING" or hello.get("revision") != record.pipeline_revision:
            raise LiveAsrError("Sai phiên ghi âm hoặc pipeline revision.")
        if (hello.get("sampleRate"), hello.get("channels"), hello.get("encoding")) != (
            16000,
            1,
            "pcm_s16le",
        ):
            raise LiveAsrError("Audio phải là PCM16 mono 16 kHz.")
        enrolled_profiles = []
        if record.organization_id:
            with suppress(Exception):
                raw_profiles = await identity_service.list_organization_voice_profiles(
                    record.organization_id
                )
                enrolled_profiles = build_enrolled_profiles(raw_profiles)
        session = await recording_sessions.acquire(
            meeting_id,
            record.pipeline_revision,
            session_id,
            meeting_service,
            settings,
            enrolled_profiles=enrolled_profiles,
        )
        owner, queue = recording_sessions.attach(session)
        await websocket.send_json(
            {
                "eventType": "session.ready",
                "sessionId": session_id,
                "pipelineRevision": record.pipeline_revision,
                "cursor": session.cursor,
                "payload": session.snapshot(),
            }
        )

        async def send_events() -> None:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
                if event["eventType"] in {"session.finalized", "session.error", "session.replaced"}:
                    await websocket.close(code=1000)
                    return

        writer = asyncio.create_task(send_events())
        while owner == session.owner:
            receive = asyncio.create_task(websocket.receive())
            done, _ = await asyncio.wait(
                {receive, writer}, timeout=30, return_when=asyncio.FIRST_COMPLETED
            )
            if receive not in done:
                receive.cancel()
                with suppress(asyncio.CancelledError):
                    await receive
                if writer in done:
                    await writer
                    break
                raise LiveAsrError("Không nhận được audio hoặc heartbeat từ phiên ghi.")
            message = receive.result()
            if message["type"] == "websocket.disconnect":
                break
            if owner != session.owner:
                break
            if message.get("bytes") is not None:
                await session.accept_frame(message["bytes"])
            elif message.get("text"):
                import json

                control = json.loads(message["text"])
                if control.get("type") == "session.stop":
                    await session.finish(control.get("lastSequence"), control.get("lastSample"))
                    await asyncio.wait_for(writer, 5)
                    break
                if control.get("type") == "channel.activity":
                    session.record_channel_activity(
                        int(control.get("startSample", 0)),
                        int(control.get("endSample", 0)),
                        float(control.get("micRms", 0.0)),
                        float(control.get("remoteRms", 0.0)),
                    )
                    continue
                if control.get("type") != "session.ping":
                    raise LiveAsrError("Thông điệp ghi âm không được hỗ trợ.")
    except WebSocketDisconnect:
        pass
    except (LiveAsrError, MeetingNotFound, ValueError, KeyError, TypeError, TimeoutError):
        if session is not None and owner == session.owner:
            await session.fail(
                "Luồng trực tiếp chưa hoàn tất. Bản thu đầy đủ sẽ được xử lý sau khi dừng."
            )
            if writer is not None:
                with suppress(Exception):
                    await asyncio.wait_for(writer, 2)
        else:
            with suppress(Exception):
                await websocket.send_json(
                    {
                        "eventType": "session.error",
                        "payload": {
                            "message": "Không tiếp tục được ASR streaming. Bản thu đầy đủ vẫn được giữ để xử lý sau khi dừng.",
                            "recoverable": False,
                        },
                    }
                )
    except Exception:
        # Provider/transport exceptions may contain credentials. Do not expose them.
        if session is not None and owner == session.owner:
            await session.fail("Kết nối ASR gián đoạn; bản thu sẽ được xử lý sau khi dừng.")
            if writer is not None:
                with suppress(Exception):
                    await asyncio.wait_for(writer, 2)
    finally:
        if receive is not None and not receive.done():
            receive.cancel()
            with suppress(asyncio.CancelledError):
                await receive
        if writer:
            writer.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await writer
        if session is not None:
            recording_sessions.detach(session, owner)
        with suppress(Exception):
            await websocket.close()
