from app.domain.models import ActionItem, DecisionItem, UtteranceEvidence
from app.modules.intelligence.evidence import ValidationResult, validate_summary_with


def verify_items(
    items: list[DecisionItem | ActionItem],
    evidence: list[UtteranceEvidence],
    quote_threshold: float,
) -> ValidationResult:
    """Application boundary for deterministic verification before persistence."""

    return validate_summary_with(items, evidence, quote_threshold=quote_threshold)
