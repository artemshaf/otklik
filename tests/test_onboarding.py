from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

import panel
from hh_applicant_tool.errors import OperationError
from hh_applicant_tool.operations import list_resumes
from hh_applicant_tool.tool import HHApplicantTool
from hh_applicant_tool.utils import onboarding as setup
from hh_applicant_tool.utils.config import ConfigTOML


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    panel.create_profile("test", "Профиль")
    return panel.Profile("test")


def test_login_and_draft(profile, monkeypatch):
    login, sync = profile.commands("setup-login")
    assert login[-1] == "authorize"
    assert sync[-2:] == ["whoami", "--applicant-only"]
    with pytest.raises(ValueError):
        profile.commands("resume-context")
    profile.settings["RESUME_ID"] = "abcd"
    assert profile.commands("resume-context")[0][-2:] == ["--context-for", "abcd"]
    tool = Mock()
    tool.get_resumes.return_value = [{"id": "abcd", "status": {"id": "published"}}]
    tool.get_resume_placeholders.return_value = dict(
        resume_title="Dev",
        resume_skills="Python",
        first_name="name",
        resume_salary="100",
        email="contact",
    )
    notify = Mock(return_value=True)
    monkeypatch.setattr(list_resumes, "notify_panel", notify)
    args = SimpleNamespace(context_for="abcd")
    list_resumes.Operation.run(None, tool, args)
    notify.assert_called_once_with(contextDraft="Должность — Dev\n\nНавыки — Python")
    tool.get_resumes.return_value[0]["status"]["id"] = "hidden"
    with pytest.raises(OperationError):
        list_resumes.Operation.run(None, tool, args)
    tool.get_resume_placeholders.assert_called_once_with("abcd")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org",
        "https://user@example.org",
        "https://example.org?key=x",
        "https://example.org:99999",
        "bad",
    ],
)
def test_invalid_api(url):
    with pytest.raises(ValueError):
        setup.api_base(url)


def test_lookup(monkeypatch):
    response = MagicMock(status_code=200)
    response.iter_content.return_value = [
        b'{"data":[{"id":"b"},{"id":"a"},{"id":"b"},{"id":"demo-key"}]}'
    ]
    get = MagicMock()
    get.return_value.__enter__.return_value = response
    monkeypatch.setattr(setup.requests, "get", get)
    assert setup.lookup_models(
        "https://example.org/v1/chat/completions/", "demo-key"
    ) == ["a", "b"]
    assert get.call_args.args[0] == "https://example.org/v1/models"
    assert not get.call_args.kwargs["allow_redirects"]
    response.status_code = 401
    with pytest.raises(ValueError, match="Доступ отклонён"):
        setup.lookup_models("https://example.org", "demo-key")


def test_key_scope(profile, monkeypatch):
    d = profile.data()
    d["keys"] = {"default": "demo-key"}
    d["config"]["openai"] = {
        "default": {
            "base_url": setup.PROVIDERS["OpenAI"] + "/models",
            "model": " test ",
        },
        "reply_chat": {"base_url": "https://other.example/v1"},
    }
    profile.save(d)
    p = panel.Profile("test")
    d = p.data()
    assert "demo-key" not in repr(d)
    assert d["config"]["openai"]["default"] == dict(
        base_url=setup.PROVIDERS["OpenAI"], model="test"
    )
    tool = HHApplicantTool()
    tool.__dict__["config"] = ConfigTOML(p.config_path)
    assert "api_key" not in tool.get_openai_config("reply_chat")
    assert tool.get_openai_config("cover_letter")["api_key"] == "demo-key"
    thread = Mock()
    monkeypatch.setattr(panel.threading, "Thread", thread)
    for url, key, expected in [
        (setup.PROVIDERS["OpenAI"], "", "demo-key"),
        (setup.PROVIDERS["OpenAI"], None, None),
        ("https://other.example", "", ""),
    ]:
        panel.Catalog().start(p, dict(url=url, key=key, revision=p.revision))
        assert thread.call_args.kwargs["args"] == (url, expected)
    d["keys"] = {}
    d["config"]["openai"]["default"]["base_url"] = setup.PROVIDERS["Ollama"]
    with pytest.raises(ValueError, match="Адрес API"):
        p.save(d)
    d["keys"]["default"] = None
    p.save(d)
    assert not panel.Profile("test").data()["keys"]["default"]


def test_preflight(profile):
    panel.Job.validate_ai(profile)
    profile.settings["USE_AI"] = "true"
    with pytest.raises(ValueError, match="провайдера"):
        panel.Job.validate_ai(profile)
    profile.config = {
        "openai": {"default": {"base_url": setup.PROVIDERS["Gemini"], "model": "a"}}
    }
    with pytest.raises(ValueError, match="ключ"):
        panel.Job.validate_ai(profile)
    profile.config["openai"]["default"]["base_url"] = setup.PROVIDERS["Ollama"]
    panel.Job.validate_ai(profile)
