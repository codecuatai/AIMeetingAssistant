"""Nghiệp vụ xử lý mẫu giọng nói, tính centroid và quản lý danh bạ nhân viên."""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import uuid4

import numpy as np

from core.config import Settings
from infrastructure.object_storage.storage import ObjectStorage
from modules.realtime.speaker_tracker import build_http_embedder
from modules.voice_profiles.audio import (
    MODEL_NAME,
    TARGET_SAMPLE_RATE,
    InvalidVoiceSampleError,
    compute_centroid_and_check_consistency,
    decode_to_pcm16_mono_16k,
    extract_voiced_pcm16,
    merge_weighted_centroids,
    pack_wav_pcm16,
    slice_embedding_windows,
)
from modules.voice_profiles.models import (
    EnrolledVoiceProfile,
    VoiceProfileRecord,
    VoiceProfileStatus,
    VoiceSampleRecord,
)
from modules.voice_profiles.repository import VoiceProfileRepository

EmbedFn = Callable[[bytes, int], Awaitable[list[float] | None]]


class VoiceProfileNotFound(KeyError):
    """Không tìm thấy hồ sơ giọng nói hoặc mẫu thu âm."""


class VoiceEmbedderUnavailable(RuntimeError):
    """Dịch vụ trích xuất đặc trưng giọng nói chưa sẵn sàng."""


