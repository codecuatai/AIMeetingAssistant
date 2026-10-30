"""Trích xuất thông tin cuộc họp từ bản chép lời: mô hình ngôn ngữ agent."""

from collections.abc import Mapping

from pipelines.intelligence.aliasing import serialize_transcript_for_llm
from providers.llm.factory import build_llm_provider
from providers.llm.config import LlmSettings


EXTRACTION_PROMPT = """Analyze this meeting transcript and return one JSON object with exactly these top-level keys:
schemaVersion, executiveSummary, technicalTopics, lateJoinerBriefing, decisions, actionItems.
Write all user-facing text in the transcript's language. Do not write an ungrounded overview string.
executiveSummary, technicalTopics, lateJoinerBriefing, decisions, and actionItems must be arrays, even when empty.
Create 5 to 7 concise executive summary points when the transcript contains enough distinct facts;
return fewer points when evidence is limited instead of padding or guessing. Cover meeting purpose,
key outcomes, confirmed decisions, important work/owners, unresolved risks, and next steps when discussed.
Each point must summarize only what its cited utterances support and must include: pointId (string),
category (PURPOSE, OUTCOME, DECISION, ACTION, RISK, or NEXT_STEP), text (string),
sourceIds (array of source ID strings), and exactQuote (verbatim text from the cited utterance(s)).
technicalTopics must contain only topics explicitly discussed, not generic keywords or guesses.
lateJoinerBriefing must be an array of the same evidence-bearing point objects (use pointId,
category, text, sourceIds, exactQuote); return an empty array if there is no useful briefing.
Only include future commitments or explicit assignments as action items; completed work is not a new task.
Only include decisions that were explicitly agreed or chosen. Do not invent facts.

Each decision must have: decisionId (string), status (FINAL, TENTATIVE, or UNRESOLVED),
statement (string), sourceIds (array of source ID strings), and exactQuote (verbatim
utterance text without the [sourceId] prefix).
Each action item must have: taskId (string), taskDescription (string), assignee
(person name or null), priority (LOW, MEDIUM, or HIGH), category (GENERAL),
sourceIds (array of source ID strings), and exactQuote (verbatim utterance text
without the [sourceId] prefix).

Example shape:
{"schemaVersion":"1.0.0","executiveSummary":[{"pointId":"SUM-1","category":"OUTCOME","text":"...","sourceIds":["s1"],"exactQuote":"..."}],"technicalTopics":[],"lateJoinerBriefing":[],
"decisions":[{"decisionId":"DEC-1","status":"FINAL","statement":"...","sourceIds":["s3"],"exactQuote":"..."}],
"actionItems":[{"taskId":"ACT-1","taskDescription":"...","assignee":"Lan","priority":"MEDIUM","category":"GENERAL","sourceIds":["s2"],"exactQuote":"..."}]}"""


class LlmExtractor:
    """Định nghĩa mô hình ngôn ngữ extractor cho thành phần này."""
    def __init__(self, settings: LlmSettings | None = None) -> None:
        if settings is None:
            from core.config import settings as runtime_settings

            settings = LlmSettings.from_runtime(runtime_settings)
        self.settings = settings
        self.provider = build_llm_provider(self.settings)

    def extract(self, transcript: list[tuple[str, str, float, float]], *, schema_version: str) -> Mapping[str, object]:
        """Tạo kết quả extract từ dữ liệu đầu vào của mô hình ngôn ngữ extractor."""
        serialized = serialize_transcript_for_llm(transcript)
        return self.provider.generate(
            EXTRACTION_PROMPT,
            schema_name=f"meeting-output/{schema_version}",
            context=serialized.splitlines(),
        )

