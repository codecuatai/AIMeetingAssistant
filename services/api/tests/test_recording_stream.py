import asyncio
import struct
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from api.routes import recording_stream as route
from core.config import Settings
from dependencies import meeting_repository
from main import app
from modules.realtime import session as session_module
from modules.realtime.gemini_live import LiveHypothesis, streaming_available


class FakeLive:
    instances = []

    def __init__(self, config):
        self.queue = asyncio.Queue()
        self.frames = []
        self.closed = False
        self.emit_final = True
        self.__class__.instances.append(self)

    async def open(self):
        pass

    async def send_audio(self, pcm):
        self.frames.append(pcm)
        text = "Xin chào" if len(self.frames) == 1 else "Xin chào cuộc họp"
        await self.queue.put(LiveHypothesis(text, False))

    async def end_audio(self):
        if self.emit_final:
            await self.queue.put(LiveHypothesis("Xin chào cuộc họp.", True, 0.0, 0.2))

    async def hypotheses(self):
        while True:
            yield await self.queue.get()

    async def close(self):
        self.closed = True


@pytest.fixture
def live(monkeypatch):
    FakeLive.instances = []
    monkeypatch.setattr(session_module, "GeminiLiveConnection", FakeLive)
    monkeypatch.setattr(
        route,
        "settings",
        Settings().model_copy(
            update={
                "realtime_asr_stop_timeout_seconds": 0.05,
            }
        ),
    )
    with TestClient(app) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "duy.lead@local.dev", "password": "Password123@"},
        )
        assert login.status_code == 200, login.text
        client.headers["Authorization"] = f"Bearer {login.json()['accessToken']}"
        meeting = client.post(
            "/api/v1/meetings",
            json={
                "title": "Streaming test",
                "anchorDatetime": "2026-10-30T10:00:00+07:00",
                "operationalMode": "REALTIME_STREAMING",
            },
        ).json()
        mid = meeting["meetingId"]
        client.post(f"/api/v1/meetings/{mid}/recording/start")
        yield client, mid, str(uuid4())
        client.delete(f"/api/v1/meetings/{mid}")


def start(ws, sid, revision=1):
    ws.send_json(
        {
            "type": "session.start",
            "protocolVersion": 2,
            "sessionId": sid,
            "revision": revision,
            "encoding": "pcm_s16le",
            "sampleRate": 16000,
            "channels": 1,
        }
    )
    return ws.receive_json()


def frame(seq, start_sample):
    return struct.pack("<III", seq, start_sample, 1600) + struct.pack("<1600h", *([1000] * 1600))


def until(ws, event_type):
    for _ in range(30):
        event = ws.receive_json()
        if event["eventType"] == event_type:
            return event
    pytest.fail(f"No {event_type}")


def test_partial_replacement_reconnect_duplicate_and_durable_final(live):
    client, mid, sid = live
    url = f"/api/v1/meetings/{mid}/recording/stream"
    with client.websocket_connect(url) as ws:
        assert start(ws, sid)["eventType"] == "session.ready"
        ws.send_bytes(frame(1, 0))
        first = until(ws, "transcript.partial")
        assert first["payload"]["segment"]["text"] == "Xin chào"
        ws.send_bytes(frame(2, 1600))
        second = until(ws, "transcript.partial")
        assert second["payload"]["segment"]["sourceId"] == first["payload"]["segment"]["sourceId"]
    with client.websocket_connect(url) as ws:
        snapshot = start(ws, sid)["payload"]
        assert snapshot["sequence"] == 2
        assert len(snapshot["segments"]) == 1
        assert snapshot["segments"][0]["text"] == "Xin chào cuộc họp"
        ws.send_bytes(frame(2, 1600))
        assert until(ws, "audio.ack")["payload"]["sequence"] == 2
        assert len(FakeLive.instances[0].frames) == 2
        ws.send_json({"type": "session.stop", "lastSequence": 2, "lastSample": 3200})
        final = until(ws, "transcript.segment.final")["payload"]["segment"]
        assert final["sourceId"] == "s1"
        assert client.get(f"/api/v1/meetings/{mid}/transcript/preview").json()["segments"][0][
            "isFinal"
        ]
        ended = until(ws, "session.finalized")["payload"]
        assert ended["isFinal"] and ended["coverageComplete"]
        assert len(ended["segments"]) == 1
        assert final["timestampSource"] == "provider"


