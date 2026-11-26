"""One streaming owner per meeting/revision; durable snapshots survive socket loss.

The pilot uses one API process. A browser can reconnect to its live provider
session within the grace period. A process/provider loss is explicitly incomplete
and recovered from ORIGINAL_MEDIA, never promoted from a partial hypothesis.
"""

from __future__ import annotations

import asyncio
import copy
import struct
import time
from contextlib import suppress
from typing import Any

from core.config import Settings
from modules.meetings.service import MeetingApplicationService
from modules.realtime.gemini_live import GeminiLiveConnection, LiveAsrError
from modules.realtime.speaker_tracker import (
    EnrolledVoiceProfile,
    OnlineSpeakerTracker,
    SpeakerDecision,
    build_http_embedder,
)

SAMPLE_RATE = 16_000
FRAME_HEADER = struct.Struct("<III")
MAX_RING_SAMPLES = 120 * SAMPLE_RATE


class RecordingSession:
    def __init__(
        self,
        meeting_id: str,
        revision: int,
        session_id: str,
        service: MeetingApplicationService,
        config: Settings,
        enrolled_profiles: list[EnrolledVoiceProfile] | None = None,
    ) -> None:
        self.meeting_id, self.revision, self.session_id = meeting_id, revision, session_id
        self.service, self.config = service, config
        self.provider = GeminiLiveConnection(config)
        self.sequence = 0
        self.samples = 0
        self.cursor = 0
        self.segments: list[dict[str, Any]] = []
        self.partial: dict[str, Any] | None = None
        self.finalized = False
        self.failed = False
        self.stopping = False
        self.last_voice_sample = 0
        self.final_voice_sample = 0
        self.segment_start = 0.0
        self.last_snapshot_at = 0.0
        self.last_guard_at = 0.0
        self.final_received = asyncio.Event()
        self.stop_lock = asyncio.Lock()
        self.audio_lock = asyncio.Lock()
        self.rotation_requested = asyncio.Event()
        self.rotation_task: asyncio.Task[None] | None = None
        self.stream_sample_offset = 0
        self.queue: asyncio.Queue[dict[str, Any]] | None = None
        self.owner = 0
        self.reader: asyncio.Task[None] | None = None
        self.expiry: asyncio.Task[None] | None = None
        self.error_message: str | None = None
        self.pcm_ring = bytearray()
        self.ring_start_sample = 0
        self.speaker_tasks: set[asyncio.Task[None]] = set()
        self.speaker_tracker: OnlineSpeakerTracker | None = (
            OnlineSpeakerTracker(
                sample_rate=SAMPLE_RATE,
                embedder=build_http_embedder(
                    config.realtime_speaker_embed_url,
                    config.realtime_speaker_embed_timeout_seconds,
                ),
                enrolled_profiles=list(enrolled_profiles or ()),
                match_threshold=getattr(config, "voiceprint_match_threshold", 0.50),
                match_margin=getattr(config, "voiceprint_match_margin", 0.08),
            )
            if config.realtime_speaker_diarization_enabled
            else None
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "protocolVersion": 2,
            "sessionId": self.session_id,
            "revision": self.revision,
            "asrProvider": "gemini_live",
            "asrModel": self.config.realtime_asr_model,
            "cursor": self.cursor,
            "sequence": self.sequence,
            "sampleCount": self.samples,
            "source": "recording",
            "endSeconds": self.samples / SAMPLE_RATE,
            "text": " ".join(row["text"] for row in self.segments),
            "segments": [*self.segments, *([self.partial] if self.partial else [])],
            "isFinal": self.finalized,
            "liveSpeakerDiarized": any(
                row.get("speakerLabel") not in (None, "", "SPEAKER_UNKNOWN") for row in self.segments
            ),
            "speakerChangeDetected": bool(
                self.speaker_tracker.speaker_change_detected if self.speaker_tracker else False
            ),
            "coverageComplete": self.finalized and not self.failed,
            "processingStatus": (
                "FAILED"
                if self.failed
                else "FINALIZING"
                if self.stopping
                else "RUNNING"
                if self.samples and not self.finalized
                else "IDLE"
            ),
            "error": self.error_message,
        }

    async def persist(self) -> None:
        saved = await self.service.save_recording_preview(
            self.meeting_id,
            copy.deepcopy(self.snapshot()),
            expected_revision=self.revision,
        )
        if not saved:
            raise LiveAsrError("Cuộc họp đã chuyển phiên hoặc bắt đầu xử lý; đã đóng luồng cũ.")
        self.last_snapshot_at = time.monotonic()

    def emit(self, event_type: str, **payload: Any) -> None:
        if self.queue is None:
            return
        event = {
            "eventType": event_type,
            "sessionId": self.session_id,
            "pipelineRevision": self.revision,
            "cursor": self.cursor,
            "payload": payload,
        }
        if self.queue.full():
            # Discard queued partials/acks by replacing them with a complete snapshot.
            # Committed finals remain recoverable from that snapshot, including after refresh.
            while not self.queue.empty():
                self.queue.get_nowait()
            self.queue.put_nowait(
                {
                    "eventType": "session.snapshot",
                    "sessionId": self.session_id,
                    "pipelineRevision": self.revision,
                    "cursor": self.cursor,
                    "payload": self.snapshot(),
                }
            )
        self.queue.put_nowait(event)

    async def open(self) -> None:
        await self.provider.open()
        await self.persist()
        self.reader = asyncio.create_task(self.read_provider())
        self.rotation_task = asyncio.create_task(self.rotate_periodically())

    def record_channel_activity(
        self, start_sample: int, end_sample: int, mic_rms: float, remote_rms: float
    ) -> None:
        if self.speaker_tracker is not None:
            self.speaker_tracker.record_channel_activity(start_sample, end_sample, mic_rms, remote_rms)

    def slice_pcm(self, start_sec: float, end_sec: float) -> bytes | None:
        if end_sec <= start_sec:
            return None
        abs_start = max(self.ring_start_sample, round(start_sec * SAMPLE_RATE))
        abs_end = min(self.samples, round(end_sec * SAMPLE_RATE))
        if abs_end - abs_start < int(0.25 * SAMPLE_RATE):
            return None
        byte_start = (abs_start - self.ring_start_sample) * 2
        byte_end = (abs_end - self.ring_start_sample) * 2
        if byte_start < 0 or byte_end > len(self.pcm_ring) or byte_end <= byte_start:
            return None
        return bytes(self.pcm_ring[byte_start:byte_end])

    def _spawn_speaker_task(self, coro: Any) -> None:
        task: asyncio.Task[None] = asyncio.create_task(coro)
        self.speaker_tasks.add(task)
        task.add_done_callback(self.speaker_tasks.discard)

    def _find_segment(self, source_id: str) -> dict[str, Any] | None:
        if self.partial and self.partial.get("sourceId") == source_id:
            return self.partial
        for row in reversed(self.segments):
            if row.get("sourceId") == source_id:
                return row
        return None

    async def _apply_speaker_decision(self, source_id: str, decision: SpeakerDecision) -> None:
        if self.failed:
            return
        updated_targets: list[dict[str, Any]] = []
        row = self._find_segment(source_id)
        if row is not None:
            already_settled = (
                bool(row.get("isFinal"))
                and not bool(row.get("isSpeakerProvisional"))
                and row.get("speakerLabel") not in (None, "", "SPEAKER_UNKNOWN")
            )
            if not (decision.provisional and already_settled):
                prev_label = row.get("speakerLabel")
                prev_prov = bool(row.get("isSpeakerProvisional"))
                prev_name = row.get("speakerDisplayName")
                prev_user = row.get("speakerUserId")
                if (
                    prev_label != decision.speaker_label
                    or prev_prov != decision.provisional
                    or prev_name != decision.display_name
                    or prev_user != decision.user_id
                ):
                    row["speakerLabel"] = decision.speaker_label
                    row["isSpeakerProvisional"] = decision.provisional
                    row["speakerRevision"] = int(row.get("speakerRevision") or 0) + 1
                    if decision.display_name is not None:
                        row["speakerDisplayName"] = decision.display_name
                        row["speakerUserId"] = decision.user_id
                        row["identitySource"] = decision.identity_source
                        row["matchScore"] = decision.match_score
                    elif prev_label != decision.speaker_label:
                        row["speakerDisplayName"] = None
                        row["speakerUserId"] = None
                        row["identitySource"] = None
                        row["matchScore"] = None
                    updated_targets.append(dict(row))
        if decision.retroactive_source_id and decision.retroactive_label:
            retro = self._find_segment(decision.retroactive_source_id)
            if retro is not None and (
                retro.get("speakerLabel") != decision.retroactive_label
                or retro.get("speakerDisplayName") != decision.display_name
            ):
                retro["speakerLabel"] = decision.retroactive_label
                retro["isSpeakerProvisional"] = False
                retro["speakerRevision"] = int(retro.get("speakerRevision") or 0) + 1
                retro["speakerDisplayName"] = decision.display_name
                retro["speakerUserId"] = decision.user_id
                retro["identitySource"] = decision.identity_source
                retro["matchScore"] = decision.match_score
                updated_targets.append(dict(retro))
        if not updated_targets:
            return
        self.cursor += 1
        for item in updated_targets:
            self.emit("transcript.speaker.updated", segment=item)
        if any(item.get("isFinal") for item in updated_targets) or (
            time.monotonic() - self.last_snapshot_at >= 2
        ):
            with suppress(Exception):
                await self.persist()

    async def _run_partial_speaker(self, source_id: str, start: float, end: float) -> None:
        if self.speaker_tracker is None:
            return
        decision = await self.speaker_tracker.classify_partial(
            source_id, start, end, self.slice_pcm
        )
        if decision is not None:
            await self._apply_speaker_decision(source_id, decision)

    async def _run_final_speaker(self, source_id: str, start: float, end: float) -> None:
        if self.speaker_tracker is None:
            return
        decision = await self.speaker_tracker.classify_final(
            source_id, start, end, self.slice_pcm
        )
        if decision is not None:
            await self._apply_speaker_decision(source_id, decision)

    async def read_provider(self) -> None:
        try:
            async for hypothesis in self.provider.hypotheses():
                if self.failed or self.finalized:
                    return
                if hypothesis.rotate:
                    self.rotation_requested.set()
                    continue
                text = hypothesis.text
                self.cursor += 1
                # Use the repository's evidence IDs from the first live hypothesis.
                source_id = f"s{len(self.segments) + 1}"
                offset = self.stream_sample_offset / SAMPLE_RATE
                start = (
                    offset + hypothesis.start
                    if hypothesis.start is not None
                    else self.segment_start
                )
                end = (
                    offset + hypothesis.end
                    if hypothesis.end is not None
                    else self.samples / SAMPLE_RATE
                )
                end = max(start, end)
                # Giữ lại nhãn đã đoán trên partial của cùng sourceId để tránh chớp nháy UI.
                inherited_speaker = "SPEAKER_UNKNOWN"
                inherited_provisional = False
                inherited_display_name: str | None = None
                inherited_user_id: str | None = None
                inherited_identity_source: str | None = None
                inherited_match_score: float | None = None
                if self.partial and self.partial.get("sourceId") == source_id:
                    inherited_speaker = str(self.partial.get("speakerLabel") or "SPEAKER_UNKNOWN")
                    inherited_provisional = bool(self.partial.get("isSpeakerProvisional"))
                    inherited_display_name = self.partial.get("speakerDisplayName")
                    inherited_user_id = self.partial.get("speakerUserId")
                    inherited_identity_source = self.partial.get("identitySource")
                    inherited_match_score = self.partial.get("matchScore")
                row: dict[str, Any] = {
                    "sourceId": source_id,
                    "text": text,
                    "startTime": start,
                    "endTime": end,
                    "speakerLabel": inherited_speaker,
                    "speakerDisplayName": inherited_display_name,
                    "speakerUserId": inherited_user_id,
                    "identitySource": inherited_identity_source,
                    "matchScore": inherited_match_score,
                    "isSpeakerProvisional": inherited_provisional,
                    "speakerRevision": int(self.partial.get("speakerRevision") or 0)
                    if self.partial and self.partial.get("sourceId") == source_id
                    else 0,
                    "isFinal": hypothesis.final,
                    "segmentRevision": self.cursor,
                    "timestampSource": "provider"
                    if hypothesis.start is not None and hypothesis.end is not None
                    else "capture_approximate",
                }
                if hypothesis.final:
                    if text:
                        self.segments.append(row)
                    self.partial = None
                    self.segment_start = max(start, end)
                    self.final_voice_sample = self.last_voice_sample
                    await self.persist()  # A final is never emitted before durable commit.
                    self.emit("transcript.segment.final", segment=row)
                    self.final_received.set()
                    if text and self.speaker_tracker is not None:
                        self._spawn_speaker_task(self._run_final_speaker(source_id, start, end))
                else:
                    if self.partial and self.partial["text"] == text:
                        continue
                    self.partial = row if text else None
                    self.emit("transcript.partial", segment=row)
                    if (
                        text
                        and self.speaker_tracker is not None
                        and self.speaker_tracker.should_classify_partial(source_id, start, end)
                    ):
                        self._spawn_speaker_task(self._run_partial_speaker(source_id, start, end))
                    if time.monotonic() - self.last_snapshot_at >= 2:
                        await self.persist()
        except asyncio.CancelledError:
            raise
        except Exception:
            if not self.finalized and not self.failed:
                await self.fail(
                    "ASR streaming bị gián đoạn. Bản thu đầy đủ sẽ được xử lý sau khi dừng."
                )

    async def accept_frame(self, payload: bytes) -> None:
        async with self.audio_lock:
            await self._accept_frame(payload)

    async def _accept_frame(self, payload: bytes) -> None:
        if self.failed or self.stopping or self.finalized:
            raise LiveAsrError("Phiên streaming không còn nhận audio.")
        if len(payload) < FRAME_HEADER.size:
            raise LiveAsrError("Audio frame không hợp lệ.")
        sequence, start, count = FRAME_HEADER.unpack_from(payload)
        pcm = payload[FRAME_HEADER.size :]
        if count < 1 or count > 3200 or len(pcm) != count * 2:
            raise LiveAsrError("Sai kích thước audio frame.")
        if sequence <= self.sequence:
            self.emit("audio.ack", sequence=self.sequence, sampleCount=self.samples)
            return
        if sequence != self.sequence + 1 or start != self.samples:
            raise LiveAsrError("Thiếu audio frame; cần kết nối lại từ mốc đã xác nhận.")
        # Reject stale owners/revisions even when a client keeps its socket open.
        if time.monotonic() - self.last_guard_at >= 2.0:
            record = await self.service.get(self.meeting_id)
            if record.pipeline_revision != self.revision or record.status.value != "RECORDING":
                raise LiveAsrError("Cuộc họp không còn trong phiên ghi này.")
            self.last_guard_at = time.monotonic()
        await asyncio.wait_for(self.provider.send_audio(pcm), 3)
        self.sequence, self.samples = sequence, start + count
        if self.speaker_tracker is not None:
            self.pcm_ring.extend(pcm)
            excess_samples = (len(self.pcm_ring) // 2) - MAX_RING_SAMPLES
            if excess_samples > 0:
                del self.pcm_ring[: excess_samples * 2]
                self.ring_start_sample += excess_samples
        # RMS only tracks whether a tail needs draining. It never discards audio.
        samples = struct.unpack(f"<{count}h", pcm)
        if sum(value * value for value in samples) / count > 250 * 250:
            self.last_voice_sample = self.samples
        self.emit("audio.ack", sequence=self.sequence, sampleCount=self.samples)

    async def finish(self, last_sequence: int, last_sample: int) -> None:
        async with self.stop_lock, self.audio_lock:
            if self.finalized or self.failed:
                self.emit("session.finalized", **self.snapshot())
                return
            if self.sequence != last_sequence or self.samples != last_sample:
                raise LiveAsrError("Chưa nhận đủ audio cuối phiên.")
            self.stopping = True
            self.final_received.clear()
            await self.provider.end_audio()
            try:
                # Transcribe-only Gemini does not emit conversational turnComplete.
                # Await an authoritative final for a voiced/pending tail, never invent
                # final text by copying the last partial on a timer.
                if self.partial or self.last_voice_sample > self.final_voice_sample:
                    await asyncio.wait_for(
                        self.final_received.wait(), self.config.realtime_asr_stop_timeout_seconds
                    )
                if self.partial:
                    raise TimeoutError
                pending_speakers = list(self.speaker_tasks)
                if pending_speakers:
                    with suppress(Exception):
                        await asyncio.wait(pending_speakers, timeout=0.6)
                self.finalized = True
                self.stopping = False
                self.cursor += 1
                await self.persist()
                self.emit("session.finalized", **self.snapshot())
            except TimeoutError:
                await self.fail(
                    "Chưa chốt được phần lời nói cuối. Bản thu đầy đủ sẽ được xử lý sau khi dừng."
                )
                self.emit("session.finalized", **self.snapshot())
            finally:
                await self.close_provider()

    async def fail(self, message: str) -> None:
        self.failed = True
        self.stopping = False
        self.error_message = message
        self.cursor += 1
        with suppress(Exception):
            await self.persist()
        self.emit("session.error", message=message, recoverable=False)

    async def close_provider(self) -> None:
        for task in list(self.speaker_tasks):
            if task is not asyncio.current_task():
                task.cancel()
        rotation = self.rotation_task
        if rotation is not None and rotation is not asyncio.current_task():
            rotation.cancel()
            with suppress(asyncio.CancelledError):
                await rotation
        reader = self.reader
        if reader is not None and reader is not asyncio.current_task():
            reader.cancel()
            with suppress(asyncio.CancelledError):
                await reader
        await self.provider.close()

    async def rotate_periodically(self) -> None:
        """Drain into a fresh provider before its 10-minute transcription limit.

        A new connection is opened while the old one still receives audio. Only
        the short boundary drain blocks frame forwarding; browser/server queues
        keep those frames in their original sample order.
        """
        while not self.failed and not self.finalized:
            try:
                await asyncio.wait_for(
                    self.rotation_requested.wait(), self.config.realtime_asr_rotation_seconds
                )
            except TimeoutError:
                pass
            self.rotation_requested.clear()
            replacement = GeminiLiveConnection(self.config)
            try:
                await replacement.open()
                async with self.audio_lock:
                    if self.failed or self.finalized or self.stopping:
                        await replacement.close()
                        return
                    self.final_received.clear()
                    await self.provider.end_audio()
                    if self.partial or self.last_voice_sample > self.final_voice_sample:
                        await asyncio.wait_for(
                            self.final_received.wait(),
                            self.config.realtime_asr_stop_timeout_seconds,
                        )
                    if self.partial:
                        raise TimeoutError
                    if self.reader:
                        self.reader.cancel()
                        with suppress(asyncio.CancelledError):
                            await self.reader
                    await self.provider.close()
                    self.provider = replacement
                    self.stream_sample_offset = self.samples
                    self.segment_start = self.samples / SAMPLE_RATE
                    self.reader = asyncio.create_task(self.read_provider())
                    self.emit("session.rotated", sampleCount=self.samples)
            except asyncio.CancelledError:
                if self.provider is not replacement:
                    await replacement.close()
                raise
            except Exception:
                await replacement.close()
                await self.fail(
                    "Không chuyển được phiên ASR dài. Bản thu sẽ được hoàn thiện sau khi dừng."
                )
                await self.close_provider()
                return


class RecordingSessions:
    """Process-local owners, with durable checkpoints and bounded reconnect lifetime."""

    def __init__(self) -> None:
        self.sessions: dict[tuple[str, int], RecordingSession] = {}
        self.lock = asyncio.Lock()

    async def acquire(
        self,
        meeting_id: str,
        revision: int,
        session_id: str,
        service: MeetingApplicationService,
        config: Settings,
        *,
        enrolled_profiles: list[EnrolledVoiceProfile] | None = None,
    ) -> RecordingSession:
        async with self.lock:
            key = (meeting_id, revision)
            existing = self.sessions.get(key)
            if existing:
                if existing.session_id != session_id:
                    raise LiveAsrError("Cuộc họp đã có phiên ghi âm khác đang hoạt động.")
                if existing.failed:
                    raise LiveAsrError("Phiên ASR đã gián đoạn; cần hoàn thiện từ bản thu đầy đủ.")
                return existing
            if len(self.sessions) >= config.realtime_asr_max_sessions:
                raise LiveAsrError("Đã đủ phiên realtime đồng thời; hãy thử lại sau.")
            previous = await service.transcript_preview(meeting_id)
            if previous.get("sessionId"):
                raise LiveAsrError(
                    "Phiên ASR trước đã ngắt. Bản thu cần được hoàn tất bằng xử lý file."
                )
            session = RecordingSession(
                meeting_id,
                revision,
                session_id,
                service,
                config,
                enrolled_profiles=enrolled_profiles,
            )
            self.sessions[key] = session
            try:
                await session.open()
            except BaseException:
                self.sessions.pop(key, None)
                await session.close_provider()
                raise
            return session

    def attach(self, session: RecordingSession) -> tuple[int, asyncio.Queue[dict[str, Any]]]:
        if session.expiry:
            session.expiry.cancel()
        # Fence the old browser connection. Its reader and writer must both stop.
        if session.queue is not None:
            while not session.queue.empty():
                session.queue.get_nowait()
            session.queue.put_nowait({"eventType": "session.replaced"})
        session.owner += 1
        session.queue = asyncio.Queue(maxsize=128)
        return session.owner, session.queue

    def detach(self, session: RecordingSession, owner: int) -> None:
        if session.owner != owner:
            return
        session.queue = None

        async def expire() -> None:
            await asyncio.sleep(session.config.realtime_asr_reconnect_seconds)
            if session.queue is None:
                if not session.finalized and not session.failed:
                    await session.fail(
                        "Đã mất kết nối ghi âm. Bản thu cần được xử lý sau khi dừng."
                    )
                await session.close_provider()
                self.sessions.pop((session.meeting_id, session.revision), None)

        session.expiry = asyncio.create_task(expire())

    async def close(self) -> None:
        for session in list(self.sessions.values()):
            if session.expiry:
                session.expiry.cancel()
            if not session.finalized and not session.failed:
                await session.fail("API đang khởi động lại; bản thu cần được xử lý sau khi dừng.")
            await session.close_provider()
        self.sessions.clear()


recording_sessions = RecordingSessions()
