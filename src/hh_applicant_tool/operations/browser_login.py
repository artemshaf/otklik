"""Interactive OAuth for an independently registered HH application."""

import base64
import hashlib
import secrets
import time
import webbrowser
from getpass import getpass
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import requests

from ..errors import OperationError
from ..tool import BaseOperation
from ..utils.panel_io import notify_panel

ADDRESS = ("127.0.0.1", 47631)
HOST = "%s:%s" % ADDRESS
REDIRECT = f"http://{HOST}/hh/callback"
HEADERS = {"User-Agent": "Otklik/1.0 (desktop)"}


def authorization_url(client_id, state, verifier, host):
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return "https://hh.ru/oauth/authorize?" + urlencode(
        dict(
            client_id=client_id,
            state=state,
            response_type="code",
            redirect_uri=REDIRECT,
            host=host or "hh.ru",
            role="applicant",
            code_challenge=challenge,
            code_challenge_method="S256",
        )
    )


def callback_code(path, host, state):
    url = urlsplit(path)
    if host != HOST or url.scheme or url.netloc or url.path != "/hh/callback":
        return None
    query = parse_qs(url.query, keep_blank_values=True)
    values = query.get("state", [])
    if len(values) != 1 or not secrets.compare_digest(
        values[0].encode(), state.encode()
    ):
        return None
    codes = query.get("code", [])
    return codes[0] if "error" not in query and len(codes) == 1 else ""


class Callback(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        try:
            code = callback_code(self.path, self.headers.get("Host"), self.server.state)
        except ValueError:
            code = None
        if code is None:
            self.send_error(400)
            return
        self.server.code = code
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'none'")
        self.end_headers()
        message = "Проверьте результат входа в приложении." if code else "Вход отменён."
        self.wfile.write(
            f"""<!doctype html><meta charset=utf-8><title>Отклик</title><h1>Вернитесь в «Отклик»</h1><p>{message} Эту вкладку можно закрыть.</p>""".encode()
        )


class LocalCallback(HTTPServer):
    allow_reuse_address = False

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(3)
        return sock, address


def receive_code(url, state):
    try:
        with LocalCallback(ADDRESS, Callback) as server:
            server.state = state
            server.code = None
            server.timeout = 1
            if not webbrowser.open(url):
                raise OperationError("Не удалось открыть системный браузер.")
            print("Завершите вход в браузере в течение пяти минут.")
            deadline = time.monotonic() + 300
            while server.code is None and time.monotonic() < deadline:
                server.handle_request()
            if server.code is None:
                raise OperationError(
                    "Время ожидания истекло. Проверьте адрес возврата в настройках приложения HH."
                )
            if not server.code:
                raise OperationError("Вход в браузере отменён.")
            return server.code
    except OSError:
        raise OperationError(
            "Не удалось принять ответ браузера. Проверьте доступность локального порта 47631."
        ) from None


def exchange(client_id, secret, verifier, code):
    try:
        response = requests.post(
            "https://api.hh.ru/token",
            headers=HEADERS,
            data=dict(
                client_id=client_id,
                client_secret=secret,
                code=code,
                code_verifier=verifier,
                grant_type="authorization_code",
                redirect_uri=REDIRECT,
            ),
            allow_redirects=False,
            timeout=20,
        )
        if response.status_code != 200:
            raise OperationError(
                "HH отклонил вход. Проверьте Client ID, Client Secret и адрес возврата."
            )
        token = response.json()
        access = token["access_token"]
        if not isinstance(access, str) or not access:
            raise ValueError()
        me = requests.get(
            "https://api.hh.ru/me",
            headers={**HEADERS, "Authorization": "Bearer " + access},
            allow_redirects=False,
            timeout=20,
        )
        if me.status_code != 200 or me.json().get("auth_type") != "applicant":
            raise OperationError(
                "Не подтверждён аккаунт соискателя. Выберите его в браузере и повторите вход."
            )
        return dict(
            access_token=access,
            refresh_token=token.get("refresh_token"),
            access_expires_at=int(time.time()) + int(token["expires_in"]),
        )
    except (requests.RequestException, ValueError, TypeError, AttributeError, KeyError):
        raise OperationError("Не удалось проверить ответ HH. Повторите вход.") from None


class Operation(BaseOperation):
    """Вход через системный браузер для своего OAuth-приложения HH."""

    def run(self, tool, args):
        client_id = tool.general_config.get("browser_client_id", "").strip()
        if not client_id:
            raise OperationError("Сначала укажите Client ID своего приложения HH.")
        prompt = "Client Secret вашего приложения HH (только для этого входа)"
        secret = (
            input() if notify_panel(prompt=prompt) else getpass(prompt + ": ")
        ).strip()
        if not secret:
            raise OperationError("Нужен Client Secret.")
        verifier = secrets.token_urlsafe(64)
        state = secrets.token_urlsafe(32)
        url = authorization_url(client_id, state, verifier, tool._api_site_host)
        code = receive_code(url, state)
        token = exchange(client_id, secret, verifier, code)
        tool.token_config.save(token=token, browser_login=True, cookies_saved=False)
        print(
            "Подтверждён вход соискателя через API. Cookies браузера не импортируются."
        )
