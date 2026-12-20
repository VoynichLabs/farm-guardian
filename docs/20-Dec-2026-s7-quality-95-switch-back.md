# 20-Dec-2026 — s7-cam picture quality 99 → 95, and how to switch it back

Author: Claude Fable 5.2 Low (Bubba), on the Boss's order ("Drop to 95", then "write it up so we can switch it
back if the pictures end up looking terrible").

## What changed

One setting, on the phone itself (Samsung S7 `s7-cam`, IP Webcam app, 192.168.0.249): JPEG quality **99 → 95**,
set at about 13:20 EST on 20-Dec-2026. Nothing in the Guardian code or `tools/pipeline/config.json` changed.

```bash
curl "http://192.168.0.249:8080/settings/quality?set=95"    # what was run; the phone answered Ok
```

## Switch it back

```bash
curl "http://192.168.0.249:8080/settings/quality?set=99"
curl -s http://192.168.0.249:8080/status.json | grep -o '"quality":"[0-9]*"'    # should print "quality":"99"
```

No restart of anything is needed; the very next picture uses the new value. This is the Boss's call either way:
do not move it without him (he restored 99 once before, 07-Aug-2026, see
`docs/07-Aug-2026-s7-adaptive-sampling-and-selection-plan.md` lines ~318-323).

## Why

The slow hop for s7 pictures is the phone's own Wi-Fi out at Birdcatraz, not the Mini and not the code. Measured
from the Mini on 20-Dec-2026 about 13:10 EST:

- Mini to router: about 6 ms, strong signal. Healthy.
- Router to phone: ping 165-460 ms on average, swinging up to 1.1 s. One picture took 1.5-4 s to fetch.
- The parallel judging added the same day (the small model, 3 at a time) rarely had more than one picture waiting,
  because batches were taking 12-56 s to come off the phone.

Smaller files are the one lever on our side of that link.

## Measured

| | file size per `/shot.jpg` | fetch time (3 samples) |
|---|---|---|
| quality 99, just before | 1.6-1.8 MB | 0.5-1.0 s |
| quality 95, just after | 0.75-1.06 MB | 0.25-0.66 s |

The link was having a good few minutes for both rows, so read the size column, not the time column: files are
about half. On a bad stretch the time saved per picture is larger.

## How to judge whether 95 looks terrible

- Compare gems from before and after about 13:20 EST 20-Dec-2026: `data/archive/2026-12/s7-cam/` (file names carry
  the UTC time, so before/after `2026-12-20T18-20`), and the gem posts in Discord.
- Look where JPEG loss shows first: feather edges, comb and wattle texture, the wire fence against sky.
- The pixel focus check (`tools/pipeline/focus_check.py`) reads sharpness from the pixels. If gems start getting
  demoted as soft right after the change with the birds no further away, that is a sign 95 is costing detail;
  the thresholds live in `tools/pipeline/config.json` under `s7-cam.focus_check`. Do NOT retune them to
  compensate; switch the quality back instead.

## Not checked

- Whether the phone keeps 95 after the IP Webcam app restarts or the phone reboots. If files are back near
  1.7 MB, the setting reverted; check with the status line above.
- A side-by-side of the same scene at 99 and 95 was not taken.

## Also true that day (context, not part of this change)

- The whole farm network blinked at about 13:09 EST. Afterwards the Mini was on the 2.4 GHz band (channel 2, the
  same band the phone uses) instead of 5 GHz. Moving it back is a router setting (Smart Connect decides), not
  something to do from the Mini. Restarting the Mini's Wi-Fi does not move it (tried once, the router put it straight back) and drops everything that runs through the Mini, so only do that when it will really fix something, tell the Boss first, and bring everything back up cleanly (rule in bubba-workspace IDENTITY.md).
- The 13:09 blink was traced later the same day: another session blocked the phone on the router to move it onto the new Pi hotspot, which switched on an old block list for about 7 minutes. See that session's notes in this repo.
- Boss looked at a quality-95 picture that afternoon and said it looks fine; 95 stays.
