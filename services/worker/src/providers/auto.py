"""Ưu tiên API, chỉ khởi tạo provider local khi API báo hết hạn mức."""

import hashlib
import json
import logging

from ai_runtime import is_quota_error

logger = logging.getLogger(__name__)


class AutoProvider:
    """Fallback từng thao tác; lưu lựa chọn chung cho Gemini ASR/diarization."""

    def __init__(self, primary, local_factories, primary_profile, local_profile, *, store=None):
        self.primary = primary
        self.local_factories = local_factories
        self.primary_profile = primary_profile
        self.local_profile = local_profile
        self.store = store
        self._local = {}
        self._used_local = {}
        # Không chứa key/endpoint. Cache gắn với cấu hình model và audio của revision.
        profile = [primary_profile.metadata(), local_profile.metadata()]
        self._fingerprint = hashlib.sha256(json.dumps(profile, sort_keys=True).encode()).hexdigest()

    def _call(self, method, *args, _on_progress=None, **kwargs):
        def invoke(provider):
            if method == "transcribe" and _on_progress is not None and hasattr(provider, "transcribe_with_progress"):
                return provider.transcribe_with_progress(*args, on_progress=_on_progress, **kwargs)
            return getattr(provider, method)(*args, **kwargs)

        marker = f"{args[0]}.auto-local-{self._fingerprint}.json" if self.store is not None else None
        use_local = marker is not None and self.store.exists(marker)
        self._used_local[method] = False
        if not use_local:
            try:
                return invoke(self.primary)
            except Exception as exc:
                if not is_quota_error(exc):
                    raise
                logger.warning("API quota reached; switching %s to local provider", method)
                if marker is not None:
                    self.store.put(marker, b'{"reason":"api_quota"}', content_type="application/json")
        self._used_local[method] = True
        if _on_progress is not None:
            _on_progress("")  # Replace the API preview rather than concatenate fallback text.
        if method not in self._local:
            self._local[method] = self.local_factories[method]()
        # Lỗi local truyền lên pipeline; không quay lại API hoặc lặp vô hạn.
        return invoke(self._local[method])

    def transcribe_with_progress(self, audio_object_key, glossary=(), *, on_progress):
        return self._call("transcribe", audio_object_key, glossary=glossary, _on_progress=on_progress)

    def transcribe(self, audio_object_key, glossary=()):
        return self._call("transcribe", audio_object_key, glossary=glossary)

    def diarize(self, audio_object_key, *, min_speakers=None, max_speakers=None):
        bounds = {key: value for key, value in {
            "min_speakers": min_speakers, "max_speakers": max_speakers,
        }.items() if value is not None}
        return self._call("diarize", audio_object_key, **bounds)

    def generate(self, prompt, *, schema_name, context):
        return self._call("generate", prompt, schema_name=schema_name, context=context)

    def metadata(self, component):
        method = {"asr": "transcribe", "diarization": "diarize", "llm": "generate"}[component]
        used_local = self._used_local.get(method, False)
        profile = self.local_profile if used_local else self.primary_profile
        model = getattr(profile, f"{component}_model").replace("\\", "/").rsplit("/", 1)[-1]
        return {"mode": "auto", "provider": getattr(profile, f"{component}_provider"), "model": model,
                "executionMode": "local" if used_local else "api_key"}
