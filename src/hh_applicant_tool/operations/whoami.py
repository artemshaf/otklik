# Этот модуль можно использовать как образец для других
from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from ..api import datatypes
from ..errors import OperationError
from ..tool import BaseNamespace, BaseOperation
from ..utils.logging import logger
from ..utils.panel_io import notify_panel
from .list_resumes import panel_resumes

if TYPE_CHECKING:
    from ..tool import HHApplicantTool


class Namespace(BaseNamespace):
    pass


def fmt_plus(n: int) -> str:
    assert n >= 0
    return f"+{n}" if n else "0"


class Operation(BaseOperation):
    """Выведет текущего пользователя"""

    # Это алиасы команды
    __aliases__: list[str] = ["id"]

    def setup_parser(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--applicant-only", action="store_true")

    def run(self, tool: HHApplicantTool, args: BaseNamespace) -> None:
        api_client = tool.api_client
        result: datatypes.User = api_client.get("me")
        if getattr(args, "applicant_only", False):
            if result.get("auth_type") != "applicant":
                raise OperationError("Нужен аккаунт соискателя. Войдите заново.")
            name = " ".join(
                str(result.get(k) or "").strip() for k in ("first_name", "last_name")
            ).strip()
            name = " ".join(name.split())[:60]
            if notify_panel(
                applicant={"id": str(result.get("id") or ""), "name": name}
            ):
                panel_resumes(tool.get_resumes())
            else:
                print("Доступ к API соискателя подтверждён.")
            return
        if result.get("auth_type") != "applicant":
            logger.warning(
                "Вы вошли не как соискатель! Попробуйте авторизоваться вручную!!!"
            )
        full_name = (
            " ".join(
                filter(
                    None,
                    [
                        result.get("last_name"),
                        result.get("first_name"),
                        result.get("middle_name"),
                    ],
                )
            )
            or "Анонимный аккаунт"
        )
        counters = result.get("counters", {})
        print(
            f"🆔 {result['id']} {full_name} "
            f"[ 📄 {counters.get('resumes_count', 0)} "
            f"| 👁️ {fmt_plus(counters.get('new_resume_views', 0))} "
            f"| ✉️ {fmt_plus(counters.get('unread_negotiations', 0))} ]"
        )
