"""Adapter mô hình ngôn ngữ; tạo kết quả theo quy tắc xác định."""

from collections.abc import Mapping, Sequence


class HeuristicStructuredLlm:
    """Deterministic offline provider for local development and tests."""

    def generate(self, prompt: str, *, schema_name: str, context: Sequence[str]) -> Mapping[str, object]:
        """Tạo đề xuất có cấu trúc bằng quy tắc cục bộ, không gọi LLM bên ngoài."""
        decisions: list[dict[str, object]] = []
        actions: list[dict[str, object]] = []
        for index, row in enumerate(context, start=1):
            if "]" not in row:
                continue
            source_id, text = row.split("]", 1)
            source_id = source_id.removeprefix("[")
            text = text.strip()
            lowered = text.casefold()
            if any(marker in lowered for marker in ("chốt", "quyết định", "final")):
                decisions.append({"decisionId": f"DEC-AUTO-{index}", "status": "FINAL", "statement": text, "sourceIds": [source_id], "exactQuote": text})
            elif any(marker in lowered for marker in ("task", "phụ trách", "cam kết", "sẽ ", "cần ")):
                actions.append({"taskId": f"ACT-AUTO-{index}", "taskDescription": text, "sourceIds": [source_id], "exactQuote": text, "assignee": None, "priority": "MEDIUM", "category": "GENERAL"})
        return {"schemaVersion": "1.0.0", "executiveSummary": [], "decisions": decisions, "actionItems": actions}

