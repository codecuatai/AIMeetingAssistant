"""Dịch vụ HTTP nội bộ trích xuất vector giọng nói (WeSpeaker) giữ ấm sẵn trong RAM."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import numpy as np

from pipelines.speaker_diarization.acoustic import _inference, _unit

logger = logging.getLogger(__name__)
MODEL_NAME = "pyannote/wespeaker-voxceleb-resnet34-LM"


class _WarmEmbedder:
    """Giữ WeSpeaker ResNet34 trong RAM và chạy trích xuất embedding an toàn luồng."""

    def __init__(self, model_dir: str) -> None:
        self.model_dir = model_dir
        self._lock = threading.Lock()
        self._ready = False
        self._infer: Any = None
        self._torch: Any = None

    @property
    def ready(self) -> bool:
        return self._ready

    def warmup(self) -> None:
        import torch

        cpu_count = os.cpu_count() or 2
        torch.set_num_threads(max(1, min(4, cpu_count)))
        started = time.perf_counter()
        infer = _inference(MODEL_NAME, self.model_dir)
        # Chạy trước 1 lượt 1s audio giả để làm nóng đồ thị PyTorch/MKL trước khi mở /health.
        dummy = torch.zeros((1, 16000), dtype=torch.float32)
        infer({"waveform": dummy, "sample_rate": 16000})
        self._torch = torch
        self._infer = infer
        self._ready = True
        logger.info("Speaker embedder warmed in %.2fs (model_dir=%s)", time.perf_counter() - started, self.model_dir)

    def embed_pcm16(self, pcm: bytes, sample_rate: int = 16000) -> dict[str, Any]:
        if not self._ready or self._infer is None or self._torch is None:
            raise RuntimeError("Speaker embedder is warming up")
        if sample_rate <= 0 or len(pcm) < 2 or len(pcm) % 2 != 0:
            raise ValueError("Invalid PCM16 mono payload")
        samples = np.frombuffer(pcm, dtype="<i2")
        duration = len(samples) / float(sample_rate)
        if duration < 0.25:
            raise ValueError("Audio slice too short for speaker embedding")
        floats = samples.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(floats * floats)))
        if rms < 0.004:
            return {
                "embedding": None,
                "durationSeconds": round(duration, 3),
                "rms": round(rms, 6),
                "reason": "low_energy",
            }
        waveform = self._torch.from_numpy(floats).unsqueeze(0)
        with self._lock:
            raw = self._infer({"waveform": waveform, "sample_rate": sample_rate})
        unit = _unit(raw)
        if unit is None:
            return {
                "embedding": None,
                "durationSeconds": round(duration, 3),
                "rms": round(rms, 6),
                "reason": "degenerate_embedding",
            }
        return {
            "embedding": [round(float(x), 6) for x in unit.tolist()],
            "durationSeconds": round(duration, 3),
            "rms": round(rms, 6),
        }


def make_handler(embedder: _WarmEmbedder):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/health":
                if embedder.ready:
                    self._send_json(HTTPStatus.OK, {"ok": True, "model": MODEL_NAME})
                else:
                    self._send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"ok": False, "status": "warming"})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})

        def do_POST(self) -> None:
            if self.path != "/v1/speaker-embedding":
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "not_found"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 2_500_000:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "invalid_content_length"})
                    return
                pcm = self.rfile.read(length)
                sample_rate = int(self.headers.get("X-Sample-Rate", "16000"))
                result = embedder.embed_pcm16(pcm, sample_rate=sample_rate)
                self._send_json(HTTPStatus.OK, result)
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            except Exception as exc:
                logger.warning("Embedding failed: %s", exc, exc_info=True)
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "embedding_failed"})

    return Handler


def main() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    host = os.getenv("SPEAKER_EMBED_HOST", "0.0.0.0")
    port = int(os.getenv("SPEAKER_EMBED_PORT", "8770"))
    model_dir = (
        os.getenv("DIARIZATION_LOCAL_MODEL_DIR")
        or os.getenv("SPEAKER_EMBED_MODEL_DIR")
        or "/app/models/diarization"
    )
    embedder = _WarmEmbedder(model_dir)
    threading.Thread(target=embedder.warmup, name="wespeaker-warmup", daemon=True).start()
    server = ThreadingHTTPServer((host, port), make_handler(embedder))
    logger.info("Listening on %s:%s (warming model_dir=%s)", host, port, model_dir)
    server.serve_forever()


if __name__ == "__main__":
    main()
