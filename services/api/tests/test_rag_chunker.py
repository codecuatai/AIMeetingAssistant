"""Kiểm thử SpeakerAwareChunker."""

from modules.rag.chunker import SpeakerAwareChunker


def test_chunker_empty_input():
    chunker = SpeakerAwareChunker()
    assert chunker.chunk("m1", []) == []


def test_chunker_preserves_speaker_and_timestamps():
    chunker = SpeakerAwareChunker(max_chars=200, overlap_turns=1)
    utterances = [
        {"sourceId": "s1", "speakerName": "An", "speakerId": "spk_1", "text": "Chào mọi người, hôm nay ta họp sprint.", "startTime": 1.0, "endTime": 4.5},
        {"sourceId": "s2", "speakerName": "Bình", "speakerId": "spk_2", "text": "Phần API đã hoàn thành xong.", "startTime": 5.0, "endTime": 8.2},
        {"sourceId": "s3", "speakerName": "An", "speakerId": "spk_1", "text": "Tốt lắm, còn phần worker thế nào?", "startTime": 9.0, "endTime": 12.0},
    ]
    chunks = chunker.chunk("meet-123", utterances)
    assert len(chunks) >= 1
    first = chunks[0]
    assert first.meeting_id == "meet-123"
    assert "s1" in first.source_ids
    assert "An: Chào mọi người" in first.text
    assert first.start_time == 1.0
    assert first.end_time >= 4.5


def test_chunker_sliding_window_overlap():
    chunker = SpeakerAwareChunker(max_chars=60, overlap_turns=1)
    utterances = [
        {"sourceId": "s1", "speakerName": "A", "text": "Nội dung số một rất dài để kiểm tra cắt chunk.", "startTime": 0.0, "endTime": 2.0},
        {"sourceId": "s2", "speakerName": "B", "text": "Nội dung số hai phản hồi lại.", "startTime": 2.5, "endTime": 4.0},
        {"sourceId": "s3", "speakerName": "A", "text": "Nội dung số ba chốt vấn đề.", "startTime": 4.5, "endTime": 6.0},
    ]
    chunks = chunker.chunk("meet-456", utterances)
    assert len(chunks) >= 2
    # Verify chunk numbering and format
    assert chunks[0].chunk_id == "meet-456:chunk:1"
    assert chunks[1].chunk_id == "meet-456:chunk:2"
