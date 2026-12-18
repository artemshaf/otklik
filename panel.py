"""Local dashboard for applicant profiles. No remote listener or shell execution."""

import hashlib
from copy import deepcopy
import json
import os
import re
import secrets
import shlex
import shutil
import time
import subprocess
import sys
import tempfile
import threading
import tomllib
import webbrowser
from collections import deque
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import tomli_w
from hh_applicant_tool.utils.onboarding import (
    CLOUD_APIS,
    PROVIDERS,
    api_base,
    lookup_models,
)
from hh_applicant_tool.utils.resume_contexts import load_contexts, validate_contexts
from hh_applicant_tool.utils.chat_schedule import (
    DEFAULT_CHAT_SETTINGS,
    Plan,
    allowed_time,
    validate_chat_settings,
)
from hh_applicant_tool.utils.har_import import import_har_to_account

ASSETS = Path(__file__).resolve().parent
FROZEN = getattr(sys, "frozen", False)
PORTABLE = sys.platform == "win32" and (ASSETS / "portable.flag").is_file()
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")
ROOT = ASSETS
if FROZEN or PORTABLE:
    from platformdirs import user_data_path

    ROOT = user_data_path("Otklik", appauthor=False)
    if "--worker" not in sys.argv:
        ROOT.mkdir(parents=True, exist_ok=True)
        for directory in (ASSETS / "profiles").iterdir():
            if directory.is_dir() and not (ROOT / "profiles" / directory.name).exists():
                shutil.copytree(directory, ROOT / "profiles" / directory.name)


def create_profile(name, label):
    if (
        not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name)
        or name in {"default", "con", "prn", "aux", "nul"}
        or re.fullmatch(r"(com|lpt)[0-9]", name)
    ):
        raise ValueError(
            "ID профиля — до 32 строчных латинских букв, цифр и дефисов. Начните с буквы."
        )
    if not label.strip() or len(label) > 60 or len(label.splitlines()) != 1:
        raise ValueError("Укажите название до 60 символов")
    folder = ROOT / "profiles" / name
    if folder.exists() or (ACCOUNTS / name).exists():
        raise ValueError("Профиль или аккаунт с таким ID уже существует")
    template = read(ASSETS / "templates/profile.env")
    content = template.replace("ACCOUNT=personal", "ACCOUNT=" + name).replace(
        "PROFILE_LABEL='Мой профиль'", "PROFILE_LABEL=" + shlex.quote(label.strip())
    )
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / "settings.env", content)


ACCOUNTS = (
    Path(
        os.getenv("HH_ACCOUNTS_DIR")
        or os.getenv("HH_CONFIG_DIR")
        or Path.home() / ".hh-applicant-tool-local"
    )
    .expanduser()
    .resolve()
)
DEFAULTS = DEFAULT_CHAT_SETTINGS | dict(
    SEARCH_FIELD="",
    SEARCH_AREA="",
    RESUME_ID="",
    APPLY_INTERVAL="0",
    USE_AI="true",
    SKIP_TESTS="false",
    FORCE_COVER_LETTER="true",
    REPLY_CHATS_AFTER_APPLY="false",
    DRY_RUN="false",
    BASE_SYSTEM_PROMPT="",
    MESSAGE_PROMPT="",
    AI_FILTER="false",
)
SECTIONS = "default cover_letter test_solver vacancy_filter reply_chat reply_chat_options captcha".split()
FIELDS = "model base_url system_prompt temperature max_completion_tokens delay enabled rate_limit timeout connect_timeout".split()
GENERAL = (
    "browser_client_id base_url cover_letter static_cover_letter captcha_only_ai cover_letter_prompt "
    "test_choice_prompt test_text_prompt reply_chat_user_prompt reply_chat_options_prompt "
    "reply_chat_farewell_message telegram_personal_account github_profile_url ai_filter_prompt"
).split()
TOKEN = secrets.token_urlsafe()
LOGIN_MODES = ("authorize", "setup-login", "browser-login")
CHECK_MODES = ("saved-login", "whoami")


def login_status(directory):
    try:
        info = json.loads(read(directory / "token.json") or "{}")
        present = bool(info.get("token", {}).get("access_token"))
        browser = bool(info.get("browser_login"))
        saved = info.get("cookies_saved") is True
    except (ValueError, AttributeError, OSError):
        present = browser = saved = False
    return dict(
        cookiesSaved=saved and (directory / "cookies.txt").is_file(),
        token=present,
        browserLogin=browser,
        cookieFile=(directory / "cookies.txt").is_file(),
    )


def read(path):
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write(path, content):
    if read(path) == content and path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        dir=path.parent, mode="w", encoding="utf-8", delete=False
    ) as f:
        f.write(content)
    os.replace(f.name, path)


def profiles():
    return {
        p.parent.name: p.parent
        for p in sorted((ROOT / "profiles").glob("*/settings.env"))
    }


