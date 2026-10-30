"""Xác minh dữ kiện và nguồn dẫn: grounding."""

from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any


def _score(left: str, right: str) -> float:
    """Tính mức khớp của nội dung ứng viên với bằng chứng nguồn."""
    def normalize(value: str) -> str:
        """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của mô-đun."""
        return " ".join(value.casefold().split())

    return SequenceMatcher(None, normalize(left), normalize(right)).ratio()


class GroundingVerifier:
    """Reject proposal claims that cannot be anchored to transcript evidence."""

    def __init__(self, quote_threshold: float = 0.85) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.quote_threshold = quote_threshold

    def verify(
        self,
        proposal: dict[str, Any],
        utterances: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, str]]]:
        """Đối chiếu nội dung đề xuất với bằng chứng trước khi sử dụng."""
        evidence = {str(row["sourceId"]): row for row in utterances}
        collections = {"executiveSummary", "lateJoinerBriefing", "decisions", "actionItems"}
        accepted: dict[str, Any] = {key: value for key, value in proposal.items() if key not in collections}
        accepted["executiveSummary"] = []
        accepted["lateJoinerBriefing"] = []
        accepted["decisions"] = []
        accepted["actionItems"] = []
        rejected: list[dict[str, str]] = []
        for collection_name in ("executiveSummary", "lateJoinerBriefing", "decisions", "actionItems"):
            candidates = proposal.get(collection_name, [])
            if not isinstance(candidates, list):
                rejected.append({"itemId": collection_name, "reason": "expected an array"})
                continue
            for index, item in enumerate(candidates, start=1):
                if not isinstance(item, dict):
                    rejected.append({"itemId": f"{collection_name}-{index}", "reason": "expected an object"})
                    continue
                source_ids = [str(source_id) for source_id in item.get("sourceIds", [])]
                rows = [evidence[source_id] for source_id in source_ids if source_id in evidence]
                quote = str(item.get("exactQuote", item.get("statement", item.get("taskDescription", item.get("text", "")))))
                item_id = str(item.get("pointId", item.get("decisionId", item.get("taskId", f"{collection_name}-{index}"))))
                if not rows or len(rows) != len(source_ids):
                    rejected.append({"itemId": item_id, "reason": "missing or unknown source ids"})
                    continue
                cited_text = " ".join(str(row["text"]) for row in rows)
                score = max(_score(quote, cited_text), *(_score(quote, str(row["text"])) for row in rows))
                if score < self.quote_threshold:
                    rejected.append({"itemId": item_id, "reason": f"quote similarity {score:.3f} below threshold {self.quote_threshold:.3f}"})
                    continue
                hydrated = dict(item)
                hydrated["sourceIds"] = source_ids
                hydrated["exactQuote"] = quote
                hydrated["startTime"] = min(float(row["startTime"]) for row in rows)
                hydrated["endTime"] = max(float(row["endTime"]) for row in rows)
                hydrated["verificationScore"] = round(score, 4)
                if collection_name in {"executiveSummary", "lateJoinerBriefing"}:
                    if not str(item.get("text", "")).strip():
                        rejected.append({"itemId": item_id, "reason": "empty summary text"})
                        continue
                elif collection_name == "actionItems":
                    hydrated.setdefault("assignee", None)
                    hydrated.setdefault("isUnassigned", hydrated["assignee"] is None)
                    hydrated.setdefault("priority", "MEDIUM")
                    hydrated.setdefault("category", "GENERAL")
                    hydrated.setdefault("deadlineIso", None)
                    hydrated.setdefault("status", "PROPOSED_BY_AI")
                else:
                    hydrated.setdefault("status", "FINAL")
                accepted[collection_name].append(hydrated)
        return accepted, rejected
