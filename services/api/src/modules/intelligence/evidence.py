"""Kiểm tra và tạo nội dung có bằng chứng: bằng chứng."""

from dataclasses import dataclass
from difflib import SequenceMatcher

from domain.models import ActionItem, DecisionItem, EvidenceRef, UtteranceEvidence


@dataclass(frozen=True, slots=True)
class RejectedEvidence:
    """Định nghĩa rejected bằng chứng cho thành phần này."""
    item_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class ValidationResult:
    """Biểu diễn validation kết quả và các trường dữ liệu liên quan."""
    accepted: list[EvidenceRef]
    rejected: list[RejectedEvidence]


def _normalize(value: str) -> str:
    """Chuẩn hóa văn bản để so sánh nhất quán."""
    return " ".join(value.casefold().split())


def _quote_score(quote: str, evidence_text: str) -> float:
    """Đo mức khớp giữa trích dẫn và phát ngôn nguồn."""
    return SequenceMatcher(None, _normalize(quote), _normalize(evidence_text)).ratio()


def _validate_item(item: EvidenceRef, evidence_by_id: dict[str, UtteranceEvidence], threshold: float) -> str | None:
    """Kiểm tra nguồn, trích dẫn và thời gian của một mục được trích xuất."""
    missing = [source_id for source_id in item.source_ids if source_id not in evidence_by_id]
    if missing:
        return f"unknown source ids: {', '.join(missing)}"

    source_rows = [evidence_by_id[source_id] for source_id in item.source_ids]
    best_score = max(_quote_score(item.exact_quote, row.text) for row in source_rows)
    if best_score < threshold:
        return f"quote similarity {best_score:.3f} is below threshold {threshold:.3f}"
    return None


def validate_summary_with(
    items: list[DecisionItem | ActionItem],
    evidence: list[UtteranceEvidence],
    *,
    quote_threshold: float = 0.85,
) -> ValidationResult:
    """Validate evidence and hydrate timestamps before output is publishable."""

    evidence_by_id = {row.source_id: row for row in evidence}
    accepted: list[EvidenceRef] = []
    rejected: list[RejectedEvidence] = []

    for item in items:
        reason = _validate_item(item, evidence_by_id, quote_threshold)
        if reason:
            item_id = getattr(item, "task_id", getattr(item, "decision_id", "unknown"))
            rejected.append(RejectedEvidence(item_id=item_id, reason=reason))
            continue

        source_rows = [evidence_by_id[source_id] for source_id in item.source_ids]
        item.start_time = min(row.start_time for row in source_rows)
        item.end_time = max(row.end_time for row in source_rows)
        item.verification_score = max(_quote_score(item.exact_quote, row.text) for row in source_rows)
        accepted.append(item)

    return ValidationResult(accepted=accepted, rejected=rejected)
