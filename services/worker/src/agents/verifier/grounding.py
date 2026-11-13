"""Xác minh dữ kiện và nguồn dẫn: grounding."""

from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Any


_EXPLICIT_DECISION = re.compile(r"\b(chốt|đồng ý|thống nhất|nhất trí|quyết định|agreed|decided)\b", re.I)


def _explicit_decision_quote(quote: str) -> bool:
    """Require a short, direct agreement phrase instead of generic advice about decisions."""
    match = _EXPLICIT_DECISION.search(quote)
    if match is None or match.start() > 45:
        return False
    prefix = quote[:match.start()].casefold()
    return not any(softener in prefix for softener in ("ví dụ", "giả sử", "nếu ", "em nghĩ", "có thể", "đề xuất", "cái ", "một ", "các "))


def _score(left: str, right: str) -> float:
    """Tính mức khớp của nội dung ứng viên với bằng chứng nguồn."""
    def normalize(value: str) -> str:
        """Tạo kết quả chuẩn hóa từ dữ liệu đầu vào của mô-đun."""
        return " ".join(value.casefold().split())

    left_text, right_text = normalize(left), normalize(right)
    if left_text and left_text in right_text:
        return 1.0
    return SequenceMatcher(None, left_text, right_text).ratio()


def _quote_without_context(value: object) -> str:
    """Remove an accidentally copied source/speaker hint, never transcript content."""
    return re.sub(r"^\s*\[[^\]]+\]\s*(?:<speaker:[^>]+>\s*)?", "", str(value)).strip()


def _is_exact_quote(quote: str, source: str) -> bool:
    """Allow whitespace/case variation, but no invented or changed words."""
    normalized_quote = " ".join(quote.casefold().split())
    normalized_source = " ".join(source.casefold().split())
    return bool(normalized_quote) and normalized_quote in normalized_source


