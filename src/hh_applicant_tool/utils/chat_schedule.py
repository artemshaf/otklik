"""Desktop chat timer. Only the server thread mutates plans."""

from dataclasses import dataclass
from datetime import datetime, timedelta

DEFAULT_CHAT_SETTINGS = dict(
    CHAT_INTERVAL="15",
    CHAT_LIMIT="5",
    CHAT_HOURS="0",
    CHAT_FROM="00:00",
    CHAT_TO="00:00",
    CHAT_BOTS_ONLY="false",
    CHAT_IMMEDIATE="false",
    CHAT_BACKLOG="false",
    CHAT_WEEKDAYS="false",
)


def validate_chat_settings(settings):
    for key, low, high, label in [
        ("CHAT_INTERVAL", 1, 1440, "Интервал в минутах"),
        ("CHAT_LIMIT", 1, 100, "Ответов за проверку"),
        ("CHAT_HOURS", 0, 720, "Срок работы в часах"),
    ]:
        value = settings[key]
        if (
            not value.isascii()
            or not value.isdigit()
            or len(value) > 4
            or not low <= int(value) <= high
        ):
            raise ValueError(f"{label} — от {low} до {high}")
    for key in ("CHAT_FROM", "CHAT_TO"):
        try:
            if (
                datetime.strptime(settings[key], "%H:%M").strftime("%H:%M")
                != settings[key]
            ):
                raise ValueError
        except ValueError:
            raise ValueError("Укажите часы работы в формате ЧЧ:ММ") from None


def allowed_time(settings, when):
    """First local time in the allowed window, including overnight windows."""
    day = datetime.fromtimestamp(when)
    start, end = settings["CHAT_FROM"], settings["CHAT_TO"]
    for _ in range(9):
        clock = day.strftime("%H:%M")
        weekend = settings["CHAT_WEEKDAYS"] == "true" and day.weekday() >= 5
        if not weekend:
            if (
                start == end
                or (start < end and start <= clock < end)
                or (start > end and (clock >= start or clock < end))
            ):
                return day.timestamp()
            if clock < start:
                hour, minute = map(int, start.split(":"))
                return day.replace(
                    hour=hour, minute=minute, second=0, microsecond=0
                ).timestamp()
        day = (day + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
    raise ValueError("Не удалось определить время проверки")


@dataclass
class Plan:
    name: str
    revision: str
    settings: dict
    since: float
    due: float
    expires: float
    paused: bool = False
    checks: int = 0
    replies: int = 0
    failures: int = 0
    last: float = 0
    note: str = ""

    @classmethod
    def create(cls, profile, now, since):
        s = profile.settings
        validate_chat_settings(s)
        hours = int(s["CHAT_HOURS"])
        first = (
            now if s["CHAT_IMMEDIATE"] == "true" else now + 60 * int(s["CHAT_INTERVAL"])
        )
        due = allowed_time(s, first)
        expires = now + 3600 * hours if hours else 0
        if expires and due >= expires:
            raise ValueError(
                "Первая проверка позже срока остановки. Увеличьте срок или включите проверку сразу."
            )
        return cls(
            profile.path.name,
            profile.revision,
            s.copy(),
            0 if s["CHAT_BACKLOG"] == "true" else since,
            due,
            expires,
        )

    def complete(self, now, replies, success):
        self.last = now
        self.checks += 1
        self.replies += replies
        self.failures = 0 if success else self.failures + 1
        self.note = "" if success else "Ошибка проверки. Подробности в журнале."
        if self.failures >= 3:
            self.paused = True
            self.note = "Три ошибки подряд. Проверьте вход и настройки."
        self.due = allowed_time(
            self.settings, now + 60 * int(self.settings["CHAT_INTERVAL"])
        )

    def status(self):
        return dict(
            name=self.name,
            due=self.due,
            expires=self.expires,
            paused=self.paused,
            checks=self.checks,
            replies=self.replies,
            last=self.last,
            note=self.note,
            interval=int(self.settings["CHAT_INTERVAL"]),
        )
