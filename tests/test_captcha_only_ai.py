from unittest.mock import Mock

from hh_applicant_tool.operations.apply_vacancies import Operation
from hh_applicant_tool.tool import BaseNamespace, HHApplicantTool


class FakeTool:
    ai_enabled = True


    def __init__(self, captcha_only, static_letter=False):
        self.config = Mock()
        self.config.get_value.side_effect = lambda name, default: default
        self.general_config = {
            "captcha_only_ai": captcha_only,
            "static_cover_letter": static_letter,
            "cover_letter": "Здравствуйте! Это общее письмо.",
        }
        self.requested_chats = []

    def ai_chat_for(self, section, **kwargs):
        self.requested_chats.append(section)
        return object()


def run_operation(monkeypatch, captcha_only, static_letter=False):
    tool = FakeTool(captcha_only, static_letter)
    args = HHApplicantTool._create_parser().parse_args(
        ["apply-vacancies", "--force-cover-letter", "--no-ai-filter"], namespace=BaseNamespace()
    )
    operation = Operation()
    monkeypatch.setattr(operation, "_apply_vacancies", lambda: None)
    operation.run(tool, args)
    return tool, operation


def test_captcha_only_keeps_static_cover_letter(monkeypatch):
    tool, operation = run_operation(monkeypatch, True)
    assert not tool.requested_chats
    assert operation._build_cover_letter({}, {}) == "Здравствуйте! Это общее письмо."


def test_default_ai_still_initializes_cover_letter_and_test_chats(monkeypatch):
    tool, _ = run_operation(monkeypatch, False)
    assert tool.requested_chats == ["openai.cover_letter", "openai.test_solver"]


def test_static_letter_can_be_used_with_ai_for_vacancy_tests(monkeypatch):
    tool, operation = run_operation(monkeypatch, False, static_letter=True)
    assert tool.requested_chats == ["openai.test_solver"]
    assert operation._build_cover_letter({}, {}) == "Здравствуйте! Это общее письмо."
    assert operation.test_ai is not None


def test_profile_letter_file_overrides_account_letter(monkeypatch, tmp_path):
    letter = tmp_path / "letter.txt"
    letter.write_text("Письмо frontend-кандидата", encoding="utf-8")
    monkeypatch.setenv("HH_COVER_LETTER_FILE", str(letter))
    _, operation = run_operation(monkeypatch, False, static_letter=True)
    assert operation._build_cover_letter({}, {}) == "Письмо frontend-кандидата"
