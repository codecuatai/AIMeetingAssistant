"""Đối chiếu nhãn bị tách lẻ với một mô hình diarization độc lập trên audio.

Không dùng nội dung chữ, số thứ tự nhãn hay khoảng cách tới câu bên cạnh để
đoán giọng. Các nhãn có lời nói đồng thời hoặc kết quả đối chiếu mơ hồ được giữ.
"""

from collections import defaultdict
import io
import math
import wave

from .models import SpeakerTurn, overlap_seconds


def _intervals(turns):
    grouped = defaultdict(list)
    for turn in turns:
        if (turn.speaker_label == "SPEAKER_UNKNOWN" or not math.isfinite(turn.start_time)
                or not math.isfinite(turn.end_time) or turn.start_time < 0 or turn.end_time <= turn.start_time):
            continue
        grouped[turn.speaker_label].append((turn.start_time, turn.end_time))
    result = {}
    for label, spans in grouped.items():
        merged = []
        for start, end in sorted(spans):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        result[label] = merged
    return result


def _duration(spans):
    return sum(end - start for start, end in spans)


def _overlap(left, right):
    return sum(overlap_seconds(a, b, c, d) for a, b in left for c, d in right)


def has_short_speaker_fragment(turns: list[SpeakerTurn]) -> bool:
    groups = _intervals(turns)
    durations = [_duration(spans) for spans in groups.values()]
    return any(0.5 <= value <= 3 for value in durations) and any(value >= 8 for value in durations)


def build_verification_audio(audio: bytes, turns: list[SpeakerTurn]) -> tuple[bytes, list[SpeakerTurn]]:
    """Tối đa bốn mẫu 2s mỗi giọng và các fragment; giữ nguyên tốc độ audio.

    Mốc thời gian đầu ra thuộc montage riêng, chỉ dùng đối chiếu. Không thay
    timestamp hoặc source ID của transcript gốc. Giới hạn tám nhãn và 60s audio.
    """
    groups = _intervals(turns)
    duration = {label: _duration(spans) for label, spans in groups.items()}
    if len(groups) > 8:
        raise ValueError("Too many speaker labels for local verification")
    selected = []
    for label, spans in groups.items():
        if duration[label] < 8:
            continue
        # Bốn cửa sổ không chồng lấp, có thể lấy từ một lượt nói dài.
        candidates = []
        for start, end in spans:
            length = end - start
            count = min(4, int(length // 2))
            for index in range(count):
                center = start + (index + 0.5) * length / count
                candidates.append((max(start, center - 1), min(end, center + 1)))
        if len(candidates) >= 4:
            # Neo nhãn bằng các mẫu đầu tiên, tránh trộn với các đoạn dài về
            # sau mà model chính có thể đã đổi/nhầm nhãn giữa hai giọng.
            selected.extend((label, start, end) for start, end in candidates[:4])
    for label, spans in groups.items():
        if 0.5 <= duration[label] <= 3:
            selected.extend((label, start, end) for start, end in spans)
    manifest = []
    with wave.open(io.BytesIO(audio), "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            raise ValueError("Speaker verification requires mono PCM16 WAV")
        rate = source.getframerate()
        pieces = []
        offset = 0
        silence = b'\0\0' * round(0.6 * rate)
        for label, start, end in selected:
            first, last = round(start * rate), min(source.getnframes(), round(end * rate))
            if first < 0 or last <= first or first >= source.getnframes():
                raise ValueError("Speaker timestamp outside audio")
            source.setpos(first)
            frames = source.readframes(last - first)
            count = len(frames) // 2
            if offset + count > 60 * rate:
                raise ValueError("Speaker verification exceeds audio budget")
            manifest.append(SpeakerTurn(label, offset / rate, (offset + count) / rate))
            pieces.extend((frames, silence))
            offset += count + len(silence) // 2
        if not pieces:
            raise ValueError("Insufficient speaker reference audio")
        output = io.BytesIO()
        with wave.open(output, "wb") as target:
            target.setnchannels(1)
            target.setsampwidth(2)
            target.setframerate(rate)
            target.writeframes(b''.join(pieces))
    return output.getvalue(), manifest


def verified_short_speaker_merges(primary: list[SpeakerTurn], reference: list[SpeakerTurn]) -> dict:
    """Chỉ gộp fragment 0.5–3s vào giọng >=8s khi mô hình độc lập đồng ý.

    Ngưỡng là độ phủ thời gian, không phải xác suất model đúng. Hai nhãn phải
    khớp cùng một giọng tham chiếu với độ phủ >=80%, giọng cạnh tranh <=20%.
    Không gộp các giọng nói chồng thời gian.
    """
    groups, reference_groups = _intervals(primary), _intervals(reference)
    duration = {label: _duration(spans) for label, spans in groups.items()}
    matches = {}
    for label, spans in groups.items():
        ranked = sorted(((name, _overlap(spans, other) / duration[label])
                         for name, other in reference_groups.items()), key=lambda row: row[1], reverse=True)
        if not ranked:
            continue
        second = ranked[1][1] if len(ranked) > 1 else 0
        if ranked[0][1] >= 0.8 and second <= 0.2:
            matches[label] = (ranked[0][0], min(1.0, ranked[0][1]))
    anchors = [label for label in groups if duration[label] >= 8 and label in matches]
    aliases, evidence = {}, []
    for source in groups:
        if not (0.5 <= duration[source] <= 3) or source not in matches:
            continue
        targets = [target for target in anchors if matches[source][0] == matches[target][0]
                   and _overlap(groups[source], groups[target]) <= 0.05]
        # Multiple established labels for the same reference voice are ambiguous.
        if len(targets) != 1:
            continue
        target = targets[0]
        aliases[source] = target
        evidence.append({"sourceSpeaker": source, "targetSpeaker": target,
                         "referenceSpeaker": matches[source][0],
                         "sourceAgreement": round(matches[source][1], 4),
                         "targetAgreement": round(matches[target][1], 4)})
    return {"aliases": aliases, "evidence": evidence}
