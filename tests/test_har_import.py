from http.cookiejar import MozillaCookieJar
import json

import pytest

from hh_applicant_tool.utils.har_import import import_har_to_account, parse_har


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "{not-json",
        "[]",
        "{}",
        '{"log": {}}',
        '{"log": {"entries": "bad"}}',
        '{"log": {"entries": [{"request": {"url": "https://example.com", "cookies": [{"name": "a", "value": "1"}]}}]}}',
    ],
)
def test_parse_har_rejects_invalid_or_empty(payload):
    with pytest.raises(ValueError):
        parse_har(payload)


def test_import_har_filters_domains_and_persists_cookies(tmp_path):
    account_dir = tmp_path / "acc"
    account_dir.mkdir()
    (account_dir / "token.json").write_text(
        json.dumps({"token": {"access_token": "USER123"}, "browser_login": True}),
        encoding="utf-8",
    )
    har = {
        "log": {
            "entries": [
                "not-a-dict",
                {
                    "request": {
                        "url": "https://rabota.by/resume",
                        "cookies": [
                            {"name": "hhtoken", "value": "tok1"},
                            {"name": "empty", "value": ""},
                            {"name": "ga", "value": "1", "domain": ".google.com"},
                        ],
                        "headers": [
                            {"name": "Cookie", "value": "hhuid=u1; _xsrf=x1; broken"},
                        ],
                    },
                    "response": {
                        "headers": [
                            {
                                "name": "Set-Cookie",
                                "value": "crypted_id=cid1; Path=/; Domain=.rabota.by; HttpOnly; Secure",
                            },
                            {"name": "Set-Cookie", "value": "bad=;;="},
                        ]
                    },
                },
                {
                    "request": {
                        "url": "https://yandex.ru/",
                        "cookies": [{"name": "yandexuid", "value": "y1"}],
                    }
                },
            ]
        }
    }

    summary = import_har_to_account(json.dumps(har), account_dir)

    assert summary["cookiesCount"] == 4
    assert summary["hasHhtoken"] is True
    assert summary["tokenFound"] is False
    assert summary["domains"] == ["rabota.by"]

    jar = MozillaCookieJar(str(account_dir / "cookies.txt"))
    jar.load(ignore_discard=True, ignore_expires=True)
    names = {c.name for c in jar}
    assert names == {"hhtoken", "hhuid", "_xsrf", "crypted_id"}

    saved_token = json.loads((account_dir / "token.json").read_text(encoding="utf-8"))
    assert saved_token["cookies_saved"] is True
    assert saved_token["token"]["access_token"] == "USER123"
    assert saved_token["browser_login"] is True


def test_parse_har_extracts_oauth_token():
    har = {
        "log": {
            "entries": [
                {
                    "request": {
                        "url": "https://api.hh.ru/token",
                        "headers": [],
                    },
                    "response": {
                        "content": {
                            "text": json.dumps(
                                {
                                    "access_token": "USER_ABC",
                                    "refresh_token": "REF_XYZ",
                                    "expires_in": 3600,
                                }
                            )
                        }
                    },
                }
            ]
        }
    }
    cookies, token = parse_har(json.dumps(har))
    assert cookies == []
    assert token == {
        "access_token": "USER_ABC",
        "refresh_token": "REF_XYZ",
        "expires_in": 3600,
    }
