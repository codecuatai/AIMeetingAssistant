"""Independent voice evidence corrects only clear long-turn label drift."""

from pipelines.speaker_diarization.acoustic import verify_long_turn_speakers


def _row(source, start, end, label):
    return {"sourceId": source, "startTime": start, "endTime": end,
            "speakerLabel": label, "text": source}


def test_clear_long_turn_flip_is_corrected_without_touching_short_or_ambiguous_turns():
    rows = [
        _row("s1", 0, 5, "SPEAKER_00"), _row("s2", 6, 11, "SPEAKER_00"),
        _row("s3", 12, 17, "SPEAKER_02"), _row("s4", 18, 23, "SPEAKER_02"),
        _row("s5", 40, 45, "SPEAKER_00"),
        _row("s6", 50, 50.8, "SPEAKER_00"),
        _row("s7", 60, 65, "SPEAKER_00"),
    ]

    def embedding(start, end):
        if start < 12:
            return [1, 0]
        if start < 23:
            return [0, 1]
        if start < 47:
            return [0.05, 0.95]
        return [0.7, 0.7]

    result, audit = verify_long_turn_speakers(rows, embedding)
    assert [row["speakerLabel"] for row in result] == [
        "SPEAKER_00", "SPEAKER_00", "SPEAKER_02", "SPEAKER_02",
        "SPEAKER_02", "SPEAKER_00", "SPEAKER_00",
    ]
    assert [item["sourceId"] for item in audit["changes"]] == ["s5"]
    assert rows[4]["speakerLabel"] == "SPEAKER_00"


def test_inconsistent_reference_voice_blocks_relabeling():
    rows = [
        _row("s1", 0, 5, "SPEAKER_00"), _row("s2", 6, 11, "SPEAKER_00"),
        _row("s3", 12, 17, "SPEAKER_02"), _row("s4", 18, 23, "SPEAKER_02"),
        _row("s5", 40, 45, "SPEAKER_00"),
    ]
    result, audit = verify_long_turn_speakers(
        rows, lambda start, end: [1, 0] if start < 5 or start >= 40 else [0, 1]
    )
    assert result == rows
    assert audit["reason"] == "inconsistent_reference_voice"


def test_verify_audio_speakers_skips_model_load_when_fewer_than_two_speakers(monkeypatch):
    from pipelines.speaker_diarization import acoustic

    monkeypatch.setattr(acoustic, "_inference", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("must not load WeSpeaker")))
    rows = [_row("s1", 0, 5, "SPEAKER_00")]
    result, audit = acoustic.verify_audio_speakers(rows, b"not-even-opened", model_dir="unused")
    assert result == rows
    assert audit == {"status": "skipped", "reason": "requires_two_established_speakers"}
