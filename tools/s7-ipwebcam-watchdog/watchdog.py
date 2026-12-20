# Author: Claude Opus 5.5 Low
# Date: 20-December-2026
# PURPOSE: Restarts the S7's IP Webcam app when its server freezes or stops, the job the old
#          s7-settings-watchdog did for the first phone by sending ADB commands down the coop
#          laptop's USB cable. That laptop is retired, so this one talks to the phone over
#          Wi-Fi ADB (port 5555) from the Mac Mini.
#
#          Wi-Fi ADB on Android 6 has to be switched on over USB and is lost when the phone
#          reboots (persisting it needs root). So: whenever the phone is plugged into the Mini
#          by USB, this re-arms Wi-Fi ADB by itself. If the app freezes while Wi-Fi ADB is off,
#          it posts ONE Discord note per outage asking for a one-minute USB plug-in.
#
#          FREEZE SHAPE (20-Dec-2026): port 8080 accepts the connection but /shot.jpg never
#          answers. A stopped server refuses the connection instead. Both are app problems and
#          both get a restart. A phone that answers on NEITHER 8080 nor 5555 is off or off the
#          network: not an app problem, so nothing is restarted (camera-staleness-watchdog
#          reports the outage).
#
#          RESTART: force-stop, then launch. If the app opens on its Configuration screen
#          instead of starting the server, tap "Start server" (found by a UI dump, so screen
#          rotation does not matter). Ref: docs/skills-s7-adb-operations.md and the 14-Apr
#          CHANGELOG entry, where the same tap recipe was first used.
# SRP/DRY check: Pass — Discord posting and webhook loading are imported from
#          tools/camera-staleness-watchdog/watchdog.py, not copied. No other live tool restarts
#          the phone app: s7-settings-watchdog is retired (and its ADB path needed GWTC).
import argparse
import importlib.util
import json
import logging
import os
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICE_ROOT = Path(os.path.expanduser("~/.local/farm-services/s7-ipwebcam-watchdog"))
STATE_PATH = SERVICE_ROOT / "state.json"
LOG_PATH = SERVICE_ROOT / "watchdog.log"

PHONE_IP = os.environ.get("S7_IP", "192.168.0.249")
APP_PORT = 8080
ADB_PORT = 5555
ADB = os.environ.get("ADB", "/opt/homebrew/bin/adb")
PACKAGE = "com.pas.webcam"
MARK = "<@293569238386606080>"

FAIL_THRESHOLD = 2           # consecutive failed ticks before acting (one tick = 2 min)
RESTART_COOLDOWN_S = 600     # do not restart more often than every 10 minutes
GOOD_FRAME_BYTES = 10_000

SERVICE_ROOT.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[logging.FileHandler(LOG_PATH), logging.StreamHandler()],
)
log = logging.getLogger("s7-ipwebcam-watchdog")

# Reuse the house Discord poster (it carries the required User-Agent and the .env fallback).
_spec = importlib.util.spec_from_file_location(
    "camera_staleness_watchdog", REPO_ROOT / "tools/camera-staleness-watchdog/watchdog.py"
)
_csw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_csw)


