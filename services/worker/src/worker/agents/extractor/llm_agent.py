from collections.abc import Mapping

from worker.pipelines.intelligence.aliasing import serialize_transcript_for_llm
from worker.providers.llm.factory import build_llm_provider


class LlmExtractor:
    def extract(self, transcript: list[tuple[str, str, float, float]], *, schema_version: str) -> Mapping[str, object]:
        serialized = serialize_transcript_for_llm(transcript)
        return build_llm_provider().generate(
            "Extract final decisions and action items from the transcript.",
            schema_name=f"meeting-output/{schema_version}",
            context=serialized.splitlines(),
        )