def public_config(config):
    general = {k: v for k, v in config.get("general", {}).items() if k in GENERAL}
    ai = {
        name: {k: v for k, v in values.items() if k in FIELDS}
        for name, values in config.get("openai", {}).items()
        if name in SECTIONS
    }
    return dict(general=general, openai=ai)


def clean_key(key):
    key = key.strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise ValueError(
            "Проверьте ключ API. Вставьте только ключ без пробелов и заголовка Bearer."
        )
    return key


def section_url(ai, name):
    return api_base(
        ai.get(name, {}).get("base_url") or ai.get("default", {}).get("base_url", "")
    )


def account_snapshot(directory):
    try:
        snapshot = json.loads(read(directory / "account-summary.json") or "{}")
        if isinstance(snapshot, dict) and isinstance(snapshot.get("name"), str):
            return snapshot
    except (ValueError, OSError):
        pass
    return {}


def profile_catalog():
    catalog = {}
    for name, folder in profiles().items():
        fields = {
            k: v
            for k, v in dict(
                x.split("=", 1)
                for x in shlex.split(read(folder / "settings.env"), comments=True)
            ).items()
            if k in ("PROFILE_LABEL", "ACCOUNT")
        }
        account = fields.get("ACCOUNT", "")
        if re.fullmatch(r"[\w-]+", account):
            directory = ACCOUNTS if account == "default" else ACCOUNTS / account
            fields["hhName"] = account_snapshot(directory).get("name", "")
        catalog[name] = fields
    return catalog


