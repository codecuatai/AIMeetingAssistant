import json
import os
import sys
import time
import urllib.request
import urllib.error

BASE_URL = "http://localhost:8000"
VIDEO_PATH = r"D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data\raw\vietnamese_daily_scrum_3.mp4"

def main():
    print(f"Loading {VIDEO_PATH}...")
    with open(VIDEO_PATH, "rb") as f:
        file_bytes = f.read()
    print(f"File size: {len(file_bytes)} bytes ({len(file_bytes)/1024/1024:.2f} MB)")

    # 1. Create meeting
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings",
        data=json.dumps({
            "title": "Benchmark Video 3 - Daily Scrum Real Test",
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
    print("Uploading video asset...")
    t0 = time.time()
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
        data=file_bytes,
        headers={
            "x-filename": "vietnamese_daily_scrum_3.mp4",
            "content-type": "video/mp4"
        },
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        asset = json.loads(resp.read().decode("utf-8"))
    print(f"Asset uploaded in {time.time()-t0:.2f}s: {asset['assetId']}")

    # 3. Dispatch pipeline
    print("Dispatching pipeline...")
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline",
        data=b"",
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        dispatch = json.loads(resp.read().decode("utf-8"))
    print(f"Dispatched: {dispatch}")

    # 4. Poll status
    print("Waiting for pipeline to complete...")
    start_time = time.time()
    while time.time() - start_time < 300:
        time.sleep(3)
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}") as resp:
                current = json.loads(resp.read().decode("utf-8"))
            status = current["status"]
            print(f"[{time.time()-start_time:.1f}s] Status: {status}")
            if status in ("VERIFIED_READY", "FAILED"):
                break
        except Exception as e:
            print(f"Poll error: {e}")

    # 5. Fetch stages
    with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline/stages") as resp:
        stages = json.loads(resp.read().decode("utf-8"))
    print("\n--- Pipeline Stages ---")
    for s in stages:
        print(f"Stage: {s.get('stage')} | Status: {s.get('status')} | Progress: {s.get('progress')}%")

    if status == "VERIFIED_READY":
        # Transcript
        with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/transcript") as resp:
            transcript = json.loads(resp.read().decode("utf-8"))
        utterances = transcript.get("utterances", [])
        speakers = set(u.get("speakerLabel") for u in utterances)
        total_words = sum(len(u.get("text", "").split()) for u in utterances)
        print(f"\n--- Transcript Stats ---")
        print(f"Utterances: {len(utterances)}")
        print(f"Speakers ({len(speakers)}): {speakers}")
        print(f"Total Words: {total_words}")
        print("Sample utterances:")
        for u in utterances[:5]:
            print(f"  [{u.get('startTime'):.1f}s - {u.get('endTime'):.1f}s] {u.get('speakerLabel')}: {u.get('text')}")

        # Summary
        with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/summary") as resp:
            summary = json.loads(resp.read().decode("utf-8"))
        print(f"\n--- Summary & Intelligence ---")
        print(f"Overview: {summary.get('overview')}")
        print(f"Technical Topics: {summary.get('technicalTopics')}")
        print(f"Decisions ({len(summary.get('finalDecisions', []))}):")
        for d in summary.get("finalDecisions", []):
            print(f"  - [{d.get('status')}] {d.get('statement')} (Quote: \"{d.get('exactQuote')}\")")
        print(f"Action Items ({len(summary.get('actionItems', []))}):")
        for a in summary.get("actionItems", []):
            print(f"  - [{a.get('priority')}] {a.get('assignee')}: {a.get('taskDescription')} (Quote: \"{a.get('exactQuote')}\")")

if __name__ == "__main__":
    main()
