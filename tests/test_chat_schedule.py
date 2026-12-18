from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import panel
from hh_applicant_tool.operations.reply_chats import Operation, ProcessingChat
from hh_applicant_tool.tool import BaseNamespace, HHApplicantTool
from hh_applicant_tool.utils.chat_schedule import Plan, allowed_time


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(panel, "ROOT", tmp_path)
    monkeypatch.setattr(panel, "ACCOUNTS", tmp_path / "accounts")
    panel.create_profile("test", "Профиль")
    p = panel.Profile("test")
    d = p.data()
    d["keys"] = {}
    d["settings"].update(
        SEARCH_QUERY="Engineer",
        RESUME_ID="abc",
        DRY_RUN="false",
        REPLY_CHATS_AFTER_APPLY="true",
        MAX_RESPONSES="30",
    )
    p.save(d)
    return panel.Profile("test")


def test_command_contract(profile):
    apply, chat = profile.commands("send")
    assert apply[apply.index("--max-responses") + 1] == "30"
    parser = HHApplicantTool._create_parser()
    args = parser.parse_args(chat[4:], namespace=BaseNamespace())
    assert (
        args.incoming_only
        and not args.loop
        and args.resume_id == "abc"
        and not args.dry_run
    )
    profile.settings["DRY_RUN"] = "true"
    for mode in ("scheduled", "chat"):
        with pytest.raises(ValueError):
            profile.commands(mode)
    assert len(profile.commands("send")) == 1
    assert "--dry-run" in profile.commands("chat-preview")[0]
    profile.settings["RESUME_ID"] = ""
    with pytest.raises(ValueError):
        profile.commands("chat-preview")


@pytest.mark.parametrize("minutes", [15, 60, 180])
def test_first_check_after_success_and_interval(profile, minutes):
    profile.settings["CHAT_INTERVAL"] = str(minutes)
    j = panel.Job()
    j.pending = True
    j.after = profile
    j.mode = "send"
    j.success = True
    j.applied = 30
    j.wall_start = 900
    scheduler = panel.Scheduler(j)
    scheduler.finish(1000)
    plan = scheduler.plans["test"]
    assert plan.since == 900 and plan.due == 1000 + 60 * minutes
    j.start = Mock()
    scheduler.tick(plan.due - 1)
    j.start.assert_not_called()
    j.running = True
    scheduler.tick(plan.due)
    j.start.assert_not_called()
    j.running = False
    scheduler.tick(plan.due + 7200)
    j.start.assert_called_once()
    assert j.start.call_args.kwargs == {"since": 900}


@pytest.mark.parametrize("ok,count", [(False, 30), (True, 0)])
def test_no_auto_start(profile, ok, count):
    j = panel.Job()
    j.mode = "send"
    j.pending = True
    j.success = ok
    j.applied = count
    j.after = profile
    scheduler = panel.Scheduler(j)
    scheduler.finish(500)
    assert not scheduler.plans


def test_window_overnight_and_weekend(profile):
    s = profile.settings
    s.update(CHAT_FROM="09:00", CHAT_TO="18:00", CHAT_WEEKDAYS="true")
    friday = datetime(2026, 12, 18, 18)
    assert allowed_time(s, friday.timestamp()) == datetime(2026, 12, 21, 9).timestamp()
    s.update(CHAT_FROM="22:00", CHAT_TO="06:00", CHAT_WEEKDAYS="false")
    assert allowed_time(s, friday.timestamp()) == datetime(2026, 12, 18, 22).timestamp()
    night = datetime(2026, 12, 19, 3).timestamp()
    assert allowed_time(s, night) == night


def test_pause_resume_and_expiry(profile):
    j = panel.Job()
    j.start = Mock()
    scheduler = panel.Scheduler(j)
    profile.settings.update(CHAT_IMMEDIATE="true", CHAT_HOURS="1")
    scheduler.arm(profile, 100, 100)
    scheduler.control("test", "pause", 101)
    scheduler.tick(120)
    j.start.assert_not_called()
    scheduler.control("test", "resume", 200)
    scheduler.tick(200)
    j.start.assert_called_once()
    scheduler.tick(3700)
    assert not scheduler.plans


def test_profile_change_pauses_timer(profile):
    j = panel.Job()
    j.start = Mock()
    scheduler = panel.Scheduler(j)
    scheduler.arm(profile, 100, 100)
    panel.write(profile.context, "Изменено")
    scheduler.tick(1001)
    assert scheduler.plans["test"].paused
    j.start.assert_not_called()


def test_pause_after_failures(profile):
    plan = Plan.create(profile, 100, 50)
    plan.complete(120, 2, True)
    assert plan.replies == 2 and plan.due == 1020
    for i in range(3):
        plan.complete(1200 + 1000 * i, 0, False)
    assert plan.paused and plan.checks == 4


def make_chat(age=90):
    return ProcessingChat(
        chat_id=7,
        resume_id="abc",
        current_participant_id="4",
        vacancy={},
        applicant_state="",
        last_message={
            "id": 123,
            "participantId": "5",
            "text": "Hello",
            "creationTime": (
                datetime.now(timezone.utc) - timedelta(seconds=age)
            ).isoformat(),
        },
        last_is_mine=False,
        viewed_by_me=False,
    )


