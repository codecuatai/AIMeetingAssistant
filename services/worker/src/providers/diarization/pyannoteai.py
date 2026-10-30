"""Diarization cloud qua pyannoteAI: upload trực tiếp, tạo job và đọc kết quả.

Giao thức: https://docs.pyannote.ai/tutorials/how-to-upload-files
và https://docs.pyannote.ai/api-reference/diarize
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from urllib import error, request
from urllib.parse import quote, urlsplit

from infrastructure.storage import ObjectStore
from pipelines.speaker_diarization.models import SpeakerTurn


class PyannoteAiDiarizationProvider:
    def __init__(self, *, store: ObjectStore, base_url: str, api_key: str, model: str = "",
                 timeout: float = 1800, poll_seconds: float = 5, num_speakers: int | None = None,
                 min_speakers: int | None = None, max_speakers: int | None = None) -> None:
        if not base_url or not api_key or timeout <= 0 or poll_seconds <= 0:
            raise ValueError("Cần DIARIZATION_API_BASE_URL, DIARIZATION_API_KEY và timeout/poll dương")
        self.store, self.base_url, self.api_key = store, base_url.rstrip("/"), api_key
        self.model, self.timeout, self.poll_seconds = model, timeout, poll_seconds
        self.num_speakers, self.min_speakers, self.max_speakers = num_speakers, min_speakers, max_speakers

    def _send(self, method: str, path: str, *, deadline: float, payload: dict | None = None,
              upload: bytes | None = None) -> dict:
        url = path if upload is not None else f"{self.base_url}/{path}"
        headers = {"Content-Type": "application/octet-stream"} if upload is not None else {
            "Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
        }
        data = upload if upload is not None else (json.dumps(payload).encode() if payload is not None else None)
        for attempt in range(3):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Hết thời gian chờ diarization cloud; lần thử lại sẽ đọc tiếp job đã lưu")
            req = request.Request(url, data=data, headers=headers, method=method)
            try:
                with request.urlopen(req, timeout=min(60, remaining)) as response:
                    return {} if upload is not None else json.load(response)
            except error.HTTPError as exc:
                # Chỉ retry POST khi bị từ chối do giới hạn tần suất, tránh gửi trùng job.
                retryable = exc.code == 429 or (method in {"GET", "PUT"} and exc.code >= 500)
                if retryable and attempt < 2:
                    try:
                        retry_after = float((exc.headers or {}).get("Retry-After", str(2 ** attempt)))
                    except (TypeError, ValueError):
                        retry_after = 2 ** attempt
                    if not math.isfinite(retry_after) or retry_after < 0:
                        retry_after = 2 ** attempt
                    delay = min(retry_after, max(0, deadline - time.monotonic()))
                    time.sleep(delay)
                    continue
                raise RuntimeError(f"Diarization API trả HTTP {exc.code}; kiểm tra key, hạn mức và cấu hình") from exc
            except (error.URLError, OSError) as exc:
                raise RuntimeError("Không thể kết nối diarization API; job đã tạo sẽ được dùng lại khi thử tiếp") from exc
            except (ValueError, UnicodeError) as exc:
                raise RuntimeError("Diarization API trả dữ liệu JSON không hợp lệ") from exc
        raise RuntimeError("Không thể hoàn tất yêu cầu diarization API")

    def diarize(self, audio_object_key: str, *, min_speakers: int | None = None,
                max_speakers: int | None = None) -> list[SpeakerTurn]:
        explicit_bounds = min_speakers is not None or max_speakers is not None
        lo = min_speakers if explicit_bounds else self.min_speakers
        hi = max_speakers if explicit_bounds else self.max_speakers
        if (lo is not None and lo < 1) or (hi is not None and hi < 1) or (lo and hi and lo > hi):
            raise ValueError("Khoảng số speaker phải dương và min <= max")
        options: dict[str, object] = {"exclusive": True}
        if self.model:
            options["model"] = self.model
        if self.num_speakers and not explicit_bounds:
            options["numSpeakers"] = self.num_speakers
        else:
            options.update({name: value for name, value in {"minSpeakers": lo, "maxSpeakers": hi}.items() if value is not None})
        audio = self.store.get(audio_object_key)
        digest = hashlib.sha256(audio + json.dumps([self.base_url, options], sort_keys=True).encode()).hexdigest()
        checkpoint = f"{audio_object_key}.pyannoteai-{digest}.json"
        saved = json.loads(self.store.get(checkpoint)) if self.store.exists(checkpoint) else {}
        deadline = time.monotonic() + self.timeout
        if "output" in saved:
            return self._turns(saved["output"])
        job_id = saved.get("jobId")
        if not job_id:
            # Upload bytes từ object store lên URL tạm do provider cấp; không gửi URL LocalStack.
            media_url = f"media://meeting-{digest}.wav"
            upload = self._send("POST", "media/input", deadline=deadline, payload={"url": media_url})
            signed_url = upload.get("url") if isinstance(upload, dict) else None
            if not isinstance(signed_url, str) or urlsplit(signed_url).scheme != "https":
                raise RuntimeError("Diarization API không cấp URL upload HTTPS hợp lệ")
            self._send("PUT", signed_url, deadline=deadline, upload=audio)
            job = self._send("POST", "diarize", deadline=deadline, payload={"url": media_url, **options})
            job_id = job.get("jobId") if isinstance(job, dict) else None
            if not isinstance(job_id, str) or not job_id:
                raise RuntimeError("Diarization API không trả jobId hợp lệ")
            self.store.put(checkpoint, json.dumps({"jobId": job_id}).encode(), content_type="application/json")
        while time.monotonic() < deadline:
            result = self._send("GET", f"jobs/{quote(str(job_id), safe='')}", deadline=deadline)
            if not isinstance(result, dict):
                raise RuntimeError("Diarization API trả trạng thái job không hợp lệ")
            status = result.get("status")
            if status == "succeeded":
                output = result.get("output")
                turns = self._turns(output)
                self.store.put(checkpoint, json.dumps({"jobId": job_id, "output": output}).encode(), content_type="application/json")
                return turns
            if status in {"failed", "canceled", "cancelled"}:
                # Job đã thất bại được phép tạo lại ở lần retry tiếp theo.
                self.store.put(checkpoint, b"{}", content_type="application/json")
                raise RuntimeError("Job diarization cloud thất bại hoặc bị hủy")
            if status not in {"created", "pending", "queued", "running", "processing"}:
                raise RuntimeError("Diarization API trả trạng thái job không được hỗ trợ")
            time.sleep(min(self.poll_seconds, max(0, deadline - time.monotonic())))
        raise TimeoutError("Hết thời gian chờ diarization cloud; lần thử lại sẽ đọc tiếp job đã lưu")

    @staticmethod
    def _turns(output: object) -> list[SpeakerTurn]:
        try:
            rows = output.get("exclusiveDiarization", output.get("diarization"))
            if not isinstance(rows, list):
                raise ValueError
            labels: dict[str, str] = {}
            turns = []
            for row in sorted(rows, key=lambda row: (float(row["start"]), float(row["end"]))):
                start, end = float(row["start"]), float(row["end"])
                speaker = row["speaker"]
                if not isinstance(speaker, str) or not speaker or not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
                    raise ValueError
                label = labels.setdefault(speaker, f"SPEAKER_{len(labels):02d}")
                turns.append(SpeakerTurn(label, start, end))
            return turns
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("Diarization API trả speaker/timestamp không hợp lệ") from exc
