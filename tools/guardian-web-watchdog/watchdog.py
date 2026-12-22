# Author: Claude Opus 5.6 Low
# Date: 22-December-2026
# PURPOSE: Restarts Guardian when its web server stops answering while the process stays alive.
#          On 22-Dec-2026 that took the dashboard, the public site and the pipeline's house-yard
#          and duo2 photos down for 55 minutes: launchd's KeepAlive only reacts to a process that
#          EXITS. Run every 60 s by com.farmguardian.guardian-web-watchdog, one probe per run,
#          with the failure count kept in a small state file between runs.
#          Saves a native sample and Python stacks BEFORE restarting, because the cause of the
#          22-Dec stall is unproven. Python stacks need the SIGUSR1 faulthandler that guardian.py
#          registers at startup; they land in Guardian's stderr log and are copied from there.
#          Plan: docs/22-Dec-2026-guardian-web-self-restart-plan.md
# SRP/DRY check: Pass — no other watchdog probes Guardian itself (camera-staleness-watchdog
#          watches cameras). Reuses /api/health and launchd's own kickstart.
import json
import logging
import os
import signal
import subprocess
import time
import urllib.request
from datetime import datetime
from pathlib import Path

# Overridable so the whole path can be tested against a throwaway launchd job.
LABEL = os.environ.get("GWW_LABEL", "com.farmguardian.guardian")
URL = os.environ.get("GWW_URL", "http://127.0.0.1:6530/api/health")
SERVICE_ROOT = Path(os.environ.get(
    "GWW_ROOT", os.path.expanduser("~/.local/farm-services/guardian-web-watchdog")))
GUARDIAN_STDERR = Path(os.environ.get("GWW_STDERR", "/tmp/guardian.err.log"))
PROBE_TIMEOUT_S = float(os.environ.get("GWW_TIMEOUT_S", "10"))
STARTUP_GRACE_S = float(os.environ.get("GWW_GRACE_S", "180"))
RESTART_COOLDOWN_S = float(os.environ.get("GWW_COOLDOWN_S", "600"))
FAIL_THRESHOLD = 3
KEEP_EVIDENCE = 10

TARGET = f"gui/{os.getuid()}/{LABEL}"
STATE_PATH = SERVICE_ROOT / "state.json"
EVIDENCE_DIR = SERVICE_ROOT / "evidence"
log = logging.getLogger("guardian-web-watchdog")


def run(*cmd: str, timeout: float = 30.0) -> tuple[int, str]:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return out.returncode, out.stdout + out.stderr
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, str(exc)


def probe() -> str | None:
    """None when the web server answers, otherwise what went wrong."""
    try:
        # An empty ProxyHandler: a system proxy must never sit between us and localhost.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(URL, timeout=PROBE_TIMEOUT_S) as resp:
            return None if resp.status == 200 else f"status {resp.status}"
    except Exception as exc:  # refused, reset, timeout, 5xx: all mean "not serving"
        return f"{type(exc).__name__}: {exc}"


def job_pid() -> tuple[bool, int | None]:
    """(job is loaded in launchd, its running pid)."""
    rc, out = run("launchctl", "print", TARGET)
    if rc != 0:
        return False, None
    for line in out.splitlines():
        key, _, value = line.strip().partition(" = ")
        if key == "pid" and value.isdigit():
            return True, int(value)
    return True, None


def process_age_s(pid: int) -> float:
    """Seconds since the process started; 0 (treated as 'just started') if unreadable."""
    rc, out = run("ps", "-o", "etime=", "-p", str(pid))
    if rc != 0 or not out.strip():
        return 0.0
    days, _, clock = out.strip().rpartition("-")  # [[dd-]hh:]mm:ss
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds + int(days or 0) * 86400


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text())
    except (OSError, ValueError):
        return {}


def save_state(fails: int, last_restart: float) -> None:
    # Write-then-rename so a run killed mid-write cannot leave a broken file.
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps({"fails": fails, "last_restart": last_restart}))
    tmp.replace(STATE_PATH)


def save_evidence(pid: int) -> None:
    """Best effort: nothing here may stop the restart that follows."""
    try:
        EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        run("sample", str(pid), "2", "-file", str(EVIDENCE_DIR / f"{stamp}-native.txt"))
        before = GUARDIAN_STDERR.stat().st_size if GUARDIAN_STDERR.exists() else 0
        # A Guardian without the handler dies on this signal, which is harmless here:
        # it is about to be restarted anyway.
        os.kill(pid, signal.SIGUSR1)
        time.sleep(1)
        if GUARDIAN_STDERR.exists():
            with GUARDIAN_STDERR.open("rb") as fh:
                fh.seek(before)
                (EVIDENCE_DIR / f"{stamp}-python.txt").write_bytes(fh.read())
        for old in sorted(EVIDENCE_DIR.iterdir())[:-KEEP_EVIDENCE]:
            old.unlink()
    except OSError as exc:
        log.warning("could not save evidence: %s", exc)


def main() -> None:
    SERVICE_ROOT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(SERVICE_ROOT / "watchdog.log")],
    )
    state = load_state()
    fails = int(state.get("fails", 0))
    last_restart = float(state.get("last_restart", 0))

    problem = probe()
    if problem is None:
        if fails:
            log.info("answering again after %d failed check(s)", fails)
        save_state(0, last_restart)
        return

    loaded, pid = job_pid()
    if not loaded or pid is None:
        # Stopped on purpose, or launchd is already relaunching it. Not ours to touch.
        log.info("no answer (%s), but the job is %s; leaving it alone",
                 problem, "between launches" if loaded else "not loaded")
        save_state(0, last_restart)
        return
    age = process_age_s(pid)
    if age < STARTUP_GRACE_S:
        log.info("no answer (%s), process only %.0fs old; waiting", problem, age)
        save_state(0, last_restart)
        return

    fails += 1
    log.warning("no answer %d/%d (%s)", fails, FAIL_THRESHOLD, problem)
    since = time.time() - last_restart
    if fails < FAIL_THRESHOLD:
        save_state(fails, last_restart)
        return
    if 0 <= since < RESTART_COOLDOWN_S:
        log.warning("restarted %.0fs ago; holding off", since)
        save_state(fails, last_restart)
        return

    save_evidence(pid)
    rc, out = run("launchctl", "kickstart", "-k", TARGET, timeout=60)
    log.warning("restarted %s (pid was %d) -> rc=%s %s", LABEL, pid, rc, out.strip())
    # A failed kickstart keeps the count, so the next run tries again at once.
    save_state(0 if rc == 0 else fails, time.time() if rc == 0 else last_restart)


if __name__ == "__main__":
    main()
