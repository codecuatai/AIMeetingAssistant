"""Meaningful coverage for topic extraction, grounding and complete exports."""

from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
import pytest

from jsonschema import Draft202012Validator
from pypdf import PdfReader

from agents.extractor.contract import build_meeting_output
from agents.extractor.llm_agent import AUDIT_PROMPT, EXTRACTION_PROMPT, LlmExtractor, _combine_window_proposals
from agents.verifier.grounding import GroundingVerifier, _explicit_decision_quote
from pipelines.exports.renderers import render_markdown, render_pdf
from providers.llm.config import LlmSettings


def _proposal(items: list[dict]) -> dict:
    return {"schemaVersion": "1.0.0", "executiveSummary": [], "discussionItems": items,
            "technicalTopics": [], "lateJoinerBriefing": [], "decisions": [], "actionItems": []}


def _item(number: int, *, source: str | None = None) -> dict:
    source_id = source or f"s{number}"
    text = f"Vấn đề {number} cần được giải quyết."
    return {"topicId": f"TOP-{number}", "title": f"Vấn đề {number}", "discussion": text,
            "outcome": None, "status": "OPEN",
            "evidence": [{"sourceId": source_id, "exactQuote": text}],
            "coveredSourceIds": [source_id], "outcomeSourceId": None}


def test_short_meeting_keeps_more_than_seven_issues_in_one_call() -> None:
    rows = [(f"s{i}", f"Vấn đề {i} cần được giải quyết.", i, i + 1, "SPEAKER_01")
            for i in range(1, 10)]

    class Provider:
        calls: list[tuple[str, list[str]]] = []

        def generate(self, prompt, *, schema_name, context):
            self.calls.append((prompt, list(context)))
            return _proposal([_item(i) for i in range(1, 10)])

    extractor = LlmExtractor(LlmSettings(provider="heuristic"), max_window_chars=10000)
    provider = Provider()
    extractor.provider = provider
    proposal = extractor.extract(rows, schema_version="1.0.0")
    assert len(provider.calls) == 1
    assert provider.calls[0][0] == EXTRACTION_PROMPT
    assert "[s1] <speaker:SPEAKER_01>" in provider.calls[0][1][0]
    assert len(proposal["discussionItems"]) == 9

    utterances = [{"sourceId": source, "text": text, "startTime": start, "endTime": end}
                  for source, text, start, end, _ in rows]
    verified, rejected = GroundingVerifier().verify(dict(proposal), utterances)
    assert rejected == []
    summary = build_meeting_output(
        meeting={"meetingId": "m1", "anchorDatetime": "2026-11-11T09:00:00+07:00",
                 "operationalMode": "HYBRID_AUDIT"},
        utterances=utterances, proposal=verified, rejected=rejected,
    )
    assert len(summary["executiveSummary8Groups"]["discussionItems"]) == 9
    assert "Vấn đề 1" in summary["executiveSummary8Groups"]["overview"]
    schema_path = Path(__file__).parents[3] / "packages/contracts/json/meeting-output.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    assert list(Draft202012Validator(schema).iter_errors(summary)) == []


def test_invalid_secondary_quote_does_not_publish_unsupported_decision() -> None:
    item = {"topicId": "TOP-1", "title": "Phương án đăng nhập",
            "discussion": "Nhóm bàn cách sửa và chốt phương án B.",
            "outcome": "Chọn phương án B", "status": "DECIDED", "outcomeSourceId": "missing",
            "evidence": [{"sourceId": "s1", "exactQuote": "Bàn cách sửa đăng nhập."},
                         {"sourceId": "missing", "exactQuote": "Chọn phương án B."}]}
    verified, rejected = GroundingVerifier().verify(
        _proposal([item]), [{"sourceId": "s1", "text": "Bàn cách sửa đăng nhập.",
                            "startTime": 1, "endTime": 2}],
    )
    result = verified["discussionItems"][0]
    assert result["status"] == "INFORMATIONAL"
    assert result["outcome"] is None
    assert result["discussion"] == "Bàn cách sửa đăng nhập."
    assert len(result["evidence"]) == 1
    assert result["evidence"][0]["verificationScore"] == 1
    assert any(row["itemId"].startswith("TOP-1:evidence") for row in rejected)


def test_similar_but_changed_quote_is_replaced_with_actual_source() -> None:
    item = _item(1)
    item["discussion"] = "Vấn đề cần được giải quyết theo quy trình mới."
    item["evidence"][0]["exactQuote"] = "Vấn đề 1 đã được giải quyết."
    verified, rejected = GroundingVerifier().verify(
        _proposal([item]),
        [{"sourceId": "s1", "text": "Vấn đề 1 cần được giải quyết.",
          "startTime": 1, "endTime": 2}],
    )
    assert verified["discussionItems"][0]["title"] == "Vấn đề 1"
    assert verified["discussionItems"][0]["discussion"] == item["discussion"]
    assert verified["discussionItems"][0]["evidence"][0]["exactQuote"] == "Vấn đề 1 cần được giải quyết."
    assert any(row["reason"] == "model quote replaced with exact source utterance" for row in rejected)


