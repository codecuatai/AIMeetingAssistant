import json
import os
import sys
import time
import urllib.request
import urllib.error

BASE_URL = 'http://localhost:8000'
VIDEO_PATH = r'D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data\raw\vietnamese_sprint_meeting_9.mp4'

print(f"Loading {VIDEO_PATH}...")
file_size = os.path.getsize(VIDEO_PATH)
print(f"File size: {file_size} bytes ({file_size/1024/1024:.2f} MB)")

# 1. Create meeting
req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings",
    data=json.dumps({
        "title": "Test Large Upload Video 9 (332MB)",
        "anchorDatetime": "2026-11-13T10:00:00Z",
        "operationalMode": "HYBRID_AUDIT"
    }).encode("utf-8"),
    headers={"Content-Type": "application/json"}
)
with urllib.request.urlopen(req) as resp:
    meeting = json.loads(resp.read().decode("utf-8"))
meeting_id = meeting["meetingId"]
print(f"Created meeting: {meeting_id}")

# 2. Upload asset (332 MB)
print("Uploading 332MB asset to verify 450MB limit...")
t0 = time.time()
with open(VIDEO_PATH, "rb") as f:
    file_bytes = f.read()

req = urllib.request.Request(
    f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
    data=file_bytes,
    headers={"x-filename": "vietnamese_sprint_meeting_9.mp4", "content-type": "video/mp4"},
    method="POST"
)
try:
    with urllib.request.urlopen(req) as resp:
        asset = json.loads(resp.read().decode("utf-8"))
    upload_time = time.time() - t0
    print(f"SUCCESS: Uploaded {file_size/1024/1024:.2f} MB in {upload_time:.2f}s!")
    print(f"Asset ID: {asset.get('assetId')}")
except urllib.error.HTTPError as e:
    print(f"FAILED with HTTP {e.code}: {e.read().decode('utf-8')}")
    sys.exit(1)
