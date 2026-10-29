"""Trích xuất thông tin cuộc họp từ bản chép lời: contract."""

from __future__ import annotations

from typing import Any


def build_meeting_output(
    *,
    meeting: dict[str, Any],
    utterances: list[dict[str, Any]],
    proposal: dict[str, Any],
    rejected: list[dict[str, str]],
) -> dict[str, Any]:
    """Tạo cuộc họp đầu ra từ dữ liệu đầu vào."""
    decisions = list(proposal.get("decisions", []))
    actions = list(proposal.get("actionItems", []))
    unassigned = [item for item in actions if item.get("assignee") is None or item.get("isUnassigned")]
    executive_summary = list(proposal.get("executiveSummary", []))[:7]
    briefing_points = list(proposal.get("lateJoinerBriefing", []))
    technical_topics = list(proposal.get("technicalTopics", []))
    # This legacy field remains for existing clients; compose it only from verified points.
    overview = " ".join(str(item.get("text", "")) for item in executive_summary) or "Chưa đủ bằng chứng trong bản ghi để tạo tóm tắt điều hành."
    return {
        "schemaVersion": "1.0.0",
        "meetingId": meeting["meetingId"],
        "anchorDatetime": meeting["anchorDatetime"],
        "operationalMode": meeting["operationalMode"],
        "executiveSummary8Groups": {
            "overview": overview,
            "executiveSummary": executive_summary,
            "technicalTopics": technical_topics,
            "finalDecisions": [item for item in decisions if item.get("status", "FINAL") == "FINAL"],
            "tentativeDecisions": [item for item in decisions if item.get("status") == "TENTATIVE"],
            "unresolvedIssues": [item for item in decisions if item.get("status") == "UNRESOLVED"],
            "actionItems": actions,
            "unassignedAlerts": unassigned,
            "lateJoinerBriefing": " ".join(str(item.get("text", "")) for item in briefing_points),
            "lateJoinerBriefingEvidence": briefing_points,
        },
    }
