from __future__ import annotations

from difflib import SequenceMatcher
from typing import Any


def _score(left: str, right: str) -> float:
    def normalize(value: str) -> str:
        return " ".join(value.casefold().split())

    return SequenceMatcher(None, normalize(left), normalize(right)).ratio()


class GroundingVerifier:
    """Reject proposal claims that cannot be anchored to transcript evidence."""

    def __init__(self, quote_threshold: float = 0.85) -> None:
        self.quote_threshold = quote_threshold

    def verify(
        self,
        proposal: dict[str, Any],
        utterances: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], list[dict[str, str]]]:
        evidence = {str(row["sourceId"]): row for row in utterances}
        accepted: dict[str, Any] = {key: value for key, value in proposal.items() if key not in {"decisions", "actionItems"}}
        accepted["decisions"] = []
        accepted["actionItems"] = []
        rejected: list[dict[str, str]] = []
        for collection_name in ("decisions", "actionItems"):
            for index, item in enumerate(proposal.get(collection_name, []), start=1):
                source_ids = [str(source_id) for source_id in item.get("sourceIds", [])]
                rows = [evidence[source_id] for source_id in source_ids if source_id in evidence]
                quote = str(item.get("exactQuote", item.get("statement", item.get("taskDescription", ""))))
                if not rows:
                    rejected.append({"itemId": str(item.get("decisionId", item.get("taskId", f"{collection_name}-{index}"))), "reason": "unknown source ids"})
                    continue
                score = max(_score(quote, str(row["text"])) for row in rows)
                if score < self.quote_threshold:
                    rejected.append({"itemId": str(item.get("decisionId", item.get("taskId", f"{collection_name}-{index}"))), "reason": f"quote similarity {score:.3f} below threshold {self.quote_threshold:.3f}"})
                    continue
                hydrated = dict(item)
                hydrated["sourceIds"] = source_ids
                hydrated["exactQuote"] = quote
                hydrated["startTime"] = min(float(row["startTime"]) for row in rows)
                hydrated["endTime"] = max(float(row["endTime"]) for row in rows)
                hydrated["verificationScore"] = round(score, 4)
                if collection_name == "actionItems":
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
