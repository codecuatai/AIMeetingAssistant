"""Kiểm tra HTTP + PostgreSQL + checkpoint worker cho thao tác gộp speaker."""

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from e2e_smoke import request

ROOT = Path(__file__).resolve().parents[1]


def worker(code):
    result = subprocess.run(["docker", "compose", "exec", "-T", "worker", "python", "-"], input=code,
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(result.stderr)
    return json.loads(result.stdout)


def main():
    _, meeting = request("POST", "/api/v1/meetings", payload={
        "title": "E2E speaker merge", "anchorDatetime": datetime.now(UTC).isoformat(), "operationalMode": "HYBRID_AUDIT",
    })
    mid = meeting["meetingId"]
    report = {"status": "failed", "meetingId": mid}
    try:
        rows = [{"sourceId": f"s{i+1}", "startTime": i * 2, "endTime": i * 2 + 1,
                 "text": f"Sample utterance {i}", "speakerLabel": f"SPEAKER_{i:02d}"} for i in range(3)]
        request("POST", f"/api/v1/meetings/{mid}/process", payload={"utterances": rows})
        before = request("GET", f"/api/v1/meetings/{mid}/transcript")[1]["utterances"]
        assert before == rows, "API must persist speaker labels in PostgreSQL"
        worker("import json; from core.config import settings; from infrastructure.state import build_state_store; "
               f"s=build_state_store(settings); s.start('{mid}',1,'SPEAKER_DIARIZATION'); s.complete('{mid}',1,'SPEAKER_DIARIZATION',"
               f"{{'segments':json.loads({json.dumps(json.dumps(rows))}),'speakerCount':3}}); print('{{}}')")
        _, merged = request("POST", f"/api/v1/meetings/{mid}/speakers/merge", payload={
            "sourceSpeaker": "SPEAKER_01", "targetSpeaker": "SPEAKER_02",
        })
        assert merged["updatedUtterances"] == 1
        after = request("GET", f"/api/v1/meetings/{mid}/transcript")[1]["utterances"]
        assert after == [{**row, "speakerLabel": "SPEAKER_02" if row["speakerLabel"] == "SPEAKER_01" else row["speakerLabel"]} for row in before]
        state = worker("import json; from core.config import settings; from infrastructure.state import build_state_store; "
                       "from pipelines.runner import PipelineRunner; r=object.__new__(PipelineRunner); r.state=build_state_store(settings); "
                       f"print(json.dumps({{'aliases':r.state.get('{mid}',1,'SPEAKER_CORRECTIONS').output['aliases'],"
                       f"'checkpoint':r.state.get('{mid}',1,'SPEAKER_DIARIZATION').output,"
                       f"'replayed':r._correct_speakers('{mid}',1,json.loads({json.dumps(json.dumps(rows))}))}}))")
        assert state["aliases"] == {"SPEAKER_01": "SPEAKER_02"}
        assert state["checkpoint"]["segments"] == after
        assert state["checkpoint"]["speakerCount"] == 2
        assert state["replayed"] == after
        report.update(status="passed", updatedUtterances=1, speakerCount=2,
                      evidenceUnchanged=True, correctionPersistsOnRetry=True)
    finally:
        request("DELETE", f"/api/v1/meetings/{mid}")
        output = ROOT / "artifacts/e2e/speaker-merge.json"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))


if __name__ == "__main__":
    main()
