from __future__ import annotations

import json
from pathlib import Path

from hh_applicant_tool.ai.context_log import AIContextLogger, resolve_ai_context_log_path


def test_records_complete_call_as_json_array(tmp_path) -> None:
    """A completed AI call is saved in a readable, valid JSON audit file."""
    log_file = tmp_path / "ai-context.json"
    logger = AIContextLogger(log_file)

    logger.record(
        purpose="cover_letter",
        event_type="cover_letter",
        model="gemini-3.5-flash-lite",
        system_prompt="Write only factual text.",
        user_content="Vacancy: Golang developer",
        response="Здравствуйте!",
        duration_ms=125,
        metadata={"vacancy_id": "123", "vacancy_url": "https://hh.ru/vacancy/123"},
    )

    entries = json.loads(log_file.read_text(encoding="utf-8"))

    assert entries == [
        {
            "timestamp": entries[0]["timestamp"],
            "purpose": "cover_letter",
            "event_type": "cover_letter",
            "model": "gemini-3.5-flash-lite",
            "system_prompt": "Write only factual text.",
            "user_content": "Vacancy: Golang developer",
            "response": "Здравствуйте!",
            "duration_ms": 125,
            "error": None,
            "metadata": {
                "vacancy_id": "123",
                "vacancy_url": "https://hh.ru/vacancy/123",
            },
        }
    ]


def test_appends_failed_call_without_secret_or_captcha_image(tmp_path) -> None:
    """Failed calls are auditable while the CAPTCHA image itself stays private."""
    log_file = tmp_path / "ai-context.json"
    logger = AIContextLogger(log_file)

    logger.record(
        purpose="captcha",
        event_type="captcha",
        model="gemini-3.5-flash-lite",
        system_prompt="Recognize text.",
        user_content=None,
        response="abcd",
        duration_ms=42,
        error="503 Service Unavailable",
        metadata={"image_bytes": 2048, "image_sha256": "abc123"},
    )

    entry = json.loads(log_file.read_text(encoding="utf-8"))[0]

    assert entry["error"] == "503 Service Unavailable"
    assert entry["metadata"] == {"image_bytes": 2048, "image_sha256": "abc123"}
    assert "api_key" not in entry
    assert "image_base64" not in entry


def test_resolve_ai_context_log_path_defaults_to_config_dir(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("HH_AI_CONTEXT_LOG", raising=False)
    config_path = tmp_path / "frontrb"

    assert resolve_ai_context_log_path(config_path) == (
        config_path / "ai-context.json"
    ).resolve()


def test_resolve_ai_context_log_path_honors_env_override(tmp_path, monkeypatch) -> None:
    profile_log = tmp_path / "profiles" / "frontrb" / "ai-context.json"
    monkeypatch.setenv("HH_AI_CONTEXT_LOG", str(profile_log))

    assert resolve_ai_context_log_path(tmp_path / "ignored") == profile_log.resolve()
