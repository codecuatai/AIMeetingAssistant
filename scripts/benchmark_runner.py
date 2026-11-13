"""Automated benchmark runner for AI Meeting Assistant dataset."""

import json
import os
import sys
import time
import urllib.request
import urllib.error
import psycopg2
from psycopg2.extras import RealDictCursor

BASE_URL = "http://localhost:8000"
DATA_DIR = r"D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\data"
RAW_DIR = os.path.join(DATA_DIR, "raw")
SOURCES_FILE = os.path.join(DATA_DIR, "meeting_sources.json")
RESULTS_FILE = r"D:\BaiTapDH\0. NCKH_Lan40\AIMeetingAssistant\artifacts\benchmark_results.json"
POSTGRES_URL = "postgresql://meeting:meeting@localhost:5432/meeting_assistant"

def get_db():
    return psycopg2.connect(POSTGRES_URL)

def load_sources():
    with open(SOURCES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def run_single_benchmark(item, max_wait_seconds=600):
    video_id = item["id"]
    title = f"Benchmark: {item['title']}"
    file_path = os.path.join(RAW_DIR, f"{video_id}.mp4")

    if not os.path.exists(file_path):
        print(f"[-] File not found: {file_path}", flush=True)
        return None

    file_size = os.path.getsize(file_path)
    print(f"\n=======================================================", flush=True)
    print(f"[*] Starting Benchmark: {video_id} ({item['duration_minutes']} min, {file_size/1024/1024:.2f} MB)", flush=True)
    print(f"    Title: {item['title']}", flush=True)

    if file_size > 209715200:
        print(f"[-] File size {file_size} exceeds 200MB limit. Skipping.", flush=True)
        return {
            "id": video_id,
            "title": item["title"],
            "status": "SKIPPED_SIZE_LIMIT",
            "file_size_mb": round(file_size / 1024 / 1024, 2),
            "duration_minutes": item["duration_minutes"],
            "error": "File exceeds default 200MB upload limit"
        }

    # 1. Create meeting
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings",
        data=json.dumps({
            "title": title,
            "anchorDatetime": "2026-11-13T10:00:00Z",
            "operationalMode": "HYBRID_AUDIT"
        }).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req) as resp:
        meeting = json.loads(resp.read().decode("utf-8"))
    meeting_id = meeting["meetingId"]
    print(f"    Meeting created: {meeting_id}", flush=True)

    # 2. Upload video
    print(f"    Uploading {file_size/1024/1024:.2f} MB...", flush=True)
    t_upload_start = time.monotonic()
    with open(file_path, "rb") as f:
        file_bytes = f.read()
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/assets",
        data=file_bytes,
        headers={
            "x-filename": f"{video_id}.mp4",
            "content-type": "video/mp4"
        },
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        asset = json.loads(resp.read().decode("utf-8"))
    upload_time = time.monotonic() - t_upload_start
    print(f"    Upload finished in {upload_time:.2f}s", flush=True)

    # 3. Dispatch pipeline
    t_pipeline_start = time.monotonic()
    req = urllib.request.Request(
        f"{BASE_URL}/api/v1/meetings/{meeting_id}/pipeline",
        data=b"",
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req) as resp:
        dispatch = json.loads(resp.read().decode("utf-8"))
    print(f"    Pipeline dispatched: {dispatch.get('status')}", flush=True)

    # 4. Poll until completion
    status = "UNKNOWN"
    poll_start = time.monotonic()
    last_status = None
    while time.monotonic() - poll_start < max_wait_seconds:
        time.sleep(3)
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}") as resp:
                current = json.loads(resp.read().decode("utf-8"))
            status = current.get("status")
            if status != last_status:
                print(f"    [{time.monotonic()-poll_start:.1f}s] Pipeline Status -> {status}", flush=True)
                last_status = status
            if status in ("VERIFIED_READY", "FAILED"):
                break
        except Exception as e:
            print(f"    Poll exception: {e}", flush=True)

    total_pipeline_time = time.monotonic() - t_pipeline_start
    print(f"    Final Status: {status} in {total_pipeline_time:.2f}s", flush=True)

    # 5. Query DB for stage runs & assets
    conn = get_db()
    stages_data = {}
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT stage, status, started_at, completed_at,
                   ROUND(EXTRACT(EPOCH FROM (completed_at - started_at))::numeric, 2) AS duration_s,
                   output_json
            FROM pipeline_stage_runs
            WHERE meeting_id = %s
            ORDER BY started_at;
        """, (meeting_id,))
        for row in cur.fetchall():
            stages_data[row["stage"]] = {
                "status": row["status"],
                "duration_s": float(row["duration_s"]) if row["duration_s"] is not None else None,
                "started_at": str(row["started_at"]),
                "completed_at": str(row["completed_at"]),
            }

        cur.execute("""
            SELECT kind, object_key, content_type, byte_size
            FROM meeting_assets
            WHERE meeting_id = %s;
        """, (meeting_id,))
        assets = [dict(r) for r in cur.fetchall()]
    conn.close()

    # 6. Fetch transcript details
    transcript_info = {}
    if status == "VERIFIED_READY":
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/transcript") as resp:
                t_data = json.loads(resp.read().decode("utf-8"))
            utterances = t_data.get("utterances", [])
            speaker_times = {}
            total_words = 0
            for u in utterances:
                spk = u.get("speakerLabel", "SPEAKER_UNKNOWN")
                dur = max(0.0, u.get("endTime", 0.0) - u.get("startTime", 0.0))
                speaker_times[spk] = speaker_times.get(spk, 0.0) + dur
                words = len(u.get("text", "").split())
                total_words += words

            audio_dur_sec = item["duration_minutes"] * 60.0
            transcript_info = {
                "utterance_count": len(utterances),
                "total_words": total_words,
                "words_per_minute": round((total_words / item["duration_minutes"]), 1) if item["duration_minutes"] > 0 else 0,
                "unique_speakers": list(speaker_times.keys()),
                "speaker_distribution_seconds": {k: round(v, 1) for k, v in speaker_times.items()},
                "sample_utterances": [
                    {
                        "speaker": u.get("speakerLabel"),
                        "start": round(u.get("startTime", 0), 1),
                        "end": round(u.get("endTime", 0), 1),
                        "text": u.get("text", "")[:120] + ("..." if len(u.get("text", "")) > 120 else "")
                    }
                    for u in utterances[:3]
                ]
            }
        except Exception as e:
            print(f"    Failed to fetch transcript: {e}", flush=True)

    # 7. Fetch summary details
    summary_info = {}
    if status == "VERIFIED_READY":
        try:
            with urllib.request.urlopen(f"{BASE_URL}/api/v1/meetings/{meeting_id}/summary") as resp:
                s_data = json.loads(resp.read().decode("utf-8"))
            e8 = s_data.get("executiveSummary8Groups", {})
            decisions = e8.get("finalDecisions", [])
            actions = e8.get("actionItems", [])
            discussions = e8.get("discussionItems", [])
            topics = e8.get("technicalTopics", [])
            summary_info = {
                "overview": e8.get("overview", ""),
                "technical_topics": topics,
                "discussion_count": len(discussions),
                "discussion_titles": [d.get("title") for d in discussions],
                "decision_count": len(decisions),
                "decisions": [
                    {
                        "id": d.get("decisionId"),
                        "statement": d.get("statement"),
                        "status": d.get("status"),
                        "quote": d.get("exactQuote")
                    }
                    for d in decisions
                ],
                "action_count": len(actions),
                "actions": [
                    {
                        "task": a.get("taskDescription"),
                        "assignee": a.get("assignee"),
                        "priority": a.get("priority"),
                        "quote": a.get("exactQuote")
                    }
                    for a in actions
                ],
                "unassigned_count": len(e8.get("unassignedAlerts", []))
            }
        except Exception as e:
            print(f"    Failed to fetch summary: {e}", flush=True)

    record = {
        "id": video_id,
        "meeting_id": meeting_id,
        "title": item["title"],
        "channel": item.get("channel"),
        "type": item.get("type"),
        "duration_minutes": item["duration_minutes"],
        "file_size_mb": round(file_size / 1024 / 1024, 2),
        "status": status,
        "total_pipeline_time_s": round(total_pipeline_time, 2),
        "upload_time_s": round(upload_time, 2),
        "stages": stages_data,
        "assets_count": len(assets),
        "transcript": transcript_info,
        "summary": summary_info
    }

    # Save immediately to results file
    all_results = []
    if os.path.exists(RESULTS_FILE):
        try:
            with open(RESULTS_FILE, "r", encoding="utf-8") as f:
                all_results = json.load(f)
        except Exception:
            all_results = []
    # Replace if exists, else append
    all_results = [r for r in all_results if r.get("id") != video_id]
    all_results.append(record)
    os.makedirs(os.path.dirname(RESULTS_FILE), exist_ok=True)
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)

    print(f"[+] Saved benchmark record for {video_id} to {RESULTS_FILE}", flush=True)
    return record

def main():
    sources = load_sources()
    print(f"Total videos in dataset: {len(sources)}")

    # Target list of videos to run
    # If specific IDs are passed via argv, use them, otherwise pick representative set
    if len(sys.argv) > 1:
        target_ids = sys.argv[1:]
    else:
        # Pick 6 diverse representative videos of varying lengths and types:
        # - video 3 (3.2m, Scrum test) - already done, will re-benchmark or use
        # - video 12 (7.1m, Support case study)
        # - video 10 (7.9m, Daily scrum case study)
        # - video 4 (10.0m, Student intern real meeting)
        # - video 1 (10.4m, Daily scrum real team)
        # - video 8 (15.1m, Scrum process case study)
        target_ids = [
            "vietnamese_daily_scrum_3",
            "vietnamese_daily_support_12",
            "vietnamese_daily_scrum_case_10",
            "vietnamese_daily_scrum_4",
            "vietnamese_daily_scrum_1",
            "vietnamese_scrum_process_8"
        ]

    for item in sources:
        if item["id"] in target_ids:
            run_single_benchmark(item)

if __name__ == "__main__":
    main()
