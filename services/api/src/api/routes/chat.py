"""REST API và WebSocket realtime cho Trò chuyện nội bộ theo Doanh nghiệp & Phòng ban."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import json

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status

from core.config import settings
from dependencies import (
    _authenticate_token,
    chat_broker,
    chat_service,
    get_active_user,
    require_org_admin,
)
from modules.chat.schemas import (
    ChatChannelMemberResponse,
    ChatChannelResponse,
    ChatMessageResponse,
    ChatMessagesPageResponse,
    CreateChatMessageRequest,
    MarkChannelReadRequest,
    MarkChannelReadResponse,
    UpdateChatChannelRequest,
)
from modules.identity.schemas import UserResponse

router = APIRouter()


@router.get(
    "/channels",
    response_model=list[ChatChannelResponse],
    summary="Liệt kê kênh trò chuyện được phép truy cập",
)
async def list_channels(
    current_user: UserResponse = Depends(get_active_user),
) -> list[ChatChannelResponse]:
    """Trả về kênh # Chung và kênh phòng ban thuộc quyền người dùng hiện tại."""
    return await chat_service.list_channels(current_user)


@router.patch(
    "/channels/{channel_id}",
    response_model=ChatChannelResponse,
    summary="Cập nhật cấu hình kênh trò chuyện (Quản trị viên)",
)
async def update_channel(
    channel_id: str,
    request: UpdateChatChannelRequest,
    current_admin: UserResponse = Depends(require_org_admin),
) -> ChatChannelResponse:
    """Cho phép Admin bật/tắt chế độ chỉ Admin gửi tin hoặc cấu hình tự đăng biên bản."""
    return await chat_service.update_channel(current_admin, channel_id, request)


@router.get(
    "/channels/{channel_id}/members",
    response_model=list[ChatChannelMemberResponse],
    summary="Liệt kê thành viên đang thuộc kênh trò chuyện",
)
async def list_channel_members(
    channel_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> list[ChatChannelMemberResponse]:
    """Liệt kê danh sách nhân viên ACTIVE trong kênh kèm trạng thái online."""
    return await chat_service.list_channel_members(current_user, channel_id)


@router.get(
    "/channels/{channel_id}/messages",
    response_model=ChatMessagesPageResponse,
    summary="Lấy lịch sử tin nhắn trong kênh (cursor pagination)",
)
async def list_messages(
    channel_id: str,
    before: str | None = Query(default=None),
    after: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    q: str | None = Query(default=None),
    current_user: UserResponse = Depends(get_active_user),
) -> ChatMessagesPageResponse:
    """Trả về tin nhắn cũ -> mới theo phân trang cursor hoặc từ khóa tìm kiếm."""
    return await chat_service.list_messages(
        current_user,
        channel_id,
        before=before,
        after=after,
        limit=limit,
        query=q,
    )


@router.post(
    "/channels/{channel_id}/messages",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Gửi tin nhắn mới vào kênh",
)
async def send_message(
    channel_id: str,
    request: CreateChatMessageRequest,
    current_user: UserResponse = Depends(get_active_user),
) -> ChatMessageResponse:
    """Lưu tin nhắn và phát realtime tới mọi thành viên đang mở kênh."""
    return await chat_service.send_message(current_user, channel_id, request)


@router.delete(
    "/channels/{channel_id}/messages/{message_id}",
    response_model=ChatMessageResponse,
    summary="Thu hồi tin nhắn (người gửi hoặc Quản trị viên)",
)
async def delete_message(
    channel_id: str,
    message_id: str,
    current_user: UserResponse = Depends(get_active_user),
) -> ChatMessageResponse:
    """Xóa mềm tin nhắn và phát thông báo cập nhật realtime tới toàn kênh."""
    return await chat_service.delete_message(current_user, channel_id, message_id)


@router.post(
    "/channels/{channel_id}/read",
    response_model=MarkChannelReadResponse,
    summary="Đánh dấu đã đọc tin nhắn trong kênh",
)
async def mark_read(
    channel_id: str,
    request: MarkChannelReadRequest | None = None,
    current_user: UserResponse = Depends(get_active_user),
) -> MarkChannelReadResponse:
    """Cập nhật trạng thái đã đọc của người dùng cho kênh."""
    return await chat_service.mark_read(
        current_user,
        channel_id,
        last_read_message_id=request.last_read_message_id if request else None,
    )


@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket, token: str | None = Query(default=None)) -> None:
    """Kết nối WebSocket realtime cho toàn bộ kênh trò chuyện mà người dùng được quyền truy cập."""
    origin = websocket.headers.get("origin")
    if origin and origin not in settings.web_origins:
        await websocket.close(code=4403)
        return
    await websocket.accept()

    conn = None
    writer: asyncio.Task[None] | None = None
    try:
        raw_token = token
        if not raw_token:
            hello = await asyncio.wait_for(websocket.receive_json(), timeout=5.0)
            if hello.get("type") != "auth" or not isinstance(hello.get("token"), str):
                await websocket.close(code=4401)
                return
            raw_token = hello["token"]

        try:
            user = await _authenticate_token(raw_token)
            active_user = await get_active_user(user)
        except HTTPException:
            await websocket.close(code=4403)
            return

        allowed_channel_ids = await chat_service.get_allowed_channel_ids(active_user)
        conn = await chat_broker.connect(
            active_user.id,
            active_user.organization_id,
            allowed_channel_ids,
            websocket,
        )
        await websocket.send_json(
            {
                "eventType": "chat.ready",
                "payload": {
                    "userId": active_user.id,
                    "channelIds": sorted(allowed_channel_ids),
                },
            }
        )

        async def send_loop() -> None:
            assert conn is not None
            while True:
                event = await conn.queue.get()
                await websocket.send_json(event)
                if event.get("eventType") == "membership.revoked":
                    await websocket.close(code=4403)
                    return

        writer = asyncio.create_task(send_loop())
        while not conn.closed:
            recv_task = asyncio.create_task(websocket.receive())
            done, _ = await asyncio.wait(
                {recv_task, writer}, timeout=60.0, return_when=asyncio.FIRST_COMPLETED
            )
            if recv_task not in done:
                recv_task.cancel()
                with suppress(asyncio.CancelledError):
                    await recv_task
                if writer in done:
                    break
                # Heartbeat timeout: giữ nhẹ kết nối nhưng vẫn gửi ping kiểm tra
                with suppress(Exception):
                    await websocket.send_json({"eventType": "ping", "payload": {}})
                continue

            message = recv_task.result()
            if message["type"] == "websocket.disconnect":
                break
            raw_text = message.get("text")
            if not raw_text:
                continue
            try:
                frame = json.loads(raw_text)
            except json.JSONDecodeError:
                continue
            frame_type = frame.get("type")
            if frame_type == "ping":
                await websocket.send_json({"eventType": "pong", "payload": {}})
            elif frame_type == "typing":
                target_channel = str(frame.get("channelId") or "")
                if target_channel and target_channel in conn.channel_ids:
                    await chat_broker.publish_channel_event(
                        target_channel,
                        "typing.started",
                        {
                            "channelId": target_channel,
                            "userId": active_user.id,
                            "displayName": active_user.display_name,
                        },
                    )
    except (WebSocketDisconnect, TimeoutError):
        pass
    finally:
        if writer is not None and not writer.done():
            writer.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await writer
        if conn is not None:
            await chat_broker.disconnect(conn)
        with suppress(Exception):
            await websocket.close()
