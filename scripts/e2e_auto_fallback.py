"""E2E HTTP -> Celery -> real local models after an injected API quota error.

Run with .venv/Scripts/python.exe scripts/e2e_auto_fallback.py on Windows.
Uses disposable API, worker and Redis containers, the existing local DB/storage
and model caches. Only the cloud endpoint is simulated; no real keys are sent.
The running application's configuration and queue are left untouched.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import subprocess
import tempfile
import threading
import time
from collections import Counter
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def docker(*args: str) -> str:
    result = subprocess.run(["docker", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"Docker command failed: {result.stderr[-2000:]}")
    return result.stdout.strip()


def progress(stage: str, **details: object) -> None:
    print(json.dumps({"stage": stage, **details}, ensure_ascii=False), flush=True)


def synthesize(path: Path) -> None:
    command = """
Add-Type -AssemblyName System.Speech
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voice.SelectVoice('Microsoft David Desktop')
$voice.Rate = -1
$voice.SetOutputToWaveFile($env:E2E_AUDIO_PATH)
$voice.Speak('Meeting update. Lan will update the API tomorrow. We decided to keep PostgreSQL. Minh will test the release on Friday. These are the agreed action items.')
$voice.Dispose()
"""
    subprocess.run(["powershell", "-NoProfile", "-Command", command],
                   env={**os.environ, "E2E_AUDIO_PATH": str(path)}, check=True, capture_output=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, default=ROOT / "artifacts/e2e/auto-fallback.json")
    parser.add_argument("--api-port", type=int, default=18000)
    parser.add_argument("--quota-port", type=int, default=18765)
    parser.add_argument("--timeout", type=float, default=600)
    args = parser.parse_args()
    started = time.monotonic()
    calls: Counter[str] = Counter()

    class QuotaHandler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            calls[self.path] += 1
            body = b'{"error":{"code":429,"status":"RESOURCE_EXHAUSTED","message":"E2E injected quota exhaustion"}}'
            self.send_response(429)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass  # Never log authorization headers or request bodies.

    server = ThreadingHTTPServer(("0.0.0.0", args.quota_port), QuotaHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    suffix = uuid4().hex[:10]
    names = {kind: f"aimeeting-e2e-{kind}-{suffix}" for kind in ("api", "worker", "redis")}
    created: list[str] = []
    meetings: list[str] = []
    report: dict[str, object] = {"status": "failed", "cloudResponse": 429, "localModels": "real", "audioLanguage": "en"}
    spec = importlib.util.spec_from_file_location("smoke", ROOT / "scripts/e2e_smoke.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    smoke.BASE_URL = f"http://localhost:{args.api_port}"
    smoke.REQUEST_TIMEOUT = args.timeout
    try:
        api_id = docker("compose", "ps", "-q", "api")
        networks = json.loads(docker("inspect", api_id))[0]["NetworkSettings"]["Networks"]
        network = next(iter(networks))
        created.append(names["redis"])
        docker("run", "-d", "--name", names["redis"], "--network", network, "redis:7-alpine")
        cloud = f"http://host.docker.internal:{args.quota_port}"
        env = {
            "AI_MODE": "auto", "REDIS_URL": f"redis://{names['redis']}:6379/0",
            "GEMINI_API_KEYS": "e2e-placeholder", "GEMINI_API_KEY": "e2e-placeholder",
            "ASR_API_PROVIDER": "gemini", "ASR_API_BASE_URL": cloud, "ASR_API_KEY": "e2e-placeholder",
            "DIARIZATION_API_PROVIDER": "gemini", "DIARIZATION_API_BASE_URL": cloud, "DIARIZATION_API_KEY": "e2e-placeholder",
            "LLM_API_PROVIDER": "gemini", "LLM_API_BASE_URL": f"{cloud}/v1", "LLM_API_KEY": "e2e-placeholder",
            "ASR_LANGUAGE": "en", "HF_HUB_OFFLINE": "1",
            "LLM_REQUEST_TIMEOUT_SECONDS": str(args.timeout),
        }
        env_args = [arg for key, value in env.items() for arg in ("-e", f"{key}={value}")]
        created.append(names["api"])
        docker("compose", "run", "-d", "--no-deps", "--name", names["api"],
               "-p", f"127.0.0.1:{args.api_port}:8000", *env_args, "api")
        created.append(names["worker"])
        docker("compose", "run", "-d", "--no-deps", "--name", names["worker"], *env_args,
               "worker", "celery", "-A", "celery_app:celery_app", "worker", "--loglevel=INFO",
               "--concurrency=1", "--queues=meeting-processing,media-processing,speech-processing,llm-extraction,rag-indexing,exports")
        deadline = time.monotonic() + 60
        while True:
            try:
                if smoke.request("GET", "/api/health/ready")[1]["status"] == "ok":
                    break
            except Exception:
                if time.monotonic() > deadline:
                    raise
            time.sleep(1)
        assert smoke.request("GET", "/api/v1/system/ai-capabilities")[1]["aiMode"] == "auto"
        progress("isolated_stack_ready")

        # Capture IDs even when a smoke assertion fails, so cleanup remains bounded.
        raw_request = smoke.request

        def tracked_request(method, path, **kwargs):
            result = raw_request(method, path, **kwargs)
            if method == "POST" and path == "/api/v1/meetings" and result[0] == 201:
                meetings.append(result[1]["meetingId"])
            return result

        smoke.request = tracked_request
        result = smoke.run_rest_flow()
        asyncio.run(smoke.run_websocket_flow(result["meeting_id"]))
        report["restWebsocketSmoke"] = "passed"
        progress("rest_websocket_smoke_passed", quotaRequests=sum(calls.values()))

        with tempfile.TemporaryDirectory(prefix="aimeeting-e2e-audio-") as folder:
            audio_path = Path(folder) / "meeting.wav"
            synthesize(audio_path)
            _, meeting = smoke.request("POST", "/api/v1/meetings", payload={
                "title": f"E2E auto quota fallback {suffix}", "anchorDatetime": datetime.now(UTC).isoformat(),
                "operationalMode": "HYBRID_AUDIT",
            })
            meeting_id = meeting["meetingId"]
            smoke.request("POST", f"/api/v1/meetings/{meeting_id}/assets", body=audio_path.read_bytes(),
                          headers={"X-Filename": "meeting.wav", "Content-Type": "audio/wav"})
            status, dispatched = smoke.request("POST", f"/api/v1/meetings/{meeting_id}/pipeline")
            assert status == 202
            progress("real_audio_pipeline_dispatched", meetingId=meeting_id)
            deadline = time.monotonic() + args.timeout
            last_status = None
            while time.monotonic() < deadline:
                _, current = smoke.request("GET", f"/api/v1/meetings/{meeting_id}")
                if current["status"] != last_status:
                    last_status = current["status"]
                    progress("pipeline_progress", status=last_status)
                if last_status == "FAILED":
                    stages = smoke.request("GET", f"/api/v1/meetings/{meeting_id}/pipeline/stages")[1]
                    raise AssertionError(f"Pipeline failed: {stages}")
                if last_status == "VERIFIED_READY":
                    break
                time.sleep(2)
            assert last_status == "VERIFIED_READY", f"Pipeline timeout in {last_status}"
            _, transcript = smoke.request("GET", f"/api/v1/meetings/{meeting_id}/transcript")
            assert transcript["utterances"], "Real ASR returned no transcript"
            assert any("api" in row["text"].lower() for row in transcript["utterances"])
            assert any(row.get("speakerLabel", "SPEAKER_UNKNOWN") != "SPEAKER_UNKNOWN" for row in transcript["utterances"])
            assert smoke.request("GET", f"/api/v1/meetings/{meeting_id}/summary")[0] == 200
            code = (
                "import json; from core.config import settings; from infrastructure.state import build_state_store; "
                f"s=build_state_store(settings); print(json.dumps({{k:s.get('{meeting_id}',{dispatched['revision']},k).output['_ai'] "
                "for k in ('SPEECH_TO_TEXT','SPEAKER_DIARIZATION','INTELLIGENCE')}))"
            )
            metadata = json.loads(docker("exec", names["worker"], "python", "-c", code))
            for stage, provider in (("SPEECH_TO_TEXT", "faster_whisper"), ("SPEAKER_DIARIZATION", "nemotron"), ("INTELLIGENCE", "ollama")):
                assert metadata[stage]["executionMode"] == "local", metadata
                assert metadata[stage]["provider"] == provider, metadata
            assert calls["/upload/v1beta/files"] == 1, "Gemini speech must not be called again for diarization"
            report.update(realAudioPipeline="passed", meetingId=meeting_id, metadata=metadata,
                          transcript=[row["text"] for row in transcript["utterances"]])
            progress("real_audio_pipeline_passed", metadata=metadata)
        report["status"] = "passed"
    except Exception as exc:
        report["error"] = str(exc)
        raise
    finally:
        for meeting_id in reversed(meetings):
            try:
                smoke.request("DELETE", f"/api/v1/meetings/{meeting_id}")
            except Exception:
                report.setdefault("cleanupErrors", []).append(meeting_id)
        for name in reversed(created):
            if report["status"] != "passed" and "redis" not in name:
                # Docker logs omit env values; retain only the bounded tail locally.
                logs = subprocess.run(["docker", "logs", "--tail", "70", name], capture_output=True, text=True, errors="replace")
                report.setdefault("diagnostics", {})[name] = (logs.stdout + logs.stderr)[-12000:]
            subprocess.run(["docker", "rm", "-f", name], capture_output=True)
        server.shutdown()
        server.server_close()
        report.update(quotaRequests=dict(calls), elapsedSeconds=round(time.monotonic() - started, 2))
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        progress("finished", status=report["status"], report=str(args.report), elapsedSeconds=report["elapsedSeconds"])


if __name__ == "__main__":
    main()
