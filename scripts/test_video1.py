import json
import time
import urllib.request

BASE_URL = 'http://localhost:8000'
VIDEO_PATH = r'D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data\raw\vietnamese_daily_scrum_1.mp4'

print(f"Loading {VIDEO_PATH}...")
with open(VIDEO_PATH, "rb") as f:
    file_bytes = f.read()
print(f"Size: {len(file_bytes)/1024/1024:.2f} MB")

# 1. Create meeting
req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings",
    data=json.dumps({
        "title": "Test Video 1 Post-Fix Outro",
        "anchorDatetime": "2026-11-13T10:00:00Z",
        "operationalMode": "HYBRID_AUDIT"
    }).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)
with urllib.request.urlopen(req) as resp:
    meeting = json.loads(resp.read().decode("utf-8"))
meeting_id = meeting["meetingId"]
print(f"Created meeting: {meeting_id}")

# 2. Upload asset
req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
    data=file_bytes,
    headers={"x-filename": "vietnamese_daily_scrum_1.mp4", "content-type": "video/mp4"},
    method="POST"
)
with urllib.request.urlopen(req) as resp:
    asset = json.loads(resp.read().decode("utf-8"))
print(f"Uploaded asset: {asset['assetId']}")

# 3. Dispatch pipeline
req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline",
    data=b"",
    headers={"Content-Type": "application/json"},
    method="POST"
)
with urllib.request.urlopen(req) as resp:
    dispatch = json.loads(resp.read().decode("utf-8"))
print(f"Dispatched pipeline: {dispatch}")

# 4. Poll status
print("Waiting for pipeline to complete...")
start_time = time.time()
status = "PENDING"
while time.time() - start_time < 300:
    time.sleep(5)
    try:
        with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}") as resp:
            current = json.loads(resp.read().decode("utf-8"))
        status = current["status"]
        print(f"[{time.time()-start_time:.1f}s] Status: {status}")
        if status in ("VERIFIED_READY", "FAILED"):
            break
    except Exception as e:
        print(f"Poll error: {e}")

# 5. Pipeline Stages
with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline/stages") as resp:
    stages = json.loads(resp.read().decode("utf-8"))
print("\n--- Pipeline Stages ---")
for s in stages:
    print(f"Stage: {s.get('stage')} | Status: {s.get('status')} | Progress: {s.get('progress')}%")

if status == "VERIFIED_READY":
    with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/transcript") as resp:
        transcript = json.loads(resp.read().decode("utf-8"))
    utterances = transcript.get("utterances", [])
    speakers = set(u.get("speakerLabel") for u in utterances)
    print(f"\n--- Transcript Stats ---")
    print(f"Utterances: {len(utterances)}")
    print(f"Speakers ({len(speakers)}): {speakers}")
    print(f"Sample utterances (last 3):")
    for u in utterances[-3:]:
        print(f"  [{u.get('startTime'):.1f}s - {u.get('endTime'):.1f}s] {u.get('speakerLabel')}: {u.get('text')}")

    with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/summary") as resp:
        summary = json.loads(resp.read().decode("utf-8"))
    print(f"\n--- Summary & Intelligence ---")
    print(f"Overview: {summary.get('overview')}")
    print(f"Action Items ({len(summary.get('actionItems', []))}):")
    for a in summary.get("actionItems", []):
        print(f"  - [{a.get('priority')}] Assignee: '{a.get('assignee')}' (unassigned={a.get('isUnassigned')}): {a.get('taskDescription')}")
