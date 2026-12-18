"""Import HH session cookies (and OAuth tokens if present) from a HAR archive."""

from __future__ import annotations

from datetime import datetime, timezone
from http.cookiejar import Cookie, LoadError, MozillaCookieJar
from http.cookies import CookieError, SimpleCookie
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ..constants import HH_DOMAIN_RE


def _parse_expires(raw: Any) -> int | None:
    if isinstance(raw, (int, float)) and raw > 0:
        return int(raw)
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())
    except ValueError:
        pass
    for fmt in ("%a, %d %b %Y %H:%M:%S %Z", "%a, %d-%b-%Y %H:%M:%S %Z"):
        try:
            dt = datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
            return int(dt.timestamp())
        except ValueError:
            continue
    return None


def _normalize_hh_domain(raw_domain: str | None, fallback_host: str) -> str | None:
    candidate = (raw_domain or "").strip()
    if candidate:
        host = candidate.lstrip(".").lower()
        if HH_DOMAIN_RE.search(host):
            return candidate.lower()
        return None
    host = fallback_host.split(":", 1)[0].lower()
    if host and HH_DOMAIN_RE.search(host):
        return "." + host if not host.startswith(".") else host
    return None


def _make_cookie(
    name: str,
    value: str,
    domain: str,
    path: str = "/",
    expires: int | None = None,
    secure: bool = True,
) -> Cookie:
    return Cookie(
        version=0,
        name=name,
        value=value,
        port=None,
        port_specified=False,
        domain=domain,
        domain_specified=True,
        domain_initial_dot=domain.startswith("."),
        path=path or "/",
        path_specified=True,
        secure=bool(secure),
        expires=expires,
        discard=False,
        comment=None,
        comment_url=None,
        rest={},
    )


def _extract_set_cookie(
    header_value: str, fallback_host: str, scheme: str
) -> list[Cookie]:
    results: list[Cookie] = []
    sc = SimpleCookie()
    try:
        sc.load(header_value)
    except CookieError:
        return results
    for name, morsel in sc.items():
        if not name or not morsel.value:
            continue
        domain = _normalize_hh_domain(morsel["domain"], fallback_host)
        if not domain:
            continue
        expires = _parse_expires(morsel["expires"])
        if not expires and morsel["max-age"]:
            try:
                max_age = int(morsel["max-age"])
                if max_age > 0:
                    expires = int(datetime.now(timezone.utc).timestamp()) + max_age
            except ValueError:
                pass
        results.append(
            _make_cookie(
                name=name,
                value=morsel.value,
                domain=domain,
                path=morsel["path"] or "/",
                expires=expires,
                secure=bool(morsel["secure"]) or scheme == "https",
            )
        )
    return results


