from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import panel


class Closing:
    def __iadd__(self, callback):
        self.callback = callback
        return self


@pytest.mark.parametrize("reason", ["dirty", "job", "schedule"])
def test_close_uses_native_confirmation_without_ui_reentry(monkeypatch, reason):
    closing = Closing()
    window = SimpleNamespace(events=SimpleNamespace(closing=closing))
    server = SimpleNamespace(dirty=reason == "dirty")
    monkeypatch.setattr(panel, "job", SimpleNamespace(running=reason == "job"))
    monkeypatch.setattr(
        panel,
        "scheduler",
        SimpleNamespace(plans={"demo": True} if reason == "schedule" else {}),
    )
    panel.configure_close(window, server)
    assert closing.callback() is None
    assert window.confirm_close
    # Cancel, then save or finish the task and try closing again.
    server.dirty = panel.job.running = False
    panel.scheduler.plans.clear()
    assert closing.callback() is None
    assert not window.confirm_close


def test_shutdown_skips_scheduled_jobs(monkeypatch):
    tick = Mock()
    monkeypatch.setattr(panel.scheduler, "tick", tick)
    panel.PanelServer.service_actions(SimpleNamespace(stopping=True))
    tick.assert_not_called()
