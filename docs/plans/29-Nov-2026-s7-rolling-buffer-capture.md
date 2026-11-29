# 29-Nov-2026 — S7 rolling-buffer capture (decouple capture from judging)

Author: Claude Opus 5.5 (Bubba sub-agent). Approved in Arena #farm by the Boss, 29-Nov-2026.

## Problem

The pipeline judges `s7-cam` about once every 11 s in daylight. Measured from
`/tmp/pipeline.err.log`, 29-Nov-2026 07:30–11:30 ET:

| metric | value |
|---|---|
| s7 cycles | 1,169 |
| frames captured / min | 14.5 (3-shot bursts) |
| frames judged by the VLM / min | 4.85 |
| gems posted / hour | 21.0 |

About 3.4 s of each cycle is VLM inference. The rest is a `/focus` trigger, a
2 s focus wait and a 3-shot `/shot.jpg` burst. Between bursts nothing is
watched, so a bird that comes to the lens and leaves within a few seconds is
never seen. The posting gate is **not** the problem: strong frames at or above
the floor of 82 nearly all post. The floor, the fill axis and the
`largest_subject_pct` rule are out of scope (the Boss has an open decision on
the fill rule).

Side fault: `[Errno 24] Too many open files` on `/shot.jpg` and `/focus`
(91 times in the log since 28-Nov). `lsof` on the daemon shows 122–147 open
handles on `data/guardian.db` plus 48 on `guardian.db-wal`. Every other fd is
normal. launchd gives the daemon a soft limit of **256** fds. Cause: database
connections opened with `with sqlite3.connect(...) as c:`. That form commits
or rolls back but **does not close** the connection. It closes only when the
garbage collector reaches it, so handles pile up and hit 256. HTTP calls are
not the leak; they only fail because no fd is free.

## What the phone sustains (measured 29-Nov-2026 ~11:30 ET, daemon running)

- Frames are ~1.8–2.1 MB (`quality=99`, 1080x1920 portrait).
- `/shot.jpg` polled in one session: 3 frames in 28 s (0.11 fps) while
  competing with the daemon's own bursts and Guardian's `/photo.jpg` every 3 s.
- `/video` MJPEG (one persistent connection): 0.45–0.63 fps under the same
  contention. Parts carry `Content-Length`, so they can be framed exactly.
- Wi-Fi throughput, not the camera, is the ceiling: ~2.5 MB/s total shared by
  Guardian (~0.7 MB/s), the pipeline and the test. 2 fps at quality 99 would
  need ~4 MB/s, which the link does not have. With the pipeline's bursts gone,
  the stream should get ~0.8–1 fps. Lowering IP Webcam JPEG quality would raise
  the rate, but it changes every image and is the Boss's call; not done here.
- Focus: in the MJPEG test, frames right after the daemon's `/focus` trigger
  dropped to Laplacian 227 and 751 against ~1,700–3,300 for the rest. The
  continuous-picture focus mode Guardian sets at startup keeps frames sharp by
  itself, and a trigger causes a focus sweep. So the rolling capture does
  **not** trigger focus. A periodic nudge is available in config
  (`focus_refresh_seconds`, default 0 = off). Frames captured within
  `focus_settle_seconds` of a nudge are dropped. `focus_check.py` still demotes
  soft frames downstream.

## Design

- New module `tools/pipeline/frame_buffer.py`:
  - `RollingFrameBuffer`: thread-safe, bounded by `max_frames` and
    `max_age_seconds`. Holds JPEG bytes only, in memory; nothing is written to
    disk. `frames_since(seq)` returns frames newer than the last judgment.
  - `iter_mjpeg_parts()`: splits a multipart MJPEG byte stream by
    `Content-Length`, with a bounded SOI/EOI fallback.
  - `ContinuousCapture`: daemon thread that streams `/video` (or polls
    `/shot.jpg` with `capture_mode: "shot"`) into the buffer. It reconnects
    with backoff, closes every response and session, and logs capture
    fps once a minute.
- `orchestrator._hunt_capture`: when the camera's `hunt.rolling_buffer.enabled`
  is true and the daemon started a capture thread, it takes every frame
  captured since the last judgment (sub-sampled to at most `max_candidates`).
  Each frame runs through the existing per-frame gates (decode → trivial →
  exposure → sharpness) and YOLO presence. The existing `frame_selector.select_best`
  picks the one frame for the VLM. If the buffer has no fresh frame within
  `wait_seconds`, it falls back to the old focus + burst capture, so a stream
  failure never stops judging. Everything after the pick (focus check,
  require_face, store, score, post) is unchanged.
- `run_daemon` starts one capture thread per enabled camera with
  `hunt.rolling_buffer.enabled`. `--once` never starts one, so it keeps the
  burst path.
