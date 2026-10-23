"""Nemotron 3 diarization through the local NeMo-Speech.cpp HTTP server."""

from __future__ import annotations

import json
import math
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from infrastructure.storage import ObjectStore
from pipelines.speaker_diarization.models import SpeakerTurn


class NemotronDiarizationProvider:
    def __init__(self, *, store: ObjectStore, base_url: str, api_key: str = "", timeout: int = 3600) -> None:
        self.store = store
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout = timeout

    def diarize(
        self,
        audio_object_key: str,
        *,
        min_speakers: int | None = None,
        max_speakers: int | None = None,
    ) -> list[SpeakerTurn]:
        if min_speakers is not None or max_speakers is not None:
            raise ValueError("Nemotron 3 detects speakers automatically; speaker bounds are unsupported")
        audio = self.store.get(audio_object_key)
        boundary = "----nemo-" + uuid.uuid4().hex
        body = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"meeting.wav\"\r\n"
            "Content-Type: audio/wav\r\n\r\n"
        ).encode() + audio + f"\r\n--{boundary}--\r\n".encode()
        headers = {"Content-Type": f"multipart/form-data; boundary={boundary}"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = Request(f"{self.base_url}/v1/audio/diarizations", data=body, headers=headers)
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.load(response)
        except (HTTPError, URLError, TimeoutError) as exc:
            raise RuntimeError(f"Nemotron diarization server unavailable: {exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("segments"), list):
            raise RuntimeError("Nemotron returned an invalid diarization response")
        turns = []
        for row in payload["segments"]:
            start, end, speaker = float(row["start"]), float(row["end"]), int(row["speaker"])
            if not math.isfinite(start) or not math.isfinite(end) or speaker < 1 or end <= start:
                continue
            turns.append(SpeakerTurn(f"SPEAKER_{speaker - 1:02d}", start, end))
        return sorted(turns, key=lambda turn: (turn.start_time, turn.end_time))
