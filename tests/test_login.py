from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest

import panel
from hh_applicant_tool.operations import browser_login as login, whoami
from hh_applicant_tool.errors import OperationError
from hh_applicant_tool.tool import HHApplicantTool, BaseNamespace


def test_browser_request():
    url = login.authorization_url("demo", "state", "verifier", "rabota.by")
    parsed = urlsplit(url)
    assert parsed.hostname == "hh.ru"
    query = parse_qs(parsed.query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == [login.REDIRECT]
    assert query["host"] == ["rabota.by"]
    assert "client_secret" not in query and "code_verifier" not in query
    assert (
        login.callback_code("/hh/callback?state=test&code=ok", login.HOST, "test")
        == "ok"
    )
    assert (
        login.callback_code(
            "/hh/callback?state=test&error=access_denied", login.HOST, "test"
        )
        == ""
    )
    assert (
        login.callback_code("/hh/callback?state=other&code=ok", login.HOST, "test")
        is None
    )
    assert (
        login.callback_code("/hh/callback?state=test&code=ok", "example.org", "test")
        is None
    )


@pytest.mark.parametrize("role", ["employer", "applicant"])
def test_verify_before_save(monkeypatch, role, capsys):
    tool = Mock(general_config={"browser_client_id": "demo"}, _api_site_host="hh.ru")
    monkeypatch.setattr(login, "getpass", lambda prompt: "demo-secret")
    monkeypatch.setattr(login, "notify_panel", lambda **kwargs: False)
    monkeypatch.setattr(login, "receive_code", lambda url, state: "demo-code")
    post = Mock(
        return_value=Mock(
            status_code=200,
            json=lambda: dict(access_token="demo-access", expires_in=60),
        )
    )
    get = Mock(return_value=Mock(status_code=200, json=lambda: dict(auth_type=role)))
    monkeypatch.setattr(login.requests, "post", post)
    monkeypatch.setattr(login.requests, "get", get)
    if role == "applicant":
        login.Operation().run(tool, None)
        assert tool.token_config.save.call_args.kwargs["browser_login"]
    else:
        with pytest.raises(OperationError):
            login.Operation().run(tool, None)
        tool.token_config.save.assert_not_called()
    assert (
        not get.call_args.kwargs["allow_redirects"]
        and not post.call_args.kwargs["allow_redirects"]
    )
    out = capsys.readouterr().out
    for private in ["demo-code", "demo-secret", "demo-access"]:
        assert private not in out


def test_login_modes(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    panel.create_profile("test", "Example")
    p = panel.Profile("test")
    assert not p.data()["cookieFile"]
    with pytest.raises(ValueError, match="Client ID"):
        p.commands("browser-login")
    p.config = {"general": {"browser_client_id": "demo"}}
    p.settings["SEARCH_QUERY"] = "Dev"
    parser = HHApplicantTool()._create_parser()
    for mode in ("browser-login", "setup-login", "saved-login", "whoami"):
        for cmd in p.commands(mode):
            parser.parse_args(cmd[4:], namespace=BaseNamespace())
    panel.write(
        p.directory / "token.json",
        '{"browser_login":true,"token":{"access_token":"demo-access"}}',
    )
    assert p.data()["browserLogin"] and "demo-access" not in repr(p.data())
    for mode in ("chat", "chat-preview", "scheduled", "send"):
        with pytest.raises(ValueError, match="по коду"):
            p.commands(mode)
    panel.write(
        p.directory / "token.json",
        '{"cookies_saved":true,"token":{"access_token":"demo-access"}}',
    )
    assert not p.data()["cookiesSaved"]
    panel.write(p.directory / "cookies.txt", "# Test file")
    assert p.data()["cookiesSaved"]


def test_saved_login_checks_applicant():
    tool = Mock()
    tool.api_client.get.return_value = {"auth_type": "employer"}
    with pytest.raises(OperationError):
        whoami.Operation().run(tool, SimpleNamespace(applicant_only=True))