- Config: `s7-cam.hunt.rolling_buffer` in `tools/pipeline/config.json`. It is on
  for s7-cam and absent (off) for every other camera.
- Leak fix: every `sqlite3.connect` on the daemon path (`orchestrator.py`,
  `store.py`, `retention.py`) is wrapped in `contextlib.closing`, the same
  pattern `ig_poster.py` already uses.

Memory bound: `max_frames` 24 × ~2 MB ≈ 50 MB worst case, with max age 20 s.

## TODOs

1. [x] Measure baseline, phone frame rate, focus behaviour, fd leak.
2. [x] `frame_buffer.py` + unit tests (buffer bounds/ordering/age, MJPEG
       framing, candidate sub-sampling).
3. [x] Wire into `_hunt_capture` and `run_daemon`; picker tests on real
       `Candidate` objects.
4. [x] Close SQLite connections explicitly; regression test that a store call
       leaves no open handle.
5. [x] Config, CHANGELOG v2.81.0, CLAUDE.md note.
6. [x] Run new and existing pipeline tests.
7. [x] Deploy: note rollback commit, merge to main, push, verify remote,
       `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`.
8. [x] Watch ≥10 min daylight: cycles ok, capture fps, judgments/min, gems
       post, no new errors, fd count flat.
9. [x] Before/after numbers; clean up worktree + branch.

## Deploy log (29-Nov-2026, EST)

- Pre-deploy main (rollback point): `2b25eed` (running code); v2.81.0 merged
  as `ee7e776`, deployed 11:40. Old daemon held 232 fds at restart (limit 256).
- v2.81.0, 11:41–11:50: 53 frames captured/min, 12.3 judged/min, 0 errors,
  fds 13, 0 SQLite handles open. But the focus check demoted 64% of the judged
  frames (hens closer to the lens than the phone can focus) and nothing posted.
  A live A/B showed the `/focus` trigger made no real difference on that scene
  (8/10 vs 7/10 soft).
- v2.81.1 (`a38cd24`, deployed 11:50): the picker prefers frames the focus
  check passes. Measured 11:51-12:10 against the 07:30-11:30 morning baseline:

  | metric | before | after |
  |---|---|---|
  | frames captured / min | 14.5 (3 at a time) | 30.1 (continuous) |
  | frames judged / min | 4.85 | 8.84 |
  | gems posted / hour | 21.0 | 44.2 (14 in 19 min, small sample) |
  | focus check demotes | ~7% | 18% |
  | daemon open fds | 122-232, climbing | 12-13, flat |
  | s7 errors | 5 in 4 h ("Too many open files") | 0 |

- Stream rate swings between 0.6-0.9 fps and short stalls (0.03-0.14 fps
  minutes). The phone's ping on the LAN is 110-220 ms, so its Wi-Fi is
  saturated. During stalls the burst fallback covered 3 cycles. Guardian's own
  S7 snapshot missed once (11:53:29, same moment as a stream read timeout);
  it missed none in the morning.
- Open questions for the Boss: posting roughly doubled because the posting
  gate is untouched and the judge sees more good frames. The phone's JPEG
  quality (99) is what caps the frame rate.

## Rollback

- Fast: set `s7-cam.hunt.rolling_buffer.enabled` to `false` and kickstart the
  pipeline. The old burst path runs unchanged.
- Full: `git revert` the merge commit on main, push, and check out the
  pre-merge main commit noted at deploy time. Then kickstart the pipeline.
  Do not restart `com.farmguardian.guardian`.

## Frame-rate ceiling (measured 29-Nov-2026 12:12-12:21 EST, pipeline paused)

Asked for by Bubba / chiefkeith: test the real ceiling, don't assume it. The
pipeline daemon was booted out of launchd during the tests and bootstrapped
again afterwards (paused 12:11:58-12:18:48 and 12:19:23-12:20:55). Guardian's
own `/photo.jpg` poll every 3 s kept running (it must not be restarted), so
these are the rates the pipeline can actually get. Each cell is a 15 s test.
"Unique fps" counts distinct frames by hash, so parallel requests that get the
same frame back twice are not counted twice.

