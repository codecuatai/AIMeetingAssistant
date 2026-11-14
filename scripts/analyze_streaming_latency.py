"""Diagnostic alignment against machine word timestamps, not an SLA certificate.

Usage: python scripts/analyze_streaming_latency.py reference.json run-results.json
The reference contains dataclass-serialized TranscriptSegments with word timings.
"""

import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path


def tokens(text):
    return re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold())


def pairs(left, right):
    return [
        (block.a + offset, block.b + offset)
        for block in difflib.SequenceMatcher(
            None, left, right, autojunk=False
        ).get_matching_blocks()
        for offset in range(block.size)
    ]


def percentiles(values):
    values = sorted(values)
    if not values:
        return None
    return {
        "p50Ms": round(values[int((len(values) - 1) * 0.5)], 1),
        "p95Ms": round(values[int((len(values) - 1) * 0.95)], 1),
        "negativeCount": sum(value < 0 for value in values),
        "count": len(values),
    }


def analyze(reference_path, result_path):
    reference = json.loads(Path(reference_path).read_text(encoding="utf-8"))
    run = json.loads(Path(result_path).read_text(encoding="utf-8"))
    timed_words = [
        (token, word["end_time"] * 1000)
        for segment in reference["segments"]
        for word in segment["words"]
        for token in tokens(word["text"])
    ]
    final_tokens = tokens(
        " ".join(row["text"] for row in run["snapshot"]["segments"] if row["isFinal"])
    )
    reference_pairs = pairs([word for word, _ in timed_words], final_tokens)
    evidence = run["evidence"]
    segments = {}
    first, stable = {}, {}
    for event in evidence["events"]:
        if event["eventType"] not in {"transcript.partial", "transcript.segment.final"}:
            continue
        segment = event["payload"]["segment"]
        segments[segment["sourceId"]] = segment
        rendered = next(
            (
                row
                for row in evidence["renders"]
                if row["cursor"] == event["cursor"] and segment["text"] in row["text"]
            ),
            None,
        )
        if not rendered:
            continue
        current = tokens(" ".join(row["text"] for row in segments.values()))
        present = {left for left, _ in pairs(final_tokens, current)}
        at = rendered["at"] - evidence["sourceStart"]
        for index in range(len(final_tokens)):
            if index in present:
                first.setdefault(index, at)
                stable.setdefault(index, at)
            else:
                stable.pop(index, None)
    first_latencies = [
        first[right] - timed_words[left][1]
        for left, right in reference_pairs
        if right in first
    ]
    stable_latencies = [
        stable[right] - timed_words[left][1]
        for left, right in reference_pairs
        if right in stable
    ]
    result = {
        "kind": "diagnostic_only_machine_reference",
        "reference": reference["source"],
        "referenceTokens": len(timed_words),
        "finalTokens": len(final_tokens),
        "alignedTokens": len(reference_pairs),
        "alignmentCoverage": round(len(reference_pairs) / max(1, len(timed_words)), 3),
        "firstAppearance": percentiles(first_latencies),
        "stableAppearance": percentiles(stable_latencies),
        "limitations": "Machine timestamp bias and repeated-token alignment affect these values. Unmatched words are reported in coverage, not silently treated as fast. Human timing/quality annotation is required for SLA acceptance.",
    }
    output = Path(result_path).with_name(
        Path(result_path).stem + "-timing-diagnostic.json"
    )
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    print(json.dumps(analyze(sys.argv[1], sys.argv[2]), ensure_ascii=False, indent=2))
