"""Shared Markdown formatting for API and worker meeting exports."""

from __future__ import annotations

from typing import Any


def render_meeting_markdown(meeting: dict[str, Any], summary: dict[str, Any]) -> bytes:
    """Render every verified discussion issue without a fixed item limit."""
    groups = summary.get("executiveSummary8Groups", {})
    lines = [f"# {meeting.get('title', 'Cuộc họp')}", "", "## Tóm tắt nhanh", ""]
    points = groups.get("executiveSummary", [])
    if points:
        for item in points:
            sources = ", ".join(item.get("sourceIds", []))
            lines.append(f"- {item.get('text', '')} [{sources}]")
    else:
        lines.append(str(groups.get("overview", "")))
    discussions = groups.get("discussionItems", [])
    if discussions:
        lines.extend(["", "## Nội dung thảo luận theo vấn đề", ""])
        for item in discussions:
            title = str(item.get("title", "")).replace("\n", " ").strip()
            discussion = str(item.get("discussion", "")).replace("\n", " ").strip()
            outcome = str(item["outcome"]).replace("\n", " ").strip() if item.get("outcome") else ""
            sources = ", ".join(dict.fromkeys(
                str(ref.get("sourceId", "")) for ref in item.get("evidence", []) if ref.get("sourceId")
            ))
            line = f"- **{title}:** {discussion}"
            if outcome:
                line += f" **Kết quả:** {outcome}"
            line += f" [{sources}]"
            lines.append(line)
    else:
        lines.extend(["", "## Chủ đề chính", ""])
        lines.extend(f"- {topic}" for topic in groups.get("technicalTopics", []))
    briefing = groups.get("lateJoinerBriefingEvidence", [])
    if briefing:
        lines.extend(["", "## Bối cảnh cho người tham gia muộn", ""])
        for item in briefing:
            sources = ", ".join(item.get("sourceIds", []))
            lines.append(f"- {item.get('text', '')} [{sources}]")
    decisions = [*groups.get("finalDecisions", []), *groups.get("tentativeDecisions", []),
                 *groups.get("unresolvedIssues", [])]
    if decisions:
        lines.extend(["", "## Quyết định và vấn đề chưa chốt", ""])
        for item in decisions:
            lines.append(f"- **{item.get('status', 'FINAL')}** {item.get('statement', '')} "
                         f"[{', '.join(item.get('sourceIds', []))}]")
    actions = groups.get("actionItems", [])
    if actions:
        lines.extend(["", "## Việc cần làm", ""])
        for item in actions:
            assignee = item.get("assignee") or "Chưa giao"
            lines.append(f"- {item.get('taskDescription', '')} — {assignee} "
                         f"[{', '.join(item.get('sourceIds', []))}]")
    return "\n".join(lines).encode("utf-8")
