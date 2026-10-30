/* Replays a captured, finalized checkpoint through the real PostgreSQL worker
 * adapter and checks its public transcript. No ASR/diarization/LLM request. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const root = path.resolve(__dirname, "..");
const inputPath = path.resolve(
  process.argv[2] ||
    path.join(
      root,
      "artifacts/e2e/pcm-streaming-2026-10-30/final-build-results.json",
    ),
);
const snapshot = JSON.parse(fs.readFileSync(inputPath, "utf8")).snapshot;
assert(snapshot.isFinal && snapshot.coverageComplete);
const base = "http://localhost:8000/api/v1";
async function api(method, route, body) {
  const response = await fetch(base + route, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
  });
  assert(response.ok, `${method} ${route}: ${response.status}`);
  return response.status === 204 ? undefined : response.json();
}

(async () => {
  const meeting = await api("POST", "/meetings", {
    title: "Disposable worker checkpoint verification",
    anchorDatetime: new Date().toISOString(),
    operationalMode: "REALTIME_STREAMING",
  });
  try {
    const code = `
import json,sys,traceback
from core.config import settings
from infrastructure.state import PostgresPipelineStateStore
from infrastructure.meeting_store import MeetingStore
from pipelines.runner import PipelineRunner
from types import SimpleNamespace
data=json.load(sys.stdin)
try:
    runner=PipelineRunner.__new__(PipelineRunner)
    runner.state=PostgresPipelineStateStore(settings.database_url)
    runner.meetings=MeetingStore(settings.database_url)
    runner.state.start(data['id'],1,'ASR_PREVIEW')
    runner.state.complete(data['id'],1,'ASR_PREVIEW',data['snapshot'])
    def forbidden(*args): raise AssertionError('Batch ASR must not run')
    runner.asr=SimpleNamespace(transcribe=forbidden)
    result=runner._transcribe(data['id'],{'objectKey':'unused.wav'},1)
    assert result['source']=='realtime_preview'
    print(json.dumps({'status':'passed','count':result['count'],'asrInvoked':False,'provider':result['_ai']['provider']}))
except Exception as exc:
    print(json.dumps({'status':'failed','exception':type(exc).__name__,'attribute':getattr(exc,'name',None),'line':traceback.extract_tb(exc.__traceback__)[-1].lineno}))
    sys.exit(1)
`;
    const result = spawnSync(
      "docker",
      [
        "compose",
        "exec",
        "-T",
        "--index",
        process.env.E2E_WORKER_INDEX || "2",
        "worker",
        "python",
        "-c",
        code,
      ],
      {
        cwd: root,
        input: JSON.stringify({ id: meeting.meetingId, snapshot }),
        encoding: "utf8",
        timeout: 20_000,
      },
    );
    assert.equal(
      result.status,
      0,
      `Worker adapter verification failed: ${result.stdout.trim() || "no structured result"}`,
    );
    const report = JSON.parse(result.stdout.trim());
    const actual = (
      await api("GET", `/meetings/${meeting.meetingId}/transcript`)
    ).utterances;
    assert.deepEqual(
      actual.map((row) => [row.sourceId, row.text]),
      snapshot.segments.map((row) => [row.sourceId, row.text]),
    );
    report.apiTranscriptMatches = true;
    fs.writeFileSync(
      path.join(path.dirname(inputPath), "worker-reuse-results.json"),
      JSON.stringify(report, null, 2),
    );
    console.log(JSON.stringify(report));
  } finally {
    await api("DELETE", `/meetings/${meeting.meetingId}`);
  }
})().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