def port_open(port: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((PHONE_IP, port), timeout=timeout):
            return True
    except OSError:
        return False


def frame_ok(timeout: float = 15.0) -> bool:
    """True when the app hands back a real JPEG. A frozen server times out here."""
    url = f"http://{PHONE_IP}:{APP_PORT}/shot.jpg"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FarmGuardian-S7Watchdog/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return len(resp.read()) > GOOD_FRAME_BYTES
    except Exception as exc:  # timeouts, refusals, resets: all mean "no frame"
        log.info("no frame: %s", exc)
        return False


def adb(*args: str, serial: str | None = None, timeout: float = 30.0) -> tuple[int, str]:
    cmd = [ADB] + (["-s", serial] if serial else []) + list(args)
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return out.returncode, (out.stdout + out.stderr).strip()
    except (subprocess.TimeoutExpired, OSError) as exc:
        return 1, str(exc)


def usb_serial() -> str | None:
    """Serial of a phone plugged into the Mini by USB (network devices contain ':')."""
    _, out = adb("devices")
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device" and ":" not in parts[0]:
            return parts[0]
    return None


def arm_wifi_adb() -> None:
    """If the phone is on USB and Wi-Fi ADB is off (it is lost on every phone reboot), turn it on."""
    serial = usb_serial()
    if serial and not port_open(ADB_PORT):
        rc, out = adb("tcpip", str(ADB_PORT), serial=serial)
        log.info("phone on USB (%s): enabling Wi-Fi ADB -> rc=%s %s", serial, rc, out)


def control_serial() -> str | None:
    """A serial we can send commands to: USB first, then Wi-Fi ADB."""
    serial = usb_serial()
    if serial:
        return serial
    if not port_open(ADB_PORT):
        return None
    target = f"{PHONE_IP}:{ADB_PORT}"
    adb("connect", target, timeout=10)
    _, out = adb("devices")
    return target if re.search(rf"^{re.escape(target)}\s+device$", out, re.M) else None


def restart_app(serial: str) -> bool:
    log.info("restarting IP Webcam via %s", serial)
    adb("shell", "input", "keyevent", "KEYCODE_WAKEUP", serial=serial)
    adb("shell", "am", "force-stop", PACKAGE, serial=serial)
    time.sleep(2)
    adb("shell", "monkey", "-p", PACKAGE, "-c", "android.intent.category.LAUNCHER", "1", serial=serial)
    for _ in range(10):  # up to ~30 s for the server to come up on its own
        time.sleep(3)
        if frame_ok(timeout=8):
            return True
        _, act = adb("shell", "dumpsys activity activities | grep mResumedActivity", serial=serial)
        if "Configuration" in act:
            tap_start_server(serial)
    return frame_ok(timeout=10)


def tap_start_server(serial: str) -> None:
    """The app sometimes opens on its settings screen; press its 'Start server' item."""
    adb("shell", "uiautomator", "dump", "/sdcard/ui.xml", serial=serial)
    _, xml = adb("shell", "cat", "/sdcard/ui.xml", serial=serial)
    m = re.search(r'text="Start server"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', xml)
    if not m:
        log.warning("Configuration screen but no 'Start server' found in the UI dump")
        return
    x1, y1, x2, y2 = map(int, m.groups())
    log.info("tapping Start server at %d,%d", (x1 + x2) // 2, (y1 + y2) // 2)
    adb("shell", "input", "tap", str((x1 + x2) // 2), str((y1 + y2) // 2), serial=serial)


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text())
    except (OSError, ValueError):
        return {"fails": 0, "last_restart": 0, "asked_for_usb": False}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="log Discord posts instead of sending")
    ap.add_argument("--force-restart", action="store_true", help="restart the app now (testing)")
    args = ap.parse_args()
    _csw.DRY_RUN = args.dry_run

    state = load_state()
    arm_wifi_adb()

    if args.force_restart:
        serial = control_serial()
        log.info("forced restart: %s", restart_app(serial) if serial else "no ADB path")
        return 0

    if frame_ok():
        if state["fails"]:
            log.info("frames back after %d failed ticks", state["fails"])
        state.update(fails=0, asked_for_usb=False)
        STATE_PATH.write_text(json.dumps(state))
        return 0

    if not port_open(APP_PORT) and not port_open(ADB_PORT):
        log.info("phone not answering at all (off or off the network): not an app freeze, no action")
        state["fails"] = 0
        STATE_PATH.write_text(json.dumps(state))
        return 0

    state["fails"] += 1
    log.info("app not serving frames (tick %d of %d)", state["fails"], FAIL_THRESHOLD)
    if state["fails"] >= FAIL_THRESHOLD and time.time() - state["last_restart"] > RESTART_COOLDOWN_S:
        serial = control_serial()
        if serial:
            state["last_restart"] = time.time()
            ok = restart_app(serial)
            log.info("restart %s", "worked: frames back" if ok else "did NOT bring frames back")
            if ok:
                state.update(fails=0, asked_for_usb=False)
        elif not state["asked_for_usb"]:
            msg = (f"{MARK} The S7 camera app has frozen and I can't restart it remotely: the phone "
                   "rebooted since it was last plugged into the Mac Mini, which switches off remote "
                   "control. Plug it into the Mini by USB for a minute and it will restart itself.")
            if _csw.post_discord(msg, _csw.load_webhook()):
                state["asked_for_usb"] = True
    STATE_PATH.write_text(json.dumps(state))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