def test_stop_timeout_never_promotes_partial(live):
    client, mid, sid = live
    with client.websocket_connect(f"/api/v1/meetings/{mid}/recording/stream") as ws:
        start(ws, sid)
        FakeLive.instances[0].emit_final = False
        ws.send_bytes(frame(1, 0))
        until(ws, "transcript.partial")
        ws.send_json({"type": "session.stop", "lastSequence": 1, "lastSample": 1600})
        assert until(ws, "session.error")["payload"]["recoverable"] is False
    snapshot = client.get(f"/api/v1/meetings/{mid}/transcript/preview").json()
    assert not snapshot["isFinal"] and not snapshot["coverageComplete"]
    assert not snapshot["segments"][0]["isFinal"]


def test_gap_is_incomplete_and_stale_revision_rejected(live):
    client, mid, sid = live
    url = f"/api/v1/meetings/{mid}/recording/stream"
    with client.websocket_connect(url) as ws:
        assert start(ws, sid, revision=9)["eventType"] == "session.error"
    assert not FakeLive.instances
    with client.websocket_connect(url) as ws:
        start(ws, sid)
        ws.send_bytes(frame(2, 1600))
        assert until(ws, "session.error")
    assert not client.get(f"/api/v1/meetings/{mid}/transcript/preview").json()["coverageComplete"]


def test_other_owner_is_fenced_without_losing_session(live):
    client, mid, sid = live
    url = f"/api/v1/meetings/{mid}/recording/stream"
    with client.websocket_connect(url) as first:
        start(first, sid)
        with client.websocket_connect(url) as other:
            assert start(other, str(uuid4()))["eventType"] == "session.error"
        with client.websocket_connect(url) as resumed:
            assert start(resumed, sid)["eventType"] == "session.ready"
            assert until(first, "session.replaced")
            resumed.send_bytes(frame(1, 0))
            assert until(resumed, "transcript.partial")


def test_snapshot_does_not_leak_mutation_and_local_never_uses_cloud(live):
    client, mid, sid = live
    assert not streaming_available(Settings())
    assert streaming_available(
        Settings().model_copy(update={"ai_mode": "api_key", "gemini_api_keys": ("fake",)})
    )
    meeting_repository.save_recording_preview(mid, 1, {"segments": [{"text": "saved"}]})
    snapshot = meeting_repository.transcript_preview(mid, 1)
    snapshot["segments"][0]["text"] = "changed"
    assert meeting_repository.transcript_preview(mid, 1)["segments"][0]["text"] == "saved"
    assert meeting_repository.save_recording_preview(
        mid, 1, {"protocolVersion": 2, "cursor": 10, "text": "final"}
    )
    assert not meeting_repository.save_recording_preview(
        mid, 1, {"protocolVersion": 2, "cursor": 9, "text": "late"}
    )
    assert not meeting_repository.save_recording_preview(
        mid, 1, {"source": "recording", "text": "legacy"}
    )
    assert meeting_repository.transcript_preview(mid, 1)["text"] == "final"


def test_stale_provider_cannot_write_new_revision(live):
    client, mid, sid = live
    with client.websocket_connect(f"/api/v1/meetings/{mid}/recording/stream") as ws:
        start(ws, sid)
        meeting_repository.get(mid).pipeline_revision = 2
        ws.send_bytes(frame(1, 0))
        until(ws, "session.error")
    assert not meeting_repository.transcript_preview(mid, 2)


