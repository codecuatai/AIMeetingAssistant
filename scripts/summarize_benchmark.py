import json

with open("artifacts/benchmark_results.json", encoding="utf-8") as f:
    data = json.load(f)

# Deduplicate by id, keeping latest run
records_by_id = {}
for d in data:
    records_by_id[d["id"]] = d

print(f"Total benchmark records (unique videos completed: {len(records_by_id)}):")
print("=" * 115)
print(f"{'ID':<32} | {'Status':<14} | {'Audio(m)':<8} | {'Pipe(s)':<8} | {'Spk':<4} | {'Utter':<6} | {'Words':<6} | {'Act':<4} | {'Dec':<4}")
print("=" * 115)

total_audio_s = 0.0
total_pipeline_s = 0.0
total_words = 0
total_actions = 0
total_decisions = 0

for vid_id, d in records_by_id.items():
    tr = d.get("transcript", {}) or {}
    sm = d.get("summary", {}) or {}
    dur_m = d.get('duration_minutes', 0.0)
    total_audio_s += dur_m * 60.0
    pipe_s = d.get('total_pipeline_time_s', 0.0)
    total_pipeline_s += pipe_s
    spk_cnt = len(tr.get("unique_speakers", []))
    utter = tr.get("utterance_count", 0)
    words = tr.get("total_words", 0)
    total_words += words
    act = sm.get("action_count", 0)
    total_actions += act
    dec = sm.get("decision_count", 0)
    total_decisions += dec
    status = d.get("status", "UNKNOWN")
    print(f"{vid_id:<32} | {status:<14} | {dur_m:<8.1f} | {pipe_s:<8.1f} | {spk_cnt:<4} | {utter:<6} | {words:<6} | {act:<4} | {dec:<4}")

print("=" * 115)
print(f"TOTAL: Audio: {total_audio_s/3600:.2f} hrs | Pipeline: {total_pipeline_s:.1f} s | Words: {total_words} | Action Items: {total_actions} | Decisions: {total_decisions}")
print(f"Effective Real-Time Factor (RTF): {total_pipeline_s / max(1.0, total_audio_s):.3f}x")
