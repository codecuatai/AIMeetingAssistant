"""Một biến chuyển cả ba bước; nhóm chưa chọn và biến cũ không gây ảnh hưởng."""
import pytest

from ai_runtime import AiConfigurationError, load_environment, resolve_profile


def api_values():
    return {
        "AI_MODE": "api_key", "ASR_API_PROVIDER": "groq", "ASR_API_MODEL": "whisper-large-v3-turbo",
        "ASR_API_KEY": "asr-secret", "DIARIZATION_API_PROVIDER": "pyannoteai",
        "DIARIZATION_API_BASE_URL": "https://api.pyannote.ai/v1", "DIARIZATION_API_KEY": "speaker-secret",
        "LLM_API_PROVIDER": "gemini", "LLM_API_MODEL": "gemini-3.5-flash-lite", "LLM_API_KEY": "llm-secret",
    }


def test_one_switch_selects_all_components_and_ignores_legacy_values():
    values = {**api_values(), "AI_MODE": "local", "ASR_LOCAL_MODEL": "small", "LLM_LOCAL_MODEL": "local-model",
              "ASR_MODEL": "wrong-old-model", "LLM_MODEL": "wrong-system-model", "GROQ_API_KEY": "wrong-key"}
    local = resolve_profile(values)
    assert (local.asr_provider, local.asr_model, local.diarization_provider, local.llm_model) == ("faster_whisper", "small", "energy", "local-model")
    assert local.asr_api_key == ""
    remote = resolve_profile({**values, "AI_MODE": "api_key"})
    assert (remote.asr_provider, remote.diarization_provider, remote.llm_provider) == ("groq", "pyannoteai", "gemini")
    assert remote.asr_api_key == "asr-secret"
    assert remote.llm_model == "gemini-3.5-flash-lite"
    assert remote.hf_token == ""


def test_one_gemini_key_configures_all_three_cloud_components():
    config = resolve_profile({
        "AI_MODE": "api_key", "GEMINI_API_KEY": "shared-secret",
        "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini",
        "LLM_API_PROVIDER": "gemini",
    })
    assert config.asr_model == config.diarization_model == "gemini-3.5-transcribe"
    assert config.asr_api_key == config.diarization_api_key == config.llm_api_key == "shared-secret"
    assert config.public_capabilities()["diarization"] == {
        "canRetry": True, "supportsSpeakerBounds": False,
    }
    assert "shared-secret" not in repr(config)


def test_gemini_key_pool_accepts_delimiters_deduplicates_and_hides_values():
    config = resolve_profile({
        "AI_MODE": "api_key", "GEMINI_API_KEYS": "key-a, key-b\nkey-a;key-c",
        "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini",
        "LLM_API_PROVIDER": "gemini",
    })
    assert config.gemini_api_keys == ("key-a", "key-b", "key-c")
    assert config.asr_api_key == config.diarization_api_key == config.llm_api_key == "key-a"
    assert all(key not in repr(config) for key in config.gemini_api_keys)


def test_gemini_primary_key_prioritized_over_pool():
    config = resolve_profile({
        "AI_MODE": "api_key",
        "GEMINI_API_KEY": "new-primary-key",
        "GEMINI_API_KEYS": "key-a, key-b, new-primary-key",
        "ASR_API_PROVIDER": "gemini",
        "DIARIZATION_API_PROVIDER": "gemini",
        "LLM_API_PROVIDER": "gemini",
    })
    assert config.gemini_api_keys == ("new-primary-key", "key-a", "key-b")
    assert config.asr_api_key == config.diarization_api_key == config.llm_api_key == "new-primary-key"


def test_gemini_asr_and_diarization_must_share_model_and_endpoint():
    with pytest.raises(AiConfigurationError, match="cùng model"):
        resolve_profile({
            "AI_MODE": "api_key", "GEMINI_API_KEY": "shared-secret",
            "ASR_API_PROVIDER": "gemini", "DIARIZATION_API_PROVIDER": "gemini",
            "DIARIZATION_API_MODEL": "different-transcriber",
        })


def test_inactive_api_profile_may_be_empty_or_invalid():
    result = resolve_profile({"AI_MODE": "local", "ASR_API_PROVIDER": "", "DIARIZATION_API_PROVIDER": "invalid", "DIARIZATION_API_TIMEOUT_SECONDS": "not-a-number"})
    assert result.ai_mode == "local"


