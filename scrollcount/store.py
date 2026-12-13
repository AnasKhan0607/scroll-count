"""Local event log + publishing the widget to a side branch.

Events stay on this machine (data/events.jsonl). Only the rendered SVG is pushed,
to a non-default branch under a bot identity, so it never shows on your
contribution graph (GitHub only counts commits on the default branch).
"""
import fcntl
import json
import shutil
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVENTS = ROOT / "data" / "events.jsonl"
LOCK = ROOT / "data" / ".lock"
PUBLISH = ROOT / ".publish"
BRANCH = "stats"
BOT = ["-c", "user.name=scrollcount-bot", "-c", "user.email=bot@scrollcount.invalid"]


@contextmanager
def _locked():
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def load_events():
    if not EVENTS.exists():
        return []
    out = []
    for line in EVENTS.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def record(kind):
    """Append one event to the local log."""
    with _locked():
        event = {"kind": kind, "ts": round(time.time(), 3), "local": datetime.now().isoformat(timespec="seconds")}
        with open(EVENTS, "a") as f:
            f.write(json.dumps(event) + "\n")


def _git(cwd, *args, check=True):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True, check=check)


def remote_url():
    r = _git(ROOT, "remote", "get-url", "origin", check=False)
    return r.stdout.strip() if r.returncode == 0 else None


def sync():
    """Render the widget and force-push it as a single bot commit to the `stats` branch.

    Returns True if pushed, False if only rendered locally (e.g. no remote yet).
    """
    from . import render

    with _locked():
        svg = render.write_all()
        url = remote_url()
        if not url:
            return False
        if PUBLISH.exists():
            shutil.rmtree(PUBLISH)
        PUBLISH.mkdir()
        shutil.copy(svg, PUBLISH / svg.name)
        _git(PUBLISH, "init", "-q", "-b", BRANCH)
        _git(PUBLISH, "add", svg.name)
        _git(PUBLISH, *BOT, "commit", "-q", "-m", "update doomscroll stats")
        r = _git(PUBLISH, "push", "-q", "-f", url, f"{BRANCH}:{BRANCH}", check=False)
        if r.returncode != 0:
            print("push failed:", r.stderr.strip())
            return False
        return True
