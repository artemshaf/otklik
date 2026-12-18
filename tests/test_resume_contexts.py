from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import panel
from hh_applicant_tool.ai.openai import OpenAIChat
from hh_applicant_tool.operations.apply_vacancies import Operation
from hh_applicant_tool.utils.resume_contexts import for_resume, resolve_context


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    monkeypatch.setenv("HH_PROFILE_CONTEXT", "1")
    panel.create_profile("test", "Профиль")
    p = panel.Profile("test")
    d = p.data()
    d["keys"] = {}
    d["settings"].update(SEARCH_QUERY="Dev", RESUME_ID="dev")
    d["context"] = "Общее"
    d["contexts"] = {
        key: dict(title=key, mode=mode, text=key + " note")
        for key, mode in [
            ("dev", "append"),
            ("qa", "replace"),
            ("pm", "off"),
            ("other", "inherit"),
        ]
    }
    p.save(d)
    return panel.Profile("test")


def test_resume_modes_and_isolation(profile):
    p = profile
    assert resolve_context(p.bio, p.notes, "new") == "Общее"
    assert (
        resolve_context(p.bio, p.notes, "dev")
        == "Общее\n\nДополнение для этого резюме:\ndev note"
    )
    assert resolve_context(p.bio, p.notes, "qa") == "qa note"
    assert resolve_context(p.bio, p.notes, "pm") == ""
    assert resolve_context(p.bio, p.notes, "other") == "Общее"
    p.import_id = "qa"
    assert p.commands("resume-context")[0][-1] == "qa"
    assert p.settings["RESUME_ID"] == "dev"
    panel.create_profile("second", "Другой")
    assert not panel.Profile("second").notes
    data = p.data()
    data["keys"] = {}
    data["contexts"]["dev"]["mode"] = "wrong"
    with pytest.raises(ValueError):
        p.save(data)
    data["contexts"].clear()
    p.save(data)
    saved = panel.Profile("test")
    assert not saved.notes and saved.revision != p.revision
    with pytest.raises(ValueError):
        saved.save(data)


def test_all_resumes_no_context_bleed(profile):
    tool = Mock(config_dir_path=profile.directory)
    tool.get_resumes.return_value = [
        dict(id=k, status=dict(id="published")) for k in ("dev", "qa", "pm", "new")
    ]
    base = OpenAIChat(Mock(), "base")
    op = SimpleNamespace(
        tool=tool,
        resume_id=None,
        dry_run=True,
        cover_letter_ai=base,
        test_ai=base,
        vacancy_filter_ai=base,
    )
    seen = []

    def capture(**kwargs):
        assert (
            op.cover_letter_ai.system_prompt
            == op.test_ai.system_prompt
            == op.vacancy_filter_ai.system_prompt
        )
        seen.append(op.test_ai.system_prompt)

    op._apply_resume = capture
    Operation._apply_vacancies(op)
    assert "dev note" in seen[0]
    assert seen[1] == "base\nПрофиль кандидата:\nqa note"
    assert seen[2] == "base"
    assert seen[3] == "base\nПрофиль кандидата:\nОбщее"
    assert base.system_prompt == "base"
    assert for_resume(tool, base, "qa").system_prompt == seen[1]


def test_empty_common_context(profile):
    profile.settings["USE_AI"] = "true"
    profile.config = {
        "openai": {"default": {"model": "demo", "base_url": panel.PROVIDERS["Ollama"]}}
    }
    profile.bio = ""
    profile.commands("preview")
    profile.commands("chat-preview")


@pytest.mark.parametrize(
    "mode,code,kind,fragment",
    [
        ("send", 0, "success", "откликов: 3"),
        ("send", 130, "warning", "прервано"),
        ("chat", 0, "success", "сообщений: 2"),
        ("authorize", 1, "error", "Не удалось войти"),
        ("authorize", 0, "success", "Вход выполнен"),
        ("preview", 0, "success", "без отправки"),
    ],
)
def test_job_events(profile, monkeypatch, mode, code, kind, fragment):
    profile.settings["DRY_RUN"] = "false"
    job = panel.Job()

    def child(*args, **kw):
        payload = {"send": '{"applied":3}', "chat": '{"replied":2}'}.get(mode, "{}")
        return SimpleNamespace(
            stdout=StringIO(job.marker + payload + "\n"),
            stdin=StringIO(),
            wait=lambda: code,
        )

    monkeypatch.setattr(panel.subprocess, "Popen", child)
    monkeypatch.setattr(
        panel.threading,
        "Thread",
        lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args)),
    )
    job.start(profile, mode)
    assert not job.running
    assert len(job.events) == 2
    assert job.events[0]["id"] != job.events[1]["id"]
    result = job.events[-1]
    assert result["kind"] == kind and fragment in result["text"]
    assert all(any(e["text"] in line for line in job.lines) for e in job.events)
    if code == 130:
        assert not job.success and "откликов: 3" in result["text"]