| video_size | quality | method | unique fps | raw fps | avg frame |
|---|---|---|---|---|---|
| 1920x1080 | 99 | /video | 0.67 | 0.67 | 1617 KB |
| 1920x1080 | 99 | /shot.jpg x1 | 0.74 | 0.74 | 1777 KB |
| 1920x1080 | 99 | /shot.jpg x2 parallel | 0.44 | 0.88 | 1676 KB |
| 1920x1080 | 99 | /shot.jpg x3 parallel | 0.95 | 1.20 | 1573 KB |
| 1920x1080 | 85 | /video | **3.60** | 3.60 | 486 KB |
| 1920x1080 | 85 | /shot.jpg x1 | 2.96 | 2.96 | 432 KB |
| 1920x1080 | 85 | /shot.jpg x2 parallel | 1.89 | 3.00 | 505 KB |
| 1920x1080 | 85 | /shot.jpg x3 parallel | 1.28 | 3.07 | 468 KB |
| 1920x1080 | 70 | /video | 4.40 | 4.40 | 376 KB |
| 1920x1080 | 70 | /shot.jpg x1 | 3.31 | 3.31 | 379 KB |
| 1920x1080 | 70 | /shot.jpg x2 parallel | 1.71 | 3.43 | 374 KB |
| 1920x1080 | 70 | /shot.jpg x3 parallel | 1.57 | 2.39 | 348 KB |
| 1920x1080 | 50 | /video | 2.77 | 2.77 | 222 KB |
| 1920x1080 | 50 | /shot.jpg x1 | 3.85 | 3.85 | 227 KB |
| 1920x1080 | 50 | /shot.jpg x2 parallel | 3.63 | 5.41 | 242 KB |
| 1920x1080 | 50 | /shot.jpg x3 parallel | 2.46 | 6.46 | 210 KB |
| 1280x720 | 99 | /video | 1.67 | 1.67 | 819 KB |
| 1280x720 | 99 | /shot.jpg x1 | 1.77 | 1.77 | 823 KB |
| 1280x720 | 99 | /shot.jpg x2 parallel | 1.06 | 1.99 | 813 KB |
| 1280x720 | 99 | /shot.jpg x3 parallel | 0.91 | 1.46 | 917 KB |
| 1280x720 | 85 | /video | 3.73 | 3.73 | 341 KB |
| 1280x720 | 85 | /shot.jpg x1 | 2.63 | 2.63 | 343 KB |
| 1280x720 | 85 | /shot.jpg x2 parallel | 1.86 | 3.71 | 344 KB |
| 1280x720 | 85 | /shot.jpg x3 parallel | 1.77 | 3.35 | 328 KB |

A second, separate run of `/video` at quality 90 (827 KB frames) gave only
0.79 fps; the link's throughput swings by about 2x minute to minute, so single
cells are noisy. The pattern is not:

- **JPEG quality is the lever.** At quality 99 every method tops out at
  about 0.7 fps. Dropping to 85 cuts frames by about 3.5x and gives 3-3.6 fps.
- **Resolution barely helps.** 720p at quality 85 (3.73 fps) is no faster
  than 1080p at quality 85 (3.60 fps), and it costs pixels.
- **Parallel requests don't help.** `/shot.jpg` returns the current frame, so
  2-3 requests in flight mostly bring back the same frame. Unique fps goes
  *down*.
- **/video vs /shot.jpg:** about equal at quality 99. `/video` wins at
  85 and 70 and needs only one connection. (Bubba's 11:40 test had /shot.jpg
  ahead at 0.9 vs 0.4 fps, but that was with the old pipeline's bursts and
  focus triggers competing on the same link.)

**Image quality at 85 vs 99** (interleaved, 9 frames each, same scene):
whole-frame Laplacian median 2898 vs 2967 (−2%), focus-check soft area
median 0.2% vs 0.2%, 0/9 vs 0/9 frames flagged soft. A 100% crop
side by side shows no visible difference. Frames shrink from ~1.9 MB to ~0.66 MB.

**Decision (v2.82.0):** keep `/video` (one connection, best rate) and run the
S7 at **quality 85**. That is the setting that clears the 2 fps target with
margin and with no measurable cost to what the pipeline judges. Not 70: it is
only ~20% faster for a bigger compression step. Resolution stays 1920x1080.
The setting lives in `s7-cam.hunt.rolling_buffer.phone_settings` and is
re-applied every time the capture thread connects, so a phone or app reset
can't quietly undo it.

**Revert path (verified):** the original values were recorded before
testing (`video_size` 1920x1080, `quality` 99). Both test scripts restored
them in a `finally` block and read them back from `/status.json` (REVERT OK
both times). To undo v2.82.0, delete `phone_settings` from the config,
kickstart the pipeline, and run
`curl 'http://192.168.0.249:8080/settings/quality?set=99'`. Then check that
`/status.json` shows `"quality": "99"`.

**Live result after v2.82.0 (deployed 12:22 EST, watched 12:22-12:33, pipeline
and Guardian both running):** capture held 1.86-2.48 fps every minute
(it was 0.03-0.9 at quality 99, with stalls). Judged 11.2 frames/min, 15
strong, 9 gems posted (49/h; small sample), focus check demoted 1% of judged
frames, 0 burst fallbacks, 0 new errors. Daemon fds flat at 12, RSS ~0.9 GB,
no Guardian S7 snapshot misses. Live rate is below the 3.6 fps measured with
the pipeline paused because Guardian's `/photo.jpg` poll and the pipeline's
own fallback traffic share the same saturated link (phone ping 120-270 ms).