def test_repaired_decision_quote_cannot_confirm_outcome() -> None:
    item = _item(1)
    item.update({"status": "DECIDED", "outcome": "Đã giải quyết", "outcomeSourceId": "s1"})
    item["evidence"][0]["exactQuote"] = "Đã giải quyết."
    verified, _ = GroundingVerifier().verify(
        _proposal([item]),
        [{"sourceId": "s1", "text": "Vấn đề 1 cần được giải quyết.", "startTime": 1, "endTime": 2}],
    )
    assert verified["discussionItems"][0]["status"] == "OPEN"
    assert verified["discussionItems"][0]["outcome"] is None


def test_suggestion_is_not_a_final_decision() -> None:
    quote = "Em nghĩ chị có thể gộp hai đội lại làm một."
    item = _item(1)
    item.update({"status": "DECIDED", "outcome": "Gộp hai đội", "outcomeSourceId": "s1",
                 "evidence": [{"sourceId": "s1", "exactQuote": quote}]})
    proposal = _proposal([item])
    proposal["decisions"] = [{"decisionId": "d1", "status": "FINAL", "statement": "Gộp hai đội",
                               "sourceIds": ["s1"], "exactQuote": quote}]
    verified, rejected = GroundingVerifier().verify(
        proposal, [{"sourceId": "s1", "text": quote, "startTime": 1, "endTime": 2}],
    )
    assert verified["discussionItems"][0]["status"] == "OPEN"
    assert verified["decisions"] == []
    assert any(row["reason"] == "no explicit decision language in cited quote" for row in rejected)


def test_generic_talk_about_a_decision_is_not_an_agreement() -> None:
    assert not _explicit_decision_quote("Cần chuẩn bị rằng cái quyết định cuối cùng có rủi ro gì.")
    assert _explicit_decision_quote("Chúng ta thống nhất giữ nguyên API.")


def test_substantive_transcript_cannot_silently_publish_empty_discussion() -> None:
    class Provider:
        def generate(self, prompt, *, schema_name, context):
            return _proposal([]) if prompt == EXTRACTION_PROMPT else {"discussionItems": []}

    extractor = LlmExtractor(LlmSettings(provider="heuristic"))
    extractor.provider = Provider()
    with pytest.raises(ValueError, match="no discussion items"):
        extractor.extract([("s1", "Chốt phương án đăng nhập B.", 0, 1, None)], schema_version="1.0.0")


def test_long_meeting_preserves_windows_and_audits_missing_issue() -> None:
    rows = [(f"s{i}", f"Chốt vấn đề {i} cần được giải quyết." if i == 6 else f"Vấn đề {i} cần được giải quyết.", i, i + 1, None)
            for i in range(1, 7)]

    class Provider:
        prompts: list[str] = []

        def generate(self, prompt, *, schema_name, context):
            self.prompts.append(prompt)
            if prompt == EXTRACTION_PROMPT:
                ids = [line.split("]", 1)[0][1:] for line in context]
                return _proposal([_item(int(source[1:])) for source in ids if source not in {"s5", "s6"}])
            assert prompt == AUDIT_PROMPT
            return {"discussionItems": [_item(5), _item(6)]}

    extractor = LlmExtractor(LlmSettings(provider="heuristic"), max_window_chars=75)
    provider = Provider()
    extractor.provider = provider
    result = extractor.extract(rows, schema_version="1.0.0")
    assert provider.prompts.count(EXTRACTION_PROMPT) > 1
    assert AUDIT_PROMPT in provider.prompts
    assert {item["title"] for item in result["discussionItems"]} == {
        f"Vấn đề {i}" for i in range(1, 7)
    }


def test_window_combine_keeps_distinct_issues_even_with_same_title() -> None:
    first = _proposal([_item(1, source="s1")])
    duplicate = _item(1, source="s1")
    duplicate["evidence"].append({"sourceId": "s2", "exactQuote": "Làm rõ vấn đề 1."})
    separate = _item(1, source="s20")
    combined = _combine_window_proposals([first, _proposal([duplicate, separate])])
    issues = combined["discussionItems"]
    assert len(issues) == 2
    assert {ref["sourceId"] for ref in issues[0]["evidence"]} == {"s1", "s2"}
    assert issues[1]["evidence"][0]["sourceId"] == "s20"


def test_pdf_contains_late_issues_and_vietnamese_across_pages() -> None:
    summary = {"executiveSummary8Groups": {
        "overview": "Tóm tắt cuộc họp.", "discussionItems": [_item(i) for i in range(1, 36)],
        "technicalTopics": [], "finalDecisions": [], "tentativeDecisions": [],
        "unresolvedIssues": [], "actionItems": [], "lateJoinerBriefing": "",
    }}
    meeting = {"title": "Thảo luận các vấn đề"}
    markdown = render_markdown(meeting, summary).decode("utf-8")
    assert "Vấn đề 35" in markdown
    reader = PdfReader(BytesIO(render_pdf(meeting, summary)))
    assert len(reader.pages) > 1
    text = "\n".join(page.extract_text() for page in reader.pages)
    assert "Thảo luận các vấn đề" in text
    assert "Vấn đề 35" in text
