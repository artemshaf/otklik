"""Small helpers shared by the desktop panel and its CLI worker."""

import json
from urllib.parse import urlsplit

import requests

PROVIDERS = {
    "OpenAI": "https://api.openai.com/v1",
    "Gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "DeepSeek": "https://api.deepseek.com/v1",
    "Ollama": "http://localhost:11434/v1",
}
CLOUD_APIS = {PROVIDERS[name] for name in ("OpenAI", "Gemini", "DeepSeek")}


def api_base(value):
    """The chat client appends /chat/completions itself."""
    url = value.strip().rstrip("/")
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise ValueError("Проверьте адрес и порт API") from None
    local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
    if (
        not parts.hostname
        or parts.username is not None
        or parts.query
        or parts.fragment
        or port == 0
        or "\\" in url
        or any(c.isspace() for c in url)
        or not (parts.scheme == "https" or (local and parts.scheme == "http"))
    ):
        raise ValueError(
            "Укажите HTTPS-адрес API без ключа и параметров. HTTP доступен для localhost."
        )
    for suffix in ("/chat/completions", "/models"):
        if url.endswith(suffix):
            return url[: -len(suffix)].rstrip("/")
    return url


def lookup_models(url, key):
    """Never include provider payloads, headers or errors in status messages."""
    base = api_base(url)
    if not base:
        raise ValueError("Сначала выберите провайдера или укажите адрес API")
    if base in CLOUD_APIS and not key:
        raise ValueError("Сначала введите ключ выбранного провайдера")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        with requests.get(
            base + "/models",
            headers=headers,
            timeout=(4, 10),
            allow_redirects=False,
            stream=True,
        ) as response:
            if response.status_code in (401, 403):
                raise ValueError(
                    "Доступ отклонён. Проверьте ключ и разрешение на просмотр моделей."
                )
            if response.status_code != 200:
                raise ValueError(
                    f"Список моделей недоступен (HTTP {response.status_code}). Укажите модель вручную."
                )

            body = bytearray()
            for chunk in response.iter_content(16384):
                body.extend(chunk)
                if len(body) > 2_000_000:
                    raise ValueError("Список слишком большой. Введите модель вручную.")
            try:
                payload = json.loads(body)
            except ValueError:
                payload = None
    except (requests.RequestException, UnicodeError):
        raise ValueError(
            "API недоступен. Проверьте адрес и подключение или укажите модель вручную."
        ) from None
    items = payload.get("data") if isinstance(payload, dict) else None
    models = (
        sorted(
            {
                m["id"]
                for m in items
                if isinstance(m, dict)
                and isinstance(m.get("id"), str)
                and 0 < len(m["id"]) <= 200
                and m["id"].isprintable()
                and (not key or key not in m["id"])
            }
        )
        if isinstance(items, list)
        else []
    )
    if not models:
        raise ValueError(
            "Провайдер не вернул список моделей. Введите ID модели вручную."
        )
    return models


def resume_context(fields):
    """Exclude direct contact, compensation and identity fields from the draft."""
    labels = {
        "resume_title": "Должность",
        "resume_city": "Город",
        "resume_total_experience": "Опыт",
        "resume_skills": "Навыки",
        "resume_work_format": "Формат работы",
        "resume_employment_form": "Занятость",
        "resume_about": "О себе",
        "resume_experience": "Предыдущие места работы",
    }
    return "\n\n".join(
        f"{label} — {fields[k].strip()}"
        for k, label in labels.items()
        if isinstance(fields.get(k), str) and fields[k].strip()
    )[:12000]
