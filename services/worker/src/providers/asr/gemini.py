"""Gemini xử lý một bản ghi để lấy cả lời nói và nhãn người nói.

ASR và diarization dùng chung kết quả đã lưu trong object store. Bởi vậy retry
giai đoạn thứ hai không upload hoặc tính phí nhận dạng cùng audio thêm lần nữa.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import time
import wave
from urllib import error, request
from urllib.parse import urlsplit

from ai_runtime import ApiKeyPool, ApiQuotaError, is_quota_error
from pipelines.speaker_diarization.models import SpeakerTurn
from pipelines.speech_to_text.models import TranscriptSegment, TranscriptWord


class GeminiSpeechProvider:
    """Adapter chung cho hai cổng ASR và diarization của pipeline."""

    max_chunk_seconds = 25 * 60  # Giới hạn Gemini là 30 phút khi bật diarization.

    def __init__(self, *, store, base_url: str, api_key: str, model: str,
                 timeout: float = 1800, api_keys: tuple[str, ...] = ()) -> None:
        if not api_key or not model or not base_url:
            raise ValueError("Gemini cần model, BASE_URL và API key")
        self.store = store
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._key_pool = ApiKeyPool(api_keys or (api_key,))
        self.model = model
        self.timeout = timeout
        self._on_progress = None
        self._prefix_text = ""

    def transcribe_with_progress(self, audio_object_key, glossary=(), *, on_progress):
        """Stream the same recognition request; retain one global speaker context."""
        self._on_progress = on_progress
        self._prefix_text = ""
        try:
            result = self.transcribe(audio_object_key, glossary)
            on_progress(" ".join(row.text for row in result))
            return result
        finally:
            self._on_progress = None
            self._prefix_text = ""

    def transcribe(self, audio_object_key: str, glossary=()) -> list[TranscriptSegment]:
        """Lấy đoạn lời nói có mốc thời gian từ cùng kết quả Gemini."""
        result = self._result(audio_object_key)
        return [TranscriptSegment(
            source_id=f"s{index}", start_time=row["start"], end_time=row["end"],
            text=row["text"], words=tuple(TranscriptWord(**word) for word in row["words"]),
        ) for index, row in enumerate(result["segments"], 1)]

    def diarize(self, audio_object_key: str, *, min_speakers: int | None = None,
                max_speakers: int | None = None) -> list[SpeakerTurn]:
        """Trả các lượt nói từ chính phản hồi đã dùng cho ASR."""
        if min_speakers is not None or max_speakers is not None:
            raise ValueError("Gemini tự xác định số speaker; không hỗ trợ min/max")
        return [SpeakerTurn(**row) for row in self._result(audio_object_key)["turns"]]

    def _result(self, audio_object_key: str) -> dict:
        audio = self.store.get(audio_object_key)
        fingerprint = hashlib.sha256(audio + self.model.encode()).hexdigest()
        cache_key = f"{audio_object_key}.gemini-{fingerprint}.json"
        if self.store.exists(cache_key):
            return json.loads(self.store.get(cache_key))
        segments, turns = [], []
        next_speaker = 0
        for offset, chunk in self._chunks(audio):
            self._prefix_text = " ".join(row["text"] for row in segments)
            data = self._recognize(chunk)
            words = []
            for step in data.get("steps", []):
                for content in step.get("content", []):
                    for item in content.get("annotations", []):
                        if item.get("type") == "word_info":
                            words.append(item)
            if not words:
                if any(str(content.get("text", "")).strip() for step in data.get("steps", [])
                       for content in step.get("content", [])):
                    raise RuntimeError("Gemini trả văn bản nhưng thiếu timestamp/speaker; không thể căn chỉnh")
                continue
            labels: dict[str, str] = {}
            group: list[dict] = []
            current_label = ""
            valid_word_count = 0
            for item in words:
                try:
                    start = offset + self._seconds(item["start_offset"])
                    end = offset + self._seconds(item["end_offset"])
                    speaker = str(item["speaker"])
                    text = str(item["text"])
                except (KeyError, TypeError, ValueError):
                    # Gemini đôi lúc chèn một annotation thiếu timestamp. Bỏ
                    # riêng annotation đó để không làm hỏng cả bản ghi dài.
                    continue
                if not speaker or not text.strip() or end < start:
                    # Một số từ rất ngắn có thể có mốc đảo hoặc rỗng; các từ
                    # hợp lệ xung quanh vẫn đủ để tạo transcript và speaker turn.
                    continue
                if end == start:
                    # Gemini đôi khi làm tròn từ rất ngắn (ví dụ "I") về 0 giây.
                    end = start + 0.01
                valid_word_count += 1
                if speaker not in labels:
                    labels[speaker] = f"SPEAKER_{next_speaker:02d}"
                    next_speaker += 1
                label = labels[speaker]
                if group and (label != current_label or start - group[-1]["end_time"] > 3):
                    self._append_group(segments, turns, group, current_label)
                    group = []
                group.append({"start_time": start, "end_time": end, "text": text})
                current_label = label
            if group:
                self._append_group(segments, turns, group, current_label)
            if valid_word_count == 0:
                raise RuntimeError("Gemini trả phản hồi nhưng không có word_info hợp lệ")
        result = {"segments": segments, "turns": turns}
        self.store.put(cache_key, json.dumps(result, ensure_ascii=False).encode(),
                       content_type="application/json")
        return result

    @staticmethod
    def _append_group(segments: list, turns: list, words: list[dict], speaker: str) -> None:
        text = re.sub(r"\s+([,.!?;:])", r"\1", " ".join(word["text"].strip() for word in words))
        start, end = words[0]["start_time"], max(word["end_time"] for word in words)
        segments.append({"start": start, "end": end, "text": text, "words": words})
        turns.append({"speaker_label": speaker, "start_time": start, "end_time": end})

    @staticmethod
    def _seconds(value: str) -> float:
        match = re.fullmatch(r"(\d+(?:\.\d+)?)s", str(value))
        if not match:
            raise ValueError("invalid Gemini timestamp")
        return float(match.group(1))

    def _chunks(self, audio: bytes) -> list[tuple[float, bytes]]:
        """Chia WAV dài trước khi gọi Gemini để tuân thủ giới hạn 30 phút."""
        try:
            with wave.open(io.BytesIO(audio), "rb") as source:
                if source.getnframes() / source.getframerate() <= self.max_chunk_seconds:
                    return [(0.0, audio)]
                params = source.getparams()
                frames_per_chunk = params.framerate * self.max_chunk_seconds
                chunks = []
                while True:
                    offset = source.tell() / params.framerate
                    frames = source.readframes(frames_per_chunk)
                    if not frames:
                        break
                    buffer = io.BytesIO()
                    with wave.open(buffer, "wb") as target:
                        target.setparams(params)
                        target.writeframes(frames)
                    chunks.append((offset, buffer.getvalue()))
                return chunks
        except (wave.Error, EOFError, ZeroDivisionError) as exc:
            raise ValueError("Gemini cần audio WAV đã chuẩn hóa") from exc

    def _recognize(self, audio: bytes) -> dict:
        """Upload WAV bằng Files API, rồi gọi Interactions API một lần."""
        # Chọn một key cho toàn bộ request để upload, interaction và polling
        # luôn thuộc cùng một credential; request kế tiếp sẽ xoay sang key khác.
        headers = {"x-goog-api-key": self._key_pool.next_key()}
        start = request.Request(
            f"{self.base_url}/upload/v1beta/files", data=b'{"file":{}}', method="POST",
            headers={**headers, "Content-Type": "application/json",
                     "X-Goog-Upload-Protocol": "resumable",
                     "X-Goog-Upload-Command": "start",
                     "X-Goog-Upload-Header-Content-Length": str(len(audio)),
                     "X-Goog-Upload-Header-Content-Type": "audio/wav"},
        )
        with self._open(start) as response:
            upload_url = response.headers.get("X-Goog-Upload-URL", "")
        # URL upload mang token tạm. Chỉ gửi bytes tới đúng host của Gemini.
        if urlsplit(upload_url).scheme != "https" or urlsplit(upload_url).hostname != urlsplit(self.base_url).hostname:
            raise RuntimeError("Gemini trả upload URL không hợp lệ")
        upload = request.Request(upload_url, data=audio, method="POST", headers={
            "Content-Type": "audio/wav", "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize"})
        with self._open(upload) as response:
            file_uri = json.load(response).get("file", {}).get("uri")
        if not isinstance(file_uri, str) or not file_uri.startswith("https://"):
            raise RuntimeError("Gemini không trả URI của audio đã upload")
        payload = {
            "model": self.model,
            "input": [{"type": "audio", "uri": file_uri, "mime_type": "audio/wav"}],
            "generation_config": {"transcription_config": {"mode": {
                "type": "verbatim", "diarization_mode": "speaker",
                "timestamp_granularities": ["word"],
            }}},
        }
        if self._on_progress is not None:
            payload["stream"] = True
        call = request.Request(f"{self.base_url}/v1beta/interactions", method="POST",
                               data=json.dumps(payload).encode(),
                               headers={**headers, "Content-Type": "application/json"})
        with self._open(call) as response:
            if self._on_progress is not None and "text/event-stream" in response.headers.get("Content-Type", ""):
                return self._stream_result(response)
            result = json.load(response)
        deadline = time.monotonic() + self.timeout
        while result.get("status") == "in_progress":
            if time.monotonic() >= deadline:
                raise TimeoutError("Gemini transcribe quá thời gian chờ")
            time.sleep(2)
            interaction_id = str(result.get("id", "")).removeprefix("interactions/")
            if not interaction_id or "/" in interaction_id:
                raise RuntimeError("Gemini trả interaction ID không hợp lệ")
            poll = request.Request(f"{self.base_url}/v1beta/interactions/{interaction_id}",
                                   headers=headers)
            with self._open(poll) as response:
                result = json.load(response)
        if result.get("status") != "completed":
            raise RuntimeError(f"Gemini transcribe kết thúc với trạng thái {result.get('status', 'unknown')}")
        return result

    def _stream_result(self, response):
        """Assemble documented Interactions SSE without exposing reasoning deltas."""
        steps, completed, final = {}, False, None
        data = []
        last_emit = 0.0

        def consume(lines):
            nonlocal completed, final, last_emit
            raw = "\n".join(lines)
            if not raw or raw == "[DONE]":
                return
            event = json.loads(raw)
            kind = event.get("event_type", "")
            index = event.get("index", 0)
            if kind == "step.start":
                steps[index] = {"type": event.get("step", {}).get("type"), "text": "", "annotations": []}
            elif kind == "step.delta":
                step = steps.get(index)
                if not step or step["type"] != "model_output":
                    return
                delta = event.get("delta", {})
                if delta.get("type") == "text":
                    step["text"] += delta.get("text", "")
                elif delta.get("type") == "text_annotation_delta":
                    step["annotations"].extend(delta.get("annotations", []))
                now = time.monotonic()
                if now - last_emit >= 0.5:
                    self._on_progress(" ".join([self._prefix_text, *[row["text"] for row in steps.values() if row["type"] == "model_output"]]).strip())
                    last_emit = now
            elif kind == "interaction.completed":
                completed = True
                final = event.get("interaction", {})
            elif kind in {"error", "interaction.failed"}:
                failure = event.get("error", {})
                if str(failure.get("code", "")) in {"429", "402"}:
                    raise ApiQuotaError("Gemini API đã đạt hạn mức")
                raise RuntimeError("Gemini transcription stream failed")

        for line in response:
            line = line.decode("utf-8").rstrip("\r\n")
            if not line:
                consume(data)
                data = []
            elif line.startswith("data:"):
                data.append(line[5:].lstrip(" "))
        consume(data)
        if not completed:
            raise RuntimeError("Gemini transcription stream disconnected before completion")
        if final and final.get("steps"):
            return final
        return {"status": "completed", "steps": [
            {"content": [{"text": step["text"], "annotations": step["annotations"]}]}
            for step in steps.values() if step["type"] == "model_output"
        ]}

    @staticmethod
    def _open(req: request.Request):
        try:
            return request.urlopen(req, timeout=180)
        except error.HTTPError as exc:
            if is_quota_error(exc):
                raise ApiQuotaError("Gemini API đã đạt hạn mức") from None
            # Không đưa body/header phản hồi vào log để tránh lộ key hoặc URI upload.
            raise RuntimeError(f"Gemini API trả HTTP {exc.code}; kiểm tra key, quota và model") from None
        except error.URLError:
            raise RuntimeError("Không thể kết nối Gemini API") from None
