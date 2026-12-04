"""Chuẩn hóa audio mẫu giọng nói và trích xuất vector WeSpeaker đại diện cho nhân viên."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from email.parser import BytesParser
from email.policy import default as email_default_policy
import io
import math
import wave

import numpy as np

from modules.realtime.speaker_tracker import build_http_embedder

DEFAULT_VOICE_EMBEDDING_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"
VOICE_SAMPLE_RATE = 16_000
MIN_ENROLLMENT_SECONDS = 5.0
MIN_VOICED_SECONDS = 3.0
MAX_ENROLLMENT_SECONDS = 60.0
MAX_ENROLLMENT_BYTES = 20_000_000
MIN_FRAME_RMS = 0.003
MIN_ENROLLMENT_RMS = 0.004
WINDOW_SECONDS = 3.5
WINDOW_HOP_SECONDS = 2.0
MAX_WINDOWS = 6
MIN_INTRA_WINDOW_COSINE = 0.38

VoiceEmbedCallback = Callable[[bytes, int], Awaitable[list[float] | None]]


class VoiceEnrollmentError(ValueError):
    """Lỗi dữ liệu âm thanh đầu vào không đạt tiêu chuẩn đăng ký giọng nói."""

    def __init__(self, code: str, message: str, *, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


@dataclass(slots=True)
class EnrolledVoiceSample:
    """Kết quả trích xuất vector giọng nói và audio WAV chuẩn hóa."""

    embedding: list[float]
    embedding_model: str
    normalized_wav: bytes
    duration_seconds: float
    rms: float


def extract_multipart_audio_and_fields(raw_body: bytes, content_type: str) -> tuple[bytes, dict[str, str]]:
    """Tách file audio và các trường text từ multipart/form-data (hoặc trả nguyên raw audio)."""
    if not raw_body:
        raise VoiceEnrollmentError("VOICE_SAMPLE_EMPTY", "Vui lòng gửi file âm thanh mẫu giọng nói.")
    if len(raw_body) > MAX_ENROLLMENT_BYTES:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_LARGE",
            f"File mẫu giọng nói vượt quá giới hạn {MAX_ENROLLMENT_BYTES // 1_000_000} MB.",
            status_code=413,
        )
    fields: dict[str, str] = {}
    if content_type.lower().startswith("multipart/form-data"):
        header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        message = BytesParser(policy=email_default_policy).parsebytes(header + raw_body)
        audio_payload: bytes | None = None
        if message.is_multipart():
            for part in message.iter_parts():
                if part.get_content_disposition() == "form-data":
                    name = part.get_param("name", header="content-disposition") or ""
                    filename = part.get_filename()
                    if name == "file" or filename:
                        payload = part.get_payload(decode=True)
                        if payload:
                            audio_payload = payload
                    elif name:
                        raw_val = part.get_payload(decode=True)
                        if raw_val is not None:
                            fields[name] = raw_val.decode("utf-8", errors="replace").strip()
        if not audio_payload:
            raise VoiceEnrollmentError(
                "VOICE_SAMPLE_EMPTY",
                "Không tìm thấy trường file âm thanh trong yêu cầu multipart/form-data.",
            )
        return audio_payload, fields
    return raw_body, fields


def extract_speaker_segments_wav(
    audio_bytes: bytes,
    segments: list[tuple[float, float]],
    *,
    max_total_seconds: float = 20.0,
) -> bytes:
    """Cắt và ghép các đoạn phát ngôn rõ nhất của một người nói từ file âm thanh cuộc họp thành WAV 16kHz."""
    pcm: bytes | None = None
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as reader:
                if (
                    reader.getnchannels() == 1
                    and reader.getsampwidth() == 2
                    and reader.getframerate() == VOICE_SAMPLE_RATE
                ):
                    pcm = reader.readframes(reader.getnframes())
        except wave.Error:
            pcm = None
    if pcm is None:
        pcm = _decode_with_pyav(audio_bytes)

    samples = np.frombuffer(pcm, dtype="<i2")
    if samples.size == 0:
        raise VoiceEnrollmentError("VOICE_SAMPLE_INVALID", "File âm thanh cuộc họp không hợp lệ.")

    valid = sorted(
        ((max(0.0, float(s)), max(0.0, float(e))) for s, e in segments if float(e) - float(s) >= 0.8),
        key=lambda pair: pair[1] - pair[0],
        reverse=True,
    )
    if not valid:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_SHORT",
            "Người nói này chưa có đủ đoạn thoại rõ để lưu làm mẫu giọng nói.",
        )

    max_samples = int(max_total_seconds * VOICE_SAMPLE_RATE)
    collected: list[np.ndarray] = []
    total_samples = 0
    for start_s, end_s in valid:
        start_idx = min(samples.size, max(0, int(start_s * VOICE_SAMPLE_RATE)))
        end_idx = min(samples.size, max(start_idx, int(end_s * VOICE_SAMPLE_RATE)))
        if end_idx <= start_idx:
            continue
        remaining = max_samples - total_samples
        if remaining <= 0:
            break
        chunk = samples[start_idx : min(end_idx, start_idx + remaining)]
        if chunk.size > 0:
            collected.append(chunk)
            total_samples += chunk.size

    if total_samples < int(MIN_ENROLLMENT_SECONDS * VOICE_SAMPLE_RATE):
        actual_sec = total_samples / float(VOICE_SAMPLE_RATE)
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_SHORT",
            f"Tổng thời lượng nói của người này quá ngắn ({actual_sec:.1f} giây, cần tối thiểu {MIN_ENROLLMENT_SECONDS:.0f} giây).",
        )
    merged = np.concatenate(collected).astype("<i2").tobytes()
    return pcm16_to_wav(merged)


def extract_audio_payload(raw_body: bytes, content_type: str) -> bytes:
    """Hỗ trợ nhận cả raw audio body và multipart/form-data mà không cần python-multipart."""
    if not raw_body:
        raise VoiceEnrollmentError("VOICE_SAMPLE_EMPTY", "Vui lòng gửi file âm thanh mẫu giọng nói.")
    if len(raw_body) > MAX_ENROLLMENT_BYTES:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_LARGE",
            f"File mẫu giọng nói vượt quá giới hạn {MAX_ENROLLMENT_BYTES // 1_000_000} MB.",
            status_code=413,
        )
    if content_type.lower().startswith("multipart/form-data"):
        header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
        message = BytesParser(policy=email_default_policy).parsebytes(header + raw_body)
        if message.is_multipart():
            for part in message.iter_parts():
                if part.get_content_disposition() == "form-data":
                    name = part.get_param("name", header="content-disposition")
                    filename = part.get_filename()
                    if name == "file" or filename:
                        payload = part.get_payload(decode=True)
                        if payload:
                            return payload
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_EMPTY",
            "Không tìm thấy trường file âm thanh trong yêu cầu multipart/form-data.",
        )
    return raw_body


def decode_to_pcm16_mono_16k(audio_bytes: bytes) -> tuple[bytes, float, float]:
    """Giải mã WAV/WebM/MP3/M4A sang PCM16 mono 16kHz và tính độ dài, năng lượng RMS."""
    pcm: bytes | None = None
    # Nhánh nhanh cho WAV PCM16 mono 16kHz (không cần mở decoder container nặng)
    if audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as reader:
                if (
                    reader.getnchannels() == 1
                    and reader.getsampwidth() == 2
                    and reader.getframerate() == VOICE_SAMPLE_RATE
                ):
                    pcm = reader.readframes(reader.getnframes())
        except wave.Error:
            pcm = None

    if pcm is None:
        pcm = _decode_with_pyav(audio_bytes)

    samples = np.frombuffer(pcm, dtype="<i2")
    if samples.size == 0:
        raise VoiceEnrollmentError("VOICE_SAMPLE_INVALID", "File âm thanh không chứa dữ liệu tiếng nói hợp lệ.")

    duration = float(samples.size) / float(VOICE_SAMPLE_RATE)
    if duration < MIN_ENROLLMENT_SECONDS:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_SHORT",
            f"Mẫu giọng nói cần tối thiểu {MIN_ENROLLMENT_SECONDS:.0f} giây (hiện tại {duration:.1f} giây).",
        )
    if duration > MAX_ENROLLMENT_SECONDS:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_LONG",
            f"Mẫu giọng nói tối đa {MAX_ENROLLMENT_SECONDS:.0f} giây (hiện tại {duration:.1f} giây).",
        )

    floats = samples.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(floats * floats)))
    if not math.isfinite(rms) or rms < MIN_ENROLLMENT_RMS:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_QUIET",
            "Âm lượng mẫu giọng nói quá nhỏ hoặc chỉ có khoảng lặng. Vui lòng đọc rõ hơn gần micro.",
        )

    return pcm, round(duration, 2), round(rms, 6)


def _decode_with_pyav(audio_bytes: bytes) -> bytes:
    """Giải mã mọi định dạng audio phổ biến (WebM/Opus, MP3, M4A, WAV đa kênh) qua PyAV."""
    import av

    try:
        container = av.open(io.BytesIO(audio_bytes))
    except Exception as exc:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_UNSUPPORTED",
            "Không thể đọc file âm thanh. Hãy gửi định dạng WAV, WebM, MP3 hoặc M4A hợp lệ.",
        ) from exc

    chunks: list[bytes] = []
    try:
        audio_streams = [s for s in container.streams if s.type == "audio"]
        if not audio_streams:
            raise VoiceEnrollmentError("VOICE_SAMPLE_INVALID", "File tải lên không có track âm thanh.")
        resampler = av.AudioResampler(format="s16", layout="mono", rate=VOICE_SAMPLE_RATE)
        for frame in container.decode(audio_streams[0]):
            for resampled in resampler.resample(frame):
                array = resampled.to_ndarray()
                chunks.append(np.asarray(array, dtype="<i2").tobytes())
        for flushed in resampler.resample(None):
            array = flushed.to_ndarray()
            chunks.append(np.asarray(array, dtype="<i2").tobytes())
    except VoiceEnrollmentError:
        raise
    except Exception as exc:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_DECODE_FAILED",
            "Lỗi giải mã file âm thanh mẫu giọng nói.",
        ) from exc
    finally:
        container.close()
    return b"".join(chunks)


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = VOICE_SAMPLE_RATE) -> bytes:
    """Đóng gói PCM16 mono thành WAV để lưu trữ chuẩn hóa trên object storage."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm_bytes)
    return buffer.getvalue()


