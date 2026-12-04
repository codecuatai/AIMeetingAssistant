"""Theo dõi và đánh số người nói (SPEAKER_01, SPEAKER_02...) theo thời gian thực."""

from __future__ import annotations

import asyncio
import json
import logging
import math
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib import request

logger = logging.getLogger(__name__)

EmbedCallback = Callable[[bytes, int], Awaitable[list[float] | None]]

SAME_SPEAKER_SIMILARITY = 0.42
NEW_SPEAKER_SIMILARITY = 0.30
PROVISIONAL_NEW_SPEAKER_SIMILARITY = 0.28
MIN_FINAL_EMBED_SECONDS = 1.2
MIN_SPAWN_SECONDS = 1.4
MAX_WINDOW_SECONDS = 4.0
DEFAULT_VOICEPRINT_MATCH_THRESHOLD = 0.48
DEFAULT_VOICEPRINT_MATCH_MARGIN = 0.08
LONG_SEGMENT_TAIL_CHECK_SECONDS = 8.0


def _unit_vector(values: list[float] | None) -> list[float] | None:
    if not values:
        return None
    norm = math.sqrt(sum(float(v) * float(v) for v in values))
    if not math.isfinite(norm) or norm <= 0.0:
        return None
    return [float(v) / norm for v in values]


def _cosine(left: list[float], right: list[float]) -> float:
    if len(left) != len(right) or not left:
        return 0.0
    return sum(a * b for a, b in zip(left, right))


@dataclass(frozen=True, slots=True)
class EnrolledVoiceProfile:
    """Hồ sơ voiceprint của nhân viên ACTIVE thuộc đúng doanh nghiệp tạo cuộc họp."""

    user_id: str
    display_name: str
    embedding: list[float]
    department_id: str | None = None


def build_enrolled_profiles(raw_profiles: list[dict[str, object]]) -> list[EnrolledVoiceProfile]:
    """Chuẩn hóa danh sách voiceprint từ DB thành vector đơn vị để so khớp nhanh."""
    profiles: list[EnrolledVoiceProfile] = []
    for item in raw_profiles:
        raw_vec = item.get("embedding")
        if not isinstance(raw_vec, list):
            continue
        unit = _unit_vector([float(x) for x in raw_vec])
        if unit is None:
            continue
        user_id = str(item.get("userId") or item.get("profileId") or "").strip()
        display_name = str(item.get("displayName") or "").strip()
        if not user_id or not display_name:
            continue
        dept = item.get("departmentId")
        profiles.append(
            EnrolledVoiceProfile(
                user_id=user_id,
                display_name=display_name,
                embedding=unit,
                department_id=str(dept) if dept else None,
            )
        )
    return profiles


@dataclass(slots=True)
class _SpeakerProfile:
    label: str
    centroid: list[float]
    weight: float
    turns: int = 1

    def update(self, vector: list[float], duration: float) -> None:
        alpha = min(0.35, max(0.1, duration / (self.weight + duration)))
        blended = [(1.0 - alpha) * c + alpha * v for c, v in zip(self.centroid, vector)]
        unit = _unit_vector(blended)
        if unit is not None:
            self.centroid = unit
            self.weight += duration
        self.turns += 1


@dataclass(slots=True)
class _ChannelWindow:
    start_sample: int
    end_sample: int
    mic_rms: float
    remote_rms: float


@dataclass(slots=True)
class SpeakerDecision:
    speaker_label: str
    provisional: bool = False
    retroactive_source_id: str | None = None
    retroactive_label: str | None = None
    display_name: str | None = None
    user_id: str | None = None
    identity_source: str | None = None
    match_score: float | None = None
    speaker_change_detected: bool = False


