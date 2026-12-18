"""Structured, single-line events for the local desktop process."""
import json
import os


def notify_panel(**event):
    if marker := os.getenv("PANEL_MARKER"):
        print(marker + json.dumps(event), flush=True)
        return True
    return False


def ask_user(prompt, **extra):
    return input("" if notify_panel(prompt=prompt, **extra) else prompt)
