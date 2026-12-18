"""Account-scoped notes. Select by the actual resume of each application or chat."""

import json
import re
from dataclasses import replace
from os import getenv


def validate_contexts(entries):
    if not isinstance(entries, dict):
        raise ValueError("Проверьте контексты резюме")
    for rid, item in entries.items():
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]{1,256}", rid)
            or not isinstance(item, dict)
            or set(item) != {"title", "mode", "text"}
            or item["mode"] not in ("inherit", "append", "replace", "off")
            or not isinstance(item["text"], str)
            or not isinstance(item["title"], str)
        ):
            raise ValueError("Проверьте формат контекста резюме")
    return entries


def load_contexts(path):
    if not path.exists():
        return {}
    return validate_contexts(json.loads(path.read_text(encoding="utf-8")))


def resolve_context(common, entries, rid):
    item = entries.get(rid, {})
    mode = item.get("mode", "inherit")
    if mode == "off":
        return ""
    if mode == "inherit":
        return common.strip()
    text = item["text"].strip()
    if mode == "append" and text and common.strip():
        return common.strip() + "\n\nДополнение для этого резюме:\n" + text
    return text if mode == "replace" or text else common.strip()


def for_resume(tool, chat, rid):
    if chat is None or not getenv("HH_PROFILE_CONTEXT"):
        return chat
    root = tool.config_dir_path
    common = (root / "candidate-context.txt").read_text(encoding="utf-8")
    text = resolve_context(common, load_contexts(root / "resume-contexts.json"), rid)
    if not text:
        return chat
    return replace(
        chat, system_prompt=chat.system_prompt + "\nПрофиль кандидата:\n" + text
    )
