"""Chuẩn hóa hai nhóm cấu hình; không tải model hoặc gửi yêu cầu mạng khi đọc."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values


def _env_path() -> Path:
    # Tìm root ổn định khi chạy native từ root hoặc thư mục service.
    for start in (Path(__file__).resolve().parent, Path.cwd()):
        for folder in (start, *start.parents):
            if (folder / "pnpm-workspace.yaml").exists():
                return folder / ".env"
    return Path.cwd() / ".env"


DEFAULT_ENV_FILE = _env_path()


class AiConfigurationError(ValueError):
    """Thông báo tên biến cần sửa, không chứa giá trị credential."""


def load_environment(env_file: str | Path | None = DEFAULT_ENV_FILE) -> dict[str, str]:
    """Biến tiến trình ưu tiên hơn .env; không sửa os.environ của tiến trình."""
    values = {key: value for key, value in dotenv_values(env_file, interpolate=False).items() if value is not None} if env_file else {}
    return {**values, **os.environ}


def diarization_capabilities(provider: str) -> dict[str, bool]:
    """API và giao diện dùng khả năng thực tế thay vì kiểm tra tên model lúc build."""
    return {
        "canRetry": provider in {"nemotron", "pyannote", "pyannoteai", "gemini"},
        "supportsSpeakerBounds": provider in {"pyannote", "pyannoteai"},
    }


@dataclass(frozen=True, slots=True)
class AiProfile:
    """Cấu hình đã chọn; các trường có key/token bị ẩn khi in đối tượng."""
    ai_mode: str
    asr_provider: str
    asr_model: str
    asr_base_url: str = ""
    asr_api_key: str = field(default="", repr=False)
    gemini_api_keys: tuple[str, ...] = field(default=(), repr=False)
    asr_device: str = "auto"
    asr_compute_type: str = "int8"
    asr_model_dir: str = "models/asr"
    asr_beam_size: int = 5
    asr_language: str = "vi"
    asr_max_file_bytes: int = 24_000_000
    diarization_provider: str = "energy"
    diarization_model: str = ""
    diarization_base_url: str = ""
    diarization_api_key: str = field(default="", repr=False)
    diarization_device: str = "auto"
    diarization_model_dir: str = "models/diarization"
    diarization_num_speakers: int | None = None
    diarization_min_speakers: int | None = None
    diarization_max_speakers: int | None = None
    diarization_timeout_seconds: float = 1800
    diarization_poll_seconds: float = 5
    hf_token: str = field(default="", repr=False)
    llm_provider: str = "ollama"
    llm_model: str = "qwen3:4b-instruct"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = field(default="ollama", repr=False)
    llm_request_timeout_seconds: float = 300
    local_fallback: AiProfile | None = field(default=None, repr=False)

    def as_settings(self) -> dict[str, object]:
        """Chỉ dùng nội bộ để đưa cấu hình đã chọn vào settings của service."""
        return {item.name: getattr(self, item.name) for item in fields(self)}

    def public_capabilities(self) -> dict[str, object]:
        capabilities = diarization_capabilities(self.diarization_provider)
        if self.local_fallback is not None:
            local = diarization_capabilities(self.local_fallback.diarization_provider)
            capabilities = {key: value and local[key] for key, value in capabilities.items()}
        return {"aiMode": self.ai_mode, "diarization": capabilities}

    def metadata(self) -> dict[str, str]:
        """Metadata checkpoint không chứa key, endpoint hay đường dẫn riêng tư."""
        return {key: str(getattr(self, key)) for key in (
            "ai_mode", "asr_provider", "asr_model", "diarization_provider",
            "diarization_model", "llm_provider", "llm_model",
        )}


def resolve_profile(values: Mapping[str, str]) -> AiProfile:
    """Chỉ đọc nhóm được chọn. Các biến provider/model cũ không có quyền ghi đè."""
    def read(name: str, default: str = "") -> str:
        return str(values.get(name, default)).strip()

    def key_list(name: str) -> tuple[str, ...]:
        """Đọc danh sách key bằng dấu phẩy, chấm phẩy hoặc xuống dòng."""
        return tuple(dict.fromkeys(part for part in re.split(r"[,;\s]+", read(name)) if part))

    mode = read("AI_MODE", "auto")
    if mode not in {"local", "api_key", "auto"}:
        raise AiConfigurationError("AI_MODE chỉ chấp nhận local, api_key hoặc auto")
    if mode == "auto":
        primary = resolve_profile({**values, "AI_MODE": "api_key"})
        fallback = resolve_profile({**values, "AI_MODE": "local"})
        return replace(primary, ai_mode="auto", local_fallback=fallback)
    local = mode == "local"
    group = "LOCAL" if local else "API"
    issues: list[str] = []
    primary_gemini_key = read("GEMINI_API_KEY")
    pool_keys = key_list("GEMINI_API_KEYS")
    if primary_gemini_key:
        if primary_gemini_key in pool_keys:
            pool_keys = (primary_gemini_key,) + tuple(k for k in pool_keys if k != primary_gemini_key)
        else:
            pool_keys = (primary_gemini_key,) + pool_keys
    gemini_api_keys = () if local else (pool_keys or key_list("GEMINI_API_KEY"))

    def number(name: str, default: float, integer: bool = False) -> float | int:
        raw = read(name, str(default))
        try:
            parsed = int(raw) if integer else float(raw)
            import math
            if not math.isfinite(parsed) or parsed <= 0:
                raise ValueError
            return parsed
        except ValueError:
            issues.append(f"{name} phải là số dương")
            return default

    def optional_count(name: str) -> int | None:
        return int(number(name, 1, True)) if read(name) else None

    def local_directory(name: str, default: str) -> str:
        path = Path(read(name, default)).expanduser()
        return str(path if path.is_absolute() else (DEFAULT_ENV_FILE.parent / path).resolve())

    asr_provider = read(f"ASR_{group}_PROVIDER", "faster_whisper" if local else "")
    diarizer = read(f"DIARIZATION_{group}_PROVIDER", "energy" if local else "")
    llm_provider = read(f"LLM_{group}_PROVIDER", "ollama" if local else "gemini")
    allowed = {
        f"ASR_{group}_PROVIDER": ({"faster_whisper", "local_faster_whisper", "whisper_local", "sidecar"} if local else {"groq", "openai_compatible", "gemini"}, asr_provider),
        f"DIARIZATION_{group}_PROVIDER": ({"energy", "pyannote", "nemotron"} if local else {"pyannoteai", "gemini"}, diarizer),
        f"LLM_{group}_PROVIDER": ({"ollama", "openai_compatible", "heuristic"} if local else {"gemini", "openai_compatible"}, llm_provider),
    }
    for name, (choices, selected) in allowed.items():
        if selected not in choices:
            issues.append(f"{name} cần một trong: {', '.join(sorted(choices))}")

    gemini_url = "https://generativelanguage.googleapis.com"
    api_asr_url = "https://api.groq.com/openai/v1" if asr_provider == "groq" else (gemini_url if asr_provider == "gemini" else "")
    llm_url = "http://localhost:11434/v1" if local else ("https://generativelanguage.googleapis.com/v1beta/openai" if llm_provider == "gemini" else "")
    selected = AiProfile(
        ai_mode=mode,
        asr_provider=asr_provider,
        asr_model=read(f"ASR_{group}_MODEL", "large-v3-turbo" if local else ("gemini-3.5-transcribe" if asr_provider == "gemini" else "")),
        asr_base_url=read(f"ASR_{group}_BASE_URL", "" if local else api_asr_url),
        asr_api_key="" if local else (read("ASR_API_KEY") or (gemini_api_keys[0] if asr_provider == "gemini" and gemini_api_keys else "")),
        gemini_api_keys=gemini_api_keys,
        asr_device=read("ASR_LOCAL_DEVICE", "auto") if local else "auto",
        asr_compute_type=read("ASR_LOCAL_COMPUTE_TYPE", "int8") if local else "int8",
        asr_model_dir=local_directory("ASR_LOCAL_MODEL_DIR", "models/asr") if local else "",
        asr_beam_size=int(number("ASR_LOCAL_BEAM_SIZE", 5, True)) if local else 5,
        asr_language=read("ASR_LANGUAGE", "vi"),
        asr_max_file_bytes=int(number("ASR_API_MAX_FILE_BYTES", 24_000_000, True)) if not local else 24_000_000,
        diarization_provider=diarizer,
        diarization_model=read(f"DIARIZATION_{group}_MODEL", "pyannote/speaker-diarization-community-1" if local else ("gemini-3.5-transcribe" if diarizer == "gemini" else "")),
        diarization_base_url=read(f"DIARIZATION_{group}_BASE_URL", "http://localhost:8765" if local else (gemini_url if diarizer == "gemini" else "")),
        diarization_api_key=read("DIARIZATION_LOCAL_API_KEY") if local else (read("DIARIZATION_API_KEY") or (gemini_api_keys[0] if diarizer == "gemini" and gemini_api_keys else "")),
        diarization_device=read("DIARIZATION_LOCAL_DEVICE", "auto") if local else "auto",
        diarization_model_dir=local_directory("DIARIZATION_LOCAL_MODEL_DIR", "models/diarization") if local else "",
        diarization_num_speakers=optional_count(f"DIARIZATION_{group}_NUM_SPEAKERS"),
        diarization_min_speakers=optional_count(f"DIARIZATION_{group}_MIN_SPEAKERS"),
        diarization_max_speakers=optional_count(f"DIARIZATION_{group}_MAX_SPEAKERS"),
        diarization_timeout_seconds=float(number("DIARIZATION_API_TIMEOUT_SECONDS", 1800)) if not local else 1800,
        diarization_poll_seconds=float(number("DIARIZATION_API_POLL_SECONDS", 5)) if not local else 5,
        hf_token=read("DIARIZATION_LOCAL_HF_TOKEN") if local else "",
        llm_provider=llm_provider,
        llm_model=read(f"LLM_{group}_MODEL", "qwen3:4b-instruct" if local else "gemini-3.5-flash-lite"),
        llm_base_url=read(f"LLM_{group}_BASE_URL", llm_url),
        llm_api_key=read("LLM_LOCAL_API_KEY", "ollama") if local else (read("LLM_API_KEY") or (gemini_api_keys[0] if llm_provider == "gemini" and gemini_api_keys else "")),
        llm_request_timeout_seconds=float(number("LLM_REQUEST_TIMEOUT_SECONDS", 300)),
    )
    required = {f"ASR_{group}_MODEL": selected.asr_model, f"LLM_{group}_MODEL": selected.llm_model}
    if llm_provider != "heuristic":
        required[f"LLM_{group}_BASE_URL"] = selected.llm_base_url
        required["LLM_LOCAL_API_KEY" if local else "LLM_API_KEY"] = selected.llm_api_key
    if not local:
        required.update({"ASR_API_KEY": selected.asr_api_key, "ASR_API_BASE_URL": selected.asr_base_url,
                         "DIARIZATION_API_KEY": selected.diarization_api_key, "DIARIZATION_API_BASE_URL": selected.diarization_base_url})
    elif diarizer == "nemotron":
        required["DIARIZATION_LOCAL_BASE_URL"] = selected.diarization_base_url
    elif diarizer == "pyannote":
        required["DIARIZATION_LOCAL_MODEL"] = selected.diarization_model
    for name, value in required.items():
        if not value:
            issues.append(f"thiếu {name}")
        elif name.endswith("BASE_URL") and (urlsplit(value).scheme not in {"http", "https"} or not urlsplit(value).hostname):
            issues.append(f"{name} phải là địa chỉ HTTP/HTTPS hợp lệ")
    lo, hi, exact = selected.diarization_min_speakers, selected.diarization_max_speakers, selected.diarization_num_speakers
    if (exact and (lo or hi)) or (lo and hi and lo > hi):
        issues.append(f"DIARIZATION_{group}: dùng số speaker cố định hoặc khoảng min <= max")
    if diarizer in {"nemotron", "energy", "gemini"} and (lo or hi or exact):
        issues.append(f"DIARIZATION_{group}: provider đã chọn không hỗ trợ giới hạn speaker")
    if not local and asr_provider == diarizer == "gemini" and (
        selected.asr_model != selected.diarization_model
        or selected.asr_api_key != selected.diarization_api_key
        or selected.asr_base_url != selected.diarization_base_url
    ):
        issues.append("ASR/DIARIZATION Gemini phải dùng cùng model, key và BASE_URL")
    if issues:
        raise AiConfigurationError(f"Cấu hình AI_MODE={mode} chưa hợp lệ: " + "; ".join(issues))
    return selected


def load_profile(env_file: str | Path | None = DEFAULT_ENV_FILE) -> AiProfile:
    return resolve_profile(load_environment(env_file))