class VoiceProfileService:
    """Điều phối chuẩn hóa âm thanh, gọi WeSpeaker và lưu trữ hồ sơ giọng nói."""

    def __init__(
        self,
        repository: VoiceProfileRepository,
        object_storage: ObjectStorage,
        settings: Settings,
        *,
        embedder: EmbedFn | None = None,
    ) -> None:
        self.repository = repository
        self.object_storage = object_storage
        self.settings = settings
        self._embedder = embedder

    def _get_embedder(self) -> EmbedFn:
        if self._embedder is not None:
            return self._embedder
        url = self.settings.realtime_speaker_embed_url.strip()
        if not url:
            raise VoiceEmbedderUnavailable(
                "Chưa cấu hình REALTIME_SPEAKER_EMBED_URL để trích xuất giọng nói."
            )
        embedder = build_http_embedder(
            url,
            timeout_seconds=max(5.0, float(self.settings.realtime_speaker_embed_timeout_seconds)),
        )
        if embedder is None:
            raise VoiceEmbedderUnavailable("Không thể khởi tạo client trích xuất giọng nói.")
        return embedder

    async def _process_sample_audio(
        self,
        payload: bytes,
        *,
        min_seconds: float | None = None,
    ) -> tuple[bytes, float, float, list[float]]:
        pcm16 = decode_to_pcm16_mono_16k(payload)
        voiced_pcm16, duration_seconds, rms = extract_voiced_pcm16(pcm16, TARGET_SAMPLE_RATE)
        windows = slice_embedding_windows(
            voiced_pcm16,
            duration_seconds,
            rms,
            sample_rate=TARGET_SAMPLE_RATE,
            min_seconds=min_seconds if min_seconds is not None else self.settings.voice_enroll_min_seconds,
        )
        embedder = self._get_embedder()
        window_embeddings: list[list[float]] = []
        for win in windows:
            vec = await embedder(win, TARGET_SAMPLE_RATE)
            if vec is None:
                raise VoiceEmbedderUnavailable(
                    "Dịch vụ trích xuất đặc trưng giọng nói (WeSpeaker) tạm thời chưa sẵn sàng hoặc đang khởi động."
                )
            window_embeddings.append(vec)
        centroid = compute_centroid_and_check_consistency(window_embeddings)
        clean_wav = pack_wav_pcm16(voiced_pcm16, TARGET_SAMPLE_RATE)
        return clean_wav, duration_seconds, rms, centroid

    async def enroll_audio(
        self,
        payload: bytes,
        *,
        suggested_name: str | None = None,
        department: str | None = None,
        user_id: str | None = None,
        activate_immediately: bool = False,
        organization_id: str = "",
        created_by: str | None = None,
        source_meeting_id: str | None = None,
        source_speaker_label: str | None = None,
        min_seconds: float | None = None,
    ) -> VoiceProfileRecord:
        clean_wav, duration_seconds, rms, centroid = await self._process_sample_audio(
            payload, min_seconds=min_seconds
        )
        clean_name = (suggested_name or "").strip() or None
        clean_department = (department or "").strip() or None
        clean_user_id = (user_id or "").strip() or None
        status: VoiceProfileStatus = (
            "ACTIVE" if activate_immediately and clean_name else "PENDING_REVIEW"
        )
        now = datetime.now(UTC)
        profile_id = str(uuid4())
        sample_id = str(uuid4())
        object_key = f"voice-profiles/{profile_id}/{sample_id}.wav"
        self.object_storage.put(object_key, clean_wav, content_type="audio/wav")

        sample = VoiceSampleRecord(
            sample_id=sample_id,
            voice_profile_id=profile_id,
            object_key=object_key,
            content_type="audio/wav",
            byte_size=len(clean_wav),
            sha256=hashlib.sha256(clean_wav).hexdigest(),
            duration_seconds=round(duration_seconds, 3),
            rms=round(rms, 6),
            embedding=centroid,
            source_meeting_id=source_meeting_id,
            source_speaker_label=source_speaker_label,
            created_by=created_by,
            created_at=now,
        )
        profile = VoiceProfileRecord(
            profile_id=profile_id,
            organization_id=organization_id,
            user_id=clean_user_id,
            display_name=clean_name,
            department=clean_department,
            status=status,
            embedding_model=MODEL_NAME,
            embedding_dim=len(centroid),
            centroid_embedding=centroid,
            sample_count=1,
            total_duration_seconds=round(duration_seconds, 3),
            created_by=created_by,
            reviewed_by=created_by if status == "ACTIVE" else None,
            reviewed_at=now if status == "ACTIVE" else None,
            created_at=now,
            updated_at=now,
            samples=[sample],
        )
        try:
            return await self.repository.create_profile(profile, sample)
        except Exception:
            self.object_storage.delete(object_key)
            raise

    async def list_profiles(
        self,
        *,
        status: VoiceProfileStatus | None = None,
        search: str | None = None,
    ) -> list[VoiceProfileRecord]:
        return await self.repository.list_profiles(status=status, search=search)

    async def list_active_enrolled(self) -> list[EnrolledVoiceProfile]:
        return await self.repository.list_active_enrolled()

    async def get_profile(self, profile_id: str) -> VoiceProfileRecord:
        record = await self.repository.get_profile(profile_id)
        if record is None:
            raise VoiceProfileNotFound(profile_id)
        return record

    async def update_profile(
        self,
        profile_id: str,
        *,
        display_name: str | None = None,
        department: str | None = None,
        user_id: str | None = None,
        status: VoiceProfileStatus | None = None,
        reviewed_by: str | None = None,
    ) -> VoiceProfileRecord:
        existing = await self.get_profile(profile_id)
        effective_name = (
            display_name.strip() if display_name is not None else existing.display_name
        )
        target_status = status or existing.status
        if target_status == "ACTIVE" and not (effective_name or "").strip():
            raise InvalidVoiceSampleError(
                "Cần nhập tên nhân viên (displayName) trước khi kích hoạt hồ sơ giọng nói."
            )
        reviewed_at = datetime.now(UTC) if status == "ACTIVE" else None
        updated = await self.repository.update_profile(
            profile_id,
            display_name=display_name,
            department=department,
            user_id=user_id,
            status=status,
            reviewed_by=reviewed_by if status == "ACTIVE" else None,
            reviewed_at=reviewed_at,
        )
        if updated is None:
            raise VoiceProfileNotFound(profile_id)
        return updated

    async def add_sample_audio(
        self,
        profile_id: str,
        payload: bytes,
        *,
        created_by: str | None = None,
        source_meeting_id: str | None = None,
        source_speaker_label: str | None = None,
        min_seconds: float | None = None,
    ) -> VoiceProfileRecord:
        existing = await self.get_profile(profile_id)
        clean_wav, duration_seconds, rms, sample_embedding = await self._process_sample_audio(
            payload, min_seconds=min_seconds
        )
        weighted_inputs = [
            (sample.embedding, sample.duration_seconds) for sample in existing.samples
        ]
        weighted_inputs.append((sample_embedding, duration_seconds))
        new_centroid, total_duration = merge_weighted_centroids(weighted_inputs)

        sample_id = str(uuid4())
        object_key = f"voice-profiles/{profile_id}/{sample_id}.wav"
        self.object_storage.put(object_key, clean_wav, content_type="audio/wav")
        sample = VoiceSampleRecord(
            sample_id=sample_id,
            voice_profile_id=profile_id,
            object_key=object_key,
            content_type="audio/wav",
            byte_size=len(clean_wav),
            sha256=hashlib.sha256(clean_wav).hexdigest(),
            duration_seconds=round(duration_seconds, 3),
            rms=round(rms, 6),
            embedding=sample_embedding,
            source_meeting_id=source_meeting_id,
            source_speaker_label=source_speaker_label,
            created_by=created_by,
            created_at=datetime.now(UTC),
        )
        try:
            updated = await self.repository.add_sample(
                profile_id,
                sample,
                new_centroid=new_centroid,
                total_duration_seconds=round(total_duration, 3),
            )
            if updated is None:
                raise VoiceProfileNotFound(profile_id)
            return updated
        except Exception:
            self.object_storage.delete(object_key)
            raise

    async def delete_sample(self, profile_id: str, sample_id: str) -> VoiceProfileRecord:
        existing = await self.get_profile(profile_id)
        target = next((s for s in existing.samples if s.sample_id == sample_id), None)
        if target is None:
            raise VoiceProfileNotFound(sample_id)
        remaining = [s for s in existing.samples if s.sample_id != sample_id]
        if not remaining:
            raise InvalidVoiceSampleError(
                "Không thể xóa mẫu cuối cùng. Nếu không sử dụng nữa, hãy xóa toàn bộ hồ sơ."
            )
        new_centroid, total_duration = merge_weighted_centroids(
            [(s.embedding, s.duration_seconds) for s in remaining]
        )
        updated = await self.repository.delete_sample(
            profile_id,
            sample_id,
            new_centroid=new_centroid,
            total_duration_seconds=round(total_duration, 3),
        )
        if updated is None:
            raise VoiceProfileNotFound(sample_id)
        try:
            self.object_storage.delete(target.object_key)
        except Exception:
            pass
        return updated

    async def delete_profile(self, profile_id: str) -> None:
        keys = await self.repository.delete_profile(profile_id)
        if keys is None:
            raise VoiceProfileNotFound(profile_id)
        for key in keys:
            try:
                self.object_storage.delete(key)
            except Exception:
                pass

    async def get_sample_audio(self, profile_id: str, sample_id: str) -> tuple[bytes, str]:
        profile = await self.get_profile(profile_id)
        sample = next((s for s in profile.samples if s.sample_id == sample_id), None)
        if sample is None:
            raise VoiceProfileNotFound(sample_id)
        data = self.object_storage.get(sample.object_key)
        return data, sample.content_type

    async def enroll_from_meeting_audio(
        self,
        meeting_id: str,
        speaker_label: str,
        audio_bytes: bytes,
        utterances: list[dict[str, object]],
        *,
        voice_profile_id: str | None = None,
        display_name: str | None = None,
        department: str | None = None,
        activate_immediately: bool = True,
        source_ids: list[str] | None = None,
        created_by: str | None = None,
    ) -> VoiceProfileRecord:
        """Trích xuất âm thanh của một speaker trong cuộc họp và lưu thành mẫu giọng."""
        pcm16 = decode_to_pcm16_mono_16k(audio_bytes)
        samples = np.frombuffer(pcm16, dtype="<i2")
        selected = [
            row
            for row in utterances
            if row.get("speakerLabel") == speaker_label
            and (not source_ids or str(row.get("sourceId")) in source_ids)
        ]
        if not selected:
            raise InvalidVoiceSampleError(
                f"Không tìm thấy lượt nói nào cho nhãn {speaker_label} trong cuộc họp."
            )

        slices: list[np.ndarray] = []
        max_samples = 20 * TARGET_SAMPLE_RATE
        collected = 0
        # Ưu tiên các đoạn thoại rõ, dài trước
        ordered = sorted(
            selected,
            key=lambda r: float(r.get("endTime", 0)) - float(r.get("startTime", 0)),
            reverse=True,
        )
        for row in ordered:
            start_idx = max(0, round(float(row["startTime"]) * TARGET_SAMPLE_RATE))
            end_idx = min(len(samples), round(float(row["endTime"]) * TARGET_SAMPLE_RATE))
            if end_idx - start_idx < int(0.8 * TARGET_SAMPLE_RATE):
                continue
            chunk = samples[start_idx:end_idx]
            slices.append(chunk)
            collected += len(chunk)
            if collected >= max_samples:
                break

        if not slices:
            raise InvalidVoiceSampleError(
                "Các câu nói của người này trong cuộc họp quá ngắn để trích xuất giọng mẫu."
            )
        combined_wav = pack_wav_pcm16(np.concatenate(slices).astype("<i2").tobytes(), TARGET_SAMPLE_RATE)
        min_meeting_seconds = min(2.0, float(self.settings.voice_enroll_min_seconds))
        if voice_profile_id:
            return await self.add_sample_audio(
                voice_profile_id,
                combined_wav,
                created_by=created_by,
                source_meeting_id=meeting_id,
                source_speaker_label=speaker_label,
                min_seconds=min_meeting_seconds,
            )
        return await self.enroll_audio(
            combined_wav,
            suggested_name=display_name,
            department=department,
            activate_immediately=activate_immediately,
            created_by=created_by,
            source_meeting_id=meeting_id,
            source_speaker_label=speaker_label,
            min_seconds=min_meeting_seconds,
        )