def parse_har(raw: str | bytes) -> tuple[list[Cookie], dict[str, Any] | None]:
    """Parse a HAR payload and return (hh_cookies, oauth_token_or_none)."""
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8-sig", errors="replace")
    elif isinstance(raw, str):
        raw = raw.lstrip("\ufeff")
    else:
        raise ValueError("Неверный формат HAR-файла")

    try:
        data = json.loads(raw)
    except (ValueError, TypeError) as exc:
        raise ValueError("HAR-файл повреждён или не является JSON") from exc

    if not isinstance(data, dict):
        raise ValueError("Неверный формат HAR-файла (ожидается JSON-объект)")
    log = data.get("log")
    if not isinstance(log, dict) or not isinstance(log.get("entries"), list):
        raise ValueError("Неверный формат HAR-файла (отсутствует log.entries)")

    cookie_map: dict[tuple[str, str, str], Cookie] = {}
    token: dict[str, Any] | None = None

    def put_cookie(cookie: Cookie) -> None:
        cookie_map[(cookie.domain, cookie.path, cookie.name)] = cookie

    for entry in log["entries"]:
        if not isinstance(entry, dict):
            continue
        req = entry.get("request")
        resp = entry.get("response")
        if not isinstance(req, dict):
            continue
        url = req.get("url")
        if not isinstance(url, str) or not url:
            continue
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        host = (parts.hostname or "").lower()
        scheme = (parts.scheme or "https").lower()

        req_cookies = req.get("cookies")
        if isinstance(req_cookies, list):
            for item in req_cookies:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                value = item.get("value")
                if not isinstance(name, str) or not isinstance(value, str) or not name or not value:
                    continue
                domain = _normalize_hh_domain(item.get("domain"), host)
                if not domain:
                    continue
                put_cookie(
                    _make_cookie(
                        name=name,
                        value=value,
                        domain=domain,
                        path=item.get("path") if isinstance(item.get("path"), str) else "/",
                        expires=_parse_expires(item.get("expires")),
                        secure=bool(item.get("secure", scheme == "https")),
                    )
                )

        req_headers = req.get("headers")
        if isinstance(req_headers, list):
            for hdr in req_headers:
                if not isinstance(hdr, dict):
                    continue
                hname = (hdr.get("name") or "").lower()
                hval = hdr.get("value")
                if not isinstance(hval, str) or not hval:
                    continue
                if hname == "cookie":
                    domain = _normalize_hh_domain(None, host)
                    if not domain:
                        continue
                    for part in hval.split(";"):
                        if "=" not in part:
                            continue
                        cname, cval = part.split("=", 1)
                        cname = cname.strip()
                        cval = cval.strip()
                        if cname and cval:
                            put_cookie(
                                _make_cookie(
                                    name=cname,
                                    value=cval,
                                    domain=domain,
                                    secure=scheme == "https",
                                )
                            )
                elif hname == "authorization" and host and HH_DOMAIN_RE.search(host):
                    if hval.startswith("Bearer USER"):
                        access = hval.removeprefix("Bearer ").strip()
                        if access and token is None:
                            token = {"access_token": access}

        if not isinstance(resp, dict):
            continue

        resp_cookies = resp.get("cookies")
        if isinstance(resp_cookies, list):
            for item in resp_cookies:
                if not isinstance(item, dict):
                    continue
                name = item.get("name")
                value = item.get("value")
                if not isinstance(name, str) or not isinstance(value, str) or not name or not value:
                    continue
                domain = _normalize_hh_domain(item.get("domain"), host)
                if not domain:
                    continue
                put_cookie(
                    _make_cookie(
                        name=name,
                        value=value,
                        domain=domain,
                        path=item.get("path") if isinstance(item.get("path"), str) else "/",
                        expires=_parse_expires(item.get("expires")),
                        secure=bool(item.get("secure", scheme == "https")),
                    )
                )

        resp_headers = resp.get("headers")
        if isinstance(resp_headers, list):
            for hdr in resp_headers:
                if not isinstance(hdr, dict):
                    continue
                if (hdr.get("name") or "").lower() == "set-cookie":
                    hval = hdr.get("value")
                    if isinstance(hval, str) and hval:
                        for c in _extract_set_cookie(hval, host, scheme):
                            put_cookie(c)

        if host and HH_DOMAIN_RE.search(host) and "/token" in parts.path:
            content = resp.get("content")
            if isinstance(content, dict) and isinstance(content.get("text"), str):
                try:
                    payload = json.loads(content["text"])
                except ValueError:
                    payload = None
                if isinstance(payload, dict) and isinstance(payload.get("access_token"), str):
                    if payload["access_token"].startswith("USER"):
                        token = {
                            k: payload[k]
                            for k in ("access_token", "refresh_token", "expires_in")
                            if k in payload
                        }

    cookies = list(cookie_map.values())
    if not cookies and not token:
        raise ValueError(
            "В HAR-файле не найдено cookies или токенов для hh.ru / rabota.by. "
            "При сохранении в DevTools выберите «Export HAR (with sensitive data)»."
        )
    return cookies, token


def import_har_to_account(
    raw: str | bytes,
    account_dir: Path,
) -> dict[str, Any]:
    """Persist cookies (and optional token) from HAR into an account directory."""
    cookies, token = parse_har(raw)
    account_dir.mkdir(parents=True, exist_ok=True)
    cookies_file = account_dir / "cookies.txt"

    if cookies:
        jar = MozillaCookieJar(str(cookies_file))
        if cookies_file.is_file():
            try:
                jar.load(ignore_discard=True, ignore_expires=True)
            except (OSError, LoadError):
                pass
        for cookie in cookies:
            jar.set_cookie(cookie)
        jar.save(ignore_discard=True, ignore_expires=True)

    token_file = account_dir / "token.json"
    try:
        info = json.loads(token_file.read_text(encoding="utf-8")) if token_file.exists() else {}
        if not isinstance(info, dict):
            info = {}
    except (OSError, ValueError):
        info = {}

    if token:
        existing = info.get("token") if isinstance(info.get("token"), dict) else {}
        info["token"] = existing | token
    if cookies:
        info["cookies_saved"] = True
    token_file.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "cookiesCount": len(cookies),
        "domains": sorted({c.domain.lstrip(".") for c in cookies}),
        "hasHhtoken": any(c.name == "hhtoken" for c in cookies),
        "tokenFound": bool(token),
    }