def test_api_profile_ignores_invalid_local_devices_counts_and_keys():
    result = resolve_profile({**api_values(), "ASR_LOCAL_BEAM_SIZE": "invalid", "DIARIZATION_LOCAL_NUM_SPEAKERS": "invalid"})
    assert result.ai_mode == "api_key"


def test_missing_api_settings_report_every_missing_component_without_values():
    with pytest.raises(AiConfigurationError) as failure:
        resolve_profile({"AI_MODE": "api_key", "LLM_API_KEY": "private-value"})
    message = str(failure.value)
    assert "ASR_API_PROVIDER" in message and "DIARIZATION_API_PROVIDER" in message
    assert "ASR_API_KEY" in message and "DIARIZATION_API_KEY" in message
    assert "private-value" not in message


@pytest.mark.parametrize("mode", ["api", "cloud", "", "LOCAL"])
def test_unknown_modes_are_rejected(mode):
    with pytest.raises(AiConfigurationError, match="AI_MODE"):
        resolve_profile({"AI_MODE": mode})


@pytest.mark.parametrize("name,value", [("LLM_REQUEST_TIMEOUT_SECONDS", "nan"), ("LLM_REQUEST_TIMEOUT_SECONDS", "0"), ("ASR_LOCAL_BEAM_SIZE", "wrong")])
def test_invalid_numbers_are_rejected(name, value):
    with pytest.raises(AiConfigurationError, match=name):
        resolve_profile({"AI_MODE": "local", name: value})


def test_environment_overrides_dotenv_without_mutating_process(monkeypatch, tmp_path):
    envfile = tmp_path / ".env"
    envfile.write_text("ASR_LOCAL_MODEL=from-file\nUNRELATED_TEST_SETTING=from-file\n", encoding="utf-8")
    monkeypatch.setenv("ASR_LOCAL_MODEL", "from-process")
    monkeypatch.delenv("UNRELATED_TEST_SETTING", raising=False)
    assert load_environment(envfile)["ASR_LOCAL_MODEL"] == "from-process"
    import os
    assert "UNRELATED_TEST_SETTING" not in os.environ


def test_repr_and_public_capabilities_never_expose_credentials_or_urls():
    config = resolve_profile(api_values())
    public = str(config.public_capabilities())
    for secret in ("asr-secret", "speaker-secret", "llm-secret"):
        assert secret not in repr(config) and secret not in public
    assert "https://" not in public
    assert config.public_capabilities()["diarization"]["supportsSpeakerBounds"] is True


def test_relative_model_cache_paths_are_resolved_from_repository_root():
    from ai_runtime import DEFAULT_ENV_FILE
    config = resolve_profile({"AI_MODE": "local", "ASR_LOCAL_MODEL_DIR": "models/asr"})
    assert config.asr_model_dir == str((DEFAULT_ENV_FILE.parent / "models/asr").resolve())


def test_default_mode_prefers_api_and_configures_automatic_local_fallback():
    values = api_values()
    values.pop("AI_MODE")
    config = resolve_profile(values)
    assert config.ai_mode == "auto"
    assert config.asr_provider == "groq"
    assert config.local_fallback.ai_mode == "local"
    with pytest.raises(AiConfigurationError, match="ASR_API_KEY"):
        resolve_profile({})


def test_auto_validates_and_snapshots_both_profiles_without_exposing_keys():
    config = resolve_profile({**api_values(), "AI_MODE": "auto", "LLM_LOCAL_MODEL": "fallback-model"})
    assert config.ai_mode == "auto"
    assert config.asr_provider == "groq"
    assert config.local_fallback.ai_mode == "local"
    assert config.local_fallback.llm_model == "fallback-model"
    assert config.as_settings()["local_fallback"] is config.local_fallback
    assert "llm-secret" not in repr(config)
    # UI chỉ cho ép số người khi cả provider chính và dự phòng hỗ trợ.
    assert config.public_capabilities()["diarization"]["supportsSpeakerBounds"] is False
    with pytest.raises(AiConfigurationError, match="ASR_LOCAL_BEAM_SIZE"):
        resolve_profile({**api_values(), "AI_MODE": "auto", "ASR_LOCAL_BEAM_SIZE": "invalid"})
