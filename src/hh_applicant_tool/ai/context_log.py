from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any

logger = logging.getLogger(__name__)


def resolve_ai_context_log_path(config_path: Path) -> Path:
    """Account dir by default; override with HH_AI_CONTEXT_LOG (e.g. profiles/<name>/)."""
    custom = os.getenv("HH_AI_CONTEXT_LOG")
    if custom:
        return Path(custom).expanduser().resolve()
    return (config_path / "ai-context.json").resolve()


@dataclass
class AIContextLogger:
    """Persists AI requests and answers in one protected JSON file."""

    path: Path
    _lock: Lock = field(default_factory=Lock, init=False, repr=False)

    def record(
        self,
        *,
        purpose: str,
        event_type: str,
        model: str | None,
        system_prompt: str | None,
        user_content: str | None,
        response: str | None,
        duration_ms: int,
        metadata: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> None:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "purpose": purpose,
            "event_type": event_type,
            "model": model,
            "system_prompt": system_prompt,
            "user_content": user_content,
            "response": response,
            "duration_ms": duration_ms,
            "error": error,
            "metadata": metadata or {},
        }

        try:
            with self._lock:
                entries = self._read_entries()
                entries.append(entry)
                self._write_entries(entries)
        except (OSError, TypeError, ValueError) as exc:
            # Audit logging must not interrupt an application or an AI request.
            logger.warning("Could not save AI context log: %s", exc)

    def _read_entries(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []

        with self.path.open(encoding="utf-8") as file:
            entries = json.load(file)
        if not isinstance(entries, list):
            raise ValueError("AI context log must be a JSON array")
        return entries

    def _write_entries(self, entries: list[dict[str, Any]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            prefix=f".{self.path.name}.",
            suffix=".tmp",
            dir=self.path.parent,
            text=True,
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(entries, file, ensure_ascii=False, indent=2)
                file.write("\n")
                file.flush()
                os.fsync(file.fileno())
            os.chmod(temp_path, 0o600)
            os.replace(temp_path, self.path)
            os.chmod(self.path, 0o600)
        except BaseException:
            Path(temp_path).unlink(missing_ok=True)
            raise