class Profile:
    def __init__(self, name):
        self.path = profiles()[name]
        self.env = self.path / "settings.env"
        self.original = read(self.env)
        self.settings = DEFAULTS | dict(
            x.split("=", 1) for x in shlex.split(self.original, comments=True)
        )
        self.account = self.settings["ACCOUNT"]
        if not re.fullmatch(r"[\w-]+", self.account):
            raise ValueError("Недопустимый аккаунт")
        self.directory = (
            ACCOUNTS if self.account == "default" else ACCOUNTS / self.account
        )
        self.config_path = self.directory / "config.toml"
        self.context = self.directory / "candidate-context.txt"
        self.notes_path = self.directory / "resume-contexts.json"
        self.notes = load_contexts(self.notes_path)
        self.import_id = None
        self.letter = self.path / "letter.txt"
        seed = ASSETS / "transfer" / self.account
        self.config = tomllib.loads(
            read(
                self.config_path if self.config_path.exists() else seed / "config.toml"
            )
        )
        self.bio = read(
            self.context if self.context.exists() else seed / "candidate-context.txt"
        )
        self.revision = hashlib.sha256(
            repr(
                (self.original, self.config, self.bio, self.notes, read(self.letter))
            ).encode()
        ).hexdigest()

    def data(self):
        return dict(
            providers=PROVIDERS,
            profiles=list(profiles()),
            catalog=profile_catalog(),
            applicant=account_snapshot(self.directory),
            settings=self.settings.copy(),
            context=self.bio,
            contexts=deepcopy(self.notes),
            letter=read(self.letter),
            config=public_config(self.config),
            keys={
                k: bool(self.config.get("openai", {}).get(k, {}).get("api_key"))
                for k in SECTIONS
            },
            revision=self.revision,
            **login_status(self.directory),
        )

    def save(self, data):
        if self.revision != data["revision"]:
            raise ValueError("Настройки изменились. Обновите страницу.")
        new = self.settings | data["settings"]
        if new.keys() != self.settings.keys() or new["ACCOUNT"] != self.account:
            raise ValueError("Проверьте профиль")
        for key in ("MAX_RESPONSES", "TOTAL_PAGES", "PER_PAGE", "APPLY_INTERVAL"):
            if not re.fullmatch("[0-9]{1,6}", new[key]) or (
                key != "APPLY_INTERVAL" and not int(new[key])
            ):
                raise ValueError("Проверьте " + key)
        if int(new["PER_PAGE"]) > 100:
            raise ValueError("На странице может быть не более 100 вакансий")
        if any(x.startswith("-") for x in new["SEARCH_FIELD"].split()):
            raise ValueError("Проверьте поля поиска")
        if new["SEARCH_AREA"].strip() and not all(
            s.isdigit() for s in new["SEARCH_AREA"].split()
        ):
            raise ValueError("Укажите ID регионов через пробел")
        validate_chat_settings(new)
        config = deepcopy(self.config)
        for key, value in data["config"]["general"].items():
            if key in GENERAL:
                if value == "":
                    config.get("general", {}).pop(key, None)
                else:
                    config.setdefault("general", {})[key] = value
        for name, values in data["config"]["openai"].items():
            if name not in SECTIONS:
                continue
            current = config.get("openai", {}).get(name, {})
            for k, v in values.items():
                if k in FIELDS:
                    if v == "":
                        current.pop(k, None)
                    else:
                        current[k] = v
            if current.get("base_url"):
                current["base_url"] = api_base(current["base_url"])
            if current.get("model"):
                current["model"] = current["model"].strip()
            key = data["keys"].get(name, "")
            if key:
                current["api_key"] = clean_key(key)
            elif key is None:
                current.pop("api_key", None)
            if current:
                config.setdefault("openai", {})[name] = current
        previous = self.config.get("openai", {})
        updated = config.get("openai", {})
        for name in SECTIONS:
            if (
                previous.get(name, {}).get("api_key")
                and not data["keys"].get(name)
                and data["keys"].get(name, "") is not None
            ):
                if section_url(previous, name) != section_url(updated, name):
                    raise ValueError(
                        f"Адрес API изменился ({name}). Введите ключ нового провайдера или удалите сохранённый ключ."
                    )
        notes = validate_contexts(data.get("contexts", self.notes))
        content = self.original
        for k, v in new.items():
            if v == self.settings[k]:
                continue
            if "\n" in v or "\r" in v:
                raise ValueError("Одна строка для " + k)
            line = k + "=" + shlex.quote(v)
            content, n = re.subn(
                "^" + re.escape(k) + "=.*$", lambda _: line, content, flags=re.M
            )
            if not n:
                content += "\n" + line + "\n"
        if (
            tomllib.loads(read(self.config_path)) != config
            or not self.config_path.exists()
        ):
            write(self.config_path, tomli_w.dumps(config, multiline_strings=True))
        if notes != self.notes:
            write(self.notes_path, json.dumps(notes, ensure_ascii=False))
        write(self.context, data["context"])
        if self.letter.exists() or data["letter"]:
            write(self.letter, data["letter"])
        write(self.env, content)

    def commands(self, mode):
        s = self.settings
        base = [
            sys.executable,
            "-u",
            "-m",
            "hh_applicant_tool",
            "-c",
            str(ACCOUNTS),
            "--profile",
            "." if self.account == "default" else self.account,
        ]
        check = base + ["whoami", "--applicant-only"]
        if mode == "browser-login":
            if not self.config.get("general", {}).get("browser_client_id", "").strip():
                raise ValueError("Укажите Client ID вашего приложения HH")
            return [base + ["browser-login"], check]
        if mode in CHECK_MODES:
            return [check]
        if mode in ("context-list", "list-resumes"):
            return [base + ["list-resumes"]]
        if mode in ("authorize", "setup-login"):
            return [base + ["authorize"], check]
        if (
            mode in ("send", "chat", "scheduled", "chat-preview")
            and login_status(self.directory)["browserLogin"]
        ):
            raise ValueError(
                "Для отправки и чатов нужен вход по коду в приложении. Браузерный вход даёт только доступ к API."
            )
        if mode == "resume-context":
            self.import_id = self.import_id or s["RESUME_ID"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", self.import_id):
                raise ValueError("Выберите опубликованное резюме")
            return [base + ["list-resumes", "--context-for", self.import_id]]
        if mode in ("chat", "chat-preview", "scheduled"):
            if not s["RESUME_ID"].strip() or s["RESUME_ID"].startswith("-"):
                raise ValueError("Выберите одно резюме на вкладке «Поиск»")
            validate_chat_settings(s)
            if mode != "chat-preview" and s["DRY_RUN"] == "true":
                raise ValueError("Разрешена только проверка")
            if s["USE_AI"] == "true" and not self.config.get("openai"):
                raise ValueError("Настройте ИИ и ключи либо отключите ИИ")
            args = base + [
                "-v",
                "--use-ai" if s["USE_AI"] == "true" else "--no-use-ai",
                "reply-chats",
                "--no-loop",
                "--incoming-only",
                "--resume-id",
                s["RESUME_ID"],
                "--max-replies",
                s["CHAT_LIMIT"],
            ]
            if s["CHAT_BOTS_ONLY"] == "true":
                args.append("--reply-chat-bots-only")
            if mode == "chat-preview":
                args.append("--dry-run")
            return [args]
        if mode not in ("preview", "send"):
            raise ValueError("Неизвестная команда")
        if not s["SEARCH_QUERY"].strip():
            raise ValueError("Введите запрос на вкладке «Поиск»")
        if s["USE_AI"] == "true" and not self.config.get("openai"):
            raise ValueError("Настройте ИИ и ключи либо отключите ИИ")
        base.append("-v")
        base.append("--use-ai" if s["USE_AI"] == "true" else "--no-use-ai")
        args = base + [
            "apply-vacancies",
            "--search",
            s["SEARCH_QUERY"],
            "--per-page",
            s["PER_PAGE"],
            "--total-pages",
            s["TOTAL_PAGES"],
            "--max-responses",
            s["MAX_RESPONSES"],
        ]
        for k in ("FORCE_COVER_LETTER", "SKIP_TESTS", "AI_FILTER"):
            args.append(
                ("--" if s[k] == "true" else "--no-") + k.lower().replace("_", "-")
            )
        if s["RESUME_ID"]:
            args += ["--resume-id", s["RESUME_ID"]]
        for k, opt in (("SEARCH_AREA", "--area"), ("SEARCH_FIELD", "--search-field")):
            if s[k].strip():
                args += [opt, *s[k].split()]
        if mode == "preview" or s["DRY_RUN"] == "true":
            return [args + ["--dry-run"]]
        if s["REPLY_CHATS_AFTER_APPLY"] == "true":
            return [args, self.commands("chat")[0]]
        return [args]


class Job:
    prompt = None
    draft_resume = None
    resumes = None
    context_draft = None
    started = None
    ended = None
    running = False
    child = None
    label = "Нет активных запусков"
    logged_in = False
    auth_status = None
    applicant = None

    def __init__(self):
        self.lines = deque(maxlen=300)
        self.events = deque(maxlen=50)
        self.lock = threading.Lock()

    def announce(self, owner, text, kind="info"):
        self.lines.append(f"{time.strftime('%H:%M:%S')} · {owner} · {text}")
        self.events.append(
            dict(id=secrets.token_hex(8), owner=owner, text=text, kind=kind)
        )

    def report(self):
        count = ""
        if self.mode == "send":
            count = f"Отправлено откликов: {self.applied}"
        if self.mode in ("chat", "scheduled"):
            count = f"Отправлено сообщений: {self.replies}"
        suffix = " · " + count if count else ""
        if self.cancel:
            self.announce(
                self.owner, "Выполнение операции прервано" + suffix, "warning"
            )
        elif not self.success:
            if self.mode in LOGIN_MODES + CHECK_MODES:
                reason = (
                    "Не удалось загрузить резюме"
                    if self.logged_in
                    else "Вход не подтверждён. Проверьте сеть или войдите заново"
                    if self.mode in CHECK_MODES
                    else "Не удалось войти в аккаунт"
                )
            else:
                reason = self.operation + " · ошибка. Подробности в журнале"
            self.announce(self.owner, reason + suffix, "error")
        else:
            messages = {
                "preview": "Проверка завершена без отправки откликов",
                "chat-preview": "Проверка чатов завершена без отправки",
                "authorize": "Вход выполнен",
                "whoami": f"Вход подтверждён · опубликованных резюме: {len(self.resumes or [])}",
                "resume-context": "Черновик контекста готов",
            }
            text = count or messages.get(
                self.mode, f"Опубликованных резюме: {len(self.resumes or [])}"
            )
            self.announce(
                self.owner,
                text,
                "success" if not count or self.applied or self.replies else "info",
            )

    pending = False
    mode = ""
    applied = 0
    replies = 0

    @staticmethod
    def validate_ai(p):
        if p.settings["USE_AI"] != "true":
            return
        ai = p.config.get("openai", {})
        default = ai.get("default", {})
        if not any(v.get("base_url") for v in ai.values()):
            raise ValueError(
                "Выберите провайдера на вкладке «ИИ и ключи» или отключите ИИ."
            )
        if not any(v.get("model", "").strip() for v in ai.values()):
            raise ValueError("Укажите модель на вкладке «ИИ и ключи» или отключите ИИ.")
        for name, section in ai.items():
            if name not in SECTIONS or section.get("enabled") is False:
                continue
            url = section_url(ai, name)
            inherited = url == section_url(ai, "default") and default.get("api_key")
            if url in CLOUD_APIS and not (section.get("api_key") or inherited):
                raise ValueError(
                    f"Добавьте ключ API ({name}) на вкладке «ИИ и ключи» или отключите ИИ."
                )

    def start(self, p, mode, since=0):
        commands = p.commands(mode)
        if mode not in (
            "authorize",
            "whoami",
            "list-resumes",
            "setup-login",
            "browser-login",
            "saved-login",
            "context-list",
            "resume-context",
        ):
            self.validate_ai(p)
        self.after = p if mode == "send" and len(commands) > 1 else None
        if self.after:
            now = time.time()
            Plan.create(p, now, now)
            commands = commands[:1]
        if mode == "scheduled":
            commands[0].extend(["--since", str(since)])
        self.auth_status = None
        self.applicant = None
        self.auth_directory = p.directory
        self.mode = mode
        self.draft_resume = p.import_id if mode == "resume-context" else None
        self.applied = self.replies = 0
        self.pending = True
        self.success = False
        self.wall_start = time.time()
        env = dict(
            os.environ,
            PYTHONIOENCODING="utf-8",
            HH_PROFILE_CONTEXT="1",
            HH_PROFILE_SYSTEM=p.settings["BASE_SYSTEM_PROMPT"],
            HH_PROFILE_MESSAGE=p.settings["MESSAGE_PROMPT"],
            HH_PROFILE_INTERVAL=p.settings["APPLY_INTERVAL"],
        )
        env.pop("HH_COVER_LETTER_FILE", None)
        if read(p.letter).strip():
            env["HH_COVER_LETTER_FILE"] = str(p.letter)
        keys = [
            v["api_key"]
            for v in p.config.get("openai", {}).values()
            if v.get("api_key")
        ]
        self.logged_in = False
        self.prompt = self.resumes = self.context_draft = self.ended = None
        self.started = time.monotonic()
        self.owner = p.path.name
        self.marker = secrets.token_hex(16)
        env["PANEL_MARKER"] = self.marker
        labels = {
            "preview": "Проверка",
            "chat-preview": "Черновики ответов",
            "chat": "Ответы в чатах",
            "scheduled": "Чаты по расписанию",
            "send": "Рассылка",
            "authorize": "Вход",
            "setup-login": "Вход и загрузка резюме",
            "browser-login": "Вход через браузер",
            "saved-login": "Проверка входа и загрузка резюме",
            "context-list": "Выбор резюме для контекста",
            "resume-context": "Контекст из резюме",
            "list-resumes": "Резюме",
            "whoami": "Аккаунт",
        }
        self.operation = labels[mode]
        self.label = p.path.name + " · " + self.operation
        starts = {
            "send": "Началась отправка откликов",
            "chat": "Началась отправка ответов в чатах",
            "scheduled": "Запущена проверка чатов по расписанию",
        }
        self.announce(self.owner, starts.get(mode, labels[mode] + " · запуск"))
        self.running = True
        self.cancel = False
        threading.Thread(
            target=self.run, args=(commands, env, keys), daemon=True
        ).start()

    def run(self, commands, env, keys):
        try:
            for cmd in commands:
                with self.lock:
                    if self.cancel:
                        break
                    worker = (
                        [sys.executable]
                        if FROZEN
                        else [sys.executable, "-u", str(ASSETS / "panel.py")]
                    )
                    if PORTABLE:
                        worker[0] = str(Path(sys.executable).with_name("python.exe"))
                        worker[1:1] = ["-X", "utf8"]
                    env["PYTHONUNBUFFERED"] = "1"
                    self.child = subprocess.Popen(
                        worker + ["--worker", *cmd[4:]],
                        cwd=ROOT,
                        creationflags=subprocess.CREATE_NO_WINDOW
                        if sys.platform == "win32"
                        else 0,
                        env=env,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                    )
                with self.child.stdout:
                    for line in self.child.stdout:
                        if line.startswith(self.marker):
                            event = json.loads(line[len(self.marker) :])
                            self.applied += event.get("applied", 0)
                            self.replies += event.get("replied", 0)
                            if "prompt" in event:
                                self.prompt = dict(
                                    text=event["prompt"],
                                    id=secrets.token_hex(10),
                                    image=event.get("image"),
                                )
                            if "contextDraft" in event:
                                self.context_draft = event["contextDraft"]
                            if "applicant" in event:
                                self.logged_in = True
                                self.applicant = dict(
                                    event["applicant"],
                                    items=None,
                                    checked=int(time.time()),
                                )
                            if "resumeList" in event:
                                if self.applicant is None:
                                    self.applicant = account_snapshot(
                                        self.auth_directory
                                    ) or {"name": "", "id": ""}
                                self.applicant.update(
                                    items=event["resumeList"], updated=int(time.time())
                                )
                            if "resumes" in event:
                                self.resumes = event["resumes"]
                            continue
                        for key in keys:
                            line = line.replace(key, "•••")

                        self.lines.append(
                            re.sub(r"\x1b\[[0-9;]*m", "", line.rstrip()[:2000])
                        )
                self.child.stdin.close()
                code = self.child.wait()
                if code == 130:
                    self.cancel = True
                if code:
                    self.label += f" · код {code}"
                    return
                if self.mode in LOGIN_MODES + CHECK_MODES and cmd == commands[0]:
                    self.logged_in = True
                    if len(commands) > 1 and self.mode != "authorize":
                        self.announce(
                            self.owner, "Вход выполнен. Загружаем резюме", "success"
                        )
            self.success = not self.cancel
            self.label += " · завершено"
        except OSError:
            self.label += " · ошибка запуска"
        finally:
            if self.cancel:
                self.label = "Остановлено"
                self.success = False
            if self.mode in LOGIN_MODES and self.logged_in and not self.applicant:
                self.applicant = {}
            if self.applicant is not None:
                if self.applicant.get("id") and self.applicant.get("items") is None:
                    previous = account_snapshot(self.auth_directory)
                    if previous.get("id") == self.applicant["id"]:
                        self.applicant.update(
                            items=previous.get("items"), updated=previous.get("updated")
                        )
                try:
                    write(
                        self.auth_directory / "account-summary.json",
                        json.dumps(self.applicant, ensure_ascii=False),
                    )
                except OSError:
                    self.announce(
                        self.owner,
                        "Не удалось сохранить список резюме на диске",
                        "warning",
                    )
            if self.mode in LOGIN_MODES + CHECK_MODES:
                self.auth_status = login_status(self.auth_directory)
                if (
                    self.logged_in
                    and self.mode in ("authorize", "setup-login")
                    and self.auth_status["token"]
                    and not self.auth_status["cookiesSaved"]
                ):
                    self.announce(
                        self.owner,
                        "Сохранение cookies не подтверждено. Проверьте папку аккаунта.",
                        "warning",
                    )
            self.report()
            self.ended = time.monotonic()
            self.prompt = None
            self.running = False

    def answer(self, data):
        with self.lock:
            if not self.running or not self.prompt or data["id"] != self.prompt["id"]:
                raise ValueError("Этот запрос уже закрыт")
            value = data["value"].strip()
            if not value or "\n" in value or "\r" in value:
                raise ValueError("Введите ответ в одну строку")
            self.child.stdin.write(value + "\n")
            self.child.stdin.flush()
            self.prompt = None

    def stop(self):
        with self.lock:
            self.cancel = True
            if self.child and self.child.poll() is None:
                self.child.terminate()


job = Job()


class Scheduler:
    """The HTTP server serializes timer ticks, manual requests and completions."""

    def __init__(self, worker):
        self.job = worker
        self.plans = {}

    def arm(self, p, now, since):
        if p.settings["DRY_RUN"] == "true":
            raise ValueError("Для запуска расписания отключите «Только проверка»")
        p.commands("chat")
        self.job.validate_ai(p)
        plan = Plan.create(p, now, since)
        self.plans[plan.name] = plan
        self.job.announce(plan.name, "Расписание запущено", "success")

    def finish(self, now):
        j = self.job
        if j.running or not j.pending:
            return
        j.pending = False
        if j.mode == "scheduled":
            plan = self.plans.get(j.owner)
            if plan is not None:
                plan.complete(now, j.replies, j.success)
                if plan.paused and not j.cancel:
                    j.announce(plan.name, "Расписание на паузе после ошибок", "warning")
                if j.cancel:
                    plan.paused = True
        elif j.after and j.success:
            if j.applied:
                try:
                    self.arm(j.after, now, j.wall_start)
                except ValueError as exc:
                    j.announce(
                        j.after.path.name, f"Расписание не запущено: {exc}", "error"
                    )
            else:
                j.announce(
                    j.after.path.name,
                    "Нет отправленных откликов. Расписание не запущено.",
                    "warning",
                )

    def control(self, name, action, now):
        plan = self.plans.get(name)
        if not plan:
            raise ValueError("Расписание уже завершено")
        active = (
            self.job.running and self.job.mode == "scheduled" and self.job.owner == name
        )
        if action in ("stop", "pause", "expired"):
            if active:
                self.job.stop()
            if action in ("stop", "expired"):
                del self.plans[name]
            else:
                plan.paused = True
        elif action in ("resume", "now"):
            if active:
                raise ValueError("Проверка ещё выполняется")
            if Profile(name).revision != plan.revision:
                raise ValueError("Настройки изменились. Запустите расписание заново.")
            if action == "now" and allowed_time(plan.settings, now) > now:
                raise ValueError("Сейчас вне рабочих часов")
            plan.due = allowed_time(plan.settings, now)
            plan.paused = False
            plan.failures = 0
            plan.note = ""
        else:
            raise ValueError("Неизвестное действие")

        self.job.announce(
            name,
            {
                "pause": "Расписание приостановлено",
                "stop": "Расписание выключено",
                "expired": "Срок расписания истёк",
                "resume": "Расписание возобновлено",
                "now": "Проверка поставлена в очередь",
            }[action],
        )

    def tick(self, now):
        self.finish(now)
        for plan in sorted(self.plans.values(), key=lambda p: p.due):
            if plan.expires and now >= plan.expires:
                self.control(plan.name, "expired", now)
                continue
            if self.job.running or plan.paused or now < plan.due:
                continue
            plan.due = allowed_time(plan.settings, now)
            if plan.due > now:
                continue
            try:
                p = Profile(plan.name)
                if plan.revision != p.revision:
                    raise ValueError(
                        "Настройки изменились. Запустите расписание заново."
                    )
                self.job.start(p, "scheduled", since=plan.since)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                plan.paused = True
                plan.note = str(exc)
                self.job.announce(
                    plan.name,
                    "Расписание приостановлено. Проверьте настройки",
                    "warning",
                )


scheduler = Scheduler(job)


class Catalog:
    """One bounded lookup independent of timers and CLI jobs."""

    active = False
    ticket = None
    result = None

    def start(self, p, d):
        if self.active:
            raise ValueError("Дождитесь загрузки текущего списка моделей")
        if p.revision != d["revision"]:
            raise ValueError("Настройки изменились. Обновите профиль.")
        url = api_base(d["url"])
        if not url:
            raise ValueError("Выберите провайдера или введите адрес API")
        key = d.get("key", "")
        if key is not None:
            if key:
                key = clean_key(key)
            else:
                ai = p.config.get("openai", {})
                if url == section_url(ai, "default"):
                    key = ai.get("default", {}).get("api_key", "")
        self.ticket = secrets.token_urlsafe()
        self.result = None
        self.active = True
        threading.Thread(target=self.fetch, args=(url, key), daemon=True).start()
        return self.ticket

    def fetch(self, url, key):
        try:
            self.result = dict(models=lookup_models(url, key))
        except ValueError as exc:
            self.result = dict(error=str(exc))
        except Exception:
            self.result = dict(
                error="Не удалось загрузить список. Введите модель вручную."
            )
        finally:
            self.active = False


catalog = Catalog()


class PanelServer(HTTPServer):
    desktop = False
    dirty = False
    stopping = False

    def get_request(self):
        connection, address = super().get_request()
        # A speculative or incomplete webview request must not block shutdown.
        connection.settimeout(2)
        return connection, address

    def service_actions(self):
        if not self.stopping:
            scheduler.tick(time.time())


class Handler(BaseHTTPRequestHandler):
    def respond(self, body, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body.encode())

    def log_request(self, *args):
        pass

    def do_GET(self):
        if self.headers.get("Host") != self.server.address:
            return self.send_error(404)
        if self.path in ("/panel.css", "/panel.js"):
            return self.respond(
                read(ASSETS / self.path[1:]),
                "text/css" if self.path.endswith(".css") else "text/javascript",
            )
        if self.path != "/":
            return self.send_error(404)
        self.respond(
            read(ASSETS / "panel.html")
            .replace("__TOKEN__", TOKEN)
            .replace("__DESKTOP__", "1" if self.server.desktop else "0"),
            "text/html",
        )

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.address
            or self.headers.get("X-Panel") != TOKEN
            or self.headers.get("Origin") != "http://" + self.server.address
        ):
            return self.send_error(403)
        try:
            size = int(self.headers["Content-Length"])
            limit = 50000000 if self.path == "/import-har" else 2000000
            if not 0 < size < limit:
                return self.send_error(413)
            d = json.loads(self.rfile.read(size))
            if self.server.stopping:
                return self.send_error(503)
            if self.path == "/dirty":
                self.server.dirty = d["dirty"] is True
                return self.respond("{}")
            scheduler.finish(time.time())
            if self.path == "/sync-account":
                if job.running:
                    raise ValueError("Дождитесь завершения текущей задачи")
                p = Profile(d["name"])
                job.start(p, "whoami")
                return self.respond("{}")
            if self.path == "/models":
                ticket = catalog.start(Profile(d["name"]), d)
                return self.respond(json.dumps(dict(ticket=ticket)))
            if self.path == "/models-result":
                if not catalog.ticket or d.get("ticket") != catalog.ticket:
                    raise ValueError("Запрос устарел. Загрузите модели ещё раз.")
                return self.respond(json.dumps(catalog.result or dict(wait=True)))
            if self.path == "/timer":
                scheduler.control(d["name"], d["action"], time.time())
                return self.respond("{}")
            prefs_file = ACCOUNTS / "panel-preferences.json"
            if self.path == "/create":
                create_profile(d["name"], d["label"])
                return self.respond("{}")
            if self.path == "/preferences":
                if d.get("profile") not in profiles():
                    raise ValueError("Выберите профиль")
                write(
                    prefs_file,
                    json.dumps({"profile": d["profile"], "dark": bool(d["dark"])}),
                )
                return self.respond("{}")
            if self.path == "/stop":
                job.stop()
            if self.path == "/answer":
                job.answer(d)
            if self.path in ("/status", "/stop", "/answer"):
                result = dict(
                    running=job.running,
                    plans=[p.status() for p in scheduler.plans.values()],
                    mode=job.mode,
                    applied=job.applied,
                    replies=job.replies,
                    label=job.label,
                    lines=list(job.lines.copy()),
                    events=list(job.events.copy()),
                    loggedIn=job.logged_in,
                    authStatus=job.auth_status,
                    applicant=job.applicant,
                    prompt=job.prompt,
                    resumes=job.resumes,
                    contextDraft=job.context_draft,
                    draftResume=job.draft_resume,
                    success=getattr(job, "success", False),
                    owner=getattr(job, "owner", None),
                    run=job.started,
                    seconds=int((job.ended or time.monotonic()) - job.started)
                    if job.started
                    else 0,
                )
            else:
                prefs = json.loads(read(prefs_file) or "{}")
                name = d.get("name") or prefs.get("profile")
                if name not in profiles():
                    if self.path == "/save":
                        raise ValueError("Профиль больше не доступен")
                    name = next(iter(profiles()))
                p = Profile(name)
                if self.path == "/import-har":
                    if job.running:
                        raise ValueError("Сначала остановите текущую задачу")
                    summary = import_har_to_account(d.get("har") or "", ACCOUNTS / p.account)
                    result = dict(**p.data(), **summary)
                    return self.respond(json.dumps(result))
                if self.path == "/save":
                    if job.running:
                        raise ValueError("Сначала остановите текущую задачу")
                    mode = d.get("mode")
                    if mode not in (
                        "",
                        "preview",
                        "send",
                        "chat-preview",
                        "chat",
                        "arm",
                        "authorize",
                        "setup-login",
                        "browser-login",
                        "saved-login",
                        "context-list",
                        "resume-context",
                        "whoami",
                        "list-resumes",
                    ):
                        raise ValueError("Неизвестная команда")
                    if (
                        mode in ("send", "arm", "chat")
                        and d.get("confirmed") is not True
                    ):
                        raise ValueError("Требуется подтверждение")
                    p.save(d)
                    p = Profile(name)
                    p.import_id = d.get("importId") or p.settings["RESUME_ID"]
                    if (
                        mode in LOGIN_MODES + ("send",)
                        or p.settings["DRY_RUN"] == "true"
                    ):
                        if scheduler.plans.pop(name, None):
                            job.announce(
                                name, "Предыдущее расписание выключено", "warning"
                            )
                    for plan in scheduler.plans.values():
                        if plan.settings["ACCOUNT"] == p.account and (
                            mode in LOGIN_MODES
                            or Profile(plan.name).revision != plan.revision
                        ):
                            if not plan.paused:
                                job.announce(
                                    plan.name,
                                    "Расписание на паузе из-за изменения настроек или входа",
                                    "warning",
                                )
                            plan.paused = True
                            plan.note = "Изменены настройки или вход. Запустите расписание заново."
                    if not mode:
                        job.announce(name, "Настройки сохранены", "success")
                    if mode:
                        try:
                            if mode == "arm":
                                now = time.time()
                                scheduler.arm(p, now, now)
                            else:
                                job.start(p, mode)
                        except ValueError as exc:
                            job.announce(name, str(exc), "error")
                            self.respond(
                                json.dumps(dict(**p.data(), launchError=str(exc)))
                            )
                            return
                result = dict(**p.data(), selected=name, dark=prefs.get("dark"))
            self.respond(json.dumps(result))
        except (KeyError, ValueError, OSError, TypeError) as e:
            self.respond(json.dumps(dict(error=str(e))), status=400)


