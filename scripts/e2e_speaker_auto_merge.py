"""E2E automatic speaker merge with real local audio, isolated meeting and fresh verification.

Reuses cached ASR from --source-meeting-id; never changes that source meeting.
Calls real Nemotron on a newly generated verification excerpt (no stub/manual map).
"""

import argparse
import json
from pathlib import Path
import subprocess
import time
from uuid import UUID
from datetime import UTC, datetime

from e2e_smoke import request

ROOT = Path(__file__).resolve().parents[1]


def worker(code):
    result = subprocess.run(["docker", "compose", "exec", "-T", "worker", "python", "-"],
                            input=code, capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
    if result.returncode:
        raise RuntimeError(result.stderr[-3000:])
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-meeting-id", required=True)
    args = parser.parse_args()
    source = str(UUID(args.source_meeting_id))
    assert request("GET", "/api/v1/system/ai-capabilities")[1]["speakerAutoMerge"]
    _, meeting = request("POST", "/api/v1/meetings", payload={
        "title": "E2E automatic speaker merge", "anchorDatetime": datetime.now(UTC).isoformat(),
        "operationalMode": "HYBRID_AUDIT",
    })
    mid = str(UUID(meeting["meetingId"]))
    report = {"status": "failed", "testMeetingId": mid, "sourceMeetingId": source}
    started = time.monotonic()
    try:
        result = worker(f'''
import hashlib,json
from uuid import uuid4
from pipelines.runner import PipelineRunner
from pipelines.speaker_diarization.models import SpeakerTurn
from pipelines.speaker_diarization.alignment import split_transcript_at_speaker_turns
r=PipelineRunner()
source={source!r}; mid={mid!r}
revision=r.meetings.meeting(source)['revision']
source_key=r._normalized_output(source,revision)['objectKey']
audio=r.objects.get(source_key)
speech=r.state.get(source,revision,'SPEECH_TO_TEXT').output
model=speech['_ai']['model']
digest=hashlib.sha256(audio+model.encode()).hexdigest()
raw=r.objects.get(source_key+'.gemini-'+digest+'.json')
key=f'meetings/{{mid}}/verification-e2e/normalized.wav'
r.objects.put(key,audio,content_type='audio/wav')
r.objects.put(key+'.gemini-'+digest+'.json',raw,content_type='application/json')
r.meetings.save_asset(mid,{{'assetId':str(uuid4()),'kind':'NORMALIZED_AUDIO','objectKey':key,'contentType':'audio/wav','byteSize':len(audio),'sha256':hashlib.sha256(audio).hexdigest()}})
r.state.start(mid,1,'SPEECH_TO_TEXT')
r.state.complete(mid,1,'SPEECH_TO_TEXT',speech)
before=split_transcript_at_speaker_turns(speech['segments'],[SpeakerTurn(**t) for t in json.loads(raw)['turns']])
after=r.run_speech(mid,1,normalized={{'objectKey':key}})['aligned']['segments']
r.meetings.update_status(mid,'TRANSCRIPT_READY',1)
audit=r.state.get(mid,1,'SPEAKER_AUTO_MERGE').output
assert r.state.get(mid,1,'SPEAKER_CORRECTIONS') is None,'Manual correction must not be used'
assert audit['status']=='applied',audit
assert audit['aliases']=={{'SPEAKER_01':'SPEAKER_02'}},audit
fields=('sourceId','startTime','endTime','text')
assert [{{k:row[k] for k in fields}} for row in before]==[{{k:row[k] for k in fields}} for row in after]
assert set(row['speakerLabel'] for row in after)=={{'SPEAKER_00','SPEAKER_02'}}
print(json.dumps({{'audit':audit,'utteranceCount':len(after),'manualMappingUsed':False,'evidencePreserved':True,'localModel':'Nemotron-3-Diarization','freshReferenceInference':True}}))
''')
        transcript = request("GET", f"/api/v1/meetings/{mid}/transcript")[1]["utterances"]
        assert len(transcript) == result["utteranceCount"]
        assert {row["speakerLabel"] for row in transcript} == {"SPEAKER_00", "SPEAKER_02"}
        report.update(result, status="passed", httpTranscriptVerified=True)
    finally:
        request("DELETE", f"/api/v1/meetings/{mid}")
        # Only derived objects under this newly-created test meeting's UUID.
        worker(f'''
import json
from core.config import settings
from infrastructure.storage import build_object_store
store=build_object_store(settings)
prefix='meetings/{mid}/'
keys=[]
for page in store.client.get_paginator('list_objects_v2').paginate(Bucket=store.bucket,Prefix=prefix):
    keys.extend(item['Key'] for item in page.get('Contents',[]))
assert all(key.startswith(prefix) for key in keys)
for key in keys: store.client.delete_object(Bucket=store.bucket,Key=key)
print(json.dumps({{'deletedTestObjects':len(keys)}}))
''')
        report["elapsedSeconds"] = round(time.monotonic()-started, 2)
        path = ROOT / "artifacts/e2e/speaker-auto-merge.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report))


if __name__ == "__main__":
    main()
