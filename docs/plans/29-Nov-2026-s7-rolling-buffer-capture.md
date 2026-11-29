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
2. [ ] `frame_buffer.py` + unit tests (buffer bounds/ordering/age, MJPEG
       framing, candidate sub-sampling).
3. [ ] Wire into `_hunt_capture` and `run_daemon`; picker tests on real
       `Candidate` objects.
4. [ ] Close SQLite connections explicitly; regression test that a store call
       leaves no open handle.
5. [ ] Config, CHANGELOG v2.81.0, CLAUDE.md note.
6. [ ] Run new and existing pipeline tests.
7. [ ] Deploy: note rollback commit, merge to main, push, verify remote,
       `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`.
8. [ ] Watch ≥10 min daylight: cycles ok, capture fps, judgments/min, gems
       post, no new errors, fd count flat.
9. [ ] Before/after numbers; clean up worktree + branch.

## Rollback

- Fast: set `s7-cam.hunt.rolling_buffer.enabled` to `false` and kickstart the
  pipeline. The old burst path runs unchanged.
- Full: `git revert` the merge commit on main, push, and check out the
  pre-merge main commit noted at deploy time. Then kickstart the pipeline.
  Do not restart `com.farmguardian.guardian`.