def worker():
    from hh_applicant_tool.main import main

    sys.stdout.reconfigure(line_buffering=True)
    return main(sys.argv[2:])


def configure_close(window, server):
    def closing():
        # Both Cocoa and WinForms run this synchronously on the UI thread.
        # Let the backend display its native prompt after this callback returns.
        window.confirm_close = bool(server.dirty or job.running or scheduler.plans)

    window.events.closing += closing


def serve():
    with PanelServer(("127.0.0.1", 0), Handler) as server:
        server.address = "127.0.0.1:" + str(server.server_port)
        url = "http://" + server.address
        try:
            if FROZEN or "--desktop" in sys.argv:
                thread = None
                try:
                    import webview

                    window = webview.create_window(
                        "Отклик",
                        url,
                        width=1320,
                        height=880,
                        min_size=(920, 680),
                        background_color="#f5f7f8",
                        localization={
                            "global.quit": "Выйти",
                            "global.cancel": "Отмена",
                            "global.quitConfirmation": "Закрыть «Отклик»? Активные задачи и расписания остановятся, несохранённые изменения пропадут.",
                        },
                    )
                    configure_close(window, server)
                    server.desktop = True
                    thread = threading.Thread(
                        target=server.serve_forever, args=(0.1,), daemon=True
                    )
                    thread.start()
                    webview.start()
                except Exception:
                    import traceback

                    write(ROOT / "desktop-error.log", traceback.format_exc())
                    server.desktop = False
                    webbrowser.open(url)
                    if thread and thread.is_alive():
                        thread.join()
                    else:
                        server.serve_forever()
                else:
                    server.stopping = True
                    job.stop()
                    threading.Thread(target=server.shutdown, daemon=True).start()
            else:
                print(url, flush=True)
                webbrowser.open(url)
                server.serve_forever()
        finally:
            job.stop()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        sys.exit(worker())
    if not profiles():
        write(
            ROOT / "profiles/personal/settings.env",
            read(ASSETS / "templates/profile.env"),
        )
    serve()
