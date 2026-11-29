"""Attach: vacuum follows another service's run (lilak_daq.RunLink, NEON.md "Control services").

vacuum has no run of its own. Attached to a DAQ, it writes that DAQ's run number
into the `run` column of every CSV row while the run goes, and "" between runs,
so a pressure trace can be cut by run afterwards. Nothing is opened, closed or
restarted on a run boundary: the gauges keep reading either way.
"""

import os
import threading
import time

from lilak_daq import RunLink

from . import csvlog
from .config import DATA_DIR

_run: dict = {}  # {run, started, key} while the leader's run goes


def _state() -> dict:
    return {
        "state": "running" if _run else "idle",
        "run": _run.get("run"),
        "started": _run.get("started"),
        "stopped": None,
        "linked": _run.get("key"),
    }


def _on_event(event: str, payload: dict):
    global _run
    if event == "start":
        run = payload.get("run")
        _run = {"run": run, "started": payload.get("at") or time.time(), "key": payload.get("key")}
        csvlog.current_run = "" if run is None else str(run)
        return run
    if event == "stop":
        _run = {}
        csvlog.current_run = ""
    return None


link = RunLink(DATA_DIR, _state, _on_event, me=os.environ.get("PORTAL_SERVICE") or "vacuum")


def start() -> None:
    """Catch up with a run that began while this was down."""
    threading.Thread(target=link.catch_up, name="run-catch-up", daemon=True).start()
