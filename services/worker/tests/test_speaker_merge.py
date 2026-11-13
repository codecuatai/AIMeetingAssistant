"""Kiểm thử làm mịn các lượt phát ngôn đệm ngắn (Micro-turn smoothing)."""

import pytest

from pipelines.speaker_diarization.alignment import (
    FILLER_WORDS_PATTERN,
    _smooth_word_groups,
    smooth_micro_turns,
    split_transcript_at_speaker_turns,
)
from pipelines.speaker_diarization.models import SpeakerTurn


def test_filler_words_regex_matching():
    assert FILLER_WORDS_PATTERN.match("Dạ")
    assert FILLER_WORDS_PATTERN.match("Vâng")
    assert FILLER_WORDS_PATTERN.match("ờ")
    assert FILLER_WORDS_PATTERN.match("ừ")
    assert FILLER_WORDS_PATTERN.match("Đúng rồi")
    assert FILLER_WORDS_PATTERN.match("Dạ vâng ạ")
    assert FILLER_WORDS_PATTERN.match("Ok.")
    assert FILLER_WORDS_PATTERN.match("dạ rồi")
    assert not FILLER_WORDS_PATTERN.match("Không test luôn hả chị?")
    assert not FILLER_WORDS_PATTERN.match("Ai làm?")
    assert not FILLER_WORDS_PATTERN.match("Chúng ta cần thảo luận")


def test_micro_turn_smoothing_merges_filler_between_same_speaker():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 15.0, "text": "Chúng ta cần kiểm tra lại", "speakerLabel": "SPEAKER_01"},
        {"sourceId": "s2", "startTime": 15.2, "endTime": 15.5, "text": "Dạ", "speakerLabel": "SPEAKER_02"},
        {"sourceId": "s3", "startTime": 15.8, "endTime": 20.0, "text": "trước khi release.", "speakerLabel": "SPEAKER_01"},
    ]
    result = smooth_micro_turns(rows)
    assert len(result) == 1
    assert result[0]["speakerLabel"] == "SPEAKER_01"
    assert result[0]["startTime"] == 10.0
    assert result[0]["endTime"] == 20.0
    assert result[0]["text"] == "Chúng ta cần kiểm tra lại Dạ trước khi release."


def test_micro_turn_smoothing_preserves_substantive_speech():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 15.0, "text": "Chúng ta cần kiểm tra lại", "speakerLabel": "SPEAKER_01"},
        {"sourceId": "s2", "startTime": 15.2, "endTime": 15.8, "text": "Ai làm?", "speakerLabel": "SPEAKER_02"},
        {"sourceId": "s3", "startTime": 16.0, "endTime": 20.0, "text": "trước khi release.", "speakerLabel": "SPEAKER_01"},
    ]
    result = smooth_micro_turns(rows)
    assert len(result) == 3
    assert [r["sourceId"] for r in result] == ["s1", "s2", "s3"]


def test_micro_turn_smoothing_preserves_different_surrounding_speakers():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 15.0, "text": "Chúng ta cần kiểm tra lại", "speakerLabel": "SPEAKER_01"},
        {"sourceId": "s2", "startTime": 15.2, "endTime": 15.5, "text": "Dạ", "speakerLabel": "SPEAKER_UNKNOWN"},
        {"sourceId": "s3", "startTime": 15.8, "endTime": 20.0, "text": "Đúng vậy bên em sẽ hỗ trợ.", "speakerLabel": "SPEAKER_03"},
    ]
    result = smooth_micro_turns(rows)
    assert len(result) == 3


def test_micro_turn_smoothing_preserves_large_gaps():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 15.0, "text": "Chúng ta cần kiểm tra lại", "speakerLabel": "SPEAKER_01"},
        {"sourceId": "s2", "startTime": 16.5, "endTime": 16.8, "text": "Dạ", "speakerLabel": "SPEAKER_02"},
        {"sourceId": "s3", "startTime": 17.0, "endTime": 20.0, "text": "trước khi release.", "speakerLabel": "SPEAKER_01"},
    ]
    # gap between s1 and s2 is 1.5s > 0.6s
    result = smooth_micro_turns(rows)
    assert len(result) == 3


def test_micro_turn_smoothing_preserves_long_turns():
    rows = [
        {"sourceId": "s1", "startTime": 10.0, "endTime": 15.0, "text": "Chúng ta cần kiểm tra lại", "speakerLabel": "SPEAKER_01"},
        {"sourceId": "s2", "startTime": 15.2, "endTime": 16.8, "text": "Dạ đúng rồi", "speakerLabel": "SPEAKER_02"},
        {"sourceId": "s3", "startTime": 17.0, "endTime": 20.0, "text": "trước khi release.", "speakerLabel": "SPEAKER_01"},
    ]
    # duration of s2 is 1.6s > 1.2s
    result = smooth_micro_turns(rows)
    assert len(result) == 3


def test_split_transcript_at_speaker_turns_end_to_end():
    transcript_rows = [
        {
            "sourceId": "asr1",
            "startTime": 0.0,
            "endTime": 10.0,
            "text": "Phần một ờ phần hai.",
            "words": [
                {"startTime": 0.0, "endTime": 3.0, "text": "Phần một"},
                {"startTime": 3.2, "endTime": 3.5, "text": "ờ"},
                {"startTime": 3.7, "endTime": 6.0, "text": "phần hai."},
            ],
        }
    ]
    # Diarization has turn 1 (SPEAKER_01: 0-3.0), turn 2 (SPEAKER_02: 3.1-3.6), turn 3 (SPEAKER_01: 3.7-10.0)
    turns = [
        SpeakerTurn("SPEAKER_01", 0.0, 3.0),
        SpeakerTurn("SPEAKER_02", 3.1, 3.6),
        SpeakerTurn("SPEAKER_01", 3.7, 10.0),
    ]
    result = split_transcript_at_speaker_turns(transcript_rows, turns)
    # The middle filler "ờ" between SPEAKER_01 should be smoothed into SPEAKER_01 rather than creating an isolated row
    assert len(result) == 1
    assert result[0]["speakerLabel"] == "SPEAKER_01"
    assert result[0]["sourceId"] == "s1"
