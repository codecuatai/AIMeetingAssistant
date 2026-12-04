"""Điều phối các giai đoạn xử lý cuộc họp; chạy và checkpoint từng giai đoạn pipeline."""

from __future__ import annotations

import hashlib
import json
import logging
import math
import time
from collections.abc import Callable
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from agents.extractor.contract import build_meeting_output
from agents.extractor.llm_agent import LlmExtractor
from agents.verifier.grounding import GroundingVerifier
from core.config import WorkerSettings, settings as default_settings
from infrastructure.events import ProgressPublisher, ProgressPublisherPort
from infrastructure.meeting_store import MeetingStore
from infrastructure.state import PipelineStateStore, build_state_store
from infrastructure.storage import ObjectStore, build_object_store
from pipelines.audio_preprocessing.vad import detect_voice_spans
from pipelines.audio_preprocessing.waveform_renderer import build_wav_peaks
from pipelines.media_ingestion.normalizer import FfmpegNormalizer
from pipelines.media_ingestion.validator import detect_media_format
from pipelines.rag.indexing.service import RagIndexer
from pipelines.speaker_diarization.alignment import split_transcript_at_speaker_turns
from pipelines.speaker_diarization.auto_merge import build_verification_audio, has_short_speaker_fragment, verified_short_speaker_merges
from pipelines.speaker_diarization.acoustic import verify_audio_speakers
from pipelines.speaker_diarization.identification import (
    DEFAULT_EMBEDDING_MODEL,
    DEFAULT_MATCH_MARGIN,
    DEFAULT_MATCH_THRESHOLD,
    VoiceprintCandidate,
    identify_audio_speakers,
    split_long_turns_by_voiceprints,
)
from pipelines.speaker_diarization.models import SpeakerTurn
from pipelines.speaker_diarization.numbering import normalize_one_based_speakers
from pipelines.speech_to_text.filters.filters import apply_filters
from providers.llm.config import LlmSettings
from providers.asr.factory import build_asr_provider
from providers.diarization.factory import build_diarization_provider
from providers.embeddings.factory import build_embedding_provider
from providers.translation.factory import build_translation_provider
from providers.asr.gemini_transcript import IncompleteTranscriptionError