def build_http_embedder(embed_url: str, timeout_seconds: float = 1.5) -> EmbedCallback | None:
    url = embed_url.strip().rstrip("/")
    if not url:
        return None
    endpoint = url if url.endswith("/v1/speaker-embedding") else f"{url}/v1/speaker-embedding"

    def _call(pcm: bytes, sample_rate: int) -> list[float] | None:
        req = request.Request(
            endpoint,
            data=pcm,
            method="POST",
            headers={
                "Content-Type": "application/octet-stream",
                "X-Sample-Rate": str(sample_rate),
            },
        )
        with request.urlopen(req, timeout=timeout_seconds) as resp:
            if resp.status != 200:
                return None
            payload = json.loads(resp.read().decode("utf-8"))
        raw = payload.get("embedding")
        if not isinstance(raw, list):
            return None
        return [float(x) for x in raw]

    async def _embed(pcm: bytes, sample_rate: int) -> list[float] | None:
        try:
            return await asyncio.to_thread(_call, pcm, sample_rate)
        except Exception as exc:
            logger.debug("Live speaker embedder skipped: %s", exc)
            return None

    return _embed


def _partial_bucket(duration: float) -> int:
    if duration < 0.9:
        return -1
    if duration < 2.5:
        return 0
    return int(duration // 2.5)


@dataclass
class OnlineSpeakerTracker:
    """Phân cụm người nói 1-based theo thời gian thực và so khớp voiceprint doanh nghiệp."""

    sample_rate: int = 16_000
    embedder: EmbedCallback | None = None
    enrolled_profiles: list[EnrolledVoiceProfile] = field(default_factory=list)
    match_threshold: float = DEFAULT_VOICEPRINT_MATCH_THRESHOLD
    match_margin: float = DEFAULT_VOICEPRINT_MATCH_MARGIN
    profiles: list[_SpeakerProfile] = field(default_factory=list)
    remote_profiles: list[_SpeakerProfile] = field(default_factory=list)
    user_label_map: dict[str, str] = field(default_factory=dict)
    label_identity_map: dict[str, EnrolledVoiceProfile] = field(default_factory=dict)
    channel_windows: deque[_ChannelWindow] = field(default_factory=lambda: deque(maxlen=600))
    has_channel_telemetry: bool = False
    has_remote_activity: bool = False
    last_final_label: str | None = None
    last_final_end: float = -10.0
    last_remote_label: str | None = None
    mic_label: str | None = None
    short_candidate: tuple[str, float, float, str] | None = None  # (sourceId, start, end, prev_label)
    partial_buckets: dict[str, int] = field(default_factory=dict)
    partial_last_label: dict[str, str] = field(default_factory=dict)
    speaker_change_detected: bool = False
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def _next_label(self) -> str:
        taken = (
            {p.label for p in self.profiles}
            | {p.label for p in self.remote_profiles}
            | set(self.user_label_map.values())
            | set(self.label_identity_map.keys())
        )
        if self.mic_label:
            taken.add(self.mic_label)
        idx = 1
        while True:
            candidate = f"SPEAKER_{idx:02d}"
            if candidate not in taken:
                return candidate
            idx += 1

    def _match_enrolled(self, unit: list[float]) -> tuple[EnrolledVoiceProfile, float] | None:
        if not self.enrolled_profiles:
            return None
        scored: list[tuple[EnrolledVoiceProfile, float]] = []
        for profile in self.enrolled_profiles:
            vec = _unit_vector(profile.embedding)
            if vec is None or len(vec) != len(unit):
                continue
            scored.append((profile, _cosine(unit, vec)))
        if not scored:
            return None
        scored.sort(key=lambda item: item[1], reverse=True)
        top_profile, top_score = scored[0]
        second_score = scored[1][1] if len(scored) > 1 else -1.0
        margin = top_score - second_score if len(scored) > 1 else 1.0
        if top_score >= self.match_threshold and margin >= self.match_margin:
            return top_profile, round(float(top_score), 4)
        return None

    def _is_ambiguous_enrolled(self, unit: list[float]) -> bool:
        """Trả về True khi vector giọng gần >= 2 nhân viên với chênh lệch nhỏ hơn margin."""
        if len(self.enrolled_profiles) < 2:
            return False
        scored: list[float] = []
        for profile in self.enrolled_profiles:
            vec = _unit_vector(profile.embedding)
            if vec is None or len(vec) != len(unit):
                continue
            scored.append(_cosine(unit, vec))
        if len(scored) < 2:
            return False
        scored.sort(reverse=True)
        return scored[0] >= self.match_threshold and (scored[0] - scored[1]) < self.match_margin

    def _try_match_cluster_centroid(
        self,
        pool: list[_SpeakerProfile],
        label: str,
    ) -> tuple[EnrolledVoiceProfile, float] | None:
        """Thử đối sánh centroid tích lũy của cụm speaker chưa có tên với danh sách voiceprint."""
        if label in self.label_identity_map or not self.enrolled_profiles:
            return None
        profile = next((p for p in pool if p.label == label), None)
        if profile is None:
            return None
        centroid_match = self._match_enrolled(profile.centroid)
        if centroid_match is None:
            return None
        matched_prof, score = centroid_match
        if matched_prof.user_id in self.user_label_map:
            return None
        self.user_label_map[matched_prof.user_id] = label
        self.label_identity_map[label] = matched_prof
        return matched_prof, score

    def _bind_enrolled_label(
        self,
        profile: EnrolledVoiceProfile,
        unit: list[float],
        duration: float,
        *,
        pool: list[_SpeakerProfile],
        commit: bool,
    ) -> str:
        existing_label = self.user_label_map.get(profile.user_id)
        if existing_label is not None:
            label = existing_label
        else:
            label = self._next_label()
            if commit:
                self.user_label_map[profile.user_id] = label
                self.label_identity_map[label] = profile
        if commit:
            existing_cluster = next((p for p in pool if p.label == label), None)
            if existing_cluster is None:
                pool.append(_SpeakerProfile(label=label, centroid=unit, weight=max(0.5, duration)))
            else:
                existing_cluster.update(unit, duration)
        return label

    def _decision_for_label(
        self,
        label: str,
        *,
        provisional: bool,
        matched: tuple[EnrolledVoiceProfile, float] | None = None,
        retro_id: str | None = None,
        retro_label: str | None = None,
        speaker_change: bool = False,
    ) -> SpeakerDecision:
        if matched is not None:
            prof, score = matched
            return SpeakerDecision(
                speaker_label=label,
                provisional=provisional,
                retroactive_source_id=retro_id,
                retroactive_label=retro_label,
                display_name=prof.display_name,
                user_id=prof.user_id,
                identity_source="AUTO_VOICEPRINT",
                match_score=score,
                speaker_change_detected=speaker_change,
            )
        bound = self.label_identity_map.get(label)
        if bound is not None:
            return SpeakerDecision(
                speaker_label=label,
                provisional=provisional,
                retroactive_source_id=retro_id,
                retroactive_label=retro_label,
                display_name=bound.display_name,
                user_id=bound.user_id,
                identity_source="AUTO_VOICEPRINT",
                match_score=None,
                speaker_change_detected=speaker_change,
            )
        return SpeakerDecision(
            speaker_label=label,
            provisional=provisional,
            retroactive_source_id=retro_id,
            retroactive_label=retro_label,
            speaker_change_detected=speaker_change,
        )

    def record_channel_activity(
        self, start_sample: int, end_sample: int, mic_rms: float, remote_rms: float
    ) -> None:
        if end_sample <= start_sample:
            return
        self.has_channel_telemetry = True
        if remote_rms >= 0.008:
            self.has_remote_activity = True
        self.channel_windows.append(
            _ChannelWindow(
                start_sample=max(0, start_sample),
                end_sample=max(0, end_sample),
                mic_rms=max(0.0, mic_rms),
                remote_rms=max(0.0, remote_rms),
            )
        )

    def dominant_channel(
        self, start_sec: float, end_sec: float
    ) -> Literal["mic", "remote", "mixed", "unknown"]:
        if not self.has_channel_telemetry or not self.channel_windows:
            return "unknown"
        q_start = round(start_sec * self.sample_rate)
        q_end = max(q_start + 1, round(end_sec * self.sample_rate))
        mic_energy = 0.0
        remote_energy = 0.0
        mic_peak = 0.0
        remote_peak = 0.0
        overlap_total = 0
        for win in self.channel_windows:
            overlap = min(q_end, win.end_sample) - max(q_start, win.start_sample)
            if overlap <= 0:
                continue
            overlap_total += overlap
            mic_energy += (win.mic_rms * win.mic_rms) * overlap
            remote_energy += (win.remote_rms * win.remote_rms) * overlap
            if win.mic_rms > mic_peak:
                mic_peak = win.mic_rms
            if win.remote_rms > remote_peak:
                remote_peak = win.remote_rms
        if overlap_total == 0:
            return "unknown"
        if mic_energy < 1e-6 and remote_energy < 1e-6:
            return "unknown"
        if mic_energy >= 2.8 * max(remote_energy, 1e-7) and mic_peak >= 0.008:
            return "mic"
        if remote_energy >= 2.8 * max(mic_energy, 1e-7) and remote_peak >= 0.008:
            return "remote"
        return "mixed"

    def _match_or_spawn(
        self,
        pool: list[_SpeakerProfile],
        unit: list[float],
        duration: float,
        *,
        allow_spawn: bool,
        allow_update: bool,
        spawn_threshold: float = NEW_SPEAKER_SIMILARITY,
        commit_spawn: bool = True,
        exclude_labels: set[str] | None = None,
    ) -> str:
        candidates = [p for p in pool if not exclude_labels or p.label not in exclude_labels]
        if not candidates:
            label = self._next_label()
            if commit_spawn and (allow_spawn or duration >= 0.7):
                pool.append(_SpeakerProfile(label=label, centroid=unit, weight=max(0.5, duration)))
            return label

        scored = sorted(
            ((_cosine(unit, profile.centroid), profile) for profile in candidates),
            key=lambda item: item[0],
            reverse=True,
        )
        best_sim, best_profile = scored[0]
        if best_sim >= SAME_SPEAKER_SIMILARITY:
            if allow_update:
                best_profile.update(unit, duration)
            return best_profile.label
        if best_sim < spawn_threshold and allow_spawn:
            label = self._next_label()
            if commit_spawn:
                pool.append(_SpeakerProfile(label=label, centroid=unit, weight=max(0.5, duration)))
            return label
        return best_profile.label

    def should_classify_partial(self, source_id: str, start_sec: float, end_sec: float) -> bool:
        duration = max(0.0, end_sec - start_sec)
        bucket = _partial_bucket(duration)
        if bucket < 0:
            return False
        previous = self.partial_buckets.get(source_id, -1)
        return bucket > previous

    async def classify_partial(
        self,
        source_id: str,
        start_sec: float,
        end_sec: float,
        slice_fn: Callable[[float, float], bytes | None],
    ) -> SpeakerDecision | None:
        duration = max(0.0, end_sec - start_sec)
        bucket = _partial_bucket(duration)
        if bucket < 0:
            return None
        async with self._lock:
            if bucket <= self.partial_buckets.get(source_id, -1):
                return None
            self.partial_buckets[source_id] = bucket

            channel = self.dominant_channel(start_sec, end_sec)
            if channel == "mic" and (
                self.embedder is None or (not self.enrolled_profiles and self.has_remote_activity)
            ):
                return self._decision_for_label(
                    self.mic_label or self._next_label(),
                    provisional=True,
                )

            if self.embedder is None:
                if channel == "remote":
                    return self._decision_for_label(
                        self.last_remote_label or self._next_label(),
                        provisional=True,
                    )
                if self.profiles:
                    return self._decision_for_label(
                        self.last_final_label or self.profiles[0].label,
                        provisional=True,
                    )
                return None

            if bucket >= 2:
                win_start = max(start_sec, end_sec - 3.0)
                win_end = end_sec
            else:
                win_start = start_sec
                win_end = min(end_sec, start_sec + MAX_WINDOW_SECONDS)
            pcm = slice_fn(win_start, win_end)

        if pcm is None:
            return None
        unit = _unit_vector(await self.embedder(pcm, self.sample_rate))
        if unit is None:
            return None

        async with self._lock:
            pool = self.remote_profiles if channel == "remote" else self.profiles
            matched = self._match_enrolled(unit)
            if matched is not None:
                prof, _score = matched
                label = self._bind_enrolled_label(
                    prof,
                    unit,
                    win_end - win_start,
                    pool=pool,
                    commit=False,
                )
            elif channel == "mic" and self.has_remote_activity:
                label = self.mic_label or self._next_label()
            else:
                label = self._match_or_spawn(
                    pool,
                    unit,
                    win_end - win_start,
                    allow_spawn=duration >= 1.5,
                    allow_update=False,
                    spawn_threshold=PROVISIONAL_NEW_SPEAKER_SIMILARITY,
                    commit_spawn=False,
                    exclude_labels=set(self.label_identity_map.keys()) if self.enrolled_profiles else None,
                )
            identity_key = f"user:{matched[0].user_id}" if matched is not None else f"label:{label}"
            prev_key = self.partial_last_label.get(source_id)
            speaker_change = bool(prev_key and prev_key != identity_key and bucket >= 2)
            if speaker_change:
                self.speaker_change_detected = True
            self.partial_last_label[source_id] = identity_key
            return self._decision_for_label(
                label,
                provisional=True,
                matched=matched,
                speaker_change=speaker_change,
            )

    async def _check_long_segment_tail_change(
        self,
        start_sec: float,
        end_sec: float,
        slice_fn: Callable[[float, float], bytes | None],
        primary_user_id: str | None,
    ) -> bool:
        """Kiểm tra cửa sổ cuối của đoạn dài >= 8s xem có đổi sang nhân viên khác không."""
        if (
            self.embedder is None
            or not self.enrolled_profiles
            or end_sec - start_sec < LONG_SEGMENT_TAIL_CHECK_SECONDS
        ):
            return False
        tail_start = max(start_sec, end_sec - 3.5)
        tail_pcm = slice_fn(tail_start, end_sec)
        if tail_pcm is None:
            return False
        tail_unit = _unit_vector(await self.embedder(tail_pcm, self.sample_rate))
        if tail_unit is None:
            return False
        tail_match = self._match_enrolled(tail_unit)
        if tail_match is not None and tail_match[0].user_id != primary_user_id:
            return True
        return False

    async def classify_final(
        self,
        source_id: str,
        start_sec: float,
        end_sec: float,
        slice_fn: Callable[[float, float], bytes | None],
    ) -> SpeakerDecision | None:
        duration = max(0.0, end_sec - start_sec)
        if duration <= 0.0:
            return None

        async with self._lock:
            channel = self.dominant_channel(start_sec, end_sec)
            if channel == "mic":
                if self.embedder is None or duration < MIN_FINAL_EMBED_SECONDS:
                    if self.mic_label is None:
                        self.mic_label = self._next_label()
                    mic_label = self.mic_label
                    self.last_final_label = mic_label
                    self.last_final_end = end_sec
                    self.short_candidate = None
                    return self._decision_for_label(mic_label, provisional=False)
                win_start, win_end = _center_window(start_sec, end_sec)
                pcm_mic = slice_fn(win_start, win_end)
                if pcm_mic is None:
                    if self.mic_label is None:
                        self.mic_label = self._next_label()
                    mic_label = self.mic_label
                    self.last_final_label = mic_label
                    self.last_final_end = end_sec
                    self.short_candidate = None
                    return self._decision_for_label(mic_label, provisional=False)
            else:
                pcm_mic = None

        if pcm_mic is not None and self.embedder is not None:
            unit_mic = _unit_vector(await self.embedder(pcm_mic, self.sample_rate))
            tail_change = False
            matched_mic: tuple[EnrolledVoiceProfile, float] | None = None
            if unit_mic is not None:
                matched_mic = self._match_enrolled(unit_mic)
                if matched_mic is not None:
                    tail_change = await self._check_long_segment_tail_change(
                        start_sec, end_sec, slice_fn, matched_mic[0].user_id
                    )
            async with self._lock:
                if tail_change:
                    self.speaker_change_detected = True
                if unit_mic is not None and matched_mic is not None:
                    prof, _score = matched_mic
                    label = self._bind_enrolled_label(
                        prof, unit_mic, duration, pool=self.profiles, commit=True
                    )
                    retro_id, retro_label = self._maybe_retroactive(label, start_sec, duration)
                    self.short_candidate = None
                    self.last_final_label = label
                    self.last_final_end = end_sec
                    return self._decision_for_label(
                        label,
                        provisional=False,
                        matched=matched_mic,
                        retro_id=retro_id,
                        retro_label=retro_label,
                        speaker_change=tail_change,
                    )
                if unit_mic is not None and not self.has_remote_activity:
                    # Phòng họp 1 mic laptop (không có âm thanh remote): tách khách/nhiều người trên cùng mic.
                    label = self._match_or_spawn(
                        self.profiles,
                        unit_mic,
                        duration,
                        allow_spawn=duration >= MIN_SPAWN_SECONDS,
                        allow_update=True,
                        exclude_labels=set(self.label_identity_map.keys()) if self.enrolled_profiles else None,
                    )
                    ambiguous = self._is_ambiguous_enrolled(unit_mic)
                    centroid_matched = (
                        None
                        if ambiguous
                        else self._try_match_cluster_centroid(self.profiles, label)
                    )
                    retro_id, retro_label = self._maybe_retroactive(label, start_sec, duration)
                    self.short_candidate = None
                    self.last_final_label = label
                    self.last_final_end = end_sec
                    if ambiguous:
                        return SpeakerDecision(
                            speaker_label=label,
                            provisional=False,
                            retroactive_source_id=retro_id,
                            retroactive_label=retro_label,
                            speaker_change_detected=tail_change,
                        )
                    return self._decision_for_label(
                        label,
                        provisional=False,
                        matched=centroid_matched,
                        retro_id=retro_id,
                        retro_label=retro_label,
                        speaker_change=tail_change,
                    )
                # Cuộc họp 2 kênh (có remote audio) và giọng mic không khớp nhân viên -> giữ kênh mic riêng.
                if self.mic_label is None:
                    self.mic_label = self._next_label()
                mic_label = self.mic_label
                if unit_mic is not None:
                    existing = next((p for p in self.profiles if p.label == mic_label), None)
                    if existing is None:
                        self.profiles.append(_SpeakerProfile(mic_label, unit_mic, duration))
                    else:
                        existing.update(unit_mic, duration)
                self.short_candidate = None
                self.last_final_label = mic_label
                self.last_final_end = end_sec
                return self._decision_for_label(mic_label, provisional=False)

        async with self._lock:
            if channel == "remote" and self.embedder is None:
                label = self.last_remote_label or self._next_label()
                self.last_remote_label = label
                self.last_final_label = label
                self.last_final_end = end_sec
                self.short_candidate = None
                return self._decision_for_label(label, provisional=False)

            if self.embedder is None:
                return None

            gap_from_prev = start_sec - self.last_final_end
            if duration < MIN_FINAL_EMBED_SECONDS:
                # Câu cực ngắn (<1.2s): ưu tiên kế thừa ngữ cảnh nếu sát câu trước, tránh tạo nhãn rác.
                if self.last_final_label and gap_from_prev <= 1.2:
                    label = self.last_final_label
                    self.last_final_end = end_sec
                    self.short_candidate = (source_id, start_sec, end_sec, label)
                    return self._decision_for_label(label, provisional=False)
                # Nếu câu ngắn nằm riêng biệt (sau khoảng lặng), vẫn thử nhúng nếu >=0.6s
                if duration < 0.6:
                    fallback = (
                        self.last_remote_label
                        if channel == "remote" and self.last_remote_label
                        else self.last_final_label or self._next_label()
                    )
                    if channel == "remote" and self.last_remote_label is None:
                        self.last_remote_label = fallback
                    self.last_final_label = fallback
                    self.last_final_end = end_sec
                    return self._decision_for_label(fallback, provisional=False)

            win_start, win_end = _center_window(start_sec, end_sec)
            pcm = slice_fn(win_start, win_end)

        if pcm is None or self.embedder is None:
            async with self._lock:
                fallback = (
                    self.last_remote_label
                    if channel == "remote" and self.last_remote_label
                    else self.last_final_label
                )
                if not fallback:
                    return None
                self.last_final_end = end_sec
                return self._decision_for_label(fallback, provisional=False)

        unit = _unit_vector(await self.embedder(pcm, self.sample_rate))
        matched: tuple[EnrolledVoiceProfile, float] | None = None
        tail_change = False
        if unit is not None:
            matched = self._match_enrolled(unit)
            if matched is not None:
                tail_change = await self._check_long_segment_tail_change(
                    start_sec, end_sec, slice_fn, matched[0].user_id
                )

        async with self._lock:
            if tail_change:
                self.speaker_change_detected = True
            if unit is None:
                fallback = (
                    self.last_remote_label
                    if channel == "remote" and self.last_remote_label
                    else self.last_final_label
                )
                if not fallback:
                    return None
                self.last_final_end = end_sec
                return self._decision_for_label(fallback, provisional=False)

            pool = self.remote_profiles if channel == "remote" else self.profiles
            ambiguous = False
            if matched is not None:
                prof, _score = matched
                label = self._bind_enrolled_label(
                    prof, unit, end_sec - start_sec, pool=pool, commit=True
                )
            else:
                ambiguous = self._is_ambiguous_enrolled(unit)
                label = self._match_or_spawn(
                    pool,
                    unit,
                    end_sec - start_sec,
                    allow_spawn=duration >= MIN_SPAWN_SECONDS,
                    allow_update=duration >= MIN_FINAL_EMBED_SECONDS,
                    exclude_labels=set(self.label_identity_map.keys()) if self.enrolled_profiles else None,
                )
                if not ambiguous and duration >= MIN_FINAL_EMBED_SECONDS:
                    matched = self._try_match_cluster_centroid(pool, label)
            retro_id, retro_label = self._maybe_retroactive(label, start_sec, duration)

            self.short_candidate = None
            if channel == "remote":
                self.last_remote_label = label
            self.last_final_label = label
            self.last_final_end = end_sec
            if matched is None and ambiguous:
                return SpeakerDecision(
                    speaker_label=label,
                    provisional=False,
                    retroactive_source_id=retro_id,
                    retroactive_label=retro_label,
                    speaker_change_detected=tail_change,
                )
            return self._decision_for_label(
                label,
                provisional=False,
                matched=matched,
                retro_id=retro_id,
                retro_label=retro_label,
                speaker_change=tail_change,
            )

    def _maybe_retroactive(
        self, label: str, start_sec: float, duration: float
    ) -> tuple[str | None, str | None]:
        if (
            self.short_candidate is not None
            and label != self.short_candidate[3]
            and duration >= MIN_SPAWN_SECONDS
            and 0.0 <= start_sec - self.short_candidate[2] <= 0.8
        ):
            # Hồi tố nếu câu ngắn vừa phát sau khoảng lặng gắn liền lượt nói của người mới.
            return self.short_candidate[0], label
        return None, None


def _center_window(start_sec: float, end_sec: float) -> tuple[float, float]:
    duration = max(0.0, end_sec - start_sec)
    if duration <= MAX_WINDOW_SECONDS:
        return start_sec, end_sec
    center = start_sec + duration * 0.5
    half = MAX_WINDOW_SECONDS * 0.5
    return max(start_sec, center - half), min(end_sec, center + half)
