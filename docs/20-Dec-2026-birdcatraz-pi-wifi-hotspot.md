# 20-Dec-2026 — Birdcatraz Wi-Fi hotspot on farm-pi5 (the S7's link to the house)

Author: Claude Opus 5.5 Medium. Boss asked for the phone link to be fast ("is there something we could plug into the Pi?").

## What was slow
Not the Mini. Measured 20-Dec: a 1.7 MB `/shot.jpg` from the S7 took 3.6–18 s from the Mini **and** 5.9–17.6 s
from the wired Pi at Birdcatraz, with 400 ms pings from the Pi to the phone. The phone's own 2.4 GHz link to the
router was the bottleneck (the Pi sees the router at 55% signal out there). Guardian pulls a full `/photo.jpg`
every 3 s and the pipeline pulls 3-shot bursts, so the weak link was also saturated by our own two readers.

## What was done (no purchase)
The Pi 5's built-in Wi-Fi (never used, radio was off) is now an access point **bridged to its wired cable**:
- NetworkManager profiles on farm-pi5: `br0` (bridge, keeps eth0's MAC `88:A2:9E:A2:E6:23` so the router still
  gives it `.17`, plus the extra `10.77.5.2/24`), `br0-eth0` (eth0 in the bridge), `birdcatraz-ap` (wlan0, AP,
  2.4 GHz channel 11 — the router uses channel 2). The old `Wired connection 1` is kept with autoconnect off.
- **Same SSID and password as the house network** ("653 Pudding Hill 2G Private"), so devices roam to whichever is
  stronger and fall back to the router by themselves if the Pi is down (Birdcatraz breaker trip, Pi reboot).
- Everything stays on the house LAN: the phone keeps `.249` from the router, no config changed anywhere.
- Undo: `/usr/local/sbin/birdcatraz-ap-rollback.sh` on the Pi (sudo) restores the plain wired profile and turns the
  radio off.

## Result
- `/shot.jpg` from the Mini: 1.0–2.2 s (was 3.6–18 s).
- s7-cam frames scored: 36 in the first 3.3 minutes (~11 a minute) against 1.75 a minute over the 2 hours before.
  Gems posted to Discord within minutes.
- Also joined the Pi hotspot on their own: the house-yard Reolink and the MacBook Air (their failure rates did
  not get worse in the first 15 minutes).

## The phone would not switch on its own — and a mistake made getting it to
Android 6 stays on the AP it has. To move it, the phone was blocked from the router's client list. **That switched
on the router's Access Control, which held an old, inactive deny list** (Marks-Air, an Espressif device, iPhone,
larry, Watch, MSI). For about 7 minutes (≈13:03–13:10 EST) those devices were refused by the router too. Access
Control is OFF again. The phone's entry is still on that inactive list.
**Never use the client-list block button on this router** — it turns the whole stale deny list on.
