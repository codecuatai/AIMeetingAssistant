import json
import time
import urllib.request

BASE_URL = 'http://localhost:8000'
VIDEO_PATH = r'D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data\raw\vietnamese_daily_scrum_4.mp4'

print(f"Loading {VIDEO_PATH}...")
with open(VIDEO_PATH, "rb") as f:
    file_bytes = f.read()

req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings",
    data=json.dumps({
        "title": "Test Video 4 Assignee Role Extraction",
        "anchorDatetime": "2026-11-13T10:00:00Z",
        "operationalMode": "HYBRID_AUDIT"
    }).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)
with urllib.request.urlopen(req) as resp:
    meeting = json.loads(resp.read().decode("utf-8"))
meeting_id = meeting["meetingId"]
print(f"Created meeting: {meeting_id}")

req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
    data=file_bytes,
    headers={"x-filename": "vietnamese_daily_scrum_4.mp4", "content-type": "video/mp4"},
    method="POST"
)
with urllib.request.urlopen(req) as resp:
    asset = json.loads(resp.read().decode("utf-8"))
print(f"Uploaded asset: {asset['assetId']}")

req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline",
    data=b"",
    headers={"Content-Type": "application/json"},
    method="POST"
)
with urllib.request.urlopen(req) as resp:
    dispatch = json.loads(resp.read().decode("utf-8"))
print(f"Dispatched pipeline: {dispatch}")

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

if status == "VERIFIED_READY":
    with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/summary") as resp:
        summary = json.loads(resp.read().decode("utf-8"))
    action_items = summary.get("actionItems", [])
    print(f"\n--- Extracted Action Items ({len(action_items)}) ---")
    for a in action_items:
        print(f"Task: {a.get('taskDescription')}")
        print(f"Assignee: {a.get('assignee')} (isUnassigned: {a.get('isUnassigned')})")
        print(f"Priority: {a.get('priority')}")
        print(f"Quote: \"{a.get('exactQuote')}\"")
        print("-" * 40)