def operation(tmp_path, preview=False):
    op = Operation()
    op.tool = SimpleNamespace(ai_enabled=False, config_dir_path=tmp_path)
    op.incoming_only = True
    op.farewell_message = "До свидания."
    op.chat_referer = Mock(return_value="https://example.invalid")
    op.reply_chat_bots_only = False
    op.resume_id = "abc"
    op.since = 0
    op.dry_run = preview
    op._viewed_messages = set()
    op.get_quick_reply = Mock(return_value="Ответ")
    op.get_open_chat_messages = Mock(return_value=[{"id": 123}])
    for name in (
        "notify_chat_opened",
        "mark_chat_read",
        "leave_chat",
        "send_chat_message",
        "start_chat_typing",
    ):
        setattr(op, name, Mock())
    return op


def test_only_new_unanswered_incoming(tmp_path):
    op = operation(tmp_path)
    chat = make_chat()
    assert op.is_processable(chat)
    assert not op.is_processable(make_chat(2))
    op.reply_chat_bots_only = True
    assert not op.is_processable(chat)
    op.reply_chat_bots_only = False
    op.since = datetime.now().timestamp()
    assert not op.is_processable(chat)
    op.since = 0
    chat.viewed_by_me = True
    assert not op.is_processable(chat)
    chat = make_chat(4 * 86400)
    chat.last_is_mine = True
    assert not op.is_processable(chat)


def test_preview_does_not_change_remote_or_local_state(tmp_path):
    op = operation(tmp_path, True)
    op.process_chat(make_chat())
    for name in (
        "notify_chat_opened",
        "mark_chat_read",
        "leave_chat",
        "send_chat_message",
        "start_chat_typing",
    ):
        getattr(op, name).assert_not_called()
    assert not list(tmp_path.iterdir())


def test_no_duplicate_after_restart_or_uncertain_send(tmp_path):
    op = operation(tmp_path)
    op.send_chat_message.side_effect = TimeoutError
    with pytest.raises(TimeoutError):
        op.process_chat(make_chat())
    restarted = operation(tmp_path)
    restarted.process_chat(make_chat())
    restarted.send_chat_message.assert_not_called()
    new = make_chat()
    new.last_message["id"] = 124
    restarted.get_open_chat_messages.return_value = [{"id": 124}]
    restarted.process_chat(new)
    restarted.send_chat_message.assert_called_once()
    restarted.mark_chat_read.assert_called_once_with(7, 124)


def test_message_changed_while_generating(tmp_path):
    op = operation(tmp_path)
    op.get_open_chat_messages.return_value = [{"id": 124}]
    op.process_chat(make_chat())
    op.send_chat_message.assert_not_called()
    op.mark_chat_read.assert_not_called()


def test_per_round_limit(tmp_path):
    op = operation(tmp_path, True)
    op.loop = False
    op.max_pages = 1
    op.max_replies = 1
    op.get_unread_count = Mock(return_value={"unreadCount": 2})
    second = make_chat()
    second.chat_id = 8
    op.get_processing_chats = Mock(return_value=[make_chat(), second])
    op.reply_chats()
    op.get_quick_reply.assert_called_once()


def test_resume_picker_before_configuring_chat_resume(profile):
    data = profile.data()
    data["keys"] = {}
    data["settings"]["RESUME_ID"] = ""
    profile.save(data)
    updated = panel.Profile("test")
    assert updated.commands("list-resumes")[0][-1] == "list-resumes"
    with pytest.raises(ValueError, match="резюме"):
        updated.commands("send")


def test_actual_job_to_timer_without_subprocess(profile, monkeypatch):
    from io import StringIO
    import json
    from threading import Event

    done = Event()
    calls = []

    def fake_child(argv, **options):
        calls.append(argv)
        if "apply-vacancies" in argv:
            event = {"applied": 30}
        else:
            assert "--no-loop" in argv and "--since" in argv
            event = {"replied": 1}
        output = options["env"]["PANEL_MARKER"] + json.dumps(event) + "\n"
        return SimpleNamespace(
            stdout=StringIO(output), stdin=StringIO(), wait=lambda: 0
        )

    monkeypatch.setattr(panel.subprocess, "Popen", fake_child)
    j = panel.Job()
    run = j.run

    def worker(*a):
        run(*a)
        done.set()

    monkeypatch.setattr(j, "run", worker)
    scheduler = panel.Scheduler(j)
    j.start(profile, "send")
    assert done.wait(2)
    assert len(calls) == 1 and j.applied == 30
    scheduler.tick(1000)
    assert scheduler.plans["test"].due == 1900
    done.clear()
    scheduler.tick(1900)
    assert done.wait(2)
    scheduler.tick(1920)
    assert len(calls) == 2
    assert scheduler.plans["test"].replies == 1
    assert scheduler.plans["test"].due == 2820