class PipelineRunner:
    """Execute all worker stages with durable, idempotent checkpoints."""

    def __init__(
        self,
        *,
        settings: WorkerSettings = default_settings,
        store: ObjectStore | None = None,
        state: PipelineStateStore | None = None,
        meetings: MeetingStore | None = None,
        events: ProgressPublisherPort | None = None,
    ) -> None:
        """Lưu cấu hình và các phụ thuộc được tiêm vào đối tượng."""
        self.settings = settings
        self.objects = store or build_object_store(settings)
        self.state = state or build_state_store(settings)
        self.meetings = meetings or MeetingStore(settings.database_url)
        self.events = events or ProgressPublisher(settings.redis_url)
        self.asr = build_asr_provider(settings, self.objects)
        # Gemini trả transcript và speaker trong một request; hai stage dùng một adapter.
        self.diarizer = (self.asr if settings.asr_provider == settings.diarization_provider == "gemini"
                         else build_diarization_provider(settings, self.objects))
        self.translator = build_translation_provider(settings)
        self.embedder = build_embedding_provider(settings)
        self.extractor = LlmExtractor(LlmSettings.from_runtime(settings),
                                      max_window_chars=settings.discussion_max_window_chars,
                                      discussion_enabled=settings.discussion_summary_v2_enabled)
        self.verifier = GroundingVerifier(settings.quote_threshold)
        self.normalizer = FfmpegNormalizer(max_bytes=settings.media_max_bytes)

    def initialize(self) -> None:
        """Chuẩn bị kho checkpoint trước khi chạy các giai đoạn pipeline."""
        self.state.initialize()

    def run(self, meeting_id: str, revision: int = 1, *, export_format: str | None = None) -> dict[str, Any]:
        """Chạy các giai đoạn media, ASR, trích xuất và chỉ mục; đánh dấu cuộc họp sẵn sàng khi hoàn tất."""
        self.initialize()
        meeting = self.meetings.meeting(meeting_id)
        revision = int(revision or meeting["revision"] or 1)
        media = self.run_media(meeting_id, revision)
        speech = self.run_speech(meeting_id, revision, normalized=media["normalized"])
        # Luôn tạo biên bản và chỉ mục hỏi đáp sau khi có transcript.
        intelligence = self.run_intelligence(meeting_id, revision)
        rag = self.run_rag(meeting_id, revision)
        export = None
        if export_format:
            export = self.render_export(meeting_id, revision, export_format, meeting=meeting, summary=intelligence["summary"])
        self.meetings.update_status(meeting_id, "VERIFIED_READY", revision)
        return {
            "meetingId": meeting_id,
            "revision": revision,
            "status": "VERIFIED_READY",
            "transcriptCount": len(speech["aligned"]["segments"]),
            "ragChunks": rag["chunkCount"],
            "summary": intelligence["summary"],
            "rejectedItems": intelligence["rejectedItems"],
            "export": export,
        }

    def run_media(self, meeting_id: str, revision: int = 1) -> dict[str, Any]:
        """Tiếp nhận media, tiền xử lý audio và lưu kết quả từng giai đoạn."""
        self.initialize()
        original = self._original_asset(meeting_id)
        media = self._stage(meeting_id, revision, "MEDIA_INGESTION", lambda: self._ingest(original))
        preprocessing_stage = "AUDIO_PREPROCESSING"
        previous_preprocessing = self.state.get(meeting_id, revision, preprocessing_stage)
        if previous_preprocessing and previous_preprocessing.status == "COMPLETED" and "audioStages" not in previous_preprocessing.output:
            # Existing local databases may have a completed two-artifact version
            # of this stage. Run the expanded artifact-producing version once
            # without invalidating the old durable checkpoint.
            preprocessing_stage = "AUDIO_PREPROCESSING_ARTIFACTS"
        normalized = self._stage(
            meeting_id,
            revision,
            preprocessing_stage,
            lambda: self._preprocess(meeting_id, revision, original, media),
            status="UPLOADING",
        )
        return {"media": media, "normalized": normalized}

    def run_speech(self, meeting_id: str, revision: int = 1, *, normalized: dict[str, Any] | None = None) -> dict[str, Any]:
        """Tạo transcript và gán speaker cho các đoạn đã nhận dạng."""
        self.initialize()
        if normalized is None:
            normalized = self._normalized_output(meeting_id, revision)
        if normalized is None:
            self.run_media(meeting_id, revision)
            normalized = self._normalized_output(meeting_id, revision)
        if normalized is None:
            raise RuntimeError("audio preprocessing did not produce a normalized asset")
        transcript = self._stage(
            meeting_id,
            revision,
            "SPEECH_TO_TEXT",
            lambda: self._transcribe(meeting_id, normalized, revision),
            status="PROCESSING_SPEECH",
        )
        aligned = self._stage(
            meeting_id,
            revision,
            "SPEAKER_DIARIZATION",
            lambda: self._diarize(meeting_id, normalized, transcript, revision),
            status="ALIGNING_SPEAKERS",
        )
        return {"transcript": transcript, "aligned": aligned}

    def _normalized_output(self, meeting_id: str, revision: int) -> dict[str, Any] | None:
        """Đọc đầu ra audio chuẩn hóa từ checkpoint trước đó."""
        for stage in ("AUDIO_PREPROCESSING_ARTIFACTS", "AUDIO_PREPROCESSING"):
            state = self.state.get(meeting_id, revision, stage)
            if state and state.status == "COMPLETED":
                return state.output
        return None

    def rerun_diarization(self, meeting_id: str, revision: int, *, min_speakers: int | None, max_speakers: int | None) -> dict[str, Any]:
        """Recluster speakers from saved ASR words without invoking ASR or LLM again."""
        capabilities = self.settings.public_capabilities()["diarization"]
        if not capabilities["canRetry"]:
            raise RuntimeError("Provider không hỗ trợ chạy lại diarization")
        if not capabilities["supportsSpeakerBounds"] and (min_speakers is not None or max_speakers is not None):
            raise ValueError("Provider tự xác định số người, không hỗ trợ giới hạn speaker")
        if min_speakers is not None and max_speakers is not None and min_speakers > max_speakers:
            raise ValueError("invalid speaker range")
        self.initialize()
        normalized = self._normalized_output(meeting_id, revision)
        transcript = self.state.get(meeting_id, revision, "SPEECH_TO_TEXT")
        if normalized is None or transcript is None or transcript.status != "COMPLETED":
            raise RuntimeError("Normalized audio and a completed ASR checkpoint are required")
        stage = "SPEAKER_DIARIZATION_RETRY"
        self.state.start(meeting_id, revision, stage)
        self.meetings.update_status(meeting_id, "ALIGNING_SPEAKERS", revision)
        try:
            turns = self.diarizer.diarize(normalized["objectKey"], min_speakers=min_speakers, max_speakers=max_speakers)
            automatic = self._auto_merge_speakers(meeting_id, revision, normalized["objectKey"], turns)
            aligned = split_transcript_at_speaker_turns(transcript.output["segments"], turns)
            candidates, _ = self._load_org_voiceprints(meeting_id)
            aligned, voiceprint_split = self._split_by_org_voiceprints(
                normalized["objectKey"], aligned, candidates
            )
            aligned, speaker_verification = self._verify_acoustic(normalized["objectKey"], aligned)
            aligned = normalize_one_based_speakers(aligned)
            rows = self._correct_speakers(meeting_id, revision, aligned, automatic)
            speaker_identities, speaker_identification = self._identify_speakers(
                meeting_id, normalized["objectKey"], rows, candidates=candidates
            )
            output = {
                "segments": rows,
                "speakerCount": len({row["speakerLabel"] for row in rows if row["speakerLabel"] != "SPEAKER_UNKNOWN"}),
                "speakerRange": {"min": min_speakers, "max": max_speakers},
                "speakerVerification": speaker_verification,
                "voiceprintSplit": voiceprint_split,
                "speakerIdentification": speaker_identification,
                "_ai": self._ai_metadata("SPEAKER_DIARIZATION"),
            }
            self._persist_utterances(meeting_id, rows, speaker_identities)
            self.state.complete(meeting_id, revision, "SPEAKER_DIARIZATION", output)
            for downstream in ("INTELLIGENCE", "RAG_INDEXING"):
                self.state.invalidate(meeting_id, revision, downstream)
            self.state.complete(meeting_id, revision, stage, {"speakerCount": output["speakerCount"], "speakerRange": output["speakerRange"]})
            self.meetings.update_status(meeting_id, "TRANSCRIPT_READY", revision)
            self.events.publish(meeting_id, "pipeline.stage.completed", {"stage": "SPEAKER_DIARIZATION", "speakerCount": output["speakerCount"]})
            return {"meetingId": meeting_id, "revision": revision, "status": "TRANSCRIPT_READY", "speakerCount": output["speakerCount"]}
        except Exception as exc:
            self.state.fail(meeting_id, revision, stage, str(exc))
            self.meetings.update_status(meeting_id, "FAILED", revision)
            raise

    def run_intelligence(self, meeting_id: str, revision: int = 1) -> dict[str, Any]:
        """Trích xuất, xác minh và lưu biên bản có bằng chứng."""
        self.initialize()
        meeting = self.meetings.meeting(meeting_id)
        aligned_state = self.state.get(meeting_id, revision, "SPEAKER_DIARIZATION")
        if aligned_state is None or aligned_state.status != "COMPLETED":
            self.run_speech(meeting_id, revision)
            aligned_state = self.state.get(meeting_id, revision, "SPEAKER_DIARIZATION")
        return self._stage(
            meeting_id,
            revision,
            "INTELLIGENCE",
            lambda: self._extract_and_verify(meeting, aligned_state.output),
            status="EXTRACTING_LLM",
        )

    def run_rag(self, meeting_id: str, revision: int = 1) -> dict[str, Any]:
        """Tạo chỉ mục tra cứu từ transcript đã căn chỉnh."""
        self.initialize()
        aligned_state = self.state.get(meeting_id, revision, "SPEAKER_DIARIZATION")
        if aligned_state is None or aligned_state.status != "COMPLETED":
            self.run_speech(meeting_id, revision)
            aligned_state = self.state.get(meeting_id, revision, "SPEAKER_DIARIZATION")
        return self._stage(
            meeting_id,
            revision,
            "RAG_INDEXING",
            lambda: self._index_rag(meeting_id, aligned_state.output),
        )

    def render_export(
        self,
        meeting_id: str,
        revision: int,
        format_name: str,
        *,
        meeting: dict[str, Any] | None = None,
        summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Dựng và lưu bản xuất cuộc họp theo định dạng chỉ định."""
        from pipelines.exports.service import ExportService

        meeting = meeting or self.meetings.meeting(meeting_id)
        if summary is None:
            raise ValueError("summary is required to render an export")
        service = ExportService()
        payload, extension, content_type = service.render(meeting, summary, format_name)
        asset_id = str(uuid5(NAMESPACE_URL, f"{meeting_id}:{revision}:export:{format_name}"))
        object_key = f"meetings/{meeting_id}/exports/{asset_id}.{extension}"
        self.objects.put(object_key, payload, content_type=content_type)
        asset = {
            "assetId": asset_id,
            "kind": "EXPORT",
            "objectKey": object_key,
            "contentType": content_type,
            "byteSize": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
        }
        self.meetings.save_asset(meeting_id, asset)
        return asset

    def _ai_metadata(self, stage: str) -> dict[str, Any]:
        """Ghi nguồn xử lý vào checkpoint, không ghi key/endpoint hoặc đường dẫn model."""
        component = {"SPEECH_TO_TEXT": "asr", "SPEAKER_DIARIZATION": "diarization", "INTELLIGENCE": "llm"}.get(stage)
        if component is None:
            return {}
        if self.settings.ai_mode == "auto":
            provider = {"asr": self.asr, "diarization": self.diarizer,
                        "llm": self.extractor.provider}[component]
            if hasattr(provider, "metadata"):
                return provider.metadata(component)
        model = getattr(self.settings, f"{component}_model")
        # Model có thể là đường dẫn weights local; metadata chỉ ghi tên cuối đường dẫn.
        model = model.replace("\\", "/").rsplit("/", 1)[-1]
        metadata = {"mode": self.settings.ai_mode, "provider": getattr(self.settings, f"{component}_provider"), "model": model}
        if component == "llm" and getattr(self.extractor.provider, "models_used", None):
            metadata["model"] = self.extractor.provider.last_model
            metadata["modelsUsed"] = sorted(self.extractor.provider.models_used)
        return metadata

    def _stage(
        self,
        meeting_id: str,
        revision: int,
        stage: str,
        operation: Callable[[], dict[str, Any]],
        *,
        status: str | None = None,
    ) -> dict[str, Any]:
        """Chạy một giai đoạn có lưu checkpoint, kết quả và lỗi để hỗ trợ retry."""
        existing = self.state.get(meeting_id, revision, stage)
        if existing and existing.status == "COMPLETED":
            return existing.output
        if not self.state.start(meeting_id, revision, stage):
            existing = self.state.get(meeting_id, revision, stage)
            if existing and existing.status == "COMPLETED":
                return existing.output
        self.state.event(meeting_id, revision, "pipeline.stage.started", {"stage": stage})
        self.events.publish(meeting_id, "pipeline.stage.started", {"stage": stage})
        if status:
            self.meetings.update_status(meeting_id, status, revision)
        try:
            if self.settings.stage_delay_seconds:
                time.sleep(self.settings.stage_delay_seconds)
            output = operation()
            metadata = output.get("_ai") or self._ai_metadata(stage)
            if metadata:
                output["_ai"] = metadata
            self.state.complete(meeting_id, revision, stage, output)
            self.state.event(meeting_id, revision, "pipeline.stage.completed", {"stage": stage, **output})
            self.events.publish(meeting_id, "pipeline.stage.completed", {"stage": stage, **output})
            return output
        except Exception as exc:
            self.state.fail(meeting_id, revision, stage, str(exc))
            self.meetings.update_status(meeting_id, "FAILED", revision)
            self.state.event(meeting_id, revision, "pipeline.failed", {"stage": stage, "error": str(exc)})
            self.events.publish(meeting_id, "pipeline.failed", {"stage": stage, "error": str(exc)})
            raise

    def _original_asset(self, meeting_id: str) -> dict[str, Any]:
        """Lấy media gốc của cuộc họp làm đầu vào pipeline."""
        assets = self.meetings.assets(meeting_id, "ORIGINAL_MEDIA")
        if not assets:
            raise FileNotFoundError(f"meeting has no ORIGINAL_MEDIA asset: {meeting_id}")
        return assets[-1]

    def _ingest(self, asset: dict[str, Any]) -> dict[str, Any]:
        """Đọc media gốc và tạo đầu vào cho pipeline xử lý âm thanh."""
        payload = self.objects.get(asset["objectKey"])
        filename = str(asset["objectKey"]).rsplit("/", 1)[-1]
        detected = detect_media_format(
            payload,
            filename,
            max_bytes=self.settings.media_max_bytes,
            content_type=str(asset.get("contentType") or ""),
        )
        return {
            "objectKey": asset["objectKey"],
            "format": detected.detected_format,
            "mediaKind": detected.media_kind.value,
            "byteSize": detected.byte_size,
        }

    def _preprocess(self, meeting_id: str, revision: int, original: dict[str, Any], media: dict[str, Any]) -> dict[str, Any]:
        """Tạo các phiên bản audio trung gian và audio chuẩn hóa cho ASR."""
        payload = self.objects.get(original["objectKey"])
        filename = str(original["objectKey"]).rsplit("/", 1)[-1]
        original_sha256 = str(original.get("sha256") or hashlib.sha256(payload).hexdigest())
        audio_stages: list[dict[str, Any]] = [
            {
                "kind": "ORIGINAL_MEDIA",
                "label": "Đã nhận tệp",
                "description": "Tệp gốc được kiểm tra và lưu nguyên bản để đối chiếu.",
                "objectKey": original["objectKey"],
                "contentType": original.get("contentType", "application/octet-stream"),
                "byteSize": int(original.get("byteSize", len(payload))),
                "sha256": original_sha256,
            }
        ]

        current_payload = payload
        current_filename = filename
        # Keep ASR on the denoised signal. The VAD artifact is intentionally
        # still produced for inspection and diagnostics, but an aggressive gate
        # can remove quiet syllables and hurt transcription.
        asr_payload = current_payload
        asr_filename = current_filename
        stage_specs: list[tuple[str, str, str, str]] = []
        if media.get("mediaKind") == "VIDEO":
            stage_specs.append(
                (
                    "DECODED_AUDIO",
                    "decoded",
                    "Tách audio khỏi video",
                    "Tách phần audio khỏi video và đưa về PCM mono để xử lý ổn định.",
                )
            )
        stage_specs.extend(
            (
                (
                    "ECHO_REDUCED_AUDIO",
                    "echo-reduced",
                    "Giảm vọng & âm phòng",
                    "Lọc dải trầm/cao gây ù vọng và nén động học để giọng nói rõ hơn.",
                ),
                (
                    "NOISE_REDUCED_AUDIO",
                    "noise-reduced",
                    "Khử nhiễu nền",
                    "Giảm nhiễu nền liên tục bằng bộ lọc phổ của FFmpeg.",
                ),
                (
                    "VOICE_ACTIVITY_AUDIO",
                    "voice-gated",
                    "Lọc khoảng lặng & VAD",
                    "Giảm mức các khoảng không có tiếng nói nhưng vẫn giữ nguyên timeline audio.",
                ),
            )
        )
        for stage, slug, label, description in stage_specs:
            process_stage = getattr(self.normalizer, "process_stage", None)
            if callable(process_stage):
                current_payload, sha256 = process_stage(current_payload, current_filename, stage)
            else:
                # Lightweight test doubles can keep the pipeline contract without ffmpeg.
                sha256 = hashlib.sha256(current_payload).hexdigest()
            asset_id = str(uuid5(NAMESPACE_URL, f"{meeting_id}:{revision}:{stage.lower()}"))
            object_key = f"meetings/{meeting_id}/audio-stages/{asset_id}-{slug}.wav"
            self.objects.put(object_key, current_payload, content_type="audio/wav")
            asset = {
                "assetId": asset_id,
                "kind": stage,
                "objectKey": object_key,
                "contentType": "audio/wav",
                "byteSize": len(current_payload),
                "sha256": sha256,
            }
            self.meetings.save_asset(meeting_id, asset)
            audio_stages.append({**asset, "label": label, "description": description})
            current_filename = f"{slug}.wav"
            if stage == "NOISE_REDUCED_AUDIO":
                asr_payload = current_payload
                asr_filename = current_filename

        normalized_payload, sha256 = self.normalizer.normalize(asr_payload, asr_filename)
        asset_id = str(uuid5(NAMESPACE_URL, f"{meeting_id}:{revision}:normalized"))
        normalized_key = f"meetings/{meeting_id}/audio-stages/{asset_id}-normalized.wav"
        self.objects.put(normalized_key, normalized_payload, content_type="audio/wav")
        peaks_payload = build_wav_peaks(normalized_payload)
        peaks_id = str(uuid5(NAMESPACE_URL, f"{meeting_id}:{revision}:peaks"))
        peaks_key = f"meetings/{meeting_id}/peaks/{peaks_id}.json"
        self.objects.put(peaks_key, peaks_payload, content_type="application/json")
        for sidecar_key in (
            f"{original['objectKey']}.transcript.json",
            str(original["objectKey"]).rsplit(".", 1)[0] + ".transcript.json",
        ):
            if self.objects.exists(sidecar_key):
                self.objects.put(f"{normalized_key}.transcript.json", self.objects.get(sidecar_key), content_type="application/json")
                break
        normalized_asset = {"assetId": asset_id, "kind": "NORMALIZED_AUDIO", "objectKey": normalized_key, "contentType": "audio/wav", "byteSize": len(normalized_payload), "sha256": sha256}
        self.meetings.save_asset(meeting_id, normalized_asset)
        self.meetings.save_asset(meeting_id, {"assetId": peaks_id, "kind": "PEAKS", "objectKey": peaks_key, "contentType": "application/json", "byteSize": len(peaks_payload), "sha256": hashlib.sha256(peaks_payload).hexdigest()})
        audio_stages.append({
            **normalized_asset,
            "label": "Chuẩn hóa audio cuối",
            "description": "Chuẩn hóa thành mono 16 kHz PCM để chuyển giọng nói thành văn bản.",
        })
        return {
            "objectKey": normalized_key,
            "peaksKey": peaks_key,
            "byteSize": len(normalized_payload),
            "voiceSpans": len(detect_voice_spans(normalized_payload)),
            "audioStages": audio_stages,
            "asrSourceKind": "NOISE_REDUCED_AUDIO",
        }

    def _transcribe(self, meeting_id: str, normalized: dict[str, Any], revision: int = 1) -> dict[str, Any]:
        """Nhận dạng audio thành các đoạn văn bản có mốc thời gian và lưu vào cuộc họp."""
        meeting_reader = getattr(self.meetings, "meeting", None)
        meeting = meeting_reader(meeting_id) if callable(meeting_reader) else {}
        realtime_preview = self.state.get(meeting_id, revision, "ASR_PREVIEW")
        if (
            meeting.get("operationalMode") == "REALTIME_STREAMING"
            and realtime_preview is not None
            and realtime_preview.status == "COMPLETED"
            and realtime_preview.output.get("source") == "recording"
            and realtime_preview.output.get("protocolVersion") == 2
            and realtime_preview.output.get("isFinal") is True
            and realtime_preview.output.get("coverageComplete") is True
            and all(segment.get("isFinal") is True for segment in realtime_preview.output.get("segments", []))
        ):
            # Reuse only a durably finalized v2 stream. An old chunk preview or
            # a failed/pending tail is not proof that the full recording was heard.
            preview_segments = list(realtime_preview.output.get("segments", []))
            preview_text = str(realtime_preview.output.get("text", "")).strip()
            if preview_segments or preview_text or realtime_preview.output.get("sampleCount", 0) > 0:
                rows = [
                    {
                        "sourceId": str(segment.get("sourceId") or f"realtime-{index}"),
                        "startTime": float(segment.get("startTime", 0.0)),
                        "endTime": max(
                            float(segment.get("startTime", 0.0)),
                            float(segment.get("endTime", segment.get("startTime", 0.0))),
                        ),
                        "text": str(segment.get("text", "")).strip(),
                        "speakerLabel": str(segment.get("speakerLabel") or "SPEAKER_UNKNOWN"),
                        "confidence": segment.get("confidence"),
                        "isRetracted": bool(segment.get("isRetracted", False)),
                        "words": list(segment.get("words", [])),
                    }
                    for index, segment in enumerate(preview_segments, start=1)
                    if str(segment.get("text", "")).strip()
                ]
                if not rows and preview_text:
                    end_seconds = float(realtime_preview.output.get("endSeconds", 0.0) or 0.0)
                    rows = [{
                        "sourceId": "realtime-1",
                        "startTime": 0.0,
                        "endTime": max(0.0, end_seconds),
                        "text": preview_text,
                        "speakerLabel": "SPEAKER_UNKNOWN",
                        "confidence": None,
                        "isRetracted": False,
                        "words": [],
                    }]
                self.meetings.replace_utterances(meeting_id, rows)
                return {
                    "segments": rows,
                    "count": len(rows),
                    "source": "realtime_preview",
                    "liveDiarized": bool(realtime_preview.output.get("liveSpeakerDiarized")),
                    "speakerChangeDetected": bool(realtime_preview.output.get("speakerChangeDetected")),
                    "_ai": {
                        "provider": str(realtime_preview.output.get("asrProvider", "gemini_live")),
                        "model": str(realtime_preview.output.get("asrModel", "gemini-3.5-transcribe-live")),
                        "mode": "streaming_api",
                    },
                }

        self.state.invalidate(meeting_id, revision, "ASR_PREVIEW")
        self.state.start(meeting_id, revision, "ASR_PREVIEW")
        last_emit = 0.0
        last_text = ""

        def preview(text, *, final=False):
            nonlocal last_emit, last_text
            now = time.monotonic()
            if text and last_text and not final and now - last_emit < 0.5:
                return
            last_emit = now
            last_text = text
            snapshot = {"text": text, "isFinal": final, "revision": revision, "source": "batch"}
            self.state.complete(meeting_id, revision, "ASR_PREVIEW", snapshot)
            self.events.publish(meeting_id, "transcript.preview", snapshot)

        preview("")
        try:
            if hasattr(self.asr, "transcribe_with_progress"):
                raw = self.asr.transcribe_with_progress(normalized["objectKey"], [], on_progress=preview)
            else:
                raw = self.asr.transcribe(normalized["objectKey"], [])
        except Exception:
            # A failed chunk must not erase validated chunks or become a final
            # preview. The stage fails normally and downstream work does not run.
            partial = getattr(self.asr, "partial_segments", [])
            if partial:
                self.meetings.replace_utterances(meeting_id, [
                    {"sourceId": f"s{i}", "startTime": row["start"], "endTime": row["end"],
                     "text": row["text"], "speakerLabel": "SPEAKER_UNKNOWN"}
                    for i, row in enumerate(partial, 1)
                ])
            preview(last_text, final=False)
            raise
        if any(not math.isfinite(row.start_time) or not math.isfinite(row.end_time)
               or row.start_time < 0 or row.end_time <= row.start_time for row in raw):
            raise IncompleteTranscriptionError("ASR có timestamp không hợp lệ; bản ghi chưa đầy đủ")
        filter_audit = []
        segments = apply_filters(raw, audit=filter_audit)
        preview(" ".join(row.text for row in segments), final=True)
        rows = [
            {
                "sourceId": segment.source_id,
                "startTime": segment.start_time,
                "endTime": segment.end_time,
                "text": segment.text,
                "confidence": segment.confidence,
                "isRetracted": segment.is_retracted,
                "words": [
                    {"startTime": word.start_time, "endTime": word.end_time, "text": word.text}
                    for word in segment.words
                ],
            }
            for segment in segments
        ]
        self.meetings.replace_utterances(meeting_id, rows)
        return {"segments": rows, "count": len(rows), "filterAudit": filter_audit,
                "quality": getattr(self.asr, "quality", {})}

    def _auto_merge_speakers(self, meeting_id: str, revision: int, key: str, turns: list[SpeakerTurn]) -> dict[str, str]:
        """Đối chiếu acoustic cục bộ khi API tạo nhãn tách lẻ, không cần bấm gộp."""
        local = self.settings.local_fallback
        if (not self.settings.auto_merge_speakers or self.settings.ai_mode != "auto"
                or local is None or local.diarization_provider != "nemotron"
                or not has_short_speaker_fragment(turns)):
            return {}
        if hasattr(self.diarizer, "metadata") and self.diarizer.metadata("diarization").get("executionMode") == "local":
            return {}  # Nemotron đã phân biệt giọng ở bước chính, tránh đối chiếu với chính nó.
        audit = {"method": "independent_local_diarization", "referenceProvider": "nemotron", "aliases": {}, "evidence": []}
        self.state.start(meeting_id, revision, "SPEAKER_AUTO_MERGE")
        try:
            from providers.diarization.nemotron import NemotronDiarizationProvider
            from infrastructure.storage import MemoryObjectStore

            audio, manifest = build_verification_audio(self.objects.get(key), turns)
            fingerprint = hashlib.sha256(audio).hexdigest()
            cache_key = f"{key}.speaker-verify-v1-{fingerprint}.json"
            if self.objects.exists(cache_key):
                reference = [SpeakerTurn(**row) for row in json.loads(self.objects.get(cache_key))]
            else:
                temporary = MemoryObjectStore()
                temporary.put("speaker-verification.wav", audio, content_type="audio/wav")
                provider = NemotronDiarizationProvider(store=temporary, base_url=local.diarization_base_url,
                                                      api_key=local.diarization_api_key, timeout=120)
                reference = provider.diarize("speaker-verification.wav")
                self.objects.put(cache_key, json.dumps([
                    {"speaker_label": turn.speaker_label, "start_time": turn.start_time, "end_time": turn.end_time}
                    for turn in reference
                ]).encode(), content_type="application/json")
            audit.update(verified_short_speaker_merges(manifest, reference))
            audit["status"] = "applied" if audit["aliases"] else "no_confident_match"
        except Exception:
            # Bước kiểm chứng là tùy chọn; giữ kết quả gốc khi chưa có đủ bằng chứng.
            logging.getLogger(__name__).warning("Automatic speaker verification unavailable; retaining original labels")
            audit["status"] = "unavailable"
        self.state.complete(meeting_id, revision, "SPEAKER_AUTO_MERGE", audit)
        return audit["aliases"]

    def _correct_speakers(self, meeting_id: str, revision: int, rows: list[dict[str, Any]], automatic: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Giữ gộp thủ công trong cùng revision, không suy đoán giọng từ câu ngắn."""
        saved = self.state.get(meeting_id, revision, "SPEAKER_CORRECTIONS")
        aliases = saved.output.get("aliases", {}) if saved and saved.status == "COMPLETED" else {}
        utterances = saved.output.get("utterances", {}) if saved and saved.status == "COMPLETED" else {}
        automatic = automatic or {}
        corrected = []
        for row in rows:
            original = row.get("speakerLabel")
            label = aliases.get(original, aliases.get(automatic.get(original), automatic.get(original, original)))
            override = utterances.get(row.get("sourceId"))
            if isinstance(override, str):  # Checkpoints written before utterance fingerprints existed.
                label = override
            elif isinstance(override, dict) and (override.get("text") == row.get("text")
                    and abs(float(override.get("startTime", -999)) - float(row.get("startTime", 0))) <= 0.5
                    and abs(float(override.get("endTime", -999)) - float(row.get("endTime", 0))) <= 0.5):
                label = override.get("speakerLabel", label)
            corrected.append({**row, "speakerLabel": label})
        return corrected

    def _verify_acoustic(self, key: str, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        settings = getattr(self, "settings", None)
        if not settings or not settings.acoustic_verify_speakers or settings.diarization_provider != "gemini":
            return rows, {"status": "skipped", "reason": "disabled_or_non_gemini"}
        try:
            return verify_audio_speakers(rows, self.objects.get(key), model_dir=settings.acoustic_model_dir)
        except Exception:
            logging.getLogger(__name__).warning("Acoustic speaker verification unavailable; retaining primary labels", exc_info=True)
            return rows, {"status": "unavailable"}

    def _load_org_voiceprints(self, meeting_id: str) -> tuple[list[VoiceprintCandidate], str | None]:
        """Tải danh sách voiceprint nhân viên ACTIVE trong đúng doanh nghiệp của cuộc họp."""
        voice_profiles_loader = getattr(self.meetings, "voice_profiles", None)
        if voice_profiles_loader is None:
            return [], "store_unsupported"
        try:
            meeting = self.meetings.meeting(meeting_id)
            org_id = meeting.get("organizationId")
            if not org_id:
                return [], "missing_organization"
            raw_profiles = voice_profiles_loader(org_id, embedding_model=DEFAULT_EMBEDDING_MODEL)
            candidates = [
                VoiceprintCandidate(
                    user_id=str(item["userId"]) if item.get("userId") else None,
                    profile_id=str(item["profileId"]) if item.get("profileId") else None,
                    display_name=str(item["displayName"]),
                    department_id=item.get("departmentId"),
                    embedding=list(item["embedding"]),
                )
                for item in raw_profiles
            ]
            if not candidates:
                return [], "no_enrolled_profiles"
            return candidates, None
        except Exception:
            logging.getLogger(__name__).warning("Unable to load org voiceprints", exc_info=True)
            return [], "unavailable"

    def _split_by_org_voiceprints(
        self,
        normalized_key: str,
        rows: list[dict[str, Any]],
        candidates: list[VoiceprintCandidate],
        *,
        force: bool = False,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """Tách các đoạn thoại dài khi diarization chỉ thấy <= 1 speaker dù có >= 2 voiceprint trong doanh nghiệp."""
        if len(candidates) < 2:
            return rows, {"status": "skipped", "reason": "fewer_than_two_enrolled_profiles"}
        distinct_speakers = {
            str(row.get("speakerLabel"))
            for row in rows
            if str(row.get("speakerLabel") or "SPEAKER_UNKNOWN") != "SPEAKER_UNKNOWN"
        }
        has_splittable = any(
            float(row.get("endTime", 0.0)) - float(row.get("startTime", 0.0)) >= 6.0
            for row in rows
        )
        if not force and (len(distinct_speakers) >= 2 or not has_splittable):
            return rows, {"status": "skipped", "reason": "already_multi_speaker_or_short"}
        try:
            settings = getattr(self, "settings", None)
            return split_long_turns_by_voiceprints(
                rows,
                self.objects.get(normalized_key),
                candidates,
                embed_url=getattr(settings, "speaker_embed_url", "") if settings else "",
                model_dir=getattr(settings, "acoustic_model_dir", "") if settings else "",
                threshold=getattr(settings, "voiceprint_match_threshold", DEFAULT_MATCH_THRESHOLD)
                if settings
                else DEFAULT_MATCH_THRESHOLD,
                margin=getattr(settings, "voiceprint_match_margin", DEFAULT_MATCH_MARGIN)
                if settings
                else DEFAULT_MATCH_MARGIN,
            )
        except Exception:
            logging.getLogger(__name__).warning("Voiceprint turn splitting unavailable", exc_info=True)
            return rows, {"status": "unavailable"}

    def _identify_speakers(
        self,
        meeting_id: str,
        normalized_key: str,
        rows: list[dict[str, Any]],
        *,
        candidates: list[VoiceprintCandidate] | None = None,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
        """Đối chiếu nhãn speaker với danh sách voiceprint nhân viên cùng doanh nghiệp."""
        if candidates is None:
            candidates, skip_reason = self._load_org_voiceprints(meeting_id)
            if skip_reason is not None:
                return {}, {"status": "skipped" if skip_reason != "unavailable" else "unavailable", "reason": skip_reason}
        elif not candidates:
            return {}, {"status": "skipped", "reason": "no_enrolled_profiles"}
        try:
            settings = getattr(self, "settings", None)
            matches, audit = identify_audio_speakers(
                rows,
                self.objects.get(normalized_key),
                candidates,
                embed_url=getattr(settings, "speaker_embed_url", "") if settings else "",
                model_dir=getattr(settings, "acoustic_model_dir", "") if settings else "",
                threshold=getattr(settings, "voiceprint_match_threshold", DEFAULT_MATCH_THRESHOLD)
                if settings
                else DEFAULT_MATCH_THRESHOLD,
                margin=getattr(settings, "voiceprint_match_margin", DEFAULT_MATCH_MARGIN)
                if settings
                else DEFAULT_MATCH_MARGIN,
            )
            serialized = {
                label: {
                    "userId": match.user_id,
                    "displayName": match.display_name,
                    "identitySource": match.identity_source,
                    "matchScore": match.match_score,
                }
                for label, match in matches.items()
                if match.user_id is not None or match.display_name is not None
            }
            return serialized, audit
        except Exception:
            logging.getLogger(__name__).warning("Voiceprint speaker identification unavailable", exc_info=True)
            return {}, {"status": "unavailable"}

    def _persist_utterances(
        self,
        meeting_id: str,
        rows: list[dict[str, Any]],
        speaker_identities: dict[str, dict[str, Any]],
    ) -> None:
        """Ghi utterances cùng ánh xạ danh tính người nói, tương thích stub test cũ."""
        if speaker_identities:
            try:
                self.meetings.replace_utterances(meeting_id, rows, speaker_identities=speaker_identities)
                return
            except TypeError:
                pass
        self.meetings.replace_utterances(meeting_id, rows)

    def _uses_gemini_batch_diarizer(self) -> bool:
        """Trả về True khi diarizer chính thực chất là Gemini batch ASR+diarization."""
        if not hasattr(self, "settings"):
            return False
        from providers.asr.gemini import GeminiSpeechProvider

        diarizer = getattr(self, "diarizer", None)
        if isinstance(diarizer, GeminiSpeechProvider):
            return True
        return isinstance(getattr(diarizer, "primary", None), GeminiSpeechProvider)

    def _realtime_diarize(self, object_key: str) -> tuple[list[SpeakerTurn], dict[str, Any]]:
        """Tách người nói cục bộ cho bản ghi live, tránh upload lại toàn bộ audio lên Gemini batch."""
        import os
        from pathlib import Path
        from providers.diarization.energy import EnergyDiarizationProvider

        local = getattr(self.settings, "local_fallback", None)
        model_dir = (
            (local.diarization_model_dir if local else "")
            or getattr(self.settings, "diarization_model_dir", "")
            or os.getenv("DIARIZATION_LOCAL_MODEL_DIR", "")
            or os.getenv("DIARIZATION_MODEL_DIR", "")
        )
        local_model = (local.diarization_model if local else "") or os.getenv("DIARIZATION_LOCAL_MODEL", "")
        model = (
            local_model
            if "pyannote" in (local_model or "")
            else "pyannote/speaker-diarization-community-1"
        )
        token = (
            (local.hf_token if local else "")
            or getattr(self.settings, "hf_token", "")
            or os.getenv("DIARIZATION_LOCAL_HF_TOKEN", "")
            or os.getenv("HF_TOKEN", "")
        )
        if model_dir:
            snapshots = Path(model_dir).expanduser().resolve() / f"models--{model.replace('/', '--')}" / "snapshots"
            if snapshots.is_dir() and any(snapshots.iterdir()):
                try:
                    from providers.diarization.pyannote import PyannoteDiarizationProvider

                    provider = PyannoteDiarizationProvider(
                        store=self.objects,
                        model=model,
                        device=(local.diarization_device if local else os.getenv("DIARIZATION_LOCAL_DEVICE", self.settings.diarization_device)),
                        num_speakers=(local.diarization_num_speakers if local else self.settings.diarization_num_speakers),
                        min_speakers=(local.diarization_min_speakers if local else self.settings.diarization_min_speakers),
                        max_speakers=(local.diarization_max_speakers if local else self.settings.diarization_max_speakers),
                        model_dir=model_dir,
                        token=token,
                    )
                    return provider.diarize(object_key), {
                        "mode": self.settings.ai_mode,
                        "provider": "pyannote",
                        "model": model.replace("\\", "/").rsplit("/", 1)[-1],
                        "executionMode": "local",
                    }
                except Exception:
                    logging.getLogger(__name__).warning(
                        "Local pyannote realtime diarizer failed; falling back to energy", exc_info=True
                    )
        return EnergyDiarizationProvider(self.objects).diarize(object_key), {
            "mode": self.settings.ai_mode,
            "provider": "energy",
            "model": "energy",
            "executionMode": "local",
        }

    def _has_usable_live_speakers(self, transcript: dict[str, Any]) -> bool:
        if transcript.get("source") != "realtime_preview":
            return False
        if transcript.get("speakerChangeDetected"):
            return False
        segments = [row for row in transcript.get("segments", ()) if not row.get("isRetracted")]
        if not segments:
            return False
        known = [
            row for row in segments
            if str(row.get("speakerLabel") or "SPEAKER_UNKNOWN") != "SPEAKER_UNKNOWN"
        ]
        if not known:
            return False
        if len(known) / len(segments) < 0.75:
            return False
        distinct_speakers = {str(row.get("speakerLabel")) for row in known}
        has_long_segment = any(
            float(row.get("endTime", 0.0)) - float(row.get("startTime", 0.0)) > 12.0
            for row in segments
        )
        if len(distinct_speakers) < 2 and has_long_segment:
            return False
        return True

    def _diarize(self, meeting_id: str, normalized: dict[str, Any], transcript: dict[str, Any], revision: int = 1) -> dict[str, Any]:
        """Gắn nhãn người nói cho đoạn ASR bằng thời gian chồng lấp hoặc dùng nhãn live đã chốt."""
        ai_meta: dict[str, Any] | None = None
        if self._has_usable_live_speakers(transcript):
            aligned = [
                {
                    **{k: v for k, v in row.items() if k != "words"},
                    "asrSourceId": row["sourceId"],
                    "speakerLabel": str(row.get("speakerLabel") or "SPEAKER_UNKNOWN"),
                }
                for row in transcript["segments"]
            ]
            automatic: dict[str, str] = {}
            mode = getattr(getattr(self, "settings", None), "ai_mode", "auto")
            ai_meta = {
                "mode": mode,
                "provider": "wespeaker_live",
                "model": "wespeaker-voxceleb-resnet34-LM",
                "executionMode": "local",
            }
        else:
            if transcript.get("source") == "realtime_preview" and self._uses_gemini_batch_diarizer():
                turns, ai_meta = self._realtime_diarize(normalized["objectKey"])
            else:
                turns = self.diarizer.diarize(normalized["objectKey"])
            automatic = self._auto_merge_speakers(meeting_id, revision, normalized["objectKey"], turns)
            aligned = split_transcript_at_speaker_turns(transcript["segments"], turns)
        candidates, _ = self._load_org_voiceprints(meeting_id)
        aligned, voiceprint_split = self._split_by_org_voiceprints(
            normalized["objectKey"],
            aligned,
            candidates,
            force=bool(transcript.get("speakerChangeDetected")),
        )
        aligned, speaker_verification = self._verify_acoustic(normalized["objectKey"], aligned)
        aligned = normalize_one_based_speakers(aligned)
        rows = self._correct_speakers(meeting_id, revision, aligned, automatic)
        speaker_identities, speaker_identification = self._identify_speakers(
            meeting_id, normalized["objectKey"], rows, candidates=candidates
        )
        if speaker_identities:
            rows = [
                {
                    **row,
                    **(
                        {"displayName": speaker_identities[str(row.get("speakerLabel") or "")]["displayName"]}
                        if str(row.get("speakerLabel") or "") in speaker_identities
                        and speaker_identities[str(row.get("speakerLabel") or "")].get("displayName")
                        else {}
                    ),
                }
                for row in rows
            ]
        self._persist_utterances(meeting_id, rows, speaker_identities)
        output: dict[str, Any] = {
            "segments": rows,
            "speakerCount": len({row["speakerLabel"] for row in rows if row["speakerLabel"] != "SPEAKER_UNKNOWN"}),
            "speakerVerification": speaker_verification,
            "voiceprintSplit": voiceprint_split,
            "speakerIdentification": speaker_identification,
        }
        if ai_meta is not None:
            output["_ai"] = ai_meta
        return output

    def _extract_and_verify(self, meeting: dict[str, Any], aligned: dict[str, Any]) -> dict[str, Any]:
        """Trích xuất nội dung và kiểm tra nguồn dẫn trước khi lưu biên bản."""
        rows = aligned["segments"]
        transcript = [
            (
                row["sourceId"],
                row["text"],
                row["startTime"],
                row["endTime"],
                row.get("displayName") or row.get("speakerLabel"),
            )
            for row in rows
        ]
        try:
            proposal = dict(self.extractor.extract(transcript, schema_version="1.0.0"))
        except ValueError as exc:
            if "no discussion items" in str(exc).lower() and rows:
                first_row = rows[0]
                first_source = str(first_row.get("sourceId") or "s1")
                first_quote = str(first_row.get("text") or "")[:120].strip()
                proposal = {
                    "schemaVersion": "1.0.0",
                    "executiveSummary": [],
                    "discussionItems": [{
                        "topicId": "TOP-1",
                        "title": "Nội dung trao đổi trong cuộc họp",
                        "discussion": "Cuộc họp đã diễn ra và ghi nhận các nội dung phát biểu.",
                        "outcome": None,
                        "status": "INFORMATIONAL",
                        "evidence": [{"sourceId": first_source, "exactQuote": first_quote}],
                        "coveredSourceIds": [first_source],
                        "outcomeSourceId": None,
                    }],
                    "technicalTopics": [],
                    "lateJoinerBriefing": [],
                    "decisions": [],
                    "actionItems": [],
                }
            else:
                raise
        verified, rejected = self.verifier.verify(proposal, rows)
        summary = build_meeting_output(meeting=meeting, utterances=rows, proposal=verified, rejected=rejected)
        project_id = meeting.get("projectId")
        context_loader = getattr(self.meetings, "recent_project_context", None)
        if project_id and callable(context_loader):
            try:
                carry_over = context_loader(project_id, exclude_meeting_id=meeting["meetingId"], limit_meetings=2)
                if carry_over and (carry_over.get("openActionItems") or carry_over.get("unresolvedIssues")):
                    summary["projectCarryOver"] = carry_over
            except Exception:
                logging.getLogger(__name__).warning("Unable to attach project carry-over context", exc_info=True)
        self.meetings.save_summary(meeting["meetingId"], summary, rejected)
        return {"summary": summary, "rejectedItems": rejected}

    def _index_rag(self, meeting_id: str, aligned: dict[str, Any]) -> dict[str, Any]:
        """Lập chỉ mục các đoạn transcript đã căn chỉnh để phục vụ hỏi đáp."""
        segments = aligned.get("segments", [])
        rows = [(row["sourceId"], row["text"]) for row in segments]
        chunks, embeddings = RagIndexer(self.embedder).build(meeting_id, rows)
        seg_times = {
            s["sourceId"]: (
                float(s.get("startTime", 0.0)),
                float(s.get("endTime", 0.0)),
                s.get("displayName") or s.get("speakerLabel"),
            )
            for s in segments
        }
        serialized = []
        for chunk in chunks:
            chunk_sids = list(chunk.source_ids)
            first_sid = chunk_sids[0] if chunk_sids else ""
            last_sid = chunk_sids[-1] if chunk_sids else ""
            st = seg_times.get(first_sid, (0.0, 0.0, None))[0]
            et = seg_times.get(last_sid, (0.0, 0.0, None))[1]
            spk = seg_times.get(first_sid, (0.0, 0.0, None))[2]
            serialized.append({
                "chunkId": chunk.chunk_id,
                "sourceIds": chunk_sids,
                "text": chunk.text,
                "speakerName": spk,
                "startTime": st,
                "endTime": et,
            })
        self.meetings.save_chunks(meeting_id, serialized, embeddings)
        return {"chunkCount": len(chunks), "embeddingDimension": self.settings.embedding_dimension}
