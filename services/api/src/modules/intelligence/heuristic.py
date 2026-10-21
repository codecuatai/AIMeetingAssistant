"""Safe local fallback used when no external LLM adapter is configured.

It intentionally produces proposals only from exact utterances.  The normal
evidence verifier still decides whether a proposal can be published.
"""

from __future__ import annotations

from domain.models import DecisionStatus
from modules.meetings.schemas import CandidateActionItem, CandidateDecision, ProcessMeetingRequest


def enrich_request_with_local_proposals(request: ProcessMeetingRequest) -> ProcessMeetingRequest:
    """Bổ sung đề xuất theo quy tắc cục bộ khi request chưa có candidate AI."""
    has_candidates = bool(request.final_decisions or request.tentative_decisions or request.unresolved_issues or request.action_items)
    if has_candidates:
        if not request.overview:
            request.overview = " ".join(row.text for row in request.utterances[:2]) or "Cuộc họp chưa có phần mô tả."
        return request
    rows = request.utterances
    overview = request.overview or " ".join(row.text for row in rows[:2])
    actions = list(request.action_items)
    for index, row in enumerate(rows, start=1):
        text = row.text.casefold()
        if not any(marker in text for marker in ("chốt", "quyết định", "final", "giữ nguyên")):
            if any(marker in text for marker in ("task", "phụ trách", "cam kết", "sẽ ", "cần ")):
                actions.append(
                    CandidateActionItem(
                        task_id=f"ACT-AUTO-{index}",
                        task_description=row.text,
                        # Never infer an owner from the speaker label.  Human review must assign it explicitly.
                        assignee=None,
                        priority="HIGH" if any(marker in text for marker in ("khẩn", "urgent", "trước")) else "MEDIUM",
                        category="GENERAL",
                        source_ids=[row.source_id],
                        exact_quote=row.text,
                    )
                )
            continue
        unresolved = "chưa chốt" in text or "chưa quyết" in text
        candidate = CandidateDecision(
            decision_id=f"DEC-AUTO-{index}",
            status=DecisionStatus.UNRESOLVED if unresolved else DecisionStatus.FINAL,
            statement=row.text,
            source_ids=[row.source_id],
            exact_quote=row.text,
        )
        if unresolved:
            request.unresolved_issues.append(candidate)
        else:
            request.final_decisions.append(candidate)
    request.overview = overview or "Cuộc họp chưa có phần mô tả."
    request.action_items = actions
    return request
