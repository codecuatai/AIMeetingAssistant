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
DEFAULT_VOICE_MATCH_THRESHOLD = 0.48
DEFAULT_VOICE_MATCH_MARGIN = 0.08
MIN_FINAL_EMBED_SECONDS = 1.2
MIN_SPAWN_SECONDS = 1.4
MAX_WINDOW_SECONDS = 4.0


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
class EnrolledProfile:
    """Hồ sơ giọng nói đã kích hoạt của nhân viên dùng để đối sánh trực tiếp."""

    profile_id: str
    display_name: str
    centroid: list[float]


@dataclass(slots=True)
class _SpeakerProfile:
    label: str
    centroid: list[float]
    weight: float
    turns: int = 1
    voice_profile_id: str | None = None
    display_name: str | None = None
    match_confidence: float | None = None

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
    voice_profile_id: str | None = None
    identity_source: str = "DIARIZER"
    match_confidence: float | None = None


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


@dataclass
class OnlineSpeakerTracker:
    """Phân cụm người nói 1-based theo thời gian thực qua 2-kênh hoặc WeSpeaker embedding."""

    sample_rate: int = 16_000
    embedder: EmbedCallback | None = None
    enrolled_profiles: list[EnrolledProfile] = field(default_factory=list)
    match_threshold: float = DEFAULT_VOICE_MATCH_THRESHOLD
    match_margin: float = DEFAULT_VOICE_MATCH_MARGIN
    profiles: list[_SpeakerProfile] = field(default_factory=list)
    remote_profiles: list[_SpeakerProfile] = field(default_factory=list)
    channel_windows: deque[_ChannelWindow] = field(default_factory=lambda: deque(maxlen=600))
    has_channel_telemetry: bool = False
    last_final_label: str | None = None
    last_final_end: float = -10.0
    last_remote_label: str | None = None
    mic_label: str | None = None
    short_candidate: tuple[str, float, float, str] | None = None  # (sourceId, start, end, prev_label)
    partial_buckets: dict[str, int] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def _match_enrolled(self, unit: list[float]) -> tuple[EnrolledProfile, float] | None:
        if not self.enrolled_profiles:
            return None
        scored = sorted(
            ((_cosine(unit, ep.centroid), ep) for ep in self.enrolled_profiles if ep.centroid),
            key=lambda item: item[0],
            reverse=True,
        )
        if not scored:
            return None
        best_sim, best_ep = scored[0]
        if best_sim < self.match_threshold:
            return None
        if len(scored) >= 2 and (best_sim - scored[1][0]) < self.match_margin:
            return None
        return best_ep, round(float(best_sim), 4)

    def _is_ambiguous_enrolled(self, unit: list[float]) -> bool:
        if len(self.enrolled_profiles) < 2:
            return False
        scored = sorted(
            (_cosine(unit, ep.centroid) for ep in self.enrolled_profiles if ep.centroid),
            reverse=True,
        )
        if len(scored) < 2:
            return False
        return scored[0] >= self.match_threshold and (scored[0] - scored[1]) < self.match_margin

    def _profile_by_label(self, label: str | None) -> _SpeakerProfile | None:
        if not label:
            return None
        for pool in (self.profiles, self.remote_profiles):
            for profile in pool:
                if profile.label == label:
                    return profile
        return None

    def _decision_for_label(
        self,
        label: str,
        *,
        provisional: bool,
        retroactive_source_id: str | None = None,
        retroactive_label: str | None = None,
    ) -> SpeakerDecision:
        profile = self._profile_by_label(label)
        if profile is not None and profile.display_name:
            return SpeakerDecision(
                speaker_label=label,
                provisional=provisional,
                retroactive_source_id=retroactive_source_id,
                retroactive_label=retroactive_label,
                display_name=profile.display_name,
                voice_profile_id=profile.voice_profile_id,
                identity_source="AUTO_VOICE_MATCH",
                match_confidence=profile.match_confidence,
            )
        return SpeakerDecision(
            speaker_label=label,
            provisional=provisional,
            retroactive_source_id=retroactive_source_id,
            retroactive_label=retroactive_label,
        )

    def _next_label(self) -> str:
        taken = {p.label for p in self.profiles} | {p.label for p in self.remote_profiles}
        if self.mic_label:
            taken.add(self.mic_label)
        idx = 1
        while True:
            candidate = f"SPEAKER_{idx:02d}"
            if candidate not in taken:
                return candidate
            idx += 1

    def record_channel_activity(
        self, start_sample: int, end_sample: int, mic_rms: float, remote_rms: float
    ) -> None:
        if end_sample <= start_sample:
            return
        self.has_channel_telemetry = True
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
    ) -> str:
        if not pool:
            label = self._next_label()
            if commit_spawn and (allow_spawn or duration >= 0.7):
                pool.append(_SpeakerProfile(label=label, centroid=unit, weight=max(0.5, duration)))
            return label

        scored = sorted(
            ((_cosine(unit, profile.centroid), profile) for profile in pool),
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
        if duration < 0.9:
            return False
        bucket = 1 if duration >= 2.5 else 0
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
        if duration < 0.9:
            return None
        bucket = 1 if duration >= 2.5 else 0
        async with self._lock:
            if bucket <= self.partial_buckets.get(source_id, -1):
                return None
            self.partial_buckets[source_id] = bucket

            channel = self.dominant_channel(start_sec, end_sec)
            if channel == "mic":
                return SpeakerDecision(
                    speaker_label=self.mic_label or self._next_label(),
                    provisional=True,
                )

            if self.embedder is None:
                if channel == "remote":
                    return SpeakerDecision(
                        speaker_label=self.last_remote_label or self._next_label(),
                        provisional=True,
                    )
                if self.profiles:
                    return SpeakerDecision(
                        speaker_label=self.last_final_label or self.profiles[0].label,
                        provisional=True,
                    )
                return None

            win_end = min(end_sec, start_sec + MAX_WINDOW_SECONDS)
            pcm = slice_fn(start_sec, win_end)

        if pcm is None:
            return None
        unit = _unit_vector(await self.embedder(pcm, self.sample_rate))
        if unit is None:
            return None

        async with self._lock:
            enrolled_match = self._match_enrolled(unit)
            pool = self.remote_profiles if channel == "remote" else self.profiles
            if enrolled_match is not None:
                matched_ep, score = enrolled_match
                bound = next((p for p in pool if p.voice_profile_id == matched_ep.profile_id), None)
                label = bound.label if bound is not None else self._match_or_spawn(
                    pool,
                    unit,
                    win_end - start_sec,
                    allow_spawn=duration >= 1.5,
                    allow_update=False,
                    spawn_threshold=PROVISIONAL_NEW_SPEAKER_SIMILARITY,
                    commit_spawn=False,
                )
                return SpeakerDecision(
                    speaker_label=label,
                    provisional=True,
                    display_name=matched_ep.display_name,
                    voice_profile_id=matched_ep.profile_id,
                    identity_source="AUTO_VOICE_MATCH",
                    match_confidence=score,
                )
            label = self._match_or_spawn(
                pool,
                unit,
                win_end - start_sec,
                allow_spawn=duration >= 1.5,
                allow_update=False,
                spawn_threshold=PROVISIONAL_NEW_SPEAKER_SIMILARITY,
                commit_spawn=False,
            )
            return self._decision_for_label(label, provisional=True)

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
                if self.mic_label is None:
                    self.mic_label = self._next_label()
                mic_label = self.mic_label
                if self.embedder is not None and duration >= MIN_FINAL_EMBED_SECONDS:
                    win_start, win_end = _center_window(start_sec, end_sec)
                    pcm_mic = slice_fn(win_start, win_end)
                else:
                    pcm_mic = None
                self.last_final_label = mic_label
                self.last_final_end = end_sec
                self.short_candidate = None
                if pcm_mic is None:
                    return SpeakerDecision(speaker_label=mic_label, provisional=False)
            else:
                mic_label = ""
                pcm_mic = None

        if pcm_mic is not None and self.embedder is not None:
            unit_mic = _unit_vector(await self.embedder(pcm_mic, self.sample_rate))
            async with self._lock:
                if unit_mic is not None:
                    existing = next((p for p in self.profiles if p.label == mic_label), None)
                    if existing is None:
                        existing = _SpeakerProfile(mic_label, unit_mic, duration)
                        self.profiles.append(existing)
                    else:
                        existing.update(unit_mic, duration)
                    enrolled_match = self._match_enrolled(unit_mic)
                    if enrolled_match is not None:
                        matched_ep, score = enrolled_match
                        existing.voice_profile_id = matched_ep.profile_id
                        existing.display_name = matched_ep.display_name
                        existing.match_confidence = score
                return self._decision_for_label(mic_label, provisional=False)

        async with self._lock:
            if channel == "remote" and self.embedder is None:
                label = self.last_remote_label or self._next_label()
                self.last_remote_label = label
                self.last_final_label = label
                self.last_final_end = end_sec
                self.short_candidate = None
                return SpeakerDecision(speaker_label=label, provisional=False)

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
                return SpeakerDecision(speaker_label=fallback, provisional=False)

        unit = _unit_vector(await self.embedder(pcm, self.sample_rate))
        async with self._lock:
            if unit is None:
                fallback = (
                    self.last_remote_label
                    if channel == "remote" and self.last_remote_label
                    else self.last_final_label
                )
                if not fallback:
                    return None
                self.last_final_end = end_sec
                return SpeakerDecision(speaker_label=fallback, provisional=False)

            pool = self.remote_profiles if channel == "remote" else self.profiles
            enrolled_match = self._match_enrolled(unit)
            if enrolled_match is not None:
                matched_ep, score = enrolled_match
                bound = next((p for p in pool if p.voice_profile_id == matched_ep.profile_id), None)
                if bound is not None:
                    bound.update(unit, end_sec - start_sec)
                    bound.match_confidence = score
                    label = bound.label
                else:
                    label = self._match_or_spawn(
                        pool,
                        unit,
                        end_sec - start_sec,
                        allow_spawn=duration >= MIN_SPAWN_SECONDS,
                        allow_update=duration >= MIN_FINAL_EMBED_SECONDS,
                    )
                    profile = next((p for p in pool if p.label == label), None)
                    if profile is None:
                        profile = _SpeakerProfile(label=label, centroid=unit, weight=max(0.5, end_sec - start_sec))
                        pool.append(profile)
                    profile.voice_profile_id = matched_ep.profile_id
                    profile.display_name = matched_ep.display_name
                    profile.match_confidence = score
            else:
                label = self._match_or_spawn(
                    pool,
                    unit,
                    end_sec - start_sec,
                    allow_spawn=duration >= MIN_SPAWN_SECONDS,
                    allow_update=duration >= MIN_FINAL_EMBED_SECONDS,
                )
                profile = next((p for p in pool if p.label == label), None)
                if profile is not None and profile.display_name is None and duration >= MIN_FINAL_EMBED_SECONDS:
                    centroid_match = self._match_enrolled(profile.centroid)
                    if centroid_match is not None:
                        matched_ep, score = centroid_match
                        profile.voice_profile_id = matched_ep.profile_id
                        profile.display_name = matched_ep.display_name
                        profile.match_confidence = score
            retro_id: str | None = None
            retro_label: str | None = None
            if (
                self.short_candidate is not None
                and label != self.short_candidate[3]
                and duration >= MIN_SPAWN_SECONDS
                and 0.0 <= start_sec - self.short_candidate[2] <= 0.8
            ):
                # Hồi tố nếu câu ngắn vừa phát sau khoảng lặng gắn liền lượt nói của người mới.
                retro_id = self.short_candidate[0]
                retro_label = label

            self.short_candidate = None
            if channel == "remote":
                self.last_remote_label = label
            self.last_final_label = label
            self.last_final_end = end_sec
            if enrolled_match is None and self._is_ambiguous_enrolled(unit):
                return SpeakerDecision(
                    speaker_label=label,
                    provisional=False,
                    retroactive_source_id=retro_id,
                    retroactive_label=retro_label,
                )
            return self._decision_for_label(
                label,
                provisional=False,
                retroactive_source_id=retro_id,
                retroactive_label=retro_label,
            )


def _center_window(start_sec: float, end_sec: float) -> tuple[float, float]:
    duration = max(0.0, end_sec - start_sec)
    if duration <= MAX_WINDOW_SECONDS:
        return start_sec, end_sec
    center = start_sec + duration * 0.5
    half = MAX_WINDOW_SECONDS * 0.5
    return max(start_sec, center - half), min(end_sec, center + half)
