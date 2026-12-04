"""Gemini xử lý một bản ghi để lấy cả lời nói và nhãn người nói.

ASR và diarization dùng chung kết quả đã lưu trong object store. Bởi vậy retry
giai đoạn thứ hai không upload hoặc tính phí nhận dạng cùng audio thêm lần nữa.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
from urllib import error, request
from urllib.parse import urlsplit

from ai_runtime import ApiKeyPool, ApiQuotaError, is_quota_error
from pipelines.speaker_diarization.models import SpeakerTurn
from pipelines.speech_to_text.models import TranscriptSegment, TranscriptWord
from .gemini_transcript import (
    IncompleteTranscriptionError, coverage_issues, parse_response, prepend_samples,
    slice_wav, speaker_labels, wav_info,
    lexical,
    active_seconds,
)


class GeminiSpeechProvider:
    """Adapter chung cho hai cổng ASR và diarization của pipeline."""

    max_chunk_seconds = 120
    cache_version = 3
    validation_version = 4
    overlap_seconds = 2

    def __init__(self, *, store, base_url: str, api_key: str, model: str,
                 timeout: float = 1800, api_keys: tuple[str, ...] = (),
                 language: str = "vi", chunk_seconds: int = 120,
                 redis_url: str = "", rpm: int = 3, tpm: int = 10000) -> None:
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
        if not 30 <= chunk_seconds <= 240 or rpm < 1 or tpm < 1000:
            raise ValueError("Cấu hình chunk/quota Gemini ASR không hợp lệ")
        self.max_chunk_seconds = chunk_seconds
        self.language = language
        self.partial_segments = []
        self.quality = {}
        self._limiter = None
        self._exhausted_keys = set()
        if redis_url:
            from .gemini_rate_limit import GeminiRateLimiter
            self._limiter = GeminiRateLimiter(redis_url, model, rpm, tpm)

    def transcribe_with_progress(self, audio_object_key, glossary=(), *, on_progress):
        """Publish validated chunks; live microphone streaming is a separate API."""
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
        config = json.dumps([self.cache_version, self.model, self.language,
                             self.max_chunk_seconds, self.overlap_seconds])
        fingerprint = hashlib.sha256(audio + config.encode()).hexdigest()
        root = f"asr-cache/gemini-v{self.cache_version}/{fingerprint}"
        cache_key = f"{root}/complete.json"
        if self.store.exists(cache_key):
            result = json.loads(self.store.get(cache_key))
            if result.get("quality", {}).get("validationVersion") == self.validation_version:
                self.quality = result["quality"]
                return result
        segments, turns = [], []
        self.partial_segments = segments
        params, _ = wav_info(audio)
        duration = params.nframes / params.framerate
        if duration <= 0:
            raise ValueError("Audio không có mẫu âm thanh")
        samples, manifest = {}, []
        next_speaker = 0

        def process(start, end, depth=0):
            nonlocal next_speaker
            left, right = max(0, start - self.overlap_seconds), min(duration, end + self.overlap_seconds)
            body = slice_wav(audio, left, right)
            request_audio, anchors, prefix = prepend_samples(body, samples)
            request_params, _ = wav_info(request_audio)
            request_duration = request_params.nframes / request_params.framerate
            data, raw_key = self._response(root, request_audio)
            words, issues, _ = parse_response(data, request_duration)
            is_tail = (end >= duration - 0.5)
            issues += coverage_issues(request_audio, words, prefix + start - left, prefix + end - left, is_tail=is_tail)
            unique_issues = sorted(set(issues))
            entry = {"start": start, "end": end, "contextStart": left, "contextEnd": right,
                     "prefixSeconds": prefix, "speakerReferences": anchors,
                     "inputSeconds": request_duration, "responseKey": raw_key, "issues": unique_issues}
            manifest.append(entry)
            self.store.put(f"{root}/manifest.json", json.dumps(manifest).encode(), content_type="application/json")
            if unique_issues:
                only_collapsed = unique_issues == ["collapsed_spacing"]
                max_depth = 2 if only_collapsed else 1
                if depth < max_depth and end - start > 15:
                    middle = (start + end) / 2
                    process(start, middle, depth + 1)
                    process(middle, end, depth + 1)
                    return
                if not only_collapsed:
                    reason = ("mốc thời gian không hợp lệ" if any("timing" in issue or "timestamp" in issue for issue in unique_issues)
                              else "chưa căn chỉnh đủ lời nói" if "text_annotation_mismatch" in unique_issues
                              else "còn âm thanh cần kiểm tra")
                    left_label = f"{int(start) // 60:02d}:{int(start) % 60:02d}"
                    right_label = f"{int(end) // 60:02d}:{int(end) % 60:02d}"
                    raise IncompleteTranscriptionError(
                        f"ASR chưa hoàn tất đoạn {left_label}–{right_label}: {reason}. "
                        "Đã giữ kết quả nhận được; hãy thử lại đoạn lỗi."
                    )
            labels, next_speaker = speaker_labels(words, anchors, next_speaker)
            group, current_label = [], ""
            for word in words:
                midpoint = (word["start_time"] + word["end_time"]) / 2 - prefix + left
                # Ownership by the non-overlapping core retains boundary words
                # while context/voice samples are excluded from the transcript.
                if not start <= midpoint < end:
                    continue
                label = labels[word["speaker"]]
                item = {"start_time": max(0, word["start_time"] - prefix + left),
                        "end_time": min(duration, word["end_time"] - prefix + left), "text": word["text"]}
                previous = group[-1] if group else segments[-1]["words"][-1] if segments else None
                if previous and lexical(previous["text"]) == lexical(item["text"]):
                    overlap = min(previous["end_time"], item["end_time"]) - max(previous["start_time"], item["start_time"])
                    if overlap > 0.7 * min(previous["end_time"] - previous["start_time"], item["end_time"] - item["start_time"]):
                        continue
                if group and (label != current_label or item["start_time"] - group[-1]["end_time"] > 3):
                    self._append_group(segments, turns, group, current_label)
                    group = []
                group.append(item)
                current_label = label
            if group:
                self._append_group(segments, turns, group, current_label)
            for segment, turn in zip(segments, turns):
                label = turn["speaker_label"]
                if label not in samples and label != "SPEAKER_UNKNOWN" and segment["end"] - segment["start"] >= 1.5:
                    samples[label] = slice_wav(audio, segment["start"], min(segment["end"], segment["start"] + 4))
            self._prefix_text = " ".join(row["text"] for row in segments)
            if self._on_progress is not None:
                self._on_progress(self._prefix_text)

        for start in range(0, math.ceil(duration), self.max_chunk_seconds):
            process(float(start), min(duration, start + self.max_chunk_seconds))
        # Short closing acknowledgements can be lost next to outro music without
        # creating a 12-second gap. Verify that tail once with compact context;
        # do not require background music to produce words or invent speech.
        last_end = max((row["end"] for row in segments), default=duration)
        tail_check = {"checked": False, "newWords": 0}
        if 5 <= duration - last_end <= 15 and active_seconds(audio, last_end, duration) >= 1:
            left = float(max(0, math.floor(last_end - 3)))
            data, raw_key = self._response(root, slice_wav(audio, left, duration))
            words, issues, _ = parse_response(data, duration - left)
            issues = [issue for issue in issues if issue != "uncovered_active_audio"]
            if issues:
                raise IncompleteTranscriptionError("ASR chưa kiểm tra xong lời ở cuối bản ghi; hãy thử lại")
            previous_words = [(w, t["speaker_label"]) for row, t in zip(segments, turns) for w in row["words"]]
            votes = {}
            for word in words:
                for old, label in previous_words:
                    if lexical(word["text"]) == lexical(old["text"]) and abs(word["start_time"] + left - old["start_time"]) < 0.75:
                        choices = votes.setdefault(word["speaker"], {})
                        choices[label] = choices.get(label, 0) + 1
            for word in words:
                start, end = word["start_time"] + left, word["end_time"] + left
                if start < last_end - 0.2 or end <= last_end + 0.2:
                    continue
                candidates = sorted(votes.get(word["speaker"], {}).items(), key=lambda pair: pair[1], reverse=True)
                label = candidates[0][0] if candidates and candidates[0][1] >= 2 and (len(candidates) == 1 or candidates[0][1] > candidates[1][1]) else "SPEAKER_UNKNOWN"
                self._append_group(segments, turns, [{"start_time": start, "end_time": end, "text": word["text"]}], label)
                tail_check["newWords"] += 1
            tail_check["checked"] = True
            manifest.append({"kind": "tail_verification", "start": left, "end": duration,
                             "responseKey": raw_key, "issues": []})
            self.store.put(f"{root}/manifest.json", json.dumps(manifest).encode(), content_type="application/json")
        if sum(not row["issues"] and row.get("kind") != "tail_verification" for row in manifest) > 1:
            # A brief unanchored label in a later independent request is not
            # evidence of an additional person. Keep the words, leave identity
            # unknown instead of multiplying speakers at chunk boundaries.
            for turn in turns:
                if turn["speaker_label"] not in samples:
                    turn["speaker_label"] = "SPEAKER_UNKNOWN"
        self.quality = {"status": "complete", "sourceDuration": duration,
                        "processedSeconds": duration, "chunkCount": sum(not row["issues"] and row.get("kind") != "tail_verification" for row in manifest),
                        "repairCount": sum(bool(row["issues"]) for row in manifest),
                        "cacheVersion": self.cache_version, "validationVersion": self.validation_version,
                        "tailVerification": tail_check}
        result = {"segments": segments, "turns": turns, "quality": self.quality}
        self.store.put(cache_key, json.dumps(result, ensure_ascii=False).encode(),
                       content_type="application/json")
        return result

    def _response(self, root: str, audio: bytes) -> tuple[dict, str]:
        raw_key = f"{root}/responses/{hashlib.sha256(audio).hexdigest()}.json"
        if self.store.exists(raw_key):
            return json.loads(self.store.get(raw_key)), raw_key
        callback, self._on_progress = self._on_progress, None
        try:
            data = self._recognize(audio)
        finally:
            self._on_progress = callback
        data = {"status": data.get("status"), "usage": data.get("usage"), "steps": [
            {"type": step.get("type"), "content": [
                {"text": item.get("text", ""), "annotations": item.get("annotations", [])}
                for item in step.get("content", []) if item.get("type") in (None, "text")
            ]} for step in data.get("steps", []) if step.get("type") in (None, "model_output")
        ]}
        self.store.put(raw_key, json.dumps(data, ensure_ascii=False).encode(), content_type="application/json")
        return data, raw_key

    @staticmethod
    def _append_group(segments: list, turns: list, words: list[dict], speaker: str) -> None:
        text = re.sub(r"\s+([,.!?;:])", r"\1", " ".join(word["text"].strip() for word in words))
        start, end = words[0]["start_time"], max(word["end_time"] for word in words)
        segments.append({"start": start, "end": end, "text": text, "words": words})
        turns.append({"speaker_label": speaker, "start_time": start, "end_time": end})

    def _recognize(self, audio: bytes) -> dict:
        """Try each configured credential once before reporting exhausted quota."""
        for _ in range(self._key_pool.count):
            key = self._key_pool.next_key()
            if key in self._exhausted_keys:
                continue
            try:
                return self._recognize_with_key(audio, key)
            except Exception as exc:
                is_server_error = "HTTP 503" in str(exc) or "HTTP 502" in str(exc) or "HTTP 504" in str(exc)
                if not (is_quota_error(exc) or is_server_error):
                    raise
                self._exhausted_keys.add(key)
                # An interrupted stream may have published a partial hypothesis.
                # Keep completed chunks, but retract the failed chunk before retry.
                if self._on_progress is not None:
                    self._on_progress(self._prefix_text)
        raise ApiQuotaError("Tất cả API key Gemini đã cấu hình đều đạt hạn mức") from None

    def _recognize_with_key(self, audio: bytes, api_key: str) -> dict:
        """Upload WAV bằng Files API, rồi gọi Interactions API một lần."""
        if self._limiter is not None:
            params, _ = wav_info(audio)
            self._limiter.acquire(params.nframes / params.framerate)
        # Chọn một key cho toàn bộ request để upload, interaction và polling
        # luôn thuộc cùng một credential; request kế tiếp sẽ xoay sang key khác.
        headers = {"x-goog-api-key": api_key}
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
        if self.language:
            payload["generation_config"]["transcription_config"]["language_codes"] = [self.language]
        if self._on_progress is not None:
            payload["stream"] = True
        call = request.Request(f"{self.base_url}/v1beta/interactions", method="POST",
                               data=json.dumps(payload).encode(),
                               headers={**headers, "Content-Type": "application/json"})
        for attempt in range(3):
            try:
                with self._open(call) as response:
                    if self._on_progress is not None and "text/event-stream" in response.headers.get("Content-Type", ""):
                        return self._stream_result(response)
                    result = json.load(response)
                break
            except Exception as exc:
                if attempt == 2 or not ("HTTP 503" in str(exc) or "HTTP 502" in str(exc) or "HTTP 504" in str(exc)):
                    raise
                time.sleep((2.0, 5.0)[min(attempt, 1)])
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
