"""Kiểm thử hành vi API và miền: bằng chứng validation."""

from domain.models import ActionItem, UtteranceEvidence
from services.evidence_validation import validate_summary_with


def evidence_rows() -> list[UtteranceEvidence]:
    """Tạo phát ngôn mẫu có source ID và timestamp cho kiểm thử bằng chứng."""
    return [
        UtteranceEvidence(source_id="s2", start_time=16, end_time=42, speaker_label="Duy", text="Hải nhận task refactor API refresh token trước 17h."),
        UtteranceEvidence(source_id="s3", start_time=43, end_time=58, speaker_label="Hải", text="Em cam kết hoàn thành trước 17h."),
    ]


def test_validator_hydrates_timestamps_from_evidence() -> None:
    """Kiểm tra validator hydrates timestamps từ bằng chứng theo hợp đồng của hệ thống."""
    item = ActionItem(
        task_id="ACT-01",
        task_description="Refactor refresh token API",
        assignee="Hải",
        priority="HIGH",
        category="HOTFIX",
        source_ids=["s2", "s3"],
        exact_quote="Hải nhận task refactor API refresh token trước 17h.",
        start_time=0,
        end_time=999,
        verification_score=0,
    )

    result = validate_summary_with([item], evidence_rows())

    assert not result.rejected
    assert result.accepted[0].start_time == 16
    assert result.accepted[0].end_time == 58


def test_unknown_source_is_rejected() -> None:
    """Kiểm tra unknown nguồn is rejected theo hợp đồng của hệ thống."""
    item = ActionItem(
        task_id="ACT-02",
        task_description="Write k6 script",
        assignee=None,
        priority="HIGH",
        category="TESTING",
        source_ids=["s999"],
        exact_quote="Write k6 script",
        start_time=0,
        end_time=1,
        verification_score=0,
    )

    result = validate_summary_with([item], evidence_rows())

    assert result.accepted == []
    assert result.rejected[0].item_id == "ACT-02"
    assert "unknown source ids" in result.rejected[0].reason
