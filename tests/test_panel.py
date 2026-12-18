import json

import pytest

import panel
from hh_applicant_tool.tool import BaseNamespace, HHApplicantTool


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    panel.write(
        tmp_path / "profiles/demo/settings.env",
        """ACCOUNT=demo
PROFILE_LABEL=Demo
SEARCH_QUERY=Python
PER_PAGE=10
TOTAL_PAGES=2
MAX_RESPONSES=5
RESUME_ID=123
REPLY_CHATS_AFTER_APPLY=true
""",
    )
    panel.write(
        tmp_path / "accounts/demo/config.toml",
        """[general]
base_url="https://rabota.by"
[openai.default]
api_key="test-secret"
model="demo"
base_url="https://example.org"
""",
    )
    panel.write(tmp_path / "accounts/demo/candidate-context.txt", "Кандидат")
    return panel.Profile("demo")


def test_preview_never_replies(profile):
    (cmd,) = profile.commands("preview")
    assert "--dry-run" in cmd
    tool = HHApplicantTool()
    tool._assign_args(
        tool._create_parser().parse_args(cmd[4:], namespace=BaseNamespace())
    )
    assert tool.api_client.host == "rabota.by"
    assert tool.config_dir_path == profile.directory
    apply, chat = profile.commands("send")
    assert "--dry-run" not in apply and "reply-chats" in chat


def test_key_and_profile_roundtrip(profile):
    data = profile.data()
    assert "test-secret" not in json.dumps(data)
    data["keys"] = {}
    data["settings"]["SEARCH_QUERY"] = "Front 'end' $(echo test)"
    profile.save(data)
    updated = panel.Profile("demo")
    assert updated.settings["SEARCH_QUERY"] == data["settings"]["SEARCH_QUERY"]
    assert updated.config["openai"]["default"]["api_key"] == "test-secret"
    with pytest.raises(ValueError):
        updated.save(data)


def test_replace_key(profile):
    data = profile.data()
    data["keys"] = {"default": "new-key"}
    profile.save(data)
    assert panel.Profile("demo").config["openai"]["default"]["api_key"] == "new-key"


def test_reject_unlimited(profile):
    data = profile.data()
    data["settings"]["MAX_RESPONSES"] = "0"
    with pytest.raises(ValueError):
        profile.save(data)


def test_prompt_only_accepts_current_answer():
    from io import StringIO
    from types import SimpleNamespace

    job = panel.Job()
    job.running = True
    job.prompt = {"id": "current"}
    job.child = SimpleNamespace(stdin=StringIO())
    with pytest.raises(ValueError):
        job.answer({"id": "old", "value": "ignored"})
    with pytest.raises(ValueError):
        job.answer({"id": "current", "value": "first\nsecond"})
    job.answer({"id": "current", "value": "example"})
    assert job.child.stdin.getvalue() == "example\n"
    assert job.prompt is None


def test_resume_picker_hides_unpublished(monkeypatch, capsys):
    from unittest.mock import Mock
    from hh_applicant_tool.operations.list_resumes import Operation

    monkeypatch.setenv("PANEL_MARKER", "event:")
    tool = Mock()
    tool.get_resumes.return_value = [
        {"id": "1", "title": "Go", "status": {"id": "published"}},
        {"id": "2", "title": "Draft", "status": {"id": "not_published"}},
    ]
    Operation().run(tool, BaseNamespace())
    event = capsys.readouterr().out.splitlines()[0].removeprefix("event:")
    assert json.loads(event)["resumes"] == [{"id": "1", "title": "Go"}]


def test_clean_profiles_are_isolated_and_start_in_preview(profile):
    panel.create_profile("designer", "Дизайнер (UI)")
    other = panel.Profile("designer")
    assert other.settings["PROFILE_LABEL"] == "Дизайнер (UI)"
    assert other.account == "designer"
    assert other.bio == "" and not any(other.data()["keys"].values())
    assert other.settings["DRY_RUN"] == "true"
    with pytest.raises(ValueError, match="запрос"):
        other.commands("preview")
    other.settings["SEARCH_QUERY"] = "Design"
    assert "--dry-run" in other.commands("send")[0]
    for name in ("designer", "../escape", "con", "com1", "default"):
        with pytest.raises(ValueError):
            panel.create_profile(name, "Проверка")


def test_clean_account_can_be_saved_before_search(profile):
    data = profile.data()
    data["settings"]["SEARCH_QUERY"] = ""
    data["keys"] = {}
    profile.save(data)
    updated = panel.Profile("demo")
    assert updated.commands("authorize")[0][-1] == "authorize"
    with pytest.raises(ValueError, match="запрос"):
        updated.commands("send")