def test_rotation_drains_old_provider_and_keeps_sample_timeline(live):
    client, mid, sid = live
    with client.websocket_connect(f"/api/v1/meetings/{mid}/recording/stream") as ws:
        start(ws, sid)
        ws.send_bytes(frame(1, 0))
        until(ws, "transcript.partial")
        # The same signal is produced by a provider GoAway or the rotation timer.
        client.portal.call(FakeLive.instances[0].queue.put, LiveHypothesis("", False, rotate=True))
        first_final = until(ws, "transcript.segment.final")["payload"]["segment"]
        assert first_final["sourceId"] == "s1"
        assert until(ws, "session.rotated")["payload"]["sampleCount"] == 1600
        assert len(FakeLive.instances) == 2 and FakeLive.instances[0].closed
        ws.send_bytes(frame(2, 1600))
        second = until(ws, "transcript.partial")["payload"]["segment"]
        assert second["sourceId"] == "s2"
        assert second["startTime"] == 0.1
        ws.send_json({"type": "session.stop", "lastSequence": 2, "lastSample": 3200})
        final = until(ws, "transcript.segment.final")["payload"]["segment"]
        assert final["startTime"] == 0.1 and final["endTime"] == pytest.approx(0.3)
        assert until(ws, "session.finalized")["payload"]["coverageComplete"]


def test_incomplete_stream_dispatch_creates_explicit_recovery_revision(live, monkeypatch):
    client, mid, _ = live
    meeting_repository.save_recording_preview(
        mid,
        1,
        {
            "protocolVersion": 2,
            "isFinal": False,
            "coverageComplete": False,
            "source": "recording",
            "segments": [{"sourceId": "s1", "text": "saved"}],
        },
    )
    sent = []

    def dispatch(*args, **kwargs):
        sent.append(kwargs)
        return type("Task", (), {"id": "fake-task"})()

    monkeypatch.setattr("celery.Celery.send_task", dispatch)
    response = client.post(f"/api/v1/meetings/{mid}/pipeline")
    assert response.status_code == 202
    assert response.json()["revision"] == 2
    assert sent[0]["args"] == [mid, 2]
    assert meeting_repository.transcript_preview(mid, 1)["segments"][0]["text"] == "saved"


@pytest.mark.asyncio
async def test_simulated_hour_bounds_slow_subscriber_and_rotates_without_frame_loss(monkeypatch):
    from types import SimpleNamespace

    class LongProvider(FakeLive):
        async def send_audio(self, pcm):
            # Do not retain raw frames in this test provider.
            self.count = getattr(self, "count", 0) + 1
            if self.count % 600 == 0:
                await self.queue.put(LiveHypothesis(f"minute {self.count // 600}", True))
            elif self.count % 10 == 0:
                await self.queue.put(LiveHypothesis(f"speech {self.count}", False))

        async def end_audio(self):
            pass  # Every forced rotation is exactly at a previously finalized boundary.

    class Service:
        latest = None

        async def get(self, mid):
            return SimpleNamespace(pipeline_revision=1, status=SimpleNamespace(value="RECORDING"))

        async def save_recording_preview(self, mid, snapshot, **kwargs):
            self.latest = snapshot
            return True

    monkeypatch.setattr(session_module, "GeminiLiveConnection", LongProvider)
    service = Service()
    config = Settings()
    session = session_module.RecordingSession("meeting", 1, str(uuid4()), service, config)
    await session.open()
    session.queue = asyncio.Queue(maxsize=128)  # Deliberately never consumed.
    pcm = bytes(3200)
    rotations = 0
    try:
        for sequence in range(1, 36001):
            await session.accept_frame(
                struct.pack("<III", sequence, (sequence - 1) * 1600, 1600) + pcm
            )
            if sequence % 10 == 0:
                await asyncio.sleep(0)
            if sequence % 4800 == 0:
                previous_provider = session.provider
                session.rotation_requested.set()
                for _ in range(100):
                    await asyncio.sleep(0)
                    if session.provider is not previous_provider:
                        break
                assert session.provider is not previous_provider
                rotations += 1
        await asyncio.sleep(0)
        await session.finish(36000, 57_600_000)
        assert service.latest["coverageComplete"]
        assert service.latest["sampleCount"] == 57_600_000
        assert len(service.latest["segments"]) == 60
        assert [row["sourceId"] for row in service.latest["segments"]] == [
            f"s{i}" for i in range(1, 61)
        ]
        assert session.queue.qsize() <= 128
        assert rotations == 7
    finally:
        await session.close_provider()