def _unit_vector(values: list[float] | None) -> list[float] | None:
    if not values:
        return None
    norm = math.sqrt(sum(float(v) * float(v) for v in values))
    if not math.isfinite(norm) or norm <= 0.0:
        return None
    return [float(v) / norm for v in values]


def _cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def extract_voiced_pcm16(
    pcm_bytes: bytes,
    sample_rate: int = VOICE_SAMPLE_RATE,
    frame_ms: int = 30,
) -> tuple[bytes, float, float]:
    """Lọc khoảng lặng dài ở đầu/cuối/giữa theo frame 30ms để giữ lại vùng tiếng nói sạch."""
    if len(pcm_bytes) < 2 or len(pcm_bytes) % 2 != 0:
        raise VoiceEnrollmentError("VOICE_SAMPLE_INVALID", "File âm thanh không chứa dữ liệu tiếng nói hợp lệ.")
    samples = np.frombuffer(pcm_bytes, dtype="<i2")
    frame_len = max(1, int(sample_rate * frame_ms / 1000))
    total_frames = len(samples) // frame_len
    if total_frames == 0:
        floats = samples.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(floats * floats))) if floats.size else 0.0
        return pcm_bytes, len(samples) / float(sample_rate), rms

    trimmed = samples[: total_frames * frame_len].reshape(total_frames, frame_len)
    floats = trimmed.astype(np.float32) / 32768.0
    frame_rms = np.sqrt(np.mean(floats * floats, axis=1))
    active = frame_rms >= MIN_FRAME_RMS
    if not np.any(active):
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_QUIET",
            "Âm lượng mẫu giọng nói quá nhỏ hoặc chỉ có khoảng lặng. Vui lòng đọc rõ hơn gần micro.",
        )

    # Giữ thêm 1 frame đệm hai bên để không cắt cụt đầu/cuối từ
    padded = active.copy()
    padded[:-1] |= active[1:]
    padded[1:] |= active[:-1]
    voiced_samples = trimmed[padded].reshape(-1)
    voiced_floats = voiced_samples.astype(np.float32) / 32768.0
    voiced_rms = float(np.sqrt(np.mean(voiced_floats * voiced_floats)))
    voiced_duration = len(voiced_samples) / float(sample_rate)
    if voiced_duration < MIN_VOICED_SECONDS:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_SHORT",
            f"Phần tiếng nói rõ quá ngắn ({voiced_duration:.1f} giây). Vui lòng nói liên tục ít nhất {MIN_VOICED_SECONDS:.0f} giây.",
        )
    if not math.isfinite(voiced_rms) or voiced_rms < MIN_ENROLLMENT_RMS:
        raise VoiceEnrollmentError(
            "VOICE_SAMPLE_TOO_QUIET",
            "Âm lượng mẫu giọng nói quá nhỏ hoặc chủ yếu là tiếng ồn nền. Vui lòng đọc rõ hơn gần micro.",
        )
    return voiced_samples.astype("<i2").tobytes(), round(voiced_duration, 2), round(voiced_rms, 6)


