from __future__ import annotations

import argparse
from typing import TYPE_CHECKING

from ..api.datatypes import PaginatedItems
from ..tool import BaseNamespace, BaseOperation
from ..errors import OperationError
from ..utils.onboarding import resume_context
from ..utils.panel_io import notify_panel
from ..utils.table import print_table

if TYPE_CHECKING:
    from ..api import datatypes
    from ..tool import HHApplicantTool


def panel_resumes(resumes):
    """Only public summary fields go to the dashboard, never full resume data."""
    items = []
    for resume in resumes:
        status = resume.get("status") or {}
        rid = resume.get("id")
        if not rid:
            continue
        items.append(
            {
                "id": str(rid),
                "title": resume.get("title") or "Без названия",
                "status": status.get("id") or "unknown",
                "statusName": status.get("name") or "",
                "updated": resume.get("updated_at") or "",
                "area": (resume.get("area") or {}).get("name") or "",
            }
        )
    published = [
        {"id": r["id"], "title": r["title"]}
        for r in items
        if r["status"] == "published"
    ]
    return notify_panel(resumes=published, resumeList=items)


class Namespace(BaseNamespace):
    context_for: str | None


class Operation(BaseOperation):
    """Список резюме"""

    __aliases__ = ("ls-resumes", "resumes")

    def setup_parser(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "--context-for",
            help="Подготовить черновик контекста по опубликованному резюме",
        )

    def run(self, tool: HHApplicantTool, args: Namespace) -> None:
        resumes: PaginatedItems[datatypes.Resume] = tool.get_resumes()
        if selected := getattr(args, "context_for", None):
            if not any(
                r["id"] == selected and r["status"]["id"] == "published"
                for r in resumes
            ):
                raise OperationError(
                    "Опубликованное резюме не найдено. Обновите список."
                )
            text = resume_context(tool.get_resume_placeholders(selected))
            if not text:
                raise OperationError("В резюме нет данных для заполнения контекста.")
            if not notify_panel(contextDraft=text):
                print(text)
            return
        if panel_resumes(resumes):
            print(
                f"Опубликованных резюме: {sum(r['status']['id'] == 'published' for r in resumes)}"
            )
            return

        print_table(
            headers=["ID", "Название", "Статус"],
            rows=[
                (
                    x["id"],
                    x["title"],
                    x["status"]["name"].title(),
                )
                for x in resumes
            ],
        )
