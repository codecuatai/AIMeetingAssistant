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
    technical_topics = sorted({word for row in utterances for word in str(row["text"]).split() if len(word) >= 5})[:12]
    overview = str(proposal.get("overview") or (utterances[0]["text"] if utterances else "Chưa có transcript để tạo tổng quan."))
    return {
        "schemaVersion": "1.0.0",
        "meetingId": meeting["meetingId"],
        "anchorDatetime": meeting["anchorDatetime"],
        "operationalMode": meeting["operationalMode"],
        "executiveSummary8Groups": {
            "overview": overview,
            "technicalTopics": list(proposal.get("technicalTopics", technical_topics)),
            "finalDecisions": [item for item in decisions if item.get("status", "FINAL") == "FINAL"],
            "tentativeDecisions": [item for item in decisions if item.get("status") == "TENTATIVE"],
            "unresolvedIssues": [item for item in decisions if item.get("status") == "UNRESOLVED"],
            "actionItems": actions,
            "unassignedAlerts": unassigned,
            "lateJoinerBriefing": str(proposal.get("lateJoinerBriefing", "")),
        },
    }
