# 20-Dec-2026 — s7-cam: score several frames at once on the small model (plan)

Author: Claude Opus 5.5 Medium (side session for the Boss; DGX Spark session split this off)

## Why scoring is serial today

There are two serial points, and both must change or nothing moves:

1. `tools/pipeline/vlm_enricher.py` — `_VLM_LOCK = threading.Lock()` wraps every
   `/v1/chat/completions` call. It has been there since the pipeline was written (v2.23.0,
   Apr-2026). The pipeline never ran four at once; the "parallel 4" in the CHANGELOG is LM
   Studio once JIT-loading a model with four slots, not the pipeline sending four requests.
   The single-in-flight rule came from the 13-Apr-2026 LM Studio incident and was re-affirmed
   as "verified sound" in a later prompt-tuning pass.
2. `tools/pipeline/orchestrator.py::run_daemon` — the main scheduler calls `run_cycle` inline:
   capture → gates → YOLO → focus check → VLM → store → Discord post, start to finish, then the
   next cycle. Even without the lock, one thread does one frame at a time.

## What the numbers say (measured 20-Dec-2026, read-only)

- Today's 375 scored s7 cycles: median cycle 18.1 s, median VLM 3.7 s. The non-VLM part
  (mostly the burst capture from the phone) is 14.7 s median, 5.3 s at the 10th percentile.
- A single `/shot.jpg` (1.6–1.8 MB) took 3.6–18 s this afternoon; the Mini's own Wi-Fi was
  losing 5% of pings to the router. The phone link is the ceiling today, not the model.
- Archived frames, VLM only: serial 3.6 s/frame (~16/min); four at once ~65/min, same answers.

So widening the lock alone would test green and not change frames per minute. Overlapping
capture with scoring does: the capture side keeps grabbing while earlier frames are scored.

## Scope

In: s7-cam lane only (the one VLM camera). Out: model choice, loading/unloading anything in
LM Studio, moving work to the Sparks, scores/floors/gates, the pause flag, the rolling buffer
(it stays off; it was rolled back 30-Nov when IP Webcam stopped answering), the Mini's Wi-Fi.

## Architecture

- `vlm_enricher.py`
  - `_VLM_LOCK` becomes a bounded semaphore, size 1 by default, so every other caller
    (bird-photo ingest, reel captions, iPhone lane, `__main__`) is unchanged.
    `set_max_in_flight(n)` raises it; only the pipeline daemon calls it.
  - `_loaded_instances` also returns each instance's `parallel` slot count (from
    `loaded_instances[].config.parallel`, already in the response).
  - New `loaded_parallel_slots(lm_base, preferred)` — slots of the model `resolve_loaded_vlm`
    would pick. Read-only. Resolution itself is NOT cached: a stale id could make
    `/v1/chat/completions` auto-load an unloaded model, which is forbidden.
- `orchestrator.py`
  - `run_cycle` splits into `_prepare_vlm_job` (capture → gates → pause → focus verdict →
    downscale; returns either a finished result or a job) and `_score_and_publish` (VLM → score
    → store → Discord/IG/story). `run_cycle` = one then the other, so `run_once` and any
    non-lane camera behave exactly as before.
  - New `_run_vlm_lane_thread` for cameras with `vlm_parallel_lane: true` (s7-cam). One producer
    thread prepares frames (so the YOLO detector, the focus judge's learned map, the burst and
    the cadence state stay single-threaded) and hands jobs to a worker pool. It never has more
    than N jobs in flight; N is re-read every 60 s.
  - N = `vlm_max_in_flight` from `tools/pipeline/config.json`: `"auto"` (default) = loaded
    model's slots minus `vlm_reserve_slots` (default 1, kept free so Guardian's night verifier,
    a separate process on the same LM Studio, never queues behind us), never below 1. A model
    with one slot gives N = 1, which is today's behaviour. An integer caps it.
  - Publishing (Discord + IG + story) runs under one lane lock so the read-then-post cadence
    checks never race; `_next_cadence` state is updated under a lock. SQLite writes already go
    through `store._DB_LOCK` with a 30 s timeout and close every connection.
  - Gem volume: no new cooldown. Each job is a different burst (a different moment), which is
    what HOT cadence already did back-to-back. Gems/hour are measured before and after.

## TODOs

1. Implement the semaphore, slot reader, the split, and the lane thread.
2. Tests: slot math (auto/int/one-slot/unreachable), semaphore bound (never more than N
   concurrent), the lane keeps N in flight against a fake slow scorer, run_cycle unchanged.
   Run the existing pipeline tests.
3. Measure: VLM half on twelve archived frames, serial vs N; end-to-end s7 frames/min and
   gems/hour from the live log and `image_archive` before and after the restart, with the
   window length stated.
4. Restart `com.farmguardian.pipeline`; confirm lane start line, overlapping scoring in
   `/tmp/pipeline.err.log`, rows in `image_archive`, gems still posting.
5. CHANGELOG (with numbers), CLAUDE.md pointer, commit, push, merge, remove worktree.

## Docs / changelog touchpoints

CHANGELOG top entry; CLAUDE.md LM Studio section (single in-flight is no longer true for the
pipeline daemon; still one in-flight for every other caller).