def _normalize_source_id(raw_id: Any) -> str:
    """Normalize source id to standard 'sN' format (e.g. 24 -> 's24', '[s24]' -> 's24')."""
    if raw_id is None:
        return ""
    s = str(raw_id).strip().strip("[]")
    if not s:
        return ""
    if s.isdigit():
        return f"s{s}"
    if s.lower().startswith("s") and s[1:].isdigit():
        return f"s{s[1:]}"
    return s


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
        collections = {"executiveSummary", "discussionItems", "lateJoinerBriefing", "decisions", "actionItems"}
        accepted: dict[str, Any] = {key: value for key, value in proposal.items() if key not in collections}
        accepted["executiveSummary"] = []
        accepted["discussionItems"] = []
        accepted["lateJoinerBriefing"] = []
        accepted["decisions"] = []
        accepted["actionItems"] = []
        rejected: list[dict[str, str]] = []
        for collection_name in ("executiveSummary", "discussionItems", "lateJoinerBriefing", "decisions", "actionItems"):
            candidates = proposal.get(collection_name, [])
            if not isinstance(candidates, list):
                rejected.append({"itemId": collection_name, "reason": "expected an array"})
                continue
            for index, item in enumerate(candidates, start=1):
                if not isinstance(item, dict):
                    rejected.append({"itemId": f"{collection_name}-{index}", "reason": "expected an object"})
                    continue
                if collection_name == "discussionItems":
                    self._verify_discussion(item, index, evidence, accepted["discussionItems"], rejected)
                    continue
                source_ids = [_normalize_source_id(source_id) for source_id in item.get("sourceIds", [])]
                source_ids = [sid for sid in source_ids if sid]
                rows = [evidence[source_id] for source_id in source_ids if source_id in evidence]
                quote = _quote_without_context(item.get("exactQuote", item.get("statement", item.get("taskDescription", item.get("text", "")))))
                item_id = str(item.get("pointId", item.get("decisionId", item.get("taskId", f"{collection_name}-{index}"))))
                if not rows or len(rows) != len(source_ids):
                    rejected.append({"itemId": item_id, "reason": "missing or unknown source ids"})
                    continue
                cited_text = " ".join(str(row["text"]) for row in rows)
                score = max(_score(quote, cited_text), *(_score(quote, str(row["text"])) for row in rows))
                if score < self.quote_threshold:
                    rejected.append({"itemId": item_id, "reason": f"quote similarity {score:.3f} below threshold {self.quote_threshold:.3f}"})
                    continue
                if collection_name == "decisions" and item.get("status", "FINAL") == "FINAL" and not _explicit_decision_quote(quote):
                    rejected.append({"itemId": item_id, "reason": "no explicit decision language in cited quote"})
                    continue
                if collection_name in {"executiveSummary", "lateJoinerBriefing"} and item.get("category") == "DECISION" and not _explicit_decision_quote(quote):
                    rejected.append({"itemId": item_id, "reason": "summary labels a suggestion as a decision"})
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
                    if hydrated.get("assignee") is not None:
                        raw_assignee = str(hydrated["assignee"]).strip()
                        if not raw_assignee or raw_assignee.lower() in {"null", "none", "unassigned", "chưa giao", "chưa rõ"}:
                            hydrated["assignee"] = None
                        else:
                            hydrated["assignee"] = raw_assignee
                    hydrated.setdefault("isUnassigned", hydrated["assignee"] is None)
                    hydrated.setdefault("priority", "MEDIUM")
                    hydrated.setdefault("category", "GENERAL")
                    hydrated.setdefault("deadlineIso", None)
                    hydrated.setdefault("status", "PROPOSED_BY_AI")
                else:
                    hydrated.setdefault("status", "FINAL")
                accepted[collection_name].append(hydrated)
        return accepted, rejected

    def _verify_discussion(
        self,
        item: dict[str, Any],
        index: int,
        evidence: dict[str, dict[str, Any]],
        accepted: list[dict[str, Any]],
        rejected: list[dict[str, str]],
    ) -> None:
        """Verify each quote; retain a cautious source-only description after partial failure."""
        topic_id = str(item.get("topicId") or f"TOP-{index}")
        title = str(item.get("title", "")).strip()
        discussion = str(item.get("discussion", "")).strip()
        status = str(item.get("status", "INFORMATIONAL"))
        if not title or not discussion or status not in {"DECIDED", "OPEN", "DEFERRED", "INFORMATIONAL"}:
            rejected.append({"itemId": topic_id, "reason": "invalid discussion item"})
            return
        refs = item.get("evidence", [])
        if not isinstance(refs, list):
            rejected.append({"itemId": topic_id, "reason": "evidence must be an array"})
            return
        valid: list[dict[str, Any]] = []
        repaired_quote = False
        for ref_index, ref in enumerate(refs, start=1):
            if not isinstance(ref, dict):
                rejected.append({"itemId": f"{topic_id}:evidence-{ref_index}", "reason": "expected an object"})
                continue
            source_id = _normalize_source_id(ref.get("sourceId", ""))
            row = evidence.get(source_id)
            quote = _quote_without_context(ref.get("exactQuote", ""))
            if row is None:
                rejected.append({"itemId": f"{topic_id}:evidence-{ref_index}", "reason": "unknown source id"})
                continue
            source_text = str(row["text"]).strip()
            if not source_text:
                rejected.append({"itemId": f"{topic_id}:evidence-{ref_index}",
                                 "reason": "source text is empty"})
                continue
            if not _is_exact_quote(quote, source_text):
                # The source ID is valid, but the model paraphrased the citation.
                # Use the actual utterance so the displayed quote remains truthful.
                quote = source_text
                repaired_quote = True
                rejected.append({"itemId": f"{topic_id}:evidence-{ref_index}",
                                 "reason": "model quote replaced with exact source utterance"})
            valid.append({"sourceId": source_id, "exactQuote": quote,
                          "startTime": float(row["startTime"]), "endTime": float(row["endTime"]),
                          "verificationScore": 1.0})
        if not valid:
            rejected.append({"itemId": topic_id, "reason": "no valid discussion evidence"})
            return
        partial_failure = len(valid) != len(refs)
        if partial_failure:
            # The lost quote may have supported an untraceable claim. Publish only verified words.
            discussion = " ".join(dict.fromkeys(ref["exactQuote"] for ref in valid))
            status = "INFORMATIONAL"
            outcome = None
        else:
            outcome = str(item["outcome"]).strip() if item.get("outcome") is not None else None
            outcome_id = _normalize_source_id(item.get("outcomeSourceId") or "")
            outcome_refs = [ref for ref in valid if ref["sourceId"] == outcome_id]
            if status == "DECIDED" and (repaired_quote or not outcome or not outcome_refs
                                        or not any(_explicit_decision_quote(ref["exactQuote"]) for ref in outcome_refs)):
                rejected.append({"itemId": topic_id, "reason": "decision has no verified outcome source"})
                status, outcome = "OPEN", None
                discussion = " ".join(dict.fromkeys(ref["exactQuote"] for ref in valid))
        accepted.append({"topicId": f"TOP-{index}", "title": title, "discussion": discussion,
                         "outcome": outcome, "status": status, "evidence": valid})
