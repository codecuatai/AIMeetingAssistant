"""Trích xuất thông tin cuộc họp từ bản chép lời: mô hình ngôn ngữ agent."""

from collections.abc import Mapping

from pipelines.intelligence.aliasing import serialize_transcript_for_llm
from providers.llm.factory import build_llm_provider
from providers.llm.config import LlmSettings


EXTRACTION_PROMPT = """Analyze this Daily Scrum transcript and return one JSON object with exactly these top-level keys:
schemaVersion, overview, technicalTopics, lateJoinerBriefing, decisions, actionItems.
Write the overview, briefing, statements, and task descriptions in the transcript's language.
technicalTopics, decisions, and actionItems must be arrays, even when empty.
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
{"schemaVersion":"1.0.0","overview":"...","technicalTopics":[],"lateJoinerBriefing":"...",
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

