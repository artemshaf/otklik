import base64
import json
from types import SimpleNamespace

import panel
from hh_applicant_tool.tool import HHApplicantTool


def test_prompt_captcha_sends_data_url_to_panel(monkeypatch, capsys):
    png_bytes = b"\x89PNG\r\n\x1a\nfake-png"
    monkeypatch.setenv("PANEL_MARKER", "__PANEL__:")
    monkeypatch.setattr("builtins.input", lambda _: "ab12")

    tool = SimpleNamespace(
        _captcha_data_url=HHApplicantTool._captcha_data_url,
    )
    answer = HHApplicantTool._prompt_captcha_in_terminal(tool, png_bytes)

    assert answer == "ab12"
    out = capsys.readouterr().out.strip()
    assert out.startswith("__PANEL__:")
    payload = json.loads(out.removeprefix("__PANEL__:"))
    assert payload["prompt"] == "Введите текст с картинки:"
    expected_b64 = base64.b64encode(png_bytes).decode("ascii")
    assert payload["image"] == f"data:image/png;base64,{expected_b64}"


def test_captcha_data_url_detects_jpeg():
    jpg_bytes = b"\xff\xd8\xff\xe0fake-jpg"
    url = HHApplicantTool._captcha_data_url(jpg_bytes)
    assert url.startswith("data:image/jpeg;base64,")


def test_panel_csp_allows_data_images():
    headers = {}

    class DummyHandler(panel.Handler):
        def __init__(self):
            self.wfile = SimpleNamespace(write=lambda b: None)

        def send_response(self, status):
            pass

        def send_header(self, k, v):
            headers[k] = v

        def end_headers(self):
            pass

    DummyHandler().respond("{}")
    assert "img-src 'self' data:;" in headers["Content-Security-Policy"]
