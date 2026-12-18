from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import panel
from hh_applicant_tool.operations.whoami import Operation


@pytest.fixture
def account(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    panel.create_profile("test", "Название вручную")
    tool = Mock()
    tool.api_client.get.return_value = dict(
        id=42,
        first_name=" Анна ",
        last_name=" Петрова",
        auth_type="applicant",
        email="PRIVATE",
    )
    tool.get_resumes.return_value = [
        dict(
            id="dev",
            title="Developer",
            status=dict(id="published", name="Опубликовано"),
            area=dict(name="Минск"),
            contact="PRIVATE",
        ),
        dict(id="qa", title=None, status=dict(id="not_published", name="Черновик")),
    ]

    def child(*args, **kwargs):
        monkeypatch.setenv("PANEL_MARKER", kwargs["env"]["PANEL_MARKER"])
        buf = StringIO()
        code = 0
        with redirect_stdout(buf):
            try:
                Operation().run(tool, SimpleNamespace(applicant_only=True))
            except OSError:
                code = 1
        buf.seek(0)
        return SimpleNamespace(stdout=buf, stdin=StringIO(), wait=lambda: code)

    monkeypatch.setattr(panel.subprocess, "Popen", child)
    monkeypatch.setattr(
        panel.threading,
        "Thread",
        lambda target, args, daemon: SimpleNamespace(start=lambda: target(*args)),
    )
    return tool


def test_confirmed_account_and_resume_catalog(account):
    p = panel.Profile("test")
    j = panel.Job()
    j.start(p, "whoami")
    assert j.success and j.logged_in
    assert j.resumes == [dict(id="dev", title="Developer")]
    reloaded = panel.Profile("test")
    data = reloaded.data()
    assert reloaded.revision == p.revision
    assert data["applicant"]["name"] == "Анна Петрова"
    assert data["catalog"]["test"]["hhName"] == "Анна Петрова"
    assert data["settings"]["PROFILE_LABEL"] == "Название вручную"
    assert data["applicant"]["items"][0]["area"] == "Минск"
    assert data["applicant"]["items"][1]["statusName"] == "Черновик"
    assert "PRIVATE" not in repr(data) + repr(j.lines)
    assert "Анна" not in repr(j.lines)
    panel.create_profile("another", "Другой")
    assert not panel.Profile("another").data()["applicant"]


def test_sync_error_keeps_only_same_applicant(account):
    p = panel.Profile("test")
    j = panel.Job()
    j.start(p, "saved-login")
    saved = j.applicant.copy()
    account.get_resumes.side_effect = OSError()
    j.start(p, "whoami")
    assert not j.success and j.logged_in
    assert j.applicant["items"] == saved["items"]
    account.api_client.get.return_value.update(
        id=43, first_name="Другое", last_name="Имя"
    )
    j.start(p, "whoami")
    assert j.applicant["items"] is None
    assert p.data()["applicant"]["name"] == "Другое Имя"
    account.get_resumes.side_effect = None
    account.get_resumes.return_value = []
    j.start(p, "whoami")
    assert j.success and j.applicant["items"] == []


def test_login_modes_request_identity_and_resumes(account):
    p = panel.Profile("test")
    p.config = {"general": {"browser_client_id": "demo"}}
    for mode in panel.LOGIN_MODES + panel.CHECK_MODES:
        assert p.commands(mode)[-1][-2:] == ["whoami", "--applicant-only"]
