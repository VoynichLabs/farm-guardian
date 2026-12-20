# 20-Dec-2026 — S7 IP Webcam auto-restart (plan and record)

**Author:** Claude Opus 5.5 Low. **Status:** live; restart path awaits first USB plug-in to verify.

## Scope
In: restart IP Webcam on the S7 when its server freezes or stops. Out: settings re-push (retired
10-Aug, still redundant), phone reboots, Wi-Fi faults (camera-staleness-watchdog reports those).

## Why
On 20-Dec the app froze: 8080 accepted connections but never answered. The first phone's fix sent
ADB down the coop laptop's USB cable (s7-settings-watchdog's GWTC branch); both are retired.

## Architecture
- `tools/s7-ipwebcam-watchdog/watchdog.py`, LaunchAgent every 120 s.
- Wi-Fi ADB to 192.168.0.249:5555. Android 6 drops it on reboot; the watchdog re-enables it whenever
  the phone is on the Mini's USB. Without it, one Discord note per outage asks for a plug-in.
- Restart: wake, force-stop, launcher intent, tap "Start server" from a UI dump if needed.
- Reuses camera-staleness-watchdog's Discord helpers.

## TODO
1. Done: write, dry-run, install under launchd.
2. Pending: Boss plugs the phone into the Mini once; confirm the watchdog arms Wi-Fi ADB, restarts the
   frozen app, and frames return; then unplug and confirm a forced restart (`--force-restart`) works
   over Wi-Fi.

## Docs
CHANGELOG v2.90.0, CLAUDE.md s7-cam section.