def _slice_windows(pcm_bytes: bytes) -> list[bytes]:
    """Chia PCM16 16kHz đã lọc khoảng lặng thành tối đa 6 cửa sổ trượt 3.5s (hop 2.0s)."""
    samples = np.frombuffer(pcm_bytes, dtype="<i2")
    win_samples = int(WINDOW_SECONDS * VOICE_SAMPLE_RATE)
    hop_samples = int(WINDOW_HOP_SECONDS * VOICE_SAMPLE_RATE)
    if len(samples) <= int(4.0 * VOICE_SAMPLE_RATE):
        return [pcm_bytes]

    windows: list[bytes] = []
    pos = 0
    while pos + win_samples <= len(samples) and len(windows) < MAX_WINDOWS:
        windows.append(samples[pos : pos + win_samples].tobytes())
        pos += hop_samples

    tail_start = max(0, len(samples) - win_samples)
    if len(windows) < MAX_WINDOWS and (
        not windows or tail_start > pos - hop_samples + int(0.8 * VOICE_SAMPLE_RATE)
    ):
        windows.append(samples[tail_start:].tobytes())
    return windows or [pcm_bytes]


async def enroll_voice_sample(
    audio_bytes: bytes,
    *,
    embed_url: str = "",
    embed_fn: VoiceEmbedCallback | None = None,
    timeout_seconds: float = 10.0,
) -> EnrolledVoiceSample:
    """Chuẩn hóa mẫu giọng nói, lọc khoảng lặng, gọi WeSpeaker đa cửa sổ và kiểm tra nhất quán."""
    pcm_bytes, duration, rms = await asyncio.to_thread(decode_to_pcm16_mono_16k, audio_bytes)
    voiced_pcm, _voiced_duration, voiced_rms = await asyncio.to_thread(extract_voiced_pcm16, pcm_bytes)

    callback = embed_fn or build_http_embedder(embed_url, timeout_seconds=timeout_seconds)
    if callback is None:
        raise VoiceEnrollmentError(
            "SPEAKER_EMBED_UNAVAILABLE",
            "Dịch vụ trích xuất giọng nói (speaker-embed) chưa được cấu hình.",
            status_code=503,
        )

    windows = _slice_windows(voiced_pcm)
    vectors: list[list[float]] = []
    for window_pcm in windows:
        raw = await callback(window_pcm, VOICE_SAMPLE_RATE)
        unit = _unit_vector(raw)
        if unit is not None:
            vectors.append(unit)

    if not vectors:
        raise VoiceEnrollmentError(
            "SPEAKER_EMBED_UNAVAILABLE",
            "Không thể trích xuất đặc trưng giọng nói từ dịch vụ speaker-embed. Vui lòng thử lại sau.",
            status_code=503,
        )

    dim = len(vectors[0])
    if any(len(vec) != dim for vec in vectors):
        raise VoiceEnrollmentError(
            "VOICE_EMBEDDING_INVALID",
            "Vector giọng nói trả về không đồng nhất kích thước.",
            status_code=502,
        )

    summed = [sum(vec[i] for vec in vectors) for i in range(dim)]
    centroid = _unit_vector(summed)
    if centroid is None:
        raise VoiceEnrollmentError("VOICE_EMBEDDING_INVALID", "Không thể tổng hợp vector giọng nói hợp lệ.")

    # Kiểm tra nhất quán chặt giữa các cửa sổ để loại mẫu lẫn nhiều người nói hoặc tạp âm nặng
    if len(vectors) == 2:
        if _cosine(vectors[0], vectors[1]) < MIN_INTRA_WINDOW_COSINE:
            raise VoiceEnrollmentError(
                "VOICE_SAMPLE_INCONSISTENT",
                "Mẫu giọng nói không ổn định hoặc có nhiều giọng lẫn nhau. Vui lòng thu lại ở nơi yên tĩnh.",
            )
    elif len(vectors) >= 3:
        min_sim = min(_cosine(vec, centroid) for vec in vectors)
        if min_sim < MIN_INTRA_WINDOW_COSINE:
            raise VoiceEnrollmentError(
                "VOICE_SAMPLE_INCONSISTENT",
                "Mẫu giọng nói không ổn định hoặc có nhiều giọng lẫn nhau. Vui lòng thu lại ở nơi yên tĩnh.",
            )

    return EnrolledVoiceSample(
        embedding=[round(v, 6) for v in centroid],
        embedding_model=DEFAULT_VOICE_EMBEDDING_MODEL,
        normalized_wav=pcm16_to_wav(pcm_bytes),
        duration_seconds=duration,
        rms=max(rms, voiced_rms),
    )
