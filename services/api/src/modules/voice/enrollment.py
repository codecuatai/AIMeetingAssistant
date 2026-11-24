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
MAX_ENROLLMENT_SECONDS = 60.0
MAX_ENROLLMENT_BYTES = 20_000_000
MIN_ENROLLMENT_RMS = 0.004
MIN_INTRA_WINDOW_COSINE = 0.35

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


def _slice_windows(pcm_bytes: bytes) -> list[bytes]:
    """Chia PCM16 16kHz thành 2-3 cửa sổ đại diện (mỗi cửa sổ tối đa 4 giây) để kiểm tra nhất quán."""
    total_samples = len(pcm_bytes) // 2
    duration = total_samples / float(VOICE_SAMPLE_RATE)
    window_count = 3 if duration >= 8.0 else 2
    window_samples = min(int(4.0 * VOICE_SAMPLE_RATE), max(int(2.0 * VOICE_SAMPLE_RATE), total_samples // window_count))
    if window_samples >= total_samples:
        return [pcm_bytes]
    step = (total_samples - window_samples) / float(max(1, window_count - 1))
    slices: list[bytes] = []
    for idx in range(window_count):
        start = int(round(idx * step))
        end = min(total_samples, start + window_samples)
        slices.append(pcm_bytes[start * 2 : end * 2])
    return slices


async def enroll_voice_sample(
    audio_bytes: bytes,
    *,
    embed_url: str = "",
    embed_fn: VoiceEmbedCallback | None = None,
    timeout_seconds: float = 10.0,
) -> EnrolledVoiceSample:
    """Chuẩn hóa mẫu giọng nói, gọi WeSpeaker theo nhiều cửa sổ và tính centroid vector chuẩn hóa."""
    pcm_bytes, duration, rms = await asyncio.to_thread(decode_to_pcm16_mono_16k, audio_bytes)

    callback = embed_fn or build_http_embedder(embed_url, timeout_seconds=timeout_seconds)
    if callback is None:
        raise VoiceEnrollmentError(
            "SPEAKER_EMBED_UNAVAILABLE",
            "Dịch vụ trích xuất giọng nói (speaker-embed) chưa được cấu hình.",
            status_code=503,
        )

    windows = _slice_windows(pcm_bytes)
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

    # Kiểm tra nhất quán giữa các cửa sổ để phát hiện mẫu bị lẫn nhiều người nói hoặc nhiễu nặng
    if len(vectors) >= 2:
        pair_scores = [
            _cosine(vectors[i], vectors[j])
            for i in range(len(vectors))
            for j in range(i + 1, len(vectors))
        ]
        if max(pair_scores) < MIN_INTRA_WINDOW_COSINE:
            raise VoiceEnrollmentError(
                "VOICE_SAMPLE_INCONSISTENT",
                "Mẫu giọng nói không ổn định hoặc có nhiều giọng lẫn nhau. Vui lòng thu lại ở nơi yên tĩnh.",
            )

    summed = [sum(vec[i] for vec in vectors) for i in range(dim)]
    centroid = _unit_vector(summed)
    if centroid is None:
        raise VoiceEnrollmentError("VOICE_EMBEDDING_INVALID", "Không thể tổng hợp vector giọng nói hợp lệ.")

    return EnrolledVoiceSample(
        embedding=[round(v, 6) for v in centroid],
        embedding_model=DEFAULT_VOICE_EMBEDDING_MODEL,
        normalized_wav=pcm16_to_wav(pcm_bytes),
        duration_seconds=duration,
        rms=rms,
    )
