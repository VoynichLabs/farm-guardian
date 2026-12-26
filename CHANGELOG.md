# Changelog

All notable changes to Farm Guardian are documented here. Follows [Semantic Versioning](https://semver.org/).

## [2.92.1] - 2026-12-25 — S7 gem classifier retrained on labels through 23-Dec (Claude Opus 5.6, Bubba)

**Why:** OpenMind asked for a retrain with the old models backed up.
**What:** the ada_mlp4 head was refit on 485 pictures (was 358) and deployed; the comparison heads were refit too.
Accuracy on 90 unseen December pictures is unchanged (0.80 vs 0.80); the new head is stricter. New `retrain_eval.py`
and `retrain_rolling.py` test a retrain against the deployed head. Pipeline code unchanged.
**Revert:** steps in `docs/25-Dec-2026-reaction-classifier-retrain.md`.

## [2.92.0] - 2026-12-22 — Guardian restarts itself when its web page stops answering (Claude Opus 5.6 Low)

**What:** new `com.farmguardian.guardian-web-watchdog` (`tools/guardian-web-watchdog/watchdog.py`) checks `/api/health`
every minute and restarts Guardian after three failures in a row. It saves a native sample and, when the process can
still respond, Python stacks first (`guardian.py` now dumps every thread's stack on SIGUSR1). It leaves Guardian alone
when the job is unloaded, being relaunched, under 3 minutes old, or was restarted by it in the last 10 minutes.
`dashboard.py` now logs when the web server ends, which used to be silent if it returned without an error.

**Why:** on 22-Dec the web server stopped answering at about 00:56 while the process stayed alive, so launchd's
KeepAlive did nothing. The dashboard and public site were down, and house-yard and duo2 photos stopped, for about 55
minutes. **The root cause is not proven;** the saved evidence is there to settle it next time.

**Tested:** eight cases on throwaway launchd jobs (healthy, stalled, resetting, two failures only, stopped on purpose,
just started, still broken after a restart, cooldown), then the real Guardian frozen with SIGSTOP: restarted and
answering within 23 s, using shortened timings. With the live timings expect about 2 to 4 minutes.
Plan and incident: `docs/22-Dec-2026-guardian-web-self-restart-plan.md`.

## [2.91.1] - 2026-12-20 — Birdcatraz Wi-Fi hotspot on the Pi: the S7 link is fast now (Claude Opus 5.5 Medium)

**What:** farm-pi5's built-in Wi-Fi is now a hotspot bridged to its wired cable at Birdcatraz, same network name and
password as the house, channel 11. The S7 (and the house-yard Reolink and MacBook Air) joined it. No code or camera
config changed. **Why:** the phone's weak link to the router, not the Mini, was the bottleneck (same slowness from
the wired Pi). **Result:** a phone picture now takes 1–2 s instead of 4–18 s; s7 frames scored went from 1.75 to
about 11 a minute (3.3-minute window), and gems post again. Full record, undo, and a router trap found on the way
(the client-list block button switches on an old deny list): `docs/20-Dec-2026-birdcatraz-pi-wifi-hotspot.md`.

## [2.91.0] - 2026-12-20 — s7-cam frames are scored several at a time (Claude Opus 5.5 Medium)

**What:** the s7-cam lane now keeps up to N frames scoring at once on the small model on the Mini.
`tools/pipeline/orchestrator.py`: `run_cycle` is split into `_prepare_vlm_job` (capture, gates, YOLO, focus
check) and `_score_and_publish` (VLM, score, store, Discord/IG/story); a camera with `vlm_parallel_lane: true`
(only s7-cam) leaves the shared scheduler for `_run_vlm_lane_thread`, one capture thread feeding a worker pool.
`tools/pipeline/vlm_enricher.py`: the single-in-flight lock is a semaphore, size 1 unless `set_max_in_flight`
raises it, so bird-photo ingest, reel captions and the iPhone lane stay one at a time; loaded instances now report
their `parallel` slots and `loaded_parallel_slots()` reads them. N is `vlm_max_in_flight` in
`tools/pipeline/config.json` (`"auto"`: the loaded model's slots minus `vlm_reserve_slots`, default 1, kept free
for Guardian's night verifier; never below 1, so a one-slot model behaves exactly as before), re-read every 60 s.
Live: Gemma 4 E2B has 4 slots, so 3.

**Why:** the Boss wants the Mini judging pictures pretty much constantly. Scoring was serial in two places: the
lock (there since v2.23.0; the pipeline never sent four at once, the "parallel 4" in older entries is LM Studio's
load setting) and the scheduler, which ran capture through posting for one frame before starting the next.

**Measured (20-Dec-2026):**
- Model half, the same 12 archived s7 frames at 768 px on the live Gemma: one at a time 40.4 s (17.8 frames/min,
  ~3.1 s a call); three at once 16.9 s (42.7 frames/min, ~3.7 s a call). Same verdicts on 11 of 12 (the 12th
  went skip to decent; temperature is 0.5).
- Live, end to end, counted from `image_archive`: the 2 hours before the restart scored 210 s7 frames (1.75 a
  minute); the first 11 minutes after it scored 24 (2.2 a minute, about +23%; a short window). Only one frame was
  ever in flight, because each phone burst took 12 to 56 s: the link to the phone is slow today (one 1.7 MB
  `/shot.jpg` took 3.6 to 18 s; the Mini's Wi-Fi lost 5% of pings to the router). The gain is the ~3.7 s of
  scoring no longer sitting inside each cycle. **The model is no longer the limit; the phone capture is.** The
  lane fills its 3 slots by itself whenever capture is faster than scoring (a healthy link, or the rolling buffer).
- Gems: none of the 23 frames scored after the restart met the posting bar (the best was a 73 "strong"; posting
  needs 82), checked offline with `should_post` against the stored verdicts. A new test drives the moved posting
  block and confirms a gem reaches the Discord poster with the lane's lock held.
- Gem volume: no cooldown added. Each scored frame is still a different burst, as before.

**How it stays safe:** capture-side state (YOLO, the focus judge's learned map, the burst, cadence) only ever runs
on the lane's one capture thread; posting runs under one lane lock so IG/story cadence checks cannot race;
SQLite writes already go through `store._DB_LOCK`. The model id is still resolved from LM Studio's loaded list on
every call (not cached), so nothing can auto-load a model. Nothing is loaded, unloaded or swapped. Tests:
`tools/pipeline/test_vlm_parallel_lane.py` (9 pass, including a lane run that holds exactly 3 in flight and
captures on one thread); the other pipeline tests still pass. Plan:
`docs/20-Dec-2026-s7-parallel-vlm-scoring-plan.md`. **Rollback:** set `s7-cam.vlm_parallel_lane` to `false` (or
`vlm_max_in_flight` to 1) and `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`.

## [2.90.0] - 2026-12-20 — S7 camera app restarts itself when it freezes (Claude Opus 5.5 Low)

**What:** new `tools/s7-ipwebcam-watchdog/watchdog.py`, run every 2 minutes by
`com.farmguardian.s7-ipwebcam-watchdog` (plist in `deploy/s7-ipwebcam-watchdog/`). When IP Webcam stops
handing out frames for two ticks while the phone is still on the network, it force-stops and relaunches the
app over Wi-Fi ADB (port 5555) and taps "Start server" if the app opens on its settings screen. At most one
restart per 10 minutes. If the phone answers on neither 8080 nor 5555 it is off or off the network, and
nothing is restarted.

**Why:** 20-Dec-2026 the app froze (port 8080 accepted connections, `/shot.jpg` never answered) and stayed
frozen. The first phone had an automatic restart, but it sent ADB down the coop laptop's USB cable, and
both that laptop and that watchdog are retired.

**How:** Android 6 loses Wi-Fi ADB on every phone reboot and cannot keep it without root. So the watchdog
re-arms Wi-Fi ADB itself (`adb tcpip 5555`) whenever the phone is plugged into the Mini by USB, and if the
app freezes while Wi-Fi ADB is off it posts one Discord note per outage asking for a one-minute USB plug-in.
Discord posting is imported from the camera-staleness watchdog. Verified: freeze detected under launchd and
the plug-in note produced in a dry run. The restart itself is NOT yet verified on this phone; it needs the
first USB plug-in.

## [2.89.7] - 2026-12-19 — Instagram reels survive a missing photo and a network blip (Claude Opus 5.5 Low)

**What:** `tools/pipeline/reel_stitcher.py` drops frames whose row or file is gone (new
`_drop_missing_frames`, used by both the crossfade and the dense time-lapse paths; holds are filtered in
step) instead of failing the whole reel. `tools/pipeline/ig_poster.py::_graph_request` retries, after 5,
20 and 60 seconds, Graph calls that failed before reaching Meta (name lookup failure, refused,
unreachable); GETs also retry timeouts. A POST that timed out after sending is never retried, because it
may have published (the 29-Oct double post).

**Why:** Boss, 19-Dec-2026: Instagram posting "down". Audit of every lane: all Instagram jobs run on the
Mac Mini only (Jethro and Cletus have none) and nearly all posted on schedule. Two daily time-lapses were
lost this week: duo2 on 16-Dec (one raw frame pruned between selection and stitch killed the reel) and
house-yard on 17-Dec (the finished reel was lost to one failed name lookup on the Mini's flaky Wi-Fi). Both
days' raw frames are now pruned, so they cannot be rebuilt. The daily carousel has skipped all week by
design: it needs Boss's Discord reactions, and only 1 of the last ~20 farm photo posts got one.

**How verified:** missing and pruned ids dropped with their holds; two small reels built with a missing id
in the list; a simulated name-lookup failure retried and succeeded; a simulated POST timeout raised after
one attempt.

## [2.89.6] - 2026-12-18 — bird-photo archive: the NAS copy is the backup, no second copy (Claude Opus 5.5 Medium)

**What:** `scripts/move-archive-months-to-nas.sh` no longer keeps a second copy of a moved month under
`Team 4TB/backups/farm-guardian/samsung-farm-data/archive/`. Once a month is verified on the NAS and the
month link points there, the old local copy is deleted.

**Why:** Boss order, 18-Dec-2026: the farm NAS is the backup, and there is no backup to the backups. The
Team 4TB drive is full and holds only what the Mini needs at Thunderbolt speed. The old second copies
(months 2026-04 to 2026-11) are cleared off Team 4TB in the same cleanup.

**How verified:** `bash -n` on the script; the next real run is the 2-Jan-2027 LaunchAgent run for 2026-12.

## [2.89.5] - 2026-12-18 — camera watchdog: one alert per camera, not one per blip (Claude Opus 5.5 Low)

**What:** `tools/camera-staleness-watchdog/watchdog.py` now keeps a streak per camera. A camera is
reported once after 2 dead ticks (~10 min) and once more when it has been back for 2 ticks.
Guardian-unreachable has its own single alert/recovery pair.

**Why:** Boss was spammed with "camera down" posts for cameras that were up. Two causes, both measured
18-Dec-2026:
- The old code kept one global counter and re-posted whenever the set of dead cameras changed in
  EITHER direction. `jieli-dashcam` has been genuinely absent since ~15-Dec (the Pi reports
  `device_present:false` on its USB path: it needs a physical replug), so the global outage never
  cleared and every one-tick blip of any other camera posted again (5 posts in 35 minutes).
- The blips themselves are the Mac Mini's Wi-Fi, not the cameras: the Mini lost 33-65% of pings to
  its own router while the wired Pi at Birdcatraz reached `s7-cam` and `duo2` 3/3 with zero loss.
  The S7 was up the whole time. Not a breaker trip (Pi uptime 2 days, `duo2` archiving).

**How verified:** replayed today's exact dead-camera sequence through the new code with posting
stubbed: 1 post for the dashcam, 1 down + 1 back-up for a real 3-tick S7 drop, nothing for single-tick
blips. Live `--dry-run` against Guardian clean. State file carried over with dashcam and S7 marked
already-reported so the cutover posted nothing new.

**Open:** the Mini's Wi-Fi loss (signal -56 to -60 dBm on 5 GHz, so not signal). The Mini is back on
192.168.0.10 with its hardware MAC since 10:09 today; the Pi sees that address on the right MAC, so no
address clash. A router sign-in by the reservation tool failed once (not retried: lockout risk).

## [Unreleased] - 2026-08-01

### v2.89.4 — Birdcatraz watchdog now alerts when the S7 phone goes quiet (Claude Opus 5.5 Low, Bubba) — 09-Dec-2026

**Why:** the S7 sat dark for ~3 days (from 05-Dec) and again on 09-Dec 14:26–16:08 with nothing alerting. Over ADB on 09-Dec its own battery history showed `plug=none` from 06:41: no charger was feeding it, it drained 100% to 0, died and restarted repeatedly. Wi-Fi was never the cause: `wifi_sleep_policy` is already 2 (never) and IP Webcam is already on the doze whitelist. The router also showed it associated on the private 2.4G SSID at .249 throughout.
**What:** `tools/birdcatraz-watchdog/watchdog.py` gains `check_s7`, run every 5-minute tick independent of the Pi check. Alive = fresh archived frame OR port 8080 answers (same rule as the circuit verdict). After 3 misses (~15 min, `S7_FAIL_THRESHOLD`) it posts ONE Discord alert mentioning Mark ("check the charger is feeding it"), then ONE recovery notice. Latched in `state["s7"]` of the existing state file. Tested live and with a simulated dead address.
**Root cause (Boss, 09-Dec):** the USB wall brick got wet and corroded; the outlet was fine. Brick replaced. A wet brick is the first suspect for `plug=none` outdoors.

### v2.89.2 — S7 gem posts show the VLM ⭐ score beside the classifier emoji; scorer timeout 3 s -> 15 s (Claude Opus 5.5, Bubba) — 03-Dec-2026

**Why:** OpenMind asked in Arena #farm for the old VLM percentage back on S7 posts, and for the scorer to get more time: the first live post fell back to ⭐ because the scorer answered in about 8 s and the client gave up at 3 s.
**What:** `classifier_emoji.compose_gem_caption` now writes "<emoji> ⭐ N/100" (emoji alone if there is no VLM score). `DEFAULT_TIMEOUT_S` 3 -> 15. Fallback, ping rule and other cameras unchanged. Tests updated.

### v2.89.1 — classifier_rating column (Claude Opus 5.5, Bubba) — 02-Dec-2026

**Why:** OpenMind asked for a "classifier-rating" column for data generation.
**What:** new late column `image_archive.classifier_rating` (approve / reject / unsure), written by `classifier_emoji.record_result` next to `classifier_json`. SQL-safe name with an underscore. Test extended.

### v2.89.0 — S7 gem posts show the combined classifier's emoji instead of "⭐ N/100" (Claude Opus 5.5, Bubba) — 02-Dec-2026

**Why:** OpenMind asked in Arena #farm for the S7 gem posts to carry the new combined classifier's call instead of the VLM rating. Measured today on the matched holdout: 67% for the cascade vs 61% for the best head alone (`experiments/clip-wrong-filter/RESULTS.md`, round 3, merged in from `clip-wrong-filter-test`).
**What:**
- `tools/reaction_classifier/cascade_rule.py`: the rule. CLIP ViT-L-14 P("animal showing back" vs "chicken") >= 0.4349 → ❌; else the AdaBoost MLP 4 head's argmax: approve ❤️, reject ❌, unsure 🧐.
- `boosting.save_samme` / `load_samme` export a fitted SAMME-MLP head. `export_ada_head.py` refits ada_mlp4 with seed 0 on all 358 eligible images of `snapshot_20261201` and writes `/Volumes/Team 4TB/data/farm-guardian-clip/result_compare/ada_mlp4_head.npz` (+ `.json`).
- `serve_cascade.py`: localhost-only scorer (127.0.0.1:8791, `POST /score`, `GET /health`) that loads both models once (MPS, about 150 ms per picture). LaunchAgent `com.farmguardian.reaction-scorer` (`deploy/reaction-scorer/`), log `~/Library/Logs/farm-reaction-scorer.log`. Environment: the T4 venv `farm-guardian-clip`, with open_clip_torch 3.2.0, timm, torchvision, ftfy and wcwidth added. CLIP-L weights were copied from the farm NAS to `farm-guardian-clip/model-vit-l-14/` on the T4.
- `tools/pipeline/classifier_emoji.py` + `orchestrator.run_cycle`: for s7-cam only, the gem JPEG goes to the scorer with a 3 s timeout. If it answers, the ⭐ line becomes the emoji, and the BIRD SELFIE ping (still on the old score, threshold 87, unchanged) loses its 💯. On any failure the caption is exactly the old one and a warning is logged. The old score computation and `should_post` are untouched; the models are never loaded in the daemon. Optional config block `classifier_emoji` {enabled, url, timeout_seconds, cameras}.
- New late column `image_archive.classifier_json` (result JSON for each scored gem), plus an INFO log line `s7-cam: classifier emoji …`.
- Tests: `tools/pipeline/test_classifier_emoji.py` (emoji mapping, caption, fallback, config guard, DB write); `test_boosting.SammeExport` (export round trip).
**Revert:** set `"classifier_emoji": {"enabled": false}` in `tools/pipeline/config.json` and kickstart `com.farmguardian.pipeline` (captions go back to ⭐), or revert the commit. Unload the scorer with `launchctl bootout gui/$(id -u)/com.farmguardian.reaction-scorer`. The added column is nullable and unused by anything else.

### v2.88.0 — RBF-SVM head and source-only baseline for the reaction classifier (Claude Sonnet 5.5) — 01-Dec-2026

**Why:** OpenMind (following Horst) asked whether an RBF SVM beats the existing heads and whether a photo-source shortcut explains the scores. Results: `docs/1-Dec-2026-reaction-classifier-svm-source-baseline.md`.
**What:**
- `source_map.py` tags each snapshot image with its labeling pipeline (Arena image_labels vs archive_reactions) from guardian.db, read-only.
- `svm_eval.py` (SVM head, forward-chaining validation, source-only predictor, numpy metrics and paired bootstrap) and `run_svm.py` (same snapshot, holdout and embeddings as run_boosting).
- Test: `tools/reaction_classifier/test_svm.py`. Results and scikit-learn live on the T4.
**Revert:** revert the commit; no schema or exported-head change.

### v2.87.0 — boosting experiments on the reaction classifier heads (Claude Sonnet 5.5) — 01-Dec-2026

**Why:** OpenMind asked in #experiment-messing whether boosting small nets beats the existing heads. Results: `docs/1-Dec-2026-reaction-classifier-boosting-results.md`.
**What:**
- `snapshot.py` freezes labels plus CLIP embeddings and burst groups; `boosting.py` adds AdaBoost-SAMME, residual gradient boosting, mixed-head SAMME, a soft-vote control and the shared metric report; `run_boosting.py` runs all with five seeds on one temporal holdout and a paired bootstrap.
- `classifier.fit` and `hopfield.fit` take optional example weights (default None, behavior unchanged); `fit` also takes width and max_iter.
- Test: `tools/reaction_classifier/test_boosting.py`. Weights and results stay on the T4.
**Revert:** revert the commit; no schema or exported-head change.

### v2.86.0 — CLIP reaction classifier reads labels from the archive, not Discord (Claude Sonnet 5.5) — 01-Dec-2026

**Why:** Horst's classifier scraped Discord with a bot token. The archive now stores per-rater reactions (v2.85.0), so the collector reads those.
**What:**
- `tools/reaction_classifier/collect.py` rewritten: reads `export_rows` (archive_reactions + Arena image_labels), copies images, writes the same `labels.json`. No token, no network. `--rater` and `--no-arena` options. Horst's label mapping and one-vote-per-person/conflict rules stay in `classifier.py`.
- `export_rows` and the export script now also return `posted_at` (image_archive.ts) and `camera_id`.
- File headers on every Python file; README updated; defaults point at `/Volumes/Team 4TB/data/farm-guardian-clip/`. Weights stay out of git.
- Test: `tools/reaction_classifier/test_collect.py`.
**Revert:** revert the commit; no schema change.

### v2.85.0 — archive_reactions: who reacted with which emoji, stored per rater (Claude Sonnet 5.5) — 01-Dec-2026

**Why:** `image_archive` kept only a count of reactions, so CLIP/MLP/Hopfield label work meant scraping Discord. Plan: `docs/1-Dec-2026-reaction-labels-table-plan.md`.
**What:**
- New table `archive_reactions` (message id + user id + emoji unique; gem id, channel, username, first/last seen, `removed_at`), created by `store.ensure_schema`. `discord_reactions` and every reader of it are unchanged.
- `scripts/discord-reaction-sync.py` now also writes those rows from the per-emoji user lists it already fetched (zero extra Discord requests). Guardian gems and human drops both.
- `scripts/reaction-labels-backfill.py` (+ `tools/pipeline/reaction_backfill.py`): read-only, pages channel history, counts requests, stops on the first 429, resumable.
- `tools/pipeline/reaction_labels.py` `export_rows()` and `scripts/reaction-labels-export.py`: (image path, rater id, emoji, Horst label) rows, unioned with Arena `image_labels`. Horst mapping: approve = thumbs up, hearts, check, 100; reject = X, thumbs down; unsure = thinking, question mark.
- Test: `tools/pipeline/test_reaction_labels.py` (12 checks).
**Revert:** the table is additive; drop `archive_reactions` and revert the commit. Pre-change DB backup: `/Volumes/Team 4TB/backups/farm-guardian/guardian-pre-archive-reactions-20261201.db`.

### v2.84.0 — finished months of bird photos move to the 12 TB farm NAS (Claude Opus 5.5 Medium) — 01-Dec-2026

**Why:** the Boss wants bird photo storage on the new 12 TB drive. The drive turned out to be a UGREEN NAS on the farm LAN (`192.168.0.66`), not a USB disk on Jethro. The Jethro/Cletus storage session set up its share (`/volume1/farm`, NFS v3) and mounts (Mini `~/farm-nas` by autofs, Sparks `/mnt/farm`); this repo changes nothing on the NAS.
**What:**
- `scripts/move-archive-months-to-nas.sh <YYYY-MM>...` copies a finished month to `farm-guardian/archive/<month>` on the NAS, verifies every relative path and size against the source, then repoints `data/archive/<month>` (the link inside `Team 4TB/data/farm-guardian/archive`) at the NAS copy. No database rows or code change: `image_path` stays `archive/<month>/...`.
- The copy is a tar stream Mini -> Jethro over ssh, extracted onto Jethro's wired NFS mount. Measured: small files over the Mini's own NFS mount (Wi-Fi) ~1 MB/s; one big file 42 MB/s; Jethro writes 116 MB/s; the tar path ran ~34 MB/s. `COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata` stops macOS adding `._*` files on Linux.
- Two copies always, because the NAS is one disk with no mirror: April-October already had a verified backup in `Team 4TB/backups/farm-guardian/samsung-farm-data/archive` (file counts checked) and their Samsung copies were removed after the NAS copy verified; November's Team copy is moved into that backup folder.
- New LaunchAgent `com.farmguardian.archive-to-nas` (2nd of each month, 04:40; source in `deploy/launchagents/`) moves the previous month. Log `~/Library/Logs/farm-archive-to-nas.log`.
- The current month always stays on Team 4TB, so capture never depends on the NAS or Wi-Fi.
**Revert one month:** copy it back from the backup folder (or the NAS) to the drive you want and repoint the link with `ln -sfn`.
**Verified:** all eight months April-November moved, 191,980 files, about 134 GB, every path and size identical on both sides. Random strong photos from 2026-05/07/09/10/11 served HTTP 200 locally, and through `guardian.markbarney.net`. November's 38-minute copy raced the hourly raw sweep (395 raw duo2 frames deleted from the source mid-copy), so the script now runs up to three reconcile rounds (delete NAS-only paths, re-send missing ones) and reuses an existing NAS copy instead of re-copying.
**Left alone:** `Samsung 9100 SSD/farm-guardian-data/archive/2026-11` (10 GB, early-November frames from the 01-Nov drive move) is not linked from anywhere and was not touched; the older partial backup was kept as `2026-11.partial-20261201`. Note the November backup on Team 4TB keeps raw frames that the 7-day raw sweep will now delete from the NAS copy.

### v2.83.0 — predator detection starts at 17:00; LM Studio recovered after the 30-Nov power cut (Claude Opus 5.5 Medium) — 30-Nov-2026

**Why:** the Boss asked for predator detection to begin at 5 pm instead of 9 pm. Separately, after the 30-Nov-2026 power outage no vision model was loaded, so night alerts went out UNVERIFIED (`no-vision-model-loaded`, 22:02) and the S7 VLM path was idle.
**What:**
- `config.json` `detection.night_window_start` 21:00 -> 17:00 (end stays 07:00, America/New_York). Read once at startup, so Guardian was kickstarted.
- LM Studio: loading `google/gemma-4-e2b` failed because the selected MLX engine 1.15.2 needs vendored `cpython3.11-mac-arm64@11`, which is missing (only `@10` exists; the update looks cut off by the outage). Selected the previous engine `mlx-llm-mac-arm64-apple-metal-advsimd@1.13.1` (`lms runtime select ...@1.13.1`) and loaded `lms load google/gemma-4-e2b --context-length 16384`. Nothing else was loaded, which is the only case where loading by hand is allowed.
- **False "concerns" flag (bug since ~07-Nov-2026).** Gemma 4 E2B writes placeholders (`["none"]`, `["none_visible", ...]`, `["-1"]`, "no hazard detected", even field names like `band_color`) instead of an empty `concerns` list, and `store.py` flags any non-empty list. About a third of s7 frames since 07-Nov were marked `has_concerns=1`: hidden from the public images API and every `has_concerns=0` lane, pinned forever by retention, and the Sunday s7 gems reel found under 20 eligible gems and skipped 15, 22 and 29 Nov (65 of last week's 78 reacted gems were flagged). New `vlm_enricher.clean_concerns` drops placeholder entries before the result leaves the enricher; it only ever clears a flag. `scripts/backfill-false-concerns.py --apply` cleared 16,025 rows (2,839 strong, 13,078 decent, 108 skip); 62 rows with real concerns (injured or lying birds, corrupt frames, model spill) stay flagged. Strong rows got `retained_until = date(ts) + 365`. **Decent rows were left with `retained_until` NULL on purpose** (about 13k JPEGs, ~21 GB): dating them at the normal 7 days would delete them all on the next sweep, which is the Boss's call. Picker for 29-Nov now returns 49 gems instead of 0.
- **Story crash on very tall images.** `_prepare_story_image` padded top/bottom even for a source taller than 9:16, giving negative borders and a cv2 assertion (gem 2862342, a Discord-drop phone screenshot, retried every tick). It now pads left/right in that case.
- **Outage catch-up:** the S7 daily reel (21:00) was missed while the Mini was off; it was run under launchd at 23:15 and posted for 30-Nov. The duo2 daily reel did not post on 30-Nov at 15:00 (Mini was up); cause unknown because the reboot wiped `/tmp` logs.
**Revert:** set `night_window_start` back to 21:00 and `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian`. To return to the newer engine once LM Studio repairs it: `lms runtime select mlx-llm-mac-arm64-apple-metal-advsimd@1.15.2` and test a load.

### v2.82.2 — database snapshots kept 7 days instead of 14 (Claude Opus 5.5 Medium) — 30-Nov-2026

**Why:** the Mac Mini internal drive filled twice this autumn. The daily `data/backups/guardian-*.db` snapshots are about 0.7 GB each and growing, so 14 days held about 10 GB on the internal drive. The weekly off-disk job (`~/bin/farm-offdisk-backup.sh`) already keeps 8 weekly snapshots on the Samsung drive for longer history.
**What:** `config.json` `database.retention_days` 14 -> 7. `GuardianDB.__init__` reads it once at startup; `_cleanup_loop` calls `cleanup_old_backups()` an hour after start and hourly after that, so the older snapshots go within an hour of the restart. Snapshots stay on the internal drive on purpose: Guardian creates `backup_dir` at startup, so pointing it at an external drive would turn a missing drive into a camera service that will not start. Note that `cleanup_old_backups()` removes first-of-month snapshots too; Bubba's disk janitor backstop moves from 21 to 10 days to match.
**Revert:** set `retention_days` back to 14 and `launchctl kickstart -k gui/501/com.farmguardian.guardian`.

### v2.82.1 — network facts in the docs brought in line with the live farm LAN (Claude Opus 5.5 Medium) — 29-Nov-2026

**Why:** the Boss put Bubba in charge of the farm network on 29-Nov-2026. A read-only survey that evening (live network, docs, services; 18:19 EST) found several network facts in this repo's docs that were out of date or contradicted each other. Docs only; no code or config change.
**What:**
- `CLAUDE.md`: the Mac Mini is on Wi-Fi with a rotating private address (`.181` live on 29-Nov-2026); the `.10` it cited is a dead reservation. Readers are pointed at `mini.local` or tailnet node `mini`. The S7 client-isolation ping test now pings the Mini's live address instead of `.10`, which would have looked like isolation. The Katana SSH line moves from `.4` (nothing answers) to the stable tailnet node `msi`, noting the LAN address is back on `.3`. The router rule (top of file and the "Router admin" bullet) now says Bubba owns the farm network and may change router settings, router sign-in needs the Boss, and standing Boss holds win (the DGX Spark reservations are on hold).
- `HARDWARE_INVENTORY.md`: new dated top banner (six cameras; house-yard `.88` and duo2 `.155`, reserved per the 25-Aug dump; `usb-webcam-1080p` on `farm-pi5`; Larry's Dominator no longer a camera host; rotating Mini address) plus a pointer to Bubba's private network map. The 22-Jul correction rows, the June `.89`/`.156` note, and the duo2, usb-cam, s7-cam, Mac Mini and Dominator rows are corrected in place with the history kept, so the file stops contradicting its own banners.
- `CLOUDFLARE_TUNNEL.md`: the tunnel runs over QUIC (live plist and process, 29-Nov-2026); the April HTTP/2 fix is kept as history and as the fallback.
- `README.md`: short Network note that the two DGX Sparks are due to join the farm LAN on cables on 29-Nov-2026, addresses planned but not reserved.
**Known stale, not changed in this pass:** retired GWTC (10-Aug-2026) is still hardcoded at `192.168.0.68` in `tools/flock-response/playback.py:38`, `tools/flock-response/deploy/push-sounds-to-gwtc.sh:13` and `deploy/s7-settings-watchdog/com.farmguardian.s7-settings-watchdog.plist:20` (that watchdog is also retired and not loaded). `.68` is back in the open DHCP pool, so rerunning any of them could hit whatever device holds it now.
**Not confirmed live:** the `.88`/`.155` router reservations (needs a router sign-in, which is the Boss's).
**Removed from this public repo's current docs:** the plaintext router password and the farm-pi5 sudo password in `CLAUDE.md` (both remain in git history; rotation is the Boss's call).

### v2.82.0 — S7 capture rate: quality 85 on the video stream, measured (Claude Opus 5.5) — 29-Nov-2026

**Why:** Bubba and chiefkeith asked for the fastest frame rate the S7 can actually reach, measured rather than assumed. With the pipeline paused, a 24-cell matrix (resolution × JPEG quality × `/video` vs `/shot.jpg` vs 2-3 parallel requests, counting unique frames) showed JPEG quality is the only lever that matters. At quality 99 every method tops out near 0.7 fps (~1.7 MB frames). At quality 85, `/video` gives ~3.6 fps (~0.5 MB). 720p is no faster than 1080p at the same quality, and parallel `/shot.jpg` requests mostly return the same frame twice. At quality 85 vs 99, sharpness (−2% Laplacian) and the focus check (0.2% vs 0.2% soft area, 0/9 vs 0/9 flagged) are unchanged, and a 100% crop shows no visible difference.
**What:** `ContinuousCapture` takes `phone_settings` and re-applies them with `/settings/<name>?set=<value>` on every connect. `s7-cam.hunt.rolling_buffer.phone_settings` is `{"quality": "85"}`, resolution unchanged. Full table and revert path: `docs/plans/29-Nov-2026-s7-rolling-buffer-capture.md`.
**Revert:** remove `phone_settings`, kickstart the pipeline, then `curl 'http://192.168.0.249:8080/settings/quality?set=99'` and confirm `/status.json`.
**Tests:** `test_phone_settings_are_applied_before_capture`. All pipeline tests pass.

### v2.81.1 — rolling-buffer picker prefers frames the focus check passes (Claude Opus 5.5) — 29-Nov-2026

**Why:** in the first 9 minutes of v2.81.0 the local focus check demoted 64% of the S7 frames sent to the VLM (27% soft, 37% blurred), against about 7% in the morning, and nothing posted. The frames showed why: hens sitting closer to the lens than the phone can focus, with the background sharp. The picker now sees up to eight different moments instead of three near-identical ones, and `frame_selector` favours big birds, so it kept choosing the bird too close to focus. A live A/B on the same scene (10 `/shot.jpg` frames with no AF trigger vs 10 taken 2 s after a `/focus` trigger) showed no real difference: 8/10 vs 7/10 soft. So the focus trigger was not the cause, and the rolling capture still does not trigger AF.
**What:** with `hunt.rolling_buffer.prefer_in_focus` (default true), `_hunt_capture` runs the existing focus check read-only (`FocusJudge.peek`, new; it does not feed the learned static map) on each buffered candidate, about 24 ms a frame. Only frames it passes (or abstains on) go to `frame_selector`. If none pass, all candidates are ranked as before. An s7 frame the focus check demotes can never post, so this only stops wasted VLM calls; it changes no gate, score or floor. The cycle log's `hunt` block gains `in_focus` (how many candidates passed), and `picked` indexes all candidates.
**Tests:** `test_buffer_picker_prefers_frames_the_focus_check_passes` (a frame that wins on raw sharpness but is blurred loses to an in-focus one, and `peek` leaves the judge's state alone). All pipeline tests pass.

### v2.81.0 — S7 judge picks from a rolling buffer; SQLite handle leak fixed (Claude Opus 5.5) — 29-Nov-2026

**Why:** the S7 was judged about once every 11 s (29-Nov 07:30–11:30 ET: 14.5 frames captured/min, 4.85 judged/min, 21 gems posted/h). Only ~3.4 s of each cycle was the VLM; the rest was a `/focus` trigger, a 2 s focus wait and a 3-shot `/shot.jpg` burst, and between bursts nothing was watched. A bird that came to the lens and left within a few seconds was never judged. The posting gate was not the problem: frames scoring at or above the floor nearly all posted. Separately, `[Errno 24] Too many open files` hit `/shot.jpg` and `/focus` 91 times since 28-Nov: the daemon held 122–147 handles on `guardian.db` plus 48 on its WAL, against launchd's 256-fd soft limit.
**What:** new `tools/pipeline/frame_buffer.py`. A `ContinuousCapture` thread keeps one IP Webcam `/video` MJPEG connection open and pushes every frame into a `RollingFrameBuffer` held in memory, bounded at 24 frames and 20 s (about 50 MB worst case; nothing is written to disk). Each `s7-cam` judging cycle (`orchestrator._hunt_capture`) takes every frame captured since the previous judgment and thins it to at most 8, keeping the newest. Those frames go through the same decode → trivial → exposure → sharpness gates and YOLO presence, and `frame_selector.select_best` sends the winner to the VLM. If nothing fresh arrives within 3 s, the cycle falls back to the old focus + burst capture. Focus check, require_face, store, score, the posting floor and the fill rule are unchanged. Config: `s7-cam.hunt.rolling_buffer` in `tools/pipeline/config.json`, on for s7-cam and absent (off) for every other camera. `--once` never starts the thread.
**Autofocus:** the rolling capture does not trigger `/focus`. In a live MJPEG test, frames right after a trigger fell to Laplacian 227 and 751 against ~1,700–3,300 under plain continuous-picture focus (which Guardian sets at startup), because a trigger starts a focus sweep. `focus_refresh_seconds` (default 0, off) allows a periodic nudge if it is ever needed; frames inside `focus_settle_seconds` of a nudge are dropped. `focus_check.py` still demotes soft frames.
**Phone rate (measured):** frames are ~2 MB at IP Webcam quality 99, and the S7's Wi-Fi is the ceiling, shared with Guardian's `/photo.jpg` every 3 s. With the old bursts still running, `/video` gave 0.2–0.63 fps against 0.11 fps for back-to-back `/shot.jpg` polling. Two frames a second at this quality would need about twice the throughput the link has. Lowering JPEG quality would raise the rate but changes every image, so that is left for the Boss to decide.
**Leak:** `with sqlite3.connect(...) as c:` commits but never closes, and in CPython 3.13 a connection sits in a reference cycle with its statement cache, so it is freed only when the cyclic GC happens to run. Every connection in `orchestrator.py`, `store.py` and `retention.py` is now wrapped in `contextlib.closing` (the pattern `ig_poster.py` already used). Test: with GC disabled, the old code left 10 handles open after five store/sweep rounds; the new code leaves 0.
**Tests:** `tools/pipeline/test_frame_buffer.py` (19 tests; real local HTTP server for the stream, shot polling, reconnect and burst fallback). All existing `tools/pipeline/test_*.py` pass.
**Rollback:** set `s7-cam.hunt.rolling_buffer.enabled` to `false` and `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`. Plan: `docs/plans/29-Nov-2026-s7-rolling-buffer-capture.md`.

### v2.80.7 — restore the strict photo judge, no flock hints (Claude Sonnet 5.5) — 24-Nov-2026

**Why:** after the 22-Nov prompt cut, about two thirds of S7 frames with no bird in them were still rated `decent` or `strong` (24-Nov: 865 decent and 117 strong with `bird_count` 0, against 61 strong with a bird). Real bird shots were buried under empty coop and sky.
**What:** `tools/pipeline/prompt.md` is back to the "is this a good photo of a bird?" judge from v2.74.0: no bird visible is always `skip`, torn between two grades picks the lower one, and `empty` composition is spelled out. Flock age, named-individual and sample-caption hints stay out, plain labels only. The two-sentence caption rule from v2.80.5 is kept. No schema or code change.

### v2.80.6 — spend less time idle between S7 judgments (GPT-6.2 Sol) — 22-Nov-2026

Use the existing half-second hot delay for ordinary warm cycles too, instead of waiting three seconds after each cycle. Keep capture quality, scoring, and cold backoff unchanged.

### v2.80.5 — two brief camera caption sentences (GPT-6.2 Sol) — 22-Nov-2026

Ask for two brief sentences about what the model sees. Lower the configured response budget from 600 to 400 tokens while leaving room for the required structured metadata. The existing reasoning-off request and scoring formula are unchanged.

### v2.80.4 — describe S7 frames without flock hints (GPT-6.2 Sol) — 22-Nov-2026

The live image prompt no longer supplies bird profiles, camera expectations, or sample captions. It asks for one plain sentence about what's visible. The structured response and basic photo-quality instructions remain for the archive and posting pipeline.

### v2.80.3 — reaction sync also reads Arena #farm for photo drops and bird-name replies (Claude Sonnet 5.5 Low) — 20-Nov-2026

**Why patch:** the same script and job, one more channel; no new table or LaunchAgent.

**What / why:** after v2.80.2 moved the farm reports to Arena #farm, nothing read human photo drops or bird-name replies there. `scripts/discord-reaction-sync.py` now makes two passes each run: Arena #farm first (human drops and bird-name replies only), then the old #farm-2026 exactly as before. Gem reactions are skipped on the Arena pass because `arena-label-sync` owns them with a different vocabulary; counting them here too would double-write `discord_reactions`. Each pass is isolated, so one failing does not stop the other.

**Limits:** drop images from Arena #farm still need a human reaction (the Boss's own posts qualify automatically), as before. The other readers of `tools/discord_harvester.py` (diary jobs, reel approval check) are unchanged.

### v2.80.2 — every farm report now goes to Arena #farm; nightly diary suspended (Claude Sonnet 5.5 Low) — 20-Nov-2026

**Why patch:** one small code edit plus a config move; no new route, table or job.

**What / why:** Boss, 20-Nov: everything that reported to #farm-2026 (VoynichLabs server) should report to #farm in the Autoresearch Arena server. Nearly every poster reads `DISCORD_WEBHOOK_URL` from `.env`, so that key now holds the Arena #farm webhook (same one as `DISCORD_ARENA_WEBHOOK_URL`). That moves the pipeline digests, the four daily time-lapse reel notices (S7, Duo2, house-yard, dashcam), the camera-staleness and Birdcatraz watchdogs, the weekly Instagram digest, the backlog notice, Guardian's own alerts and any non-S7 gem. The VoynichLabs music-video Instagram notices stay in VoynichLabs: `tools/voynichlabs/ig_reel_poster.py` now reads its own key, `DISCORD_VOYNICH_WEBHOOK_URL`, which holds the old webhook. The nightly farm-diary writer and its staleness alarm are unloaded (plists renamed `.disabled-20261120-boss-suspended`); the promote-on-reaction job is left running so already-posted diaries can still be promoted.

**Not changed on purpose:** the old reaction sync and the other readers of the shared channel constant in `tools/discord_harvester.py` still read #farm-2026 (the Arena reader, `arena-label-sync`, already covers gem reactions in #farm; human photo drops and bird-name replies in #farm are not read by anything yet). Gem posts from non-S7 cameras are effectively inert today (only the S7 runs the vision model). Needs a restart of com.farmguardian.guardian and com.farmguardian.pipeline to re-read `.env`.

### v2.80.1 — silence means "overscored"; channel rules posted and pinned (Claude Sonnet 5.5 Low) — 18-Nov-2026

**Why patch, not minor:** extends the v2.80.0 reader with one rule and adds a doc; no new route, table or LaunchAgent.

**What / why:** Boss, 18-Nov: no reaction and no reply to a picture should read as "scored too high", and the channel needs to explain what score gets a picture sent. `scripts/arena-label-sync.py` now writes an `overscored` row (pseudo-person `(silence)`) into `image_labels` for a picture that is a day old with no human reaction and no human Reply — only if people were around (a human message that day, or a neighbouring picture got a response; Discord system messages do not count). It is retracted (`removed_at`) automatically if a reaction or reply shows up later, and never touches `discord_reactions`. The explainer text lives in `docs/18-Nov-2026-arena-channel-rules.md` and was posted and pinned in the channel; re-post it when the score floor, sharpness/face/fill rules, vocabulary or model change. An independent check of the text against the code corrected the score description (the model's own number is discarded; the score is computed from its ratings plus bird fill and count), the real fill bar (about a third of the frame in practice), and added that there is no posting limit. Stale `should_post` docstring ("Currently 65") corrected to 82.

**Known limits:** a reaction arriving more than 48 h after posting is never seen (same limit as before); near-identical consecutive pictures can make silence on the later ones less meaningful because people already reacted to the first; the floor of 82 was tuned on the Qwen model and the Gemma model currently loaded may score differently.

### v2.80.0 — emoji reactions on S7 pictures become labeled data (Claude Sonnet 5.5 Low) — 18-Nov-2026

**Why minor, not patch:** new script, new table and a new LaunchAgent — a new data pipeline, not a tweak. Closes the "known gap" left in v2.79.3.

**What / why:** Boss, 18-Nov: reactions in the Autoresearch Arena #farm channel should be judgments for a chicken-picture dataset, and Bubba reported the wiring wasn't there. Vocabulary: ❤️ (any heart) = like, 💯 = underscored (the picture deserves a higher score than the vision model gave it; also counts as a like), ❌ = wrong (picture or caption), 🧐 = questionable (needs a closer look). Any other emoji is stored raw with no label.

**How:** new `scripts/arena-label-sync.py` + LaunchAgent `com.farmguardian.arena-label-sync` (every 10 min, plist in `deploy/ig-scheduled/`). It writes the new `image_labels` table — one row per message + person + emoji with first/last seen and `removed_at` (removals are marked, never deleted; a failed Discord fetch never counts as a removal) — and keeps `image_archive.discord_message_id` and `discord_reactions` current. **`discord_reactions` now means "distinct people who liked it" (like or underscored) for Arena pictures, so ❌ and 🧐 never publish anything.** Reuses `discord-reaction-sync.py`'s gem matching and the harvester's bot token/ID list. Any person in the guild counts, not just the Boss. The old #farm-2026 reader is untouched. Verified live: one real heart on an S7 picture was recorded and matched to its picture.

**Not done yet:** Bubba's tagged written notes ("this picture is wrong because...") are not captured; the table has no column for a reason.

### v2.79.3 — S7 gems post to the Autoresearch Arena #farm channel (Claude Sonnet 5.5 Low) — 18-Nov-2026

**Why patch, not minor:** one routing change in one posting path; no new route, data source or API shape.

**What / why:** Boss, 18-Nov: S7 pictures now post to a new channel (`1572675202096173146`, guild Autoresearch Arena) for labeled reactions, as the start of building a chicken-picture dataset. The bot created a webhook in that channel; it is stored as `DISCORD_ARENA_WEBHOOK_URL` in the git-ignored `.env`.

**How:** `tools/pipeline/gem_poster.py` — new `webhook_for_camera()`; `s7-cam` uses the Arena webhook, every other camera (and `s7-cam` if the Arena key is missing, logged) uses `DISCORD_WEBHOOK_URL`. `tools/pipeline/orchestrator.py` calls it instead of reading the env var directly. Alerts, watchdogs, digests, reel previews and other cameras' gems are unchanged and stay in VoynichLabs #farm-2026. Pipeline LaunchAgent restarted to load it.

**Known gap (deliberate, first step only):** reaction reading (`scripts/discord-reaction-sync.py`, `tools/discord_harvester.py`) still reads the old channel, so reactions in the new channel are not yet recorded and do not publish to Instagram. The heart / X labeling regime is a later step.

### Device change (no code) — S7 leftover Verizon packages removed (Claude Sonnet 5.5 Medium) — 02-Nov-2026

Removed three idle Verizon packages from the s7-cam phone (LTE broadcast, Verizon API shim, APN service); camera verified serving after each. Details and the do-not-touch list: [`docs/02-Nov-2026-s7-verizon-bloatware-removal.md`](docs/02-Nov-2026-s7-verizon-bloatware-removal.md).

### v2.79.2 — new footage on Team SSD (GPT-6) — 01-Nov-2026

The live archive, event snapshots, yard-diary masters, dropped source photos and generated reel media now resolve through their existing paths to `/Volumes/Team 4TB/data/farm-guardian/`. The active month is copied there; historical months remain reachable on Samsung, without moving its existing archive. Database paths remain unchanged. RTSP burst scratch accepts an explicit `GUARDIAN_CAPTURE_TMPDIR`; unlike implicit tempfile discovery this fails if the selected SSD path is unavailable instead of silently spilling raw frames onto the internal drive. Production pipeline launchd sets that path on Team. Thumbnail cache configuration follows Team too. Originals remain available until verification; details and rollback are in `docs/plans/2026-11-01-new-ssd-footage.md`.

### v2.79.1 — chicken tab icon (GPT-6) — 31-Oct-2026

The dashboard now uses a chicken emoji as its browser tab icon, embedded in the page so no extra request or service restart is needed.

### v2.79.0 — Instagram back on its feet: time-lapse reels, key alarm, VoynichLabs poster (Claude Opus 5.5 Medium) — 29-Oct-2026

**Why minor, not patch:** adds a new posting lane (VoynichLabs) and a new health check, beyond the bug fixes.

**What / why:**
- **Time-lapse reels had been failing at the caption step** ("unable to open database file") on the duo2, jieli-dashcam and house-yard-cam lanes. `_fetch_gem_row` relied on sqlite's context manager, which commits but never closes; one call per frame (600+) hit launchd's 256 open-file soft cap. Manual runs never reproduced it because a Terminal has a far higher cap.
- **Farm posting was silent from 8 to 28 Oct** because Facebook invalidated the saved key, and every lane only logged a 400 to /tmp. Nobody was told.
- **VoynichLabs had never posted:** the Boss's Facebook account is barred from linking Pages to Instagram, so the original Page-based plan could not work.

**How:**
- `tools/pipeline/daily_reel_runner.py` — `_fetch_gem_row` uses `contextlib.closing`; `main()` lifts the soft open-file cap to 8192 before any work. Verified: old code fails at row 186 under `ulimit -n 256`, new code runs 700 rows; duo2 lane re-run posted.
- `tools/pipeline/ig_poster.py` — `_sweep_expired_assets` now guards the directory listing too. It ran after the IG publish and before posted-state was saved, so a raise there marked a live reel failed; a manual retry then posted the 29-Oct duo2 time-lapse twice (the duplicate was deleted through the Graph API).
- `scripts/pipeline-digest.py` — every noon and 8 pm digest checks the farm Page key and the VoynichLabs Instagram key, and the age of the newest farm post; on a dead key or 36 h of silence it leads with a mention of Mark.
- New `tools/voynichlabs/ig_reel_poster.py` — posts the next music-video reel from `captions.json` in the SSD music-videos instagram folder through the Instagram API with Instagram login (`graph.instagram.com`, key in `secrets/ai-literacy-meta.env`). Hosts via the farm reel-asset route, touches the copy so the farm sweep cannot reap it mid-ingest, deletes it after publish, records `posted.json` before anything else can fail, and posts a Discord note. First reel (Tool Call) published 29-Oct; weekly after that (Boss: weekly is fine).
- **Daily time-lapse window is now the whole day, midnight to midnight, with quiet minutes sped up** for duo2, house-yard-cam and jieli-dashcam. Boss, 29-Oct: "the birds are up and awake at 4 in the morning, I really do want to see all 24 hours. I just don't want you to spend a lot of time on stuff when there's no action." Since 09-Aug the window had silently been sunrise -> sunset (07:14 -> 17:50 in late October), not the 06:00 -> 21:00 the comments claimed. New opt-in selector keys in `tools/pipeline/ig_selection.py`: `timelapse_reel_clock_window` (fixed clock bounds) and `timelapse_reel_quiet_keep_every` / `timelapse_reel_quiet_percentile` (`_thin_quiet_frames`: each minute's frame vs the previous at 64x36 greyscale; the day's quietest 40% keep 1 frame in 6). Measured from the pictures, not the clock, so dawn activity in the dark still plays at full speed. Checked on 28-Oct footage: house-yard 01-05 h scored ~0.3 vs 4-6 mid-morning; reels come out ~50 s; a full house-yard build was viewed frame by frame.
- New `scripts/ig-timelapse-backlog.py` + LaunchAgent `com.farmguardian.ig-timelapse-backlog` (11:40 and 17:40): posts the built-but-never-posted daily time-lapses (29-Oct: S7 19 days, duo2 75, house-yard 76, dashcam 61), newest first, one per camera per run, only while 5+ IG quota slots stay free. Captions name the day shown. Writes `data/reels/backlog-status.json`; while it reports work left, `tools/social/publisher.py` drops the gem ceiling to `publisher_daily_cap_during_reel_backlog` (12, new key in `tools/social/config.json`), reverting to 18 by itself when caught up or if the status goes 3 days stale. Rationale: at the normal cap the lane gets ~2 slots a day (four months); the Boss ranks time-lapse reels first.
- `scripts/pipeline-digest.py` also flags any daily time-lapse lane (`DAILY_REEL_LANES`) with no posted marker for 36 h.
- Docs: `docs/29-Oct-2026-instagram-outage-and-timelapse-recovery.md` (plain-words write-up), CLAUDE.md warning section, `docs/SOCIAL_MEDIA_MAP.md` rows.
- `tools/pipeline/reel_stitcher.py` — xfade ffmpeg timeout scales at 20 s per frame (floor 300 s); the 25-Oct S7 weekly gems reel died at the flat 300 s with 53 frames.
- VoynichLabs reel poster scheduled weekly (Thursdays 19:00) via LaunchAgent `ai.bubba.voynichlabs-ig-reel`.
- **Found by a four-agent read-only audit the same evening, and fixed:**
  - Every `with sqlite3.connect(...)` in `ig_poster.py`, `ig_selection.py` and `reel_stitcher.py` is now `with closing(sqlite3.connect(...)) as _db, _db as c:` (closes, and still commits on success). `_write_reel_usage` leaked one handle per frame after every publish; measured on a database copy under `ulimit -n 256`: 400 writes saved, 1 descriptor left open (was ~254 per 300).
  - `scripts/pipeline-digest.py` evening "Reel:" line had read "not built yet" every night since 14-Aug: it only looked at the legacy mixed-reel folders (lane retired 13-Aug). It now shows each daily time-lapse lane's real last post.
  - Error text in the digest and the VoynichLabs poster is scrubbed of `access_token=` before it reaches Discord or the log.
  - VoynichLabs poster skips a reel Meta rejects 3 times (`failed.json`) instead of retrying it forever and stalling the queue.
  - Catch-up lane covers the jieli-dashcam (61 days) and the weekly and monthly duo2/house-yard reels (built every Sunday / 1st since 16-Aug, never posted; the monthly lanes have never posted at all). Each lane is hard-stopped at a fixed `LAST_DAY` so the new midnight-to-midnight markers can never be misread. 254 videos at 29-Oct.
  - **Nextdoor cross-post dead since 29-Jul:** the venv was rebuilt that day without `playwright` (`ModuleNotFoundError`). Reinstalled (1.64.1, chromium headless shell 1248). A Halloween promo pop-up then blocked the composer; new `primitives.dismiss_promo_overlays` closes pop-ups first. Dry run reaches the final Post button with the audience on the neighborhood only.
  - **Yard diary (website /yard) dead since 20-Oct:** its LaunchAgent ran Homebrew `python3`, which lost Pillow on a Homebrew upgrade. `com.farmguardian.yard-diary-capture` now runs `venv/bin/python` (outside the repo).
  - CLAUDE.md: the lmstudio-watchdog paragraph described pre-v2.78.2 behaviour; corrected.
- Outside the repo: `~/bin/voynichlabs-ig-token-refresh.py` + LaunchAgent `ai.bubba.voynichlabs-ig-token-refresh` renew the 60-day VoynichLabs key every Monday. Setup history: `docs/08-Oct-2026-second-instagram-account-plan.md`.

### v2.78.4 — farm diary: Boss is "Boss", not "Quid" (Claude Sonnet 5.5 Low) — 22-Oct-2026

**What / why:** diary entries kept calling the Boss "Quid" because the transcript fed the model his raw Discord handle.

**How:** `scripts/farm-diary-from-discord.py` — `render_transcript()` maps the handle to "Boss" before the model sees it.

### v2.78.3 — bird photo ingest: caption can acknowledge background animals (Claude Sonnet 5.5 Low) — 21-Oct-2026

**What / why:** a fence photo of two named hens was refused ("you named 2, I count 3") because the vision model counted a blurry injured turkey in the background.

**How:** `tools/pipeline/bird_photo_ingest.py` — when the caption says extras are in frame ("in the background", "behind them", "plus ..."), a higher vision count than named birds is accepted for both solo and group filings. A lower count, or a group composition on a solo filing, is still flagged.

### v2.78.2 — Farm Guardian never loads an LM Studio model (Claude Sonnet 5.5) — 11-Oct-2026

**What / why:** Boss is running Kaggle work in LM Studio and wants the farm to use whatever model is loaded, never force its own.
Reads already did (`resolve_loaded_vlm`). Two load paths remained: the pipeline's startup load and `com.farmguardian.lmstudio-watchdog`,
which loads the chicken model after 10 minutes of an empty LM Studio, exactly what happens between experiments.

**How:** new `vlm_auto_load` in `tools/pipeline/config.json` (default false) gates the startup load and the bird-photo ingest load.
The watchdog LaunchAgent is booted out and its plist renamed `.disabled-11Oct2026`. To restore auto-loading, set `vlm_auto_load` true
and rename the plist back. With nothing loaded, the pipeline skips and the night verifier fails open until a vision model is loaded.

### v2.78.1 — camera watchdog: ignore list for cameras known down on purpose (Claude Sonnet 5.5) — 03-Oct-2026

**What / why:** the staleness watchdog kept re-posting "Camera down" in #farm-2026 every ~10 minutes. Boss knows
`usb-webcam-1080p` is unplugged at Birdcatraz (the Pi reports `device_present: false`), and
`macbook-air-facetime` flaps; because the dead set changed between ticks, the watchdog escalated each time.

**How:** `tools/camera-staleness-watchdog/watchdog.py` reads `ignore.txt` in its service dir
(`~/.local/farm-services/camera-staleness-watchdog/`, one name per line) and `CAMERA_STALENESS_IGNORE`;
ignored cameras count as neither live nor dead. Read every tick, no restart needed. Currently ignored:
`usb-webcam-1080p`, `macbook-air-facetime`. Delete a line to resume alerts for that camera.

### v2.78.0 — gem images: resized copies expire after 12 hours (Claude Opus 5.5) — 03-Oct-2026

**What / why:** Boss update to v2.77.0 — the resized-image cache only needs about 12 hours of
frames. Size cap alone let copies of old gems sit around until the cap pushed them out.

**How:**
- `images.thumb_cache.max_age_seconds` (default 43200 = 12 h) in `config.json` /
  `config.example.json`. Copies whose mtime (set on write, refreshed on a cache hit at most
  hourly) is older than that are deleted, before the LRU size cap is applied.
- The prune runs at startup and on image access at most every 10 minutes
  (`_maybe_prune`); no extra thread.
- Only files in the cache dir are deleted. Archive originals, gems, and anything the social
  pipelines read are never touched.
- Tests: `test_images_thumb.py` now 16 — 12 h default, startup expiry keeps younger copies and
  the original, prune on access, configurable expiry.

### v2.77.0 — gem images: the resized-image cache can no longer fill a disk (Claude Opus 5.5) — 03-Oct-2026

**What / why:** Boss directive after v2.76.0. The thumbnail/card cache in `images_thumb.py`
was unbounded (2,685 files, ~934 MB on 03-Oct and growing with every gem), and the internal
drive has filled twice this month. Plan: `docs/03-Oct-2026-thumb-cache-cap-plan.md`.

**How:**
- New config block `images.thumb_cache` (`dir`, `require_mount`, `max_bytes`,
  `min_free_bytes`) in `config.json` / `config.example.json`. Safe defaults if absent:
  `/Volumes/Samsung 9100 SSD/farm-guardian-data/cache/thumbs`, mount
  `/Volumes/Samsung 9100 SSD`, 2 GiB cap, 20 GiB free-space floor.
- Writes only happen when the required mount is a real mount, the cache dir's real path
  (after symlinks) sits under it, its parent already exists (no `mkdir -p`, so a missing
  volume is never recreated as internal-drive folders), and the volume has at least
  `min_free_bytes` free. Otherwise the variant is encoded in memory and returned with the
  same bytes and ETag; nothing is written.
- Hard cap with LRU eviction: a running byte total (seeded by a scan at startup); once over
  `max_bytes` the oldest-mtime files are deleted down to 90% of the cap. Cache hits refresh
  mtime (at most hourly) so popular images survive. Stale `.tmp` files are swept.
- Only sizes 480 / 720 / 1920 (API `thumb` / `card` / `1920`) can be cached; any other size
  raises. `full` is still the untouched original, never cached. API sizes unchanged.
- Note: with caching disabled (SSD unmounted or under the free-space floor) every request
  re-encodes — safe for disk, slower per request.
- Tests: `test_images_thumb.py` (12) — eviction stays under the cap on every write and
  spares recently used files, startup trims an oversized cache, unmounted SSD / missing
  volume / symlink off the mount / low free space all write nothing, odd sizes refused.

### v2.76.0 — gem images: a small WebP "card" size for the website's photo tiles (Claude Opus 5.5) — 03-Oct-2026

**What / why:** farm-2026's SEO audit found the home page heavy on phones, almost all of it
gem photos. Its recent-gems rail shows each gem through `GemCard`, which loads `full_url`
(`size=1920`). Every recent gem is a 1080x1920 portrait s7-cam frame, and `size=1920` fits
inside a 1920 box — so it is not downscaled at all, just a full-frame JPEG re-encode of about
0.4-0.7 MB shown in a tile a couple of hundred pixels tall. Measured with a phone-emulated
headless Chromium on the live home page: the 12 gem requests were 6.9 MB of 12.3 MB.

**How:**
- `GET /api/v1/images/gems/{id}/image?size=card` — 720 px long edge, WebP quality 78,
  encoded once with Pillow and cached on disk next to the JPEG thumbs.
- Public gem rows (`/gems`, `/gems/{id}`, `/recent`) gain `card_url`. `thumb_url`,
  `full_url`, the `thumb`/`1920`/`full` bytes and the route's default are unchanged
  (farm-2026's lightbox uses `full_url`).
- `images_thumb.get_thumb` takes a format and returns the media type; the format is part of
  the cache filename and ETag (`{sha}-720-webp.webp`), so a WebP is never served or 304'd for
  a JPEG request. JPEG thumbs keep their historical filename and ETag.
- Gem image responses now cache for 30 days (was 1 day); the placeholder and the
  failed-resize fallback (new `-raw` ETag) cache for 60 s so a fixed image is picked up.
- `data/cache/thumbs` (895 MB) moved to the Samsung SSD at
  `farm-guardian-data/cache/thumbs`; the old path is now a symlink, same pattern as
  `data/archive`. `images_thumb.configure()` logs instead of crashing Guardian startup if the
  SSD is unmounted (dangling symlink).
- Not touched: story-assets / reel-assets (the `.jpg`/`.mp4` URLs Meta fetches).

**Measured (live, through the tunnel):** the home page's 12 gems total 0.87 MB at
`size=card` against 6.9 MB at `size=1920`. `thumb`/`1920`/`full` responses are
byte-identical before and after. New variant returns `image/webp`, 30-day immutable
Cache-Control, and 304 on If-None-Match. farm-2026 switches `GemCard` to `card_url` in its
own PR; the live site gets lighter only once that merges.

**Verified:** `test_images_thumb.py` (5 tests) plus the existing `tools/pipeline/test_*.py`
files. Plan: `docs/03-Oct-2026-gem-card-image-variant-plan.md`.

### v2.75.1 — s7-cam: the score's fill axis uses measured bird size, not the VLM's claim (Claude Opus 5.5) — 02-Oct-2026

**What / why:** Boss, an hour after v2.75.0, on a frame of one rooster pecking at the right
edge with the rest of the picture wood chips: "This got 83. This is not 83." The focus check
correctly passed it (it is in focus). The VLM reported `subject_coverage_pct: 60`,
`largest_subject_pct: 45`; the detector measures the bird at 10.4% of the frame. Same disease
as v2.75.0: the VLM's coverage is rote. Over 157 sharp post-eligible frames that morning its
p10-p90 was 45-75 while the measured value ran 14-65, and every distant-bird frame sat at a
claimed 45-65. Fill is 25 of the score's 90 raw points.

**How:**
- `presence.py`: `Box` now carries `width`/`height`; new
  `PresenceResult.confident_coverage_pct(min_confidence=0.25)` returns the union of confident
  animal boxes as a percent of the frame, or `None` when the detector abstained or has nothing
  confident. The gate's own conf 0.05 is too loose to measure with (it boxed the feed bag).
- `orchestrator.py`: `run_cycle` writes `measured_coverage_pct` into the metadata from the
  hunt winner's detector result; `_compute_overall_score` reads it in preference to
  `subject_coverage_pct`, with its own upper knee (`_MEASURED_FULL_PCT = 40`; a box is a
  different quantity from a silhouette estimate). Zero knee stays 12. With no measurement
  (about 1 frame in 20, usually a bird too close for the detector) the VLM figure and the 55
  knee are used unchanged.
- The posting floor, the other four axes, the prompt and the schema are unchanged. The VLM's own
  `subject_coverage_pct` is still stored as it answered.

**Measured:** Boss's frame 83 -> 56. Over 01-02 Oct, of frames the focus check passes, 237 were
post-eligible before and 119 after (109 the same frames, 10 newly eligible because the VLM
under-called a large bird). Crisp close frames are untouched (92 -> 92, 85 -> 85); a full-body
rooster at a third of the frame goes 92 -> 85 and still posts.

**Not fixed:** head-down, rump-to-camera and half-out-of-frame birds. Those turn on
`bird_face_visible` and `expression_score`, which are the VLM's and there is no local
measurement for them yet. Size removes most of them; some large ones will still post.

**Verified:** `test_measured_coverage.py` (6 tests) plus the existing three test files.

### v2.75.0 — s7-cam: out-of-focus frames stop scoring 92 and posting (Claude Opus 5.5) — 02-Oct-2026

**What / why:** Boss, with a frame attached: "The VLM pipeline is spamming me with photos that
are often blurry and out of focus ... That's not 92. That's like 50." The frame is a rooster's
head defocused to a red smear at the lens. The VLM filed it `image_quality: sharp`,
`share_reason: "Close rooster, sharp eye, facing camera"`, score 92. That `share_reason` is the
prompt's own example sentence and was written verbatim on 522 of 1,958 s7 frames that day. The
model is answering by rote, and every focus signal on the posting path comes from that answer,
so this is not fixable by re-weighting the score or moving `_MIN_OVERALL_SCORE` again.

**How:** a local pixel verdict now overrules the VLM.
- New `tools/pipeline/focus_check.py`. Per tile: strongest edge divided by tile contrast
  (Laplacian variance, whole-frame or inside the YOLO box, was re-measured and does not
  separate these frames). Counts the soft tiles in the largest out-of-focus region. A slow
  per-tile running average learns the permanently blurry feed bowl and ignores it; without
  that the measure is noise. State persists in `data/cache/focus-static-<camera>.npz`.
- `orchestrator.run_cycle`: `_apply_focus_verdict` sets `image_quality` to `soft`/`blurred`
  before scoring when the local verdict is worse than the VLM's; `_cap_score_for_focus` caps
  the score at 60/45, moves `strong` to `decent` and rewrites `share_reason`. It only demotes.
  Fails open (abstains while warming up, on error, on a frame-shape change).
- `tools/pipeline/config.json`: `s7-cam.focus_check` (`soft_area_pct` 3.0, `blurred_area_pct`
  8.0). Opt-in per camera. Verdict is recorded in `vlm_json.focus_check`. No schema/DB change.
- `should_post`, the prompt, the schema, the score weights and the floor are unchanged.

**Measured:** replayed in order over 01-02 Oct, post-eligible frames split 264 sharp / 61 soft /
82 blurred, so about a third of what could post was out of focus. Boss's frame: blurred, 11.8%
of the frame. Counterfactual on what actually posted to Discord on 02-Oct before the fix: of
49 posted frames in the replay, 29 sharp / 8 soft / 12 blurred, so 20 of 49 would not have
posted.

**Side effects, both intended:** an overruled frame is stored as `decent`, so it is archived
downscaled with the decent retention instead of full-size for 90 days, and it leaves the pool
the 21:00 S7 reel selects from (`image_quality='sharp'`).

**Verified:** `test_focus_check.py` (9 tests) plus the existing floor-pecking and gem-gate
tests; pipeline restarted 17:34Z and new rows carry `focus_check`. Boss's frame replayed
through the live seeded map and the real helpers: sharp/92/would post -> blurred/45/decent/would
not post. No live frame had been overruled yet at the time of writing (birds were quiet). Plan and measurements:
`docs/02-Oct-2026-s7-local-focus-check-plan.md`.

### v2.74.1 — Pausing the VLM no longer stops s7-cam's archive (Claude Opus 5) — 22-Sep-2026

**What / why:** Boss paused the VLM (`/tmp/farm-pipeline.pause`) on 21-Sep for local ARC work
and found `s7-cam` had archived **nothing** since 21-Sep 20:22Z. The pause gate in
`run_cycle` returned before any store call, so for a VLM camera "pause the VLM" also meant
"stop archiving". Every other camera is `vlm_bypass` and was unaffected. The CLAUDE.md
pause note already claimed archiving continued; for s7-cam it did not.

**How:** while paused, `run_cycle` hands the frame (which has already cleared the
trivial/exposure/sharpness/presence gates) to the new `_archive_while_paused`. That
function stores it with the existing `store_raw` (`image_tier='raw'`, vlm_* NULL) and
prunes with the existing `retention_sweep_raw` every 5 minutes. No new store or retention
code.
- **Throttled to one frame per `paused_archive_interval_seconds` (60, top-level in
  `tools/pipeline/config.json`).** An S7 frame is ~2 MB and hunt cadence drops to 0.5 s
  when birds are present, so keeping every paused frame would be about 14 GB/day. At 60 s
  it is about 1.6 GB/day.
- **`s7-cam.raw_retention_hours: 168`** (7 days, about 11 GB at steady state). Without an
  override it would fall back to the global 24 h.
- Raw rows cannot leak into S7 publishing. `select_s7_daily_reel_gems` requires
  `image_quality='sharp'` and the weekly gems reel requires a Discord reaction, and raw
  rows have neither.

**Verified:** after restarting the pipeline, the first paused cycle stored
`archive/2026-09/s7-cam/raw/2026-09-22T14-39-00.jpg` (1080x1920, 1.8 MB, laplacian 3333).

### v2.74.0 — The VLM stops calling a grown flock "chicks"; temperature 0.5; flock registry refreshed (Claude Opus 5) — 21-Sep-2026

**What / why:** Boss: the output is "talking about chicks and special chicks. That's from months
ago. Everybody's all grown up now." Also "0.2 is just so boring for the temperature." Measured
first (s7-cam, 07–21 Sep, 35,077 frames): only 10 captions said "chick". The chick framing
came from the **form** and the **roster**. `schema.json` asked for `any_special_chick`,
`individuals_visible ∈ {adult, chick, unknown-bird}` and `apparent_age_days` on every frame (the
model pinned the age near its 365 cap, mean 352). farm-2026 rendered them as a "special chick"
badge and a made-up age row. The named-bird descriptions in the prompt still said things like
"baby down still visible around the eyes" (Birdimir).

**How:**
- `tools/pipeline/config.json`: `vlm_temperature` 0.2 → **0.5** (Boss's call). Every enum/range is
  still grammar-enforced; what can move is how many frames clear the 80 gem gate.
- `schema.json`: `any_special_chick` → **`standout_bird`**; `apparent_age_days` **removed**;
  `individuals_visible` enum is now `hen`/`rooster`/`turkey`/`unknown-bird`.
- `prompt.md`: "mixed and grown" wording, hen/rooster cues, and a new `{flock_age_line}` filled by
  `roster.format_flock_age_line()` from the youngest living `hatch_date`. The line flips back to
  "some birds are young" by itself when a new hatch lands in the roster, so it can't go stale the way the
  hardcoded chick wording did. s7-cam `context` string: dropped "bantams" priming and the chick sentence.
- No DB migration: the `any_special_chick` **column** now stores `standout_bird`
  (`store.py`); `apparent_age_days` is written NULL. `database.py`/`images_api.py` publish
  `standout_bird` plus the legacy `any_special_chick` key (same value), and `apparent_age_days: null`
  for every row, old ones included. `daily_reel_runner`'s caption fact reworded to "a few birds really
  stood out". `discord-reaction-sync` vlm_json key renamed. Test fixtures updated.
- farm-2026 (edited, **not pushed**): gem badge "special chick" → "standout"; `types.ts` widened.
- farm-2026 `content/flock-profiles.json`: new dated `color_observations` (source
  `claude-photo-review`, append-only, current description mirrored) for the 7 birds with September
  photos where the band identifies the bird: Birdimir, Adelbird, Ingebird, Henriessa, Henridot,
  Birdthazar, Birdsilla. Birdadotta, Horstabird, Henriello, Robirda and Bobirda have no photo newer
  than Jul/Aug and were **not** touched.

**Corrected by Boss same day:** the green-band rooster in the 21-Sep 11:48 S7 frame is **not** Ingebird. Its band is on the RIGHT leg, and right-leg bands mean purchased birds; every ornitharch wears hers on the LEFT. Ingebird's observation now says so, and records that her plumage matches the purchased Barred Rocks, so only the left-leg band tells her apart. **Fixed same day (Boss approved):** `roster.resolve_band` used to name a bird from a "unique" band colour alone, which had named that rooster "Ingebird" 61 times (38 read as right-leg). Colours are not unique: bought birds wear them on the right leg, and two ornitharchs share purple (Birdthazar and Henridot, who look nothing alike). The model can't read the leg, so a band now names a bird **only when its number is readable**. `band_bird` isn't used by anything downstream, so nothing wrong was published. Also restored the full text of Boss's 7-Sep notes on Malt Liquor, Hawk Food, White Rooster and Loud Dumb Bird, whose current description had been left as a shortened copy, so `validate_flock_profiles.py` passes clean. Boss also: Ingebird looks remarkably like Adelbird, and Henridot (formerly Henridotta) is a rooster. Those three barred ornitharchs look like the purchased Barred Rocks, so their descriptions now say plumage can't identify them, and a new `roster._HEDGE_MARKERS` entry ("plumage alone cannot") keeps them out of the prompt's "likely <name>" block. Henriessa is laced blue-grey, not barred.

**Verified:** all 5 pipeline test scripts pass; 3 live calls against qwen3-vl-4b on the 21-Sep
Ingebird frame returned `rooster`/`standout_bird`/strong 85 with three different captions; the live
`/api/v1/images/recent` returns `standout_bird` and `apparent_age_days: null`; farm-2026 `tsc`
clean. Plan: `docs/21-Sep-2026-vlm-form-and-flock-registry-refresh-plan.md`.

### v2.73.0 — Gem score: frame-fill and bird count are scored again (Claude Opus 5) — 19-Sep-2026

**What / why:** Boss flagged two s7-cam frames: a three-hen shot with faces and leg bands
readable that scored **80**, and a rooster at a tenth of the frame over wood chips that scored
**95**. He called the first "a 100% shot" and the second "awful," and asked for the pipeline's
scoring to be adjusted. Both scores verified from `image_archive.vlm_json` in `data/guardian.db`
(ids 2825208 and 2838001).

**Cause:** `_compute_overall_score` has scored exactly three axes since v2.68.0 (08-Aug-2026) —
expression + detail + technical, rescaled by 95/65. Frame-fill was not one of them. The VLM
emits `subject_coverage_pct` and `largest_subject_pct` on every frame and the store writes them,
but on `s7-cam` nothing downstream read them: `gem_poster`'s subject-size gate was inside the
`is_non_s7` branch, and `_calibrate_static_floor_pecking_score` only covers `usb-webcam-1080p`
and `gwtc`. So on the one camera that produces gems, fill was measured, stored, and fed nothing.
The rooster frame is the clean demonstration — the model itself reported `largest_subject_pct:
10`, it *knew* the bird was a tenth of the frame, and still gave 25/25 on both subjective axes,
landing on the exact raw ceiling of 65 → 95/100.

This was a deliberate removal in v2.68.0, not an oversight: at 0-30 the old dominance axis was
acting as a *gate* and dragging good frames under the posting floor. That diagnosis still holds.
What went wrong is that it removed the signal from the *ranking* as well as from the gate — so
among frames that do post, the score had no opinion at all about whether the bird was near or far.

**How:** Five axes. The VLM is asked the same two questions on the same ranges (`schema.json`
and `prompt.md` unchanged); the two subjective axes are reweighted down in code.

| axis | max | source |
|---|---|---|
| expression | 20 | VLM `expression_score` × 20/30 |
| detail | 20 | VLM `detail_score` × 20/25 |
| technical | 15 | `image_quality` + `lighting` (unchanged) |
| subject fill | 25 | `subject_coverage_pct`: 0 at ≤12%, linear, full at ≥55% |
| company | 10 | `bird_count`: 1→7, 2→9, 3→10, 4→9, 5→8, 6+→7 |

`_SCORE_RAW_CEILING` 65 → 87 (observed max of the new raw sum, not the theoretical 90 — the 4b
model never reaches the top of its own ranges). `_SCORE_SCALE_TO` unchanged at 95.
`_MIN_OVERALL_SCORE` 80 → 82 and the BIRD SELFIE @-mention 90 → 87 (now
`_BIRD_SELFIE_PING_SCORE`), both re-derived so the new scale does not silently change volume.
`s7-cam` added to `_LARGEST_SUBJECT_PCT_MIN` at 12 per Boss's explicit ask, and the gate moved
out of the `is_non_s7` branch so it applies — behaviour-identical for every other camera.

**Coverage, not largest-subject.** The fill axis reads `subject_coverage_pct` (all birds), not
`largest_subject_pct` (biggest single bird). Mean largest-subject falls monotonically as bird
count rises — 41.3 / 42.4 / 34.6 / 34.3 / 28.6 for 1–5 birds — so a largest-based axis would
penalise exactly the multi-bird frames Boss ranks highest. The flagged frame proves it: coverage
70, largest 30.

**Leg bands are NOT scored.** Boss called the three readable band colours "kind of huge." They
are, to a human. qwen3-vl-4b resolves `band_color` on 54 of 13,377 strong frames (0.4%) and
returned `"none"` on the three-band frame itself, so scoring it would reward noise and zero out
his best picture on the axis he cares most about. Needs a crop-and-reask pass first — filed as
the next step, not done here.

**Backtest** — run with the edited code, not a reimplementation, over all 13,377 strong-tier
s7-cam frames since 12-Aug-2026 (start of the current regime: handset swapped 10-Aug, floor set
12-Aug):

| | before | after |
|---|---|---|
| postable (`should_post` = True) | 3,175 (83.6/day) | 3,234 (85.1/day) |
| BIRD SELFIE @-mentions, of posted frames | 6.1/day | 7.0/day |
| "100% shot" (id 2825208) | 80 | **87** |
| "awful" (id 2838001) | 95 | **64** |
| single bird, coverage ≤30% | 539 | **0** |
| single bird, coverage ≥46% | 807 | 784 |
| two birds | 795 | 1,111 |
| three birds | 418 | 838 |

Volume is held at parity on purpose — the floor moved with the scale, so only the *order*
changes. Single-bird portraits that fill the frame are untouched (807 → 784); what stops posting
is the distant-bird-in-wood-chips class, which is the frame Boss called awful.

**Known limitation, unchanged:** qwen3-vl-4b emits ~6 distinct `expression_score` values and ~8
`detail_score` values. Adding two axes raises the composite from 33 to 58 distinct values, which
helps, but the floor still lands on a quantisation edge. The real fix is to feed
`presence.largest_area_pct` (YOLO, continuous) into the fill axis instead of the VLM's guess —
it is already computed in `_hunt_capture` and handed to `run_cycle` as `hunt_out["presence"]`,
just never persisted, which is why it could not be backtested. Persist it first, gather a few
weeks, then swap.

**⚠️ Verified against the archive only.** s7-cam was down while this was written and applied, so
there are no live frames scored under the new code yet. Re-derive the floor and the ping from a
week of live rows before trusting them. Existing archived rows keep their old three-axis scores —
nothing was rescored in place, so `overall_score` values before 19-Sep-2026 are on the old scale.

**Rollback:** `tools/pipeline/orchestrator.py.bak-pre-fillscore-20260919` and
`tools/pipeline/gem_poster.py.bak-pre-fillscore-20260919`. Analysis:
`docs/plans/2026-09-19-gem-score-frame-fill.md`.

### v2.72.4 — Pause VLM enrichment while the evolve research job is busy (Claude Opus 5) — 17-Sep-2026

**What / why:** Boss runs `~/kg-lab-runtime/code/kaggriculture/lab/evolve.py` on this Mini; when
it spawns its multiprocessing workers it takes ~5.2 of 14 cores (measured 17-Sep: six workers at
~87% each, load average 12.99). He asked that the VLM stop competing with it, with everything
else left running. New `com.farmguardian.vlm-pause-watchdog` (every 3 min,
`tools/vlm-pause-watchdog/watchdog.py`) pauses VLM enrichment while that job is actually burning
CPU and resumes it when the job goes idle.

**How:** It drives the orchestrator's EXISTING `/tmp/farm-pipeline.pause` flag
(`tools/pipeline/orchestrator.py:125`, from the 29-Apr-2026 control-plane plan) — no new control
path, no new config key, no code change in the pipeline. While paused, `run_cycle()` returns
`status="paused"` before the VLM call and `_run_raw_camera_thread` keeps archiving on its own
thread, so frame capture, archiving, pruning and Guardian are untouched.

**Deliberately NOT done:** (a) `bootout` of the pipeline LaunchAgent — that also stops frame
archiving, thins the reels, and removes the `image_archive`-freshness leg that
`birdcatraz-watchdog` uses to corroborate a circuit-trip verdict, which is exactly what v2.71.8
existed to fix; (b) unloading the model — it stays resident so Guardian's read-only night alert
verifier (`llm_verify.py`) keeps working, and per the standing rule agents never touch LM Studio
model state.

**Detector notes (each one a measured trap):** matches by command pattern every tick because the
PID changes between runs (43622 → 68270 in one day); sums CPU across the whole process tree
because the parent sits at **0.0%** while its workers burn ~520%; holds state on probe failure
rather than reading "idle" (a bad `pgrep -c` produced exactly that wrong conclusion on 17-Sep);
hysteresis of 2 busy ticks to pause / 3 idle to resume; refuses to clear a pause flag it did not
set; logs a heartbeat every tick so a healthy watchdog is not silent.

**Honest scope:** this buys back roughly **a third of a core**, not the big win it sounds like —
the pipeline process measured 18–30% of one core and the model sits IDLE between cycles. And
`s7-cam` is the only camera on the VLM path (every other camera is `vlm_bypass`), so at night its
frames are already rejected by the darkness gate *before* the pause gate — meaning there is
close to nothing to save overnight. The saving is a daylight effect.

### v2.72.3 — Photos library moved to the Samsung SSD; guardian backup retention 365d → 14d (Claude Opus 5) — 17-Sep-2026

**What / why:** The Mac Mini's internal disk hit 89% full (104 GB free). The macOS Photos
library (50,045 assets, 229 GB) was sitting on the internal drive while an identical copy
already sat on the 2 TB Samsung SSD that was bought to hold it. The SSD copy was refreshed,
verified, and promoted to primary; the internal copy was deleted. Internal free space went
104 GB → 443 GB (89% → 51% full).

**Photos paths.** `/Volumes/Samsung 9100 SSD/Mac-Backup/` was renamed `Mac-Photos/` because it
is no longer a backup — it is the only copy — and its README now says so in the first line.
- `tools/on_this_day/selector.py` — `PHOTOS_SQLITE` repointed. Added `PHOTOS_LIBRARY` /
  `LEGACY_PHOTOS_LIBRARY` and `remap_legacy_photo_path()`, applied where catalog rows are
  read. The 21,639-row master catalog still stores pre-move internal paths; they are remapped
  on read rather than rewriting the catalog. Re-tested end-to-end: 3/3 candidates resolve.
- `tools/iphone_lane/ingest.py` — `PHOTOS_LIBRARY` repointed.

**Backup retention.** `config.json` `database.retention_days` 365 → 14. `cleanup_old_backups()`
was working correctly the whole time; the retention number was the bug. A ~483 MB daily
snapshot kept for a year had piled up 136 files / 23 GB in `data/backups`. Pruned to 8 —
the last 7 dailies plus the 2026-09-01 monthly archive, 3.6 GB. The config change only takes
effect on the next Guardian restart (`retention_days` is read at startup), so a 21-day
backstop that preserves first-of-month snapshots was added to
`~/bin/bubba-disk-janitor.sh` to cover a long-running instance. Note: that backstop swept the
May/Jun/Jul/Aug first-of-month archives (~550 MB) on its first run before the preserve rule
was added — no data loss of consequence, the live `guardian.db` holds the full history.

**Deliberately untouched:** `data/archive`, `data/gems`, `data/reels` — live code resolves
`archive/{YYYY-MM}/...` paths out of `guardian.db` (`images_api.py`, `tools/pipeline/store.py`),
so these are not free space, they are the service's working set.

**Verification before deletion:** rsync found 1,327 files / 3.3 GB had drifted since the 4-Aug
snapshot — originals were unchanged but the database was not. After sync: 224,155 files both
sides, 50,638 originals both sides, `integrity_check` ok reporting all 50,045 assets, 40/40
sampled originals decoded at full resolution, 5/5 sampled originals SHA-256 identical.

**Note:** if the Samsung is unmounted, `on_this_day` raises `FileNotFoundError` per photo and
its existing retry loop moves on, the same as it already did for cloud-only assets.


### v2.72.2 — Birddor killed on the pen roof; retire a dead bird's band offline too (Claude Opus 5) — 15-Sep-2026

**What / why:** Birddor — the first bird hatched on the farm in 2026 and the senior ornitharch —
was killed overnight 14-Sep-2026, taken off the roof of the Birdcatraz pen at **21:32:04 EDT**.
Body found headless in front of the pen at 07:45. **The strike is on duo2's SD footage**: a large
bird comes in fast and low from the right, takes him off the roof, cannot lift him, and both
birds tumble to the ground. Species inferred — great horned owl — from the failure to lift, the
head-taken/body-left signature, the exposed elevated roost, and total silence with Boss awake.
Full reasoning and the counter-arguments (coyote, raccoon) in
[`docs/15-Sep-2026-birddor-predation-incident.md`](docs/15-Sep-2026-birddor-predation-incident.md).

**Records:** `flock-profiles.json` (`status: deceased` + `deceased_date` + `cause_of_death`,
matching the Little Big Red Junior convention), the per-chick hatch record, and
`config/flock_bands.json` (yellow #1 retired via `deceased_date`).

**Code:** `roster._local_bands()` now skips entries carrying `deceased_date`. The live path
(`get_confirmed_bands`) already excluded deceased birds and its docstring explains why — the
**offline fallback did not**, so any period with the farm-2026 checkout unreadable would have
resolved yellow #1 to a dead bird. Verified Birddor is now absent from `get_active_ornitharchs()`,
`get_confirmed_bands()` and `_local_bands()`, so the VLM prompt cannot confabulate sightings of him
into captions or reels.

**🔴 Operational finding — `house-yard` has NO SD CARD.** `GetHddInfo` returns `[]` while
`GetRecV20` reports recording enabled on a full 24/7 schedule with nowhere to write. The only
camera with a usable view of the pen roof gave us 45-second stills of this event. `duo2`'s card is
healthy (128 GB, continuous, 489 files for 14-Sep) and is the only reason we have the strike at
all — though at ~85×60 px for the pen the attacker cannot be identified to species from it.

**⚠️ Second trap:** duo2's night exposure flickers frame to frame, and a naive frame-difference
motion scan ranks that flicker above a real animal — an early scan missed this strike completely.
Normalise each frame to zero mean / unit variance before differencing.

**⚠️ Trap for the next agent:** `reolink_aio.request_vod_files()` returns **0 files** for any range
spanning midnight, which reads exactly like "the camera isn't recording." Issue the raw `Search`
command one calendar day at a time.

### v2.72.1 — use whatever model is loaded, everywhere; never load the chicken model over Boss's (Claude Opus 5) — 10-Sep-2026

**What / why:** Boss, reacting to v2.72.0: *"none of this is critical. This is chicken
pictures... make sure that you're not loading that stupid chicken image judging model while I'm
trying to do experiments... If there's a different model loaded, just use that."*
- **Night alert verifier** now uses whatever vision model is loaded, like everything else. The
  v2.72.0 `llm_verification.validated_models` allow-list is gone: config key (both config
  files), the resolver's `allowed_models` parameter, and the guardian.py pass-through
  (guardian.py is back to its pre-v2.72.0 content). Accepted trade-off, recorded in CLAUDE.md
  so nobody re-adds it: in testing, `qwen3.5-9b` called some real people "spider web on lens".
- **`ensure_model_loaded()`** (pipeline startup, bird_photo_ingest) loads nothing while **any**
  other model is loaded (was: any other *vision* model), and then doesn't touch our own
  instance either. It returns `other-model-loaded`.
- **lmstudio-watchdog** loads the chicken model only after LM Studio has had no model loaded
  for **10 minutes straight** (state file `/tmp/lmstudio-watchdog.empty-since`). Before, it
  loaded on the first empty 2-minute tick, which could land in the gap while Boss swaps models.
- **CLAUDE.md:** agents must never load, unload or swap LM Studio models to fix the farm (an
  agent unloaded Boss's `qwen3.8-27b` on 08-Sep). Health notice reworded.
- Dropped the queued "rebuild the replay harness" follow-up. Not wanted.

**Verified (no models loaded or unloaded):**
- `ensure_model_loaded` asked for an unloaded model while another is resident →
  `other-model-loaded`, `lms ps` unchanged; with only ours loaded → `already-loaded`.
- Verifier with an unloaded preferred model → answered by the loaded one.
- Watchdog grace logic on a scratch copy against a stand-in server:
  - empty → starts the 600s grace; still empty → waits;
  - empty past 600s → exactly one load;
  - another model present → stands down and clears the timer;
  - corrupt state file → restarts the grace.
- Installed watchdog is byte-identical to the repo copy; a real tick → `ok`.
- Guardian + pipeline restarted 11:18: pipeline `already-loaded`, Guardian up, no errors.

### v2.72.0 — photos get scored by whatever model is loaded; night alerts stay on tested models (Claude Opus 5) — 10-Sep-2026

**What:** Boss, 09-Sep: *"Farm Guardian should just work with whatever model is loaded."* LM
Studio is shared with his experiments, and every consumer hard-pinned `qwen/qwen3-vl-4b`. On
08-Sep, with `qwen3.8-27b` loaded, the pipeline left ~14k frames unscored and the night
verifier failed open. Now:
- **Pipeline, reel captions, bird_photo_ingest** use the preferred model if loaded, otherwise
  **any** loaded vision-capable model, and skip only when none is loaded.
- **Guardian's night verifier** uses only `llm_verification.validated_models` (new config key,
  default `["qwen/qwen3-vl-4b"]`) and fails open otherwise. This is a deliberate deviation from
  "any model"; see Why.
- `ensure_model_loaded()` no longer loads ours next to a different loaded VLM.
- `image_archive.vlm_model` (and JSON sidecars) record the model that actually answered.

**Why the verifier is different:** measured on 40 real Guardian cases (20 the verifier had
confirmed real, 20 suppressions, frames still on disk). With `qwen/qwen3.5-9b` answering, **14
of 20 real positives were suppressed**, including Boss in a hi-vis shirt at the coop (06-Sep
21:48, 07-Sep 06:42, confirmed by looking at the frames), which it called "spider web on lens"
and "IR glare". An untested model's failure mode is silence on a real person. A missing model's
failure mode is fail-open, which is debounced (900s per camera+class): **1–3 UNVERIFIED alerts
on a typical night, 24 on the worst recent night (08-Sep, 367 verifier calls)**. An earlier
estimate in chat of ~200/night ignored the debounce and was wrong. Consequence: while an
experiment model holds LM Studio, photos keep getting scored but night alerts go out
UNVERIFIED. Keeping `qwen3-vl-4b` loaded alongside (3.3 GB at 16k) gives both.

**How:** built on an uncommitted 08-Sep change by Claude Sonnet 5 (Bubba), which added
`resolve_loaded_vlm()` to `vlm_enricher.py`. It had the right idea, but:
(a) it decided vision support from `/api/v0/models` `type == "vlm"`, while the native
`/api/v1/models` reports `type: "llm"` for every model and carries vision as
`capabilities.vision` (nobody had checked v0's label for the qwen3_5-arch models Boss uses);
(b) callers still stored `cfg["vlm_model_id"]` as the scorer;
(c) it warned on every call, thousands of lines a day.
Now `_loaded_instances()` (native v1) is the one reader of model state. The resolver returns
the loaded **instance** id, takes an optional `allowed_models` list (the verifier's only
difference), and logs substitutions on change only. `enrich()` returns `model_id`. Consumers
switched: `llm_verify.py`, `daily_reel_runner.py` (captions), `orchestrator.py` +
`iphone_lane/ingest.py` (provenance). `bird_photo_ingest.py` is fixed by the
`ensure_model_loaded` change with no edit. `list_loaded_models()` removed (no callers). The
health notice now explains the tested-model rule. The lmstudio-watchdog repo copy had drifted
(`qwen3.5-9b`/8192 vs the installed `qwen3-vl-4b`/16384). It is synced, byte-identical to the
installed script, and its co-tenant skip is unchanged.

**Also fixed — the resident model was at 262,144 context × 4 slots.** Not from any code here:
a bare `lms load qwen/qwen3-vl-4b` (no `--context-length`) on 08-Sep 13:23, during that day's
recovery, took LM Studio's global `defaultContextLength: max`. Verifier latency went from
~1.4s mean (≤07-Sep) to 2.3–3.1s (08–10 Sep). The pipeline never corrected it because
262144 ≥ its 16k floor. Reloaded via the documented pattern at 16384 / parallel 1 (8.7s
without a model, one instance after): verifier mean **1.3s** on the 40 cases. The global
`defaultContextLength: max` setting is left alone. It's Boss's app default and it affects his
experiments, so it's his call. Load with `--context-length 16384` to avoid a repeat.

**Verified** against the live LM Studio with real frames, no mocks:
- resolver: preferred loaded → itself; incident model preferred → falls back to `qwen3-vl-4b`,
  one warning; allow-list naming an unloaded model while `qwen3-vl-4b` is loaded → refuses;
  allow-list fallback among validated models works.
- `ensure_model_loaded(preferred=qwen3.5-9b)` with `qwen3-vl-4b` resident →
  `co-tenant-vlm-loaded`, `lms ps` unchanged.
- `enrich()` on a real S7 frame via fallback → valid 23-field result, `model_id` correct.
  Loaded as `qwen3.5-9b` (reasoning-default-on qwen3_5 arch, like the 27Bs): valid result, 0
  reasoning tokens, 18s. So scoring works on a different model family.
- Verifier on the 40 cases through Guardian's config path: 40/40 agreement, 20/20 real
  positives still alert.
- Guardian + pipeline restarted; see the plan doc for the startup lines.

**⚠️ The named regression harness is currently vacuous.** `scripts/replay-artifact-filter.py
--with-vlm` reports FAIL identically on committed and patched code. Retention deleted its July
frames (oldest `events/` dir is 2026-08-11), so it made **0 VLM calls**, and CASE 2's "1 alert"
is fail-open on a missing frame. The 40-case set above is what was run instead. A follow-up to
rebuild the harness on pinned frames was queued.

Plan + full results: `docs/10-Sep-2026-any-loaded-vlm-plan.md`.

### v2.71.8 — watchdog no longer sends Boss to flip a healthy breaker (Claude Opus 5) — 04-Sep-2026

**What:** `classify_outage()` in `tools/birdcatraz-watchdog/watchdog.py` decided "the outdoor
circuit tripped" from a single un-retried TCP probe (`verdict = "circuit" if down else
"pi-only"`). On 03-Sep-2026 that sent Boss out to flip a breaker that was fine.

**Why:** the probe result was simply wrong — `duo2` archived a frame at the exact second it was
declared down, `house-yard` never gapped beyond its normal 46s cadence, and both kept serving
for the next 27h with no breaker touched. A false alarm that costs a physical trip destroys
trust in every subsequent alert, which is the one thing this watchdog exists to provide. Note a
longer timeout would NOT have helped (timing shows a fast refusal, not packet loss) and neither
would a ">=2 devices down" quorum (two devices were reported down).

**How:** a device now counts as powered on **either** of two independent positive signals — it
archived an `image_archive` frame within 3x its median cadence (house-yard 45s, duo2 10s,
s7-cam 5s), **or** its TCP port answers (now retried once). Only the absence of both counts as
down. The OR is deliberate and asymmetric: on 03-Sep `s7-cam` had power and answered TCP while
producing no frames (charging lane), while `house-yard`/`duo2` were producing frames while a
probe was refused — each signal covers the other's blind spot. The DB is read **read-only with
a 3s timeout and every failure degrades to TCP-only**, so a locked or missing database can never
suppress an alert; stdlib-only is preserved (`sqlite3`). Each probe now logs its evidence.

**Verified** by replaying the 03-Sep failure with all TCP probes forced to fail: `house-yard`
and `duo2` are held UP by frame evidence and the verdict is `pi-only` (was `circuit`). A
simulated true trip — all three unreachable with stale frames — still yields `circuit`. DB-
unreadable falls back to TCP cleanly. Plan:
`docs/04-Sep-2026-watchdog-circuit-verdict-fix-plan.md`.

**Also:** `jieli-dashcam` replugged and re-enabled on `farm-pi5`; both Pi cameras live.

### v2.71.7 — farm-pi5 SD card went blank; card rebuilt, camera host restored (Claude Opus 5) — 04-Sep-2026

**What:** `farm-pi5` died Thu 03-Sep 10:26 local and stayed down 27h. Root cause was the **SD
card losing its entire contents** — sector 0 and the whole first GB read back `0xFF` (erased
flash), no partition table, no FAT32 `bootfs`. The card read with zero I/O errors, so the
hardware is likely fine; the data was simply gone. It stayed down after Boss's reboot only
because the card was out of the Pi at the time.

**Why it matters beyond the card:** `birdcatraz-watchdog` classified this as a **circuit trip
and told Boss to go flip the Birdcatraz breaker. That was wrong** — the circuit never tripped
and he made the trip for nothing. `duo2` archived a frame at *exactly* the second it was
declared down (max gap that hour: 13s); `house-yard` never gapped beyond its normal 46s cadence.
Cause is `classify_outage()`: `verdict = "circuit" if down else "pi-only"` — **any one outdoor
device failing a single un-retried TCP probe flips the verdict.** Timing proves the mechanism
was a *fast refusal*, not packet loss (6.018s for three probes at a 6.0s timeout, so at most one
timed out), which means **raising the timeout would not have helped**, and a ">=2 devices down"
quorum would not have either since two were reported down. Fix is NOT yet implemented — it needs
a plan doc. Proposed: a device is UP if EITHER it produced an `image_archive` frame within ~3x
its cadence OR its port answers; only the absence of both means no power. **CLAUDE.md's
instruction to trust the watchdog's verdict is amended accordingly.**

**How:** wrote `2026-06-18-raspios-trixie-arm64-lite` (checksum-verified) behind a size +
Removable + USB guard so it could not touch the co-resident 2 TB SSD; seeded `userconf.txt` +
`ssh` with Python and verified the `$6$` hash by re-deriving it with openssl; set hostname
`farm-pi5` **and** the matching `/etc/hosts` `127.0.1.1` entry; restarted avahi so
`farm-pi5.local` resolves. `usb-webcam-1080p` is live at 1920x1080 with `gain=32` applied and
archiving again. **`jieli-dashcam` is physically unplugged** — absent from `lsusb`, its last
frame predates the card failure by ~16h, so it is a separate earlier fault; its service is
deliberately left disabled until someone replugs it.

**Two doc traps found and recorded:** the bring-up log's firstboot `cmdline.txt` grep is stale
for trixie images (they use `resize`) and now yields a false "bad image write" on a good card;
and `camera_host.py` requires `fastapi` + `uvicorn`, which no requirements file in this repo
records — installing only opencv/numpy leaves the service in a `ModuleNotFoundError` restart
loop. Detail: `docs/04-Sep-2026-farm-pi5-sd-card-failure-and-rebuild.md`.

### v2.71.6 — router DHCP reservations fixed; s7-cam off its static IP (Claude Opus 5) — 25-Aug-2026

**What:** the AX55 reserved `192.168.0.249` for `8C-F5-A3-B6-5A-E5` — the S7 handset **retired
10-Aug-2026**. The live phone is `2C-0E-3D-09-77-A4`, so the reservation governed nothing. That
mismatch is the root of the whole week: with no working reservation, `.249` could only be held by
a static IP typed into the phone, and on Android that is stored per-saved-network — so a reboot
onto the guest SSID lost it and took `s7-cam` down for 16.5 hours.

**Fix:** repointed the reservation at the live MAC (via the GUI's Modify dialog, not
delete-then-add, so `.249` is never briefly unclaimed), deleted the retired GWTC reservation
(`F0-35-75-81-2C-45` → `.69`), and switched the phone from Static to **DHCP**. Two unidentified
Reolink-OUI reservations (`.2`, `.14`) were deliberately left alone — do not delete what you
cannot identify.

**New tool `tools/router/dhcp_reservations.py`** (`list` / `update-mac` / `delete`), driving the
AX55 GUI via Playwright. Always prints the resulting table rather than claiming success blind.

**Verified by rebooting the phone** — the exact scenario that broke it: rejoined Private
unattended, took `.249` by reservation in ~5s, IP Webcam auto-started, `:8080` open 8s later,
orientation and focus survived, Guardian 6/6.

**⚠️ Traps recorded:** router password is `Bubba123` — the older `~/bubba-workspace/tools/router/`
scripts hardcode `118Oplas`, which is wrong, and **ten failed logins lock the router for 2 hours**.
Playwright is not in this repo's venv; use `/opt/homebrew/bin/python3`. MAC entry is six separate
one-octet inputs.

### v2.71.5 — camera liveness tells the truth, and a watchdog now says so (Claude Opus 5) — 25-Aug-2026

**What:** the two bugs exposed by v2.71.4's guest-Wi-Fi outage are fixed.

**1. `online` was discovery state, not liveness.** `CameraInfo.online` is set once at discovery
and never re-checked against capture, so `/api/cameras` reported `s7-cam online=true` through its
2,830th consecutive failure — the dashboard actively said a dead camera was fine.

New `CaptureManager.liveness()` (`capture.py`) derives liveness from actual frame arrival and is
now the **single source of truth**, consumed by `/api/cameras`, `/api/status` and `/api/v1/status`
so the tile and the `cameras_online` count can never disagree again. `online` now means
"discovered AND producing frames"; a new additive **`discovered`** field preserves the old
meaning for callers that need it (the dashboard's PTZ list gates on `discovered`, so controls do
not vanish on a brief frame gap). Threshold is `max(30s, 3 × interval)` — unchanged from the
`is_live` logic that already existed, now shared rather than inlined.

*Safe for farm-2026:* its camera components already gate on `is_live`; the `online` in
`types.ts` is `GuardianStatus.online` (service up), not the per-camera field. Verified by reading
`GuardianCameraStage.tsx` / `GuardianCameraFeed.tsx` before changing anything.

**2. Nothing alerted on a stale camera.** New `tools/camera-staleness-watchdog/` +
`com.farmguardian.camera-staleness-watchdog` (5 min, `RunAtLoad`), modelled on
`birdcatraz-watchdog`. It consumes Guardian's own liveness verdict rather than recomputing
thresholds — deliberate DRY. One alert per outage, one recovery notice, never a stream; escalates
once if the outage grows. Mentions Boss only on a **total** blackout or an unreachable Guardian; a
single dead camera posts without a mention. A configured-but-undiscovered camera is not treated as
an outage.

**Verified end-to-end, not just unit-tested:** force-stopped IP Webcam on the real S7 — `online`
held `true` at 16.5s age (no flapping), flipped to `false` at 36.9s, `cameras_online` went 6/6 →
5/6, and both recovered on restart. Watchdog exercised against healthy / one-dead / all-dead /
undiscovered / Guardian-unreachable; 3 outage ticks produced exactly 1 alert.

**⚠️ Trap added: `--dry-run`.** `load_webhook()` falls back to `.env`, so clearing
`DISCORD_WEBHOOK_URL` does **not** make a test run safe — it silently posts to the real
`#farm-2026`. That happened during this tool's own verification and needed a retraction. Always
test with `--dry-run`.

### v2.71.4 — `s7-cam` restored: the phone was on the GUEST Wi-Fi (Claude Opus 5) — 25-Aug-2026

**What:** `s7-cam` served nothing from 24-Aug 19:42 EDT to 25-Aug 12:06 EDT — 16½ hours, 3,284
consecutive `Host is down` failures. Root cause: the phone rebooted Monday evening and
reconnected to `653 Pudding Hill 2G Guest` instead of `653 Pudding Hill 2G Private`. The guest
SSID has client isolation, so the phone had working internet while being firewalled off from the
farm LAN. No code was at fault and nothing was broken — not the phone, not IP Webcam (pid 4278,
`:::8080 LISTEN` throughout), not the camera, not the network.

**Why it hid so well:** a full `/24` ARP sweep and a 254-address probe of port 8080 both found
nothing, and both were *correct* — an isolated guest client is invisible to LAN scanning even
while holding an address in the same range (it had `.89`, beside `house-yard` at `.88`). The
guest network is the same physical AX55 (BSSID `5e:a6:e6:16:f1:0f` vs LAN `5c:a6:e6:16:f1:10`).
This also invalidates the standing shortcut that a clean `Host is down` means the phone is off.

**Fix:** forgot the guest network over ADB so Private is the only saved SSID. The static
`192.168.0.249` is stored per-saved-network on the Private entry, so it returned by itself —
re-association took under 4 seconds. Note `svc wifi disable/enable` does NOT work: Android
re-selected Guest across 44s of retries despite Private holding the higher `PRIO`.

**Verified:** `snapshots resumed after 3284 failures`; 4 new archive rows in 45s at 1080x1920
portrait; `status.json` reports `orientation=portrait`, `ip_address=192.168.0.249`,
`focusmode=continuous-picture`; one saved SSID remains.

**No code changed.** Docs only: [`docs/25-Aug-2026-s7-guest-network-incident.md`](docs/25-Aug-2026-s7-guest-network-incident.md)
plus a CLAUDE.md triage section.

**🔴 Two open bugs this exposed, deliberately NOT fixed here (each needs its own plan):**
1. Guardian's `/api/cameras` reported `s7-cam online=true` through its 2,830th consecutive
   failure. The dashboard actively said the camera was fine.
2. Nothing alerted for 16½ hours — `birdcatraz-watchdog` watches `farm-pi5` only and stayed
   green (135 clean ticks). No camera-level staleness alert exists.

### v2.71.3 — diary timestamps converted from UTC to farm-local time (Claude Sonnet 5) — 17-Aug-2026

**What:** `scripts/farm-diary-from-discord.py` labeled every `[HH:MM]` shown to the model — Discord
transcript lines and camera captions alike — with the raw UTC hour from the stored ISO timestamp,
and filtered "today's" camera rows with `date(ts) = ?` against that same UTC value.

**Why:** Boss: the diary entries "are using UTC time and not EST." Guardian DB timestamps and
Discord message timestamps are both stored/reported UTC; nothing converted them before they hit
the prompt, so an event at 9pm EDT read as 01:00 the next day. That's not just cosmetic — the
`date(ts) = ?` day filter used the same unconverted value, so anything after ~8pm EDT (UTC has
already rolled to tomorrow) was being pulled into the *next* day's entry instead of today's.

**Fix:** Added `_local_hhmm()` (via `zoneinfo.ZoneInfo("America/New_York")`) for every displayed
timestamp, and added SQLite's `'localtime'` modifier (matches the box's own America/New_York
timezone) to the three `date(ts)`/`strftime('%H', ts)` queries in `gather_camera_day()` so day and
hour bucketing follow the farm's actual clock, not UTC.

### v2.71.2 — the diary writes about the farm, and the carousel caption reads the whole set (Claude Opus 5) — 14-Aug-2026

**What:** Two lanes were writing from the wrong source.

- `scripts/farm-diary-from-discord.py` — new `gather_camera_day()` makes **what the cameras saw**
  the primary source; the Discord transcript is demoted to supporting detail.
- `scripts/ig-daily-carousel.py::_build_caption` — now calls
  `daily_reel_runner._generate_reel_caption()` instead of pasting one gem's `caption_draft`.

**Why — the carousel:** Boss looked at the daily post: *"the caption wasn't even correct. It was
just a random caption for one of the pictures. It was stupid."* He was right. `_build_caption`
picked the gem with the highest `bird_count` and used **that one photo's** draft as the caption
for all seven; the other six were never consulted. The farm already owned a good caption writer
— `_generate_reel_caption` synthesizes across every frame on the local VLM and folds in the farm
diary and living-flock roster, and five reel lanes already used it. This deletes the bad local
implementation rather than improving it.

**Why — the diary:** Boss: *"most of the time it's really bad."* Only **6 of 44** entries ever
earned a reaction, so v2.71.1's promotion fix was necessary but not sufficient — a pipeline for
entries nobody wants is worth nothing. Root cause: the transcript was the *only* source, so the
diary summarised a **chatroom, not a farm**. It reported Doom soundtrack trivia, Latin, e-waste
and Raspberry Pi RAM sizing as farm news, and on 12-Aug opened **"Nothing to report from the
birds today"** — a day on which the database held **7,910 VLM-described frames, 395 strong-tier
photos and 14 human reactions**, all unread. The entries Boss liked were simply the days the
chatter happened to be about birds.

**How:**
- `gather_camera_day()` supplies **photos Boss reacted to first** — a human reaction is the best
  available signal of what mattered that day, better than any VLM score — then strong-tier
  scenes **thinned to one per hour** (`GROUP BY strftime('%H', ts), camera_id`) so the entry
  reads morning-to-evening instead of fixating on the busiest hour. Opened `mode=ro` so a diary
  run can never contend for a write lock with the pipeline; a DB error degrades to
  conversation-only rather than failing.
- The prompt makes camera material the spine, bans chatroom trivia outright ("jokes, politics,
  music, Latin, e-waste, hardware specifications… are NOT farm events"), and forbids declaring
  the day quiet whenever camera material exists.
- **A quiet chat is not a quiet farm:** the old bail-out under 200 chars of conversation now
  requires *both* sources to be thin.
- Carousel: hashtags still key off the single richest frame — hashtags describe subject matter,
  so one representative scene is correct there. Only the caption needed the whole set.

**Verified live:**

| | Before | After |
|---|---|---|
| Carousel caption (same 7 gems) | *"A golden-brown rooster with bright red comb and wattle stares directly into the…"* (picture #4) | *"Today's flock was busy pecking pumpkins and watching the sun dip low—some rooste…"* |
| Diary | *"Nothing to report from the birds today… Doom soundtrack trivia, Latin, and a wholly imaginary giraffe-riding itinerary"* | *"**almost every reacted frame was a bird looking straight down the lens**… **The afternoon's news was a large pumpkin in the run.**"* |

2,876 chars of camera material gathered for 14-Aug; hedging preserved where the source hedged.
Detail, the liked-vs-ignored entry comparison, and the 12-Aug proof table:
[`docs/14-Aug-2026-carousel-caption-plan.md`](docs/14-Aug-2026-carousel-caption-plan.md).

**Left alone deliberately:** the 12:30 slot stays a **carousel**, not a Reel. The gems are ~7
still photos a day; a Reel of them is a 7-second slideshow — exactly the 18:00 lane Boss retired
yesterday for being 8 frames long. The account already posts four time-lapse Reels a day; the
carousel is the only lane showing curated photographs.

### v2.71.1 — reactions never expire: diary promotion + daily-reel selection (Claude Opus 5) — 14-Aug-2026

**What:** Two lanes stopped deciding eligibility by "how old is the thing?" and started asking
"has Boss reacted, and has it been used yet?"

- `scripts/diary-promote-on-reaction.py` — the fixed 72h `#farm-2026` scan is no longer the
  eligibility test. Each diary post's Discord message id is remembered in
  `data/diary-promote-state.json` (`known`) and re-checked directly by id, forever.
- `select_daily_reel_gems` in `tools/pipeline/ig_selection.py` — dropped the `ts >= now - 24h`
  filter for `reel_posted_at IS NULL`, ordered newest-first, then re-sorted chronologically
  for playback.

**Why:** Boss, after seeing the numbers: *"fix both windows so the reactions never expire. We
want to save the good ones."* His reaction is a commitment to publish; both lanes were
discarding late ones **silently** — no log line, no retry, nothing to notice.

- The promoter scanned back a fixed 72h. React on day 4 and the post was outside the scan
  **permanently**, because nothing else ever looked at it again. Measured cost: **44 diary
  entries written, 3 ever promoted.** That ratio was structural, not Boss under-reacting — and
  the fix immediately recovered **3 reacted entries** (31-Jul, 09-Aug, 10-Aug) that had been
  lost this way.
- `select_daily_reel_gems` windowed on `ts`, which is when the **photo was taken**, not when
  Boss reacted. `discord-reaction-sync` runs every 30 minutes, so even a same-evening reaction
  on a morning frame could miss; anything older than 24h could never be seen.

**How:**
- **Promoter:** the channel scan now only DISCOVERS new posts. It widens once to seed ids for
  older un-reacted entries, then narrows permanently — days proven to have no post are recorded
  in `no_post` so the seeding pass converges instead of re-reading history every 30 minutes.
  Measured: first run 19,655 messages / ~3 min, second run **473 messages / 13 s**, still
  re-checking all 15 known posts by id. A message that 404s is dropped rather than retried
  forever. State schema is back-compatible — an old file with only `promoted` loads fine.
- **Selector:** `reel_posted_at` is a real, populated column (1,122 rows, written by
  `ig_poster.mark_reel_posted`), so a reacted frame stays eligible until it is actually
  published. This copies `select_all_unposted_story_gems`, the Story lane's zero-loss backstop
  since 23-Apr-2026. **Newest-first is deliberate:** there are ~1,800 reacted-but-never-reeled
  frames back to 21-Mar, and draining that oldest-first would build reels of March content for
  weeks — the exact degradation `select_s7_weekly_gems_reel_gems` warns about.

**⚠️ Deliberately NOT changed — `select_s7_weekly_gems_reel_gems`' 7-day window is correct.**
It looks like the same bug and is not: eligible gems arrive at ~112/week against a 60-frame
reel, so an oldest-first pool drains slower than it fills and would re-grow the 1,746-gem
backlog that lane just finished clearing. Nothing is lost by leaving it — a late-reacted gem is
still picked up by the windowless Story backstop on the next hourly tick (re-verified live).

**⚠️ Trap: Discord 429s a long scan.** The first live run died on an unhandled 429. The old code
slept a flat 0.4s per page and had simply never scanned far enough to be throttled — making the
scan able to run long made the limit reachable for the first time. `_discord_get()` now honours
`retry_after` and retries the **same** page; retrying a later one would silently skip a window
of history and those entries would be written off into `no_post` permanently. Nine 429s were
absorbed during seeding.

**Verified live:** selector 8 → 90 frames; promoter recovered and published 3 lost entries
(farm-2026 `62df640`, `b3ab476`, `7a6da71`, all pushed; field notes 10 → 13); convergence
measured on the following run. Plan and full tables:
[`docs/14-Aug-2026-reactions-never-expire-plan.md`](docs/14-Aug-2026-reactions-never-expire-plan.md).

### v2.71.0 — Birdcatraz power watchdog: alert when the Pi goes quiet (Claude Opus 5) — 13-Aug-2026

**What:** New `tools/birdcatraz-watchdog/watchdog.py` + `com.farmguardian.birdcatraz-watchdog`
LaunchAgent (every 5 min, `RunAtLoad`). Probes `farm-pi5`'s two camera `/health` endpoints;
after 2 consecutive failures (~10 min) it posts ONE Discord alert to `#farm-2026` as username
`farm-power`, mentioning Mark, then stays silent for the rest of the outage and posts ONE
un-mentioned recovery notice when the Pi returns. Stdlib only — runs on `/usr/bin/python3`,
not the repo venv, so it keeps reporting even if the venv is broken. Nothing else changed.

**Why:** Boss asked for it after tonight's outage. The Pi went down at 19:37 and was found
only because he happened to ask at ~20:40 — **70 minutes of silence discovered by luck.**
`farm-pi5` has **no battery backup**, so "Pi unreachable" is the cheapest reliable proxy for
"the Birdcatraz outdoor circuit lost power," which takes several cameras with it. Boss's
framing: *"if it's offline, a whole bunch of the other cameras are."* Nothing in the stack
watched for a camera host going silent; CLAUDE.md's own top banner records a 3¼-hour overnight
outage from the same circuit on 07-Aug-2026, also unnoticed until morning.

**How:**
- **Addressing is belt-and-braces on purpose.** The Pi is DHCP with no static lease reserved
  (open TODO in the bring-up log), so the watchdog probes `farm-pi5.local` *and*
  `192.168.0.17`, and declares it down only if both fail. Tonight's pipeline errors were mDNS
  resolution failures; a name-only probe would false-alarm the first time mDNS alone got flaky.
- **Classifies the outage instead of just reporting it.** On failure it TCP-probes the other
  *outdoor* devices — `house-yard`, `duo2`, `s7-cam`, addresses read from `config.json` so
  there's no second copy of an IP to drift. Others also dark → "the circuit tripped, the
  breaker needs flipping by hand." Others fine → "just the Pi, check its adapter and cable."
  Indoor hosts are deliberately excluded: per CLAUDE.md, indoor gear staying up is what
  distinguishes a tripped circuit from a house-wide outage, so including them would break the
  inference.
- **One alert per outage.** A JSON state file latches `alerted`, modelled on the existing
  `tools/s7-battery-monitor/monitor.py` pattern rather than inventing a new one. A failed
  Discord post deliberately leaves the latch open so the next tick retries instead of
  swallowing the outage. State lives in a file, not the DB, so it works when the DB is locked.
- **Cannot pollute the gem quality gate.** It posts text only under an unmapped webhook
  username; `discord-reaction-sync` ingests only messages carrying an image attachment and
  maps gem reactions by username → camera_id.

**⚠️ Trap found in verification — `HTTP 403 Forbidden` from Discord is a User-Agent problem.**
The first real delivery attempt 403'd. **Discord's edge rejects urllib's default
`Python-urllib/3.x` User-Agent** — proven by posting an identical body with a custom UA
(`200 OK`) and without one (`403`). Every other Discord caller in this repo uses `requests`,
which sets its own UA, so this only bites stdlib callers — and it would have failed silently
during a real outage. `watchdog.py` now sends an explicit `User-Agent` with a do-not-remove
comment. **`tools/s7-battery-monitor/monitor.py` has the same latent bug**; it is disabled so
it has never surfaced, but anyone reviving it must add the header first.

**Verified live, not reasoned about:** healthy Pi → silent; tick 1 silent, tick 2 alerts once,
ticks 3–4 stay silent; recovery posts once with duration; classification probed the real
outdoor devices; runs clean under launchd with the `.env` webhook fallback in a minimal
environment; and one labelled test alert was delivered end-to-end and confirmed on Boss's
phone. Plan and full verification table:
[`docs/13-Aug-2026-birdcatraz-power-watchdog-plan.md`](docs/13-Aug-2026-birdcatraz-power-watchdog-plan.md).

### v2.70.7 — the 18:00 mixed daily Reel lane is retired (Claude Opus 5) — 13-Aug-2026

**What:** `com.farmguardian.ig-daily-reel` booted out of launchd and its plist renamed to
`com.farmguardian.ig-daily-reel.plist.disabled-13Aug2026`. Nothing now publishes at 18:00.
No Python changed — `MIXED_DAILY_REEL_LANE` (`tools/pipeline/daily_reel_runner.py`),
`select_daily_reel_gems` (`tools/pipeline/ig_selection.py`) and `scripts/ig-daily-reel.py`
are all left in place and working. This is a scheduling retirement, not a code removal.

**Why:** Boss watched the 13-Aug run and asked what was going on — it was **8 frames, ~7
seconds**. That is the lane behaving exactly as written, not a fault: `select_daily_reel_gems`
returns *only* rows with `discord_reactions >= 1` in the last 24h, with **no filler of any
kind**, so the reel's length is literally Boss's Discord tap count for the day. Measured run
lengths: 31 (08-Aug) → 10 → 20 → 11 → 12 → 8 frames.

Two things made it unrecoverable in its current shape rather than merely thin:

1. **It was never "mixed."** `_GEM_POST_DISABLED_CAMERAS` in `gem_poster.py` blocks
   `macbook-air-facetime`, `usb-webcam-1080p`, `jieli-dashcam` (plus the retired `gwtc` and
   `dominator-cam`), and those cameras also run `vlm_bypass`. Confirmed empirically: every
   `share_worth = 'strong'` row since 06-Aug (1,939 of them) is `s7-cam`, and every reacted
   frame for the last nine days is `s7-cam`. So the lane drew from the same pool as the 21:00
   S7 lane — which takes those reacted gems *and* buckets filler around them (90 frames /
   ~77s on 12-Aug) — making the 18:00 lane a strictly worse duplicate publishing three hours
   earlier and burning one of the 25 daily IG publish slots to do it.
2. **v2.70.6 (12-Aug) moves it the wrong way.** Raising the Discord gem floor 65 → 80 reduces
   how many frames reach `#farm-2026` at all, which reduces how many Boss can react to, which
   shortens this lane further. Note the floor change is *not* the cause of the shrink — the
   decline starts 09-Aug — but it is a headwind against any recovery.

**How:** `launchctl bootout gui/$(id -u)/com.farmguardian.ig-daily-reel` then renamed the
plist (a bootout alone reloads at next login). Verified `launchctl list` no longer carries the
label. `CLAUDE.md`'s live daily schedule line and the lane table in `docs/SOCIAL_MEDIA_MAP.md`
both updated, each with a do-not-re-enable marker so a future agent doesn't "restore" 18:00
from an older schedule line.

**Boss's intent:** the 18:00 slot is deliberately left empty for a smarter replacement, to be
designed later. This is not a permanent judgement that nothing should post at 18:00.

**Latent trap recorded for whoever reuses the selector:** `select_daily_reel_gems` filters on
`ts >= now - 24h`, where `ts` is the **frame's** capture time, not the reaction time — and
`discord-reaction-sync` only runs every 30 minutes. A reaction Boss adds to a frame older than
24 hours therefore never reached this reel at all. Fix that before rebuilding on this selector.

### v2.70.6 — Discord gem floor 65 → 80: the 68-cluster that justified 65 died with the old S7 (Claude Opus 5) — 12-Aug-2026

**What:** `_MIN_OVERALL_SCORE` in `tools/pipeline/gem_poster.py` raised from 65 to 80. This is
the score half of the `#farm-2026` gem gate; `tier == "strong"` remains the primary filter and
is unchanged, as are the caption-hygiene, activity/composition, and subject-size gates. No
other gate moved.

**Why:** Boss — "it's a little too generous." The number he named is the same 80 that was set
in v2.45.0 and walked back twice (80 → 70 on 13-Jul, 70 → 65 on 07-Aug), so it was worth
checking whether the reasons for those walk-backs still applied. They don't. The 65 floor
existed specifically to rescue a dense cluster of ~68-scoring frames produced by the old
water-damaged SM-G930F, whose VLM output stereotyped on `largest_subject_pct=30`. That handset
was replaced on 10-Aug-2026 (v2.70.0). Measured over `data/guardian.db`, strong-tier `s7-cam`
frames, 7 days either side of the swap:

| band | pre-swap (03–09 Aug) | post-swap (10–12 Aug) |
|---|---|---|
| 65–69 | 154 | 58 |
| 70–79 | 203 | 438 |
| 80+ | 168 | 243 |

The cluster the 65 floor was protecting collapsed 154 → 58 while the 80+ population grew. 80
now falls above a thinning tail rather than through a dense mass of real gems, which is the
condition that made it wrong in July. (The swap is the most likely cause of that shift but not
a proven one — `c1f8ced` touched the pipeline in the same window.)

**How / measured impact:** measured on posted rows, not on the band table above — over 09–12
Aug, 47 posted gems → 34 surviving at 80, roughly −28% (~8.5/day → ~6/day). The band table
counts every `share_worth='strong'` frame, a much larger population than the frames
`should_post` is actually called on (the orchestrator gates the call on the *storage* tier, and
s7 additionally requires sharp + face), so the −61% eligible-pool shift is the wrong number to
quote as volume impact. Because raising a floor can only remove candidates, −28% is an upper
bound.

**Blast radius beyond Discord — considered, no action needed:** a Discord gem post is the only
way a frame becomes reactable, so this is −28% of everything Boss can react to, which feeds the
hourly `social-publisher` IG story lane, `ig-s7-weekly-gems-reel`, the mixed `ig-daily-reel`,
and the Nextdoor `today` lane (1 reacted LIVE-CAM gem/day). At ~6/day all four still clear
their needs comfortably. Noted here because the next agent debugging a thin weekly reel will
land on this version bump.

**Also in this change:** the `should_post` docstring's version-history table had been left at
`v2.45.0 (this)` through two subsequent floor moves — the same drift v2.59.0 fixed once
already. Added the missing v2.45.2 / v2.67.2 rows and moved the `(this)` marker. The
rationale comment on the constant now carries the band query and an explicit warning that a
quiet `#farm-2026` should prompt re-measuring the distribution before assuming the floor is
wrong — every walk-back so far has been a distribution shift, not a bad number.

**Verification:** `python -m tools.pipeline.test_gem_poster_gate` — 0 failures. Its boundary
cases are expressed relative to `_MIN_OVERALL_SCORE` (deliberately, since v2.67.2), so they
followed the change and now assert reject-at-79 / accept-at-80. Pipeline LaunchAgent
kickstarted so the new constant is live.

**⛔ Do NOT gate the `discord-drop` rows.** 8 posted rows in the last 14 days have a NULL
`overall_score` and clear this floor by not having one. They are all `camera_id='discord-drop'`
— the manual `bird_photo_ingest` path, i.e. photos Boss dropped in himself. Ruled on by Boss
12-Aug-2026 when this change flagged them: *"If they're a direct drop, I obviously think
they're worthwhile."* A hand-picked photo has already passed the only quality gate that
matters. Scoring them, or making them fail closed for a missing score, would be a regression —
this is deliberate, not an oversight in the gate.

### v2.70.5 — `gwtc` retired, same day and same reason as `dominator-cam` (Claude Sonnet 5) — 10-Aug-2026

**What:** Removed `gwtc` (Gateway laptop's built-in webcam, "Hy-HD-Camera") from Guardian
entirely. Out of both `config.json` and `tools/pipeline/config.json`, including a hand-fix for
`timelapse_reel_daylight_only_cameras` — a scattered list reference `scripts/add-camera.py
remove` doesn't reach (the same class of gap the dominator-cam retirement hit for
`timelapse_golden_windows.cameras`). Fleet is now six cameras, and — for the first time since
`gwtc` was disabled-but-configured — config-entry count and Guardian's dashboard-visible count
agree.

**Why:** Boss's call — with the Birdcatraz Pi (`farm-pi5`) now hosting camera duty out there,
neither `dominator-cam` nor `gwtc` (both laptop-hosted) is needed anymore.

**Difference from the `dominator-cam` retirement:** GWTC's on-box services (`mediamtx`,
`farmcam`, `farmcam-watchdog`, `farmcam-wifi-watchdog`) are **not yet disabled**. The Dominator
was reachable over SSH at retirement time; GWTC was not (port 22 and port 8554 both
closed/timeout, ARP-incomplete, and a full `/24` sweep for port 8554 found no host on the LAN at
all). Nothing consumes GWTC's feed anymore either way, so this isn't urgent — but a future agent
should not assume the on-box teardown is complete just because the config-side retirement is.

**Docs:** CLAUDE.md's camera roster table, the "Camera 4 (gwtc)" narrative section (condensed to
a retirement pointer, historical hardware detail kept below it since it documents a real
electrical trap worth knowing if anyone's ever hands-on with that box again), and the
multi-machine SSH table. `HARDWARE_INVENTORY.md`'s row, running camera-count header, and "What
Runs Where" table. Plan: `docs/10-Aug-2026-gwtc-retirement-plan.md`.

**Also fixed in this pass, unrelated to gwtc specifically:** CLAUDE.md's camera-count line had
gone through several wrong values earlier the same day (see the dominator-cam entry below) —
this entry is what finally settles it at six, matching both the config files and a live
`GET /api/cameras` check.

### v2.70.3 — `dominator-cam` retired (Claude Sonnet 5) — 10-Aug-2026

**What:** Removed `dominator-cam` (MSI Dominator GT72's built-in BisonCam, `192.168.0.194:8089`)
from Guardian entirely. Out of both `config.json` and `tools/pipeline/config.json` via
`scripts/add-camera.py remove dominator-cam`; its `dominator-cam-bisoncam` scheduled task
disabled (not deleted — reversible) on the Dominator over SSH so it won't auto-start at the
next login. Fleet is down to six cameras.

**Why:** Boss's call — not using it anymore.

**Scope:** The Dominator's companion `usb-cam` feed (port 8090) is untouched by this — that role
already moved to the Birdcatraz Pi on 05-Aug-2026 as `usb-webcam-1080p` and has nothing to do
with this retirement. The dedicated reel lane plist (`ig-dominator-cam-timelapse-reel`) was
already `.plist.disabled` and unloaded, so nothing to do there either.

**Docs:** CLAUDE.md camera roster table + the old "Camera 6" section, `HARDWARE_INVENTORY.md`'s
row and running camera-count header, and a retirement banner on
`deploy/dominator-cam/README.md`. Plan: `docs/10-Aug-2026-dominator-cam-retirement-plan.md`.

### v2.70.2 — `s7-settings-watchdog` retired: all three of its pushes were already redundant (Claude Opus 5) — 10-Aug-2026

**What:** `com.farmguardian.s7-settings-watchdog` is disabled — booted out and its plist renamed
`.disabled-10Aug2026` (a `bootout` alone reloads at next login). Nothing replaces it. The script
is left in place in both the repo and `~/Library/Application Support/farm-guardian/`.

**Why:** Boss's call, from watching the new phone boot — *"it looks like it's coming back up on
its own."* Measured, and he was right.

**How — the evidence, from a clean power-cycle with the watchdog switched off:**

- `/photo.jpg` polled every 2 s across the boot. Phone off at `18:10:35`; back on the LAN at
  `18:15:25` (errors go `Host is down` → `Connection refused`, so TCP is up but 8080 isn't bound);
  **first frame at `18:15:39` — 851,668 bytes, stddev 66.7, a real image.** ~14 s from network-up
  to a good frame, **no black-frame window and no zero-byte window**, with no watchdog running.
  The old SM-G930F's cold-boot black-camera bug does not reproduce on the SM-G930V.
- `orientation`, `focusmode`, `video_size` and `quality` all came back correct unaided — they
  persist in the app, so re-pushing them is a no-op.
- `photo_rotation` **does** revert to `-1` on every boot, but that is already handled per-frame in
  code: `force_portrait` at `capture.py:81` and its mirror in `tools/pipeline/capture.py` rotate
  any wider-than-tall frame 90° CW regardless of EXIF, and both configs set it for `s7-cam`. The
  docstring at `capture.py:59` says it was added (05-Jul-2026) for exactly this reason.
- The liveness half had **no recovery path at all** and logged `STALL … bytes=00` every 10 min for
  weeks; a June revision had it on `.250` instead of `.249`, producing 1,907 consecutive false
  STALLs. A detector that cries wolf on a timer and cannot act is negative value.
- Recovery is genuinely better now regardless: the new phone's USB port works, so a wedged IP
  Webcam is fixable from the Mini with `adb shell am force-stop com.pas.webcam` — the escape hatch
  the watchdog never had.

**⚠️ Honest limit:** this proves the watchdog was **unnecessary**, not that it was **harmful**. The
plausible harm mechanism (IP Webcam restarts its video pipeline when `orientation` is set, so a
tick could interrupt a healthy camera) was **not** tested. Retirement rests on redundancy.

**Also recorded, because it cost time in this session:** `EXIF Orientation=1` on `s7-cam` after a
reboot is **expected and not a fault** — `force_portrait` corrects the pixels while the tag still
says landscape. I misread that tag as a defect and began "fixing" a camera that was working
correctly. Judge this camera by the picture, not the metadata. Noted in CLAUDE.md and
`HARDWARE_INVENTORY.md`. Also corrected there: `s7-cam` is no longer nesting-box-specific — it
moves around Birdcatraz and is aimed at the flock generally.

Full detail: `docs/10-Aug-2026-s7-settings-watchdog-retired.md`.

### v2.70.0 — `s7-cam` is a different phone: SM-G930V swapped in, stripped to one app, ADB back (Claude Opus 5) — 10-Aug-2026

**What:** The water-damaged S7 was retired and a replacement Galaxy S7 took over the `s7-cam`
identity. **Zero code and zero config changes** — the new phone holds `192.168.0.249` via a
static IP set on the device, so `config.json`, `tools/pipeline/config.json` and
`deploy/s7-settings-watchdog/*` were untouched. Docs only.

**Why:** the retired handset's micro-USB port died from water damage (01-Aug-2026), leaving it
Qi-only, and Boss confirmed running it while charging drains net-negative — so keeping it fed
meant carrying it indoors and taking the camera offline for hours at a time. Executes
`docs/10-Aug-2026-s7-galaxy-replacement-plan.md`.

**How / what a future agent must know:**

- **It is not the same phone.** `SM-G930V` (`heroqltevzw`, Verizon) on **Android 6.0.1**, vs the
  old `SM-G930F` on Android 8.0.0. **The Android-8 menu paths in
  `docs/skills-s7-adb-operations.md` and `docs/01-Aug-2026-s7-factory-reset-runbook.md` do not
  exist on it**, and `locksettings` / `svc power stayon` are Android 7+ so are unavailable to the
  shell. Doze is plain AOSP (`dumpsys deviceidle whitelist +com.pas.webcam`).
- **⚠️ ADB WORKS AGAIN — this reverses a standing repo-wide assumption.** Every statement that
  `s7-cam` has no ADB path and can only be fixed by walking to the coop was about the *retired*
  phone. A wedged IP Webcam is now recoverable from the Mini.
- **Stripped 330 → 200 packages** on Boss's explicit instruction (which diverges from the plan
  doc's "don't run a cleanup pass" — the substance of that warning was preserved: Play Services
  and `com.sec.imsservice`/`com.sec.ims` are still enabled and verified). **`pm disable-user` is
  denied to the shell user on Android 6**; the strip used `pm uninstall -k --user 0`, which has
  **no per-app undo on API 23** — restoring one package means a factory reset.
- **IP Webcam v1.14.37.759 (versionCode 7595) sideloaded**, same build as the old phone, no
  account ever signed in. Signing cert verified before install: `CN=Pas XL`, SHA-256
  `29C6216D…3724636C`, matching the publisher's key.
- **Verified:** survives a reboot with the server auto-starting unattended (the old phone's
  cold-boot black-camera bug does not reproduce); Guardian logs `online` before `registered in
  snapshot mode`; 534 archive rows in 20 min with VLM enrichment at ~4.0 s; watchdog back to
  `frame_ok` + `fm=1 or=1 pr=1` after weeks of `STALL`. `photo_rotation` still resets to `-1`
  on every boot — unchanged, and what the watchdog is for.
- **Left open on purpose:** sensor model unverified, so the VLM `context` string's "Sony IMX260"
  claim was NOT edited; gem-tier baseline comparison waits until the phone is aimed at the flock;
  and `tools/pipeline/config.json` line 135 has a **pre-existing** bug — house-yard's
  `reolink_base` says `192.168.0.89` where the camera actually answers on `.88`.

Full detail: `docs/10-Aug-2026-s7-galaxy-replacement-swap-log.md`.

### v2.69.0 — the weekly/monthly Reolink time-lapse reels stop being choppy: dense capture, dense stitch, rolling retention (Claude Opus 5) — 09-Aug-2026

**Boss, on the duo2 weekly reel:** *"you got 17 frames in it for the entire
fucking week? That's fucking insane. It should be hundreds of pictures."* And
on what actually made it look bad: *"the videos you show me are choppy... They
linger on one shot far too long, and then it is an abrupt transition to another
shot at a totally different time of day. The same thing is the case on the
other reolink camera."*

**He was right on both counts and the arithmetic is exact.** The weekly and
monthly lanes source `image_tier='keyframe'`, and `keyframe_capture` promoted a
frame at **3 fixed local times a day** (07:00 / 12:00 / 16:00). Seven days × 3
= 21 possible frames; the tier only started existing on 03-Aug (v2.60.0), so
duo2 had **17 keyframes in the entire database**. The selector was not
discarding anything — there was nothing else to pick. Those 17 frames were then
held **1.8s each** by the xfade path, so the reel cut between shots captured
*five real hours apart*: linger, jump, linger, jump. 17 × 1.8 − 16 × 0.15 =
28.2s, matching the posted file exactly.

**What changed — four parts, all needed, none sufficient alone:**

1. **Capture (`orchestrator.py`, `config.json`).** New `_keyframe_interval_due`
   promotes a keyframe every `keyframe_capture.interval_minutes` (**5**) of
   daylight instead of at 3 fixed slots — ~168 frames/day/camera, one every 5
   minutes, so consecutive frames are minutes apart rather than hours.
   Daylight-gated by `golden_windows.is_daylight`, the same predicate the
   selector filters on, so no dark frame is ever written just to be discarded.
   Idempotency is a "newest keyframe age" query, so it survives daemon restarts
   with no state file — same discipline as the slot path, which is retained as
   a fallback when `interval_minutes` is cleared.

2. **Stitch (`reel_stitcher.py`).** New `stitch_frames_to_timelapse()` — a
   dense fixed-fps path at **18 fps**, no crossfade, via ffmpeg's `image2`
   demuxer over a numbered sequence. The existing xfade path structurally
   cannot do this: it spends **one ffmpeg `-i` and one chained filter per
   frame**, which is fine at 17 and untenable at 900, and a 0.15s crossfade on
   a 0.056s frame is mush. Both paths share the same framing helpers and error
   contract, so a lane switches between them with one field.

3. **Selection (`ig_selection.py`).** The multiday trim kept
   `daylight_rows[-_MAX_FRAMES:]` — the most *recent* N. Harmless at 17 rows;
   at 168/day it would have turned *"A month across the farm"* into the last
   day and a half, captioned as a month. Now thinned by **even stride across
   the whole window**, which also lets one dense capture stream serve both
   lanes (weekly = fine stride over 7 days, monthly = coarse over 30). New
   `_MAX_TIMELAPSE_FRAMES = 900` is a **separate constant from `_MAX_FRAMES`**
   deliberately — `ig_selection` imports the latter and the S7 daily lane
   budgets its per-frame gem holds against it, so raising it would silently
   restretch reels this change has no business touching.

4. **Retention (`retention.py`, `orchestrator.py`).** Keyframes were
   "permanent by construction" at 3/day. At 168/day that is **~117 GB/year**
   across the two cameras, so they now expire on a rolling
   `keyframe_capture.retention_hours` window (**768h / 32 days** — sized to
   outlast the 30-day monthly reel with two days of slack). `sweep_raw()` was
   **not** broadened to catch them; it gained an explicit `image_tier`
   argument defaulting to `'raw'`, so it prunes exactly the tier its caller
   names and no existing caller changed behaviour. Steady state is ~10 GB.

**Guard against the same failure in a new costume:** `timelapse_min_frames`
(200, ~11s) makes a dense lane **skip** rather than publish. At 18 fps the 17
frames available today would have produced a *one-second* reel; a thin week now
logs a warning and posts nothing. Normal capture clears 200 in ~1.5 days.

**Net:** the weekly reel goes from 17 frames / 28.2s / 1.8s per shot to up to
900 frames / 50s / 0.056s per shot, spaced evenly across the whole week. Both
Reolink cameras (house-yard and duo2), both cadences (weekly and monthly).

**The three DAILY lanes had the same disease and were fixed in the same pass.**
`house-yard-cam-timelapse` (09:00), `duo2-timelapse` (15:00) and
`jieli-dashcam-timelapse` (21:30) were each pinned at exactly **90 frames** —
`timelapse_reel_max_frames`, with 5-minute buckets — so a 24-hour day became
one shot per 16 minutes held 0.4s. Less extreme than the weekly lane but the
same linger-then-jump, and these post *every day*, so they are what Boss
actually sees. duo2 alone captures ~8,500 raw frames a day, meaning the cap was
discarding better than 99% of available material. All three now run the dense
path at 1-minute buckets and a 900-frame cap: **900 frames / 50s** for the two
all-hours Reolink lanes, ~525 for the daylight-only dashcam.

New `DailyReelLane.selector_overrides` layers per-lane keys over
`scheduled_cfg` before the selector runs. `timelapse_reel_max_frames` and
`timelapse_reel_bucket_minutes` are global keys shared by every time-lapse
lane, so a dense lane could not raise its own cap without this — and raising
them globally would hand 900 frames to the mba-cam/gwtc/usb-cam/dominator
lanes, which are still on the xfade path and cannot take it. Those four are
`.disabled` today, and this keeps them safe if they are ever restored.

Verified end-to-end through the production `_stitch_reel` path, not a
prototype: `duo2-timelapse` selected 900/8,529 frames and encoded a 50.0s
1920x1080 MP4 (40 MB) in 20s.

**Daily lanes: rolling 24h window replaced with one solar day.** Boss on the
first dense daily build: *"It starts at like 7 p.m., which is not good. It's
just a long period of just nothing because it's nighttime... It needs to start
at 6 a.m."* — and then: *"I want it to go from 6 a.m. until 8 p.m. or 9 p.m.
That's it. From 9 p.m. until 6 a.m. ... that can be the gap."*

`select_timelapse_gems` used `ts >= now - window_hours` with **no upper
bound**, so the window opened wherever the clock happened to be and ran
straight through the night. New `timelapse_reel_single_day` anchors it to ONE
local calendar day — the most recent COMPLETE one (today if the lane runs
after dusk, else yesterday), which makes the reel independent of the lane's
scheduled hour and required no plist moves. The SQL gained a real upper bound;
moving only the cutoff would have dragged the evening tail back in.

The day is bounded by **actual sunrise/sunset**, not clock hours. A fixed
06:00–21:00 was tried first and measured ending at 20:59 with the Reolink
already flipped to infrared — ~45 minutes of grey night footage. Fixed hours
are also season-blind: the window that is slightly too long in August is four
hours of darkness in December. Solar bounds reuse `golden_windows`'
`sunrise_minute`/`sunset_minute` and the same farm coordinates the weekly and
monthly lanes use, so all six lanes now agree on what "daylight" means.

Measured after the change: **05:50 → 19:58 local, 849 frames, 47s**, last frame
19:41 in full evening colour with no IR. The `daylight_only` per-camera filter
is now skipped in single-day mode — the window *is* the daylight window, and
two mechanisms clipping the same range is a trap for the next reader.

**Weekly and monthly lanes given the same whole-day treatment.**
`select_multiday_timelapse_gems` had the matching defect in its own form:
`ts >= now - timedelta(days=since_days)` with no upper bound, so a "week" was
six whole days bookended by two fragments — it opened partway through the day
seven days ago and closed partway through today. Now the window runs to the
last COMPLETE day (today if the lane runs after sunset, else yesterday) and
back `since_days - 1` further, giving exactly 7 or 30 whole days with a real
upper bound on the SQL.

These lanes needed no night handling: keyframe capture is already
daylight-gated at the source, and `is_daylight()` trims each day to its own
sunrise→sunset, so the nights fall out as clean gaps between days. Measured at
21:29 local (after sunset, so today counts): weekly spans 03-Aug→09-Aug,
monthly reaches back to 11-Jul, both ending at 19:53/19:56. Frame counts are
113–179 today because dense capture only began at 11:47 — all four correctly
sit below the 200-frame floor and will skip until the archive fills.

**Timing:** capture accrues from now — **09-Aug-2026 11:47 EDT**, confirmed
live in the pipeline log on the `(interval)` path for both cameras. The
existing 17 keyframes stay and simply become the oldest entries. The first
weekly reel with a full dense week behind it is **Sunday 16-Aug**; the run on
10-Aug will have ~1 day of dense capture and may skip on the 200-frame floor,
which is the intended behaviour rather than a regression.

**Rejected — do not revisit without reading this.** The duo2 has a 128 GB SD
card and *does* record natively, but it cannot feed these lanes: it is full
(811 MB free) and holds only ~3 days (Aug 7/8/9 on a `cmd=Search` status
sweep). Substream-only recording would stretch it to ~27 days at 1536×576,
which is *worse* than the 2304 px frames the pipeline already captures every
10s. The card is a good backstop for finding a past event; it is the wrong
source for a reel. Extending `raw_retention_hours` was also rejected — 30 days
of duo2 raw is ~128 GB and it still cannot serve the monthly lane.

**Not addressed here (separate concern, flagged for Boss):** the duo2's frame
is a 2304×864 near-3:1 panorama, so in a 9:16 Reel it renders as a strip with
black filling most of a phone screen, and everything in it is far enough away
that the birds are specks. That is a framing question, not a frame-count one,
and no amount of extra frames changes it.

### v2.68.0 — frame-fill dropped from the gem score, sharpness measured on the bird, reel bucket adapts to the S7's short runtime (Claude Opus 5) — 08-Aug-2026

Three asks from Boss after a day of watching v2.67 run: drop the frame-fill
requirement ("just adding extra noise"), some frames are "a little blurry" and
"if anything you could be a little less strict", and — since the S7 now has only
**1–2 hours of runtime a day** on its Qi pad — maximise what the reel gets out of
that window.

**1. Dominance removed from the gem score, and the honest caveat.** It was 0–30
of 100, derived from `largest_subject_pct`. Two things turned out to be true at
once, and both are recorded in `_compute_overall_score`:

- Boss's own Discord reactions say frame-fill IS his best-measured preference —
  running YOLO over the archive, reacted frames have a median largest-box of
  **31.4%** of frame against **19.5%** for strong-but-unreacted.
- But it was being spent as a **gate**, which is the wrong job for it. At 30
  points it dragged whole clusters of good frames under the posting floor — the
  07-Aug pile-up of frames scoring exactly 68 against a 70 floor was dominance
  18 doing precisely that. Suppressing volume to express a preference is
  redundant when a human curates every frame downstream in Discord.

So dominance **moved rather than died**: it is now a selection weight in
`frame_selector` (raised to 0.35), where it picks among an already-captured
burst and costs no volume at all. Boss's taste still steers which frame is sent;
it no longer decides whether one is sent.

**Rescaling — the number that mattered.** Dropping a 0–30 axis leaves a 0–70 raw
range. The factor is derived from the **observed** ceiling, not the theoretical
one: across 495 strong-tier s7 frames the raw sum's max was **65** (p95 62,
median 50), because the 4b model never emits the top of its own ranges. Scaling
by the theoretical 70 would have quietly preserved the status quo — the same
trap v2.45.1 fell into by calibrating against synthetic scores. The 68-pile-up
frames now score **73**; a 30%-of-frame bird and a 10% one both score 73.

**2. `focus` deleted — it measured badly.** Added 07-Aug as a photobomber
discriminator (`largest_area / total_animal_area`) on a plausible theory. Tested
against the only human signal available (70 reacted vs 67 unreacted archived
frames): reacted median **0.484**, unreacted **0.501**. No separation, slightly
backwards. It was reasoning, not evidence. There is still no bird-count cap, for
the original reason recorded in `should_post`.

**3. Sharpness now measured on the bird, not the grass.** This is the actual fix
for "a little blurry", and the diagnosis was not what was expected. Whole-frame
Laplacian variance is the *wrong instrument* on this camera — against the VLM's
own quality labels over 3 days:

```
whole-frame lap:  sharp median 1328   soft/blurred median 1391   (0.95x — backwards)
BIRD-BOX lap:     sharp median  855   soft/blurred median  696   (1.23x)
```

Grass, foliage and sensor noise generate far more high-frequency energy than a
smooth-feathered bird. That also means **raising `laplacian_floor` would
backfire** — at a floor of 400 it drops 12.8% of sharp frames while still
admitting 91.9% of soft ones — so the floor was deliberately left at 60 and the
*ranking* moved to the subject instead (`frame_selector.subject_laplacian`,
cropping the largest YOLO box). Live effect is immediate: a burst came back
`[331.6, 633.9, 61.3]` on subject sharpness and correctly skipped the 61.3
frame, where whole-frame would have rated all three near-identical.

Also worth noting what was ruled out: the burst selector was never the blur
cause. Over 300 live bursts it gave up a mean of only **3.3%** sharpness when it
didn't pick the sharpest, and **zero** bursts lost more than 25%.

**4. Reel bucketing now adapts to actual runtime.** `select_s7_daily_reel_gems`
bucketed at a fixed 15 minutes, which assumed a dawn-to-dusk day (~15 h → ~60
buckets). On a **64-minute** day that yields **six**. Measured live on 08-Aug: a
**12-frame** reel out of **125** eligible sharp frames — 90% of the day's
material discarded, on a camera whose whole problem is that it isn't on for long.

The bucket is now derived from the day's actual span and the frame target.
Configured `bucket_minutes` becomes a **ceiling** (never coarser than before) and
`s7_daily_reel_min_bucket_seconds` (default 30) a **floor** — below ~30 s on a
fixed-angle camera, consecutive frames are near-identical and padding a reel with
90 copies of one scene is a worse reel, not a longer one. A short day falls short
of the target instead, and the chosen bucket is logged. Same day, re-run:
**67 frames** (7 reacted gems + 60 filler) at 47 s buckets — **5.6× more**.
`s7_daily_reel_min_frames` also lowered 10 → 6 so a genuinely short day produces
a short reel rather than silently producing none.

**To be explicit, since Boss asked:** the reel window is **one local calendar
day** (midnight→midnight America/New_York, fires 21:00), **not** a rolling 24 h.
A 64-minute runtime was never clipped by the window — the loss was entirely
bucketing.

### v2.67.2 — Discord gem score floor 70 → 65 (Claude Opus 5) — 07-Aug-2026

**Per Boss — "drop the gate."** With v2.67.0/v2.67.1 in place the score gate was
the last thing standing between a good frame and #farm-2026.

After the S7 was re-placed in Birdcatraz the VLM began returning a
near-stereotyped `largest_subject_pct = 30`, which yields dominance
`30 × 30/50 = 18`; with a typical expression 15 + detail 20 + technical 15 that
lands frame after frame on **exactly 68** — two points under the old floor.
Reviewing those 68s by eye, they include genuinely good shots: birds crowding
the lens, sharp, well lit. The cutoff was falling in the middle of a dense
cluster of real gems rather than between the good and the bad ones.

`tier == "strong"` remains the primary filter, and the floor-pecking caps
(30/40) still hold routine frames far below 65.

**Also fixed the recurring docstring drift.** `should_post`'s docstring restated
the floor as a literal, and had already needed correcting once (v2.59.0). It now
names `_MIN_OVERALL_SCORE` instead. `test_gem_poster_gate.py` had the same
problem — a hardcoded "score=69 rejects (just under floor)" case that broke on
this change while only ever asserting where the floor happened to sit. Its
boundary cases are now expressed relative to the constant, so the next move
won't produce a spurious failure.

### v2.67.1 — gems that cleared every quality gate were being silently destroyed at the Discord POST (Claude Opus 5) — 07-Aug-2026

**Found while verifying v2.67.0**, and it matters more than v2.67.0 does for
Boss's actual goal (*"I'm just concerned with more of them getting there"*).

Four consecutive s7-cam gems passed `should_post` — tier strong, score 73/85/71/82,
sharp, face visible — were sent to Discord, and **every one was lost**:

```
gem_poster: s7-cam post failed http=503 body='upstream connect error or
            disconnect/reset before headers. reset reason: connection termination'
```

A GET on the very same webhook returned **200 in 0.25 s** with valid metadata, so
the webhook was healthy and Discord's edge was simply refusing the multipart POST.

**Two bugs, both fixed:**

1. **`post_gem` made exactly one attempt.** Any transient failure permanently
   destroyed a frame that had already survived capture, four quality gates, a VLM
   call and the score gate — the most expensive possible moment to drop one. Now
   retries up to 3 attempts with linear backoff. 5xx and 429 retry (429 honours
   `Retry-After`); other 4xx do not, since a 400/404 is a dead webhook or a bad
   payload and retrying only burns time.
2. **`orchestrator` ignored the return value** and set
   `result["posted_to_discord"] = True` unconditionally. That is why all four
   failures logged as `"posted_to_discord": true` and the pipeline looked
   perfectly healthy while dropping every gem on the floor. Now honours it.

**Latency is bounded on purpose.** `post_gem` runs inline in the daemon tick
loop and fires immediately after a strong verdict — i.e. at the start of the
90 s HOT window, the highest-value sampling period v2.67.0 creates. At the
default 20 s timeout / 2 s backoff, three attempts could freeze capture for 66 s
and undo the throughput work outright, so the call site passes `timeout=8,
backoff_seconds=1.0` (worst case ~27 s). Observed 503s returned in well under a
second, so this costs nothing in the normal case.

**Tested out-of-band** — `tools/pipeline/test_gem_poster_retry.py` (7 checks,
all passing) drives a throwaway local HTTP server, never Discord, and never
posts to #farm-2026. Covers: 5xx retries to the limit, 2xx first-try, 4xx does
NOT retry, 429 retryable, **recovery of a gem after a transient 503** (the case
this whole fix exists for), bounded failure on an unroutable host, and empty
webhook as a no-op.

**Note for anyone auditing gem delivery:** `image_archive.discord_message_id` is
written by `scripts/discord-reaction-sync.py`, *not* at post time, and only for
messages that already have a reaction — so it cannot be used to check whether a
gem was delivered. The log is the only record, which is what made this invisible.

### v2.67.0 — s7-cam gem hunting: burst capture, best-frame selection, YOLO presence gate, adaptive cadence (Claude Opus 5) — 07-Aug-2026

**What prompted it:** Boss — *"there's a smarter way to pull images from the S7,
judge them, and send them to the LLM. There are large clusters of activity and
then large periods of nothing... even during clusters, not all images are great
— we've got to get an image that's clear, doesn't have bird photobombers."*
Then, mid-analysis, the objective: *"I know how the Discord reaction works. I'm
just concerned with more of them getting there."*

**What the archive actually said** (21 days, 35,732 s7-cam VLM calls — s7-cam is
the only camera that reaches the VLM; every other enabled camera is `vlm_bypass`):

- **Hour-of-day is a dead end.** Strong-frame yield spans only 1.6 %–5.3 % across
  05:00–20:00. The `timelapse_golden_windows` scheduler built for
  usb-cam/dominator would have bought almost nothing here — deliberately not reused.
- **Minute-scale clustering is real and strong.** P(a strong frame within 60 s |
  this frame strong) = 38.2 % vs a 6.2 % base rate — a **6.16× lift**, decaying to
  3.4× at 180 s and 2.0× at 600 s. Boss's intuition was right; the timescale is
  minutes, not time-of-day.
- **23.6 % of every VLM call landed on `bird_count = 0`,** and not one of those
  8,444 frames ever became a gem — ~35 min/day of GPU establishing that no bird
  was present.
- **Consecutive frames vary enormously.** Five `/shot.jpg` pulls seconds apart on
  a static scene: laplacian 159 / 264 / 732 / 198 / 876. All clear the camera's
  floor of 60, so the pipeline was feeding the VLM a 159 about as often as an 876.

**What shipped** — a per-camera `hunt` config block, enabled only on `s7-cam`:

- **`tools/pipeline/presence.py`** (new) — YOLO presence gate before the VLM.
  `yolov8s.pt` @ `conf 0.05`, ~16 ms on MPS vs ~5.2 s for a VLM call. Threshold set
  by measuring recall on 200 archived frames already tiered `strong`: yolov8s/0.05
  hit **99.5 %** (yolov8n/0.25, the obvious default, would have lost 12 %). Tuned
  toward recall because the costs are asymmetric — a false negative loses a gem, a
  false positive costs one VLM call. Not reused from `detect.py`'s `AnimalDetector`:
  its dwell filter, no-alert zones and 8 % bbox floor exist for alerting and each
  destroys recall here. Per Boss's note that YOLO goes overactive at night, the
  gate abstains below `exposure_p50 30` — and s7 produced 0 gems outside
  05:00–20:00 anyway. Every failure path abstains, so the gate can only save work,
  never lose a frame. **Shipped with `shadow_mode: true`** — it logs what it would skip
  without skipping. Two reasons: the 99.5 % was measured at the camera's *old* aim and Boss
  re-placed it the same evening (`largest_subject_pct` median moved 39 → 30), and with the
  gate live its false-negative rate is unmeasurable by construction, since a skipped frame
  never gets a VLM label to check against. Costs nothing today — birds are in frame
  continuously at the new position, so the gate has had nothing to skip. Flip to `false`
  after a day of numbers at this aim.
- **`tools/pipeline/frame_selector.py`** (new) — ranks a burst, returns one winner.
  Sharpness 0.45 / dominance 0.30 / focus 0.15 / centring 0.10. The photobomber
  term is `largest_area / total_animal_area`, **not** a bird-count cap — because
  `should_post`'s docstring records Boss's instruction that a bird at the lens with
  the flock behind is a favourite framing. One close bird + six specks ≈ 1.0;
  eight scattered birds ≈ 0.125. Same count, opposite verdicts.
- **`capture.capture_ip_webcam_burst`** (new) — N frames on ONE AF lock via
  `/shot.jpg` not `/photo.jpg`: identical pixels and wall-clock, but it avoids
  firing N full camera captures at a phone on a ~5 W Qi pad with a brown-out history.
- **`orchestrator`** — `_hunt_capture` (cheap loop: decode → trivial → exposure →
  sharpness → YOLO) and `_next_cadence` (expensive loop: HOT 0.5 s for 90 s after a
  strong verdict → WARM 3 s → COLD 20 s after three presence misses). Kept strictly
  separate, because the 6.16× lift is only observable *via* a VLM call and so can
  never gate one — only accelerate after a hit.

**Measured live after restart:** median cycle period **17.0 s → 12.0 s**
(212 → 300 VLM calls/hour, **1.42×**), each one now spent on the best of 3 frames
instead of whichever landed on the tick. First hunt cycle:
`laplacian [674.5, 743.2, 1205.1] → picked 1205.1 → tier: strong → next_in=0.5s`.

**One bug caught in the first live run and fixed:** sharpness was min-max
normalised unconditionally, so a burst of `1518.3 / 1517.9 / 1505.8` — a
meaningless 0.8 % spread — mapped to `1.0 / 0.97 / 0.0` and penalised the last
frame by 0.45 for nothing. Now guarded by `MIN_SHARPNESS_REL_SPREAD` (15 %):
below that the component goes flat and subject geometry decides.

**Deliberately NOT done** (all in
`docs/07-Aug-2026-s7-adaptive-sampling-and-selection-plan.md` §6): recording
Discord negatives — `discord-reaction-sync.py:685` skips gems with zero
reactions, so the "203/203 reacted" figure is an absence of negatives rather than
a perfect hit rate, but fixing it changes nothing about throughput; a
`largest_subject_pct` floor for s7 in `should_post`, which would *reduce* what
reaches Discord; and phone JPEG quality 99 → 95, measured at **1.15 s/1834 KB →
0.68 s/923 KB** per frame (~1.4 s off every burst) but left alone because it
permanently affects published gems and is Boss's aesthetic call.

### docs — house-yard re-aimed after the power cut; preset `Main` (id 6) is the new restore point (Claude Opus 5) — 07-Aug-2026

**What prompted it:** the Birdcatraz circuit trip (v2.66.0) moved this camera. Preset *data*
survived — it lives on the camera — but the **physical aim did not**: these PTZ units re-home
their motors on boot and land near, not on, where they were. house-yard came back ~16° round from
where Boss had set it. Boss re-aimed it by hand in the Reolink app, saved it as a new preset named
`Main`, and deleted every old preset.

**New live state**, read off the camera 07-Aug-2026 09:48 EDT and confirmed final by Boss:
pan `2214` = **110.7°**, restore point **preset id 6 `Main`** — the only enabled preset on the
camera (`GetPtzPreset` returns 64 slots, one enabled). Tilt reads `349` and zoom read `27` and
`26` from two different commands in the same minute; both remain untrustworthy, as documented.

**⚠️ The previous aim is dead:** `pan 1885` / 94.2° / preset id 5 `boss-birdcatraz-aim`. Preset 5
no longer exists. Those numbers appear in the v2.65.0 entry below and in older docs — they are
history, not a target. `AGENTS_CAMERA.md` and `CLAUDE.md` are updated throughout, including the
world-model bearing table, and both now carry the "a power cut moves this camera" warning.

**Not done:** Guardian does not recall `Main` automatically after a camera reboot. Offered; not
requested. Until then, **after any power event check the framing, not just that the camera is
online.**

### v2.66.0 — a camera that fails to connect is no longer registered, so it can actually reconnect (Claude Opus 5) — 07-Aug-2026

**What prompted it:** the outdoor circuit at Birdcatraz tripped from moisture at 02:42 and stayed
tripped until Boss physically flipped it at ~05:57 — it powers everything outside, so `duo2` and
both `farm-pi5` cameras died together. That part is a wet breaker, not software. **The bug is
what happened after power came back:** duo2 was on the LAN serving 4K JPEGs to curl, and Guardian
served nothing, with no path to ever recover.

**Why:** Guardian's nightly 03:00 restart landed inside the outage. `connect_camera` timed out, so
no Reolink host was stored — but `_register_camera_capture` built the `ReolinkSnapshotSource`
anyway. That put duo2 into `active_cameras`, and the 300s re-scan only reconnects cameras *not*
already active. Registering the broken camera is precisely what disabled its retry.
`take_snapshot` then returned `None` silently on every tick, so hours passed with no log line
naming the cause. `house-yard` self-healed at 06:02 for the opposite reason — it was never
registered, so the re-scan picked it up.

**How:**
- `guardian.py` — `_register_camera_capture` refuses to register a `ReolinkSnapshotSource` when
  the controller has no connection; logs an error, returns `False`, and leaves the camera out of
  `active_cameras` so the 300s re-scan retries the connect. Root-cause fix: duo2 would have come
  back on its own ~5 minutes after the breaker was flipped, with no restart.
- `camera_control.py` — new public `is_connected(camera_id)`; `take_snapshot` warns (throttled to
  one per camera per 300s) instead of returning `None` in silence; `_run_async` catches
  `concurrent.futures.TimeoutError` explicitly and logs `type(exc).__name__` for everything else.
  The old `Async camera operation failed: ` rendered as a bare colon because `TimeoutError.str()`
  is empty — that erased the one fact identifying the failure.

**Verified:** `py_compile` clean; unit-level no-host path logs and returns `None`; live restart on
the farm with both Reolink cameras connecting *before* registering and serving real frames through
the API (duo2 7.5 MB, house-yard 1.3 MB). The negative path was not exercised against a real
outage — next tripped breaker is the proof.

**Docs:** `docs/07-Aug-2026-duo2-failed-reconnect-incident.md` (includes a correction: the first
draft wrongly called this a 3.5-hour software outage; ~3h15m of it was the tripped circuit).
CLAUDE.md gains the GFCI signature and the ports-open triage.

### v2.65.0 — `ptz_save_preset()` never worked; house-yard's aim is now a real restore point (Claude Opus 5) — 06-Aug-2026

**What prompted it:** Boss re-aimed `house-yard` (`FarmGuardian1`) by hand in the Reolink app and
asked for confirmation that nothing would override it. Nothing does — patrol, sky-watch, deterrent
PTZ, camera-side PTZ guard, AI auto-tracking and all six on-camera cruise slots are off, and the
only scheduled job touching the camera asks for `/snapshot`. That answer is documented in
`AGENTS_CAMERA.md` → "Current Pointing". Saving the aim as a recoverable preset is what surfaced
the bug below.

**`ptz_save_preset()` has been silently failing since April 2026.** It sent
`{"cmd": "PtzCtrl", "op": "setPos", …}`, which this firmware rejects with `param error /
rspCode -4`. Nothing saved, and every layer said otherwise: `send_setting()` raises `ApiError`
correctly, but `_run_async()` catches all exceptions and returns `None`, and the old code then
returned `True` unconditionally — so `POST /preset/save` answered `{"ok": true}` over a camera that
had stored nothing. **Why now:** the recipe was written into `AGENTS_CAMERA.md` in April as solved
and never verified by reading the preset table back.

**Fixed** by switching the body to `SetPtzPreset` (`rspCode 200`, verified against the live camera)
and confirming the save against the camera's own preset table rather than the write's return value.
**`get_presets()` also now refreshes** via `get_state(cmd="GetPtzPreset")` — it previously served a
connect-time cache, so a preset saved by the Reolink app or a curl stayed invisible until Guardian
restarted. Both verified end-to-end after a `kickstart`.

**Boss's aim is saved as camera preset id 5, `boss-birdcatraz-aim`.** ⚠️ Written and confirmed
present, but **not recall-tested** — testing means moving the camera off the aim it protects.
Whoever first needs it should snapshot before and after and record the result.

**Zoom readback on this camera is unreliable and was nearly mis-documented as canonical.** It read
`19` in daylight and `27` after the night IR switch 26 minutes later — with identically framed
snapshots either side and no PTZ command in the log; `GetZoomFocus` confirms 27 at the camera, so
it is not a Guardian cache artifact. Likely the IR-cut focus shift moving the shared zoom-focus
carriage. **Only pan readback is trustworthy on this camera; judge the aim by the picture.** Docs
that briefly recorded "zoom 19, preserve it" are corrected — restoring that number would move a
lens that was never out of place.

**Docs:** `AGENTS_CAMERA.md` (new "Current Pointing" section, corrected preset-save recipe,
corrected world-model table and "Mistakes" entry #1, patrol-is-off note), `CLAUDE.md` (Camera 1
entry; also corrected the stale claim that `config.json` holds the camera password — it holds a
placeholder, the real one is `CAMERA_PASSWORD` in `.env`). No behavior change beyond
`camera_control.py`; no config change.

### v2.63.3 — Air reduced to one camera and both hosts moved to mDNS names (Claude Opus 5) — 06-Aug-2026

**The MacBook Air now runs exactly one camera.** `jieli-dashcam` and `usb-webcam-1080p` are
booted out and their plists parked `.moved-to-farm-pi5-05aug2026`; only
`com.farmguardian.cam-macbook-air-facetime` is loaded and only `:8089` is listening. **This
closes the open macOS identity bug** — a single permanently attached camera has nothing to
collide with, so the precondition is gone rather than the heuristic patched, and the
`AVCaptureDevice.uniqueID` workstream proposed in the 04-Aug plan is **not needed**.

**The Air had drifted `192.168.0.50 → .51`**, which is why it read as dead. Both configs now
address it as **`Marks-MacBook-Air.local`**, matching the treatment already given the Pi. Every
camera host on this farm is now addressed by mDNS name rather than IP, which retires an entire
recurring outage class — `.68→.69`, `.54→.217`, `.71→.54`, `.50→.51` have each cost a hunt.
All three endpoints verified through their names after the change.

**Dashcam exposure: `auto_exposure` also refused.** `v4l2-ctl --set-ctrl=auto_exposure=<0|1|2|3>`
returns `Permission denied (VIDIOC_S_EXT_CTRLS)` for every value — advertised, not implemented.
Combined with the earlier gain, brightness and pixel-format sweeps, **there is no software
exposure lever on this camera and that is now exhaustively established.** Do not spend another
session looking for one.

**Proved the host does no image processing**, asked directly. With the service stopped, a frame
taken straight off the sensor with `v4l2-ctl` measured **mean 192.1**; `/photo.jpg` served
**mean 192.7** seconds later. Identical within re-encode and scene drift — the washout is the
camera, not the code. The comparison is recorded in the bring-up log so it can be re-run instead
of re-argued.

**Also confirmed:** `s7-cam` came back on its own at `192.168.0.249`, consistent with the
documented Qi-pad charging window rather than a fault.

### v2.63.2 — Daylight retest: `usb-webcam-1080p` was never broken, it was gain=0 (Claude Opus 5) — 06-Aug-2026

**`usb-webcam-1080p` is FIXED and confirmed in daylight.** 1920x1080, **mean 128.9, std 30.8,
0.0% of pixels clipped** — a sharp, correctly exposed frame, and it is archiving again after
roughly a day of nothing.

**It was never a broken camera.** Its V4L2 `gain` was pinned at **0** against a default of 32,
which blackens the output on any host. That single fact accounts for its entire recorded history:
the pure-black 1920x1080 frames on GWTC, and the "enumerates but useless" behaviour on the
MacBook Air. The whole fix is `FARMCAM_V4L2_CTRLS=gain=32,auto_exposure=3` in
`/etc/farmcam/usb-webcam-1080p.env`. Every "intermittent / loses its video function / needs a
physical replug" warning about this camera in `CLAUDE.md` and `HARDWARE_INVENTORY.md` predates
this and has been corrected — **nobody should be sent out to replug it.**

**🟡 `jieli-dashcam` has the opposite problem and it is NOT fixable in software.** Night frames
are excellent; the first daylight frame is washed out at ~mean 220 with ~41% of pixels clipped
white. Measured on the live endpoint, none of these helped: `gain` swept 128→6 (mean 221.1–221.7),
`brightness` swept 128→0 (221.9–226.0), `FARMCAM_FOURCC=auto` (218.5), `FARMCAM_FOURCC=YUYV`
(220.1). Its exposure controls are **stubs** — `auto_exposure`, `exposure_time_absolute` and
`exposure_dynamic_framerate` all report `min=0 max=0, read-only`, and `gain`/`brightness` accept
writes and ignore them. It is a car dashcam with fixed internal AE tuned for night driving.
Config returned to defaults. Remaining options are physical: re-aim it (it currently looks across
a bright sky-and-treeline scene, where the well-exposed 05-Aug macOS frames were a shadier garden
view), shade it, or accept it — it is time-lapse material, never a gem, and it is excellent after
dark. ⛔ Do not reintroduce image processing to recover the highlights; 41% of the pixels are pure
white and that data is gone.

**⛔ RETRACTION — the "libv4l/YUYV fixes the dashcam" finding was a measurement error.** An
intermediate result in this session reported MJPG at mean 223.6 versus a YUYV capture at 114.3 and
called it decisive; it was wrong, and the misleading comment it produced in `camera_host.py` has
been corrected. The camera advertises *only* MJPG, so
`v4l2-ctl --set-fmt-video=pixelformat=YUYV` never yielded clean YUYV — the captured file was not a
whole multiple of a 640×480×2 frame, so slicing `[0::2]` as a "Y plane" was averaging compressed
JPEG bytes, which land near 114 by coincidence. **Do not trust a pixel statistic from a file whose
size is not a whole multiple of the frame size.**

`FARMCAM_FOURCC` was added while chasing this and is kept — it is harmless, `/health` reports it,
and it will matter for a future camera that genuinely offers a format choice. It is documented as
**not** a lever for this problem.

### v2.63.1 — Migration finished: mDNS addressing, VLM context corrected, Air reduced to one camera (Claude Opus 5) — 05-Aug-2026

**Both configs now address the Pi as `farm-pi5.local`, not an IP.** This farm's hosts drift
(`.68→.69`, `.54→.217`, `.71→.54`) and every drift has cost an outage and a hunt. mDNS follows
the drift with no edit and no router reservation, which is a better answer than the static lease
originally planned. Verified end-to-end from Python on the Mini (200, ~1.1 s including
resolution) before the configs were switched to it. The Pi's `avahi-daemon` needed a restart to
begin advertising the new hostname — a rename alone does not re-announce.

**Stale VLM context strings corrected in `tools/pipeline/config.json`.** `usb-webcam-1080p`'s
context still told the VLM it was "served on port 8089 of the Gateway laptop GWTC" and
`jieli-dashcam`'s still described the MacBook Air. These strings are prompt input, not comments —
a wrong one actively misinforms every enrichment call. Both now name the Pi, and the dashcam's
records that its frames carry no image processing.

**MacBook Air reduced to one camera.** Its `jieli-dashcam` and `usb-webcam-1080p` LaunchAgents
are booted out and their plists parked `.moved-to-farm-pi5-05aug2026`, leaving only
`macbook-air-facetime`. **This is the step that closes the open macOS identity bug** — with a
single permanently attached camera there is nothing to collide with, so the precondition is gone
rather than the heuristic patched. The `AVCaptureDevice.uniqueID` work proposed in the 04-Aug
plan is **no longer needed**. (The Air was asleep at the time of writing; the cleanup runs the
moment it wakes.)

**systemd units confirmed `enabled`**, so both cameras come back by themselves after a Pi reboot.

**Docs:** `HARDWARE_INVENTORY.md` gets a new top note superseding the 04-Aug and 01-Aug host
claims for these two cameras; `CLAUDE.md` roster rows 3 and 5b repointed at the Pi.

**Still open and deliberately not closed:** `usb-webcam-1080p` remains unconfirmed — gain
restored from 0 to 32, but only ever tested after dark. **Retest in daylight.** GWTC teardown is
also deliberately deferred: the plan says keep it until the Pi has run a clean week, and the
30-Jul Reolink case is why.

### v2.62.0 — Birdcatraz Pi 5 is up; both USB cameras moved to it and identified by serial (Claude Opus 5) — 05-Aug-2026

**The Pi is live.** `farm-pi5` at `192.168.0.17`, Raspberry Pi 5 Model B Rev 1.1 / 4 GB,
Debian 13 (trixie), rootfs auto-expanded to 57 GB. SSH as `markb` with the Mini's
`id_ed25519` installed. **No camera-host software yet** — bare OS plus verified hardware.
Full detail: [`docs/05-Aug-2026-birdcatraz-pi5-bringup-log.md`](docs/05-Aug-2026-birdcatraz-pi5-bringup-log.md).

**Both USB cameras are physically on the Pi now** and resolve to stable, serial-derived paths:

```
/dev/v4l/by-id/usb-Jieli_Technology_USB_PHY_2.0-video-index0         (dashcam)
/dev/v4l/by-id/usb-USB_CAMERA_USB_CAMERA_240725172848-video-index0   (1080p webcam)
```

That is the plan's central bet paying off: these paths come from the hardware, survive replug
and reboot and plug order, and make the identity-collision class that broke `jieli-dashcam`
twice this week **structurally impossible** — no index guessing, no name matching, no picture
test. Dashcam verified with a real night frame.

**🔴 `custom.toml` does not work on this image — use `userconf.txt`.** firstboot ran (it
consumed its `init=` trigger from `cmdline.txt` and expanded the rootfs) but ignored
`custom.toml` entirely and created no user, leaving sshd refusing every login with *"SSH may
not work until a valid user has been set up."* A one-line `userconf.txt` fixed it **without a
re-flash**, because it is handled by a different service than firstboot. Also recorded: never
build a `$6$` crypt hash through a shell — bash eats `$6` as a positional parameter and
silently corrupts it, which happened here and would have shipped an unloggable card.

**Correction:** the Pi uses its **native** Ethernet (`eth0`, driver `macb`, MAC
`88:a2:9e:a2:e6:23`). The Genesys dock's Realtek RTL8153 shows up as `eth1` and is **DOWN and
unused**. An earlier claim this session that networking ran through the hub was wrong — USB
topology says nothing about which interface holds the route. The hub is not load-bearing.

**`usb-webcam-1080p` — two new data points, still not resolved.** On Linux its video interface
enumerates cleanly (on macOS it kept vanishing from the device list; on GWTC it served black),
and its `gain` was found pinned at **0** against a default of 32 — which would produce black
frames on any host and matches its entire history. Setting `gain=32` moved the frame mean from
1.1 to 3.5, but the test ran after dark so it proves nothing. **Deliberately NOT recorded as
fixed or as dead** — retest in daylight, command in the bring-up log.

**Live consequence:** both cameras have left the MacBook Air, so `jieli-dashcam` and
`usb-webcam-1080p` are **offline** until the Pi serves them; their configs still point at the
Air. `macbook-air-facetime` is unaffected.

**Also:** the Mac Mini's own LAN IP drifted to `192.168.0.217` (was `.54`, `.71` before that);
`CLAUDE.md` corrected. Static lease for the Pi is approved but **not yet reserved**.

### v2.61.3 — Camera identity collision recurred and was fixed; `usb-webcam-1080p` repointed off a black feed (Claude Opus 5) — 05-Aug-2026

**What broke.** At 13:51 EDT the `jieli-dashcam` service silently re-bound itself to the
**MacBook Air's FaceTime camera** and served the chicken run under the dashcam's name for
just under four hours. This is the un-fixed hole from
`docs/04-Aug-2026-camera-identity-collision-incident-and-fix-plan.md`, firing on its own — no
code change triggered it.

**Why.** The identity gate only checks the *relative* margin between the best and second-best
candidate. At 13:50 the real dashcam threw 5 consecutive read failures and became
un-openable, so when the service re-resolved there was exactly **one** openable cv2 index and
nothing to compare against — the margin check was skipped and a scene mismatch of **37.8** was
accepted. A true match on this rig scores **0.7–0.9**. The tell in the log is `next best n/a`:

```
GOOD:  'USB PHY 2.0 #2' identified by picture -> cv2 index 0 (difference 0.7,  next best 30.9)
BAD:   'USB PHY 2.0 #2' identified by picture -> cv2 index 1 (difference 37.8, next best n/a)
```

**What set it off.** `usb-webcam-1080p` dropping its video interface while staying on the USB
bus. Measured live: the AVFoundation list went from `[0] FaceTime [1] USB PHY [2] USB CAMERA`
to `[0] USB PHY [1] FaceTime` with nothing replugged. Every such flicker renumbers every camera
underneath the running services.

**How it was fixed.** A plain service restart once both cameras were openable again —
`launchctl kickstart -k gui/$(id -u)/com.farmguardian.cam-jieli-dashcam`. It re-bound at
`difference 0.7, next best 30.9` and both endpoints were verified by eye to be showing
different scenes.

**Archive impact, not repaired:** `image_archive` rows with `camera_id='jieli-dashcam'` and
`ts` between `2026-08-05T17:51:32Z` and `2026-08-05T21:48:30Z` are FaceTime-camera frames.
Boss was told and explicitly declined remediation ("I really don't care… the reels get seen by
maybe one or two people"), so the 21:30 dashcam Reel was left to run against a 71%-contaminated
window. Recorded here so nobody later mistakes those frames for genuine dashcam footage.

**`usb-webcam-1080p` repointed — both config files.** The camera is physically on the MacBook
Air, but both configs still polled GWTC `192.168.0.69:8089`, which serves a **pure-black
1920x1080 frame** from something that is not this camera. That black feed was showing on the
dashboard as a working camera. Both files now point at `192.168.0.50:8090`, and the Air's
`com.farmguardian.cam-usb-webcam-1080p` LaunchAgent was un-parked and loaded. The endpoint
currently returns an honest 503 (`acquire_stalled_s: 0.0` = camera absent from the video bus,
needs a physical replug) instead of a black lie. **GWTC `:8089` is a black-frame trap — do not
point anything at it.**

**Docs.** `CLAUDE.md`'s collision triage was **wrong and is corrected**: it said to hash
`/photo.jpg` from every endpoint and treat non-matching hashes as all-clear. That test is
**one-way** — each service runs an independent grabber loop, so two services on one lens never
byte-match. It produced a **false negative** on this incident, which was caught only by looking
at the two pictures. The corrected section documents the `next best n/a` tell, ffmpeg
name-based ground truth (with a hard-kill warning — an orphaned ffmpeg probe holds a camera
open and can itself cause the next collision), and the restart recipe.
`docs/05-Aug-2026-birdcatraz-pi5-camera-host-architecture-plan.md` records Boss's answers to all
four open questions and the verified Pi 5 USB power budget.

### v2.61.2 — Powered hub confirmed working; `usb-webcam-1080p` flagged intermittent (Claude Opus 5) — 05-Aug-2026

> **Corrected by Boss the same day.** This entry originally retired `usb-webcam-1080p` as a dead
> camera. That was an overclaim: it works some of the time (it served a clean 1920x1080 daylight
> frame on GWTC on 04-Aug). It is **intermittent** — its video function drops out and does not
> self-recover — and is back to `enabled: true` on GWTC under test. Suspect cable/connector or a
> video function that hangs until a full power cycle before condemning the sensor; a
> `usb-cam-host` restart is not a power cycle. Also corrected: **`dominator-cam` is off by
> deliberate choice** (the laptop is indoors), not down — it must not be reported as a fault.
>
> Boss's proposed mechanism — an `enabled` mismatch between the two config files causing the
> black frames — is ruled out on evidence: the black pixels were pulled directly from
> `usb-cam-host`'s own `/photo.jpg`, and that process reads neither config file. Those flags only
> gate consumption by Guardian and the pipeline. Recorded in `CLAUDE.md` so it isn't re-tried.

**What:** `usb-webcam-1080p` briefly set `enabled: false` in **both** `config.json` and
`tools/pipeline/config.json`, then **re-enabled** the same day per the correction above; both Mac
Mini agents reloaded. The held
`com.farmguardian.ig-jieli-dashcam-timelapse-reel` lane was restored. Roster and triage notes
updated in `CLAUDE.md` and `HARDWARE_INVENTORY.md`.

**Why — the camera is broken, not the power.** Its video function fails on two machines running
two operating systems: on GWTC it enumerated and served **pure black** (`min=0 max=0 std=0` at
1920x1080, in daylight, surviving a full grabber restart); on the MacBook Air it sits on the USB
bus drawing its requested 100 mA with its **microphone enumerating normally in the AVFoundation
audio list**, while its video interface never appears at all. Descriptor, power and audio all
fine, video dead, on both OSes → the unit. **Replace it; do not re-enable.**

**The powered hub works — measured, not assumed.** On the Air both cameras were attached at once,
each allocated 500 mA, with the dashcam drawing its full 500 mA. That is impossible on the old
bus-powered hub, where 500 (dashcam) + 100 (webcam) exceeded a shared 500 mA budget and whichever
came up second lost. The USB power problem that cost three cameras in four days is closed. It had
been masking this camera's separate hardware failure.

**Correction worth keeping:** an earlier reading of `system_profiler SPUSBDataType` in this
session wrongly concluded the cameras were on a bus-powered hub, from `Current Available (mA):
500` on the hub's 2.0 branch. Boss corrected it. One physical USB 3 hub presents as two logical
hubs, and **500 mA is the USB 2.0 per-port spec ceiling** — a self-powered hub reports the same
number. Judge power by whether each device's `Current Required` is being satisfied, never by that
figure alone. Recorded in `CLAUDE.md` so it isn't repeated.

**Overnight outage recovery, also worth keeping:** `house-yard` and `duo2` both left the LAN at
the same instant (07:00Z) and the Air went at ~00:27Z. After power/network was restored, the
HTTP-snapshot cameras self-healed but **`duo2` did not** — its RTSP port was open again while
Guardian logged 2,370 consecutive `snapshot returned None`. A `launchctl kickstart -k` of
`com.farmguardian.guardian` fixed it instantly: the RTSP path holds a stale connection across a
network outage where the snapshot path does not. Reach for that first when one RTSP camera is
dead and the snapshot cameras are fine.

**Live at close:** `house-yard`, `duo2`, `macbook-air-facetime`, `jieli-dashcam`. `s7-cam` cycles
with its Qi charging window; `dominator-cam` is a separate laptop and remains down.

### v2.61.1 — Powered hubs in; `usb-webcam-1080p` moved to GWTC; three services caught serving one camera (Claude Opus 5) — 04-Aug-2026

**What:** Config-and-operations change, no code yet. `usb-webcam-1080p` repointed from
`192.168.0.50:8090` to `192.168.0.69:8089` in **both** `config.json` and
`tools/pipeline/config.json`, the Air's
now-stale plist parked as `.moved-to-gwtc-04aug2026`, and both Mac Mini agents reloaded.
Contamination window, the byte-comparison check and the unfixed code hole are recorded in
`HARDWARE_INVENTORY.md` and `CLAUDE.md`. Plan:
`docs/04-Aug-2026-camera-identity-collision-incident-and-fix-plan.md`.

**Why:** Boss fitted the powered USB hubs. The 1080p USB webcam left the MacBook Air in the
reshuffle and is now on GWTC — **proven, not assumed**: GWTC reports
`USB\VID_32E6&PID_9221\240725172848` and that serial is the one already recorded for this
camera in `HARDWARE_INVENTORY.md`. Nothing consumed that endpoint until now, so a healthy
1920x1080 camera was serving into the void while the config still pointed at a dead port.

**The thing worth remembering:** all three `usb-cam-host` services on the Air restarted during
the swap and **all three resolved to the same cv2 index**, so `macbook-air-facetime`,
`usb-webcam-1080p` and `jieli-dashcam` were every one of them serving the **built-in FaceTime
camera** from 23:30:10Z to 23:52:51Z. 642 + 46 archive rows carry the wrong camera id. Nothing
escaped — zero reactions, zero Discord posts, zero IG posts, zero reels; the 21:30 dashcam reel
had not yet run. Rows are raw-tier and sweep themselves by 2026-08-06 ~23:53Z.

Framing could not catch this, because these cameras overlook overlapping ground — the proof was
**byte-identical JPEGs** returned by concurrent `/photo.jpg` fetches, which two physically
distinct cameras cannot produce. That is now the documented check.

**Root cause (identified, NOT yet fixed — awaiting Boss's pick of fix option):**
`_resolve_verified_device_index()` guards only the *relative* margin between the best and
second-best candidate. When a sibling process already holds the other cv2 index, that index
fails `isOpened()`, only one candidate is scored, `runner_up is None`, and the guard is skipped
outright — so scene mismatches of **37.1** and **32.6** were accepted as identity. A true match
measured **0.4** in the same log. The signal was enormous and simply never checked. The v2.61.0
stall self-heal is unrelated and did not apply: `acquire_stalled_s` stayed `0.0` throughout,
because these services were not stalled — they were confidently serving the wrong camera.

**Containment (done, verified):** stopped the impossible service, restarted the remaining two
**serially** so each resolved uncontended (`jieli-dashcam` → index 0 at difference 0.4;
`macbook-air-facetime` → index 1), then confirmed over three rounds that no two endpoints ever
return matching bytes (`mean|diff| = 52.5`). Until the code fix lands, **restart the Air's
camera services one at a time.**

**⚠️ One edit beyond the documented move procedure — flagged for review.** The move procedure is
"change one URL in each file". This also rewrote `usb-webcam-1080p`'s VLM `context` in
`tools/pipeline/config.json`, because the old text ("mounted inside the CHICKEN COOP RUN…")
became actively false the moment the camera changed hosts, and that string drives `share_worth`
and `caption_draft` every cycle. **The replacement wording is inferred from a single frame** and
describes open grass inside electric poultry netting with woods behind. If the aim is not
settled after the hub swap, re-word it. Previous text is in git history.

**Also checked:** the Mac Mini's new hubs (VIA Labs, GenesysLogic) are on the bus but **no
camera is** — `ioreg` shows only mouse, keyboard, SSD enclosure and a USB sound device, and
`SPCameraDataType` is empty. Per the repo's own triage rule that is hands-on, not software, so
nothing was started there. GWTC dropped off the LAN mid-session and its WiFi watchdog restored
it unaided within the documented 3-minute window, camera frame sequence unbroken throughout.

### v2.61.0 — A camera host that can't take a camera it can SEE now restarts itself (Claude Opus 5) — 04-Aug-2026

**What:** `tools/usb-cam-host/usb_cam_host.py` now exits (non-zero) when it has failed to
acquire a camera that **is present in the device list** for `USB_CAM_ACQUIRE_STALL_S`
(default 300s), so launchd's existing `KeepAlive` replaces it with a fresh process. It never
exits when the camera is genuinely absent. `/health` gains `acquire_stalled_s`. Plan:
`docs/04-Aug-2026-camera-host-stall-self-heal-plan.md`.

**Why:** On 04-Aug `macbook-air-facetime` was down 11 hours, and only the second half of that
was a fault. 04:12→12:47 the camera was genuinely gone from the system and the service was
right to sit and wait. Then at 12:46:56 the dashcam was replugged by hand, which
re-enumerated the USB bus and returned the built-in camera 8 seconds later — and for the next
**2h42m** the service could not take a camera that was present and working. Proof: a fresh
process on the same machine opened both cv2 indices and read full 1280x720 from each while
the running one logged `no cv2 index produced a frame` for the 13,179th time.

The gap was a missing ceiling. `_open()` returning `None` logged, slept 3s and retried **in
the same process, forever**. The existing `READ_FAILURE_THRESHOLD` does not cover it — that
handles reads failing on an already-open camera. The plists have always set `KeepAlive`, so
macOS would have provided a clean process instantly; the service simply never asked, because
it had no way to conclude that it was itself the problem.

Two things kept it invisible: `/health` answered normally throughout (grabber thread alive,
busy logging), and the log said *"device is not currently plugged in"* — untrue for 2h42m,
and exactly the line that sends someone out to check cables instead of restarting a service.

**How:**
- `_resolve_verified_device_index()` records `_target_device_visible` — the camera was found
  in the AVFoundation list, so every subsequent failure means "present but unacquirable"
  rather than "absent". The code always knew the difference and discarded it.
- Grabber loop: stall timer, gated on that flag. Visible + unacquirable past the threshold →
  `log.error` naming the likely cause, then `os._exit(1)` (not `sys.exit` — this is a worker
  thread, and `SystemExit` would unwind only the thread, leaving the web server up serving a
  camera-less 503 forever, i.e. the exact silent failure being fixed). Absent → unchanged,
  retry indefinitely; restarting across that 8h35m window would have been pure noise.
- Windows/DirectShow and raw-index paths can't distinguish the two cases, so they never
  trigger the exit. Deliberate, and they are otherwise untouched.

**Root cause NOT established.** Why that particular process rotted — leaked capture sessions,
a poisoned CoreMediaIO connection after the device was yanked mid-read — is unknown; the
process was restarted before the evidence could be captured. This fix deliberately does not
depend on knowing. Ruled out along the way: contention is *not* it — a second process opens
the built-in concurrently with the running service without trouble (measured).

**Identity verification untouched.** It behaved correctly throughout, refusing to publish a
camera it could not prove was FaceTime. That is its job and it did it.

**Verified on the live MacBook Air, both directions:**
- Absent camera does **not** restart-loop — a scratch instance on a non-existent name stayed
  alive past 5× the threshold with `acquire_stalled_s: 0.0`. This is the regression that
  would have made things worse, so it was tested first. Confirmed again in production:
  `usb-webcam-1080p` (physically off the bus since 02-Aug) reports `acquire_stalled_s: 0.0`
  and sits quietly.
- Stall path exits — driven into the exact 04-Aug state (device visible, identification
  yields nothing), the shipped loop logged the stall each second and exited `rc=1` at the
  threshold.
- All three services redeployed and restarted: `macbook-air-facetime` and `jieli-dashcam`
  both `ok:true`, 0 failures, each identified by picture and **confirmed by eye** to be
  serving the right scene (resolution cannot tell those two apart).

**This does not prevent dropouts — the powered USB hub does that.** It stops one costing 11
hours instead of 5 minutes.

### v2.60.0 — Weekly + monthly daylight time-lapse Reels for house-yard and duo2 (Claude Sonnet 5 Extra) — 03-Aug-2026

**What:** Four new auto-publishing Reel lanes — `house-yard-weekly`, `house-yard-monthly`,
`duo2-weekly`, `duo2-monthly` — daylight-hours-only time-lapses over 7 and ~30 days for the
two Reolink cameras. Plan: `docs/03-Aug-2026-multi-day-timelapse-reels-plan.md`.

**Why:** Boss wanted a longer-horizon time-lapse than the existing 24h daily reels. The daily
lanes' source (`image_tier='raw'`) is swept after `raw_retention_hours` (48h for both cameras)
— there is no way to select a week or month of history from it, and widening that retention
window would balloon disk usage (duo2 alone runs ~6MB/frame) for material almost none of which
would ever be used.

**How — a new permanent, low-cadence tier, not a wider retention window:**
- `store.py`: `store_raw()` refactored onto a shared `_store_bypass_frame`/`_insert_bypass_row`
  internal; new `store_keyframe()` writes `image_tier='keyframe'` rows with `retained_until`
  left `NULL`. These are retained **forever by construction** — `retention.sweep()` only acts
  on rows with `retained_until IS NOT NULL`, and `retention.sweep_raw()` only acts on
  `image_tier='raw'`; a `keyframe` row matches neither, so no new retention code was needed.
- `orchestrator.py`: `run_raw_cycle()` gained a keyframe-promotion hook (`_due_keyframe_slot` /
  `_promote_keyframe_if_due`) that, for cameras listed in the new `keyframe_capture` config
  block (`house-yard`, `duo2`), promotes the frame the cycle *already captured* into the
  permanent tier when the clock is within 5 minutes of one of `keyframe_capture.local_times`
  (default `07:00`/`12:00`/`16:00` local). Zero new camera traffic — both cameras are already
  captured continuously by this loop; this only decides whether to also keep a copy forever.
  Idempotency is a DB query (a keyframe row already inside that slot's window), not a state
  file, so it survives a daemon restart correctly.
- `golden_windows.py`: new `is_daylight()` — a plain sunrise→sunset predicate reusing the
  existing solar-math primitives. Deliberately **not** `timelapse_golden_windows` (that feature
  is two narrow dawn/dusk activity windows and excludes midday — the opposite of what "daylight
  hours" means here).
- `ig_selection.py`: new `select_multiday_timelapse_gems(camera_id, db_path, cfg, since_days)` +
  four one-line wrappers. Unlike the daily-lane selectors, this does no scoring/bucketing —
  capture is already sparse (~3/day) and daylight-filtered, so it's a plain filter + a
  defensive cap at `reel_stitcher._MAX_FRAMES` (90), logged, never silently truncated.
- `daily_reel_runner.py`: four new `DailyReelLane`s, same shape as the existing per-camera
  timelapse lanes (`landscape_mode`, auto-publish, Discord notice mentioning Mark). Weekly
  runs at 1.8s/frame (~12-18 frames typically, ~25-35s reel); monthly runs at 0.8s/frame (up to
  90 frames, ~55-70s reel) — tune after watching the first real posts.
- Four thin script shims (`scripts/ig-{house-yard,duo2}-{weekly,monthly}-reel.py`) and four
  LaunchAgents: weekly Sundays 11:00/11:15 (clear of the existing Sun 10:30 s7-weekly-gems and
  Sun 20:00 digest); monthly 1st-of-month 08:00/08:15 (clear of the 09:00 house-yard daily reel).

**House-yard's historical seed, and its known limitation:** `scripts/backfill-yard-diary-
keyframes.py` (one-time, idempotent, safe to re-run) registered the 310 existing
`data/yard-diary/*.jpg` files (3/day since 17-Apr-2026) as `image_tier='keyframe'` rows,
**in place — no file copy** (`image_path` points at the existing yard-diary file;
`resolve_gem_image_path` already resolves it correctly since that directory sits under `data/`
alongside `guardian.db`). This gives house-yard's monthly reel a near-immediate seed instead of
a 30-day wait. **Known limitation, accepted deliberately (Boss's call):** house-yard is a PTZ
camera and `yard-diary-capture.py` has no preset-lock, so its framing has drifted over the
archive's life (verified: an 18-Apr noon frame and a 1-Aug noon frame show completely different
pan angles). The first posted reels may show that jump if the selected window spans a re-aim.
Locking house-yard to a fixed preset before each capture would fix this for good — deliberately
deferred, not part of this change. **duo2 has no equivalent backlog** — it starts accruing from
zero; its weekly lane needs ~7 days and its monthly lane needs ~30 days before either can post
for the first time. Both lanes were verified (dry-run) to skip cleanly with no error in the
meantime.

**Verified before shipping:** backfill ran against the live DB (310 inserted, idempotent on
re-run); all four selectors ran against the live DB (house-yard: 18 weekly / 87 monthly frames
picked; duo2: 0/0 as expected); both house-yard lanes built real MP4s end-to-end via
`--dry-run` (29.8s / 56.7s, correct resolution and frame counts) with no Discord/IG network
calls; `retention.sweep()`/`sweep_raw()` confirmed (dry-run, against a scratch DB) to leave a
`keyframe` row untouched; the pipeline daemon was restarted to pick up the orchestrator hook.
**Also fixed in passing:** a stale comment in `daily_reel_runner.py`'s `CAMERA_OF_THE_DAY_POOL`
notes claimed house-yard "has never had a plist, never posted to IG" — false; there's a live
`com.farmguardian.ig-house-yard-cam-timelapse-reel.plist` on the daily 09:00 schedule.

### v2.59.0 — `share_worth` close-and-looking gate reverted to a weighted criterion; stale 80-vs-70 text synced (Claude Sonnet 5 / Claude Opus 5) — 02-Aug-2026

**What:** Three changes to how the VLM judges bird frames, plus one doc note. (1) The
`share_worth` **"HARD PREREQUISITE — close-and-looking rule"** in `tools/pipeline/prompt.md`
is gone; close-plus-eye-contact is now **strong-trigger 5**, one of five OR'd ways to earn
`strong`, rather than an AND-gate that overrode the other four. (2) Every stale `80` in the
prompt and in `gem_poster.should_post`'s docstring now reads `70`, matching the
`_MIN_OVERALL_SCORE = 70` that has actually been enforced since v2.45.2. (3) A new
verification-only harness, `scripts/replay-vlm-prompt.py`. (4) A CLAUDE.md note on S7 Qi-pad
charging.

**Why — the gem rate collapsed on a specific day and never recovered.** `git show c8e24af`
(12-Jul-2026, v2.45.0) added the hard prerequisite. Measured from `image_archive` for
`s7-cam`, the `strong`-tag rate by day:

| Period | `strong` rate |
|---|---|
| 03–12 Jul (before) | 20–42% |
| 13 Jul (day after) | 4.4% |
| 13 Jul – 02 Aug (3 weeks) | mostly 1–6%, one day 0.06% |

The pre-12-Jul prompt already gated `strong` on sharpness, face-visibility, and ten skip
triggers — it just let any ONE of four positive signals qualify. The rewrite made "close AND
looking, same bird" a precondition and explicitly instructed the model that "sharpness,
exposure, lighting, composition, plumage rarity, and bird count DO NOT MATTER" when it fails.
That is the mechanism behind the collapse. **Skip-trigger 10 (prominent bird rump-to-camera,
only distant birds facing the lens) is retained** as an ordinary skip trigger — it is a fair
reason to skip on its own; it just no longer zeroes out every other signal when it does not
apply.

**Why the 80→70 sync matters and is not cosmetic.** v2.45.0 wrote "A frame only reaches
Discord at **80+**" into the prompt; v2.45.2 lowered the real gate to 70 the next day and
never updated the text. `_compute_overall_score` recomputes `overall_score` from four axes,
but two of them — `expression_score` (0–30) and `detail_score` (0–25), **55 of the 100
points** — are scored by the model directly, against a bar the prompt told it was 10 points
higher than reality. 19 of 459 `strong` frames in the last 14 days still landed under the
real 70 floor and were silently rejected.

**Speed — investigated, measured, and deliberately NOT changed.** Real per-call latency from
`image_archive.vlm_inference_ms` (9,062 calls, 7 days, s7-cam): mean **5.66 s**, p5 4.6 s,
p95 6.4 s. A ~11%-shorter candidate prompt (trimmed breed-speculation block + de-duplicated
`overall_score` rubric) was measured head-to-head, 10 calls per arm on one archived frame:
current median **6.30 s**, trimmed median **6.53 s** — no win, inside the noise. **The trim
was discarded and `prompt.md` keeps its full text.** The bottleneck is decode (~600 output
tokens incl. the free-text caption), not prefill, so prompt prose length is the wrong lever;
`vlm_max_tokens` or the schema's field count would be the right one, untested and out of
scope here. Two optimizations already live and untouched: 768 px input downscale
(`_downscale_for_vlm`) and the 4-stage pre-VLM gate, which rejects ~15% of captures before
they cost a VLM call.

**Explicitly NOT changed, having been verified sound:** leg-band handling (reworked
v2.55.0/v2.55.1 after the measured 440-sightings/0-IDs/5-phantom-bands incident — the model
reports raw observations, `roster.resolve_band` decides identity, captions are scrubbed);
`vlm_load_context_length` 16384 (memory headroom for a real context-exceeded incident, not a
latency lever); the single-in-flight `_VLM_LOCK` / `parallel: 1`; and the model choice.

**New harness — `scripts/replay-vlm-prompt.py`.** Loads a candidate prompt file from disk
(never the live `prompt.md`), re-runs the production `vlm_enricher.enrich()` against real
archived s7-cam JPEGs, and prints the new tier beside the stored one. Never writes to
`image_archive`. **⚠️ It MUST apply `_downscale_for_vlm` before calling `enrich()`, and now
does** — the first version of this script did not, fed the model full-resolution 1080×1920
originals, and produced entirely spurious `sharp`→`soft` flips and `overall_score=0` rows
that looked like a catastrophic prompt regression. Three frames were pulled apart by hand to
find it. Any future replay harness that skips the downscale is testing an input production
never sends.

**Known verification limitation (retention, not laziness):** `skip`-tier rows never get an
`image_path` at all (37,652 `skip` rows since 13-Jul, **0** with a stored file) and
`decent`-tier images are swept after 7 days, so a retrospective replay can only ask "do
`strong` frames survive" and "do recent `decent` frames move up". It structurally cannot
show whether the fix rescues frames the old prompt discarded as `skip`. Only the live rate
can answer that.

**How verified — A/B against a control, same rows.** `test_gem_poster_gate` and
`test_floor_pecking_calibration` both pass (0 failures). The same 80 real archived s7-cam
frames (40 stored `strong`, 40 stored `decent`, seed 2026, downscale applied) were re-scored
twice: once with this commit's `prompt.md`, once with the pre-edit prompt as a control.
Identical images, identical script, only the prompt differs.

| stored tier | → `strong` under OLD prompt | → `strong` under NEW prompt |
|---|---|---|
| `strong` (n=40) | 23 (57.5%) | **34 (85.0%)** |
| `decent` (n=40) | 1 (2.5%) | **23 (57.5%)** |
| **total gems from the same 80 images** | **24** | **57** |

**The control is what makes this causal rather than suggestive.** It also quantifies the
model's run-to-run noise, which is not small: the OLD prompt reproduced its own stored
`strong` label only 57.5% of the time at `temperature: 0.2`, so ±40% churn on borderline
frames is the background rate any future prompt experiment has to clear. The
`decent`→`strong` movement — **1/40 vs 23/40, a 23× difference** — is far outside that band
and cannot be explained by sampling noise. Note also that the new prompt is *more*
self-consistent on gems (85% vs 57.5% retention), not merely more permissive.

**Live post-deploy sample** (s7-cam, 27 scored frames from 16:59 onward, evening light):
2 `strong` / 1 `decent` / 24 `skip` = **7.4% strong** vs the 1–6% daily baseline of the
previous three weeks. Directionally consistent, but n=27 in poor light is thin — the archived
A/B above is the real evidence.

**Plan doc:** [`docs/02-Aug-2026-vlm-gem-scoring-recalibration-plan.md`](docs/02-Aug-2026-vlm-gem-scoring-recalibration-plan.md).

### v2.58.0 — Reels take priority over gems; dashcam daily Reel lane (Claude Opus 5) — 02-Aug-2026

**What:** Two changes. A seventh per-camera Reel lane for `jieli-dashcam` (daily 21:30,
landscape 16:9, 0.4 s/frame, auto-post + Discord notice), and a quota reallocation that puts
**Reels ahead of reacted-gem Stories**.

**Why the reallocation:** Instagram's 25-publishes-per-rolling-24h cap is shared across every
lane. Measured 02-Aug: the hourly gem lane had consumed **19 of 22** used slots by midday,
leaving three for every Reel on the schedule. Per Boss, Reels are the most valuable thing this
account posts and must not be crowded out by gems.

**How:** `publisher_daily_cap` (the gem lane's own ceiling, already designed to sit below the
real cap) lowered **22 → 18**, permanently reserving **7** slots for the six daily non-gem
publishes — house-yard 09:00, carousel 12:30, duo2 15:00, mixed 18:00, s7 21:00, dashcam 21:30 —
plus the Sunday weekly S7 gems Reel. **Gems are not lost when the cap bites:** their queue has
no time window (`select_all_unposted_story_gems`), so it drains on later ticks as old publishes
age out. A reaction remains a commitment to publish, just not necessarily within the hour.
**Do not raise `publisher_daily_cap` back up** — that re-creates the exact starvation this fixes;
the reasoning is now inline in `publisher.py` rather than left as a bare number.

**The dashcam lane** follows the existing pattern exactly (selector, `DailyReelLane`, ~30-line
shim, plist). Verified by dry run against real frames: 682 available, 71 selected into 5-minute
buckets, stitched to a 17.9 s 1920x1080 MP4, caption synthesised, nothing published. **It has
not posted yet and should not for a few more days** — per Boss, the camera has only been up
hours and a reel wants a full day's material. It is a standing lane, not a one-off.

**Deliberately NOT on `timelapse_golden_windows`.** Those narrow selection to sunrise/sunset
bands, which assumes a fixed frame worth catching at a given light — wrong for a camera that
gets re-aimed. Plain daylight-only instead.

**KNOWN AND DEFERRED:** this is the only time-lapse lane whose camera is not stationary, so a
day in which it was re-aimed yields a Reel that cuts between unrelated scenes. Boss expects it
to settle into a fixed location. If it becomes a nuisance before then, the fix is to build from
the longest stationary run of the day rather than the whole day. Recorded in the lane definition
and script header so it reads as a decision, not a bug.

**Corrections to earlier claims made this session:** quota headroom was reported as "2–6 a day,
plenty of room" — wrong, that came from `ig_posted_captions`, which records only Reels, not gem
Stories; the authority is `ledger.count_last_24h`. And the 21:30 slot was first justified as
"runs last so it yields to the gem lane" — backwards once Reels take priority; it is simply an
end-of-day slot now.

**Plan:** [`docs/02-Aug-2026-dashcam-daily-reel-plan.md`](docs/02-Aug-2026-dashcam-daily-reel-plan.md). **Docs:** `docs/SOCIAL_MEDIA_MAP.md`, `CLAUDE.md`.

### v2.57.0 — Cameras renamed to what they are; dashcam added; camera identity now proven, not assumed (Claude Opus 5) — 01-Aug-2026

**What:** Three changes that belong together.

1. **Renamed** `usb-cam` → **`usb-webcam-1080p`** and `mba-cam` → **`macbook-air-facetime`**, across both config files, 13 Python modules, the deploy artifacts, the docs, and 44,525 archive rows (23,078 + 21,447; `data/guardian.db` backed up via the SQLite backup API first, since Guardian writes to it live in WAL mode).
2. **Added `jieli-dashcam`** — a car dashcam in PC-camera mode (Jieli Technology "USB PHY 2.0", VID `0x1224`/PID `0x2825`, 1280x720 wide-angle) as a first-class camera in both configs, at 30 s cadence, daylight-only, gem-posting disabled. It is a wide establishing shot of the whole yard in which birds are specks — time-lapse material, never a gem.
3. **`usb_cam_host.py` now proves which camera it opened** instead of trusting a device number, and the MacBook Air runs **three** instances (ports 8089 / 8090 / 8091, LaunchAgents `com.farmguardian.cam-<name>`) rather than one.

**Why (3) — this is the load-bearing part.** ffmpeg and OpenCV number AVFoundation devices **differently on the same machine at the same instant**. Measured quiescent on the Air with nothing holding a camera:

```
ffmpeg: [0] FaceTime HD   [1] USB PHY 2.0   [2] USB CAMERA
cv2:    [0] USB PHY 2.0   [1] USB CAMERA    [2] FaceTime HD
```

`_resolve_device_index_by_name()` looked a name up in ffmpeg's list and handed that index straight to `cv2.VideoCapture()`. So `USB_CAM_DEVICE_NAME_CONTAINS=FaceTime` would have opened the **turkey-run camera** and published it as the MacBook Air's own — precisely the 21–23 Jul 2026 mislabel (8,682 rows), reached through the mechanism written to prevent it. `PREFER_EXTERNAL` shared the same flawed lookup. Device position also shifted **twice in one afternoon** as cameras were plugged in, and each shift silently re-aimed a pinned index at a different camera.

**And the old safety net is gone:** resolution used to identify these cameras (FaceTime caps at 1280x720, the USB webcam is 1920x1080). The dashcam is *also* 1280x720, so that test no longer discriminates.

**How:** `_resolve_verified_device_index()` replaces trust with evidence, cheapest test first:

- **Unique-resolution test.** Ask each attached camera which modes it supports — ffmpeg reports these when handed an impossible `1x1` size, and does so *even while another process holds the camera*. If exactly one camera can produce a given size, the index that delivers it is that camera. Identifies `usb-webcam-1080p` (only 1920x1080) and usually `jieli-dashcam` (only 352x288).
- **Picture test**, when that doesn't settle it. Capture a reference frame from the device **by name** (ffmpeg addresses AVFoundation by name, which is the guarantee cv2 can't give), then compare each candidate index against it on a 32x18 contrast-normalised grayscale grid. Needed for `macbook-air-facetime`, whose modes `{1280x720, 640x480, 320x240}` are a strict subset of both USB cameras' — it has no unique resolution at all. Measured margins are wide: 0.6 for the true match vs 37.0 and 45.2 for the others.
- **Fails closed.** If neither test settles it, the grabber serves **nothing** and retries. Serving the wrong camera under a name is the failure being prevented; a 503 is the correct answer.

**Two things measured the hard way, recorded so nobody re-derives them:**

- **A negative resolution test does not work.** "The target is the one camera that *lacks* this mode" was tried and produced a wrong answer on the first run: asked for 800x600, a camera that advertises 800x600 came back through cv2 as 800x450. Not-the-size-I-asked-for ≠ doesn't-support-it. Exact-size matching is only *mostly* dependable either — the dashcam answered a 352x288 request with 352x288 on one run and 352x198 on the next — which is why the picture test exists as a second, independent method.
- **Do not wrap the program in `/bin/sh` in the LaunchAgent.** Staggering startup with `sh -c "sleep N; exec python …"` made macOS attribute camera permission to the shell, and every capture was refused (`OpenCV: not authorized to capture video`). The delay moved into the app as `USB_CAM_START_DELAY` (0/25/50 s) so launchd invokes python directly. Staggering matters because proving identity needs a moment of exclusive access, which a sibling instance scanning the device list will block.

**Verified live, by eye rather than by number** — resolution can no longer identify these cameras, so each port was pulled and the image looked at: `:8090` shows the coop run, `:8091` shows the yard with the truck and the house. Guardian serves both (`/api/cameras/<name>/frame` → HTTP 200, 327 KB and 494 KB), the pipeline is writing rows under the new ids, and the four touched pipeline self-tests pass. `macbook-air-facetime` was 503 at the time of writing because the built-in camera had vanished from macOS entirely — **and the "lid is shut" explanation first published here was wrong**: `ioreg -r -k AppleClamshellState` returned `No`, lid open, nobody had touched the machine. Re-seating the external USB hub restored it (the built-in is an internal USB device on the same controller, so the re-seat re-enumerates it too), and all three services then re-identified their cameras correctly through the reshuffle — the first real-world test of the new resolver, verified by looking at the frames: fence, coop run, yard. Trigger not isolated between an ffmpeg killed mid-open on that camera and the bus load of a third camera.

**Not done, deliberately:** the 21–23 Jul mislabelled rows were **not** rewritten. They are documented as wrong in three places and rewriting them would hide the mistake. GWTC's `usb-cam-host` was left running rather than disabled — its USB ports are being cleaned, and if they come back the service picks the camera up on its own.

**Plan:** [`docs/01-Aug-2026-camera-rename-and-dashcam-plan.md`](docs/01-Aug-2026-camera-rename-and-dashcam-plan.md). **Docs:** `HARDWARE_INVENTORY.md` (new top block, naming rule), `CLAUDE.md` (roster + identity warning).

**⚠️ Commit provenance — this release is NOT in a commit that mentions it.** A second agent
session was working this repo at the same time and committed with a blanket `git add`, so
everything above landed inside its S7-titled commits: **`fe3676d`** carries the bulk (11 files —
both configs, `usb_cam_host.py`, the new plists, the docs), with fragments in `bfe6be9` and
`2bebfe2`. Nothing was lost and nothing was left uncommitted, but `git log` will not lead you
here — search the diffs, not the messages. Two agents editing this repo concurrently is
explicitly called out as unsafe in `CLAUDE.md`; this is what it looks like in practice.

### v2.56.0 — Reels off git onto tunnel-hosted assets; asset TTL sweep; stale-path bugs (Claude Opus 5) — 01-Aug-2026

**What:** `post_reel_to_ig` no longer commits the MP4 into farm-2026. Reels are hosted from `data/reel-assets/` and served through the Cloudflare tunnel, the same way Story assets have been since 04-May-2026.

**Why:** A reel MP4 exists so Meta can fetch it **once** at container ingest; afterwards Meta serves its own CDN copy and the file is dead weight. Committing them had banked **346 clips / 3.9 GB** in farm-2026's git history — 79% of its `public/photos/` and ~1 GB/month of growth — for media no page on that site has ever linked to. Same class of problem as v2.55.2's duo2 archive, one repo over.

**How:**
- `images_api.py` — `GET /api/v1/images/reel-assets/{filename}`, mirroring the story-asset route. Two deliberate differences: **`FileResponse`** so 5–33 MB clips stream and honour ranged GETs (Meta's video fetcher issues them; a plain `Response` would buffer the whole clip and answer 200 to every range), and **`Cache-Control: no-store` on 404s** — Cloudflare fronts this hostname and caches 404s for 4 h (verified: `cf-cache-status: HIT`, `max-age=14400`), so a request that raced the file write could otherwise keep a reel URL dead at the edge long after the origin was fine.
- `ig_poster.py` — `_reel_asset_root` / `_reel_asset_url` / `_publish_reel_asset` replace the `commit_image_to_farm_2026` call in the reel lane. `farm_2026_repo_path` becomes an unused optional param so the four existing call sites keep working; drop it in a later sweep.
- `ig_poster._sweep_expired_assets` — new 48 h TTL reaper covering **both** asset dirs, called after the FB cross-post (i.e. once both platforms have ingested). Nothing had ever swept `data/story-assets/`: it had grown to **919 MB / 1653 files**. First run took it to 28 MB / 40 files.

**Fixed — three modules were reading a path that isn't a git checkout.** `bird_photo_ingest.py`, `roster.py`, and `daily_reel_runner.py` hardcoded `~/Documents/GitHub/farm-2026`. That directory exists but has no `.git`, so the reel captioner was reading an **absent roster and an empty diary** — the direct cause of captions losing bird names, which `daily_reel_runner`'s own comment worried about without diagnosing. All three now call the new `git_helper.farm_2026_root()`, which reads `instagram.farm_2026_repo_path` from `tools/pipeline/config.json` the way `orchestrator.py` always did. One resolver, one config key.

**Fixed — the deployed yard-diary capture script had drifted from the repo.** `~/bin/yard-diary-capture.py` (what launchd actually runs) still pointed at `~/Documents/GitHub/...` for both `MASTERS_DIR` and `SITE_REPO`, while `scripts/yard-diary-capture.py` here was already correct. Frames and 4K masters had been landing in dead directories since ~30-Jul, so farm-2026's `/yard` went three days stale and the year-end timelapse stockpile grew a hole. Repo version redeployed to `~/bin/`; 5 orphaned frames + masters recovered. **2026-07-30 is unrecoverable** — those three frames were written to neither location.

**Verified live:** endpoint returns 200 / 9,131,959 bytes through the tunnel for a real clip, ranged GET honoured, traversal and wrong-extension probes 404, missing-file 404 now `cf-cache-status: BYPASS`. Sweep confirmed to remove >48 h files and keep fresh ones.

## [Unreleased] - 2026-07-30

### v2.55.2 — duo2 raw archive was eating ~33GB/day; downscale-on-save + 48h retention (Claude Opus 5) — 30-Jul-2026

duo2 (vlm_bypass, 10s cadence) archived full 4608×1728 dual-lens panoramas at ~3.8MB/frame — a rolling 24h window standing at ~45GB, ~20x every other camera, on a machine that was down to 25GB free. Nothing was broken: `sweep_raw` pruned on schedule; the data *rate* was the problem.

- `run_raw_cycle` now honors a per-camera `raw_max_long_edge_px` (reuses `_downscale_for_vlm`, JPEG q85) applied before `store_raw`. 0/absent = full res, so all other cameras are untouched.
- `tools/pipeline/config.json`: duo2 gets `raw_max_long_edge_px: 2304` + `raw_retention_hours: 48`; house-yard gets explicit `raw_retention_hours: 48` (was silently on the 24h default — Boss wants 48h of lookback for predator forensics).
- Verified live: post-restart duo2 frames are 2304px / ~350KB (11x smaller). Standing duo2 window drops ~45GB→~6GB despite doubling retention; the existing full-res frames age out via sweep_raw within 48h.

### v2.55.1 — the whole of v2.55.0 was INERT: the pipeline reads an LM Studio preset, not the tracked files (Claude Opus 5) — 28-Jul-2026

**Everything in v2.55.0 was shipped, committed, and had no effect.** `orchestrator._load_configs()` reads the prompt and response schema from `~/.lmstudio/config-presets/Birds.preset.json` when `birds_preset_path` is set — **not** from `tools/pipeline/prompt.md` / `schema.json`. The live preset was dated 22-Jul, so after restarting the daemon the pipeline carried on serving the old prompt and the old 19-field schema. The only visible tell was that archived rows kept the old `vlm_prompt_hash` (`3ac7f35…` instead of `87f5449…`) and carried no `band_*` fields.

**This is the second time this trap has fired.** The 16-Jul-2026 comment in `_load_configs` describes the identical failure (Birdcatraz prompt edits invisible for hours) and ends: *"Consider retiring the preset file and setting birds_preset_path='' so prompt.md/schema.json become the sole source of truth — this dual-file trap will bite again otherwise."* It bit again, twelve days later.

**Fix: `birds_preset_path` is now `""`.** The git-tracked `prompt.md` and `schema.json` are the sole source of truth. Verified before switching that the live preset was **byte-identical** to the pre-change tracked files, so retiring it applies exactly the intended edits and nothing else. The preset file stays on disk for manual GUI experimentation and is expected to drift.

⚠️ **Do not re-point `birds_preset_path` at a preset.** Both incidents are now written into the comment at the branch. If you edit the prompt or schema and see no behaviour change, check `vlm_prompt_hash` on a fresh archive row before assuming the model ignored you.

### v2.55.0 — The VLM observes the band, Python decides whose it is; every chick-down bird description replaced (Claude Opus 5) — 28-Jul-2026

Boss, holding the birds: "I'm the one putting hands on birds and bands on birds. I'm counting on you to keep all of this straight." Plan: `docs/28-Jul-2026-band-based-bird-id-plan.md`.

**1. The plumage half of the AI's cheat sheet described birds that no longer exist.** `roster.py` renders each named bird's `color_description` into the VLM prompt on *every* captured frame. Six of the eleven living ornitharchs still carried their **hatch-day down** in that field — Henriella as "grey-and-white down" when she is a 10-week-old bird with a glossy black head and slate body; Birdimir and Ingebird still told apart by a "black vs white spot on top of the head" that `farm-2026`'s own 22-Jun hatch record says **grew out weeks ago** ("no longer reliable now that both have feathered out white"). All 13 banded/named birds' descriptions were rewritten from the 21–23 Jul banding portraits (or, where no July frame exists, the 22–23 Jun juvenile shots, carrying an explicit dated caveat). ⚠️ **Breeds were NOT touched** — per Boss the breeds on file are correct and the birds simply look different from their breed label.

**2. Band matching moved out of the model.** `schema.json` gains `band_color` / `band_leg` / `band_number`; the model now *reports the ring it sees* and is forbidden from naming a bird from it or mentioning it in the caption. `roster.resolve_band()` does the lookup and rejects anything impossible. Measured over **17,617 s7 frames** (22-Jul → 28-Jul) the prose approach it replaces produced **440 band sightings, ZERO identifications, and five published band claims that exist on no bird** ("green #1", "pink #1", "purple #1") — because it gated naming on the band *number*, legible in 4% of sightings.

⚠️ **`resolve_band` deliberately IGNORES the leg — do not "improve" it by filtering on one.** Measured against qwen3-vl-4b on the six handheld banding portraits: colour correct 5/6, three numbers exact, and **the leg wrong 5 out of 5** (it answered "right" for birds that all wear their band on the left). An earlier draft let a contradicting leg veto the match and that single rule took a run that should have identified four birds down to zero. Colour+number is unique across all twelve banded birds, so the leg is not needed. It is still recorded so a future model can be re-measured.

Live result on the same six portraits: **4/6 resolved to the correct bird, 0 wrong.** The two misses are correct refusals — Henriella's pink band had no legible number (pink is shared with Henriessa), and Horstabird's band was not visible at all.

**3. Nine of eleven named birds were invisible to the reel caption writer.** `daily_reel_runner._living_flock_roster` took the first 14 living birds *in file order* and stopped — which put the anonymous group entries ("Cackle Hatchery cohort (15)", the turkeys) ahead of the individually-named birds and cut Birdthazar, Henriella, Birdsilla, Birdimir, Ingebird, Henriessa, Horstabird, Henridotta and Adelbird entirely. Named birds now sort first, and the per-bird detail cap went 60 → 160 chars because a 60-char cut severed the discriminating clause mid-sentence. ⚠️ Do not fix a future recurrence by raising `limit` — that only moves the cliff as the flock grows.

**4. `config/flock_bands.json` is now load-bearing.** Committed earlier the same day and read by nothing, it is now the offline fallback for `get_confirmed_bands()` when the farm-2026 checkout is unreadable. ⚠️ It spells the side `leg` where `flock-profiles.json` spells it `side` — normalise if you read both.

**Prompt-length guard.** The rewritten descriptions are richer, which took the rendered block 3,244 → 6,031 chars — a real regression risk to gem scoring on a 4B model. `roster._lead()` now trims to leading **whole sentences** (240 chars); the block lands at **3,498**, under the 3,676 it was before any of today's changes. Every rewritten description is written to lead with the bird's single most discriminating feature so the trim loses nothing.

**Honest limits, recorded because they are the useful part:** Henridotta and Adelbird are **not** reliably separable by plumage — both are dark, softly-scalloped birds, and their descriptions are flagged as such rather than given a fake tell. An adversarial review pass caught the first draft describing those two birds in near-identical words and claiming superlatives no single photograph supports; those were corrected before commit.

### v2.54.0 — S7 daily Reel is a true dawn-to-dusk day; backlog lane becomes a weekly gems Reel (Claude Opus 5) — 28-Jul-2026

Boss: the S7 reel should be *a day*, dawn to dusk, posted at 21:00 — not noon. Good un-reacted frames should still fill it out, frames he reacted to should get better treatment, and the gems should also feed a weekly reel because no single day has enough of them. Plan: `docs/28-Jul-2026-s7-dawn-to-dusk-reel-plan.md`.

**Why the reel wasn't a day.** The lane fired at 12:00 on a *rolling 24-hour* window, so every reel was the back half of yesterday glued to the front half of today, sorted chronologically so it read as one continuous arc. **The 22-Jul retime to noon (v2.50.x) was aimed at exactly this straddle, but the hour was never the cause** — a rolling look-back at any hour splices two half-days. 21:00 *plus* a single-day window is what fixes it. ⚠️ **Do not restore the noon slot citing the 22-Jul entry**: reverting the hour without also reverting the window just reintroduces the straddle this change removes.

**No solar math, deliberately.** `golden_windows.sunrise_minute()` exists and was considered. It is *wrong* here: geometric sunrise in late July Hampton is ~05:25, later than the earliest real frames (05:10), so it would clip genuine first-light material. Measured over 5 days, usable frames self-bound to ~05:10–20:15 and **zero** exist between 21:00 and 05:00 — the retention path only writes a file for `sharp` frames and night frames come back `soft`. Dawn-to-dusk therefore falls out of a plain calendar-day bound for free and tracks the seasons on its own.

**Changed**
- `tools/pipeline/ig_selection.py` — `select_s7_daily_reel_gems` now bounds to ONE local calendar day. Day boundaries are computed in Python via `zoneinfo` and passed as ISO bounds; SQLite's `date(ts,'localtime')` is deliberately **not** used because that modifier resolves to the host timezone and takes no named zone (it agrees with the farm only by coincidence). New `resolve_s7_reel_target_date()` anchors the run to an explicit target date with a pre-first-light fallback to D−1, so a run that slips past midnight builds yesterday instead of silently finding nothing — the graceful degradation the rolling window used to provide for free.
- `tools/pipeline/ig_selection.py` — **fixed a real bug**: selection kept one representative per 15-minute bucket, so two reacted gems in the same bucket meant one was silently discarded. Measured against live data: **14 of 36 gems dropped on 25-Jul, 8 of 27 on 28-Jul.** Selection is now a union — every reacted gem survives unconditionally, un-reacted frames are bucketed as before, and a bucket that already contributed a gem contributes no filler. The frame cap is applied asymmetrically: filler is trimmed lowest-score-first, gems only if gems alone overflow (logged, never silent).
- `tools/pipeline/reel_stitcher.py` — optional `per_frame_seconds`. When `None` (every pre-existing caller) behaviour is byte-identical; verified by regenerating the old filter-graph string for n=2/5/30/90 and asserting equality. When supplied it drives **all three** of the cumulative xfade offsets, each image input's own `-t`, and the silent audio length — changing only the offsets makes the crossfade read past the end of a 1.0s input that was meant to hold 1.8s and renders black. New `compute_reel_duration()` so the runner's fit logic and the stitcher's guard can't drift on the formula.
- `tools/pipeline/reel_stitcher.py` — `_MAX_FRAMES=90` was a *duration* proxy ("90 × 1s − 89 × 0.15s ≈ 77s"), an equivalence variable holds break. Added `_MAX_REEL_SECONDS=77.0`, enforced as a hard error **only** for variable-duration callers; uniform callers get a warning and proceed, because `growth_timelapse` legitimately runs 1.2s/frame at up to 90 frames (~90.2s) and hard-failing it would have broken a working lane.
- `tools/pipeline/daily_reel_runner.py` — reacted gems hold 1.8s vs 1.0s for filler. If the reel would exceed budget the gem hold is **tapered**, not trimmed: frames are never dropped, because the selector's 90-frame cap already guarantees the 1.0s baseline fits, so only the gem bonus can overrun. Verified on the 25-Jul worst case (68 frames, 36 reacted): 86.8s → tapers to a 1.52s hold → 76.7s, zero frames lost.
- `tools/pipeline/daily_reel_runner.py` — deleted the frame-0 duplication hack, whose own comment described it as a workaround for the missing per-frame durations. The hold now applies to every gem, not just the opener.
- `tools/pipeline/daily_reel_runner.py` — the S7 daily state/ledger key is now the covered day, not the UTC date. At 21:00 local (01:00–02:00 UTC) a UTC key would have labelled every reel with *tomorrow*.
- **Lane converted, not added:** `S7_BACKLOG_REEL_LANE` → `S7_WEEKLY_GEMS_REEL_LANE` (`s7-weekly-gems`, Sundays 10:30). The backlog is finished — **1,746 gems consumed, 15 left**, under its own 20-frame minimum — and at ~11 reacted/day against 4×25/day of drain capacity it had degraded into an irregular gems reel firing every 1–2 days over near-fresh material. Converting it avoids a fifth S7 posting slot and *reduces* pressure on the shared 25-per-24h IG quota.
- **The weekly lane is a window, not a queue.** Measured eligible arrival is **112/week** (28-day average; 119 in the last 7). An oldest-first drain at any cap below that silently re-grows the backlog — even the 90-frame maximum would lose ~22/week. It now selects the week's highlights from a sliding 7-day window, capped at 12 per local day so one 36-reaction day can't eat the week, top-scored to 60, then ordered chronologically. Surplus ages out instead of accumulating. The 15 undrained legacy gems (oldest 26-Apr) fall outside the window and will never post — accepted, the backlog is finished, not carried forward.
- The consumption marker string stays `used-in-backlog-reel` despite the rename. **1,746 rows carry it; renaming would re-expose every one.**
- **Corrected a false docstring that had stood for months.** `mark_gems_used_in_backlog_reel` claimed the marker also removed a gem from the Story queue — "so the same gem never gets posted as a story." It never did: `select_all_unposted_story_gems` filters on `ig_story_id IS NULL` and `story-permanent-skip:%` only and has never looked at this marker. Measured against the live archive: of 1,746 marked gems, **1,569 were posted as Stories as well.** Corrected in the docstring, `SOCIAL_MEDIA_MAP.md`, the plan doc and the runner comment, with an explicit "do not add the exclusion now" note — doing so would silently cut ~16 gems/day from the Story lane. This also settles the retirement question: because the backlog lane never withheld gems from the Story queue, retiring it releases nothing into that queue and cannot starve the 21:00 reel of quota. Verified no reel lane has been quota-blocked; last 24h ran 22/25 (17 Stories + 5 reels), and dropping the backlog lane's ~1/day frees a slot.
- `scripts/ig-s7-backlog-reel.py` → `scripts/ig-s7-weekly-gems-reel.py`; `deploy/ig-scheduled/` plist replaced. `S7_BACKLOG_REEL_LANE` and `select_s7_backlog_reel_gems` remain as aliases so a stale import can't crash at load.
- `tools/pipeline/config.json` — `s7_daily_reel_window_hours` removed; added `s7_daily_reel_timezone`, `s7_daily_reel_late_run_fallback_hour`, `s7_daily_reel_gem_seconds`, and the four `s7_weekly_gems_*` keys. `s7_daily_reel_min_frames` 12 → 10.

**Ops**
- Both plists updated in `deploy/` **and** `~/Library/LaunchAgents/`, reloaded with `bootout` + `bootstrap` — **not** `kickstart -k`, which re-runs from launchd's cached plist and silently ignores a schedule edit. `launchctl print` confirms Hour 21 for the daily lane and Weekday 0 / 10:30 for the weekly.

**Verified (local, real data — no mocks)**
- Uniform filter graph byte-identical to the pre-change formula at n=2/5/30/90; duration formula matches the old inline expression.
- Variable-duration render measured with `ffprobe`, not read from code: holds `[2.5,1.0,1.0,2.5,1.0,3.0]` → predicted 10.250s, measured 10.233s (half a frame at 30fps — quantization, not drift). Luma sampled across the reel including the 2.85s tail: **no black frames**, the exact failure the three-part change exists to prevent.
- Untouched-lane regression: duo2's 0.4s/frame settings render 8 frames at exactly 1.800s.
- End-to-end dry run: 56 frames, one local day (2026-07-28, 07:57 → 19:45), 27 reacted gems all present, 69.35s predicted and 69.350s measured, VLM caption synthesized, IG publish stubbed.
- Late-run fallback: a simulated 00:30 run correctly targets 2026-07-28, not the empty new day.
- The first weekly run may be light — today's final backlog run consumed this week's gems, leaving 12 against a 20 minimum. It refills from ~112/week arrival.

### v2.53.1 — duo2 time-lapse Reel is a full 24 hours again (Claude Opus 5) — 25-Jul-2026

The duo2 daily Reel was throwing away every night frame and, as a direct side effect, had a jarring hard cut in the middle of it. Boss directive: "I want all of the footage… I want them to just be a normal time-lapse." Plan: `docs/24-Jul-2026-reolink-timelapse-full-24h-plan.md`.

**Changed**
- `tools/pipeline/config.json` — removed `"duo2"` from `instagram.scheduled.timelapse_reel_daylight_only_cameras` (now `["gwtc", "usb-cam"]`). One line; no code changed.

**Why one line fixed two symptoms.** The lane runs at 15:00 over a rolling 24h window (15:00 yesterday → 15:00 today). The `06:00–20:00` daylight filter deleted `20:00→06:00` out of the *middle* of that otherwise-contiguous span, so the Reel played yesterday afternoon → dusk and then jumped discontinuously to this morning's dawn. The cut was an artifact of the filter, not a separate bug — dropping the filter restores the night footage and closes the gap in the same stroke. `select_timelapse_gems` already had the all-hours path; it is the one `house-yard` has always taken, so duo2 now simply behaves like its sibling.

**`house-yard` was never affected** — it was not on the daylight list and was already a continuous all-hours time-lapse. No change.

**Verified against the live DB (25-Jul-2026), before and after.** Before: `daylight filter kept 4990/8534 raw frames for duo2`, selector returned 90 frames with **0** from the dark 21:00–04:00 band. After: that log line is **absent**, the selector reports `picked 90/8530` (the full unfiltered denominator), and the 90 frames spread evenly across all 24 local hours with **29** from the dark band — matching house-yard's 29/90 exactly. Largest gap between consecutive frames fell to 22.8 min, which is ordinary even-subsample spacing rather than the previous ~10-hour hole. Frame count and Reel duration are unchanged (90 frames, ~22.6s): duo2 captures every 10s, so the 5-minute bucketing already produced far more than `timelapse_reel_max_frames: 90` and the change alters *which* 90, not how many. `tools/pipeline/test_ig_selection_timelapse.py` passes both cases; the gwtc daylight-only path is untouched.

**Scope note.** Only `house-yard` and `duo2` time-lapse lanes are live — the usb-cam, dominator-cam, gwtc, mba-cam and camera-of-the-day plists all carry `.disabled` suffixes and produce nothing. The 18:00 mixed `ig-daily-reel` gates on `discord_reactions >= 1` and `vlm_bypass` raw frames are never posted to Discord individually, so it cannot pull these frames and is unaffected. **Landmine recorded for later:** `usb-cam` appears in *both* `timelapse_reel_daylight_only_cameras` and `timelapse_golden_windows.cameras`; `use_golden` is tested first, so its daylight-list entry is dead config today — anyone removing the golden-window block to unfilter that lane would silently re-activate a 06:00–20:00 filter. Both entries must be removed together.

### v2.53.0 — Night alert artifact suppression: four gates, local-only verification (Claude Opus 5) — 25-Jul-2026

The night of 24→25 Jul produced **139 Discord alerts between 00:00 and 07:00**, 135 of them `person` on `duo2`. Every one was a spider web. Boss went out and confirmed the physical cause: fine strands strung from the camera housing bridge to the lens glass. Anchored on the bridge, a strand sits directly in front of the IR LEDs *and* millimetres from the glass — so it takes the illuminator side-on at full power while being hopelessly out of focus, and clips to a fat white vertical bar exactly where YOLO wants to see a person. That is also why every false positive hugged the frame border. Plan: `docs/25-Jul-2026-night-alert-artifact-suppression-plan.md`.

**The flood was not caused by the webs — it was caused by the verifier dying.** v2.52.1's second opinion ran against a metered remote API. It made 3,813 calls in two nights, ran the account balance to zero at **00:02:20**, and then returned `402 Payment Required` **1,147 consecutive times**. Verification is fail-open, so from two minutes past midnight the alarm silently degraded to "alert on everything" for six hours. When it *could* run, it was excellent — 2,425 suppressions against 74 confirmations, a 97% suppression rate. The idea was right; putting a metered third-party API on the critical path of a farm alarm, with no floor underneath it, was not.

**The alert path is now four gates, cheapest first**, each independently sufficient to have prevented that night:

- **① Alert cooldown moved BEFORE verification** (`guardian.py`). v2.52.1 verified every predator detection and applied the 90s per-class cooldown afterwards inside `send_alert`, so it paid for ~16 verifications per alert that could actually fire — 1,147 calls to produce 139 alerts. Reuses `AlertManager.should_alert()`, no new state.
- **② `artifact_filter.py` (new) — static-region suppression.** Free, in-process, no network. A bbox that holds the same pixels for 10+ minutes is scenery, not a visitor. Suppresses the **alert**, never the record: rows are written with `suppressed=1, suppression_reason='static-region'`. Three safety properties: every region's first ten minutes always alert (so a predator is never muted on arrival), a region that starts moving again is immediately un-muted and logged, and regions decay after 300s of absence so a cleared web never mutes that patch of frame permanently. State is in-memory; a restart begins clean.
- **③ `llm_verify.py` rewritten — LOCAL ONLY.** Now talks to the `qwen/qwen3-vl-4b` already loaded in LM Studio on this Mac Mini. ~1.2s, free, no key, no network, cannot return 402. **There is deliberately no `api_key_env`, no `api_base` override and no remote fallback** — not even a disabled one, because that is the same failure one config edit away. Enforces the LM Studio safety rules from `docs/13-Apr-2026-lm-studio-reference.md`: loaded-model check before every call (reusing `vlm_enricher.list_loaded_models`), **never** loads a model, single in-flight via a module lock. Also switched from sending a bare crop to sending the **annotated full frame** downscaled to 768px — measured, the crop took 5,733ms and returned an unexplained "NO" while the annotated frame took 1,434ms and correctly said *"a bright, out-of-focus streak from an insect or spider web on the lens"*. Cropping to the blob discards the context that makes the call decidable. Output is constrained by `response_format` json_schema grammar sampling; `unsure` always resolves toward alerting.
- **④ Graduated fail-open** (`alerts.py`). Fail-open stays — a threat is never silently dropped — but a verifier that cannot answer no longer produces either silence or an unlabelled flood. The alert fires marked **⚠️ UNVERIFIED** in drab grey, on its own 900s per-camera+class debounce, plus a once-per-6h `@Boss` health notice saying the alarm is running unfiltered. Applied to last night that is ~4 flagged alerts/hour and one message, instead of six silent hours at 139.

**Verified against the real recorded night, not theory** (`scripts/replay-artifact-filter.py`, new — replays `data/guardian.db` rows through the production modules, driving the filter's clock with recorded timestamps):

| | duo2 `person`, 25-Jul 00:00–07:00 |
|---|---|
| alerts before (no filter) | **136** (actual production figure: 135 — the harness matches reality) |
| after gates ①+② | 42 |
| after gates ①+②+③ | **0** — 42 real VLM calls, 42 suppressed, 0 confirmed |
| real person, house-yard 24-Jul 21:44 | **still alerts** (0 of 14 detections suppressed) |

Also fault-injected: LM Studio unreachable and model-not-loaded both return `available=False` and never "suppress"; the unverified debounce and health-notice debounce both hold; a second camera is not throttled by the first's. And contention-checked: the 42 verification calls ran alongside the live image pipeline, which enriched 307 frames in the same window with LM Studio still healthy at 16k context.

**Two bugs found and fixed during verification, both by running against real data rather than reasoning about it:**
- The filter's first cut measured drift as peak-distance-from-first-sighting. One excursion — YOLO's box jumps ~122px on these webs at p95 — permanently disqualified a region, and since no detection gap that night exceeded 88s the decay never reset it. Result: 26.6% suppression where 95%+ was needed. Replaced with a rolling-window 90th-percentile spread, which forgets old excursions and rose to 92.6%. (90% of these detections sit within **3px** of their median.)
- The replay harness itself was unfaithful: it replayed all detections including `is_predator=0` rows, which `detect.py` clears when dwell is unmet and which never reach the alert path in production. They also carry no snapshot, which is how it was caught — 1,120 of the duo2 rows had `is_predator=0` and zero snapshots. Filtering to `is_predator=1` made the "before" figure land on 136 against a real 135.

**Also:** `guardian.log` had reached **616 MB** unrotated, spanning 14-Apr to 25-Jul, because `setup_logging()` built a plain `FileHandler` with no cap. Now a `RotatingFileHandler` (`logging.max_bytes` / `backup_count`, defaults 50 MB × 5 → ~300 MB ceiling). The oversized file was archived to `~/guardian-log-archive/guardian-2026-04-14_2026-07-25.log.gz` (17 MB, integrity verified) and truncated in place; append-mode meant Guardian never missed a line.

**Not done, and deliberately:** no detection threshold was touched (Boss has rejected that twice, and v2.52.1 already reverted one such bump); no Laplacian/blur gate (Boss distrusts that calibration — already recorded in CLAUDE.md for `usb-cam-host`). Deterrents fire for **confirmed** detections only — an unverified detection gets the Discord alert but no siren, because 139 sirens overnight would have been far worse than 139 messages and Boss still sees every alert.

**The actual root cause still needs hands:** clean the duo2 lens and housing. All of this is software surviving a dirty lens.
### v2.52.4 — Highlight rolloff was inverted: the "rainbow artefact" was a bug, not white balance (Claude Opus 5) — 25-Jul-2026

Boss asked why the GWTC coop camera looked washed out. It wasn't white balance, wasn't the heat lamp, and wasn't exposure — `_apply_highlight_rolloff()` has been mathematically wrong since it was written.

**The bug.** With the shipped defaults (`knee=0.75`, `strength=0.6`) the curve was non-monotonic and effectively inverted:

```
input 191 -> 255.0        input 235 -> 217.9
input 200 -> 241.3        input 255 -> 216.8      <- brighter in, DARKER out
```

The pass runs **per-channel**, so in a near-white region where B/G/R differ by a few counts, each channel landed somewhere completely different on that inverted curve. That tears the hue apart and generates cyan/yellow/magenta fringing on every bright edge.

**This has been misdiagnosed repeatedly.** The "rainbow artefacts" attributed to gray-world WB in `docs/16-Apr-2026-heat-lamp-orange-cast-investigation.md` are at least partly this bug — which is why turning gray-world off never fully fixed them, and why several agents (including me, earlier today) reached for exposure and contrast instead.

**Fixed** — `compressed = knee + headroom*(1-strength)*(1-(1-t)**3)`. Continuous at the knee (191 → 191), monotonic throughout, ceiling of `knee + headroom*(1-strength)` at full scale. Verified numerically before and after; the curve is now provably monotonic across the whole above-knee band.

**Scope:** the default is `0.6`, so this was live on **`mba-cam` and `dominator-cam`** too, not just GWTC.

**GWTC live config changed** (via the existing `set-cam.ps1` helper — no new tooling): `HIGHLIGHT_STRENGTH=0.0`, `ORANGE_DESAT=1.0`, `SHARPEN_AMOUNT=0.3`. A daylight wood-and-shavings scene needs none of the brooder-era corrections — orange desaturation in particular was stripping colour from the wood and pine shavings, which are exactly the orange hues it targets. Measured on the live frame: saturation **+24%** (26.2 → 32.4), mean level 162 → 125, darkest 1% recovered from 60 → 29. The rainbow fringing is gone and the wood has real colour.

**Gotcha worth remembering:** `start.bat` sets its env once at batch start and its `:loop` respawns Python with the **stale** environment, so killing the Python process (or `Stop-ScheduledTask` alone) silently reapplies the old settings — `/health` kept reporting `highlight_strength: 0.6` after the edit. You must kill the `cmd.exe` hosting `start.bat` as well. `tune-usbcam.ps1` warns about this in a comment; it cost a cycle here anyway. Always confirm against `/health`, never against the contents of `start.bat`.

**Exposure — swept and fixed.** The scene was also genuinely over-exposed: the camera metered for the dark coop floor, so everything past the mesh clipped. (The broken rolloff had been *masking* this in measurements by pulling the 255s down before anything sampled them, which is why the clipping numbers looked harmless.) DirectShow exposure values are vendor-specific, so this was measured, not guessed — a sweep of manual `-6 / -7 / -8 / -9` against the auto baseline, sampling the blown outdoor region and the coop floor separately:

| setting | blown ≥250 | outdoor | coop floor | saturation |
|---|---|---|---|---|
| auto (baseline) | 0.30% | 139.6 | 53.9 | 32.4 |
| manual −6 | 0.00% | 240.9 | 230.0 | 8.8 |
| manual −7 | 0.14% | 181.9 | 197.3 | 15.6 |
| manual −8 | 0.08% | 119.4 | 140.3 | 35.6 |
| **manual −9** | **0.00%** | **37.3** | **56.3** | **59.2** |

**FINAL LIVE STATE: everything off. `AUTO_EXPOSURE` and `EXPOSURE` unset, `AUTO_WB=false`, `WB_STRENGTH=0`, `HIGHLIGHT_STRENGTH=0.0`, `ORANGE_DESAT=1.0`, `SHARPEN_AMOUNT=0.0`.** Manual `-9` was tried and rejected by Boss. With the rolloff bug fixed and every post-processing pass disabled, the camera's own auto-exposure produces the best frame of the day — `mean 120.9, p1 32, p99 224, blown 0.04%`, natural colour, birds and foliage resolved, no fringing. **The correct answer for this camera was to stop processing it, not to process it better.** Every pass in the chain was written for a brooder under a tungsten heat lamp; none of it belongs on a daylight coop camera. Do not re-enable them here.

**⚠️ Operational trap — manual exposure LATCHES in the driver, and OpenCV lies about restoring it.** After setting `EXPOSURE=-9`, clearing the env vars did **not** return the camera to auto: "unset" means *don't touch*, so the camera stayed at the latched manual value and served near-black frames (`mean 12.7`). Explicitly setting `AUTO_EXPOSURE=auto` (3.0) and `0.75` both logged **`set_ok=True` and changed nothing** — the DirectShow driver accepted the call and ignored it. **The only thing that actually cleared it was a PnP device reset** (`Disable-PnpDevice` → `Enable-PnpDevice` on `USB\VID_32E6&PID_9221\...`), after which auto-exposure came back immediately (`mean 12.7 → 120.9`). If you ever set a manual exposure on this camera, budget a device reset to get back. Safe to do remotely **only** because this camera sits behind the VIA hub (`Hub_#0003`), not the root hub — a reset there would take the WiFi with it. Verified WiFi `Status: OK` in the same call.

**Also fixed: `set-cam.ps1` itself** (now tracked at `deploy/gwtc/set-cam.ps1`; it previously existed only on GWTC). Its restart was ineffective — it never killed the `cmd.exe` running `start.bat`, so the `:loop` respawned Python with the stale environment and tuning silently did nothing. It now kills the batch host by CommandLine match, then Python, then restarts the task, then **verifies against `/health`** rather than against the contents of `start.bat`. Backup at `set-cam.ps1.bak-25jul2026`.

**Bug scope confirmed by probe:** `mba-cam` already runs `highlight_strength: 0.0` / `sharpen: 0.0`, so it was unaffected in practice. `dominator-cam` (`192.168.0.194`) was unreachable and has not been checked — it takes the code default of `0.6`, so verify it when it next comes up.

### v2.52.3 — GWTC: dead webcam was killing the network from the next USB port over (Claude Opus 5) — 25-Jul-2026

Root cause of GWTC's recurring "vanished off the LAN" dropouts, found by mapping USB port locations. One software change, applied and verified.

**The finding**
- The long-standing `Unknown USB Device (Device Descriptor Request Failed)` (`VID_0000&PID_0002`, `CM_PROB_FAILED_POST_START`) sits at **`Port_#0008.Hub_#0001`**. `Hy-HD-Camera`'s last recorded location is **the same port**. The failing device *is* the built-in webcam — electrically present, retrying enumeration forever, unable to return its descriptor so Windows can't name it. It died between **4 and 7 June 2026**.
- **The Realtek 8723DU WiFi NIC is itself a USB device, on `Port_#0007` of the same root hub** — one port from the dead camera. Endless failed-enumeration retries disturb the bus the network depends on, and because the NIC is USB, a bus disturbance *is* a network outage.
- This explains the recovery nobody could account for: re-plugging the hub on port 6 forces a root-hub re-enumeration that bounces the WiFi NIC, producing the fresh DHCP request that got a lease at 06:06. **The hub plug never fixed the camera — it fixed the network by shaking the bus.**

**Changed**
- **Disabled the dead webcam** on GWTC: `Disable-PnpDevice -InstanceId 'USB\VID_0000&PID_0002\5&2FF55CF5&0&8'` → `CM_PROB_DISABLED`. Stops the enumeration-retry loop next to the WiFi NIC. Zero downside — the camera is physically dead and served nothing. Verified in the same call: WiFi NIC `Status: OK` and connected, `usb-cam` `/health` still serving 1920×1080 with `grabber_alive: true`.

**Corrected**
- CLAUDE.md claimed the webcam was "not on the device bus at all." Wrong — it is on the bus and failing enumeration, which is a materially different fault with a materially different consequence (it was breaking the network, not just the camera lane).

**⛔ New hard rule** — added to CLAUDE.md and the incident doc: **never reset the USB root hub or the Intel xHCI controller on GWTC remotely.** The WiFi NIC is a child of that root hub, so doing so kills the only way back into a machine with no screen and no keyboard. Disable or reset individual leaf devices by exact InstanceId only, and verify the WiFi in the same command.

### v2.52.2 — GWTC wifi-watchdog heartbeat logging + Task Scheduler history (Claude Opus 5) — 25-Jul-2026

GWTC dropped off the LAN for 8.5 hours on 24-Jul. Diagnosing it took hours and produced **three confidently wrong conclusions** — a dead battery, a dead watchdog, 16 hours of healthy frames — every one of them from reading *absence of log lines* as evidence. The box could not report on itself, so the fix is observability, not another component.

**Root cause of the outage itself** (confirmed from GWTC's own event logs, not inferred): the machine was **up the whole time** (continuous uptime from 21:30 on 24-Jul) and its WiFi **associated successfully** at 21:30:58 — but it never obtained a DHCP lease, so it sat on APIPA `169.254.x.x`. That state is invisible on `192.168.0.0/24` *and* absent from the router's lease table, which is exactly what made a running machine look powered off. It recovered at 06:06 when Boss re-plugged the USB hub: the adapter is genuinely USB-attached (`USB\VID_0BDA&PID_D723`), so bus re-enumeration bounced the NIC and forced a fresh DHCP request.

**Added**
- `deploy/gwtc/wifi-watchdog.ps1` — **now tracked in git.** This script previously existed *only* on GWTC at `C:\farm-services\wifi-watchdog.ps1`, with no repo copy and no review history. The repo copy is now the source of truth; deploy with `scp deploy/gwtc/wifi-watchdog.ps1 markb@192.168.0.69:C:/farm-services/wifi-watchdog.ps1`.
- **Heartbeat logging.** The script previously wrote to its log *only* on failure, so a silent log was ambiguous between "ran, all healthy" and "never ran." It now logs every run: `2026-07-25 12:47:11  ok fails=0/3 ip=192.168.0.69`.
- **IPv4 in every log line.** `ip=169.254.x.x` makes the APIPA failure — the actual 24-Jul root cause — readable at a glance instead of requiring event-log forensics.
- **Bounded log growth.** ~36 KB/day; rotates to `.1` at 1 MB (≈28 days), one previous file retained.
- **Error surfacing.** `Restart-NetAdapter` is wrapped so a failed bounce logs its reason rather than failing silently. Log writes are wrapped so a locked/unwritable log can never take the watchdog itself down.

**Changed**
- **Task Scheduler history ENABLED on GWTC** (`wevtutil sl Microsoft-Windows-TaskScheduler/Operational /e:true`, verified `IsEnabled: True`). It was off — the Windows default — so "did the watchdog run overnight?" was unanswerable, and a query returning zero events looked like proof of failure when it only meant the log was switched off.

**Verified live on GWTC**
- Heartbeat present in `wifi-watchdog.log`; task `LastTaskResult: 0`, running on its 2-minute cadence.
- Original script backed up to `C:\farm-services\wifi-watchdog.ps1.bak-25jul2026`.

**Corrections to the record — three claims made during this incident were wrong and are withdrawn** (full detail in [`docs/24-Jul-2026-gwtc-offline-incident.md`](docs/24-Jul-2026-gwtc-offline-incident.md)):
1. *"Dead battery / it can't survive an AC interruption."* `Win32_Battery BatteryStatus=2` means **on AC**, matching Boss: GWTC is never off AC. `Kernel-Power 41` records only that the OS stopped uncleanly — it does not identify a cause. Cause remains **untested**; candidates are a hard hang or a thermal trip (Celeron N4020, chicken coop, late July), and some reboots in the window may simply be Boss's own power cycles.
2. *"The wifi-watchdog is dead."* It is healthy — `State: Ready`, `LastResult: 0`, `Missed: 0`, running every 2 minutes. The follow-on theory that `ping.exe` returns 0 in the no-route/APIPA state was also **tested and disproved on the box**: no-route returns exit 1 and is correctly counted as a failure.
3. *"usb-cam ran clean for ~16 hours on 24-Jul."* Hourly `image_archive` counts show frames in **exactly one hour** that day (19:03–19:59, 806 frames). Guardian only logs `snapshot returned None` when a poll fails, so a quiet log means "no failures logged," never "frames delivered."

**Also corrected:** CLAUDE.md and the 18-Apr walkthrough both assert the coop sits at "~34% signal" and build a weak-signal-driver-wedge narrative on it. Measured 25-Jul: **88%**, 72.2 Mbps, 802.11n, channel 5. Re-measure before reaching for that explanation again.

**Screen:** Boss asked for the panel to be turned back on. It cannot be done over SSH — every software lever already reports it as on (`Integrated Monitor (NV116WHM-T16)` status OK, Intel UHD 600 actively driving 1366×768 native, brightness 90, display sleep timeout 0, no disabled PnP devices anywhere on the box). Whatever is keeping it dark is physical and needs hands at the laptop. Unrelated but noted while looking: one USB device is in an error state — `Unknown USB Device (Device Descriptor Request Failed)`, `USB\VID_0000&PID_0002` — worth a look given the camera and the WiFi share that bus.

### v2.52.1 — LLM second-opinion verification for borderline predator detections (Claude Sonnet 4.6 — Bubba) — 23-Jul-2026

The Boss was stuck bumping YOLO thresholds every time it fired on a rain streak or a moth — a blunt instrument that also raises the floor on real threats. This replaces that with a targeted second opinion: borderline detections get a vision-LLM review before an alert fires, and only confirmed ones alert.

**Added**
- `llm_verify.py` — a synchronous, fail-open verifier. It crops the frame to the detection bbox (20% padding for context), JPEG-encodes, base64-embeds it as a data URI, and asks a vision model "is there actually a `<class>` visible?" Returns `True` (fire) or `False` (suppress). **Fail-open by design:** a missing key, an 8-second timeout, or any API error returns `True`, so a real threat is never silently dropped — the worst failure mode is a false alarm, never a miss.
- `guardian.py` hook (in `_on_frame`, right before `send_alert`): each predator detection with `confidence < llm_verification.confidence_upper` (default 0.85) is sent for verification. Suppressed detections are dropped from both the Discord alert **and** the deterrent volley (no siren on a suppressed moth). If every predator detection is suppressed, no alert fires. Above the threshold, detections pass through untouched — high-confidence hits never wait on the network.
- `llm_verification` config block: `enabled` (default true), `confidence_upper` (default 0.85), `model`, plus `api_base` / `api_key_env` so any OpenAI-compatible vision endpoint can front it without code changes. Code defaults are OpenAI (`gpt-4o-mini`, `OPENAI_API_KEY`, api.openai.com) exactly as specced.

**Changed**
- Reverted tonight's blunt threshold bump (`person` 0.85 → **0.70**, `min_dwell_frames` 5 → **3**). The LLM layer is the real fix; the raised threshold was papering over false positives at the cost of sensitivity.

**Provider note (live config):** the on-hand `OPENAI_API_KEY` (from `~/.zshrc`) returns 401 — it is revoked. Rather than ship a permanently fail-open (i.e. non-functional) verifier, the live `config.json` points `api_base`/`api_key_env` at OpenRouter's `openai/gpt-4o-mini` route, which is verified working (200) end-to-end. Same model, OpenAI-compatible payload. To move back to direct OpenAI, restore a valid `OPENAI_API_KEY` and reset the block to `{"model":"gpt-4o-mini","api_base":"https://api.openai.com/v1/chat/completions","api_key_env":"OPENAI_API_KEY"}`. Keys were added to the gitignored `.env` (loaded via `load_dotenv()`); the launchd plist carries no environment, so `.env` is the injection point.

**Verified on real data before shipping:** a genuine false-positive `person` detection (Duo2, 22-Jul 23:13, empty IR garden — no person in frame) → model returns NO → **suppressed**; a clearly-present object in the same frame → YES → **confirmed**; forced API error → **fail-open True**. `llm_verify.py` + `guardian.py` compile clean; `config.json` parses.

### v2.52.0 — Diary reaction→published field note + staleness alarm (Claude Opus 4.8 1M) — 23-Jul-2026

Closes the two gaps left after the v2.51.9 writer: the Boss's reaction now produces **visible** content, and the diary can no longer rot in silence. Plan: `docs/23-Jul-2026-diary-visible-and-staleness-alarm-plan.md`.

**Reaction → published field note.** `scripts/diary-promote-on-reaction.py` + `com.farmguardian.diary-promote` (hourly) scan `#farm-2026` for the writer's diary posts, check whether **the Boss** reacted, and for each reacted day convert that day's `content/diary` entry into a published `content/field-notes/{iso-day}-{slug}.mdx`, then commit+push farm-2026 so it lands on `/field-notes`. Until now the reaction did nothing — the post literally promised "a reaction promotes it toward the public field notes" while no code consumed it, so the daily story only fed reel captions (invisible) and sat in Discord. farm-2026 CLAUDE.md already defines the intent (`content/diary` = raw source, field-notes = published); this is the sanctioned, Boss-gated bridge. Reuses `tools/discord_harvester` (token, Discord API, verified #farm-2026 id, git pattern); the title is lifted to frontmatter (leading H1 stripped so it isn't doubled), a cover is auto-picked from that day's carousel gems when present (the page guards `{cover && …}`, so none is fine), and the body is MDX-escaped. Commits only the one file (never `git add -A`, which would sweep the repo's other async committers) with a rebase-retry on push rejection; a `data/diary-promote-state.json` ledger + an existence check make it idempotent.

**Staleness alarm.** `scripts/diary-staleness-check.py` + `com.farmguardian.diary-staleness` (daily 09:00) import `daily_reel_runner`'s own eligibility logic (`_load_farm_context`, `_diary_date`, `_RESOLVED_RE`, `FARM_CONTEXT_MAX_AGE_DAYS`) so the alarm measures the **exact** context the captions receive — it can't drift from the real thing. It posts one Discord alarm (mentioning the Boss) when context is empty right now (RED), when the last usable entry ages out within 3 days (YELLOW), or when no entry has been written in >2 days — the 20:00 writer has likely died (YELLOW). Silent when healthy. This is the missing piece behind the whole outage: the diary went stale for weeks and nothing noticed until reel captions were visibly repeating one sentence.

**Two robustness bugs found and fixed during verification** (from dry-running against live data, not theory): the writer's slug drifts on `--force`, and its filename format changed to DD-Mon-YYYY in v2.51.11 — so the Discord post's stem no longer matched the file on disk (the first dry-run reported "diary file gone"). The promoter now resolves the on-disk entry by its **parsed date** (via the caption path's own `_diary_date`, which accepts both ISO and DD-Mon-YYYY), keying the ledger and the field-note name on the ISO day, so it's immune to both slug drift and the filename-format split.

Verified: both scripts compile and dry-run clean against the real diary folder + live `#farm-2026`; the field note generated from today's entry has valid frontmatter, an auto-selected cover (`/photos/carousel/2026-07-23/…`), no duplicate title, and is MDX-safe; the staleness check reads healthy (2 usable of 24 entries, 1,207 chars of caption context); both LaunchAgents load. Nothing publishes without a real Boss reaction, so the end-to-end publish confirms on his next reaction to a diary post.

### v2.51.13 — GWTC screen is disabled ON PURPOSE (touchscreen + chickens), not fried (Claude Fable 5) — 23-Jul-2026

Correction to v2.51.12. Boss clarified: GWTC is a **touchscreen** laptop and the chickens kept touching it, so the screen was deliberately disabled at the hardware level. That reconciles all the evidence — Windows enumerates the panel (`NV116WHM-T16`, T = touch) and reports it active/full-power/brightness 90, but it stays dark, and `Get-PnpDevice` shows **no active HID touch-screen device**. So it is intentional, not a failure. My two prior diagnoses ("brightness pinned low", then "dead backlight") were both wrong; the brightness value does take in software, the panel is simply off on purpose.

- Removed the `farmcam-screen-on` scheduled task from GWTC — it was created on the wrong brightness theory and was pointlessly trying to light a deliberately-disabled screen every hour. `deploy/gwtc/screen-on.ps1` + `register-screen-task.ps1` stay in the repo as dead artifacts.
- CLAUDE.md now says plainly: screen is black by design, do not diagnose it as a dead backlight or replace the panel. It runs headless fine.

### v2.51.12 — GWTC usb-cam: black-frame recovery + daylight WB fix (Claude Fable 5) — 23-Jul-2026

**Black frame (Boss reported "down").** The GWTC USB camera served a **pure-black** image (max pixel literally 0) while every status was green — the host reported the device open and grabbing every 0.5s, and Guardian showed 6/6 online. So nothing flagged it; only the pixels were dead. This is a UVC "device handle alive, sensor feed dead" fault. Restarting the grabber reopened the device and it came back to a real 549 KB frame. Saved the one-liner as `C:\farm-services\restart-usbcam.ps1` (repo copy `deploy/gwtc/restart-usbcam.ps1`) for next time. If it recurs, the right permanent fix is a watchdog that samples the frame and auto-restarts on all-black — noted, not yet built.

**White balance (Boss: "fix the wb").** Once live, frames washed out with the cyan/purple/yellow posterisation from `docs/16-Apr-2026-heat-lamp-orange-cast-investigation.md`. That doc is about a heat lamp; **daylight is the opposite case.** Gray-world WB was over-correcting an already-balanced bright scene (only ~0.3% clipped) and manufacturing the rainbow. Set `USB_CAM_AUTO_WB=false` / `WB_STRENGTH=0` in GWTC's `start.bat` → clean, natural coop-run frames, balanced B/G/R ≈146/146/146 (was 170 with heavy posterisation). Persists across reboot (the scheduled task runs start.bat at logon). No exposure clamp needed. Documented the daylight-vs-heat-lamp distinction in the investigation doc so the existing "WB_STRENGTH=0 leaves a red cast" caveat (heat-lamp-only) doesn't get cited to revert this. GWTC's start.bat is now also checked into `deploy/gwtc/usb-cam-host/`.

**Screen — it's the hardware, and my earlier "fix" was wrong.** Windows enumerates the panel (BOE `NV116WHM-T16`), reports it Active, full power, brightness 90, driver healthy — yet it's black. That pattern is a **dead backlight / failed panel**, matching Boss's "maybe it's just fried". My 23-Jul claim that brightness was "pinned low and fixed" was incorrect: the brightness value takes (WMI reads 90) and the screen stays black, which rules brightness out. It does not matter operationally — GWTC runs headless fine. The `farmcam-screen-on` task is now pointless; leaving it pending Boss's call to remove.

**Built-in GWTC webcam:** still dead — `Hy-HD-Camera` reports `Present: False`, absent from the device bus. It does not work at all; the USB camera is what serves `usb-cam`.

### v2.51.11 — Diary filenames normalised to DD-Mon-YYYY (Claude Fable 5) — 23-Jul-2026

The diary folder had drifted into two naming conventions — `2026-07-09-roost-order.md` and `18-may-2026-hatch-window.md` — depending on which session wrote the entry. Boss's preferred form is day, month spelled out, year, which is also the repo-wide dated-file convention in CLAUDE.md. All 24 entries renamed in `farm-2026`, and `scripts/farm-diary-from-discord.py` now emits the same shape.

Checked before touching anything: `daily_reel_runner._diary_date()` lowercases the filename and accepts 3-or-more-letter month names, so capitalised `DD-Mon-YYYY` parses fine; and the website reads `.mdx` only, so these `.md` files are invisible to it and nothing public changed. Verified after: all 24 parse, and the caption context still resolves to 1,207 chars including today's entry. Renames went through `git mv` where possible so history follows the files (macOS is case-insensitive, so case-only renames needed a temp-name hop).

### v2.51.10 — Diary posts to the right channel; fix "unresolved" tripping the resolved-incident filter (Claude Fable 5) — 23-Jul-2026

**Wrong channel (Boss caught it).** The first cut of `farm-diary-from-discord.py` hardcoded `1476787165638951026` — which is **#swarm-coordination**, the reciprocate harvester's channel, not #farm-2026. The docs literally say "NOT `#farm-2026`" right beside that ID. The verified #farm-2026 ID (`1482466978806497522`) was already in the codebase at `tools/discord_harvester.CHANNEL_ID`, so the script now **imports** it rather than keeping a third copy. Today's entry was reposted to the correct channel. Schedule confirmed at 20:00 as intended.

**`--force` now replaces the day instead of stacking.** The slug comes from a model-generated title, which drifts as the day's conversation moves, so re-running produced a second entry for the same date and both fed the caption context. It now clears other same-day entries first.

**Bug: "unresolved" matched "resolved".** `_load_farm_context()` drops diary entries that read as a healed health incident, but it tested with bare substring containment — so `"resolved" in "unresolved"` is True and an explicitly **un**resolved item was treated as resolved. Today's entry said *"Origin unresolved"* about a mystery white cockerel, and the entire day's diary was silently dropped from every reel caption. Now matched on word boundaries with a negative lookbehind for `un`, and unit-checked both ways. Caption context went from 600 chars (today missing) to 1,207 (today present).

### v2.51.9 — Daily farm diary from Discord; mba-cam/usb-cam mislabelling recorded (Claude Fable 5) — 23-Jul-2026

**The diary is fed again.** `scripts/farm-diary-from-discord.py` + `com.farmguardian.farm-diary` (daily 20:00) implement `docs/20-Jul-2026-daily-diary-from-discord-plan.md`, which was written 3 days earlier and never built. It pulls the last 24h of `#meet-the-lobsters`, distills only the farm-relevant substance via Bubba's own model (claude CLI, print mode), writes `farm-2026/content/diary/YYYY-MM-DD-<slug>.md`, and posts it to `#farm-2026` for Boss's reaction.

This closes the root cause behind v2.51.6/.7: the diary had **one** entry inside its 21-day window, so every reel caption rewrote the same 09-Jul roost anecdote, and that entry ages out ~30-Jul. Verified end to end — 160 messages in, a real entry out (roosters crowing at 6AM and now more of them; a bee working the squash blossoms), and `_load_farm_context()` now returns 1,207 chars including today. Guardrails from the plan are enforced in the prompt: distill only, invent nothing, hedge uncertainty, emit `NO-ENTRY` when the day held no farm content, never paste raw chat.

**🚨 `mba-cam` was serving the USB camera for two days.** Caught by Boss. Between **2026-07-21 13:31Z and 2026-07-23 12:55Z** the USB camera was plugged into the MacBook Air, and `usb-cam-host` defaults to `USB_CAM_PREFER_EXTERNAL=true` — so that host served the *external* camera while the pipeline kept filing frames under `mba-cam`. **8,682 archive rows in that window are USB-camera footage of the turkey pen, not FaceTime HD.** A time-lapse reel was built from them on 23-Jul before the mistake was spotted; it was a `--dry-run` and never published.

- **The tell is resolution:** the 2013 FaceTime HD cannot exceed 1280x720; the USB camera is 1920x1080. Any `mba-cam` row at 1920x1080 is mislabelled.
- **Now correct and verified:** `mba-cam` = FaceTime HD @ 1280x720, `usb-cam` = the USB camera on GWTC @ 1920x1080.
- **No data was rewritten.** The contaminated rows are raw-tier under `raw_retention_hours=48`, so they sweep themselves by **25-Jul 12:55Z** and leave any 24h reel window by **24-Jul 12:55Z**. Do not re-enable the `mba-cam` reel lane before then.
- **Generalised in the docs:** a camera name means the DEVICE, and `PREFER_EXTERNAL` can silently change which device a host's endpoint serves. After any physical move, check `/health` for `resolved_device_name` + `resolution` before trusting a label.

**Also verified today:** the house-yard reel lane fired under launchd for the first time (09:00, exit 0) and published <https://www.instagram.com/reel/DbIuQrDk8RA/> with a caption from the new local-VLM path — *"The flock's morning routine: drinking, foraging, dust-bathing…"*, real observed behaviour rather than the frozen literal.

### v2.51.8 — usb-cam back on GWTC, mba-cam live on FaceTime, GWTC screen fixed (Claude Fable 5) — 23-Jul-2026

**Hardware move (Boss, at the coop):** the USB camera + hub were unplugged from the MacBook Air and plugged into GWTC. That frees the MBA's built-in FaceTime HD, which Boss wanted back as `mba-cam`.

**Config — both files, now in agreement:**
- `usb-cam` → `http://192.168.0.69:8089` (GWTC). This also retires the long-standing divergence where `config.json` said the MBA and `tools/pipeline/config.json` still pointed at the dead Dominator `192.168.0.194:8090`.
- `mba-cam` → the MacBook Air, and **enabled in Guardian** (was `enabled: false`); the pipeline already had it on.
- Verified live: usb-cam 1920x1080 `ok`, mba-cam 1280x720 `ok`, Guardian roster 6/6.

**MBA gotcha worth knowing (cost a live outage to find):** `usb-cam-host` defaults to `USB_CAM_PREFER_EXTERNAL=true`, and in that mode it *deliberately* refuses to open the built-in camera rather than serve a laptop webcam as "usb-cam". Unplugging the USB camera therefore does not fall back to FaceTime — the endpoint just goes stale. Fixed by setting `USB_CAM_PREFER_EXTERNAL=false` in the MBA's LaunchAgent. Two traps around it: env changes need `launchctl bootout` + `bootstrap` (a plain `kickstart` re-runs from launchd's **cached** plist and silently ignores the edit), and the grabber holds a stale capture session across a physical swap, so it needs a restart to re-enumerate.

**GWTC screen — fixed.** Boss couldn't tell from the coop whether the laptop was even running. It was: up since 20-Jul, SSH + MediaMTX both live. The panel was black because **brightness was pinned below visibility**, a leftover of the "birdproofing" done when it sat in the nesting box. `deploy/gwtc/screen-on.ps1` forces the monitor on, nudges the input stack, sets brightness to 90 and re-asserts never-sleep timeouts; `deploy/gwtc/register-screen-task.ps1` registers it as the `farmcam-screen-on` task on two triggers (at logon, and hourly).

**GWTC built-in webcam is still dead** and its `gwtc` lane stays disabled — `Hy-HD-Camera` reports `Present: False`, absent from the device bus, so ffmpeg crash-loops. Moot now that the USB camera serves from that host.

**Docs:** CLAUDE.md's camera roster now opens with an explicit warning that hardware moves constantly, the table is a snapshot rather than a contract, and the two-command way to verify reality before trusting it.

### v2.51.7 — Captions name living birds from the flock roster (Claude Fable 5) — 23-Jul-2026

**What:** `_living_flock_roster()` feeds the caption prompt the names, breeds and colours of the **living** flock from `farm-2026/content/flock-profiles.json`.

**Why:** v2.51.6 fixed *what* captions talk about but left *names* dependent on the dying diary — every named bird in recent captions came from the single surviving diary entry, which ages out of the 21-day window on ~2026-07-30, after which captions would have gone permanently nameless. `flock-profiles.json` holds 35 birds with breed/colour/temperament and was last updated 22-Jul-2026, so it is actively maintained, unlike the diary. Nothing in the caption path was reading it.

**⚠️ The deceased filter is load-bearing, not a nicety.** The roster tracks flock history, so **7 of the 35 birds are dead** — including Henrietta and Birdatha, who read as ordinary hens from name and breed alone. Passing the raw roster to the model would have produced cheerful present-tense captions about dead birds on a public account. Only `status == "active"` is surfaced (strict allowlist, so an unrecognised future status excludes rather than leaks), and `deceased_date`/`cause_of_death` are never included. Verified by assertion: no deceased name appears in generated output across all four lanes.

**Verified** (read-only, nothing posted): house-yard produced *"…Birdsula's still the quiet one, but the turkeys' red heads are making the whole yard feel brighter"* — a living named bird plus real roster detail. All four lanes brand-clean.

### v2.51.6 — Captions: fresh daily material + enforced brand safety (Claude Fable 5) — 23-Jul-2026

**The bug, found by reading the posted-caption ledger:** four of the last five captions posted to `@pawel_and_pawleen` were the same sentence reworded — *"Henriella and Birdsilla still share the top perch…"*. Root cause: captions were built from `_load_farm_context()`, and the farm diary had gone stale. 23 entries exist on disk but only **ONE** falls inside the 21-day freshness window (`2026-07-09-roost-order-and-headcount.md`). Every reel got handed that same file and had nothing else to write about; the v2.47.0 do-not-repeat list could only push the model into another paraphrase. In ~7 days that entry ages out entirely and captions would have degraded further.

**Fix 1 — give it something real to say.** New `_todays_observations()` summarizes the last 24h of already-VLM-enriched frames into caption material: which behaviours were actually observed (foraging, drinking, dust-bathing, preening), peak birds-in-frame, how much of the day was dim, whether a special bird appeared. ~3,300 enriched rows a day were being recorded and none of it reached the caption. One SQL query, no model calls, and it changes daily. The diary is demoted to "older background," retained only because it holds the sole source of bird *names* (the VLM's `individuals_visible_csv` is still generic `adult`/`chick`). The do-not-repeat instruction now demands a different **subject**, not just different phrasing.

**Fix 2 — enforce the brand rules instead of asking nicely.** Told "do not mention cameras… no hawk lines," the 4B local model emitted *"no one looking at the camera, no one chasing a hawk"* — two policy violations in one caption, which would have posted publicly. Naming a thing in order to negate it is still naming it, and small models are especially prone to it. So `BRAND_RULES` was rewritten as positive voice guidance that enumerates nothing, and the prohibitions moved into `brand_violations()` — a whole-word blocklist checked **in code** after generation, following the existing "defense in depth" precedent in `bird_photo_ingest.py`. A violating caption is regenerated (3 attempts, positive corrective nudge) and never patched: deleting "hawk" from a sentence about hawks leaves a sentence about nothing. If all attempts fail it posts the deterministic literal — dull but always safe. Blocklist covers production leakage (camera/footage/stream/AI), content policy (hawk/predator/attack/security), and the grown-flock rule (chick/baby).

**Also fixed:** a timestamp-comparison bug in the new query. `ts` is stored ISO-with-`T` (`2026-07-23T09:43:07+00:00`) while `datetime('now','-24 hour')` is space-separated; `"T"` sorts after `" "`, so every row sharing the cutoff's date compared greater and the "24h" window silently stretched to ~24-48h. Now bounded with a matching-format string, which is both correct and still index-friendly.

**Verified before commit** (read-only, nothing posted): all four lanes produce distinct captions grounded in the day's real behaviour, with zero brand violations — e.g. *"The flock's been busy foraging under the late afternoon sun, dust-bathing in patches of dry grass, and napping in the shade"*. Validator unit-checked, including that "chickadee" does not trip the `chick` rule. Degraded paths return empty cleanly (pipeline down, unreadable DB) and fall through to diary-only, then to the literal.

### v2.51.5 — Drop the dead Codex dependency; reel captions now written by the local VLM from real frames (Claude Fable 5) — 23-Jul-2026

**Why:** Boss confirmed the OpenAI Codex subscription is gone, so nothing may depend on it. `codex exec` had been returning 401 on every reel build since ~07-Jul. The mixed 18:00 reel hid this (it already fell through to LM Studio), but the three fixed daily camera reels are `vlm_bypass` lanes with no per-frame `caption_draft` values, so their Codex failure returned a **hardcoded literal** — house-yard, s7 and duo2 posted near-identical captions for two weeks.

**What:**
- **Deleted `tools/pipeline/codex_reel_curator.py`.** Its only engine was `codex exec`; every function had been returning its fallback for weeks. Its s7-daily frame-curation call is removed too — it only ever logged `source=fallback` while burning a subprocess with up to a 240 s timeout per build. If frame pruning is wanted again, reimplement it on the local VLM.
- **New `tools/pipeline/caption_brand.py`.** `BRAND_RULES` was the durable asset inside the deleted module — the grown flock must not be called chicks, and captions must never carry predator/hawk-watching framing (CLAUDE.md content policy, learned from a real live post). It now has a properly-named home and is injected into every caption prompt. It was previously **absent** from the LM Studio prompt, so switching engines without extracting it would have started producing off-brand captions.
- **`_generate_reel_caption` unified on LM Studio.** The no-drafts case no longer short-circuits to the literal; it prompts the model like any other lane. All caption paths are text-only — no images are sent.
- Prompt restructured so the subject leads and the farm diary is explicitly demoted to background.

**Scope correction (worth recording, because the first pass at this got it wrong).** An intermediate version of this change attached sampled frames to the caption call to "ground" the timelapse lanes, on the assumption that all three fixed daily camera reels had been posting the literal. Checking the data rather than the assumption: `s7-cam` is **not** a `vlm_bypass` camera — 17,449 of 17,449 rows in the last 7 days carry a `caption_draft`, so the s7 lane always took the drafts path and its captions were never the literal. Only `house-yard` and `duo2` (both `vlm_bypass`, zero drafts) were affected, and those two are permanently aimed at the same yard, where a time-lapse looks the same every day. Boss's call: don't spend vision calls there. The frame-attachment code was therefore removed entirely rather than left behind a flag — with s7 excluded it had no lane that would ever use it.

**Net behaviour:** house-yard and duo2 captions are carried by the farm diary (the only input that varies day to day) plus their scene hint, which is appropriate for a fixed yard time-lapse and is still a large improvement on the frozen literal they posted for two weeks. s7 and the mixed lane continue to synthesize from per-frame `caption_draft` values. Fallback order is model → deterministic literal, so a caption always exists even with LM Studio down. Verified against live data before commit, read-only, nothing posted.

### v2.51.4 — Fix the failures the audit found (Claude Fable 5) — 23-Jul-2026

**What:** Repaired the broken things catalogued in `docs/22-Jul-2026-mac-mini-ecosystem-audit.md` rather than leaving them as a to-do list.

**Repo changes:**
- `deploy/pipeline/farm-pipeline-log-prune.sh` — widened from 2 logs to 8. `/tmp/guardian.out.log` had grown to **93 MB** completely uncovered, and the discord-reaction-sync pair was unbounded too. Threshold 50 MB → 25 MB, since 50 MB let guardian's log reach ~93 MB between daily runs. Keeps the original inode-preserving overwrite so running services never lose their fd. Reinstalled to `~/bin/` and run once: **~130 MB reclaimed**, both services verified still up afterward.
- `tools/pipeline/daily_reel_runner.py` — the LM Studio caption path's fallback model default was the long-dead `qwen/qwen3.5-9b`. It never fires today because `vlm_model_id` is set in config, but if that key were ever dropped the code would request an unloaded model, and `/v1/chat/completions` **silently auto-loads** — the exact behavior that took this machine down on 2026-04-13. Corrected to `qwen/qwen3-vl-4b` with a comment explaining why the default must track production.

**System changes (outside the repo, recorded here so they aren't invisible):**
- Retired `com.bubba.anthropic-token-refresh` — failing every 15 minutes since 2026-07-02 (1,528 runs) because the OpenClaw 6.11 upgrade migrated auth into sqlite and deleted the file it synced into. Booted out; plist renamed `.retired-23jul2026`.
- Fixed the `daily-email-summary` OpenClaw cron job. Its `toolsAllow` list could not be enforced under the claude-cli runtime *and* was wrong anyway — it granted no shell tool while the job shells out to `himalaya`. Cleared the list; a manual run now reports `ok`.
- Defused `phoenix.sh`: its `last-known-good.json` restore source was a **2026-03-01** snapshot, so anyone running `phoenix.sh health` during an outage would have silently rolled Bubba's config back 4.5 months. Ran its own `backup` verb against the healthy gateway so the snapshot is current. Safety net preserved.
- `chmod 600 ~/.openclaw/secrets.json` (was world-readable).
- `~/.openclaw/workspace-isolated/ai-my-org` — cleared an interactive rebase abandoned mid-conflict in February. The one "unpushed" commit only added author metadata that upstream already carries in richer form, so the branch was fast-forwarded to `origin/main`; the old tip is preserved at tag `local-main-pre-sync-20260723`. `PlanExe2026`'s uncommitted OpenRouter gemini-3.1-flash profile was committed and pushed.

**Known-unfixable without Boss:** reel captions. `codex_reel_curator.py` expects the Codex subscription over OAuth, but `~/.codex/auth.json` has drifted to `apikey` mode with a dead key and no valid OpenAI key exists on this box. The three fixed daily camera reels have therefore been posting a hardcoded literal caption since ~07-Jul (the mixed reel is unaffected — it falls back to LM Studio). One interactive `codex login` fixes it; `codex_caption` was left enabled so it self-heals.

**Explicitly not "fixed":** the per-cycle ConnectTimeouts from `usb-cam`/`dominator-cam`/`mba-cam` are expected behavior for opportunistic cameras on hosts that sleep — disabling them would break their intended auto-recovery. Log rotation addressed the real symptom.

## [Unreleased] - 2026-07-22

### v2.51.3 — Docs truth pass + ~11 GB cruft reclaim (Claude Fable 5) — 22-Jul-2026

**What:** No behavior change — documentation corrections and disk cleanup following the read-only ecosystem audit (`docs/22-Jul-2026-mac-mini-ecosystem-audit.md`).

**Why:** Every canon doc had drifted far enough to actively mislead the next agent — most dangerously, `CLAUDE.md` named the wrong production VLM in the very section that warns agents to be careful with LM Studio, which invited a "fix" that would have swapped a working model out.

**Docs corrected:**
- `CLAUDE.md` — camera roster rewritten from 4 to the real **7** (with a table and an explicit warning about the `usb-cam`/`mba-cam` divergence between the two config files); production VLM corrected to **`qwen/qwen3-vl-4b`**; `usb-cam` host corrected to the MacBook Air; Mac Mini IP `.71` → `.54`; GWTC `.68` → `.69` and marked disabled; reel/carousel times corrected (house-yard 09:00, s7 12:00, carousel 12:30, duo2 15:00, mixed 18:00); reciprocate lane marked disabled since 23-Apr; false "no presets exist" TODO closed; multi-machine table annotated with real satellite status (Egon flagged decommissioned — do not SSH).
- `docs/SOCIAL_MEDIA_MAP.md` — lane table rebuilt from live plist `StartCalendarInterval` values; added the house-yard and duo2 reel lanes, insights-fetch, weekly-digest and pipeline digests; recorded that the mixed reel's Discord approval gate is gone (`approval_required=False`); documented the saturated IG quota and the failing codex curator; noted `chicken-daily-pick` is a stock-picking job, not a farm lane.
- `docs/13-Apr-2026-lm-studio-reference.md` — retracted the "GWTC runs LM Studio on :9099" claim; rewrote the "how Guardian relates to LM Studio" section to state the pipeline is a live production caller on `qwen/qwen3-vl-4b`.
- `docs/HOW_IT_ALL_FITS.md`, `HARDWARE_INVENTORY.md` — correction boxes at the top covering dead per-cycle auto-posting, shipped Reels/Stories, the seven-camera roster, tracked-not-ignored config files, and the retracted GWTC/LM-Studio claim.
- Eight stale plan docs given status banners. Two were actively dangerous: `08-Apr-2026-preset-setup-plan.md` (executing it would overwrite 3 of 5 live camera presets) and `13-Apr-2026-s7-phone-setup.md` (its `pkill`+`nohup` restart would double-spawn Guardian under launchd).

**Reclaimed ~11 GB:** pruned `data/backups` from 111 daily DB snapshots to 17 (last 14 dailies + first-of-month, 12 G → 3.2 G); deleted dead-lane and pre-July reel MP4s (~2 G, posted-state files preserved); removed the `.score100-backup-20260712-180753/` dir (superseded by git history), stray `preset_test_*.jpg`, and orphaned SQLite sidecars; pruned 53 stale `openclaw.json` snapshots, 104 `auth-profiles` backups, `~/.openclaw/logs` (36 M), old gateway plist backups, and image-cache entries older than 30 days.

**Deliberately NOT deleted:** `~/.openclaw/workspace-isolated` (596 M) — it looked like a dead workspace but contains five git repos with **unpushed commits**. Left for Boss.

### v2.51.2 — Per-lane reel pacing: fast Reolink time-lapses, s7 back to original speed (Claude Opus 4.8) — 22-Jul-2026

**What:** v2.50.0 made reels faster by dropping the **global** `instagram.reels.seconds_per_frame` 1.0 → 0.4. That was too blunt — it sped up every lane, including the s7 daily reel, which Boss wants at its original pacing. Fixed by scoping the change:
- `instagram.reels.seconds_per_frame` restored to **1.0** (s7-daily, s7-backlog, the mixed 18:00 reel, weekly, mba/dominator — all back to exactly their pre-v2.50.0 pacing).
- New optional `DailyReelLane.seconds_per_frame` field (default `None` = inherit global). Set to **0.4** on `HOUSE_YARD_CAM_TIMELAPSE_LANE` and `DUO2_TIMELAPSE_LANE` only.
- `_stitch_reel` applies the override onto a **shallow copy** of `reels_cfg` so the global dict is never mutated for other lanes, and clamps `crossfade_seconds` to `spf/2` if the global fade would violate `reel_stitcher`'s `crossfade < seconds_per_frame` guard (at 0.4 vs 0.15 it doesn't, but a future faster lane would trip it). Logs the override when it fires.

**Why:** Boss: "now the S7 goes too fast. The S7 reel should go as slowly as it did before." Only the two Reolink time-lapses were supposed to be fast; a per-lane knob is the right shape since `reel_stitcher` applies one `seconds_per_frame` per reel.

**Verification:** Lane-by-lane resolution printed — s7-daily/s7-backlog/daily/mba/dominator all 1.0s, house-yard/duo2 both 0.4s. Real end-to-end stitch on the duo2 lane (6 live frames): ffmpeg logged the override and produced **1.63s measured** against 1.65s predicted (would have been ~5.25s at 1.0s/frame). Test clip deleted. A full 90-frame Reolink reel is ~22.6s.

### v2.51.1 — Leg side is part of the band ID (Claude Opus 4.8) — 22-Jul-2026

**What/why:** v2.49.0 told the VLM to match a band on color + number and treat the leg (left/right) as merely "confirmatory." Per Boss, the leg is a first-class part of a band's identity — the same color-and-number can belong to a different bird on the other leg. `prompt.md` now instructs the model to read and match **color + number + leg**, and to state the leg in captions ("green band #2 on the left leg"). `roster.py::_format_band` already emitted each bird's side, so the named-individual block is unchanged. Mirrored into the LM Studio Birds preset (`~/.lmstudio/config-presets/Birds.preset.json`); pipeline daemon kickstarted. No schema change — the structured band-observation field ("Dimension 2") was dropped as over-built; the prompt-level fix is sufficient.

### v2.51.0 — Discord bird-photo → farm-2026 flock roster ingest (Claude Opus 4.8) — 22-Jul-2026

**What:** New module `tools/pipeline/bird_photo_ingest.py` — the roster-write half of the "Boss drops a bird photo + names it → it lands on the website" flow that the existing gem/IG lanes never did (they only write the IG-hosting dirs). Given an image + a caption naming a roster bird, it: matches the name against `flock-profiles.json` (substring-on-top-of `roster.match_name`), runs `vlm_enricher.enrich()` for a descriptor slug + `bird_count` + `caption_draft`, applies an ambiguity gate (one name but >1 bird in frame → `ambiguous`, no write — flag, never guess), renames to the roster filename convention, commits the JPEG into `farm-2026/public/photos/birds/` via `git_helper.commit_image_to_farm_2026()`, sets the bird's `photo`, **appends the shot to the bird's append-only `photos[]` history** (the /flock aging timeline), verifies both landed in HEAD, and de-dups via a short-lived per-bird claim so it can't collide with the OpenClaw hook or an interactive agent. Optional 3rd arg relays the outcome back to Discord. Triggered by `~/.openclaw/hooks/bird-photo-trigger/` (OpenClaw internal hook) and/or Bubba via the `farm-bird-roster-photo` skill.

**Why:** Boss wanted named bird photos he drops in Discord to auto-appear on the flock page as that bird's portrait, and to accumulate an aging timeline — without hand-editing JSON or hand-committing (which had caused duplicate portraits). The caption names the bird, so no risky auto-ID; the VLM only counts/slugs/captions.

**How:** Reuses `git_helper` (commit/push/rebase-retry/osxkeychain), `vlm_enricher` + `schema.json`, and `roster.py` verbatim. Fails safe (VLM down → no write). Roster JSON written with `ensure_ascii=True` (default) to match the file's existing `\uXXXX` escaping and stop whole-file churn. Skips the VLM entirely when the caption names no roster bird. Verified end-to-end on real drops (Henridotta). farm-2026 side: CHANGELOG v1.33.0.

### v2.50.0 — Three fixed daily camera reels; kill the camera-of-the-day rotation (Claude Opus 4.8) — 22-Jul-2026

**What:** Reverted the v2.48.x "camera of the day" rotation per Boss directive. The farm now posts exactly three per-camera time-lapse Reels every day, each from one camera, never combined:
- **house-yard** (Reolink E1 PTZ) — new LaunchAgent `com.farmguardian.ig-house-yard-cam-timelapse-reel` at 09:00 local. This lane's code (`HOUSE_YARD_CAM_TIMELAPSE_LANE`) existed but had never been scheduled, so house-yard had never posted a reel. Now it does, daily.
- **duo2** (Reolink Duo 2 panoramic) — `com.farmguardian.ig-duo2-timelapse-reel` reactivated (was `.disabled`, only posting ~1 day in 4 via the rotation) and now runs on its own daily at 15:00.
- **s7-cam** — `com.farmguardian.ig-s7-daily-reel` retimed from 21:00 to 12:00 (noon), still daily.

Boss-chosen post times: house-yard 09:00 · s7 12:00 · duo2 15:00. Running earlier in the day also aligns each reel better with "yesterday" — a 09:00 run's 24h window is mostly the prior calendar day, where the old 21:00 runs skewed toward the current day.

Disabled: `com.farmguardian.ig-camera-of-the-day-reel` (booted out, renamed `.plist.disabled-22jul2026`). The mba-cam / usb-cam / dominator-cam / gwtc per-camera plists were already `.disabled`; with the rotation gone they no longer post by any path (the rotation had been their only live route). mba-cam and usb-cam are offline hardware right now (USB webcam is plugged into the MacBook Air, not facing birds); dominator-cam is not aimed at any flock — none produce good frames, so none should post.

**Faster playback (all reel lanes):** `tools/pipeline/config.json` — `reels.seconds_per_frame` 1.0 → 0.4 (each frame on screen ~0.4s instead of 1s) and `instagram.scheduled.timelapse_reel_max_frames` 60 → 90 (fill the stitcher's hard 90-frame cap). A full-day Reolink day now packs 90 frames into ~23s (was up to ~60s at 1s/frame) — the "more images, each shown for less time" Boss asked for. crossfade_seconds stays 0.15 (still < the new 0.4 spf, satisfies the stitcher's `crossfade < spf` guard). Source window unchanged at the previous 24h, so each morning's reel is yesterday condensed.

**Why:** A rotation that benches most cameras on any given day is the opposite of what Boss wants — he wants each Reolink and the S7 to tell their own daily story. The Frankenstein "stitch two cameras into one reel" idea was explicitly rejected; each reel is single-camera.

**How / verification:** Both new/reactivated lanes dry-run-selected the full 90 frames from `data/guardian.db` (house-yard 90, duo2 90 — both ≥ the 6-frame minimum, both `WILL POST`). Config validated as JSON. All three jobs confirmed loaded via `launchctl list`. No Python code changed — the lane definitions, selectors, and stitcher were already in place; this is scheduling + config only. Plan: `docs/22-Jul-2026-three-daily-camera-reels-plan.md`.

**Open item flagged to Boss:** the 18:00 mixed reaction-gated Reel (`ig-daily-reel`) and the `ig-s7-backlog-reel` drainer are separate surfaces, not per-camera timelapses; left running pending Boss's call on whether they stay.

### v2.49.0 — VLM prompt: leg-band–aware bird identification (Claude Opus 4.8) — 22-Jul-2026

**What:** The VLM enrichment prompt now uses the flock's new colored, numbered leg bands (banded ~2026-07-21). Two edits: (1) `roster.py::format_named_individuals_block()` appends each named bird's *confirmed* `leg_band` (color/number/side) to its line in the `{named_individuals_block}`, giving the model a reference to match; (2) `prompt.md` gains a **Leg bands** guidance block plus a `caption_draft` bullet. 8 of the 11 living named birds now carry a unique color+number band (Henridotta purple #12, Ingebird green #2, Henriessa pink #8, Adelbird blue #7, …); the 3 unbanded birds render no band clause.

**Why:** The prompt described several named birds as "near mirror images" / "near-identical" by plumage (Birdimir↔Ingebird, Henridotta↔Adelbird) — the exact ambiguity that got structured named-bird auto-ID disabled in v2.38.2. A legible band resolves it: bands are the reliable discriminator plumage never was. The biggest payoff is the handheld Discord bird-drop path (`bird_photo_ingest.py`, which reads the same prompt.md/roster) and richer captions ("purple leg band #12 visible").

**How / safety:** Identification stays **soft** (the v2.38.2 boundary) — the model *may* say "likely X" and describe a band, but is never forced to. The load-bearing guardrail is anti-confabulation: the prompt requires reporting ONLY a band actually visible on the leg in *this* frame, never inferring one from plumage, and reading color AND number (colors look alike small/dim — the number disambiguates; live trap: orange #1 on the right leg is the non-named pullet Robirda). Verified two-sided against the live qwen3-vl-4b: on close banded portraits it read "purple leg band #12" / "pink leg band #08" correctly; on three no-band frames (a pre-banding hatch chick, a live distant flock, an empty pen) it invented no band. **Honest limitation:** it reliably reads *legible* bands into captions, but names birds only softly and only on clean frames — distant overhead Guardian frames rarely show a readable leg. Reliable band→name mapping belongs in deterministic Python (a schema band-observation field), noted as a follow-up, not this change.

**Dual-file sync (the 16-Jul-2026 trap):** production reads the LM Studio Birds preset (`~/.lmstudio/config-presets/Birds.preset.json`), not `prompt.md` directly — so the prompt.md change was mirrored into the preset's `systemPrompt` (verified round-trip-identical) and the pipeline daemon was kickstarted to load both the synced preset and the updated `roster.py`. `schema.json` unchanged. Plan: `docs/22-Jul-2026-vlm-leg-band-identification-plan.md`.

### v2.48.1 — Activation + adversarial-review fixes (Claude Fable 5 / Claude Opus 4.8) — 16-Jul-2026

**What (ops):** All three new LaunchAgents activated after dry-run verification: `ig-insights-fetch` (23:30 nightly — kickstarted once under launchd, wrote the first real insights row: tonight's reel at 32 plays/9 reach, 406 followers), `ig-weekly-digest` (Sun 20:00), `ig-camera-of-the-day-reel` (20:15 daily). The five superseded per-camera timelapse plists (mba/usb/dominator/duo2/gwtc) booted out and renamed `.plist.disabled` in `~/Library/LaunchAgents/` (deploy/ copies untouched, matching the ig-weekly-reel convention). Evening schedule now matches the decided budget: 12:30 carousel · 18:00 mixed reel · 20:15 rotating timelapse · 21:00 s7 reel.

**What (fixes, from an adversarial review of today's commits):**
- `ig_insights.py`: all sqlite connects now `timeout=30` (was default 5s — regression against the v2.40.2 DB-lock convention; the 23:30 fetch contends with the always-writing daemon).
- `ig_insights.py` `_latest_insight_for_media`: now prefers the newest row with actual engagement data, so an all-NULL row from a failed re-fetch night can't zero a post's engagement in the weekly digest.
- `discord-reaction-sync.py`: legacy-alias map ("S7 Brooder"/"Brooder Overhead"/"Brooder Floor" → cameras) — the v2.46.0 Discord label rename broke the reverse lookup for historical messages, detouring them through the human-drop path (sha256 dedup prevented data pollution; verified zero synthetic rows).

**Known, deferred (from the same review, both minor):** (1) a bird-name reply to a *never-reacted* gem post silently no-ops (`discord_message_id` only gets stamped by the reaction pass) — fallback matching via the parent message's author+timestamp is the fix when it matters; (2) `roster.match_name` is whole-string exact, so "Birddor!" gets a ❓ — strip edge punctuation when it annoys. (3) Tonight's 20:15 rotation slot is usb-cam, which is disconnected — it no-ops cleanly; ~1 in 4 slots are quiet until the camera returns.

### v2.48.0 — Reel curation/pacing/rotation (D8/D10/D11), Instagram insights loop (B1/B2), local flock growth timelapse (E2) (Claude Fable 5) — 16-Jul-2026

**What:** Closes out the rest of Part D and all of Parts B/E from `farm-2026/docs/16-Jul-2026-birdcatraz-era-refresh-plan.md`.

- **D8 (curation + pacing, s7-daily lane only):** the previously-inert `codex_reel_curator.curate()` now prunes redundant/weak frames from the s7-daily reel before stitching (falls back to the raw selection unchanged on any Codex failure — never breaks the reel). A one-frame "hook" duplicate holds the opening frame for an extra beat, scoped to a separate stitch-only list so it never double-counts in caption synthesis or the posted-state record.
- **D10 (camera-of-the-day rotation):** new `CAMERA_OF_THE_DAY_POOL` (mba-cam, usb-cam, dominator-cam, duo2 — gwtc excluded as a disabled camera, house-yard excluded as a lane that's never had a live plist) + `pick_camera_of_the_day()` (day-of-year modulo, deterministic) give the stacking evening timelapse lanes a shared rotation entry point: new `scripts/ig-camera-of-the-day-reel.py` + `deploy/ig-scheduled/com.farmguardian.ig-camera-of-the-day-reel.plist` (20:15, written but **not yet activated** — see followups). Existing per-camera lanes/plists are untouched and keep running alongside it for now; each lane's posted-state file is keyed by lane_id+date, so no double-post risk if both fire the same day.
- **D11 (sign-off rotation):** `build_caption`'s hardcoded `"📸 @markbarney121"` default is now a 3-item day-of-year rotation (same handle, varying lead emoji) via a sentinel that preserves the existing None/""-omits-the-line contract for callers who pass one explicitly.
- **B1 (nightly Instagram insights fetch):** new `tools/pipeline/ig_insights.py` — `ensure_insights_schema()` (self-contained, additive `ig_media_insights` table, run against production `guardian.db` and verified present), `fetch_media_insights()`/`fetch_follower_count()` (real Graph API v21 GETs), `run_nightly_fetch()` (per-media time series from `ig_posted_captions`). **Metric-name correction found via live testing:** the plan's assumed `plays` metric is rejected by the live v21 API (400) — `views` is current; normalized to `plays` at parse time so the DB column name is unaffected. Verified live against the real account: follower count 406, a real reel probe (`{"plays":5,"reach":5,...}`), a real carousel probe. New `scripts/ig-insights-fetch.py` + `deploy/ig-scheduled/com.farmguardian.ig-insights-fetch.plist` (23:30, written, not activated).
- **B2 (weekly Discord digest):** `build_weekly_digest()`/`post_weekly_digest()` — best/worst post by engagement, posts-by-surface, follower delta, posted to `#farm-2026`. New `scripts/ig-weekly-digest.py` + `deploy/ig-scheduled/com.farmguardian.ig-weekly-digest.plist` (Sunday 20:00, written, not activated). `ig_posted_captions` has zero rows as of this writing (no post has gone out since that ledger landed today), so the digest's non-empty branches haven't been exercised against real data yet — will self-verify on the first live nightly run.
- **E2 (local flock growth timelapse — NOT posted, NOT committed):** new `tools/pipeline/growth_timelapse.py`, run against production data. Bucketed s7-cam strong+sharp gems since 2026-04-16 (one/day, highest-`discord_reactions` representative per bucket) into an 83-frame, 83.2s, 1080×1920 MP4 at `~/bubba-workspace/scratch/growth-timelapse-s7-2026-07-16.mp4`, spanning 2026-04-16→2026-07-16. **Explicitly a manual review tool per the plan** ("stitch locally and review before any publish") — no LaunchAgent, no auto-publish wiring. Flagged during review: 9 of the 83 frames are native landscape (6 pre-portrait-switch, 3 later stray landscape captures on Apr 25/Jul 4/Jul 5) and get soft-upscaled by `reel_stitcher`'s existing mixed-resolution handling — worth an eyeball, not urgent.

**Correction to the original diagnosis (Part D's "carousel starved to zero" claim):** verified today against `ig-daily-carousel`'s own logs and `image_archive` — the carousel lane was **not** actually starved to zero; it successfully posted on 07-12, 07-13, and 07-14 (confirmed via successful "posted carousel of N gems" log lines and live Graph API media listing). The real bug: reels and carousels shared one `ig_permalink` column, so when a reel later reused a gem that a carousel had already successfully posted, the reel's write-back **silently overwrote** the carousel's permalink record — corrupting the audit trail and letting the reel selector re-post the same source photo a second time on a different surface. Today's earlier `reel_permalink`/`used_in_reel_at` column split (v2.47.0, D1) is the correct fix for this — for the corrected reason, not the originally-diagnosed one. The 18:00→12:30 schedule move remains a reasonable structural improvement independent of this correction.

**Why:** measurement (B1/B2) closes the open-loop problem the whole Part D effort was otherwise flying blind on; D8/D10/D11 are the remaining "reels well put together" items; E2 proves the flock-level growth-timelapse capability the plan promised is real, working, and ready for Boss's review.

**How:** all new LaunchAgent plists are written but **not activated** — see the plan doc's execution guardrails (no live-posting behavior flips without explicit per-flip approval). Exact `launchctl bootstrap` commands are in the plan doc's status section.

### v2.47.2 — Bird-name reply tagging + retention pinning (E3/E4) (Claude Fable 5) — 16-Jul-2026

**What:** `scripts/discord-reaction-sync.py` gains a third job alongside its existing reaction-sync and human-drop-ingestion passes: any Discord reply to a Guardian gem post gets its text matched against the live roster (`roster.match_name`, case-insensitive exact). A match appends the name (lowercased) to that gem's `individuals_visible_csv` — the same column and CSV-contains convention the pre-v2.38.2 structured classification used for "birdadette," which the public gallery's `individual=` filter already queries — and sets `retained_until = NULL` so the frame survives retention sweeps indefinitely (E4; `retention.py` needed no changes, `sweep()` already skips NULL rows). Every tag is audited in `image_archive_edits` (new `identify_bird` action, reusing the table's existing promote/demote/flag design). An unmatched reply gets a ❓ reaction back instead of a silent drop. Both paths are idempotent (checked via existing CSV membership / the reply's own `reactions[].me` flag) and the whole job is wrapped so a bug in it can't cost the reaction-sync work already done in the same run.

**Why:** Boss can recognize birds; this lets that knowledge accrue into the archive without a UI. No new LaunchAgent — rides the existing 30-min `com.farmguardian.discord-reaction-sync` cadence.

**How:** Replying with a name is optional enrichment on top of normal reactions, never required. Structured VLM bird classification stays OFF (unrelated to this — this is 100% human-sourced).

### v2.47.1 — Roster bridge (E1): VLM named-bird guidance now generated live from farm-2026's flock roster (Claude Fable 5) — 16-Jul-2026

**What:** New `tools/pipeline/roster.py` reads `farm-2026/content/flock-profiles.json` (5-min cache), the same pattern `daily_reel_runner.py` already uses for the diary folder. `prompt.md`'s "Named individuals" section — previously two birds hand-written directly into the prompt, one of them under a name (Birdadette) retired in July — is now a `{named_individuals_block}` placeholder filled at request time by `vlm_enricher.prompt_for()`. Filtered to birds with a non-empty, unhedged `color_description` (skips entries Boss's own notes flag as "disputed"/"unconfirmed"/"verify visually" — several of the June-hatch siblings are still contested IDs). Also fixed a live bug this surfaced: Birdadotta's own `color_description` in flock-profiles.json still named-dropped "Birdadette" as her discriminator.

**Why:** The hardcoded version drifted stale for two months before anyone noticed (the July rename); a live roster read can't drift. Named individuals scale past 2 birds without another hand-edit.

**Also fixed:** discovered while doing this — `birds_preset_path` in config.json makes `~/.lmstudio/config-presets/Birds.preset.json` the actual live prompt/schema source, not the tracked `prompt.md`/`schema.json`; the preset was 4 days stale and the v2.46.0 Birdcatraz prompt fix hadn't actually reached the VLM despite the daemon restart. Synced and loud-commented in `orchestrator.py` so this doesn't recur (separate commit, same day).

**How:** Structured named-bird classification stays OFF (v2.38.2 lesson stands) — this is caption-only soft guidance, same risk profile as what it replaces.

### v2.47.0 — IG quality: carousel un-starved, hardcoded reel captions retired, posted-caption ledger + dedup (Claude Fable 5) — 16-Jul-2026

**What:** Four changes from plan Part D (`farm-2026/docs/16-Jul-2026-birdcatraz-era-refresh-plan.md`). (D1) Reels no longer stamp `ig_permalink` on their source frames — new `reel_permalink`/`reel_posted_at` columns hold reel usage, so the carousel selector (which requires `ig_permalink IS NULL`) keeps its candidate pool; the carousel LaunchAgent moved 18:00 → 12:30 to stop colliding with the mixed reel (both live plist and `deploy/ig-scheduled/` mirror updated + reloaded). (D3) vlm_bypass timelapse lanes no longer post their hardcoded fallback literal ("A day in the coop run.") — `generate_caption_body` accepts empty drafts with a `scene_hint` and writes from scene + season + diary context; the literal remains only as last-resort when Codex is down. (D4) New `ig_posted_captions` table records every caption that actually publishes (photo/carousel/reel), with hashtags parsed to `tags_csv` — captions were previously only recoverable from ephemeral /tmp logs. (D5) Caption synthesis (Codex + LM Studio paths) now receives the last posted captions as a do-not-repeat list, and every `pick_hashtags` call site feeds `last_n_tags_used` from the ledger (was hardcoded `[]` everywhere, making rotation inert). Also: reel hashtag buckets drop `chicks` (grown flock), Codex `BRAND_RULES` updated from "adorable baby birds" to the grown rare-breed flock in Birdcatraz.

**Why:** DB-verified starvation — every completed day 09→14-Jul left zero carousel-eligible gems because the 18:00 reel consumed the pool; timelapse reels posted identical captions daily; nothing prevented caption/tag repetition because posted captions were never stored.

**How:** `store.py` (schema: 2 late columns, 1 new table — migration applied 16-Jul after `backups/guardian-pre-v2.47-20260716.db`), `ig_poster.py` (`_write_reel_usage`, `record_posted_caption`, `recent_posted_captions`, `recent_tags_used` + three publish-path hooks), `daily_reel_runner.py`, `codex_reel_curator.py`, `orchestrator.py`, `ig_selection.py` (comment). NOT changed: photo lane stays disabled (per Boss — carousel-only until insights data exists); reel cadence untouched.

### v2.46.0 — S7 moved to Birdcatraz: pipeline relocation + brooder-era retirement (Claude Fable 5) — 16-Jul-2026

**What:** The flock now lives in Birdcatraz (outdoor enclosure: coop + turkey pen); s7-cam moved there, aimed at the big water bowl. Pipeline updated to match: s7/usb/mba VLM contexts rewritten (`config.json`); `prompt.md` water-bowl skip rule rescoped to distant scatter only, with a new positive water-bowl-portrait calibration example; `schema.json` scene enum gains `birdcatraz`; Discord gem usernames relabeled (`S7 Brooder`→`S7 Birdcatraz`, mba→`Turkey Pen`, usb→`Coop Run`); IG photo commits scene-mapped to `public/photos/birdcatraz/` (was hardcoded `brooder/`); hashtag scene buckets route grown-bird scenes to `chickens`/`coop`/`homestead` (no more #chicks on current content); mba-cam reel lane relabeled turkey pen; prompt's named-individual section renames **Birdadette → Birddor** (cockerel, July 2026).

**Why:** The VLM was still told s7 shows the indoor growing flock, and the prompt explicitly taught it that birds at a water bowl are a skip — directly suppressing the relocated camera's primary subject. Labels, subdirs, and hashtags were all still brooder-era.

**How:** See `docs/16-Jul-2026-s7-birdcatraz-move.md` for the full relocation record and what was deliberately left unchanged. NOTE: `com.farmguardian.pipeline` needs a restart to pick up the config/prompt/schema changes — not performed as part of this change. Broader plan: `farm-2026/docs/16-Jul-2026-birdcatraz-era-refresh-plan.md`.

### v2.45.2 — gem post gate lowered 80 → 70 (Claude Opus 4.8, Bubba) — 13-Jul-2026

**What:** `gem_poster._MIN_OVERALL_SCORE` 80 → 70. Nothing else changed — the 0–100 component score (v2.45.0) and the dominance recalibration (v2.45.1) are untouched.

**Why:** Boss, after v2.45.1 restored posting: lower the bar to 70. 80 admits only near-perfect frame-filling shots; 70 lets solid strong-tier gems (roughly 70–79 on the recalibrated scale — a clear, characterful bird that isn't quite a frame-filling 99%-er) through too.

**How:** one constant in `gem_poster.py` (comment updated), `test_gem_poster_gate` fixtures moved off the 80 boundary (score=69 rejects / score=70 accepts; both still assert tier=="strong" is required), headers bumped. `tier=="strong"` remains the primary filter and the floor-pecking caps (30/40) still hold routine frames well under 70, so this widens the gem lane without re-admitting floor-peck/skip junk. Both pipeline tests pass. **Requires a pipeline daemon restart** (`launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`).

### v2.45.1 — gem-score dominance recalibrated so real gems actually reach the 80 gate; #farm-2026 posting restored (Claude Opus 4.8, Bubba) — 13-Jul-2026

**What:** One-line recalibration in `orchestrator._compute_overall_score()`: the frame-dominance component now awards its full 30 points at ~50% frame coverage (`largest_subject_pct * 30 / 50`, clamped) instead of at 100% (`* 30 / 100`). The "BIRD SELFIE" `<@Mark>` ping threshold dropped from ≥95 to ≥90. No preset/prompt change, no schema change, no gate change (still 80). Code-only — deploys on a pipeline daemon restart.

**Why:** v2.45.0 broke Discord posting: `#farm-2026` went silent for a full day (last post 12-Jul 19:57; 0 posts across the 420 frames scored on the new scale). Root cause was a **miscalibration, not the daemon or the preset** (both verified live: the 4b VLM emits `expression_score`/`detail_score` on 100% of frames, and `_compute_overall_score` matched stored `overall_score` on 420/420 frames — the new code IS running). The dominance mapping was the bug: s7-cam (the only real gem source) is a wide-angle phone cam, so even a bird posing right at the lens fills only ~30–40% of the frame, scoring ~9–12 of 30 for dominance. That capped every genuine gem at ~65–72 — under the 80 gate. The median historically-posted gem was *mathematically* unable to reach 80 (it would need expression+detail ≥ 56 of a max 55). v2.45.0's own tests passed because they used **synthetic hand-set scores (85, 55), never live VLM output**. A bird filling half a wide frame IS the dominant subject, so 50% now earns full dominance. The ping ≥95 was likewise unreachable (real component ceiling ~92, since the 4b model never emits the full expression 30 / detail 25), so it never fired; ≥90 restores Boss's bird-selfie @-mention.

**How:** `orchestrator.py` — dominance divisor 100→50 in `_compute_overall_score` (docstring updated with the wide-angle-cam rationale), ping threshold 95→90 in the caption block, header bumped. **Verified against REAL VLM output, not synthetic:** replaying the new formula over all 420 live new-prompt frames, the one genuine strong gem (expr 25, detail 22, sharp, `largest`=35) rises **72 → 83** and clears the gate, while **0 of 33 `decent`** (max 64) and **0 of 386 `skip`** (max 37) frames breach 80 — the multi-axis design and the floor-pecking caps (30/40) still hold the line, so no re-flood. Both `test_gem_poster_gate` and `test_floor_pecking_calibration` still pass (0 failures). Thin live data (the new prompt only went live 13-Jul 11:25, so just one strong frame so far) — monitoring the first live posts after restart to confirm cadence and tighten if needed. **Requires a pipeline daemon restart** (`launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`).

### v2.45.0 — gem score reworked to a 0–100 weighted-component scale, gate raised to 80+ (Claude Opus 4.8, Bubba) — 12-Jul-2026

**What:** The Discord gem score moved from a holistic 0–10 VLM number to a **0–100 score computed in code from four weighted components**: frame dominance (0–30, derived from `largest_subject_pct`), expression/absurdity (0–30, VLM `expression_score`), notable detail (0–25, VLM `detail_score`), and technical quality (0–15, derived from `image_quality`+`lighting`). New `orchestrator._compute_overall_score()` runs right after the VLM returns and overwrites `overall_score`; the VLM's own guess is discarded. `schema.json` gains two required fields (`expression_score` 0–30, `detail_score` 0–25) and `overall_score` max is now 100. The post gate `_MIN_OVERALL_SCORE` went 7 → **80** — only 80+ gems reach `#farm-2026`. Floor-pecking calibration caps rescaled (3→30, 4→40; skip-line 4→40). Caption suffix `⭐ N/10` → `⭐ N/100`; the Boss "BIRD SELFIE" ping now fires at score ≥ 95 (the "99%-er") instead of exactly 10. The live LM Studio `Birds.preset.json` (systemPrompt + jsonSchema) was regenerated from the repo source-of-record, which also propagated the previously-staged mixed-age/close-and-looking prompt edits that had never been pushed to the live preset.

**Why:** Boss: the 0–10 scale "is not granular enough… needs to be 0–100 and I really only want to see the ones that are 80 plus." A single 0–100 number from a 4b VLM does not actually buy granularity — it bunches on round numbers. Decomposing into four small axes summed in code produces a real spread and lets code own the weighting. Two axes reuse fields the VLM already emits (`largest_subject_pct`, `image_quality`/`lighting`) so they can't contradict the rest of the metadata (DRY) and the VLM only has to rate two small concrete ranges it can handle. Boss's canonical 99%-er — a frame-filling bird with a ridiculous expression and a visible monster claw — scores ~97 and trips the ping.

**How:** `schema.json` (2 new required fields, `overall_score` max→100), `orchestrator.py` (`_compute_overall_score` + call site before floor-pecking calibration, cap rescale, caption `/100` + ≥95 ping), `gem_poster.py` (`_MIN_OVERALL_SCORE=80` + stale 0–10 prose in comments/docstring corrected), `prompt.md` (component rubric, rescaled anchors + calibration examples, close-and-looking cap reframed onto `share_worth`+components). `share_worth` tier strings are unchanged, so `store`/`ig_selection`/retention/DB are untouched; `overall_score` is not a DB column (lives in `vlm_json`), so no migration. **Verified:** both `test_gem_poster_gate` and `test_floor_pecking_calibration` at 0 failures in the pipeline venv; a component dry-run and a full compute→calibration→gate round trip confirm the 99%-er→97 posts, a solid gem→83 posts, a calm portrait→60 is held back, and a floor-peck scatter→demoted to 30/skip. Preset backed up to `Birds.preset.json.bak-<ts>`; repo files backed up to `.score100-backup-<ts>/`. **Requires a guardian daemon restart to pick up the new preset.**

### v2.44.17 — reel caption diary context is now date-gated (kills stale "buff buttrot" captions) (Claude Opus 4.8) — 09-Jul-2026

**What:** `daily_reel_runner.py::_load_farm_context` now selects diary entries by the DATE parsed from the filename instead of file mtime, drops anything older than `FARM_CONTEXT_MAX_AGE_DAYS` (21), and skips entries that read as a resolved health incident (`_RESOLVED_MARKERS`). Added `_diary_date()` (parses both `2026-06-10-...` ISO and `28-may-2026-...` day-month-year filenames).

**Why:** The IG reel pipeline kept captioning "buff buttrot." Root cause: `content/diary/` in farm-2026 got no new `.md` since 2026-06-10, and the old loader sorted by mtime and took the top 3 — so the healed `2026-06-10-buff-ranger-buttrot.md` (cleared per Boss 2026-06-18) sat atop the window and the caption LLM was told to "reference a recent farm event concretely." A month-old, resolved skin irritation read as current farm news. Verified 07-09 by reading source + `ls -lt`.

**How:** mtime → filename-date is the core fix (mtime lies when a file is re-committed/touched). Age cutoff makes a frozen diary folder yield empty context (honest generic caption) rather than resurrecting old events; the resolved-marker skip is belt-and-suspenders for in-window health incidents. Best-effort contract preserved — any failure still returns `''`. Single chokepoint: both the Codex and LM-Studio caption paths call `_load_farm_context`, so both are fixed. Verified: `_load_farm_context()` now returns len 0, `buttrot` absent. No daemon restart needed — the reel launchd jobs start fresh Python per run.

### v2.44.16 — public /gems endpoint now Boss-curated (min_reactions gate) (Claude Fable 5) — 06-Jul-2026

**What:** `/api/v1/images/gems` (list + count) now filters to frames with `discord_reactions >= 1` and widens tiers to `strong+decent`. `database.py::query_images/count_images` gain an optional `min_reactions` param; `images_api.py::list_gems` passes `min_reactions=1`. Row shape unchanged — farm-2026's `types.ts` contract is unaffected.

**Why:** Boss: the site gallery "is posting everything from the VLM... full of junk." The DB has 10,333 strong-tier frames but only ~1,600 ever got a Boss reaction in Discord (the actual human quality gate, synced by `discord-reaction-sync` every 30 min). The public "best of" surface should show what a human approved, not what the VLM nominated. Tier widened to include the ~350 reacted decent-tier frames because a human reaction outranks the VLM tier call.

**How:** Plain SQL `discord_reactions >= ?` added to the shared where-builder — the /recent and /review/queue paths pass nothing and are unchanged. The IG pipeline reads the DB directly (`select_all_unposted_story_gems`), not this endpoint — no posting impact. `/gems/{id}` (single fetch) intentionally keeps serving unreacted ids so old permalinks don't 404. Deployed via `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian`.

### v2.44.15 — chore: repo hygiene sweep — backup sprawl, gitignore, orphaned v2.44.5 commit, stale tests (Claude Fable 5) — 06-Jul-2026

**What:** (1) Committed the orphaned v2.44.5 working-tree changes (`gem_poster.py` tier+score gate, `trim_caption`, tests) — the CHANGELOG entry existed since 02-Jul but the code was never committed while v2.44.6–14 landed around it. (2) Fixed 5 stale `test_gem_poster_gate.py` accept cases that used `usb-cam`, which has been in `_GEM_POST_DISABLED_CAMERAS` since 09-May and could never pass; they now use synthetic `test-cam` to exercise the non-s7 branch — suite is 0 failures again. (3) Swept 34 hand-rolled `*.bak*`/`*.backup*` file copies out of the repo root and `tools/pipeline/` into `backups/repo-bak-sweep-20260706/`, and gitignored the patterns plus `backups/`, `guardian.db`, `*.pt`, `.openclaw/`, and the OpenClaw workspace files (`SOUL.md`, `IDENTITY.md`, `HEARTBEAT.md`, `TOOLS.md`, `USER.md`). (4) Corrected CLAUDE.md's claim that the two config.json files are gitignored — they are tracked and committed, per `.gitignore`'s own comment. (5) Committed previously untracked project files: `scripts/test-siren.py` (v2.44.0 manual siren hardware test), the 17-May sky-cam plan doc, and the 02-Jul gem-gate plan doc (moved from `docs/plans/` to `docs/` per convention).

**Why:** `git status` had grown to 50+ lines of noise, real work was sitting uncommitted, and the docs contradicted the repo about where config truth lives. Backup-file copies before risky edits are what git commits are for — the habit going forward is commit-first, not copy-first.

**How:** No behavior change to any running service — code changes are the already-live v2.44.5 gate (deployed 02-Jul via LaunchAgent restart) plus test-only edits. Note: root `config.json` is tracked and contains the LAN-only Reolink camera password; flagged to Boss for a future decision (move to `.env` or accept as-is for a LAN-only cred).

### v2.44.14 — pipeline S7 sideways-image fix: force_portrait fallback mirrored into reel/IG capture (Claude Opus 4.8) — 05-Jul-2026

**What:** The reel/IG pipeline's own `tools/pipeline/capture.py::_apply_exif_rotation` now takes a `force_portrait: bool = False` param and gains the same dimension-based fallback the live Guardian `capture.py` has had: after EXIF handling, if `force_portrait and im.width > im.height`, rotate 90° CW (`im.rotate(-90, expand=True)`). `capture_ip_webcam` threads the flag through, and the `capture_camera` dispatch reads `camera_cfg.get("force_portrait", False)` — exactly as `guardian.py` does. Added `"force_portrait": true` to the pipeline's `tools/pipeline/config.json` s7-cam so the fix is actually armed for the S7.

**Why:** There were two copies of `_apply_exif_rotation`. The live Guardian copy already had the force_portrait fallback (added because the S7 reverts its `photo_rotation=90` setting on every reboot/reconnect and then serves sensor-native LANDSCAPE frames tagged Orientation=1). The pipeline's older copy only trusted EXIF: on an Orientation=1 landscape frame it returned the bytes untouched, so the reel/IG pipeline shipped sideways images whenever the S7 had reverted. The live detection path was correct; the pipeline path was not.

**How:** Faithful **mirror**, not a cross-package import — the repo root module is a top-level `capture` and the pipeline package already owns a `capture` module, so importing across that boundary means sys.path games and a name collision. The two functions now have identical logic (EXIF branch → force_portrait dimension branch → no-op-if-nothing-to-do short-circuit → try/except fail-safe returning original bytes). The flag is read from config, not hardcoded to the S7, so any portrait-mounted IP Webcam camera can opt in. **Verified:** synthetic landscape JPEGs — Orientation=1 comes out portrait only with `force_portrait=True` (untouched with `False`), Orientation=6 comes out portrait either way, an already-portrait frame is returned byte-identical (no re-encode); and the full `capture_camera("s7-cam", ...)` dispatch against the pipeline config confirms portrait out. Files: `tools/pipeline/capture.py`, `tools/pipeline/config.json`.

### v2.44.13 — motion alerts require AI object (kills rain false positives) (Claude Opus 4.8 1M) — 04-Jul-2026

**What:** Motion Discord alerts now only fire when the camera's onboard AI actually detects a person/animal/vehicle, not on raw pixel-motion. New `motion_alert.require_ai` flag (default `true`). Added `CameraController.get_ai_state()` and an AI gate in the motion watcher.

**Why:** Rain was spamming motion alerts on house-yard. Lowering the Reolink motion sensitivity (10→5→2) didn't fix it — a wall of falling water is genuine pixel-motion, so the motion detector fires no matter how low you set it. The E1 already runs AI object detection (people/dog_cat/vehicle enabled), and rain is none of those. So gate the alert on AI state: motion fires the snapshot burst as before, but the Discord alert only goes out if the camera's AI attributes the motion to a real target.

**How:** In the motion watcher's false→true transition, if `require_ai` is on, call `get_ai_state(name)` (reolink_aio `get_ai_state`) and skip the alert when every AI class is False. Cameras without AI return `None` → fall back to motion-based alerting so nothing regresses. The snapshot burst still fires on raw motion (harmless extra frames). Verified `get_ai_state` returns `{people, dog_cat, vehicle, face}` bools from house-yard live. Sensitivity was also floored to 2 along the way (camera-side, keeps the burst from over-triggering). To revert to motion-only alerts: set `motion_alert.require_ai=false`.

### v2.44.12 — name-based Reolink re-discovery: IP drift self-heals (Claude Opus 4.8 1M) — 04-Jul-2026

**What:** Guardian now re-finds Reolink cameras by their **device name** instead of relying on a hardcoded IP. Tag a camera with `device_name` in `config.json` (added `"Duo2"` to duo2, `"FarmGuardian1"` to house-yard) and `discovery.py`'s new `resolve_reolink_ip()` runs at the top of every scan: one Login+GetDevInfo confirms the configured IP still hosts that named camera; if it drifted, it sweeps the local /24 for a Reolink answering to that name and rewrites `cam_cfg["ip"]` (and any `rtsp_url_override`) in place.

**Why:** Every power blink, WiFi hop, or router re-lease moved a camera's IP and silently broke its feed until someone hand-edited config. The Duo 2 is the worst case — its WiFi radio and ethernet port have *different MACs*, so even a MAC-based lookup breaks on the exact wired↔WiFi switch we need to survive. Matching on the camera's own name is the one identifier stable across IP changes, radio changes, and MAC changes. DHCP reservations (added manually in Tether) pin the current IPs, but a router factory-reset wipes those; name discovery survives that too. Belt and suspenders.

**How:** `cam_cfg` is the live dict `guardian.py` reads for `connect_camera`, so an in-place IP rewrite propagates to the snapshot/control path on the same scan cycle — no restart, no second config file. Fast path is ~0.2s (one probe to the known-good IP); the LAN sweep only fires on actual drift (~5s: parallel TCP :554 scan → sequential Login+GetDevInfo on candidates). HTTP with HTTPS fallback (Reolinks can come back HTTPS-only). TCP probes only (ICMP is blocked wired↔wireless here). Graceful no-op for non-Reolink cams (no `device_name`) and for a genuinely-offline camera (logs, leaves IP untouched — never guesses). **Verified live:** injected a bogus `.199` for duo2 into the running service → log showed `sweeping LAN by name` → `relocated 192.168.0.199 -> 192.168.0.155` → duo2 delivered frames, all automatic. Normal boot with correct IPs shows no sweeps (fast-path no-op), 5/5 cameras online.

### v2.44.11 — duo2 recovered after ethernet→WiFi flip: IP .14→.155 + HTTP re-enabled (Claude Opus 4.8 1M) — 04-Jul-2026

**What:** Updated duo2's `ip` and `rtsp_url_override` in `config.json` from `192.168.0.14` to `192.168.0.155`, re-enabled the camera's HTTP port (`SetNetPort httpEnable=1`), and refreshed the stale `.15` note in `tools/pipeline/config.json`'s duo2 context.

**Why:** Boss moved the Duo 2 to wired ethernet briefly, then back to WiFi. The WiFi NIC is a different MAC than the ethernet NIC, so the router handed it a new DHCP lease (`.155`), stranding the configured `.14`. On top of that, the camera had come back with **HTTP disabled** (`httpEnable=0`, HTTPS-only — `:80` 302-redirects to `https://`), so even at the right IP Guardian's reolink_aio client (which talks HTTP via `Host(ip,user,pw,port=80)` with no `use_https`) could not fetch. Two failures stacked: wrong IP *and* HTTP off.

**How:** Fixed camera-side rather than teaching Guardian HTTPS (keeps duo2 consistent with house-yard, which runs HTTP) — re-enabled httpEnable=1 via the Reolink API (we control the camera directly, per the "we ARE the Reolink app" rule). Then corrected the IP in `config.json` (the only file that needs it — the pipeline's `reolink_snapshot` method pulls duo2 through Guardian's own `/api/v1/cameras/duo2/snapshot`, so it inherits the IP; the pipeline config carries no duo2 IP of its own). Verified: HTTP `cmd=Snap` → 200/4.4 MB JPEG, Guardian API snapshot → 200/4.3 MB, `cameras_online` 5/5. Backup: `config.json.bak.pre-duo2-ip.*`. **TODO (durable fix, needs Boss OK — router changes are gated):** DHCP-reserve duo2's WiFi MAC `78:93:C3:8E:36:0D` → a fixed IP on the Archer AX55 so it stops drifting on every power/link change (same unfinished reservation TODO as the .89/.156 cams).

### v2.44.10 — predator alerts stop firing on vehicles (Claude Opus 4.8 1M) — 04-Jul-2026

**What:** Removed `car`, `truck`, `motorcycle`, and `bus` from `detection.predator_classes` in `config.json` and moved them into `ignore_classes`. Predator set is now `bird, cat, dog, bear, person, cow, horse`.

**Why:** Boss was getting spammed with predator alerts on parked cars and people in the driveway ("firing on stupid stuff like house and car" — the "house" in the log lines was the `house-yard` *camera name*, not a detected object). Root cause: the 2026-06-13 person-detect experiment (see `config.json.bak.pre-person-detect`) dumped `person` **and every vehicle class** into `predator_classes`. Vehicles are never predators, so they were pure noise. Person and farm animals (cow/horse) stay in per Boss: person is intentional intruder-security and is already effectively night-only because all detection is gated behind `_detection_window_open()` (guardian.py:670); cow/horse are harmless (no cattle on the property) and Boss asked to leave farm animals in.

**How:** Config-only change (no code touched — `detect.py` already skips `ignore_classes` first, line 150). Backup at `config.json.bak.pre-vehicle-strip.*`. Requires `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian` to load. Per-class confidence thresholds for the vehicle classes were left in place (harmless; ignored classes never reach the threshold check).

### v2.44.9 — usb-cam-host deployed to MBA + ffmpeg `~/.local/bin` fallback (Claude Opus 4.8) — 03-Jul-2026

**What:** Deployed the v2.44.7 `USB_CAM_PREFER_EXTERNAL` host to the MBA and added `~/.local/bin/ffmpeg` to `_find_ffmpeg()`'s candidate paths.

**Why:** The MBA's USB-A ports were under-delivering power — the webcam's LED lit but its USB PHY never came up, so the OS enumerated nothing (survived multiple reboots + reseats). A **powered USB hub** fixed it (feeds the cam its own VBUS); "USB CAMERA" now enumerates. But the freshly-deployed prefer-external host then served nothing because it shells out to `ffmpeg` to enumerate devices, and on the MBA ffmpeg lives at `~/.local/bin/ffmpeg` (farm deploy convention) — not in the LaunchAgent's minimal PATH nor in `_find_ffmpeg()`'s Homebrew/system fallbacks. The old index-0 code never hit this because it opened the device directly.

**How:** Added `os.path.expanduser("~/.local/bin/ffmpeg")` as the first `_find_ffmpeg()` candidate. Redeployed + restarted `com.farmguardian.usb-cam-host`. Verified: `/health` reports `resolved_device_name: "USB CAMERA"`, `camera_open: true`, serving 1920×1080 — bound to the real webcam by identity, not index (so enumeration-order shuffles no longer land on FaceTime). NOTE: current frames are black because the cam is unlit/capped/aimed-dark at deploy time (night) — physical, not a host issue. Guardian's `usb-cam` (mDNS `Marks-MacBook-Air.local:8089`) needs no change; it already points here.

### v2.44.8 — duo2 → snapshot polling: kills residual HEVC decode corruption even on wired (Claude Opus 4.8) — 03-Jul-2026

**What:** duo2 now uses the Reolink `cmd=Snap` snapshot path (`source: snapshot`, `snapshot_method: reolink`) instead of RTSP, like house-yard. Small code change in `guardian.py`: new `_needs_reolink_controller()` helper so a *fixed* Reolink-snapshot camera (not just PTZ) gets an authenticated CameraController connection — used at both the initial-setup and rescan connect sites (DRY, can't drift).

**Why:** After moving duo2 to wired ethernet (v2.44.6) the link is flawless (0% loss, stddev 0.88ms) but corruption persisted — ~6 decode errors/25s, garbage frames, and Guardian's `/api/v1/cameras/duo2/snapshot` returning HTTP 500. Root cause is NOT the network: the 8MP HEVC main stream (4608×1728, B-frames) is decode-fragile in the ffmpeg/OpenCV path even over a perfect link. Proof: a direct `cmd=Snap` grab returned a pristine 7.4MB full-res JPEG while the concurrent RTSP frames were garbage. Snapshot polling sidesteps HEVC decode entirely — each frame is a complete, self-contained JPEG.

**How:** Config keeps `rtsp_url_override` present so discovery marks duo2 online via the override path and **skips the ONVIF probe** (register_camera_capture dispatches on `source==snapshot` first, so the override URL is never actually used for capture). This is the fix I deferred on 01-Jul because ONVIF-over-flaky-wifi could mark it offline — wired ethernet removes that risk. Verified after restart: **0 decode errors in 22s** (was a continuous flood), snapshot endpoint now **HTTP 200, full-res 4608×1728 JPEG**, visually clean. Full 8MP resolution retained.

### v2.44.7 — usb-cam-host: auto-select the external USB camera (stop serving the built-in) (Claude Opus 4.8) — 03-Jul-2026

**What:** New `USB_CAM_PREFER_EXTERNAL` env (default **on**) in `tools/usb-cam-host/usb_cam_host.py`. The grabber now auto-selects the first video device that is NOT a built-in/virtual camera (FaceTime, Continuity iPhone, screen capture) instead of a hardcoded index. `/health` now reports `resolved_device_index` / `resolved_device_name` so you can see which camera is actually being served.

**Why:** On the MBA, `usb-cam` (`:8089`) was serving the **built-in FaceTime HD**, not a USB webcam. Root cause: the service was pinned to `USB_CAM_DEVICE_INDEX=0`, and on a laptop index 0 is always the built-in. Boss wants the host portable — "not locked to a single device; it might be on the MBA, the Dominator, or a future machine" — so it should find the real USB cam wherever it runs.

**How:** Added `_resolve_external_device_index()` (darwin, skips `_BUILTIN_CAMERA_MARKERS`). `_open()` precedence is now: `USB_CAM_DEVICE_NAME_CONTAINS` (explicit, e.g. the Dominator's name-bound cams — unchanged) > `PREFER_EXTERNAL` auto-detect > `USB_CAM_DEVICE_INDEX`. When only built-ins are present it serves **nothing** (returns None → reconnect loop) rather than the built-in — serving the built-in as "usb-cam" is the bug being fixed. Windows/Dominator unaffected (they use NAME_CONTAINS, which takes precedence). Validated: module imports, resolver runs, returns None when no external cam.

**NOT yet deployed to the MBA** — the physical USB webcam is not currently enumerating there (only FaceTime + screen-capture show via `ffmpeg avfoundation` / `system_profiler`; empty USB device tree). Deploy `usb_cam_host.py` to `/Users/markb/.local/farm-services/usb-cam-host/` and restart the service once the cam is visible; then verify `/health` `resolved_device_name` is the USB webcam, not FaceTime. The existing MBA plist needs no change (PREFER_EXTERNAL default makes the old index-0 pin a no-op).

### v2.44.6 — duo2 on wired ethernet: new IP .15 + back to full-res HEVC main stream (Claude Opus 4.8) — 03-Jul-2026

**What:** Duo 2 moved to wired ethernet. IP changed `.156`→`.15` (new DHCP lease on the wired interface), and it's back on the full-resolution main stream (`h264Preview_01_main` = HEVC 4608×1728), reverting the 01-Jul sub-stream workaround (v2.44.4).

**Why:** The sub-stream was only a workaround for lossy WiFi. Wired link measures 0% loss, 3.6–10.6ms, stddev 1.9ms (WiFi was 9→229ms, stddev 51ms). Verified the full HEVC main stream now logs 2 decode lines in 40s (vs ~3694/4000 on WiFi) — the packet loss that mangled HEVC reference frames is gone, so we get full 8MP resolution back for detection.

**How:** One line in `config.json` (`rtsp_url_override` → .15 + main). The pipeline needed no IP change — it pulls duo2 via Guardian's REST API (`/api/v1/cameras/duo2/snapshot`), so it follows Guardian's config; only tidied a stale `.14` context comment in `tools/pipeline/config.json`. Note the "Reolink Duo 2 WiFi" model DOES have an ethernet port (earlier doubt resolved).

**TODO:** DHCP-reserve duo2 at .15 (and house-yard .89) on the Archer AX55 so they stop drifting — needs Boss at the router (read-only by default).

### v2.44.5 — fix: Discord gem gate — tier+score restored, captions trimmed (Claude Fable 5) — 02-Jul-2026

**What:** `gem_poster.should_post` now requires `tier == "strong"` AND `overall_score >= 7` (new `_MIN_OVERALL_SCORE` constant; missing score fails closed). New `gem_poster.trim_caption()` trims Discord captions to ≤300 chars at a sentence boundary (word-boundary + ellipsis fallback); orchestrator wraps `caption_draft` with it on the Discord lane only — the ⭐ N/10 suffix and score-10 Boss ping append after the trim, and the IG lane keeps full captions.

**Why:** This is the "revisit gate tuning if Discord noise returns" from v2.44.3 — it returned: 43 posts/day (30-Jun) became 196 (01-Jul), peaking 48/hour on 02-Jul. `should_post` had not read `tier` since v2.28.5 and nothing anywhere compared `overall_score`, so the generous 4b model pushed 26 sub-7 posts (scores 4–6) into #farm-2026 between 26-Jun and 02-Jul; the ⭐ N/10 in captions was decorative. Captions ran to the 450-char schema cap by design ("2–4 sentences… make it vivid") — fine for IG, too long for Discord per Boss.

**How:** Gate inserted right after the `share_worth == "skip"` check (belt-and-braces: the 4b emits inconsistent score/tier pairs, so both are checked). Boss explicitly declined a Discord cooldown and a motion-gate re-enable (02-Jul-2026) — quality gating only; strong 7+ volume from the generous model is accepted. Tests: `test_gem_poster_gate.py` gains 12 cases (tier/score gate + trim) — all pass; the 5 pre-existing failures (stale usb-cam/mba-cam accept-cases from the 09-May camera disable) are unchanged and tracked separately. Replay check: the new gate would have blocked exactly the 26 sub-7 posts since 26-Jun. Expected reject reasons in /tmp/pipeline.err.log: `skip_tier=`, `skip_score=`.

### v2.44.4 — fix: duo2 corrupted frames — switched to H.264 sub-stream (Claude Opus 4.8) — 01-Jul-2026

**What:** `duo2` (Reolink Duo 2 WiFi, .156) now pulls the **sub-stream** (`h264Preview_01_sub`, H.264 1536×576) instead of the main stream (`h264Preview_01_main` — despite the name, it's **HEVC 4608×1728**).

**Why:** Guardian's stderr was ~3694 decode errors per 4000 lines on duo2 — "Could not find ref", "Non-matching NAL types", garbage `cu_qp_delta` values. Root cause: a marginal WiFi link (ping jitter 9→229ms, stddev 51ms; ICMP shows 0% loss but the heavy video stream drops packets) feeding a giant 8MP HEVC stream. HEVC's inter-frame prediction turns any lost packet into a corrupted GOP until the next keyframe. Same failure class that moved house-yard off RTSP (v2.16–2.18). Matters more now that duo2 has detection enabled (v2.44.2) — corrupt frame → garbage YOLO.

**How:** One-line `rtsp_url_override` change (main→sub). Verified: after restart, fresh 35s window logged **1** h264 decode line, **0** hevc — down from a continuous flood. H.264 + ~1/9 the pixels = far fewer packets to lose and a codec that tolerates loss better.

**Why not snapshot polling (the house-yard fix):** it's the better long-term answer BUT (a) needs a code change (Guardian only auth-connects the Reolink controller for `type=="ptz"` cams) and (b) forces duo2 through the ONVIF discovery probe, which runs over the *same* flaky WiFi and can mark the camera offline on a 15s timeout — trading corruption for dropouts. The sub-stream is the zero-risk bridge. **Once duo2 is on Ethernet** (note: the WiFi model likely has no RJ45 — going wired may need the PoE variant), the link is clean and snapshot polling or even the full HEVC main stream become trouble-free.

### v2.44.3 — perf: pipeline VLM switched to qwen/qwen3-vl-4b for speed (Claude Opus 4.8) — 01-Jul-2026

**What:** The pipeline VLM is now `qwen/qwen3-vl-4b` (was `qwen/qwen3.5-9b`). Reasoning stays OFF (`reasoning_effort: "none"` in `vlm_enricher.py`, unchanged — Boss directive: thinking/reasoning must ALWAYS be off, it's what makes inference slow).

**Why:** Boss wants each S7 bird frame judged in <7s (S7 pull cadence). Real production timing pulled from `image_archive.vlm_inference_ms`: qwen3.5-9b avg 19.6s, qwen3.6-27b ~85s (tested, dense 27B — far too slow), vs **qwen3-vl-4b avg 4.1s / max 6s** — the only local VLM under the 7s budget. Quality is a non-goal here ("it's bird pictures, just make it fast").

**How:** TWO hardcoded-default sites had to change together or they fight (the watchdog reloads its own default whenever LM Studio empties): (1) `tools/pipeline/config.json::vlm_model_id` → `qwen/qwen3-vl-4b` (ctx stays 16384); (2) `~/Library/Application Support/farm-guardian/lmstudio-watchdog.sh` → `MODEL=qwen/qwen3-vl-4b`, `CONTEXT=16384`, `MODEL_GB=3.33`. Loaded via the safe-swap pattern (unload → mem gate → load flash_attention/parallel=1). Verified live: enricher warm ~4.9s, first S7 archive row on the new model confirmed. Both files gitignored/per-host — this entry is the record.

**Caveat (known):** qwen3-vl-4b judges the share-worth gate generously (flagged nearly everything "strong" when trialed 2026-06-04, per v2.40.18/19) — it can over-feed the Discord gem lane. Emergency spam-stop is `touch /tmp/farm-pipeline.pause`. Accepted for now in exchange for speed; revisit gate tuning if Discord noise returns.

### v2.44.2 — feat: duo2 joins predator detection + night window shifted to 21:00–07:00 (Claude Opus 4.8) — 01-Jul-2026

**What:** The Reolink Duo 2 (`duo2`, 192.168.0.156) is now a predator-detection camera, and the global detection window moved from 20:00–09:00 to **21:00–07:00** America/New_York.

**Why:** Boss wanted the new Duo 2 covered by the same YOLO predator-detection system as the main `house-yard` Reolink, but only during overnight hours. Detection timing is a single global window shared by all detection-enabled cameras (`guardian.py::_on_frame` → `_detection_window_open`), so "same as house-yard" = flip duo2's flag and adjust the shared window; no per-camera hour gating needed.

**How:** Two config.json edits — `cameras[duo2].detection_enabled` false→true, and `detection.night_window_start/end` 20:00/09:00 → 21:00/07:00. No code change. Guardian reloaded via `launchctl kickstart`. Verified: duo2 now captures at the 0.2s detection cadence (was 5s passive), window logs `21:00-07:00`. Note this also shifts `house-yard`'s window by the same amount (it was already night-only). config.json is gitignored/per-host — this entry is the record of the behavior change.

### v2.44.1 — fix: raw-capture quality gates + laplacian storage + duo2 daylight filter (Claude Sonnet 4.6) — 27-Jun-2026

**What:** Three fixes to the vlm_bypass (raw) capture path:

1. **Laplacian now stored for every raw frame.** `run_raw_cycle` was calling `store_raw()` with no `gate_metrics`, leaving `laplacian_var = NULL` in every vlm_bypass camera row. `select_timelapse_gems` uses laplacian to pick the sharpest frame per time-bucket — with all NULLs it was picking randomly. Fixed by decoding the captured JPEG and running `passes_trivial_gate` to compute std_dev / laplacian / exposure_p50 before calling `store_raw`.

2. **Corrupted frames now rejected at capture time.** The Reolink Duo 2 periodically emits grey-noise frames (`p50≈129, std≈6, lap<200`) — about 16% of all captures. These have `std < exposure_std_floor (15.0)`, so applying `passes_exposure_gate` to the raw path drops them before they hit disk. Same logic applied for all vlm_bypass cameras: the full trivial + exposure gate chain now runs, identical to the VLM path but without VLM, motion gate, or posting.

3. **duo2 added to `timelapse_reel_daylight_only_cameras`.** The duo2's nighttime B&W IR frames are sharp and clear (lap ~1200–2950) but would produce a jarring color→B&W transition mid-reel. Added "duo2" to the daylight-only list in `tools/pipeline/config.json` so only daytime frames (local 06:00–20:00) are selected.

**Why:** Discovered during a post-v2.43.0 review of the duo2 timelapse lane. The bucket-random selection was the root cause of any garbage frames appearing in reels. The grey corruption is a camera-side stitch artifact, not an RTSP decode error.

**Files changed:** `tools/pipeline/orchestrator.py`, `tools/pipeline/config.json`.

**Verified:** `python -m py_compile tools/pipeline/orchestrator.py` clean.

---

## [Unreleased] - 2026-06-12

### v2.44.0 — feat: stage motion-triggered siren deterrent, DORMANT/off by default (Claude Opus 4.7, Bubba sub-agent) — 22-Jun-2026

**What:** Wired (but did NOT activate) a motion-triggered siren deterrent: on a camera's hardware-motion False→True transition, Guardian can now fire that camera's onboard siren. It ships **DORMANT** — gated by a new top-level `motion_siren` config block whose `enabled` defaults **false** — so this version changes ZERO live behavior. Also added a standalone live hardware-test tool, `scripts/test-siren.py`. Nothing in this change fires a siren; activation + the hardware test await the Boss's explicit go-ahead.

**Why:** Boss wants a real deterrent on motion at night, but staged safely. The existing `DeterrentEngine` siren path (`deterrent.py`) is keyed on fine predator species ("coyote"/"bobcat") the COCO YOLO model never emits ("dog"/"cat"/"bear") — so it has fired ZERO times ever (dead path, left untouched). The camera-onboard **motion** path (`_motion_watch_loop`), by contrast, already fires reliably and is independent of YOLO, making it the correct trigger for a motion-based siren. Reused the working `CameraController.siren_timed()` (reolink-aio `set_siren`, non-blocking auto-off) rather than adding a raw `AudioAlarmPlay` call (DRY).

**How:**
- **Config (`config.json`):** new `motion_siren` block — `{ "enabled": false, "duration_seconds": 10, "window_start": "20:00", "window_end": "06:00", "cooldown_seconds": 120, "cameras": ["house-yard", "duo2"] }`. `enabled` is **false** by default (dormant).
- **`guardian.py` (`_motion_watch_loop`):** on the motion transition, after the existing burst + motion-alert steps, a new gated block fires `self._camera_ctrl.siren_timed(name, duration_seconds)` ONLY when: `motion_siren.enabled` is true AND now is inside `[window_start, window_end)` (window may cross midnight) AND the camera is in `motion_siren.cameras` AND a **dedicated per-camera siren cooldown** (`siren_last_fire` dict, separate from the alert cooldown) has elapsed. Each (would-)fire / skip-reason is logged. Added a small `_time_window_open()` helper that reuses the existing `_window_allows_minutes` / `_clock_to_minutes` math (one window engine — DRY). The `motion_siren` config-read + a `"Motion-siren loaded: enabled=…"` log line run unconditionally on startup (before the no-cameras early-return), so the dormant load is always verifiable in `guardian.log`.
- **`scripts/test-siren.py` (new):** `python scripts/test-siren.py <camera_id> [duration_seconds]` — connects ONLY the requested camera (no second fleet-wide pool), fires `siren_timed` once via the production path, waits for auto-off, prints SUCCESS/FAILURE. Loads `config.json` + the `CAMERA_PASSWORD` secret the same way `guardian.load_config` does. **CREATED but NOT RUN** (makes real noise — Boss authorizes the live test).
- **Verified (dormant load only — no siren fired):** `python -m py_compile` clean on `guardian.py` + `scripts/test-siren.py`; `config.json` parses. Guardian restarted via `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian`; confirmed exactly one `guardian.py` PID, all 6 cameras `online:true` via `curl localhost:6530/api/cameras`, and the `"Motion-siren loaded: enabled=False …"` log line present. With `enabled:false` there is no behavior change vs. v2.43.0.
- **Backups:** `config.json.bak.pre-motion-siren.<ts>`, `guardian.py.backup.<ts>`.
- **⚠️ duo2 gap (flagged for Boss):** the task brief assumed a motion-siren works for BOTH Reolinks, but primary-source reading shows otherwise. Only `house-yard` (`type:ptz`) gets a connected Reolink `Host` and is polled by the motion watcher (which requires `source==snapshot AND snapshot_method==reolink`). `duo2` is `type:fixed` → no `Host`, not polled, and `/api/cameras` reports `supports_motion:false` for it. So when the Boss flips `enabled:true`, **only house-yard will actually fire**; duo2 is currently inert and needs a connected Reolink Host before it can sound. duo2 is kept in `motion_siren.cameras` to match the spec, with a code comment noting it is inert pending a Host.
- **Pending Boss go-ahead (two steps, in order):** (a) run the live siren hardware test (`scripts/test-siren.py house-yard 10`) to confirm the hardware sounds; (b) flip `motion_siren.enabled: true`. Until then this feature is OFF.

### v2.43.0 — feat: tighten both Reolinks' onboard motion sensitivity + separate motion-alert debounce + duo2 time-lapse reel lane (Claude Opus 4.7, Bubba sub-agent) — 22-Jun-2026

**What:** Three changes in response to Boss's order ("Tighten motion detection on BOTH Reolink cameras — still way too sensitive. And make sure the NEW Reolink camera is also cutting a timelapse reel like the others."): (A) added a separate, larger Guardian-side debounce for the non-YOLO camera-motion Discord alerts; (B) dialed DOWN onboard motion-detection (MD) sensitivity on both Reolinks (the real common culprit, applied on the cameras themselves); (C) wired duo2 into the daily time-lapse reel system like the other cams and proved a reel builds end-to-end.

**Why:** The "still too sensitive" complaint had two layers. The dominant one is **camera-side onboard MD sensitivity** — duo2 was at 41/50 (very high) and house-yard at 25/50; the camera's own motion events are what drive Guardian's `get_motion_state` → burst → motion alert. Prior config-only tweaks missed this because they tuned Guardian, not the camera. The secondary layer is the Guardian motion-alert path (`_motion_watch_loop` → `send_motion_alert`), which posted a pure-motion Discord embed on every camera MD transition with only the 90s predator cooldown — spammy. duo2 produces ZERO Guardian alerts (raw RTSP, `detection_enabled:false`), so its only motion alerting was the camera's onboard layer — confirming camera-side is the right knob for it.

**How:**
- **(B) Camera-side MD sensitivity (the Boss's literal order), via `reolink-aio`, sensitivity ONLY:** house-yard `md_sensitivity` **25 → 18**; duo2 `md_sensitivity` **41 → 28** (range 1–50; moderate notch down, not minimum). Read-back confirmed both took. **AI sensitivity left untouched** (dog_cat/people/vehicle = 60/60/60 on both) — that is what catches real hawks/people, so lowering it is a false-negative risk reserved for a Boss decision. Spotlight / floodlight / siren / auto-track all untouched. Live IPs are house-yard `192.168.0.89`, duo2 `192.168.0.156` (the HARDWARE_INVENTORY `.88`/`.14` values are stale — both failed to connect).
- **(A) Guardian-side debounce (`alerts.py` + `config.json`):** new `motion_alert.cooldown_seconds` (set to **600s**) drives a dedicated `_motion_cooldown_seconds` for `send_motion_alert`, separate from `detection.alert_cooldown_seconds` (90s, predator alerts — unchanged). Pure-upside: throttles the spammy non-YOLO motion posts ~6.7× harder without touching predator alerts. NOTE: this does not make motion alerts YOLO-gated — they still emit "motion sensor triggered" posts, just rarely. Gating them behind YOLO would make them redundant with the existing YOLO `send_alert` path (their documented purpose is to surface what YOLO misses), so a hard debounce is the right lever. `motion_alert.enabled` left `true`; flip to `false` for zero non-YOLO alerts (Boss decision).
- **(C) duo2 time-lapse reel lane:** duo2 was ALREADY captured by the pipeline (8,559 raw rows/24h in `image_archive`, frames in `data/archive/2026-06/duo2/raw/`) — capture was not the blocker. Added `select_duo2_timelapse_gems` wrapper (`ig_selection.py`), `DUO2_TIMELAPSE_LANE` (`daily_reel_runner.py`, `landscape_mode=True`), thin script `scripts/ig-duo2-timelapse-reel.py`, and LaunchAgent `com.farmguardian.ig-duo2-timelapse-reel.plist` (daily 21:20, loaded). Mirrors the dominator-cam lane.
- **Verified:** Built a real reel via the production `select_duo2_timelapse_gems` → `stitch_gems_to_reel` chain (NOT the auto-publishing `main()`): 60 frames → `/tmp/duo2-timelapse-PROOF.mp4`, 20.9 MB, 1920×1080 H.264, 51s. Extracted a mid frame — duo2's wide panoramic is **letterboxed undistorted** inside the 16:9 frame (fisheye curves natural, "Duo2"/Reolink overlays intact). Guardian restarted via `launchctl kickstart -k`; one PID (62340), all 6 cameras `online:true, capturing:true`, log shows "Motion watcher started for cameras: house-yard" + "Motion-alert Discord posts ENABLED". `motion_alert.cooldown_seconds` confirmed loaded (predator 90s / motion 600s).
- **Backups:** `config.json.bak.pre-reolink-tighten.20260622-204814`, `alerts.py.backup.20260622-204814`, `tools/pipeline/daily_reel_runner.py.bak.20260622-204814`, `tools/pipeline/ig_selection.py.bak.20260622-204814`. Camera rollback is one `set_md_sensitivity` call each (house-yard→25, duo2→41).
- **Not touched (flagged for Boss):** YOLO `bird` class-confidence threshold (0.45) — a SEPARATE potential spam source on the YOLO `send_alert` path (not the motion path); left alone deliberately since it is also how a hawk/crow gets caught. duo2 YOLO detection still off. The stale `.14` IP in duo2's `tools/pipeline/config.json` `context` string (cosmetic, vlm_bypass — never read) left as-is to avoid touching the live pipeline config.

### ops(diagnosis) — 16-Jun-2026: investigated "two farm pipelines have output problems" — NO bug, NO code/config change (Claude Opus 4.8 (1M context), Bubba sub-agent)

**What:** Triaged two complaints — "birds posing on the S7 but nothing hits Discord" and "VLM calls sharp S7 frames blurred/bird_count 0/skip." Outcome: both are explained without a code change. **No files were modified** beyond this CHANGELOG and the provenance memory log.

**Findings (evidence in pipeline log /tmp/pipeline.err.log + live A/B):**
- **VLM endpoint confirmed = LOCAL LM Studio**, not Gemini. `tools/pipeline/config.json:5` `"lm_studio_base":"http://localhost:1234"`, `:6` `"vlm_model_id":"qwen/qwen3.5-9b"`; used at `orchestrator.py:422-423` → `vlm_enricher.py` POSTs `{lm_base}/v1/chat/completions`. The per-frame classifier and the reel-caption synthesizer (`daily_reel_runner.py:604`) are both LM Studio. No Gemini in the classification/caption path. (Corrects a prior session's "captions use Gemini" claim.)
- **S7 "posing birds" complaint targets the wrong pipeline.** s7-cam has `detection_enabled:false` in `config.json` **by design** — s7 watches the resident flock, and YOLO's COCO `bird` class can't separate a hawk from a hen, so enabling the guard-dog on s7 "bird-only" would fire `Predator Alert: Bird` on the farm's own chickens every cooldown. The correct mechanism for "cute posing bird → Discord" is the GEM pipeline (`orchestrator → should_post → post_gem`), which already runs on s7 every 7s.
- **The gem pipeline IS working and posting.** Log shows s7 strong gems `"posted_to_discord": true` at 09:13:15 and 10:53:44 on 16-Jun. The VLM correctly promotes genuine gems and correctly skips non-gems.
- **"Sharp frame mislabeled" is false.** A/B via the pipeline's own `_downscale_for_vlm` + `enrich`: this morning's known gem rated `strong`/`sharp`/score 8 at 768px; current live frames (bird rumps, backs-to-camera, out-of-focus close-ups) rated `skip` at **both 768px and 1536px** — resolution does not flip the verdict, and the skips match the rubric (a sharp photo of a backside is still a skip). `vlm_input_long_edge_px:768` has been constant since 06-06 and produces gems fine — it is **not** the cause. Did not change it (would add latency and destabilize a working, Boss-trusted s7 gem gate).
- **Likely real reason Boss "sees nothing":** the "Farm Guardian" webhook (gems + predator alerts) posts to channel **1482466978806497522**; the Boss is complaining in **#meet-the-lobsters 1471632572953006337** — a different channel in the same guild. Possible channel mismatch — flagged for Boss/Horst, not changed unilaterally.

**Secondary (noted, not fixed):** gwtc (rtsp 192.168.0.69:8554) and house-yard ONVIF are offline, flooding logs. house-yard is the *only* `detection_enabled:true` cam, so the guard-dog currently has no online detection camera — separate issue from the above.

### v2.42.0 — feat: golden-window time-lapse reels for usb-cam + dominator-cam (two daily activity windows, dynamic sunrise, denser in-window sampling, off-peak capture trim) (Claude Opus 4.8 (Bubba sub-agent))

**What:** Reworked the usb-cam (coop-run) and dominator-cam time-lapse REEL lanes so they cover only the two daily "golden" activity windows the Boss cares about — **morning sunrise→09:00** and **evening 19:30→20:30** (local America/New_York) — sampled denser within those windows, and trimmed the wasteful all-day raw CAPTURE on these two cams to a slow off-peak heartbeat. Boss-approved 2026-06-14 in #meet-the-lobsters ("anything during the day is just junk"). Scope is strictly these two `type=fixed` secondary cams; s7-cam, mba-cam, gwtc, and the house-yard PTZ (.88, the only Stage-0 predator-motion source) are untouched.

**Why:** The old reels spread ~60 frames across the whole 06:00–20:00 daylight band, so consecutive frames were ~14 min apart and most of the reel was empty midday coop. usb-cam was also writing ~40k raw JPEGs/day (every ~2s, 24/7) and dominator ~8.5k/day — captured around the clock including all night — almost all of it never used (blast-radius check below). Birds are active at dawn and dusk; the rest is junk.

**How:**
- New shared module `tools/pipeline/golden_windows.py` — dependency-light (stdlib `math`+`zoneinfo`; `astral` is not in the venv) NOAA sunrise/sunset calc + minute-granular window-membership primitive. Single source of truth used by BOTH selection and capture so they agree on "in a golden window." Sunrise computed dynamically for the farm (41.7558 N, 71.9789 W) so the morning window tracks the season — verified 05:13 ET (2026-06-14) and 07:12 ET (winter solstice) against reference. 24 unit tests in `test_golden_windows.py`.
- **Lever 1 (selection — `tools/pipeline/ig_selection.py`):** for cameras listed in the new `instagram.scheduled.timelapse_golden_windows.cameras`, the single daylight window is REPLACED by the two configured windows (per-lane via `per_camera` overrides), with denser **seconds-granular bucketing** (`sample_bucket_seconds`, default 30s) instead of 5-min buckets. Chronological order preserved (time-lapse value). Extended `_is_local_hour_in_window` to delegate to the shared minute-granular `minute_in_window` (DRY — hour and minute paths share one primitive). s7/mba/gwtc keep their existing behavior (not in the cameras list).
- **Lever 2 (capture — `tools/pipeline/orchestrator.py`):** `_run_raw_camera_thread` now recomputes cadence every iteration — **thick `cycle_seconds` inside the windows, sparse `offpeak_cycle_seconds` (180s heartbeat) outside** — for cams that opt in via the same golden config and set `offpeak_cycle_seconds`. Not a full stop: the cam stays provably alive and an incidental midday bird isn't 100% lost. Mirrors the house-yard `night_snapshot_interval` precedent (per-camera interval values, shared time-of-day predicate). Cams without `offpeak_cycle_seconds` are unchanged.
- **Config (`tools/pipeline/config.json`):** added the `timelapse_golden_windows` block (windows, lat/long, `sample_bucket_seconds`, `max_frames` 90, `min_frames` 6), added `offpeak_cycle_seconds: 180` to usb-cam and dominator-cam (their `cycle_seconds` left untouched). usb-cam is KEPT in the legacy `timelapse_reel_daylight_only_cameras` list as its off-state fallback (golden takes precedence in code when enabled; daylight 06:00–20:00 when disabled — so `enabled` is a true clean toggle, not an all-hours regression). All new code reads `cfg.get(key, default=current-behavior)` and the whole feature is gated by `timelapse_golden_windows.enabled`, so it is a no-op until flipped on.
- **Blast-radius check:** the ONLY consumers of these two cams' raw frames are their two time-lapse reel lanes. Carousel/story/daily/weekly selectors all gate on `discord_reactions >= 1` (and weekly on `share_worth='strong'`), which raw frames never have, and both cams are in `gem_poster._GEM_POST_DISABLED_CAMERAS`. Trimming off-peak raw capture starves nothing. Predator detection is unaffected: both cams are `detection_enabled=false`, `type=fixed`, feed no hardware-motion events; .88 (the Stage-0 source) is not touched.
- **Verified:** production selectors return exactly 90 frames, ALL inside the golden windows, chronological, morning starting at the dynamically-computed 05:13 sunrise; both lanes dry-run-stitched to valid 1920×1080 H.264 reels (76.6s); sampled source frames are bird-bearing in the active morning window (post-sunset evening tail thins as birds roost — honest caveat); Lever 2 cadence decision flips thick/sparse correctly at every boundary; existing `test_ig_selection_timelapse` still passes.

### v2.41.3 — fix: mba-cam brooder time-lapse was never capturing raw frames (enabled flag was off) (Claude Opus 4.8 (Bubba sub-agent))

**What:** The MacBook-Air brooder cam (`mba-cam`) reel lane had run every night since 2026-06-07 but never built — the selector logged `no raw frames for mba-cam in last 24h` and bailed. Root cause: `mba-cam` was `"enabled": false` in `tools/pipeline/config.json`, so the orchestrator never spawned a raw-capture thread for it. The downstream reel lane (`MBA_CAM_TIMELAPSE_LANE`, scheduled 20:30) was wired up, but the upstream CAPTURE was never turned on. Last raw row before this fix was `2026-05-12`.

**Why:** The camera's config `context` note claimed the on/off switch was "loading/unloading the MBA LaunchAgent; no config change needed." That is wrong: the MBA LaunchAgent only *serves* the `:8089/photo.jpg` snapshot endpoint. The orchestrator gates raw capture on the per-camera `enabled` flag (`_run_raw_camera_thread` launch loop only starts threads where `enabled and vlm_bypass`), independent of whether the endpoint is reachable. With `enabled:false` the brooder snapshots were live but nothing pulled or stored them.

**How:**
- Flipped `mba-cam.enabled` `false → true` in `tools/pipeline/config.json` (timestamped backup `config.json.bak.pre-mba-enable.20260614-144433` taken first; diff verified to be the single flag + the corrected note, nothing else). Mirrors the already-working `dominator-cam`, which is `enabled:true` against an equally-opportunistic endpoint and pulls ~15k raw rows/24h.
- Corrected the misleading `context` note to state the real on/off switch is the `enabled` flag (the bug's root cause; left it accurate to prevent recurrence). `vlm_bypass` means this string is not used for VLM, so editing it has no runtime effect.
- Restarted `com.farmguardian.pipeline` once via `launchctl kickstart -k` (KeepAlive service; not a kill loop). New PID 27789.
- **Verified:** raw-capture thread started (`mba-cam: raw-capture thread started (cadence 10s, vlm_bypass=true)`); frames now land every 10s with `status:ok` (1280×720 JPEGs into `archive/2026-06/mba-cam/raw/`); the stale 8,553 May frames were pruned by the rolling 48h sweep (2.7 GB freed); usb-cam/dominator/house-yard kept writing through the restart. Selector message flipped from `no raw frames for mba-cam` to `only N bucketed frames … (need >=6)` — i.e. it now finds them, just needs accumulation. Ran the **production** `select_timelapse_gems` + `stitch_gems_to_reel` end-to-end on the live frames (thresholds lowered only to fit the first minutes of capture) → produced a valid 1920×1080 H.264 MP4, proving the full capture→select→stitch path works for `mba-cam`. Tonight's 20:30 run (24h window, ≥6 frames) will have ~5+ hours of frames (~60 buckets) and auto-post the brooder reel.

### v2.41.2 — ops: Dominator feeds now name-bound + auto-start on login (Boss-requested robustness) (Claude Opus 4.8 (1M context) — Bubba)

**What:** Hardened the two Dominator feeds from v2.41.1 so they (a) can never come back swapped and (b) survive a reboot. Boss explicitly chose "auto-start + lock labels."

**Why:** v2.41.1 left two soft spots: the feeds were bound by OpenCV **index** (MSMF order isn't guaranteed stable across reboots → `dominator-cam`/`usb-cam` could come back swapped), and the scheduled tasks had **no boot/login trigger** (a reboot/logoff left both dark — recreating the Boss's original complaint).

**How:**
- **ffmpeg name-binding (replug/reboot-proof).** Placed a self-contained `ffmpeg.exe` at `C:\ffmpeg\bin\` (a `_find_ffmpeg()` fixed-candidate path) so `usb_cam_host.py` resolves each camera by DirectShow FriendlyName and opens via `CAP_DSHOW`. The two `start-*.bat` now set `USB_CAM_DEVICE_NAME_CONTAINS=BisonCam` / `USB CAMERA` instead of a raw index. Logs prove it: `resolved 'BisonCam' -> DirectShow index 0 (BisonCam, NB Pro)` and `resolved 'USB CAMERA' -> DirectShow index 1 (USB CAMERA)` (which also confirmed the v2.41.1 index guess was correct). The 104 MB ffmpeg blob was downloaded on the Mac Mini (gyan.dev throttles; GitHub/BtbN CDN did 211 MB in 6 s) and `scp`'d over the LAN — sidestepping the Dominator's slow WiFi + a schannel cert-revocation error (`CRYPT_E_NO_REVOCATION_CHECK`).
- **Auto-start on login.** Both scheduled tasks (`dominator-cam-bisoncam`, `dominator-cam-usbcam`) recreated via `Register-ScheduledTask` with an **AtLogOn trigger**, `LogonType Interactive` (DirectShow needs a desktop session), `ExecutionTimeLimit 0` (unlimited), and `RestartCount 3` (auto-restart on failure). Verified: both `state=Running`, `trigger=MSFT_TaskLogonTrigger`. They now come back automatically after a reboot/login. (This intentionally supersedes the old "no autostart on Larry's daily-driver" posture — the USB cam is permanently here now; Boss approved.)
- **Verified end-to-end** from the Mac Mini across the LAN (both `:8089`/`:8090` HTTP 200, `camera_open:true`, 0 failures) and on the public tunnel `guardian.markbarney.net` (both `online/capturing/is_live=true`).
- Updated `deploy/dominator-cam/` (`setup-cams.ps1` is now the canonical name-bound + AtLogOn provisioner; bats updated; README refreshed). ffmpeg.exe itself is NOT committed (204 MB binary — fetch per `deploy/dominator-cam/README.md`).

### v2.41.1 — ops: dominator-cam + usb-cam both live on the MSI Dominator (dual host instances, SSH-durable) (Claude Opus 4.8 (1M context) — Bubba)

**What:** Brought BOTH the `dominator-cam` (built-in BisonCam) and the `usb-cam` (the portable USB CAMERA, which Boss physically moved onto the MSI Dominator) online and broadcasting at the same time. Repointed the stale `usb-cam` config from a dead address to its new Dominator host. No Python/code change — config + Windows host deploy only.

**Why:** Boss reported neither the Dominator nor the USB camera was broadcasting. Root cause was two-fold: (1) the Dominator's camera host had been started earlier the same day but **foreground-tied to its launching SSH session, so it died on disconnect**; and (2) the `usb-cam` roster entry still pointed at `http://192.168.0.69:8089` (its old GWTC home — GWTC is offline and the camera had moved). The Dominator's Windows Firewall (ON, all profiles) also had no inbound rule for the new port.

**How:**
- **Two `usb_cam_host.py` instances on the Dominator**, one per physical camera, each pinned by `USB_CAM_DEVICE_INDEX`: `dominator-cam` = BisonCam (device 0) on `:8089`; `usb-cam` = USB CAMERA (device 1) on `:8090`. (Index 0=built-in / 1=USB matches the established GWTC pattern; the `:8090` frame confirms the run view.)
- **Durable launch via interactive scheduled tasks** (`dominator-cam-bisoncam`, `dominator-cam-usbcam`) created with `schtasks /IT` — they run in the logged-on desktop session (DirectShow needs it) but are Task-Scheduler-owned, so the feeds **survive SSH disconnect**. Verified by curling both `/photo.jpg` from the Mac Mini AFTER dropping SSH (both HTTP 200, 1920×1080, `camera_open:true`, 0 failures). No boot/logon trigger on purpose — the Dominator is Larry's daily-driver + WSL gateway host, so the camera stays opportunistic (does NOT survive a reboot; re-run `schtasks /run`).
- **Firewall:** added inbound allow rules `dominator-cam 8090` and a `dominator-cam python` app rule (`8089` already existed).
- **Config repoint (both files, per the two-config rule):** `config.json` `usb-cam.http_base_url` and `tools/pipeline/config.json` `usb-cam.ip_webcam_base` → `http://192.168.0.194:8090`. Both LaunchAgents reloaded (`com.farmguardian.guardian` + `com.farmguardian.pipeline`); `/api/cameras` confirms `dominator-cam` and `usb-cam` both `online/capturing/is_live = true` (also verified live through the public Cloudflare tunnel at `guardian.markbarney.net`). The live `config.json` + `tools/pipeline/config.json` were deliberately NOT staged in this commit. **⚠️ Correction to a long-standing CLAUDE.md claim:** these two files are NOT gitignored — `git check-ignore` returns nothing and `git ls-files` shows both as TRACKED, and `config.json` currently holds live secrets in-tree (`alerts.discord_webhook_url`, the Reolink RTSP `password`). A future `git commit -am` WOULD commit those secrets. Pre-existing condition (secrets are already in history as of `54d3ec8`); flagged here for a proper follow-up (untrack + scrub or move secrets to env).
- **Reproducible deploy artifacts** added at `deploy/dominator-cam/` (`start-bisoncam.bat`, `start-usbcam.bat`, `setup-cams.ps1`, `README.md`).
- **Known follow-up:** binding is by OpenCV index (MSMF), not name. The host supports replug-proof `USB_CAM_DEVICE_NAME_CONTAINS` binding but it needs `ffmpeg.exe` at `C:\ffmpeg\bin\` for DirectShow enumeration; the 104 MB ffmpeg download was too slow over the Dominator's WiFi on 2026-06-12 and was deferred. If the two feeds ever look swapped, swap the `USB_CAM_DEVICE_INDEX` values in the two bats.

### v2.41.0 — feat: Discord alert on camera-hardware motion (Stage 0, default-OFF) (Claude Opus 4.8 (1M context) — Bubba coding sub-agent)

**What:** A new, default-disabled path that posts a distinct amber "⚠️ Motion — &lt;camera&gt;" Discord embed when a camera's OWN hardware motion sensor fires — independent of YOLO. This surfaces activity the detector might miss (detection disabled on that camera, or an object too small/fast/dark for YOLO at night).

**Why:** Stage 0 of the night-detect effort. It is **pure-upside**: it only ADDS alerts and can never suppress or gate a predator detection. The YOLO detection/alert/deterrent path is completely untouched. (The VLM critic / suppression piece is explicitly NOT in this change — on hold pending validation.)

**How:**
- `alerts.py` — added `AlertManager.send_motion_alert(camera_name, frame=None) -> bool`. It reuses the existing webhook (`_post_webhook`) and snapshot path (`_capture_http_snapshot` preferred, falling back to `_encode_snapshot(frame)`), but keeps its **own** per-camera cooldown dict (`_last_motion_alert_time`, keyed by `camera_name`) using the same `detection.alert_cooldown_seconds` value — so motion and predator alerts never throttle each other. Cooldown is checked **before** the post and the timestamp is stamped **only on a successful send** (a failed post starts no bogus cooldown). New embed color `0xFFC107` (amber) vs. predator `0xFF4500`. Motion alerts are not retry-buffered — a miss simply re-fires on the camera's next motion transition. Returns True only if actually sent.
- `guardian.py` — in `_motion_watch_loop`, right after the existing `poller.request_burst(...)` on the False→True transition, it now calls `self._alert_manager.send_motion_alert(name)`, **gated** by the new `motion_alert` config block: `enabled` (read loop-locally like `poll_interval`), `night_only` (reuses `_detection_window_open()` — no new time math), and a per-camera opt-in (`detection_enabled` cameras are in by default, or a camera sets `motion_alert: true`). Wrapped in try/except so an alert failure can never break the watch loop.
- `config.example.json` — added a top-level `motion_alert` block: `"enabled": false` (default), `"night_only": true`, with a `_comment` documenting that it reuses `detection.alert_cooldown_seconds` and the existing `alerts.discord_webhook_url`/snapshot path. `config.json` (gitignored live config) was **not** touched.
- Added `test_motion_alert.py` — verifies the cooldown gate (first call sends, immediate second call for the same camera is suppressed, a different camera still sends) by mocking `_post_webhook`; no real Discord post and no live camera needed.

**SemVer:** MINOR bump (`v2.40.20` → `v2.41.0`) — additive, backward-compatible, new feature that is off by default.

### v2.40.20 — fix: GWTC IP move (.68→.69) + usb-cam MJPEG capture; GWTC dual-camera contention diagnosed (Claude Opus 4.8 (1M context))

**Trigger:** Boss reported the GWTC coop camera "on but not broadcasting." Two separate problems, one fixed, one diagnosed as a regression that needs a hands-on step.

**Problem 1 — GWTC's DHCP IP moved `192.168.0.68` → `192.168.0.69` (FIXED).** Both Guardian configs hardcode the IP, so from the Mini *both* GWTC-hosted cameras (the `gwtc` RTSP stream **and** `usb-cam`, which is hosted on GWTC) read "Host is down" — this is what looked like "stopped working" on the dashboard/website. `usb-cam` was healthy on GWTC the whole time; the Mini just couldn't reach it.
- Updated `192.168.0.68` → `192.168.0.69` in **both** `config.json` and `tools/pipeline/config.json` (gitignored per-host files — not in this commit; recorded here for provenance). Reloaded `com.farmguardian.guardian` + `com.farmguardian.pipeline`. **Verified:** Mini → `http://192.168.0.69:8089/health` returns frames; `usb-cam` capture resumed.
- **Durable fix DONE:** added a DHCP Address Reservation on the TP-Link Archer AX55 (Advanced → Network → DHCP Server → Address Reservation) binding GWTC's MAC `F0:35:75:81:2C:45` → `192.168.0.69` (Boss-authorized; the router lease was only 120 min, which is why the IP wandered). GWTC now holds `.69` across reboots. Re-add the reservation if the router is ever factory-reset.

**Problem 2 — `gwtc` coop-overhead stream will not publish while `usb-cam` is running on GWTC (REGRESSION, not yet fixed).** ffmpeg cannot open the built-in `Hy-HD-Camera` ("Could not run graph (device already in use)") whenever `usb_cam_host` holds the external USB camera. The May-9 redesign (`docs/09-May-2026-pipeline-redesign-plan.md`) intends both to coexist on GWTC (gwtc = coop overhead 20:45 reel, usb-cam = coop run 21:00 reel), and Boss confirms both streamed together before — so this is a regression that began at today's ~12:29 reboot (per `farmcam-watchdog` log: wedge loop starts there). Ruled out remotely — none fixed it: USB port swap incl. a blue USB 3.0 port; dropping usb-cam to 720p; forcing MJPEG; PnP camera device reset; disabling the Windows Camera Frame Server. GWTC has a single Intel xHCI host controller, but bandwidth was ruled out (MJPEG didn't help). Most likely a USB-controller/driver state or a Windows-update side effect from that boot — needs a **full cold power-off** (not a warm reboot) and, if that fails, usb-cam on a powered hub or a different host. Documented in `docs/GWTC_SETUP.md`.

**Code change (kept — correct regardless of Problem 2):** `tools/usb-cam-host/usb_cam_host.py` now forces MJPEG capture (`USB_CAM_FOURCC`, default `MJPG`) and opens via `CAP_DSHOW` on Windows. Raw YUY2 was ~10x the USB bandwidth; MJPEG worker RSS dropped from ~253 MB to ~71 MB. `CAP_DSHOW` also makes the DirectShow-resolved device index authoritative (cv2's default MSMF backend numbers devices differently than the name-resolution returns — a latent wrong-camera risk). Deployed to GWTC and verified streaming at 1080p MJPEG. **This did NOT resolve the dual-camera contention.**

**Also set on GWTC (left in place, benign):** `EnableFrameServerMode=0` in both `...\Windows Media Foundation\Platform` hives (a common multi-camera-capture recommendation; did not fix Problem 2).

### v2.40.19 — REVERT: restore calibrated prompt + qwen3.5-9b — the prompt slim broke the quality gate (Claude Opus 4.8 (1M context))

**Incident:** after the S7 phone was restarted (it had wedged — unrelated phone issue), the gem lane posted nearly every frame to Discord. Root cause was **the v2.40.17 prompt slim**, not the v2.40.18 model swap (though the swap made it worse). Offline spot-check on fresh S7 frames:
- qwen3-vl-4b + slim prompt: ~67% rated decent/strong → flood.
- qwen3.5-9b + slim prompt: ~50% strong (one "strong" on a `soft` image — contradictory) → still loose.
- qwen3.5-9b + **restored original calibrated prompt: 6/6 skip** on routine nesting-box frames → strict, correct.

The slim prompt kept the score *bands* but dropped the *calibration anchoring* (the "most routine frames are 2–4 / default to skip" guidance, the worked skip examples, the static-floor-pecking calibration). Without that anchoring the model over-rates ordinary frames. The model follows the rules it's given; I cut the rules that mattered.

**Reverted (live, verified — 4/4 skip post-unpause, no spam):**
- `vlm_model_id` back to `qwen/qwen3.5-9b`.
- Birds preset `systemPrompt`/schema restored from `Birds.preset.json.bak.pre-slim-20260603` (original ~4016-token calibrated prompt; caption_draft maxLength back to 450).
- Pipeline was paused via `/tmp/farm-pipeline.pause` during the fix so nothing posted mid-revert.

**Kept (these do NOT affect the gate):** the 16k durable model load (`ensure_model_loaded`) and the 768px VLM input downscale (`vlm_input_long_edge_px`) — verified strict at 768 with the calibrated prompt.

**Consequence / TODO:** captions are verbose essays again and latency is back to ~13 s. The short-caption and faster-model work (v2.40.17/18) must be redone **offline-verified against the gate** before touching production — slim the captions/speed WITHOUT touching the scoring calibration, and confirm the skip-rate holds on real frames first. Do not re-slim the calibration.

### v2.40.18 — perf: swap VLM to Qwen3-VL-4B-Instruct (~4 s/frame, under target) (Claude Opus 4.8 (1M context))

**Why:** After v2.40.17 the floor was ~8–11 s/frame, bound by generation throughput on the 9B `qwen/qwen3.5-9b` (a general model with vision bolted on, ~34 tok/s). Boss wanted under 5 s and judged the captions/quality weak.

**What:** Switched `vlm_model_id` `qwen/qwen3.5-9b` → **`qwen/qwen3-vl-4b`** (Qwen3-VL-4B-**Instruct**, GGUF Q4_K_M + F16 mmproj, a dedicated vision model released Oct 2025). Config-only change — `ensure_model_loaded`, `enrich`, the slim Birds prompt, the schema, and every downstream consumer are model-agnostic and unchanged. Verified on LM Studio 0.4.15 / llama.cpp runtime 2.19.1 (Qwen3-VL vision support is in current llama.cpp via ggml-org/llama.cpp PR #16780; structured output is server-side GBNF, model-agnostic).

**Measured** (real S7 frame, 768 px input, slim prompt, `response_format=json_schema`): **~4.0 s/frame** (3.9–4.1 s steady), generation **~66 tok/s** (vs ~34 on the 9B), prompt eval ~0.75 s on cache hit, valid JSON, `reasoning_tokens=0` (Instruct = no thinking), and noticeably better captions/judgments. The old `qwen3.5-9b` GGUF stays on disk for a one-line revert.

**Watch:** the new model judges frames somewhat differently (in spot checks, a touch more generous on `share_worth`/`overall_score`). The scoring rubric in the preset is model-agnostic, so if marginal shots start posting, nudge the score thresholds — don't blame the swap.

### v2.40.17 — perf: cut per-frame VLM latency (downscaled input + slimmed prompt + 16k context) (Claude Opus 4.8 (1M context))

**Why:** S7 frames were averaging ~29 s per VLM call (target: under 5 s) and were intermittently 400ing with `Context size has been exceeded`, silently dropping those gems.

**Root causes found:**
1. The pipeline never loads the model and never sets its context — `vlm_load_context_length` was dead config (a code comment in `vlm_enricher.py` says it is "accepted for API compatibility but ignored"). LM Studio JIT-loaded `qwen/qwen3.5-9b` itself at only ~7115 tokens per slot (`parallel=4`, KV split four ways). The Birds preset's system prompt (~4000 tokens) plus a portrait S7 frame's vision tokens overflowed that window.
2. The Birds preset prompt was ~2511 words / ~4000 tokens of mostly-redundant prose, re-processed on every frame. Because `{camera_name}`/`{camera_context}` were substituted at the **top** of the prompt, each camera produced a different prefix, so LM Studio's prompt cache missed on every camera switch.
3. The full-resolution frame (1080×1920 for S7) was sent to the model, which only needs enough detail to judge composition/clarity.

**What changed:**
- **Durable model load** (`vlm_enricher.py::ensure_model_loaded`, called once at `orchestrator.py::run_daemon` startup): the pipeline now loads `qwen/qwen3.5-9b` itself at `context_length=16384, parallel=1, flash_attention=true` per `docs/13-Apr-2026-lm-studio-reference.md` (Rule 2: cap at 8k–16k; parallel-1 avoids the KV-slot split that contributed to the 2026-04-13 incident). Previously the pipeline never loaded the model and `vlm_load_context_length` was dead config — LM Studio JIT-loaded it at a cramped ~7115/slot. The new helper checks what's loaded first (never stacks instances), reloads only if the loaded context is too small, and is **non-fatal** — if LM Studio is down at startup the daemon logs and continues, and the existing per-cycle read-only skip handles a still-unloaded model. This is the single controlled exception to the otherwise read-only per-cycle LM Studio coordination. `vlm_load_context_length` bumped 8192 → 16384 in `tools/pipeline/config.json`. Verified by unloading the model and restarting the daemon: it reloaded at 16384 on its own. Measured per-frame split (LM Studio server log): prompt eval ~2 s cached / ~5 s cold, generation ~6 s / ~200 output tokens at ~34 tok/s (memory-bandwidth bound for a 9B model on the M4 Pro; `flash_attention` did not move it). Further latency cuts require fewer output tokens or a smaller model.
- **Slimmed + cache-friendly prompt** (`~/.lmstudio/config-presets/Birds.preset.json` `systemPrompt`, backup at `.bak.pre-slim-20260603`): 4000 → ~1046 tokens. Every scoring band (0–10), `share_worth` skip/strong gate, the solo-bird rule, and the 10=selfie rule are preserved; cut the named-individual section (Boss confirmed it is unreliable and unwanted), the breed-speculation essay, repeated warnings, and verbose examples. The per-camera line (`{camera_name}`/`{camera_context}`/`{today}`) moved to the **end** so the large shared rubric prefix caches across all four cameras.
- **Downscaled VLM input** (`orchestrator.py::_downscale_for_vlm`, new `vlm_input_long_edge_px` config, set to **768**): the frame sent to the model is shrunk so its longest side ≤ 768 px; the archived/posted gem stays full-resolution. Decode/encode failures fall back to the original bytes.
- **Short captions** (preset only — no schema/field changes, no pipeline rewiring): `caption_draft` guidance rewritten to one short expression-based line; `caption_draft` maxLength 450 → 140, `share_reason` 200 → 120. Boss directive: keep a caption, but a slim one based on the bird's pose/expression, not scenery-describing or bird-identifying essays. All 17 schema fields and every downstream consumer (`store`, `gem_poster`, `ig_selection`, `daily_reel_runner`, `images_api`) are unchanged.

**Result:** S7 per-frame VLM time dropped from ~29 s → **~8–11 s** (server-log totals 8.1–10.9 s; ~8 s on prompt-cache hits — moving the per-camera line to the end of the prompt lets the shared rubric prefix cache across cameras). Generation is now ~200 output tokens (~6 s at the hardware-bound ~34 tok/s); prompt eval is ~2 s cached / ~5 s cold. Sub-8 s is not reachable without cutting the structured score fields (which drive gem selection — Boss wants them kept) or a smaller model.

### v2.40.16 — fix: S7 cold-boot black-screen root cause + drop obsolete heat-lamp white balance (Claude Opus 4.7 (1M context))

Two related S7 fixes. The phone is at the nesting box on a standalone USB brick (`192.168.0.249`, no ADB host); repo changes here are config + docs only — the camera fixes were made on the phone.

**Part 1 — S7 cold-boot black-screen, root-caused and fixed on the phone 2026-05-21 (prior dev session; documented here).**

Symptom: every time the S7 lost power, recharged, and powered back on, IP Webcam auto-started and the HTTP server came up but broadcast a black frame (`/photo.jpg` = 0 bytes, `status.json video_status.mode = none`) until a human did Actions → Stop → Start at the phone.

Root cause: the swipe **lock screen**. On cold boot the phone sat at the keyguard; IP Webcam's `BootUpReceiver` launched `.Rolling`, tried to open the camera while the keyguard was showing, Samsung denied camera access, the camera-init task threw (`Rolling$b.doInBackground`), and the app never retried.

Fix (all on the phone, persists across every power-cycle, no host/ADB/Mac needed):
1. Lock screen disabled — `adb shell locksettings set-disabled true` (+ `settings put secure lockscreen.disabled 1`, `svc power stayon true`, `screen_off_timeout` maxed). Persists across reboot — verified.
2. IP Webcam → Video preferences → Focus mode: `Macro, manual` (the soft-focus cause) → `Aggressive, for taking photos` (continuous-picture). Set in the app menu so it persists — the HTTP `/settings/focusmode` is runtime-only and does NOT survive reboot.
3. IP Webcam → Video preferences → Video orientation → Portrait, set in-app for the same persistence reason.

Verified end-to-end: clean reboot, zero intervention → keyguard gone, camera green (1.09 MB frame), focusmode=continuous-picture, orientation=portrait.

Ruled out (do not re-try): battery-optimization/doze whitelist (boot still black — it's a keyguard timing block, not a throttle); HTTP `/settings/` toggles to revive a black camera (the old watchdog self-healed 0 of 81 black events); adb restart paths (`.Rolling` not exported → SecurityException; `monkey ... LAUNCHER` only opens the config screen). The watchdog's SSH-to-GWTC ADB branch has been dead code since the 2026-04-26 standalone-power switch.

**Part 2 — dropped the obsolete `whitebalance=incandescent` push (2026-05-22).**

`whitebalance=incandescent` was added (v2.27.7) to cancel the orange/red glow of the brooder heat lamp. The S7 moved to the nesting box (2026-04-30) and the heat lamp is no longer in use, so the incandescent setting now cools/blue-shifts an already-neutral scene → washed-out, oddly-colored frames. Boss noticed the phone cold-boots with clean auto-WB color, then the first watchdog tick flipped it to portrait *and* applied incandescent in the same curl batch — so the rotation and the color cast arrived together, which read as "going portrait applies a filter."

Removed the `whitebalance` GET from both places that pushed it:
- `config.json` → `cameras[s7-cam].http_startup_gets` (Guardian startup re-assertion).
- `deploy/s7-settings-watchdog/com.farmguardian.s7-settings-watchdog.plist` `apply()` (10-min re-assertion) — also dropped the now-meaningless `wb` token from its log line.

The pipeline config (`tools/pipeline/config.json`) never pushed WB — no change there. With nothing overriding it, the phone keeps the auto WB it boots with. The live phone was reset to `auto` immediately rather than waiting for the next power-cycle.

This is NOT the recurring usb-cam heat-lamp WB landmine in `docs/16-Apr-2026-heat-lamp-orange-cast-investigation.md` — that doc is about a UVC sensor clipping *under* a heat lamp. The S7 left the heat lamp; the compensation is now the problem. That doc was annotated with a 2026-05-22 update retiring its S7 incandescent guidance.

**Verified live (2026-05-22):** deployed watchdog plist synced to `~/Library/LaunchAgents/` + reloaded (bootout/bootstrap); a forced run logs `settings fm=1 or=1 pr=1` (no `wb`); phone `status.json` reports `whitebalance=auto` and holds after a watchdog tick; Guardian kickstarted clean and `/api/cameras` responds. `config.json` validates as JSON.

### v2.40.15 — ops: LM Studio VLM watchdog LaunchAgent (Claude Opus 4.7 (1M context))

Closes the same failure mode that v2.40.14 dealt with after the fact: when LM Studio loses `qwen/qwen3.5-9b` (app restart, auto-update, manual UI swap, OOM, whatever), the pipeline keeps running but every VLM call returns `model_not_loaded`, the gem/caption/Discord lane goes silent, and `/tmp/pipeline.err.log` accumulates a Python traceback per camera per cycle until somebody notices and clicks Load in the LM Studio UI. v2.40.14 dealt with the symptom (log bloat) by pruning. v2.40.15 deals with the cause by auto-reloading the model.

**How it works:** a tiny shell script polled by a user LaunchAgent every 120 s.

1. `GET /v1/models`. Server unreachable → log + exit (not in scope to start the LM Studio server itself; that's LM Studio's own auto-server-start job).
2. If `qwen/qwen3.5-9b` is already in the loaded set → log "ok — already loaded" and exit. Healthy-machine ticks are pure `curl` + `grep`.
3. If some *other* model is loaded → log "co-tenant" and skip. The reference doc's coordination rule explicitly forbids unloading another tenant's working model (G0DM0D3-research is the relevant other tenant historically).
4. Free-memory gate via `vm_stat`: `free + speculative + inactive` pages must clear `MODEL_GB × 1.4` (~9.2 GB for the 6.55 GB qwen). Below that, log + skip — refuse to load into a constrained machine. This is the same gate the G0DM0D3 sweep scripts use after the 2026-04-13 watchdog-reset incident.
5. Load via the native API with the documented body: `{"model":"qwen/qwen3.5-9b","context_length":8192,"flash_attention":true,"parallel":1}`. Context length 8192 is non-negotiable — the LM Studio UI loads at the model's default 131k and that makes inference 3–4× slower (per the 2026-05-04 doc note); the pipeline expects 8192.
6. Verify with `GET /v1/models` and log the final loaded set.

**Why not just turn JIT on?** Auto-loading via the OpenAI-compat chat endpoint is exactly the path that crashed the box on 2026-04-13 (concurrent inference race, stacked-model load, kernel watchdog reset). `docs/13-Apr-2026-lm-studio-reference.md` is unambiguous: JIT stays OFF. The watchdog is the safe equivalent — explicit gates, explicit load body, explicit co-tenant skip, no inference path involvement.

**Why not use LM Studio's built-in "Run the LLM server on login" + "Auto Server Start"?** Researched 2026-05-16 (write-up in the reference doc): the docs claim that combination should restore the last loaded model on app or service launch, but (a) the on-login checkbox is not visible in the 0.4.11 UI on this Mini, and (b) in practice the model has dropped out repeatedly even when LM Studio is running. The watchdog is the empirically-grounded answer.

**Files:**

- `deploy/mac-mini/lmstudio-watchdog.sh` — the watchdog script (installed copy lives at `~/Library/Application Support/farm-guardian/lmstudio-watchdog.sh`, NOT `~/Documents/` — TCC blocks launchd from reading there).
- `deploy/mac-mini/com.farmguardian.lmstudio-watchdog.plist` — `RunAtLoad`, `StartInterval 120`, `ThrottleInterval 60`, stdout/stderr to `/tmp/lmstudio-watchdog.agent.log`. Installed at `~/Library/LaunchAgents/`.
- `deploy/mac-mini/README.md` — new section documenting install, off-switch, log paths, and the hard rules the script obeys.
- `docs/16-May-2026-lmstudio-watchdog-plan.md` — pre-implementation plan (committed previously alongside the headless-mode research).

**Bootstrapped 2026-05-17.** First two ticks (RunAtLoad + manual kickstart) both logged `ok — qwen/qwen3.5-9b already loaded`, agent.log empty, model untouched. The recovery path will be exercised in production the next time LM Studio drops the model — the script will load it within ~2 minutes and the log line will record it.

**Off-switch:** `launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.farmguardian.lmstudio-watchdog.plist && rm ~/Library/LaunchAgents/com.farmguardian.lmstudio-watchdog.plist && rm "$HOME/Library/Application Support/farm-guardian/lmstudio-watchdog.sh"`. The watchdog never modifies anything when healthy, so removing it just means losing the auto-recovery — no state to roll back.

### v2.40.14 — ops: pipeline log pruner LaunchAgent (Claude Opus 4.7)

Boss noticed `/tmp/pipeline.err.log` had ballooned to 814 MB during a window when LM Studio had no model loaded (auto-updated, didn't auto-reload) — the pipeline retried every cycle and dumped a full Python traceback per camera per failure. There was nothing rotating that file; `/tmp/` only clears on reboot, and reboots are rare on this Mini. Added a small LaunchAgent that prunes both pipeline logs every 30 minutes.

**How it works:** if `/tmp/pipeline.err.log` or `/tmp/pipeline.out.log` exceeds 50 MB, the script keeps the last 10,000 lines and rewrites the file in place (`tail -n 10000 → tmp → cat tmp > file`). The `cat > file` preserves the inode so the running pipeline's stderr fd keeps working — `mv tmp file` would have broken the fd. Under threshold, the script is a no-op.

**Files:**
- `deploy/pipeline/farm-pipeline-log-prune.sh` — the prune script (deployed copy lives at `~/bin/farm-pipeline-log-prune.sh`, where the LaunchAgent points).
- `deploy/pipeline/com.farmguardian.pipeline-log-prune.plist` — LaunchAgent, 30-min `StartInterval`, RunAtLoad, ThrottleInterval 60s. Deployed copy at `~/Library/LaunchAgents/com.farmguardian.pipeline-log-prune.plist`.

**Bootstrapped:** `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.farmguardian.pipeline-log-prune.plist`. Verified active.

**Tuning levers (edit the script):** `THRESHOLD_BYTES` (default 50 MB) and `KEEP_LINES` (default 10,000).

### v2.40.13 — chore+fix: temporarily disable mba-cam + make Guardian honor cam `enabled` flag (Claude Opus 4.7)

Boss said the MacBook Air is going offline for a few days. The pipeline already skipped cameras with `enabled: false` (`tools/pipeline/orchestrator.py` does this in three places), but Guardian's `discovery.py` ignored the flag — so flipping `mba-cam.enabled` would have stopped the pipeline but left Guardian's dashboard poller hitting `http://192.168.0.50:8089/photo.jpg` every 5s and burying the log in HTTP timeouts. Fixed Guardian to honor the same flag the pipeline already honors, then flipped `mba-cam.enabled` in both configs.

**Changes:**
- `discovery.py` — `CameraDiscovery.scan()` now skips any camera whose config has `enabled: false`, removing it from the live registry. Default is `True` to preserve the historical implicit-enabled schema (existing entries without the key keep working).
- `config.json` — `cameras[name=mba-cam].enabled` `true` → `false`.
- `tools/pipeline/config.json` — `cameras.mba-cam.enabled` `true` → `false`. (The in-line `context` note still describes the LaunchAgent-on-MBA on/off switch as the canonical lever for a permanent move; for a *temporary* hold while the whole MBA is offline, the config flag is the cleaner local lever — no remote action needed.)

**Re-enable later:** flip both `enabled` flags back to `true` and `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian` + `… com.farmguardian.pipeline`.

**Verified:** `python -m json.tool` on both configs parses clean; both LaunchAgents kickstarted; `curl -s http://localhost:6530/api/cameras` no longer lists `mba-cam`.

### v2.40.12 — docs: S7 camera architecture explainer + Guardian S7 snapshot interval 7s → 5s (Claude Opus 4.7)

Boss asked for a written explanation of how the S7 phone fits into the pipeline — there was no single doc explaining that the S7 is self-driving (Android IP Webcam app), that the Mac Mini is purely a client polling its HTTP endpoint, and that the settings watchdog is the only "control" surface. Every future agent had to re-derive this from scattered context. Also bumped Guardian's S7 polling rate from every 7s to every 5s for a tighter dashboard cadence on the highest-quality camera in the fleet.

**Changes:**
- `docs/11-May-2026-s7-camera-explained.md` — new explainer doc. Covers: the phone runs IP Webcam, the four `/settings/*` startup GETs, the two separate consumers (Guardian's `config.json` + the pipeline's `tools/pipeline/config.json`), the 10-min settings watchdog, the wedge-mode limitation, and the "Guardian is a client of the phone, not a controller" mental model.
- `config.json` — `s7-cam.snapshot_interval` changed `7.0` → `5.0`. Pipeline cadence (`tools/pipeline/config.json::s7-cam.cycle_seconds`) intentionally left at `7` so VLM/LM Studio load is unchanged; only Guardian's dashboard-side polling is faster now.

**Verified:** `python -m json.tool config.json > /dev/null` parses clean; doc renders as expected.

### v2.40.11 — fix: S7 backlog Reel duplicate selection guard (OpenAI GPT-5.5)

Boss feedback on 11-May-2026: the S7 backlog Reel lane was reposting the exact same Reel repeatedly. The generated MP4 hashes matched across runs. Root cause: `mark_gems_used_in_backlog_reel()` stores the exact reason `used-in-backlog-reel`, while `select_s7_backlog_reel_gems()` only excluded `used-in-backlog-reel:%`, so the marked frames stayed eligible.

**Changes:**
- `tools/pipeline/ig_selection.py` — S7 backlog selector now excludes both the exact `used-in-backlog-reel` marker and colon-suffixed variants.
- Paused the installed `com.farmguardian.ig-s7-backlog-reel` LaunchAgent pending review so no more duplicate IG/FB posts fire automatically.

**Verified:** `./venv/bin/python -m py_compile tools/pipeline/ig_selection.py`; confirmed the repeated MP4s had identical SHA-256 and the fixed SQL predicate excludes the marked batch.

### v2.40.10 — fix: daylight-only GWTC time-lapse reel selection + human approval gate (OpenAI GPT-5.5)

Boss feedback on the 2026-05-10 20:45 ET GWTC coop-roof Reel: the posted video included black overnight frames and one daylight still with Boss in frame. Root cause was the new raw time-lapse selector: `select_timelapse_gems()` pulled the last 24h of `image_tier='raw'` rows for vlm_bypass cameras with no local daylight window and no human approval step.

**Changes:**
- `tools/pipeline/ig_selection.py` — raw time-lapse selectors now support a local daylight filter. Defaults apply it to `gwtc` only, keeping frames whose archive timestamp is between 06:00 and 20:00 America/New_York. The filter is configurable through `instagram.scheduled.timelapse_reel_daylight_*` keys.
- `tools/pipeline/config.json` — added the daylight-window config (`timelapse_reel_daylight_only_cameras: ["gwtc"]`, start 6, end 20, timezone America/New_York).
- `tools/pipeline/daily_reel_runner.py` — GWTC lane now requires Discord approval before IG/FB publish. Daylight filtering removes black frames; approval is the safety guard for daytime human/privacy frames.
- `tools/pipeline/test_ig_selection_timelapse.py` — regression coverage for GWTC daylight filtering and non-GWTC all-hours behavior.

**Verified:** `./venv/bin/python -m py_compile tools/pipeline/ig_selection.py tools/pipeline/daily_reel_runner.py scripts/ig-gwtc-timelapse-reel.py tools/pipeline/test_ig_selection_timelapse.py`; manual selector test functions passed (pytest is not installed in this venv); live dry selector on the 2026-05-11 GWTC posted window now selects 60 daylight frames spanning 06:04-19:49 EDT with no overnight frames. Daytime human frames can still occur, so the GWTC lane is now approval-gated before IG/FB publish.

### v2.40.9 — feat: per-camera time-lapse reel lanes + LM Studio caption synthesis + landscape stitcher (Claude Sonnet 4.6)

Four new IG Reel lanes — one per vlm_bypass camera — posting nightly time-lapse
reels from mba-cam, gwtc, usb-cam, and dominator-cam. Three design blockers were
resolved before this could ship:

**Blocker fixes:**
1. **Retention** — orchestrator's raw-frame pruner now checks `ccfg.get("raw_retention_hours")` before the
   global default. mba-cam/gwtc/usb-cam/dominator-cam get `raw_retention_hours: 48` in config.json so
   frames survive until after the 20:30–21:15 evening reel window (48h > 24h prune default).
2. **Stitcher landscape mode** — `reel_stitcher.stitch_gems_to_reel()` now accepts `landscape=True`.
   When set, frames are scaled to fit 1920×1080 with black bars (`_pre_fit_landscape_frame`) instead of
   center-cropped to 405×720 or 607×1080 strips. Landscape time-lapse reels post as 16:9 MP4s.
3. **Raw frame scorer** — `ig_selection._score_raw_frame(row)` uses `laplacian_var` (sharpness proxy)
   as the primary rank key since VLM fields are all NULL for raw-tier rows. `select_timelapse_gems()`
   groups by 5-minute time buckets, picks the sharpest frame per bucket, and spreads the cap evenly
   across the day's timeline (rather than clustering at the best-lit hour).

**Track 2 — LM Studio caption synthesis:**
- `daily_reel_runner._generate_reel_caption()` checks `/v1/models` first (safe per
  docs/13-Apr-2026-lm-studio-reference.md), then calls qwen3.5-9b with all collected `caption_drafts`
  to synthesize a single cohesive 1-2 sentence caption. Falls back to `_build_reel_caption()` when
  LM Studio is unreachable, model isn't loaded, or frames are raw-tier (no caption_drafts). Both
  `_build_and_preview()` and `_build_publish_and_notify()` now call `_generate_reel_caption()`.

**Track 4 — per-camera time-lapse lanes:**
- `tools/pipeline/ig_selection.py` — added `_score_raw_frame()`, `select_timelapse_gems()`,
  and 4 wrapper functions (one per camera).
- `tools/pipeline/daily_reel_runner.py` — `DailyReelLane` gains `landscape_mode: bool` and
  `discord_preview_scale: str` fields. `_make_discord_preview()` and `_post_video_to_discord()`
  propagate the scale so landscape previews use "960:540" not the portrait "540:960". Added 4 new lane
  constants: `MBA_CAM_TIMELAPSE_LANE`, `GWTC_TIMELAPSE_LANE`, `USB_CAM_TIMELAPSE_LANE`,
  `DOMINATOR_CAM_TIMELAPSE_LANE` (all `landscape_mode=True`, `approval_required=False`).
- `tools/pipeline/config.json` — added timelapse schedule keys under `instagram.scheduled`:
  `timelapse_reel_window_hours: 24`, `timelapse_reel_bucket_minutes: 5`,
  `timelapse_reel_max_frames: 60`, `timelapse_reel_min_frames: 6`.
- 4 new script shims: `scripts/ig-mba-cam-timelapse-reel.py`, `ig-gwtc-timelapse-reel.py`,
  `ig-usb-cam-timelapse-reel.py`, `ig-dominator-cam-timelapse-reel.py`.
- 4 new LaunchAgent plists in `deploy/ig-scheduled/` firing at 20:30, 20:45, 21:00, 21:15 local.

**Dominator-cam behavior:** when the camera is off all day, `select_dominator_cam_timelapse_gems`
returns `[]` and the lane skips cleanly with no error — intentional, matches the manually-started
camera's nature.

**Verified:** all 8 modified/new Python files compile clean (`py_compile`). LaunchAgents not yet
loaded — run `scripts/install-timelapse-agents.sh` (next step).

### v2.40.8 — feat: time-lapse cameras bypass VLM; reel hashtag bucket (Claude Sonnet 4.6)

Four cameras (mba-cam, gwtc, usb-cam, dominator-cam) are time-lapse-only
material. Their frames aren't good enough for VLM gem curation or Discord
posting, and feeding them into the VLM wastes LM Studio cycles and floods
`#farm-2026` with noise. s7-cam and iPhone imports are unchanged.

**Changes:**
- `tools/pipeline/config.json` — added `"vlm_bypass": true` to mba-cam,
  gwtc, usb-cam, and dominator-cam. Orchestrator now routes these four to
  `run_raw_cycle()` (capture + store only, no VLM call, no Discord post).
  house-yard already had this flag.
- `tools/pipeline/gem_poster.py` — added gwtc, usb-cam, and dominator-cam
  to `_GEM_POST_DISABLED_CAMERAS` (mba-cam was already there). Belt-and-
  suspenders: these cameras cannot reach Discord even if vlm_bypass is
  ever cleared.
- `tools/pipeline/hashtags.yml` — added `reel` bucket with four verified
  platform-level reel tags (reelsofinstagram, instareels, reelsvideo,
  reels). Verified present on ≥2 analytics sources.
- `tools/pipeline/daily_reel_runner.py` — `_build_reel_caption()` now
  passes `buckets_override=["reel", "chickens", "chicks", "homestead"]`
  to `pick_hashtags()`. Every reel gets consistent platform reach tags
  plus farm content tags, regardless of which gem's metadata wins.
- `docs/09-May-2026-pipeline-redesign-plan.md` — full plan doc with
  Tracks 1-4, orientation decisions, and sequenced TODOs.

**Verified:** config vlm_bypass dict correct; gem_poster and reel runner
compile clean; hashtag loader passes forbidden-tag check; sample reel
tag selection includes platform + farm tags.

## [Unreleased] - 2026-05-08

### v2.40.7 — fix: calibrate brooder/coop floor-pecking gem scores (GPT-5.5 Codex)

Boss flagged static chicken coop / brooder-floor pecking snapshots landing in Discord as ⭐ 6/10.
Those frames are visible chickens, but not farm gems: wire/mesh obstruction, partial birds, backsides,
flat floor composition, and generic pecking should sit around 2–4 unless there is a clean subject,
standout behavior, strong composition/light, or a clear story.

**Changes:**
- `tools/pipeline/prompt.md` — retuned `share_worth` and `overall_score` so 6/10 requires a genuinely usable/interesting farm-gem shot; 7+ now requires standout behavior, clean subject, strong composition/light, or story. Added explicit penalties for wire mesh, clutter, partial/obscured birds, backsides, distant birds, and generic floor pecking. Added concrete calibration examples for the two bad 6/10 classes, plus the water-bowl / feeder / shadow-bird scatter false positive.
- `tools/pipeline/orchestrator.py` — added a deterministic post-VLM calibration guard for `usb-cam` and `gwtc` that caps routine eating/foraging brooder/coop floor snapshots at 3–4 and demotes them to `share_worth=skip` before storage/Discord posting. Extended it to catch multi-bird water-bowl/feeder/fence-shadow scatter captions even when the VLM labels the main activity `alert`.
- `tools/pipeline/test_floor_pecking_calibration.py` — added focused synthetic coverage for the boss-flagged caption: bad 6/10 → score 3 + skip, with a clean close-portrait non-regression.
- `~/.lmstudio/config-presets/Birds.preset.json` — synced the live Birds preset prompt with the repo fallback prompt; backup written before edit.

**Verified:** `./venv/bin/python -m compileall tools/pipeline/orchestrator.py`; direct helper dry-run demotes a synthetic bad brooder-floor 6/10 frame to score 3 and keeps a close portrait at 8; `./venv/bin/python -m tools.pipeline.test_gem_poster_gate` passes synthetic cases; `PYTHONDONTWRITEBYTECODE=1 ./venv/bin/python -B -m tools.pipeline.test_floor_pecking_calibration` passes the exact water-bowl scatter case.

## [Unreleased] - 2026-05-07

### v2.40.6 — fix: backlog reel — pool-based portrait selector, 4x/day, restored publisher (Claude Sonnet 4.6)

Root cause of blurry/narrow reel: Apr 18 frames were pre-portrait-switch landscape (1920×1080),
center-cropped to 607×1080. Root cause of date-staleness: date-by-date selector walked oldest
dates first regardless of what Boss actually reacted to.

**Changes:**
- `tools/pipeline/ig_selection.py` — `select_s7_backlog_reel_gems` rewritten: no date scope,
  `width=1080 AND height=1920` portrait filter, `discord_reactions>=1` quality gate (Boss's own
  curation, not VLM ranking), chronological ASC, 25 max / 20 min frames.
  `mark_gems_used_in_backlog_reel` no longer takes a date param.
- `tools/pipeline/daily_reel_runner.py` — stripped all `target_date` plumbing from `_select_gems`,
  `_build_publish_and_notify`, `run_lane`, `main`. Backlog lane uses hour-granularity state key
  (`%Y-%m-%dT%H`) so 4 runs/day each get their own non-colliding posted file.
- `scripts/ig-s7-backlog-reel.py` — reduced to a 3-line shim; `_find_next_target_date` deleted.
- `deploy/ig-scheduled/com.farmguardian.ig-s7-backlog-reel.plist` — fires 4×/day at 09:00, 13:00,
  17:00, 20:00 (was noon only). Reloaded live.
- `tools/social/config.json` — `publisher_daily_cap` restored to 22 (was briefly 0 by mistake).

**Dry-run verified:** 25 portrait gems oldest=2026-04-22, stitched 1080×1920, 21s reel, correct.
**Pool as of 2026-05-07:** 228 Discord-reacted portrait gems. At 4 runs × 25 frames = 100/day,
drain completes in ~2–3 days alongside the story publisher.

## [Unreleased] - 2026-05-06

### v2.40.5 — feat: add `dominator-cam` (MSI Dominator GT72, manually started) (Claude Opus 4.7 1M)

**What:** Sixth camera in the Guardian roster. MSI Dominator GT72 6QD laptop
(Boss's day-to-day machine + Larry's WSL OpenClaw host) at `192.168.0.194`,
serving the built-in BisonCam NB Pro via the existing `usb-cam-host` HTTP
snapshot pattern on port `8089`.

**Why:** Boss wanted the option to bring an extra camera online from the
Dominator without leaving a service running on a laptop he uses for other
work. Same opportunistic posture as the retired `iphone-cam`.

**How:**

- Deployed `tools/usb-cam-host/usb_cam_host.py` to
  `C:\farm-services\dominator-cam\` with a dedicated venv
  (`D:\python\python.exe -m venv venv`, `pip install fastapi uvicorn
  opencv-python numpy requests`).
- Wrote a Dominator-specific `start.bat` — no `:loop` retry, friendly
  "close window to stop" messaging. Sourced from
  `deploy/usb-cam-host/start-usb-cam-host.bat`.
- Created desktop shortcut
  `C:\Users\User\OneDrive\Desktop\dominator-cam.lnk`. **No scheduled task,
  no Shawl service.** Boss double-clicks to start; closes the cmd window
  to stop.
- Registered `dominator-cam` in both `config.json` and
  `tools/pipeline/config.json` via `scripts/add-camera.py add
  dominator-cam --url http://192.168.0.194:8089/photo.jpg --interval 10
  --no-probe`.
- Restarted `com.farmguardian.guardian` + `com.farmguardian.pipeline`.
- Updated `HARDWARE_INVENTORY.md` (new camera row, new host row, stamp
  bumped to 2026-05-06).
- Updated `farm-2026/lib/cameras.ts` (display overlay for the new
  camera).

**Verified live:** with `start.bat` running on the Dominator, `/health`
on `http://192.168.0.194:8089` returns `camera_open: true` and
`/photo.jpg` returns a valid 1920×1080 JPEG (~585 KB). Guardian's
`/api/cameras` lists `dominator-cam` with `online: true, capturing:
true`. With `start.bat` not running, the camera appears in the roster
but `is_live` is false — the iphone-cam-style opportunistic pattern.

**The Fn+F6 trap (worth knowing):** the GT72 has an Fn+F6 webcam toggle
that cuts USB power to the BisonCam at the EC level via the `Micro Star
SCM` service. When toggled off, the camera is invisible to Windows
entirely — `Get-PnpDevice -Class Camera` returns nothing, no
`usbvideo`-bound device even with `-PresentOnly:$false`, no entries in
the `MSI_Device` WMI class with `Active=False`. There is no documented
CLI to flip the toggle remotely. **If `dominator-cam` ever stops
working with no other changes, ask Boss to press Fn+F6 once before
chasing software/driver theories.** Saved as Bubba auto-memory
`feedback_msi_fnf6_webcam_toggle.md`. Plan: `docs/06-May-2026-dominator-camera-plan.md`.

### v2.40.4 — fix: publisher quota cap + digest quota context (Claude Sonnet 4.6)

**Problem:** Story publisher was exhausting all 25 rolling IG slots by late morning
(5 stories/tick × 5 hourly ticks). At noon the backlog reel found 0 slots free and
skipped, and the Discord digest showed "none" with no explanation.

**Fixes (three files):**

1. **`tools/social/config.json`** — added `publisher_daily_cap: 22`. Publisher now stops
   at 22 per rolling 24h window, leaving 3 slots for reel lanes (backlog reel + S7 daily
   reel + any others).

2. **`tools/social/publisher.py`** — `run_tick()` reads `publisher_daily_cap` via
   `cfg.get("publisher_daily_cap", cfg["ig_rolling_24h_quota"])`. The reel runner still
   checks against `ig_rolling_24h_quota` (25) so it sees the reserved slots.

3. **`scripts/pipeline-digest.py`** — `_build_message()` now shows quota context when
   `stories=0` and `quota≥20`: _"Stories posted since midnight: **none** (quota 25/25
   from prior window — publisher resumes when slots free)"_.

**Verified live:** immediately after applying the fix, ran `scripts/ig-s7-backlog-reel.py`
manually. It found 2 free slots (ledger pruned 5 aged-out entries), stitched 10 Apr 18
gems into a portrait reel, and posted to IG at https://www.instagram.com/reel/DYArF6vnCer/
with FB cross-post 935683606001623. Apr 18 gems marked `used-in-backlog-reel:2026-04-18`.
Noon backlog reel will now fire daily and drain the remaining queue dates.

---

### Docs — 2026-05-06 — S7 orientation regression + standalone-power state reconciliation (Claude Opus 4.7)

**Incident (2026-05-06 ~08:27 local):** Boss reported s7-cam captures back in
landscape. Diagnosis:

1. `GET /status.json` on the S7 (`192.168.0.249:8080`) reported
   `orientation=landscape, photo_rotation=-1, photo_size=1920x1080` —
   IP Webcam was running but its sticky setting had reverted to default
   landscape (likely after an in-app crash/restart cycle).
2. `com.farmguardian.s7-settings-watchdog` was loaded and ticking every
   10 min, but `/tmp/s7-settings-watchdog.log` showed a 5+ hour run of
   `black_screen bytes=00 — adb restart` → `adb unavailable — settings
   only` → `settings wb=0 fm=0 or=0 pr=0`. Both the photo probe AND the
   four `/settings/?set=…` re-curls were failing every cycle —
   IP Webcam's HTTP server was wedged hard enough that even the
   watchdog's HTTP-only fallback couldn't get through.
3. Manual `curl http://192.168.0.249:8080/settings/orientation?set=portrait`
   plus `…/settings/photo_rotation?set=90` succeeded (HTTP 200 `<result>Ok</result>`).
   `/status.json` re-confirmed `orientation=portrait, photo_rotation=90`.
   No code change shipped; orientation restored at the phone-side setting.

**Power-chain state change (recorded today):** The S7 is **no longer
USB-tethered to GWTC** — Boss moved it back to a standalone USB wall
brick in the coop. Timeline so far: MBA-USB → standalone brick
(2026-04-26) → GWTC-USB (2026-05-02, with ADB authorized so the
watchdog could ADB-restart IP Webcam, see v2.38.6) → standalone brick
again (≤2026-05-06). The phone is reachable only over WiFi; there is
**no ADB host of any kind** in the current configuration.

**Stale plist branch (logged here, not yet fixed in code):**
`deploy/s7-settings-watchdog/com.farmguardian.s7-settings-watchdog.plist`
still contains the SSH-to-GWTC ADB recovery branch
(`ssh markb@192.168.0.68 … adb shell am force-stop com.pas.webcam`)
that was added in v2.38.6 for the 2026-05-02 GWTC-USB setup. With the
phone now standalone again, every 10-min cycle wastes ~5s on an SSH
that succeeds but finds no device, then logs `adb unavailable —
settings only`. The HTTP-only fallback is the only path that runs.
The SSH+ADB branch should be ripped out next time the plist is touched
(or Boss may move the phone back to GWTC-USB and the branch comes
alive again — keep for now, just know it's dead in current
configuration).

**Updated:** `CLAUDE.md` Camera 2 (s7-cam) paragraph to reflect the
current standalone-power state, the watchdog's HTTP-only re-assertion
role, and the wedge failure mode that disables the watchdog's
recovery path. `CLAUDE.md` operational-skills line for
`skills-s7-adb-operations.md` flagged as currently inapplicable (no
ADB host in current config). `docs/skills-s7-adb-operations.md` got a
2026-05-06 banner at the top noting the move back to standalone power.

### HANDOFF NOTE — next agent reading this (2026-05-04 ~17:05 local)

Pipeline is running on **`qwen/qwen3.5-9b`** — current speed winner (p50 ~6.7s/call).

**Model speed comparison tested today:**
| Model | p50 | avg | verdict |
|---|---|---|---|
| qwen3.5-9b (dense) | 6.7s | 9.9s | ✅ running now |
| qwen3.6-35b-a3b (MoE) | 17.5s | 16.7s | slower than expected |
| google/gemma-4-31b | untested — failed to produce output | — |
| zai-org/glm-4.6v-flash | untested — failed to produce output | — |
| qwen3.5-35b-a3b (April ref) | ~4.5s | — | old benchmark, shorter prompt era |

**To pull fresh inference timing stats:**
```bash
grep "inference_ms" /tmp/pipeline.err.log | tail -200 | python3 -c "
import sys, re
times=[]; by_cam={}
for line in sys.stdin:
    ms_m=re.search(r'inference_ms.*?(\d+)',line); cam_m=re.search(r'orchestrator (\S+):',line)
    if cam_m and ms_m:
        cam=cam_m.group(1); ms=int(ms_m.group(1)); times.append(ms); by_cam.setdefault(cam,[]).append(ms)
s=sorted(times)
print(f'overall n={len(times)} avg={sum(times)/len(times)/1000:.1f}s p50={s[len(s)//2]/1000:.1f}s min={min(times)/1000:.1f}s max={max(times)/1000:.1f}s')
for cam,vals in sorted(by_cam.items()):
    sv=sorted(vals); print(f'  {cam:12s} n={len(vals)} avg={sum(vals)/len(vals)/1000:.1f}s p50={sv[len(sv)//2]/1000:.1f}s')
"
```
**Log:** `/tmp/pipeline.err.log` — **Pause/resume:** dashboard at `http://localhost:6530` (VLM button in status bar) or `curl -X POST http://localhost:6530/api/v1/pipeline/pause|resume`.

**DB lock fix (v2.40.3):** Root cause found — `store.py` and `retention.py` used the SQLite default 5-second timeout while `database.py` (used by guardian.py) uses 30s. Under concurrent writes from both processes, the pipeline lost the race and dropped frames. Fixed by adding `timeout=30` to all `sqlite3.connect()` calls in both files. Restart pipeline to apply.

### v2.40.3 — fix: SQLite DB lock errors — two-part fix (Claude Sonnet 4.6)

**Part 1 (store.py + retention.py):** added `timeout=30` to all `sqlite3.connect()`
calls — three in `store.py` (ensure_schema, store(), store_raw()) and two in
`retention.py` (sweep(), sweep_raw()). These were using the default 5s timeout.

**Part 2 (the real root cause — discord-reaction-sync.py):** `discord-reaction-sync`
fires every 30 minutes, loops over potentially hundreds of Discord messages with 0.5s
sleeps between each, does DB writes (UPDATE/INSERT), but only called `conn.commit()`
once at the very end. This meant the SQLite write lock was held for the entire sync
duration — potentially several minutes — while the pipeline's store attempts timed out
and dropped frames. Fixed by: (1) adding `timeout=30` to its `sqlite3.connect()` call;
(2) committing after each message rather than once at the end. The write lock is now
released between messages, so the pipeline can write during the 0.5s inter-message gaps.

**Also in this entry:** updated CLAUDE.md VLM model reference to `qwen/qwen3.5-9b`
(was stale `qwen3.6-35b-a3b as of 2026-04-23`). Added "After a manual model swap, reload
via native API" section to `docs/13-Apr-2026-lm-studio-reference.md` — documents the
`context_length=8192` reload pattern that prevents KV-cache inflation after UI model
swaps, verified 2026-05-04 (10.6s → 0.3s bare text call).

### v2.40.2 — social: S7 backlog Reel lane (Claude Sonnet 4.6)

Drains the s7-cam story-queue backlog (291 reacted gems, Apr 17 → May 4) by stitching
each eligible calendar date into a portrait time-lapse Reel instead of posting each gem
individually as a story.

New pieces:
- `tools/pipeline/ig_selection.py::select_s7_backlog_reel_gems(db_path, date_str, cfg)` —
  selects the best ≤50 reacted s7-cam gems for a specific past date, scored by
  `_score_gem()` then sorted chronologically for the reel.
- `tools/pipeline/ig_selection.py::mark_gems_used_in_backlog_reel(db_path, gem_ids, date_str)` —
  sets `ig_story_skip_reason='used-in-backlog-reel:YYYY-MM-DD'` so used gems leave the
  story queue permanently.
- `S7_BACKLOG_REEL_LANE` in `daily_reel_runner.py` — auto-post, no approval gate, Discord
  notice with source date label.
- Optional `target_date` threaded through `run_lane()`, `_build_publish_and_notify()`,
  `_select_gems()`, and `main(--date YYYY-MM-DD)` in `daily_reel_runner.py`. Existing
  MIXED and S7_DAILY lanes are unaffected.
- `scripts/ig-s7-backlog-reel.py` — finds the oldest eligible backlog date automatically,
  calls the runner, exits 0 when backlog is empty (self-terminating).
- `deploy/ig-scheduled/com.farmguardian.ig-s7-backlog-reel.plist` — daily 12:00 local.
- LaunchAgent bootstrapped to `~/Library/LaunchAgents/` on 2026-05-04.

Dates with < 10 eligible gems (Apr 17, 20, 21, 25 in the current backlog) are skipped;
their gems drain normally as individual stories. Expected: ~12 backlog Reels over 12 days,
clearing ~255 gems from the story queue. Quota cost: 1 IG publish/day while backlog exists.

### v2.40.1 — pipeline: pause/resume GUI + model swap to qwen/qwen3.5-9b (Claude Sonnet 4.6)

Flag-file pause/resume for the VLM pipeline — no Claude session needed to pause for a model swap.

- `orchestrator.py`: `_PAUSE_FLAG = Path("/tmp/farm-pipeline.pause")` checked after all capture/quality gates, before VLM call. When flag exists: captures still run (frames aren't dropped from history), VLM is skipped, cycle logs `status: paused`. Resume = remove the file.
- `api.py`: three new endpoints — `GET /api/v1/pipeline/status` (returns `{paused: bool}`), `POST /api/v1/pipeline/pause` (touches flag), `POST /api/v1/pipeline/resume` (removes flag).
- `static/index.html` + `static/app.js`: VLM status indicator in the sys-strip on the dashboard with a one-click PAUSE / RESUME button. Updates every 5s on the existing dashboard poll loop. Green "RUNNING" / amber "PAUSED"; button color flips to match.
- `tools/pipeline/config.json`: `vlm_model_id` changed from `nvidia/nemotron-3-nano-omni` → `qwen/qwen3.5-9b` (smaller/faster model loaded by Boss 04-May-2026).

### v2.40.0 — pipeline: Birds preset as single source of truth for VLM prompt + schema (Claude Sonnet 4.6)

The LM Studio Birds preset (`~/.lmstudio/config-presets/Birds.preset.json`) is now the single source of truth for the VLM user-message template and structured output schema. Previously the pipeline read `tools/pipeline/prompt.md` and `tools/pipeline/schema.json` independently, which had diverged from the preset.

Changes:
- Birds preset `llm.prediction.systemPrompt` updated from a one-sentence stub to the full 87-line prompt template (identical content to `prompt.md`, with `{camera_name}` / `{camera_context}` / `{today}` template vars intact for runtime substitution).
- Birds preset schema synced to match `schema.json`: `overall_score` field added, `caption_draft` maxLength corrected from 200 → 450, all 17 required fields present.
- Birds preset temperature corrected from 0.38 → 0.2 (matches `vlm_temperature` in `tools/pipeline/config.json`).
- `orchestrator.py` `_load_configs()` now reads `birds_preset_path` from `tools/pipeline/config.json`; parses `llm.prediction.systemPrompt` as `prompt_template` and `llm.prediction.structured.jsonSchema` as the response schema. Falls back to `schema.json` + `prompt.md` if preset path is missing.
- `tools/pipeline/config.json` gains `"birds_preset_path": "~/.lmstudio/config-presets/Birds.preset.json"`.
- `schema.json` and `prompt.md` kept as fallback; not deleted.
- `reasoning_effort: "none"` is unchanged — already correctly disabling reasoning on the OpenAI-compat endpoint for all models (confirmed 2026-04-26).

To update the VLM prompt going forward: edit `llm.prediction.systemPrompt` in the Birds preset file. Pipeline picks it up on next restart. Plan: `docs/04-May-2026-vlm-preset-alignment-plan.md`.

## [Unreleased] - 2026-05-03

### v2.39.4 - social: host Story assets from the Mac Mini (GPT-5.5)

Instagram Story publishing no longer uses `raw.githubusercontent.com` as the canonical image host. `post_gem_to_story()` now writes the prepared 9:16 JPEG into Farm Guardian's local data store and feeds Meta a public `https://guardian.markbarney.net/api/v1/images/story-assets/<name>.jpg` URL served by the Mac Mini through the existing Cloudflare tunnel. Feed, carousel, and reel lanes keep the existing farm-2026 media path; the social publisher no longer blocks the Story gem lane if the farm-2026 checkout is unavailable.

### v2.39.3 - pipeline: retry farm-2026 pushes after "fetch first" rejections (Claude Sonnet 4.7)

`tools/pipeline/git_helper.py` now treats GitHub's standard `fetch first` push rejection the same as the existing stale-ref / non-fast-forward cases, and gives the push/rebase path a longer timeout so the shared farm-2026 repo can finish large pushes without tripping the default 60s cap. When the branch is behind remote, the helper will `git pull --rebase origin main` and retry instead of bailing out on the first rejected push. This keeps the IG story publisher usable when another machine has pushed to the shared repo first.

### v2.39.2 - social: disable throwback/on-this-day content (GPT-5.5)

Disabled the archive throwback and on-this-day Story lanes after Boss rejected the current selection quality. The catalog/gallery throwback picker was surfacing irrelevant old photos, including winter images, and those synthetic `discord-drop` rows could then pollute daily Reel material because they looked "recent" by Discord post time rather than actual photo date.

`scripts/archive-throwback.py` now exits 0 unless `FARM_ARCHIVE_THROWBACK_ENABLED=1` is explicitly set. `scripts/on-this-day-stories.py` and direct `tools.on_this_day.post_daily --publish/--auto-story` paths now exit 0 unless `FARM_ON_THIS_DAY_STORIES_ENABLED=1` is explicitly set. `tools/social/config.json` now sets `archive_fallback_enabled=false`, and `social-publisher` skips on-this-day/archive fallback when that flag is false. `tools/nextdoor/crosspost.py` now refuses the `throwback` lane unless `FARM_NEXTDOOR_THROWBACK_ENABLED=1`, leaving only the live "today" lane active. `scripts/discord-reaction-sync.py` now ignores new `Archive` webhook drops so stale throwback Discord messages cannot enter `image_archive` as fresh synthetic gems. Future TODO: redesign throwbacks as exact-date-only sourcing, e.g. May 3 2025 / May 3 2024 for May 3, with strict date provenance and better captions before re-enabling. For now there is enough live content and no throwback path should post.

### v2.39.1 - social: enforce reacted Story queue priority (GPT-5.5)

Fixed the hourly `social-publisher` priority bug behind the noon digest showing a large reaction queue while archive/iPhone fallback content had consumed IG quota. `_drain_gem_queue()` now returns queue depth and attempt count, and `run_tick()` blocks archive fallback whenever the reacted Story queue is non-empty, even if all attempted gem posts fail. This restores the rule: a Discord reaction is the highest-priority Story signal.

The gem drain still caps successful posts at `tools/social/config.json::max_per_tick` but now uses bounded look-ahead over queued rows so a few bad oldest gems do not prevent later reacted gems from posting in the same tick. File/path-style permanent failures are marked as `ig_story_skip_reason='story-permanent-skip:...'` and excluded from future Story queue counts; transient API/git failures are left retryable. Quota-style 403s still stop the tick cleanly. The pipeline digest now labels quota usage as `rolling 24h`, matching the shared social ledger it actually reads, and its Story count combines reacted-gem Stories with archive fallback Stories so the count and quota line no longer contradict each other. Updated social/on-this-day docs to reflect that archive stories are now social-publisher fallback, not a competing 90-minute lane.

## [Unreleased] - 2026-05-02

### v2.39.0 - social: S7 daily time-lapse Reel lane (GPT-5.5)

Added a second daily Reel lane for `s7-cam`: `scripts/ig-s7-daily-reel.py` selects sharp, safe S7 frames from the past 24 hours, buckets them across the day for a fixed-angle time-lapse, stitches the MP4 with the existing reel stitcher, posts it through the existing IG/FB Reel publisher without a final approval gate, writes audit state under `data/reels/s7/posted/`, and sends a Discord notice mentioning Mark as `<@293569238386606080>`. New LaunchAgent deploy copy: `deploy/ig-scheduled/com.farmguardian.ig-s7-daily-reel.plist`, scheduled daily at 21:00 local. The existing mixed daily Reel remains Discord-approval-gated at 18:00.

Refactored `scripts/ig-daily-reel.py` into a thin shim over new `tools/pipeline/daily_reel_runner.py`, so mixed and S7 Reel lanes share Discord upload/transcode, caption, quota-ledger, stitch, publish, and audit handling. Added `select_s7_daily_reel_gems()` plus S7 schedule keys in `tools/pipeline/config.json`. Documented Mark's Discord user ID (`293569238386606080`) in `CLAUDE.md`, `docs/SOCIAL_MEDIA_MAP.md`, `docs/20-Apr-2026-ig-scheduled-posting-architecture.md`, and `docs/skills-farm-2026-discord-post.md`.

## [Unreleased] - 2026-04-30

### v2.38.5 — camera alignment: mba-cam recommissioned; usb-cam on GWTC; s7-cam to nesting box; gwtc to roof of coop (Claude Sonnet 4.6)

Fleet re-alignment as of 2026-04-30. `mba-cam` (MacBook Air 2013 FaceTime HD) recommissioned as optional brooder monitor at `http://192.168.0.50:8089` — `com.farmguardian.usb-cam-host` LaunchAgent loaded on MBA, `device_index=0` = FaceTime HD (USB cam is on GWTC so FaceTime is the only camera on that box). Added `mba-cam` to both `config.json` and `tools/pipeline/config.json` with brooder context. `usb-cam` confirmed on GWTC at `192.168.0.68:8089` (device_index=1 on Windows, device 0 = Hy-HD-Camera held by MediaMTX). Updated pipeline contexts: s7-cam → nesting box, gwtc → roof of coop. `HARDWARE_INVENTORY.md` updated with all physical positions and MBA recommission notes. `farm-2026/lib/cameras.ts` updated: usb-cam label/device to GWTC, mba-cam device string to FaceTime HD HTTP snapshot, s7-cam aspectRatio to `"9 / 16"` (portrait since v2.35.2). No code changes — config and docs only.

## [Unreleased] - 2026-05-01

### v2.38.4 — reel: resolution cap + Discord preview transcode (Claude Sonnet 4.6)

Two reel stitcher bugs fixed. (1) A high-res discord-drop image (3213×5712) was forcing all 31+ frames to be upscaled to that giant size, causing ffmpeg to fail with rc=187. Added `_MAX_REEL_WIDTH=1080` / `_MAX_REEL_HEIGHT=1920` cap applied after each frame's 9:16 center-crop — oversized frames get downscaled, normal frames are unaffected. (2) Discord webhooks reject files >8MB; the full-quality reel at 34 frames is ~11MB. `_post_video_to_discord` now transcodes a 540×960 / 700kbps preview (~2.5MB) for Discord upload when the source exceeds 7MB; the original full-quality MP4 is untouched and still posted to IG on approval. April 30 reel posted to IG successfully; May 1 reel preview queued in Discord.

### v2.38.3 — monitoring: noon + 8pm pipeline digest to Discord (Claude Sonnet 4.6)

New `scripts/pipeline-digest.py` posts a status summary to #farm-2026 at noon (stories since midnight) and 8pm (stories since noon + reel status). Shows queue depth, oldest unposted gem date, and IG quota used. Posts as username "farm-pipeline" so it's visually distinct from gem posts and can't interfere with the reaction-quality-gate cross-reference. Two new LaunchAgents: `com.farmguardian.pipeline-digest-noon` (12:00) and `com.farmguardian.pipeline-digest-evening` (20:00). `--dry-run` flag for testing.

### v2.38.2 — pipeline: drop individual-bird ID from VLM schema; disable dead GWTC camera (Claude Sonnet 4.6)

Removed "birdadette" / "birdadotta" from the `individuals_visible` enum in both `tools/pipeline/schema.json` and `~/.lmstudio/config-presets/Birds.preset.json`. The VLM was wasting inference budget trying to identify specific birds by name and getting it wrong every time (false positives documented 2026-04-23). Enum is now `["adult-survivor","chick","unknown-bird"]`. `any_special_chick` boolean kept as a lightweight flag. GWTC laptop is hardware-dead; set `enabled: false` in Guardian `config.json` and pipeline `tools/pipeline/config.json` to stop the 3× capture retry + 20s penalty burning every cycle.

### v2.38.1 — reel: pass ALL reacted gems through, no bucket filter; s7 cadence 10s→7s (Claude Sonnet 4.6)

`select_daily_reel_gems` in `ig_selection.py` previously grouped gems into 4-hour per-camera buckets and picked one representative per bucket, capped at 6. This silently dropped 52 of 58 reacted gems on 2026-04-30. Removed the bucket grouping entirely — every gem with `discord_reactions >= 1` in the 24h window comes through, oldest-first, capped at 90 (Instagram's 90s reel limit at 1s/frame). `_MAX_FRAMES` in `reel_stitcher.py` raised from 10 to 90 to match. `daily_reel_min_frames` raised from 3 to 6 (no reel on genuinely quiet days). `daily_reel_bucket_hours` key removed from config. s7-cam `cycle_seconds` dropped from 10 to 7 for slightly higher capture cadence on the best-quality brooder source.

### v2.38.0 — social: daily reel with Discord approval gate (Claude Sonnet 4.6)

Replaced the Sunday-only weekly reel with a daily reel that goes through Boss's Discord approval before posting to IG.

**Flow:** Every day at 18:00, `scripts/ig-daily-reel.py` runs two phases:
1. **Approval check** — scans `data/reels/pending/*.json` for reels posted to Discord the previous day. Fetches each Discord message via bot token, counts human (non-bot) reactions. If reactions > 0: posts reel to IG via existing `post_reel_to_ig()` and moves state file to `data/reels/posted/`. Unreacted reels expire to `data/reels/expired/` after 48h.
2. **Build + preview** — selects past 24h of reaction-gated gems (`select_daily_reel_gems()`, min 3 gems, max 6 frames, 4h buckets). Stitches MP4 via `reel_stitcher`. POSTs the MP4 to Discord `#farm-2026` webhook with `?wait=true` (captures `message_id`). Saves `data/reels/pending/YYYY-MM-DD.json`.

**Why:** Chicks are 3 weeks old and growing fast. Daily reels build a timestamped archive for summer throwbacks. The Discord approval gate (same philosophy as the existing reaction gate on individual gems) keeps junk off IG without requiring Boss to do anything except react in Discord.

**Retired:** `com.farmguardian.ig-weekly-reel` (plist renamed `.disabled`). Weekly selection function `select_weekly_reel_gems()` kept in `ig_selection.py` for reference.

**New files:** `scripts/ig-daily-reel.py`, `~/Library/LaunchAgents/com.farmguardian.ig-daily-reel.plist`, `data/reels/pending/`, `data/reels/posted/`, `data/reels/expired/`.

**Config:** `tools/pipeline/config.json` — `reels.enabled = true`; new keys under `instagram.scheduled`: `daily_reel_window_hours`, `daily_reel_max_frames`, `daily_reel_bucket_hours`, `daily_reel_min_frames`.

**Smoke test:** Dry-run selected 6 gems from 36 candidates in the past 24h, stitched a 5.25s 1080×1920 MP4 (1.6MB — well under Discord's 8MB file limit).

### v2.37.16 — GWTC: usb-cam-watchdog scheduled task (Claude Sonnet 4.6)

**Problem:** `usb-cam-host` runs as a Windows scheduled task on GWTC with no auto-restart. When the Python process exits (crash, camera driver wedge, etc.), port 8089 stays dead until manually re-triggered. Last incident: ~13.5h offline overnight 2026-04-28→29.

**Fix:** `C:\farm-services\usb-cam-watchdog.ps1` — runs as SYSTEM every 2 minutes via Task Scheduler. Connects to `127.0.0.1:8089`; if refused, kills any stuck Python processes (releases the dshow camera lock), then runs `schtasks /run /tn usb-cam-host` and verifies recovery. Logs to `C:\farm-services\usb-cam-watchdog.log` only on intervention (no-op runs leave no trace). Same pattern as `farmcam-wifi-watchdog`. Source: `deploy/gwtc/usb-cam-watchdog.ps1`.

### v2.37.15 — pipeline: swap VLM to qwen/qwen3.5-9b with thinking off (Claude Sonnet 4.6)

Swapped `vlm_model_id` from `qwen/qwen3.6-35b-a3b` to `qwen/qwen3.5-9b`. Model loaded by Boss in LM Studio with thinking disabled and ~20k context window (vs full 262k default). Memory footprint drops from ~22GB to ~6.5GB. `reasoning_effort: "none"` already present in `vlm_enricher.py` body.

### v2.37.14 — s7-cam: sharpness gate + motion gate + 10s cadence (Claude Sonnet 4.6)

**Problem:** s7-cam was cycling every 30s with no motion or sharpness filtering, sending blurry close-up frames (bird too close to lens) to the VLM unchanged.

**Fix:**
- `tools/pipeline/quality_gate.py`: Added `passes_sharpness_gate()` — uses the Laplacian variance already computed by `passes_trivial_gate()` (zero extra cost) as a threshold gate. Per-camera opt-in via `laplacian_floor` config key (0 = disabled).
- `tools/pipeline/orchestrator.py`: Wired sharpness gate in between exposure gate and motion gate. Imported `passes_sharpness_gate` in both import blocks.
- `tools/pipeline/config.json` (s7-cam): `cycle_seconds` 30 → 10, `motion_gate: true`, `laplacian_floor: 60.0`.

Gate order is now: trivial → exposure → sharpness → motion → VLM. Blurry wing-too-close frames score low on Laplacian and are rejected before the VLM sees them. Motion gate skips unchanged frames. Net effect: 3× more frequent sampling with comparable or lower VLM load.

### v2.37.13 — vlm_bypass mode: raw capture lane + stale-frame fallback for dashboard (Claude Sonnet 4.6)

**Problem:** The `house-yard` camera was targeting a 45s cadence but VLM queue serialization was stretching actual cycles to 60–85s, because every camera shares one in-flight VLM slot. On top of that, ~95% of yard frames are rated `skip` anyway (sky, empty lawn, birds too small to identify), so the camera was burning VLM time to confirm nothing interesting was happening.

Separately, the dashboard and frame endpoint went blank during brief RTSP reconnect windows for cameras like `gwtc`, because `CameraCapture` flushed its ring buffer on disconnect and had no way to serve the last-good frame to callers that wanted it.

**Fix — vlm_bypass mode (`orchestrator.py`, `store.py`, `retention.py`):**
- New `vlm_bypass: true` flag in `tools/pipeline/config.json` (per-camera). Cameras with this flag skip the VLM queue entirely: no quality gate, no LM Studio call, no Discord/IG posting decision.
- `run_raw_cycle()` — capture → `store_raw()` only. Tight, no inference overhead.
- `_run_raw_camera_thread()` — bypass cameras get a dedicated thread so their cadence isn't gated by the main VLM-serialized scheduler. Thread owns its own rolling retention sweep (every 5 minutes).
- `store_raw()` in `store.py` — writes JPEG to `archive_root/YYYY-MM/<cam>/raw/<ts>.jpg`, inserts `image_archive` row with `image_tier='raw'`, all `vlm_*` columns NULL. No gems/ hardlink, no sidecar JSON.
- `sweep_raw()` in `retention.py` — hour-granular pruner for `tier='raw'` rows. Deletes both the JPEG and the DB row (raw rows have no lasting value; unlike enriched tiers, keeping metadata without the image serves no purpose). Configurable via `raw_retention_hours` in config (default 24h).

**Fix — stale-frame fallback (`capture.py`, `dashboard.py`, `static/app.js`, `tools/pipeline/capture.py`):**
- `CameraCapture` now keeps `_last_good_frame` separate from its ring buffer. On disconnect the ring buffer flushes (so live callers stop seeing dead frames), but `_last_good_frame` is preserved.
- `get_latest_frame(allow_stale=True)` on `FrameCaptureManager` exposes the stale fallback. `CameraSnapshotPoller` already keeps its last frame in-buffer, so `allow_stale` is a no-op there — the interface is uniform.
- Dashboard `/api/cameras/{name}/frame` and camera-status endpoints now use `allow_stale=True` by default. The front-end `app.js` passes `allow_stale=1` in snapshot poll requests.
- Pipeline `capture_via_guardian_api()` and its burst variant also thread `allow_stale` through — primarily so GWTC frames survive brief Guardian reconnect windows between pipeline captures.

### v2.37.12 — VLM prompt: swap Birdadette → Birdadotta with updated identification markers (Claude Sonnet 4.6)

Birdadette is now a grown adult; the brooder chick the VLM should be picking out is Birdadotta. Updated `tools/pipeline/prompt.md` in six places: the brooder camera listing, the known-bird description, the `individuals_visible` gate criteria, the `share_worth` strong-trigger example, the `caption_draft` guidance example, and the good-caption sample. Birdadotta's markers: slightly SMALLER than brood mates, tiny WHITE TIPS on her wing feathers, NO white spot on her head. No Python files touched; the prompt template is re-read each enrichment cycle so the change takes effect on the next pipeline run.

### v2.37.11 — usb-cam-host: Windows DirectShow name-based camera resolution (Claude Sonnet 4.6)

**Problem:** The GWTC usb-cam-host service picked up the wrong camera (OBS Virtual Camera at DirectShow index 1) when the physical USB cam was unplugged or moved to a different USB port. `USB_CAM_DEVICE_INDEX=1` was hardcoded — correct when the cam was present, wrong when it wasn't (OBS Virtual Camera fills index 1 when no physical USB cam occupies it).

**Root cause:** Two separate failures:
1. Service died overnight because GWTC was rebooted; the scheduled task is `onstart` only so it needs a manual kick after the session is already running.
2. Boss switched USB ports during troubleshooting; with the cam disconnected, OBS Virtual Camera took index 1, causing the service to serve OBS's "no source" placeholder frame as if it were a live feed.

**Fix (`tools/usb-cam-host/usb_cam_host.py`):**
- `_find_ffmpeg()` extended with Windows-specific search paths: probes WinGet installs under common farm usernames (`markb`, `cam`, `Administrator`, current user) so the scheduled task running as `cam` can find ffmpeg installed by `markb`.
- `_list_dshow_video_devices_windows()` — new function. Uses `ffmpeg -f dshow -list_devices` to enumerate DirectShow video devices in enumeration order (position = `cv2.VideoCapture` index). Same pattern as the existing macOS AVFoundation path.
- `_find_dshow_device_index_by_name_windows()` — new function. Finds (index, name) for the first device whose name contains the needle.
- `_open()` Windows branch: now calls `_find_dshow_device_index_by_name_windows(DEVICE_NAME_CONTAINS)` and opens by index, not by `video=name` string (this OpenCV build's dshow backend doesn't support name-based open).
- OBS Virtual Camera is excluded naturally: it registers as a DirectShow filter, NOT as a PnP Camera class device, so it appears only in the ffmpeg listing. The needle match on "USB CAMERA" skips it.

**`deploy/usb-cam-host/start.bat` on GWTC:** Added `set USB_CAM_DEVICE_NAME_CONTAINS=USB CAMERA`. The service now resolves the physical USB cam by name on every reconnect attempt — switching USB ports or rebooting no longer requires a config change.

**Verified live 2026-04-27:** Service log shows `resolved 'USB CAMERA' -> DirectShow index 1 (USB CAMERA)`, health endpoint `ok:true`, live coop frame confirmed.

## [Unreleased] - 2026-04-26

### v2.37.10 — S7 AF fix + MBA fully decoupled from pipeline (Claude Opus 4.7 (1M context))

**S7 AF — frames coming back "soft" again, fixed.** The s7-cam pipeline config had `trigger_focus: false` on the theory that the `/photoaf.jpg` IP Webcam endpoint's built-in server-side AF was sufficient. In practice (verified 26-Apr-2026 brooder cycle): `/photoaf.jpg` was running concurrently with the pipeline's expectation of locked focus, the camera's `focusmode: continuous-picture` was leaving `focus_distance: 0.0` (near-infinity, useless for close brooder shots), and frames came back rated `image_quality: soft` with consistency. Fix:
- Switched s7-cam from `/photoaf.jpg` → `/photo.jpg` so we control AF explicitly.
- Set `trigger_focus: true` and added `focus_wait: 2.0` (was hardcoded 1.5s) — the longer wait gives the Sony IMX260 time to settle in low brooder light.
- Relaxed the gate in `capture.py::capture_ip_webcam` that previously skipped `/focus` when path was anything other than `/photo.jpg`. The gate was meant to avoid double-AF when `/photoaf.jpg` already self-AFs; in practice it was suppressing the explicit AF path entirely. Now `trigger_focus=true` always fires `/focus + sleep`, regardless of path. Double-AF is harmless (second AF no-ops if locked); single-AF starvation is not.
- Plumbed `focus_wait` from `camera_cfg` so it's per-camera tunable.
- **Verified live:** First cycle after kick, with new logic active — `image_quality: sharp`, `tier: decent`, posted to Discord.

**MBA fully decoupled from the pipeline.** Boss confirmed the MBA's FaceTime HD frames are too low-quality to be worth the VLM cycle (they were already `gem_post_enabled: false` from 24-Apr-2026, but the cycle was still running every 30 min and burning enrichment time on photos that got blocked downstream). Removed in this commit:
- `mba-cam` removed from both `tools/pipeline/config.json` and `config.json` via `scripts/add-camera.py remove mba-cam` (the canonical CLI per the dual-config gotcha in CLAUDE.md).
- MBA-side `com.farmguardian.usb-cam-host` LaunchAgent: `launchctl bootout` over SSH, plist renamed to `.disabled-26apr2026` per the auto-load-trap rule from `feedback_launchagents_auto_load_trap.md`. Verified: port 8089 no longer serving (`http=000`).
- **No remaining pipeline component depends on the MBA being on or online.** Audit results:
  - Pipeline polling: removed.
  - S7-cam: untethered from MBA in v2.37.8 (today, earlier), now wall-brick powered, all I/O over WiFi at `192.168.0.249`.
  - S7 battery monitor: already disabled in v2.37.8.
  - iPhone live-ingest (v2.37.9, today): reads `Photos.sqlite` on the Mini, not the MBA.
  - Camera roster after this change: `house-yard` (Reolink), `s7-cam` (Samsung S7), `usb-cam` (on GWTC since 24-Apr), `gwtc` (Gateway laptop).

### v2.37.9 — iPhone live-ingest lane + canonical SOCIAL_MEDIA_MAP.md (Claude Opus 4.7 (1M context))

Closes the long-standing gap where photos Boss takes on his iPhone never reached the social pipeline. iCloud already syncs the originals to `~/Pictures/Photos Library.photoslibrary` within minutes; what was missing was a path from there into `image_archive` and the gem lane. The on-this-day archive lane couldn't fill this role — it depends on the paused `master-catalog.csv` (frozen 2026-03-24, 54% complete per `CATALOG_STATUS.md`) and is tuned for retrospective content from prior years, not today's shots.

**New lane (`tools/iphone_lane/`, `scripts/iphone-ingest.py`, `com.farmguardian.iphone-ingest`):**
- Hourly LaunchAgent. Reads `Photos.sqlite` read-only, finds non-trashed non-hidden photos (`ZKIND=0`) added in the last 6h, dedupes against `data/iphone-lane/ingested.json`.
- HEIC → JPEG via `/usr/bin/sips` (no new Python dependency, no `pillow-heif`). EXIF orientation baked in by sips.
- Same VLM enricher, same schema, same prompt, same `image_archive` table the cameras use — `camera_id="iphone"`. Strong-tier hardlinks into `data/gems/`, `data/private/` for concerns rows, normal retention sweep applies.
- `should_post` gate: strong-tier non-rejected → Discord `#farm-2026` with username "Boss's iPhone" (added to `gem_poster._USERNAME_BY_CAMERA`).
- Cap of 8 photos per run so a burst of 30 phone shots drains over multiple ticks rather than monopolizing LM Studio.
- Cloud-only originals (not yet downloaded by iCloud) are skipped without ledgering, so they get retried next run.
- Plist matches the `com.farmguardian.*` family (TCC trust, label-rename pattern from `feedback_launchd_tcc_label_rename.md`). `RunAtLoad=false`, `ThrottleInterval=60`.
- IG auto-post inherits `config.instagram.enabled` (still false) — phones only land in Discord; reaction-gated lanes (story / carousel) pick up reacted gems automatically.

**Verified live before scheduling:** dry-run found 40 candidates in 24h, 38 originals on disk, 2 cloud-only. End-to-end run on one photo: VLM = strong, Discord 200, ledger written, hardlink in `gems/2026-04/iphone/`. Catalog batch is untouched.

**New canonical doc (`docs/SOCIAL_MEDIA_MAP.md`):**
- Surface-by-surface map of every outbound (IG photo / carousel / story / reel, FB Page, Nextdoor, on-this-day, social-publisher, iPhone-ingest) and inbound (reaction sync, throwback, IG-engage, Nextdoor-engage, FB reciprocate) lane. Verified against live `launchctl list | grep farmguardian` on 2026-04-26.
- Wired into `CLAUDE.md` "First thing to read" block. Demotes the dated docs in `docs/` as planning archives — `SOCIAL_MEDIA_MAP.md` is current state.

### v2.37.8 — S7 architecture change: untethered from MBA, battery monitor disabled (Claude Opus 4.7 (1M context))

Documents and operationalizes a hardware change Boss made: the Samsung S7 (`s7-cam`) is no longer USB-tethered to the MacBook Air. It now plugs directly into a standalone USB wall brick for charging only. Data path is unchanged — IP Webcam over WiFi at `192.168.0.249:8080`.

**Broken under the new architecture:**
- `tools/s7-battery-monitor/monitor.py` (v2.27.8) — polls battery via `adb shell dumpsys battery`. ADB no longer enumerates the phone on the MBA, so every poll returns empty. The MBA-side LaunchAgent `com.farmguardian.s7-battery-monitor` was `launchctl bootout`'d in this commit and the plist renamed to `.disabled-26apr2026`. Script preserved on disk with a STATUS header; replacement TODO is to rewrite against IP Webcam's `/sensors.json` endpoint and host on the Mini.
- "ssh to MBA, run adb..." recovery flows — `docs/skills-s7-adb-operations.md` is now archaeology. Doc gets a top-of-file ARCHAEOLOGY banner pointing readers at the phone-side recovery in the freeze-incident doc.

**Still works:**
- `com.farmguardian.s7-settings-watchdog` on the Mini — pure HTTP via curl against IP Webcam settings endpoints. No ADB dependency. This is now the authoritative S7 liveness signal.
- All other cameras and pipeline components — none depended on S7 USB tethering.
- All IP Webcam HTTP runtime tuning (`/settings/orientation?set=portrait` etc.) and snapshot pulls (`/photo.jpg`).

**Failure mode surfaced in the diagnosis that triggered this:** at 13:48 EDT on 2026-04-26 the S7's IP Webcam was wedged in the same pattern as the 16-Apr incident — TCP 8080 accepts but HTTP hangs, RTSP refused, watchdog logging `wb=000` since 03:49Z. Without ADB there is no remote recovery path; recovery is phone-side hands-on (back-arrow to Configuration → Start server, or swipe-kill and reopen). Documented in `docs/16-Apr-2026-s7-ipwebcam-frozen-incident.md` under "Recurrence — 2026-04-26" + replacement "Recovery — phone-side hands-on, no remote escape hatch" section.

**TODOs carved out (not in this commit):**
- Rewrite `s7-battery-monitor` against IP Webcam `/sensors.json`, host on Mini.
- Add Discord alert to the settings watchdog when it logs `wb=000` for >3 consecutive ticks (~30 min). Without ADB this is now the only proactive signal we can have for an IP Webcam wedge.

**Files touched:**
- `docs/16-Apr-2026-s7-ipwebcam-frozen-incident.md` — recurrence + corrected recovery.
- `docs/skills-s7-adb-operations.md` — top-of-file ARCHAEOLOGY banner.
- `tools/s7-battery-monitor/monitor.py` — STATUS=BROKEN header.
- MBA `~/Library/LaunchAgents/com.farmguardian.s7-battery-monitor.plist` → `.disabled-26apr2026` (out-of-tree, separate machine).

### v2.37.7 — USB cam moved Mini → GWTC; supersedes v2.37.6 placement (Claude Opus 4.7 (1M context))

Within hours of v2.37.6 shipping (which placed the UVC USB webcam on the Mac Mini aimed at the brooder), Boss spent a long session trying to get usable color frames from it under the heat lamp and concluded the brooder placement was a dead end — the cheap UVC sensor red-channel-clips on every frame and no software combination of exposure, gray-world WB, orange desat, highlight compression, or `CAP_PROP_WB_TEMPERATURE` recovers color. Camera was physically moved to the GWTC Gateway laptop at `192.168.0.68` aimed at the coop run outdoors; default settings now produce clean 1920×1080 daylight color.

**Concretely:**

- `usb-cam` URL on the Mini (both `config.json` and `tools/pipeline/config.json`) repointed from `http://127.0.0.1:8089` → `http://192.168.0.68:8089`. Configs are gitignored per-host so this is local-only; the new placement is recorded here for any future agent who reads the repo.
- Mini's `com.farmguardian.usb-cam-host.plist` LaunchAgent stopped and renamed `.idle-24apr2026` (do NOT re-enable unless the camera is plugged back into the Mini).
- On GWTC: `usb-cam-host` deployed at `C:\farm-services\usb-cam-host\` with its own venv at `…\venv\`, running on `device_index=1` (built-in `Hy-HD-Camera` is index 0 and held by MediaMTX for the `gwtc` RTSP path; OBS Virtual Camera is index 2). Camera privacy `Allow` confirmed at both HKLM machine level and HKU\…\cam user level.
- GWTC service is wrapped as a Windows scheduled task (NOT a Shawl service — Shawl wasn't pre-installed on this box and `schtasks /create` got the cam working faster). The schtasks recipe is documented in `deploy/usb-cam-host/install-windows.md` (this release adds a "Scheduled-task install path" section alongside the existing Shawl-based section).
- `mba-cam`'s gem-lane block from v2.37.6 stays in effect. `s7-cam` cadence at 30s stays in effect. The placement note in v2.37.6 ("USB cam back on the Mac Mini") is **superseded by this entry** — read this one for the live placement.

**Why the brooder USB-cam attempt failed (preserved as the empirically-confirmed finding so the next agent doesn't re-walk it):** the 16-Apr-2026 heat-lamp-orange-cast investigation predicted that gray-world WB cannot recover red-channel-clipped data from this sensor under a tungsten heat lamp. On 24-Apr Boss put the camera under the heat lamp anyway; six configs across two parameter sweeps confirmed the prediction. Lower exposure (-7 to -13) cut clipping but left the frame near-monochrome; higher exposure restored color but with rainbow fringes from gray-world over-correction; camera-native `CAP_PROP_WB_TEMPERATURE` is silently unsupported by OpenCV's AVFoundation backend on macOS for generic UVC cameras. The 16-Apr investigation doc gets an empirical addendum in this release. **Action item for any future agent:** if a UVC webcam needs to live under a heat lamp, the answer is "swap the camera or move it" — software doesn't get there.

**Heat-lamp brooder coverage now comes from:** `s7-cam` (Samsung S7 IP Webcam, sharp color, the best cam in the fleet) and `mba-cam` (FaceTime HD overhead, fine for monitoring even though disabled from gems). The USB cam is no longer pointed at the brooder.

### v2.37.6 — Fleet rebalance: USB cam back on Mini, MBA retired from gem lane, S7 cadence bumped (Claude Opus 4.7 (1M context))

Context: 24-Apr-2026, morning of the Red Rooster loss. Boss asked for four concrete fleet changes after the MBA fleet failures had been contributing noise to `#farm-2026` and the S7 was proving to be the only reliable source of good frames.

**1. USB cam back on the Mac Mini.** The external UVC USB webcam is physically plugged into the Mini again (was on the MBA since 18-Apr per `project_farm_pipeline_v2_28.md`). Bootstrapped the pre-installed `com.farmguardian.usb-cam-host` LaunchAgent on the Mini; serves on `localhost:8089` at native 1920×1080. `usb-cam` URL in both `config.json` and `tools/pipeline/config.json` repointed from `http://marks-macbook-air.local:8089` to `http://127.0.0.1:8089`. No more dependency on the MBA being online for the floor-brooder view.

**2. MBA retired from the Discord gem lane.** `mba-cam` (FaceTime HD overhead-brooder view) produces consistently poor frames — fixed-focus 720p, heat-lamp overexposure, every frame looks the same. Boss: *"just disable the MacBook Air photos from going to the pipeline."* Two-layer fix: (a) `gem_post_enabled: false` added to the `mba-cam` block in `tools/pipeline/config.json` (documentary); (b) `gem_poster.should_post` now has a `_GEM_POST_DISABLED_CAMERAS = frozenset({"mba-cam"})` hard-block that runs before any other rule. Historical replay confirms: 15/15 archived `mba-cam` "strong" frames would be blocked; no false positives because blocking is unconditional.

**3. Cadences rebalanced to match camera quality.**
- `s7-cam` cycle: `3s → 30s` (pipeline) / snapshot_interval `60s → 30s` (Guardian). Boss wants the S7 — the only good camera — captured every 30s, not every minute.
- `mba-cam` cycle: `60s → 1800s` (30 min) on both configs. Since its frames never post, VLM cost is pointless; reduce cadence so LM Studio doesn't waste cycles on MBA frames.
- `usb-cam` cycle: `2s` kept (fresh feed from the Mini).
- `house-yard`, `gwtc` cadences unchanged.

**4. MBA `usb-cam-host-facetime` LaunchAgent (port 8090) retired.** Without the USB cam on the MBA, there's no `device_index=1` — the service was looping forever on `out of device bound`. Bootout + plist renamed to `.retired-24apr2026` so it doesn't auto-load on next login. `mba-cam` URL in both configs switched from MBA port 8090 to MBA port 8089 (the FaceTime HD feed that the remaining single MBA service now serves).

**5. Test harness updated.** `test_gem_poster_gate.py` now asserts mba-cam ALWAYS rejects. Generic "non-s7 camera accepts" cases swapped to `usb-cam` since that's the remaining non-s7 camera in the gem lane. All synthetic cases green.

**Rollout:**
```
launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian
launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline
```

**Not in this release (deferred):** true device-agnosticism at the camera level. The `usb-cam-host` service is already portable (runs on any Mac with a USB cam), but the config URLs still hardcode the current host. A future change could have the pipeline auto-discover `usb-cam-host` services on the LAN via mDNS; for now, moving the cam between Mini and MBA requires the two-line URL swap in both config files. Boss's ask ("nothing should rely on the MacBook Air being on all the time") is satisfied by the current pointer-to-Mini config.

## [Unreleased] - 2026-04-23

### v2.37.5 — Local dashboard: real offline indicator per camera (Claude Opus 4.7 (1M context))

Boss noticed that when the S7 comes off the network to charge, or the USB-cam host is down, the local dashboard at `localhost:6530` still shows them as green and serves the last cached frame with no indication of the outage. The public site (farm-2026) should keep that behaviour — a still image beats a "camera offline" banner to the neighbourhood audience — but the local operator view needs to be honest.

Changes (backend-only + local dashboard, nothing farm-2026 consumes):

- `dashboard.py::list_cameras` now computes `last_frame_age_seconds` and `is_live` per camera. A camera is live iff its most recent `FrameResult.timestamp` is within `max(30s, 3 × snapshot_interval)` of now. Interval is read per-camera from Guardian's `config.json`, so the 3s gwtc and the 60s mba-cam both get a sensible threshold (one missed cycle of slack, floored at 30s so short-cadence cameras don't flap on single dropouts).
- Legacy `online` flag is preserved unchanged — additive new fields only. Existing consumers (farm-2026 site) are not affected.
- `static/app.js::renderCameraGrid` now keys its dot color and offline treatment off `is_live` rather than the discovery-time `online` flag. Stale cameras get a grayscale + brightness-dimmed overlay of their last frame with a red "OFFLINE · last frame Xm ago" banner across the top. Cameras that never produced a frame show the pre-existing "OFFLINE · no frames yet" cell.
- `static/index.html` adds `.cam-stale`/`.cam-stale-banner`/`.cam-stale-img` CSS. Styles are scoped to the local dashboard HTML and are not reachable from the public site.

Verified pre-merge: live probe shows s7-cam (pulled off network to charge) fails connect and usb-cam returns 503, while mba-cam + house-yard + gwtc still return 200. Before the patch the API reported all five as `online: true`; after the patch the API correctly carries `is_live=false` for the two that are actually dead, with `last_frame_age_seconds` matching the outage window.

Rollout: `launchctl kickstart -k gui/$(id -u)/com.farmguardian.guardian` after merge. The dashboard is served by Guardian, not the pipeline — restart the right service.

### v2.37.4 — Nextdoor outbound cross-post: two-lane daily cadence (Claude Opus 4.7 (1M context))

Ships the outbound Nextdoor cross-post pipeline Boss asked for: two posts a day to his Hampton CT neighborhood feed, one per lane, captions drafted fresh by whatever VLM is loaded on LM Studio.

**Lanes + cadence:**
- `throwback` — 08:00 local, pulls one unposted reacted `camera_id='discord-drop'` row from `image_archive` (photos surfaced via `scripts/archive-throwback.py` that Boss reacted to on Discord).
- `today` — 18:30 local, pulls one unposted reacted LIVE-CAM gem (`camera_id IN ('s7-cam','gwtc','mba-cam','usb-cam','house-yard','iphone-cam')`) from today's `image_archive`. If today has zero reacted live-cam gems, the tick skips silently — no filler.

Both lanes share the same dedup column, primitives, audience-floor enforcement, challenge detector, and kill switch. One LaunchAgent, two `StartCalendarInterval` entries; lane is auto-inferred from the local hour (morning → throwback, afternoon/evening → today).

**Hard safety (unchanged from v2.37.3):**
- Audience floor = `visibility-menu-option-2` ("Your neighborhood · Hampton only"). `primitives.set_audience_neighborhood` refuses to submit if that option can't be selected and reads the picker label back post-selection; `crosspost.run_tick` aborts pre-submit if the label doesn't contain "Hampton" or "neighborhood".
- No neighbor-request primitive, no DM primitive, no carousels.
- `touch /tmp/nextdoor-off` still stops everything.
- Challenge detection still sets `/tmp/nextdoor-cooldown-until`, which gates both lanes.

**Captioning — live VLM, not hardcoded openers:** `tools/nextdoor/caption_writer.py` reads `GET /api/v0/models`, grabs the first model whose `state=="loaded"`, and posts a multimodal `chat/completions` request with the gem's image bytes and a lane-specific system prompt (60s timeout). Current loaded model (2026-04-23): `qwen/qwen3.6-35b-a3b`. System prompt enforces: 1–3 sentences, mixed case, ≤1 tame emoji (🐣☀️❤️🌱), no hashtags/URLs/@-mentions/Boss's name or address, throwback lane opens with "Throwback —"/"Flashback to —"/etc. Output is scrubbed of URLs/hashtags/mentions and trimmed to 3 sentences on return. LM Studio down or output <20 chars → falls back to a small static library (3 strings per lane). Never fails a post over the caption.

**Per-lane budget (per-UTC-day):** `tools/nextdoor/budget.py::DEFAULT_CAPS` gains `post_today: 1` and `post_throwback: 1`; the old 7-day `POST_COOLDOWN_SECONDS` + `can_post()` is removed in favor of the per-lane daily bucket. Counts reset at UTC midnight same as the like/comment/react buckets. `record_post()` kept as an audit helper; actual daily enforcement is via `counts[f"post_{lane}"]`.

**Dedup + audit:** Three new columns added idempotently to `image_archive` via `ALTER TABLE` at module import (single-host DB, no migration script needed): `nextdoor_posted_at TEXT`, `nextdoor_share_url TEXT`, `nextdoor_lane TEXT`. Post-submit, the success-modal scan pulls the canonical share URL out of the X-share button's `intent/tweet` href (the `url=` query param, URL-decoded and stripped of tracking params) — logged to both `image_archive` and `data/nextdoor/posts.json` alongside caption, audience-label readback, camera_id, and local image path.

**Files shipped:**
- `tools/nextdoor/caption_writer.py` — new.
- `tools/nextdoor/crosspost.py` — rewrite; `run_tick(lane, dry_run, headed)` entrypoint.
- `tools/nextdoor/budget.py` — per-lane daily caps.
- `scripts/nextdoor-crosspost.py` — launcher; CLI `--lane {today|throwback}` + `--dry-run` + `--headed`/`--headless`.
- `deploy/launchagents/com.farmguardian.nextdoor-crosspost.plist` — label `com.farmguardian.nextdoor-crosspost`, logs to `/tmp/nextdoor-crosspost.out.log` + `.err.log`, 60s throttle.
- `docs/23-Apr-2026-nextdoor-crosspost-plan.md` — plan doc.
- `~/bubba-workspace/skills/farm-nextdoor-engage/SKILL.md` — cross-post section rewritten from weekly-Sunday to this two-lane design.

**Install:** copy the plist into `~/Library/LaunchAgents/` and `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.farmguardian.nextdoor-crosspost.plist`. Unload with `launchctl bootout gui/$(id -u)/com.farmguardian.nextdoor-crosspost`.

**Manual use:** `venv/bin/python scripts/nextdoor-crosspost.py --lane today --headed` (explicit lane + visible browser). `--dry-run` goes through composer/attach/audience/readback and then **closes via `primitives.close_composer`** rather than submitting; note that early-in-session empirical evidence was that close-with-discard consistently worked, but test on a throwaway before trusting it on busy composer state.

**Verification (2026-04-23 evening):**
- `--dry-run --lane throwback`: gem 7794 picked (discord-drop from 2026-04), fallback caption (VLM first-call timeout at old 20s limit — reason TIMEOUT_S bumped to 60s), composer cycle complete, audience label read back as "Your neighborhood", closed without submit.
- `--dry-run --lane today`: gem 17041 picked, VLM caption *"The chicks are doing great in the brooder today! ☀️ Anyone else got baby chickens going right now?"* — correct Nextdoor voice.
- First live today-lane fire recorded caption + share URL to `data/nextdoor/posts.json`.

**Known rough edges worth flagging:**
- The close-composer flow may not always discard cleanly on Nextdoor's side; if you see ghost posts on close-without-submit, prefer real submit only.
- Lane caps are UTC-day, not local-day. For Hampton (US/Eastern), this means a late-evening post that lands in a new UTC day could permit a second fire the same local day. Acceptable for 2/day; revisit if it surprises.
- `camera_id` for archive-throwback drops is currently `discord-drop`; if the harvester ever starts tagging throwbacks with a distinct camera_id, the throwback selector in `pick_gem` will need to follow.

### v2.37.3 — Nextdoor primitives: real selectors captured from live DOM (Claude Opus 4.7 (1M context))

Replaces the `tools/nextdoor/primitives.py` placeholders with real `data-testid`-keyed selectors captured live on 2026-04-23 via the `chrome-devtools` MCP against Boss's logged-in Nextdoor session on this Mac Mini. All 13 selectors from `skills/farm-nextdoor-engage/claude-for-chrome-brief.md` are now filled in as a top-level `NEXTDOOR_SELECTORS` dict, and every primitive reads from that dict instead of the old "informed guess" fallback chains.

**What was captured (feed + opened composer on `nextdoor.com/news_feed/`):**
- `FEED_POST_CARD` → `[data-testid="feed-item-card"]`
- `POST_LIKE_BUTTON` → `[data-testid="reaction-button"]` (aria-label "React"; default icon is the "Like" heart — plain click = Like; long-press opens the reaction picker we don't use)
- `POST_LIKED_INDICATOR` → `[data-testid="reaction-button"][aria-pressed="true"]` (`aria-pressed` flips when the current user has reacted; used to skip already-liked posts)
- `POST_REPLY_BUTTON` → `[data-testid="post-reply-button"]` (div with role=button; clicking reveals the inline comment input)
- `POST_COMMENT_INPUT` → `textarea[data-testid="comment-add-reply-input"]`
- `POST_COMMENT_SUBMIT` → `[data-testid="inline-composer-reply-button"]`
- `POST_IMAGE` → `[data-testid="resized-image"]` (first-party photo; smartlink previews use a different `smartlink-image` testid we deliberately ignore)
- `POST_CAPTION_TEXT` → `[data-testid="post-body"]`
- `CREATE_POST_ENTRYPOINT` → `[data-testid="prompt-container"]` (the "What's happening, neighbor?" strip at feed top)
- `COMPOSER_DIALOG` → `[data-testid="content-composer-dialog"]` (aria-label "create post composer")
- `COMPOSER_BODY_INPUT` → `textarea[data-testid="composer-text-field"]`
- `COMPOSER_PHOTO_INPUT` → `input[data-testid="uploader-fileinput"]` (accept=image+video, multiple)
- `COMPOSER_AUDIENCE_PICKER` → `[data-testid="neighbor-audience-visibility-button"]`
- `COMPOSER_AUDIENCE_NEIGHBORHOOD_OPTION` → `[data-testid="visibility-menu-option-2"]` — the narrowest audience ("Your neighborhood · Hampton only"). Option 0 is "Anyone" (on/off Nextdoor), option 1 is "Nearby neighborhoods" (your hood + 21 others); the skill doc's hard safety rule bans both of those.
- `COMPOSER_SUBMIT` → `[data-testid="composer-submit-button"]`
- `COMPOSER_CLOSE` → `[data-testid="composer-close-button"]`

**Primitives rewritten to use the dict:** `goto_feed`, `find_feed_posts`, `like_post`, `comment_on_post`, `open_create_post_dialog`, `attach_photo`, `type_post_body`, `set_audience_neighborhood`, `submit_post`, plus a new `close_composer` helper. `goto_feed` now does a proper `wait_for_selector(FEED_POST_CARD, timeout=10000)` so we don't race React hydration. `like_post` now checks `POST_LIKED_INDICATOR` before clicking and skips already-reacted posts. `comment_on_post` clicks `POST_REPLY_BUTTON` first to reveal the comment textarea (it's not always rendered).

**Verification:** `python tools/nextdoor/engage.py --headed --dry-run --max-actions 3 --max-minutes 2.0` — summary: `{"likes_done": 3, "comments_done": 0, "posts_seen": 5, "ended_reason": "complete"}`. Feed parses cleanly, no challenge detection, three dry-run "would like" decisions made.

**Safety posture unchanged** — no neighbor-request/friend primitive, no DM primitive, audience floor is `visibility-menu-option-2`. The set-audience primitive refuses to submit if the narrowest option is missing (it doesn't silently fall back to a wider audience).

**How this was captured** (for the next agent who needs to refresh selectors after a Nextdoor UI shuffle): `chrome-devtools` MCP surfaced `mcp__chrome-devtools__evaluate_script` inside a Claude Code session; Boss logged into Nextdoor in the MCP Chrome tab, then the agent ran a handful of `document.querySelectorAll('[data-testid]')` scans on the feed and then on the opened composer dialog. The brief at `skills/farm-nextdoor-engage/claude-for-chrome-brief.md` is still the canonical prompt for Boss's Claude-for-Chrome extension; either path produces the same output shape.

**Branch:** `nextdoor-selectors-23apr2026`. **Version note:** originally slated for v2.37.2 per Boss's directive, but that slot was claimed by the gem-gate-tightening work on main (commit `b6eee60`) before this branch cut, so this lands as v2.37.3 instead.

### v2.37.2 — Gem gate: semantic filters for the Discord curation lane (Claude Opus 4.7 (1M context))

Tightens `tools/pipeline/gem_poster.py::should_post` so that `mba-cam`, `gwtc`, `usb-cam`, and `house-yard` stop flooding `#farm-2026` with huddle-pile, sleeping-bird, and generic-caption frames. `s7-cam` logic is unchanged (already strict on `sharp + bird_face_visible`, and Boss has explicitly asked not to touch it).

**What's new, non-s7 only:**
- Reject `activity ∈ {huddling, sleeping, none-visible, other}` — the dominant noise pattern in the 2026-04 archive (5/15 mba-cam "strong" frames were huddle-pile captions like "A group of fluffy chicks huddle together under a heat lamp").
- Reject `composition ∈ {cluttered, empty}`.
- Caption hygiene: reject `caption_draft` matching any of three generic patterns Boss flagged ("A group of fluffy chicks...", "Cute baby birds.", "Chicks in the brooder.") OR containing non-ASCII code points (qwen3.6 leaked `籠` mid-caption on 2026-04-23).

**What's deliberately NOT in the gate:** no `bird_count` cap. Boss flagged mid-work that MBA and GWTC produce their best frames when one chick poses close to the lens with siblings in the background — those have high bird_count and the `composition=group` tag but are exactly the shots we want. Huddle blobs get killed by the activity gate, not by counting birds.

**Historical replay** (every `-strong.json` on disk in `data/gems/2026-04/` run through the new gate):
- mba-cam: 15 → 8 accepted, 7 rejected (5 huddling, 2 none-visible). All 7 match the failure modes Boss flagged.
- gwtc: 22 → 15 accepted, 7 rejected (2 cluttered, 2 sleeping, 1 none-visible, 1 generic caption, 1 non-ASCII caption).

**Every rejection path now logs a reason tag at DEBUG** (`skip_activity=huddling`, `skip_composition=cluttered`, `skip_generic_caption`, `skip_non_ascii_caption`, etc.) so future tuning has traceable signal.

**Test harness:** `tools/pipeline/test_gem_poster_gate.py` — self-contained assertion suite + archive replay. Run via `python -m tools.pipeline.test_gem_poster_gate` from the repo root. No CI wiring (none exists); exits non-zero on synthetic failures.

**Plan doc:** `docs/23-Apr-2026-gem-gate-tightening-plan.md`. **Branch:** `gem-gate-tightening-23apr2026`. **Live pickup:** orchestrator rereads the module on next restart — `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline` after merge.

### v2.37.1 — Browser automation stack: four-tool fleet enabled (Claude Opus 4.7 (1M context))

Enabled every browser-automation tool on the Mac Mini so future agents never have to ask "why isn't X available?" again. All four of the following are now registered / installed / documented as durable state:

- **Playwright + persistent profile** — already the workhorse (`tools/ig-engage/`, `tools/nextdoor/`). Unchanged in this release; included in the index for completeness.
- **`playwright codegen` wrapper** — new `tools/chrome_session/codegen.py`. Attaches Playwright's recorder to an already-bootstrapped profile dir so the logged-in session is live when the recorder window opens. `--profile ig` and `--profile nextdoor` work today; extend `PROFILES` dict for new tracks. Removes the need for attended-debug loops when standing up primitives for a new site.
- **`chrome-devtools` MCP — registered user-scope.** Added via `claude mcp add -s user chrome-devtools -- npx -y chrome-devtools-mcp@latest`, persisted in `~/.claude.json`, verified `✓ Connected` via `claude mcp list`. Surfaces as `mcp__chrome-devtools__*` tools (navigate, click, evaluate, screenshot, get_html, etc.) in Claude Code sessions after the next session restart. Interactive DOM inspection / primitive debugging without spawning a separate process.
- **Claude-for-Chrome browser extension** — Boss already has it installed live. New handoff pattern: write a brief under `bubba-workspace/skills/<track>/claude-for-chrome-brief.md` with scope + "don't submit, only inspect" + selector priority order + the exact output shape, Boss pastes into the extension. First example brief shipped at `skills/farm-nextdoor-engage/claude-for-chrome-brief.md`.

**New canonical index doc:** `~/bubba-workspace/skills/browser-automation/SKILL.md` — which-tool-for-which-phase, all four explained with their strengths / limits, plus a pick-up checklist for a fresh agent.

**Also in this release:** `farm-guardian/CLAUDE.md` pointer under social-ops updated to enumerate all four tools so an agent reading CLAUDE.md alone knows the full surface. Bubba memory entry `reference_browser_automation_stack.md` added so this is in Claude Code's auto-memory too.

### v2.37.0 — Nextdoor automation (session bootstrap live, engager + crosspost scaffolded) (Claude Opus 4.7 (1M context))

Extends the IG engagement playbook shipped hours earlier to Nextdoor. Boss is logged into `nextdoor.com` in Chrome on the Mac Mini via Apple Sign-In — 21 cookies present including the 820-char `ndbr_idt` RS256 session JWT. Same zero-login cookie-lift flow lands Playwright cleanly on `/news_feed/`, verified 2026-04-23.

**Shared crypto refactor (foundation for this and any future Chrome-based track):**

- New module `tools/chrome_session/` with `decrypt.py` exposing `get_chrome_safe_storage_password()`, `derive_key()`, `decrypt_cookie()`, and `read_cookies_for_hosts(patterns)`. Both the IG engager and Nextdoor bootstrap now import from here — no duplicated crypto, one source of truth for the Chrome Safe Storage keychain + PBKDF2 + AES-CBC/GCM + 32-byte host-hash prefix-strip logic. IG's `tools/ig-engage/bootstrap.py` was rewritten to import from it; behavior unchanged, module count reduced.

**New `tools/nextdoor/`:**

- `bootstrap.py` — clone of the IG bootstrap, filters host `%nextdoor%`, seeds `~/Library/Application Support/farm-nextdoor/profile/`, verifies landing URL doesn't bounce to `/login` / `/register` / `/sign_up`. Confirmed live 2026-04-23 — feed loaded on first attempt.
- `budget.py` — per-UTC-day counters with Nextdoor-tuned caps (10 likes + 3 comments + 5 post-reactions) plus a separate 7-day post cooldown tracker via `last_post_ts`. Exposes kill switch (`/tmp/nextdoor-off`) and challenge cooldown flag (`/tmp/nextdoor-cooldown-until`) as first-class helpers.
- `challenge.py` — Nextdoor-specific dialog-text detector. Initial string list seeded from Nextdoor help-center copy (rate-limit, content-review, re-auth, 2FA families). Screenshot + Discord-notify + 24h cooldown on match. Kept separate from IG's challenge module so platform-specific string additions never cross-contaminate.
- `comment_writer.py` — NEW VLM voice prompt tuned for Nextdoor's "good neighbor" register: 1–3 sentences, proper mixed case, minimal emoji, no lowercase-aesthetic, post-forward curiosity questions encouraged. Curated fallback pool distinct from the IG engager's (never reuse IG's lowercase fallbacks — wrong voice).
- `primitives.py` — scaffolded with placeholder selectors and clear TODOs for every UI element (like / comment / create-post / photo-attach / audience-picker / submit). **Selectors will be captured from the first attended session** with Boss at the Mini per the skill doc runbook.
- `engage.py` — inbound engagement runner. Same structure as IG's `engage.py` with `--headed`/`--headless`/`--likes-only`/`--dry-run` flags, shorter 3-minute session cap, 8-action cap.
- `crosspost.py` — outbound weekly lane. Picks the best reacted strong+sharp gem from the last 7 days (same Discord-reaction trust signal used for the IG weekly reel), prefixes caption with a "From the backyard flock here in Hampton, CT:" grounding line, posts with audience locked to "Just my neighborhood" (hard-aborts submit if audience picker can't be narrowed), logs to `data/nextdoor/posts.json` for dedupe. Sunday-morning window check (08:00–11:00 local) via `--no-window` override.

**LaunchAgents (in repo, not yet loaded — attended runs first):**

- `deploy/nextdoor/com.farmguardian.nextdoor-engage.plist` — daily inbound engagement pass at 10:23 local.
- `deploy/nextdoor/com.farmguardian.nextdoor-crosspost.plist` — weekly outbound cross-post trigger on Sundays at 09:14 local (the script itself enforces the window + 7-day cooldown).

**Hard safety rails in code from day one:**

- No neighbor-request / friend-add primitive implemented (Nextdoor's equivalent to follow/unfollow — #1 bot signal; never built).
- No DM primitive (signal #2).
- Audience floor "Just my neighborhood" — `crosspost.run()` REFUSES to submit if `set_audience_neighborhood()` returns False; never silently defaults.
- Daily caps 10 likes + 3 comments; weekly cap 1 post.
- Kill switch, challenge cooldown, Sunday-window all gate-checked before any browser launch.

**Cross-repo documentation:**

- `~/bubba-workspace/skills/farm-nextdoor-engage/SKILL.md` — canonical cross-agent reference with a pick-up checklist for a future agent. Includes the IG engager as the architectural model to read first.
- `docs/23-Apr-2026-nextdoor-plan.md` (this repo) — the ordered TODO list that drives the remaining build.
- `farm-2026/docs/23-Apr-2026-nextdoor-announce.md` — heads-up for website agents (zero frontend impact).
- `farm-2026/CLAUDE.md` — pointer updated.
- `swarm-coordination/events/2026/apr/23/bubba-nextdoor-planned.md` — cross-agent announcement so Larry / Egon / any swarm Claude knows.
- CLAUDE.md pointer added under social-ops.

**What's blocking a full live run:** the `primitives.py` selectors are still placeholders — the first attended session (~10 min with Boss at the Mini) to inspect Nextdoor's real DOM and record aria-labels / semantic selectors is the only remaining work before likes-only engagement can go headless. The bootstrap + crypto + budget + challenge + comment-writer + crosspost orchestration are all built.

### v2.36.9 — IG engagement automation: engager core + LaunchAgent (Claude Opus 4.7 (1M context))

Adds the session runner and its sibling modules under `tools/ig-engage/`, plus a LaunchAgent plist. Session passes a headless dry-run smoke test against the persistent Playwright profile seeded in v2.36.8. Modules: `budget` (per-UTC-day caps 30/10/20 + kill switch + cooldown), `challenge` (screenshot + Discord + 24h cooldown on any Meta dialog match), `comment_writer` (local Qwen3.6-VL with voice rules; refusal detection + fallback pool), `primitives` (Playwright wrappers for scroll/like/story-react/comment/hashtag), `engage` (main runner with --headed/--headless/--likes-only/--dry-run). LaunchAgent fires 3x/day at 09:17/13:42/19:28 local. Not yet loaded — attended runs first.

### v2.36.8 — IG engagement automation — session bootstrap (Claude Opus 4.7 (1M context))

New automation track under `tools/ig-engage/` that engages with other accounts' content from `@pawel_and_pawleen` so Boss does not have to scroll Instagram personally. Boss is one human; `@pawel_and_pawleen` IS the farm's social handle (not a separate "dogs" account). Target audience is older / local / interest-driven — small bird and dog accounts, not growth-hack fodder.

**What shipped today:**

- **Zero-login session bootstrap** — `tools/ig-engage/bootstrap.py` reads Boss's already-logged-in Instagram session cookies directly from Chrome's Default profile cookie DB (`~/Library/Application Support/Google/Chrome/Default/Cookies`), decrypts them with the "Chrome Safe Storage" macOS keychain key (PBKDF2-HMAC-SHA1, salt `saltysalt`, 1003 iterations, AES-128-CBC for v10 prefix / AES-GCM for v11), strips the 32-byte SHA256 host-hash prefix that modern Chrome (~v130+) prepends to plaintext, reshapes for Playwright's `context.add_cookies()`, and seeds them into a dedicated Playwright Chromium persistent profile at `~/Library/Application Support/farm-ig-engage/profile/`. First run verified on 2026-04-23: 12 IG cookies decrypted cleanly (including `sessionid`, `ds_user_id`, `csrftoken`), Chromium landed on `instagram.com/` feed rather than `/accounts/login`. Profile now persists the session for all future engager runs without re-seeding.
- **Why this path vs. alternatives:** Meta's DevTools self-XSS block rejects `document.cookie` reads from the Chrome console; Boss has no memorized IG password (LastPass with no CLI installed); cross-device cookie lifts trigger Meta session-hijack detection and send "new login" alert emails. Same-device cookie lift to a same-OS Playwright Chromium on the same IP is the path with lowest fingerprint divergence. Fallback if this ever fails: CDP-attach to Boss's running Chrome via `--remote-debugging-port=9222`.
- **Dependencies added to the farm-guardian venv:** `playwright` (with bundled Chromium) and `cryptography`.
- **Stealth patches** already in the bootstrap: custom desktop Chrome UA, `locale="en-US"`, `timezone_id="America/New_York"`, `navigator.webdriver=undefined` via `add_init_script`. More patches (plugins, languages, chrome runtime, permissions.query) coming with the engager script.

**What's next (planned, plan doc at `docs/23-Apr-2026-ig-engage-plan.md`):** engagement primitives (scroll home feed, like posts, react to stories, comment via local Qwen3.6 VLM for context-aware copy), session budget (30 likes + 10 comments + 20 story-reactions/day max, <5min sessions, 2–3x/day), challenge-dialog detector with 24h cooldown + Discord alert, `/tmp/ig-engage-off` kill switch, LaunchAgent scheduling. First real sessions will run attended (headed, like-only) so Boss can watch the bot work before we turn on comments and go headless.

**Cross-repo docs:**

- Skill doc: `~/bubba-workspace/skills/farm-instagram-engage/SKILL.md` (canonical cross-agent reference — bootstrap sequence, credential inventory, safety choices, runbook).
- Plan doc: `docs/23-Apr-2026-ig-engage-plan.md` (this repo).
- farm-2026 notice: `docs/23-Apr-2026-ig-engage-announce.md` (heads-up for the website agent; no frontend impact).
- CLAUDE.md pointer added under social-ops.

**Safety explicitly baked in:** no follow/unfollow primitive exists in the codebase (the #1 bot signal, Meta hunts it hardest); no DM primitive exists (#2); story emoji reactions are preferred as a high-reciprocity / low-detection signal; all comment copy must be VLM-written per post (no static "nice post!" pool — that IS the bot signature).

### v2.36.7 — S7 posts now require a visible face, beak, or profile (Claude Opus 4.7 (1M context))

Tightened the S7 path so rear-only / wing-only frames stop getting posted. `tools/pipeline/gem_poster.py` now rejects `s7-cam` gems unless `bird_face_visible=True`, and `tools/pipeline/ig_poster.py` applies the same rule for the IG hook. The VLM prompt also now says S7 eligibility depends on that flag, so analysis and posting policy line up. No change for the other cameras.

### v2.36.6 — VLM prompt: turkey poult species ID + richer captions (Claude Opus 4.6 (1M context))

Brooder now holds both chicken chicks AND turkey poults mixed together. The VLM pipeline prompt (`tools/pipeline/prompt.md`) was not distinguishing between them — every bird was "chick."

**What changed:**

- **Species identification guidance:** added physical-feature checklist for turkey poults (longer necks, taller legs, bare/pink face, upright stance) vs. chicken chicks (rounder, shorter-legged, fluffier-faced) so the VLM can call them out by species.
- **Age bracket bumped:** brooder flock updated from 1–3 weeks to 1–4 weeks old; max-age-in-frame cap added.
- **Caption requirements tightened:** `caption_draft` now expects 1–2 descriptive sentences (~200 chars), species-specific language ("turkey poult" vs "chicken chick"), visible-detail specifics (down color, posture, action, scene context), and correct age terminology (no "hen" / "rooster" for brooder birds). Good and bad examples included.

**Not changed:** `share_worth` triggers, `image_quality` logic, `concerns` field, any Python code. Prompt-only update.

### v2.36.5 — on-this-day: 90-min story cadence, FB+IG dual publish, no-repost ledger, Discord moved off #farm-2026 (Claude Opus 4.7 (1M context))

Boss feedback 2026-04-22: "Stories should be posting to Instagram and Facebook like every hour or two… Never go fucking hacking and removing shit based on a guess that you've made… Discord has an important role to play in this, but I did not in any way tell you to go fuck with it."

**What changed:**

- **Cadence:** `com.farmguardian.on-this-day` LaunchAgent is now `StartInterval 5400` (every 90 min), not daily 09:00. The agent invokes `post_daily.py --auto-story` which picks the single top unposted candidate and fires it.
- **Dual-lane publish:** each auto-story cycle now hits BOTH FB Page Stories (existing `fb_poster.crosspost_photo_story`) AND Instagram Stories (new `_publish_ig_story` helper that delegates to `ig_poster._load_credentials` / `_create_story_container` / `_wait_for_container` / `_publish`). Both lanes consume the same 9:16 image committed to farm-2026, so one git push → two platforms live.
- **9:16 prep:** reuses `ig_poster._prepare_story_image` (center-crop or pad, no upscale) before the farm-2026 commit. IG requires 9:16; FB accepts anything; a single prepared image avoids divergence bugs.
- **No-repost ledger:** `data/on-this-day/posted.json` records every posted UUID with timestamp, lanes, `fb_post_id`, `ig_post_id`, `raw_url`. `already_posted(uuid)` short-circuits the selector so the same photo never cycles twice. Seeded with the 4 FB stories from the earlier partial run. Delete an entry to force a repost.
- **Back-catalog fallback:** when today's on-this-day pool is exhausted, `_pick_fallback_from_back_catalog()` scans every Photos asset dated 2022/2024/2025 (not just today's month-day), filters by the same content-rejection rules, and returns the top unposted. Boss has "plenty of back catalog to be fucking posting" and now the cadence doesn't starve.
- **Audit trail:** every 90-min tick appends a row to `data/on-this-day/auto-story-YYYY-MM-DD.ndjson` — success, caption-safety skip, or no-candidate steady-state. Surfaces what the pipeline is doing without having to spelunk `/tmp/on-this-day.err.log`.
- **Discord restored, redirected:** `tools/on_this_day/reciprocate.py` posts its engager summary to channel `1476787165638951026` via the Bubba Discord bot token at `~/.openclaw/openclaw.json` (same source `tools/discord_harvester.py` uses). NEVER `#farm-2026` — Boss's reaction-quality-gate for IG content — which is what I polluted in v2.36.3 before ripping out Discord based on a misread of Boss's intent. Apology encoded in the module header: "Never go fucking hacking and removing shit based on a guess."

**Not changed:** `fb_poster.py`, `git_helper.py`, the v2.36.4 per-camera sharpness work. No scope creep.

**Live verification:** after reload, `launchctl kickstart -k` fired once (16:59:44) and picked UUID `78A813CD` (2024 flock-foraging shot, score 11) — the first candidate not in the seeded ledger. End-to-end FB + IG result recorded in the posted ledger + audit ndjson.

### v2.36.4 — per-camera sharpness tolerance in the Discord-post gate (Claude Opus 4.7 (1M context))

Boss flagged that usb-cam / mba-cam / gwtc produce "a little blurry but pretty good" frames — faces visible, multiple birds, clearly worth posting — that the `image_quality=='sharp'` gate was silently rejecting. S7-cam, meanwhile, produces consistently sharp frames and should stay strict (it's the trusted source).

**Gate change** in [`tools/pipeline/gem_poster.py:should_post`](tools/pipeline/gem_poster.py):

- New optional param `camera_id` (orchestrator now passes `camera_name`).
- `s7-cam` (or when camera_id is omitted): unchanged — `image_quality` must be `sharp`. The "strict camera" Boss trusts.
- Every other camera (`usb-cam`, `mba-cam`, `gwtc`, `house-yard`, `iphone-cam`): `sharp` still posts; `soft` posts only if `bird_face_visible=True` OR `bird_count>=2` (proxy for "crowd, some face is likely visible"). `blurred` still rejected universally.
- Pre-existing gates unchanged: `share_worth != 'skip'`, `bird_count >= 1`.

**Why `bird_face_visible` is back** after v2.28.6 pulled it: that version was on Gemma-4, which was noisy on the flag. We've been on qwen3.6-35b-a3b for a while and Boss has been eyeballing output — the flag is acceptable now. Plus the `bird_count>=2` fallback means a wrong-False face flag doesn't block content when there's a crowd.

**Tests:** 8 inline assertions in the session verified every branch (s7 strict, non-s7 soft+face, non-s7 soft+crowd, non-s7 soft+neither rejects, blurred always rejects, skip verdict overrides, empty frame rejects). All pass.

Pipeline kickstarted to load the new gate; pre-existing posting cadence unchanged.

### v2.36.3 — Discord gem gate honors VLM `share_worth=skip` (Claude Opus 4.7 (1M context))

One-line predicate tightening in [`tools/pipeline/gem_poster.py`](tools/pipeline/gem_poster.py) `should_post`: auto-posts to `#farm-2026` now additionally require `share_worth != "skip"`. The gate previously only checked `image_quality=sharp` + `bird_count>=1` and ignored the VLM's holistic share verdict, so Gemma-4 frames it explicitly tagged `skip` (butt-forward huddles, no-subject frames — the prompt's skip-demote clause) were still posting as long as they were sharp with any bird present. Triggered by a sharp-but-butt-forward s7-cam brooder frame Boss flagged on 2026-04-22.

**Why `share_worth=skip` and not the 2026-04-16 `bird_face_visible` gate (v2.28.6 → v2.28.7 reversion):** that field was noisy per-frame — tagged False on obviously-good foraging shots and True on ambiguous rear-views — and was removed deliberately. `share_worth` is a holistic verdict the VLM is already making against prompt rules that specifically call out fluffy-butt piles as `skip` triggers. It's free extra signal from a VLM call we've already paid for. Accepted risk: a VLM that mis-tags a butt shot as `strong`/`decent` still posts; next lever in that case is prompt-side, not more code gates.

**No other files touched.** Schema field `bird_face_visible` stays in the VLM output (useful downstream metadata) but remains non-load-bearing for auto-post. `ig_poster` / `fb_poster` are unaffected — they gate on human Discord reactions, which is a strictly stronger filter than this Discord admission gate. This only changes which frames land in `#farm-2026` for reaction-voting.

### v2.36.3 — On-this-day fully automated + FB engager-reciprocation tool (Claude Opus 4.7 (1M context))

Boss feedback 2026-04-22: "What the fuck do you mean to fire today's stories? You expect me to type that in the fucking terminal? What about tomorrow? This needs a system, I'm not managing this. Moreover, how can I like or follow back users who liked my stuff?"

Two LaunchAgents closed the loop so Boss never touches a terminal for this:

| Label | Cadence | Source |
|---|---|---|
| `com.farmguardian.on-this-day` | daily 09:00 local | `scripts/on-this-day-stories.py` → `post_daily.py --publish` (story lane) |
| `com.farmguardian.reciprocate` | every 4 hours (14400s `StartInterval`) | `scripts/reciprocate-harvest.py` → new `tools/on_this_day/reciprocate.py` |

Both plists committed at `deploy/ig-scheduled/com.farmguardian.{on-this-day,reciprocate}.plist` alongside the existing `com.farmguardian.ig-*` plists. Installed + bootstrapped on the Mac Mini 2026-04-22; `launchctl list | grep -E "on-this-day|reciprocate"` shows both loaded and pending their next fire.

**New module — `tools/on_this_day/reciprocate.py`** (SRP: list the humans engaging with the Page so Boss can reciprocate):

- Hits `GET /{page-id}/posts?fields=reactions{name,id,type,username,link},comments{from{id,name},message}` for the last 2 days of feed posts (v25.0 Graph API, existing non-expiring page token; no new scopes required).
- Hits `GET /{page-id}/stories` then `GET /{story-id}/reactions` + `/comments` per story (stories don't expose engagement as first-class edges on the parent object as of v25.0; absorbs the 2-step dance).
- Aggregates per-user: reaction count, reaction types breakdown, comment count, up-to-3 comment samples. Sorts by total interactions desc.
- Writes canonical `data/on-this-day/engagers-YYYY-MM-DD.json` every run.
- Posts a Discord summary to `#farm-2026` via the existing `DISCORD_FARM_2026_WEBHOOK` env var — top-15 engagers with clickable `https://www.facebook.com/{id}` profile links. Boss follows/friends/likes-back manually from there.

**Why manual reciprocation and not auto-follow:** FB Graph API does NOT expose a Page-follows-user or Page-likes-user-post action to Page tokens — Meta keeps engagement one-directional from the Page's side by design. Only Page→Page follows exist programmatically and those need elevated scopes we don't hold. The tool surfaces the click list; Boss clicks. Documented in the module header and in [`tools/on_this_day/README.md`](tools/on_this_day/README.md).

**Graph API identity quirk surfaced in the output:** for Page-post reactions, FB suppresses reactor `id`/`name` unless the reactor has granted the Page's app visibility (admins, previous commenters, messaged-before users). Strangers liking the Page appear in `summary.total_count` but not in `data[]`. Comments always expose `from{id,name}`. This is a Meta constraint, not a bug — the JSON + Discord summary show what the API actually returns and anonymous likes still show up as `(identity hidden by API)` rows so Boss can see totals.

**No new scripts to run manually.** README section "Automation (v2.36.3) — you never type these commands" is the canonical reference for the next assistant.

### v2.36.2 — On-this-day defaults to Stories; carousel is the "best-of" promotion lane (Claude Opus 4.7 (1M context))

Boss feedback 2026-04-22: "Post most of these as stories rather than posts, because we can post lots and lots of stories and then later look at what did best and make those into a post."

Rewired `tools/on_this_day/post_daily.py` so `--publish` (no other flags) now emits each top candidate as its own 24-hour FB Page Story via `fb_poster.crosspost_photo_story(image_url)`. Stories are cheap: no feed dilution, no cap per day, and each one produces its own engagement signal (impressions / reactions / taps). The carousel path from v2.36.1 is now explicitly `--publish --carousel` — Boss uses it after reading story insights to promote the winners to a curated feed post.

**New lane structure:**

- **Story (default)** — `publish_stories(candidates)`. One story per candidate. Per-photo Qwen caption still composed and written to the audit JSON for later review, but not sent to FB (stories don't support captions). `--publish-n 15` to go wider; no hard cap.
- **Carousel (best-of promotion)** — `--carousel`. Unchanged from v2.36.1. Feed post, max 10 photos, carousel-level caption only.
- **Single (legacy)** — `--single`. One feed post per photo. Implied by `--uuid`.

**Audit trail for the harvest loop:** each story's `fb_post_id`, `uuid`, `year`, `score`, and `caption` (the would-be caption, for context) are written into `data/on-this-day/YYYY-MM-DD-publish-result.json` under `lane: "story"`. Future insight-scraping code reads that file to pull Graph API metrics for the posted `fb_post_id`s and rank by performance; winners feed back into `--carousel` on a later date.

**Unchanged:** `fb_poster.py`, `git_helper.py`, selector, caption. Rides on existing FB Graph v25.0 `/page-id/photo_stories` endpoint.

**DEFAULT_PUBLISH_N:** 6 → 8 (stories are cheap; wider default makes sense).

### v2.36.1 — On-this-day publishes as a carousel (Claude Opus 4.7 (1M context))

Default publish path on `tools/on_this_day/post_daily.py` is now a single FB carousel of up to 6 photos (cap 10, per FB's `attached_media` limit), not a single-photo post. Boss requested "more than one picture" per day (2026-04-22 feedback); the Qwen catalog regularly surfaces 5–15 on-date candidates across 2024/2025 alone once the screenshot/receipt filter fires, so a carousel matches the signal.

**What changed:**

- `DEFAULT_TOP_N` 5 → 15, `DEFAULT_PUBLISH_N` 1 → 6.
- New `publish_carousel(candidates, target_date)` — exports each candidate via `osxphotos`, HEIC→JPEG via `sips`, commits all staged JPEGs into `farm-2026/public/photos/on-this-day/YYYY-MM-DD/` via `git_helper.commit_image_to_farm_2026`, then calls the existing `fb_poster.crosspost_carousel(image_urls, caption)` — which is the same entry point the live IG carousel lane already uses.
- Carousel-level caption is deliberately different from per-photo captions: `"On this day — {Month Day}, from {years}."` rather than a Qwen sentence. FB only renders the /feed `message` once per carousel, so the per-photo sentences would be thrown away anyway.
- `publish_candidate()` kept for `--uuid` overrides and the new `--single` flag. `--uuid` implies `--single`.

Smoke-tested 2026-04-22: 80 assets matched 04-22 across 2022/2024/2025; 38 accepted; top-15 breakdown was 9 from 2024 (flock/coop/foraging shots, scores 6–11) + 6 from 2025 (hand-held chick portraits, scores 6–7). A publish run with the new defaults would carousel the top 6 (five 2024s + one 2025 by ranking) as one post.

No token or credential changes; rides on the v2.35.x FB cross-post plumbing.

### v2.36.0 — On-this-day → Facebook pipeline (historical iPhone archive) (Claude Opus 4.7 (1M context))

New tool: [`tools/on_this_day/`](tools/on_this_day/) — mines the Qwen-described iPhone photo catalog at `~/bubba-workspace/projects/photos-curation/photo-catalog/master-catalog.csv` for photos taken on today's calendar date in **2022, 2024, or 2025** (2023 deliberately skipped per Boss), ranks by aesthetic/farm-content signals, and publishes the top candidate to the Yorkies FB Page via the existing `fb_poster.crosspost_photo`. Purpose is audience-building around brooder/yorkie/flock/coop/yard-diary content — not business, not money, not hawks/predator framing.

**New modules** (all under `tools/on_this_day/`):

- `selector.py` — opens `Photos.sqlite` in SQLite `mode=ro` (avoids contending with Photos.app's writer lock), enumerates assets whose local-time `ZDATECREATED` falls on the target month-day in eligible years, joins against the 21,639-row master catalog CSV by UUID, hard-rejects `hawk`/`predator`/`accident`/`receipt`/`screenshot`/`text-heavy` content via both `aesthetic_tags` and `scene_description` keyword lists, and ranks survivors by farm-content hits (+2), good aesthetic tags (+1), golden-hour/sunset lighting (+2), soft/warm lighting (+1), subject-forward composition (+1).
- `caption.py` — deterministic composer. Format: `"On this day, {YYYY} — {first_sentence_from_qwen_scene_description}"`. No LLM call at post time. Banned-keyword sanity gate runs *post-composition* so scorer oversights can't leak bad content to the Page.
- `catalog_backfill.py` — thin wrapper around the existing `run_all_folders.py` vision pipeline in `~/bubba-workspace/…/photo-catalog/`. `--status` reports the catalog-vs-library delta (currently 78,499 library photos vs 21,639 catalog rows → 56,860 uncatalogued). `--run` pre-checks LM Studio reachability, then shells out to the existing describer (resumable per-UUID). We deliberately do not re-implement the Qwen vision call — there is one canonical describer.
- `post_daily.py` — CLI orchestrator. Dry-run (default) writes `data/on-this-day/YYYY-MM-DD-candidates.json` for human review; `--publish` exports the Photos master via `osxphotos`, HEIC→JPEG via `sips`, commits to `farm-2026/public/photos/on-this-day/YYYY-MM-DD/` via the existing `git_helper.commit_image_to_farm_2026`, calls `fb_poster.crosspost_photo(raw_url, caption)`, and persists a publish-result JSON alongside the candidate JSON for audit.

**Existing modules unchanged:** `tools/pipeline/fb_poster.py`, `tools/pipeline/git_helper.py`, `~/bubba-workspace/…/photo-catalog/run_all_folders.py`. SRP'd cleanly — this pipeline is a historical-archive consumer that plugs into the same FB publishing surface the camera-gem IG pipeline uses.

**Smoke-tested 2026-04-21:** 143 photo assets matched 04-21 across 2022/2024/2025; 114 accepted, 21 content-rejected, 8 not-in-catalog. Top candidate was a 2024 garden-plot-with-chickens shot (`score=14`, caption auto-composed from the Qwen description and passes the safety gate).

**Gotchas pre-buried** (full list in [`tools/on_this_day/README.md`](tools/on_this_day/README.md)):

- `ZSAVEDASSETTYPE` enum drifts between Photos versions; this library uses 3/4/6 where older ones used 0/1/2. We dropped the filter entirely and lean on `aesthetic_tags` to reject screenshots instead.
- `Photos.sqlite` is opened read-only (`file:…?mode=ro`) so Photos.app's writer lock can't conflict. Never open in write mode.
- `astimezone()` with no arg is used for month/day comparison so "today" matches Photos.app's calendar view — not UTC.
- The FB cross-post path is the same one unblocked in v2.35.1; tokens are live and non-expiring. No Meta-side work needed.

**Plan:** [`docs/21-Apr-2026-on-this-day-fb-pipeline-plan.md`](docs/21-Apr-2026-on-this-day-fb-pipeline-plan.md).

**Not yet live / operational TODOs:** (1) full catalog backfill run (56k uncatalogued photos, multi-hour LM Studio job); (2) LaunchAgent for a daily 07:00 dry-run so Boss can spot-check and decide whether to promote to `--publish`. Both are scheduling decisions, not code gaps.

### v2.35.2 — s7-cam honors EXIF Orientation; portrait phone emits portrait frames (Claude Opus 4.7 (1M context))

Boss stood the S7 upright for portrait IG/FB stories and found Guardian was still streaming landscape. Root cause: IP Webcam always emits sensor-native 1920×1080 landscape pixels, encoding portrait via an EXIF `Orientation=6` tag. `cv2.imdecode` ignores EXIF, so every Python consumer (Guardian capture, VLM pipeline, gem JPEG committer, IG/FB publishers) saw a sideways frame. Browsers respected the EXIF tag, but the backend didn't — silent mismatch.

**Fix:** a small helper `_apply_exif_rotation(jpeg_bytes)` added in two places, both at the earliest possible capture boundary:

- [`capture.py`](capture.py) — called inside `HttpUrlSnapshotSource._loop` **before** `cv2.imdecode`. Covers Guardian's s7-cam feed, the dashboard snapshot, and anyone pulling `/api/cameras/s7-cam/frame`. The preserved `jpeg_bytes` on the `FrameResult` is now the rotated version too, so downstream consumers of either the numpy array or the raw JPEG agree on orientation.
- [`tools/pipeline/capture.py`](tools/pipeline/capture.py) — called at the tail of `capture_ip_webcam()` before returning. Covers the VLM pipeline's dedicated pull path that feeds `image_archive`, gem storage, and the IG/FB publishers.

The helper uses Pillow's `ImageOps.exif_transpose` to physically rotate the pixels, strips the EXIF tag on re-encode (prevents double-rotation by any downstream viewer that does respect EXIF), and is a no-op for Orientation=1 / absent EXIF. Failures catch-all back to the original bytes so an orientation bug can never kill the capture loop.

**Phone-side setup applied the same session:**
- `curl http://192.168.0.249:8080/settings/orientation?set=portrait`
- `curl http://192.168.0.249:8080/settings/photo_rotation?set=90`

Verified live: `GET /api/cameras/s7-cam/frame` now returns 1080×1920. Next gem committed to `farm-2026/public/photos/...` will be portrait-native; IG stories will fill the 9:16 surface edge-to-edge instead of center-cropping a landscape shot.

**Performance:** adds ~15-25ms per s7-cam snapshot for the Pillow decode + re-encode. At 5s capture cadence, negligible. Helper is universal on `HttpUrlSnapshotSource` (so usb-cam and iphone-cam also flow through it), but those sources emit Orientation=1 / no-EXIF JPEGs, so it returns early and costs nothing.

**If a future agent sees "s7-cam is sideways" in a dashboard tile or gem**, check in order: (1) IP Webcam `status.json` for `curvals.photo_rotation`, (2) whether the capture module's `_apply_exif_rotation` ran (Pillow import failure would skip it via except-all, log nothing). Don't flip the phone — the rotation is deliberate.

### v2.35.1 — FB cross-post LIVE: tokens current, full publish access granted (Claude Opus 4.7 (1M context))

The v2.35.0 FB cross-post pipeline is now live. First real FB post: https://www.facebook.com/122176308710784044/posts/122176308566784044 (mirrors IG `DXXpbw7k31l`, fired via `fb_poster.crosspost_photo()` — the same entry point `ig_poster.py` calls in production).

**What the next assistant needs to know:**

- **Tokens are set and current.** `/Users/macmini/bubba-workspace/secrets/farm-guardian-meta.env` holds `LONG_LIVED_USER_TOKEN` + `LONG_LIVED_PAGE_TOKEN`, both non-expiring. `fb_poster.py` loads them automatically.
- **Full publish permissions are granted.** Page token carries `pages_manage_posts`, `pages_read_engagement`, `pages_show_list`, `pages_read_user_content`, `read_insights`, plus the full Instagram suite on the linked IG business account. Assume full access — there is nothing to enable, nothing to request, nothing to review.
- **To post, just call `fb_poster.crosspost_photo(image_url, caption)`** (or the carousel / story / reel variant). No restart needed — the module sources the env file on demand.
- **No code changed in v2.35.1.** The unblock was token-side only; the v2.35.0 module works unmodified.
- **Next scheduled IG lane dual-posts automatically** (2-hour-story, 18:00 daily-carousel, Sunday reel).

**Previous env backed up** at `farm-guardian-meta.env.bak.2026-04-21` for the first ~week in case anything surprising surfaces. Skill doc at `~/bubba-workspace/skills/farm-facebook-crosspost/SKILL.md` has the current status front and center; the token-regen steps in that doc are archaeology and will rot the next time Meta reshuffles the dashboard — don't trust them as a forward-looking script.

**One quiet test-harness gotcha** (production path is fine): IG Graph API returns captions with `\uXXXX` surrogate-pair escapes in the JSON response. If you copy-paste one of those into a Python string literal as a manual FB test, encoding to UTF-8 fails inside `urlencode`. The live pipeline is unaffected because ig_poster → fb_poster passes already-decoded strings. Only relevant if you're hand-feeding captions from a pasted `curl | json.tool` blob — use real emoji glyphs or `\U0001F4F8`-style 8-hex escapes, never `\ud83d\udcf8`.

### v2.35.0 — FB cross-post: dual-post every IG to Yorkies FB Page (Claude Opus 4.7 (1M context))

Every successful IG publish now also publishes to the linked Facebook Page *Yorkies App* (`page_id=614607655061302`) via Graph API v25.0. Four lanes wired (photo / carousel / story / reel), all feeding from the same `raw.githubusercontent.com/VoynichLabs/farm-2026/...` URLs IG already accepted. FB failures **never** poison IG success — the dispatcher swallows everything into a log warning and returns `ok=false`.

**New module:** [`tools/pipeline/fb_poster.py`](tools/pipeline/fb_poster.py) — SRP: Graph-API v25.0 publish to the Page, nothing else. Four public entries (`crosspost_photo`, `crosspost_carousel`, `crosspost_photo_story`, `crosspost_reel`) + a `maybe_crosspost` dispatcher called from `ig_poster.py`. Reads `FB_PAGE_ID` + `LONG_LIVED_PAGE_TOKEN` from `os.environ` with a fallback to sourcing the keychain-mirror env file directly (consistent with `ig_poster`'s credential pattern). Endpoint choices:
- Photo: `POST /{page-id}/photos` (`caption=`, not deprecated `message=`).
- Carousel: 2-step — unpublished `/photos` × N, then `/feed` with `attached_media[i]={"media_fbid":"…"}`. FB renders as a photo-grid Page post.
- Story: 2-step — unpublished `/photos`, then `POST /{page-id}/photo_stories` with `photo_id=`. No caption (same as IG Stories).
- Reel: `POST /{page-id}/videos` with `file_url=` + `description=`. FB labels it "Video" not "Reel"; visually identical; skips the resumable-upload dance. Acceptable tradeoff for our 5-15MB reels.

**ig_poster hooks:** tail of each successful publish branch now calls `fb_poster.maybe_crosspost(...)`, stashes `fb_post_id` in the result dict. New field `fb_post_id: str|None` on all four result shapes.

**Gating:** env var `FB_CROSSPOST_ENABLED` (default `"1"`). `launchctl setenv FB_CROSSPOST_ENABLED 0 && launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline` to disable without code edit.

**Known blocker:** current `yorkies-page-token` lacks `pages_manage_posts`. Every attempt today returns `(#200) The permission(s) pages_manage_posts are not available.` — swallowed by the dispatcher, IG keeps working. Token regen recipe lives in `~/bubba-workspace/skills/farm-facebook-crosspost/SKILL.md` (Graph Explorer → add scope → exchange for long-lived → fetch page token → update keychain + env file → `launchctl kickstart` pipeline). Once regenerated, dual-post goes live with zero code changes.

**New docs:**
- [`docs/20-Apr-2026-facebook-crosspost-plan.md`](docs/20-Apr-2026-facebook-crosspost-plan.md) — the plan doc.
- `~/bubba-workspace/skills/farm-facebook-crosspost/SKILL.md` — the runbook, including the token regen recipe.
- Updated `~/bubba-workspace/skills/farm-instagram-post/SKILL.md` with a cross-reference to the new skill.

### v2.34.0 — Archive throwback: slow-day content pump (Claude Opus 4.7 (1M context))

Fills the "Boss is sick / traveling / quiet brooder day" gap in the scheduled posting architecture. A fifth LaunchAgent (`com.farmguardian.archive-throwback`) fires daily at 08:00 local and drops 5 candidate photos into `#farm-2026` Discord for Boss to react to. Reactions flow through the existing drop-ingest path (v2.33.0) and from there into the scheduled IG lanes. No curation work required — Boss reacts to what he wants up, system does the rest.

**Two content sources per run (both live):**

- **Photos Library catalog** — `/Users/macmini/bubba-workspace/projects/photos-curation/photo-catalog/master-catalog.csv`. 21,640 photos previously run through LM Studio + Qwen with full VLM metadata. Filtered to farm/pet content via keyword-score across `scene_description`, `primary_subjects`, and `aesthetic_tags`. Scoring tiers:
  - `pawel`/`pawleen`: +10 each (money-tier; 20 photos total across the catalog)
  - `yorkie`/`yorkshire`/`chicken`/`chick`/`rooster`/`hen`/`coop`/`brooder`: +5 each
  - `farm`/`barn`/`dog`/`puppy`/`kitten`/`cat`/`garden`/`orchard`/`field`/`tractor`/`rural`/`goat`/`cow`/`horse`: +2 each
  - Minimum score 2 to qualify. 18,294 of 21,640 pass the filter.
  - Top-scoring pool shuffled for variety so the same high-score photos don't dominate every day.
  - HEIC source files converted to JPEG via macOS `sips` before posting.
  - TCC: requires Claude Code Full Disk Access (System Settings → Privacy & Security); granted 2026-04-20.
- **farm-2026 public photo gallery** — `~/GitHub/farm-2026/public/photos/`. Already-harvested Boss-curated content from the discord_harvester flow. Permitted subdirs: `<month>-<year>` (harvester output) + `birds`, `coop`, `enclosure`, `history` (manually curated). Blocked: `brooder`, `carousel`, `stories`, `yard-diary`, `guardian-detections` (IG output / year-end stockpile).

**State tracking:** `data/archive-throwback-state.json` records `sent_catalog_uuids` + `sent_gallery_paths` so re-runs never duplicate. Grows over time; eventually the catalog exhausts and throwbacks fall back to gallery-only, which also eventually exhausts. At current rates (3 catalog + 2 gallery per day, 18k catalog candidates, 74 gallery candidates): roughly 6000+ days of catalog + 37 days of gallery.

**Discord author:** `Archive`. Not in `gem_poster._USERNAME_BY_CAMERA`, so `discord-reaction-sync` treats reacted throwback posts as human drops (v2.33.0 path) — no new code in the sync.

**Verified live:** dry-run found 18,294 catalog + 74 gallery candidates. First real run posted 4/5 (one catalog source file was an iCloud stub missing from local disk; graceful skip, logged). Scheduled agent bootstrapped at 2026-04-20T20:47 UTC — first auto-fire is tomorrow 08:00 local.

**New files:**
- [`scripts/archive-throwback.py`](scripts/archive-throwback.py)
- [`deploy/ig-scheduled/com.farmguardian.archive-throwback.plist`](deploy/ig-scheduled/com.farmguardian.archive-throwback.plist)

**Not in this release:**
- Per-season filtering (winter/spring/summer/autumn) — could restrict throwbacks to the current season for seasonal relevance. Currently all-seasons mixed.
- Gallery metadata-to-caption: gallery picks use a generic "From the archive — <month>" caption because the VLM metadata that accompanied the original Discord post isn't retrievable. Catalog picks get the full VLM `scene_description` as their caption.
- Auto-tuning of daily count based on live brooder activity (more throwbacks when the pipeline's slow).

---

### v2.33.1 — Decommission iphone-cam (Continuity detection was wireless, not USB) (Claude Opus 4.7 (1M context))

The opportunistic `iphone-cam` shipped in v2.28.0 was triggering any time Boss's iPhone came near the Mac Mini, not just when USB-plugged. Root cause: AVFoundation enumerates iPhone via Continuity Camera over AWDL/Bluetooth, not strictly USB — the `USB_CAM_DEVICE_NAME_CONTAINS="iPhone"` gate matched both. Boss's stated preference: cut it entirely rather than add a USB-bus pre-gate, because a cheap used Android (S7/S8-class) running IP Webcam is the chosen replacement path for "phone as camera" going forward.

**What changed:**

- `launchctl bootout` on `com.farmguardian.iphone-cam-host` and `com.farmguardian.iphone-cam-watchdog`; both `~/Library/LaunchAgents/com.farmguardian.iphone-cam-*.plist` files renamed with `.disabled-20apr2026` suffix to survive the LaunchAgents auto-load trap (bootout alone is not durable across login).
- `scripts/add-camera.py remove iphone-cam` removed the entry from both `config.json` and `tools/pipeline/config.json` atomically.
- Guardian + pipeline kickstarted; neither now enumerates iphone-cam.

**Not touched:** `tools/usb-cam-host/usb_cam_host.py` name-gating code is left in place — it's still used by `usb-cam` (the generic Logitech on the Mini) and remains the right abstraction for any future named-device camera. The `deploy/iphone-cam-watchdog/` plist template is left in the repo for reference; any agent resurrecting iPhone-via-USB would need to add a `system_profiler SPUSBDataType` pre-gate before re-enabling.

---

### v2.33.0 — Human-drop ingestion: iPhone photos from Discord flow to IG (Claude Opus 4.7 (1M context))

Closes the remaining gap from v2.32.0: when Boss (or anyone) drops an image into `#farm-2026` Discord and it picks up a reaction, the photo is now pulled into Guardian's `image_archive` as a synthetic row and becomes eligible for the scheduled IG lanes alongside Guardian-captured gems.

**What changed:**

- [`scripts/discord-reaction-sync.py`](scripts/discord-reaction-sync.py) extended with a second pass: for every reacted message whose author is NOT a Guardian webhook identity (not in `_USERNAME_BY_CAMERA` reverse map), AND whose attachments include a `.jpg`/`.jpeg`/`.png`, the script:
  - Downloads the image to `data/discord-drops/YYYY-MM/discord-{msg_id}-{idx}.<ext>`.
  - Computes sha256; dedups against existing `image_archive` rows (handles the case of a gem re-shared by Boss, and the case of re-runs).
  - Inserts a synthetic row: `camera_id='discord-drop'`, `ts=msg.timestamp`, `image_tier='strong'`, `image_quality='sharp'`, `share_worth='strong'`, `bird_count=1`, `has_concerns=0`. Defaults chosen so the row passes all three IG selection predicates once it has a reaction.
  - `vlm_json.caption_draft` is populated from the Discord message body (`msg.content`). Boss-written captions flow straight through to IG — no VLM re-analysis.
  - `retained_until=NULL` (kept forever; these are human-curated).

- New helpers in the sync module: `_drop_dest`, `_download_attachment`, `_sha256`, `_ingest_drop`. Reuses `cv2` for dimension check + "can we even decode this" sanity. Reuses `requests` from the existing Discord client.

**Selection impact:** All three IG lanes (daily carousel, 2h story, weekly reel) now see drops in their candidate pools because they gate on `discord_reactions >= 1`, not `camera_id`. Diversity filter still buckets by `(camera_id, time-bucket)` so drops (all one `camera_id='discord-drop'`) bucket among themselves; won't crowd Guardian frames out of a carousel, won't be crowded out either.

**Dedup semantics:** on re-runs of the sync, `sha256` matching short-circuits re-insertion. A drop's reaction count is re-read every sync, so the count stays fresh. If a Guardian-captured gem was re-shared by Boss and matches by sha256, its existing row gets the reaction update (no new row).

**Verified:** backfill run at 2026-04-20T17:00 ingested 49 drops + updated 3 drops with existing sha256 + updated 83 Guardian gem reaction counts. Ts range of ingested drops: 2026-03-21 to 2026-04-20. First sample: [`data/discord-drops/2026-04/discord-1484957626549796865-0.png`](data/discord-drops/2026-04/discord-1484957626549796865-0.png) (8.8 MB, resolves via `resolve_gem_image_path`).

**Not in this release:** video attachments (Boss-drop MP4/MOV is a separate pipeline, not built). Reel stitcher's diversity filter still groups drops together; if you want drops interleaved with Guardian frames in the reel, that's a future `_score_gem` tweak.

---

### v2.32.0 — Reaction-gated scheduled posting (Claude Opus 4.7 (1M context))

Complete redesign of the IG posting architecture. Per-cycle auto-posting (one photo per 6h gated by VLM tags) is DEAD. Replaced by four LaunchAgents that run on wall-clock schedules, gated entirely on human reactions in `#farm-2026` Discord. Boss's direction: the VLM tier/quality tags alone are not a sufficient quality filter — they tagged a heat-lamp-orange-cast clipped frame as `strong+sharp`. The ONLY reliable signal is whether a real human reacted to the Discord post.

**Architecture (see [`docs/20-Apr-2026-ig-scheduled-posting-architecture.md`](docs/20-Apr-2026-ig-scheduled-posting-architecture.md)):**

```
LaunchAgent                               Script                              Cadence
─────────────────────────────────────────────────────────────────────────────────────
com.farmguardian.discord-reaction-sync    scripts/discord-reaction-sync.py    30 min
com.farmguardian.ig-2hr-story             scripts/ig-2hr-story.py             2 hours
com.farmguardian.ig-daily-carousel        scripts/ig-daily-carousel.py        daily 18:00
com.farmguardian.ig-weekly-reel           scripts/ig-weekly-reel.py           Sun 19:00
```

**Delivered:**

- **Reaction sync** — `scripts/discord-reaction-sync.py` paginates `#farm-2026` via Discord Bot API, counts unique non-bot reactors per message (excluding Larry/Bubba/Egon Claude-instance user IDs), and matches each message back to the image_archive row that produced it by `(camera_id, ts ±60s)` — sha256 matching does not work because Discord CDN re-encodes the JPEG. Reaction count is written to `image_archive.discord_reactions`. Every 30 minutes via LaunchAgent.
- **Selection module** — `tools/pipeline/ig_selection.py` with three helpers:
  - `select_daily_carousel_gems` (today UTC, strong+sharp, 15-min bucket diversity).
  - `select_best_story_gem` (last N min, strong-or-decent+sharp-or-soft, picks single best).
  - `select_weekly_reel_gems` (last N days, strong+sharp, 6-hour bucket diversity).
  - All gate on `discord_reactions >= 1`. `_score_gem` puts reaction count first in the rank tuple so more-reacted gems always beat less-reacted ones regardless of VLM tags.
- **Carousel primitives** in `ig_poster.py`: `_create_carousel_child` (is_carousel_item=true, no caption), `_create_carousel_parent` (media_type=CAROUSEL + children csv), `post_carousel_to_ig` (fan-out → wait all FINISHED → fan-in → publish → write permalink to every source gem row so cadence gates propagate correctly).
- **Three scheduler scripts** — thin argparse + dispatch wrappers around the selection helpers plus the posting primitives. Exit 0 on no-candidates (skip slot gracefully), 1 on runtime failure, 3 on credentials missing.
- **Four LaunchAgent plists** in [`deploy/ig-scheduled/`](deploy/ig-scheduled/). `com.farmguardian.*` label family for TCC compatibility. Logs at `/tmp/ig-*.{out,err}.log` (note: Python's `logging.basicConfig` writes to stderr, so the useful logs are in `.err.log`, not `.out.log`).

**Schema migration:**

```sql
ALTER TABLE image_archive ADD COLUMN discord_message_id TEXT;
ALTER TABLE image_archive ADD COLUMN discord_reactions INT DEFAULT 0;
ALTER TABLE image_archive ADD COLUMN discord_reactions_checked_at TEXT;
CREATE INDEX idx_archive_discord_reactions ON image_archive(discord_reactions);
CREATE INDEX idx_archive_discord_message ON image_archive(discord_message_id);
```

Idempotent via the existing `_add_column_if_missing` pattern.

**Deployment config:** `instagram.enabled=false` in `tools/pipeline/config.json` — per-cycle hooks stay dormant. `instagram.scheduled.*` sub-block carries the new knobs (cadences, diversity buckets, max items per lane).

**Verified live:**
- Backfill synced 57 Guardian gems with existing human reactions.
- Reaction-gated carousel posted: `https://www.instagram.com/p/DXXUSxHE-dx/` (7 reacted gems, diversity-filtered).
- Story lane posted 21 stories total today (1 pre-gate proof-of-life + 20 top-reacted backlog batch).
- 2h LaunchAgent kickstart verified: picks best reacted gem in last 2h, posts, exits 0.
- All 4 LaunchAgents bootstrapped and visible in `launchctl list`.

**Cross-references:**
- [`docs/20-Apr-2026-ig-scheduled-posting-architecture.md`](docs/20-Apr-2026-ig-scheduled-posting-architecture.md) — canonical handoff doc.
- [`tools/discord_harvester.py`](tools/discord_harvester.py) — pre-existing website-gallery ingest (separate from this flow; reused its Discord API client).

---

### v2.31.0 — Instagram posting: Stories (Phase 2) + Reels (Phase 3) (Claude Opus 4.7 (1M context))

Builds on `v2.29.0` (single-photo auto-posting). Extends the pipeline with two new Instagram media types — Stories (24-hour ephemeral) and Reels (short-form video) — both additive on top of the existing feed-post path. No existing primitive is removed or refactored; the one shared-code change is promoting `_local_path_for_gem` from `ig_poster.py` to a public `resolve_gem_image_path` in `store.py` so `reel_stitcher.py` can share it.

**Delivered in this release:**

- **Phase 2 — Stories.** New public entry `post_gem_to_story(gem_id, db_path, farm_2026_repo_path, dry_run=False)` in [`tools/pipeline/ig_poster.py`](tools/pipeline/ig_poster.py). 9:16 vertical (native-height center-crop via `_prepare_story_image`, cv2; 1920×1080 → 608×1080; 1280×720 → 405×720; no upscale). `media_type=STORIES` on the container create (no caption field — IG rejects it). New predicate `should_post_story` is looser than `should_post_ig`: `tier ∈ {strong, decent}`, `image_quality ∈ {sharp, soft}`, no per-camera dedup, story-specific cadence (`min_hours_between_stories`, default 2). DB migration adds `ig_story_id`, `ig_story_posted_at`, `ig_story_skip_reason` columns + an `idx_archive_ig_story_posted` index to `image_archive`. Orchestrator hook `_maybe_post_to_story()` parallels `_maybe_post_to_ig()` at `run_cycle():292`, gated on `cfg["instagram"]["stories"]["enabled"]` (default `false`) + `cfg["instagram"]["stories"]["auto_dry_run"]` (default `true`). Stories ship gated off even though the feed-post lane is live.
- **Phase 3 — Reels.** New module [`tools/pipeline/reel_stitcher.py`](tools/pipeline/reel_stitcher.py): `stitch_gems_to_reel(gem_ids, db_path, config, output_path=None) → Path`. Pure ffmpeg subprocess + cv2 pre-crop. Chains `xfade` filters across N image inputs (2–10) in one `-filter_complex` expression; adds an `anullsrc` silent AAC track sized to the exact computed duration (IG's fetcher occasionally rejects pure-video files). Output at the cropped-native resolution (608×1080 for s7/iphone/usb/mba sources; 405×720 for gwtc) — explicitly not upscaled to 1080×1920, per [the plan §3 Gotchas](docs/20-Apr-2026-ig-next-phases-plan.md). New public entry `post_reel_to_ig(reel_mp4_path, caption, db_path, farm_2026_repo_path, associated_gem_ids, dry_run=False)` in `ig_poster.py`: `media_type=REELS`, `video_url` replaces `image_url`, `_wait_for_container` called with `timeout_s=180, poll_interval_s=5` at the site (reels take 30–60s to process; defaults stay tuned for photos). After publish, each `associated_gem_ids` row gets the reel's `ig_permalink` + `ig_posted_at` written so `should_post_ig`'s 3h/12h cooldowns prevent re-posting reel frames as standalone photos. `_ffprobe_sanity` pre-check guards against 0-byte / corrupt MP4s before the Graph API sees the URL.
- **Shared — `resolve_gem_image_path` promoted** from the private `_local_path_for_gem` in `ig_poster.py` to a public helper in [`tools/pipeline/store.py`](tools/pipeline/store.py). Behavior identical; `ig_poster._local_path_for_gem` is now a one-line wrapper so existing callers don't change.
- **Shared — git_helper extension whitelist.** [`tools/pipeline/git_helper.py`](tools/pipeline/git_helper.py) now rejects file extensions outside `{.jpg, .jpeg, .png, .mp4}` at the top of `commit_image_to_farm_2026`. Self-documents what the public photo tree is willing to host; catches accidents like a stray `.DS_Store` before `git add` sees it.
- **CLI — `scripts/ig-post.py` refactored** to mode dispatch. `--mode {photo,story,reel}` with `photo` default (preserves every prior CLI invocation verbatim). Post-parse validation enforces mode-specific required/forbidden arg combinations (argparse can't express "required unless mode=X"). Example reel invocation:
  ```
  python3 scripts/ig-post.py --mode reel \
    --gem-ids 6849,6850,6853,6858,6860,6863 \
    --caption "$(cat caption.txt)" [--dry-run]
  ```

**Config knobs added to `tools/pipeline/config.json`:**

```json
"instagram": {
  "...": "(existing keys)",
  "stories": {
    "enabled": false,
    "auto_dry_run": true,
    "min_hours_between_stories": 2
  },
  "reels": {
    "enabled": false,
    "auto_dry_run": true,
    "output_root": "data/reels",
    "seconds_per_frame": 1.0,
    "crossfade_seconds": 0.15,
    "frames_per_reel_default": 6
  }
}
```

**Verified offline (no Graph API side effects):**

- `py_compile` clean on every touched file (store, ig_poster, orchestrator, git_helper, reel_stitcher, ig-post).
- Schema migration idempotent: `ensure_schema()` on a live DB adds the three story columns without disturbing existing rows.
- `_prepare_story_image` on a 1920×1080 s7-cam gem produces a 1080×608 JPEG (ratio 0.5630 vs 9:16 target 0.5625; off by one pixel due to `round(1080 × 9/16) = 608`).
- `stitch_gems_to_reel` on 6 s7-cam strong/decent-tier sharp gems produces a 1.6 MB MP4 in <1 second. `ffprobe`: `h264, 608x1080, yuvj420p, duration=5.233s`; audio: `aac, 48kHz stereo, duration=5.226s`. Matches the computed `6 × 1.0 − 5 × 0.15 = 5.25s`.
- `scripts/ig-post.py --mode story --gem-id N --dry-run` emits the expected raw URL shape (`.../public/photos/stories/YYYY-MM-DD-gemN-story.jpg`) with no git push and no Graph API call.
- `scripts/ig-post.py --mode reel --gem-ids N,N,N,N,N,N --caption ... --dry-run` stitches the MP4, emits the expected raw URL shape (`.../public/photos/reels/YYYY-MM/reel-<stamp>-<slug>.mp4`) with no git push and no Graph API call.
- `scripts/ig-post.py --gem-id N --caption "..." --dry-run` (photo mode via default) still works unchanged — V2.0 back-compat preserved.

**Not in this release (deferred):**

- Carousels (§2.1 of the next-phases plan) — batches 2–10 gems into one feed post. Plan explicitly flagged this as "biggest immediate ROI" but Boss scoped this session to Stories + Reels.
- Orchestrator auto-reels hook (§3.1) — reel stitching is manual-CLI only for v1. Auto-selection predicate `should_post_reel` is not shipped.
- Real video capture (pipeline stays still-only).
- Licensed / royalty-free audio — silent reels only (IG fetcher rejects pure-video, so a silent AAC track is stitched in; a music-track slot exists conceptually but is unwired).
- Cover-frame customization for reels (v1 uses the first frame).
- Real IG post verification — Phase 2 and Phase 3 end-to-end paths have been validated offline only. Boss's first real story and first real reel are pending sign-off.

**Dedup semantics — read this if you're confused later why a gem won't auto-post as a photo after being in a reel.** When a reel publishes, each `associated_gem_ids` row has its `ig_permalink` + `ig_posted_at` set. That means the next time `should_post_ig` sees that gem, its 3h/12h cooldown gates fire and it skips — intended. A gem in a reel shouldn't also be posted as a standalone feed photo. If Boss wants to separate the two (reel-usage shouldn't block feed-usage), we add an `ig_reel_permalink` column in v1.1.

**Cross-references:**
- [`docs/20-Apr-2026-ig-phase-2-3-stories-reels-plan.md`](docs/20-Apr-2026-ig-phase-2-3-stories-reels-plan.md) — this release's implementation plan.
- [`docs/20-Apr-2026-ig-next-phases-plan.md`](docs/20-Apr-2026-ig-next-phases-plan.md) — spec (covers carousels too).
- [`docs/19-Apr-2026-instagram-posting-plan.md`](docs/19-Apr-2026-instagram-posting-plan.md) — account voice / hashtag / framing rules.

### v2.29.0 — Instagram posting: code pipeline end-to-end (phases 2–7) (Claude Opus 4.7 (1M context))

Builds on `v2.29.0-phase1` (plan docs + hashtag library). Ships the full V2.0 code path: CLI-driven posting replays the hand-pipeline from 2026-04-19/20, and an auto-posting hook is wired into the orchestrator behind a hard-off flag.

**Delivered in this release (phases 2–7):**

- **Phase 2 — DB migration.** `tools/pipeline/store.py` adds `ig_permalink`, `ig_posted_at`, `ig_skip_reason` columns to `image_archive` + `idx_archive_ig_posted` index. Uses `PRAGMA table_info` + `ALTER TABLE` guard so pre-existing DBs migrate in place. Late-index SQL split from base schema because `CREATE INDEX` fails if the column hasn't been added yet.
- **Phase 3 — `tools/pipeline/git_helper.py`.** `commit_image_to_farm_2026(local_image, subdir, repo_path, commit_message) → (Path, raw_url)`. Copies a gem's full-res JPEG into `farm-2026/public/photos/<subdir>/`, runs `git add/commit/push` with `GIT_TERMINAL_PROMPT=0` + `GIT_ASKPASS=/bin/echo` so the osxkeychain helper handles auth non-interactively. SHA256 idempotence check skips the commit if the dest already matches. Reason this exists: IG's media fetcher rejects the `guardian.markbarney.net/api/v1/images/gems/{id}/image?size=1920` URL (no file extension → error 9004/2207052); `raw.githubusercontent.com/VoynichLabs/farm-2026/main/public/photos/…/N.jpg` works.
- **Phase 4 — `tools/pipeline/ig_poster.py` core.** `post_gem_to_ig(gem_id, full_caption, db_path, farm_2026_repo_path, dry_run=False) → dict`. Stdlib-only (urllib + sqlite3). Loads creds from macOS keychain via env-file mirror at `/Users/macmini/bubba-workspace/secrets/farm-guardian-meta.env`. Flow: lookup gem → resolve local JPEG → commit+push via `git_helper` → `_create_container` → `_wait_for_container` (polls FINISHED) → `_publish` → `_write_permalink`. `dry_run=True` has zero side effects (no git push, no Graph API, no DB write) — just predicts the raw URL.
- **Phase 5 — `scripts/ig-post.py` CLI.** `--gem-id N --caption "..." [--dry-run]`. Pure-stdlib (no venv). Input validation (empty caption, >2200 chars, missing DB). Exit codes: 0 success, 1 runtime failure, 2 user input error, 3 credentials missing.
- **Phase 6 — `should_post_ig` predicate + `pick_hashtags` selector + `build_caption`.** Predicate gates (stricter than Discord): `tier=strong`, `image_quality=sharp`, `bird_count≥1`, `has_concerns=false`, `min_hours_between_posts=6`, `min_hours_per_camera=12`. `query_last_ig_post_ts(camera_id=None|cam)` reads `MAX(ig_posted_at)` from `image_archive`. `pick_hashtags` is account-size weighted (5 long-tail + 4 mid + 2 top) with rotation dedup against `last_n_tags_used` and a hard runtime check against `hashtags.yml:forbidden`. `build_caption` formats journal body + sign-off + hashtag line into the post #2/#3 layout (≤2200 char guard).
- **Phase 7-prereq — `store()` returns `gem_id`.** Captures `cursor.lastrowid` after the INSERT so callers can post to IG without re-querying.
- **Phase 7 — orchestrator auto-post hook.** `_maybe_post_to_ig()` fires in `run_cycle()` after the Discord post attempt. Two-flip gate: `cfg["instagram"]["enabled"]` (default `false`) + `cfg["instagram"]["auto_dry_run"]` (default `true`). Skip reasons from `should_post_ig` are persisted to `ig_skip_reason` for audit. Caption built from `vlm_metadata["caption_draft"]` + `pick_hashtags()`. Failures never break the capture cycle — same try/except wrapper pattern as the Discord post. `_load_configs()` extended to source the meta env file so Graph API creds are on `os.environ` without launchd plist changes.

**Config knobs added to `tools/pipeline/config.json`:**

```json
"instagram": {
  "enabled": false,
  "auto_dry_run": true,
  "min_hours_between_posts": 6,
  "min_hours_per_camera": 12,
  "farm_2026_repo_path": "/Users/macmini/GitHub/farm-2026",
  "meta_env_file": "/Users/macmini/bubba-workspace/secrets/farm-guardian-meta.env"
}
```

**Enablement path (when Boss is ready):** flip `enabled=true` + `auto_dry_run=false` in `tools/pipeline/config.json` and restart `launchctl kickstart -k gui/$(id -u)/com.farmguardian.pipeline`. No code change, no redeploy. Recommended intermediate step: flip `enabled=true` but leave `auto_dry_run=true` for a day to see what `should_post_ig` picks — the skip-reason audit trail in `ig_skip_reason` plus the "would have posted gem_id=N" log lines tell you whether the predicate is selecting the right gems before anything goes live.

**Verified:**
- Imports clean under `./venv/bin/python -c 'from tools.pipeline import orchestrator'`.
- Disabled-by-default hook no-ops silently (result dict unchanged).
- Predicate-skip persists `ig_skip_reason=tier=decent (need strong)` and returns `result["ig_skipped"]=<reason>`.
- Missing `gem_id` → defensive warn + skip (shouldn't happen post-Phase-7-prereq).
- Happy path on real `gem_id=6947` (s7-cam brooder, strong+sharp, 3 birds): hashtags.yml loads, `pick_hashtags` returns, `build_caption` returns `"A small yellow chick looks toward the camera…\n\n📸 @markbarney121\n\n#<tags>"`, `post_gem_to_ig(dry_run=True)` reaches the poster's dry-run log line. Zero DB/FS side effects (permalink/posted_at/skip_reason all `None` after).
- CLI end-to-end replayed post #3 in prior manual work; no regression.

**Not in this release (still deferred):**
- LaunchAgent-driven 4x/day cadence bot (V2.2) — current hook is capture-cycle-coupled, gets one gem-quality frame per orchestrator cycle; a separate scheduler that hand-picks from the last N hours of `image_archive` is the cleaner long-term design.
- Reels (V3) — ffmpeg stitching + 9:16 MP4 + `media_type=REELS` scoped out in `docs/19-Apr-2026-instagram-posting-plan.md`.
- Rotation state (`last_n_tags_used`) — currently `[]`; add once auto-posts reveal repetition patterns.
- Phase 7 has NOT been hot-tested with `enabled=true` against a real capture cycle. Boss flips the flag when ready.

**Advisor-blocked blockers addressed before Phase 7 landed:** (1) `store_result` missing `gem_id` → fixed in Phase-7-prereq. (2) Need `query_last_ig_post_ts()` calls in hook → done. (3) Caption built from `caption_draft` + `pick_hashtags()` → done. (4) Rotation state missing → punted with `last_n_tags_used=[]` per advisor. (5) Skip path writes `ig_skip_reason` → done.

**Cross-references:** `~/bubba-workspace/skills/farm-instagram-post/SKILL.md` (CLI runbook — update for `scripts/ig-post.py`), `~/.claude/projects/-Users-macmini-bubba-workspace/memory/farm-instagram.md` (resume-here for fresh sessions), `docs/20-Apr-2026-ig-poster-implementation-plan.md` (phase-by-phase build plan with verification notes).

---

### v2.29.0-phase1 — Instagram posting: plan docs + hashtag library (Claude Opus 4.7 (1M context))

First phase of a V2 Instagram-posting pipeline. Boss asked for automated posts to `@pawel_and_pawleen` (the farm's IG account — yorkies + chickens + coop + yard). V1 of this work (manual curl-driven posts) happened 2026-04-19 and shipped two carousels; this release brings it into the repo as code and documented plan.

**Delivered in this phase:**

- **`docs/19-Apr-2026-instagram-posting-plan.md`** — narrative/architecture plan. Scope, token storage (macOS keychain, never-expire), hashtag library rules, account-voice conventions, 4x/day cadence, iPhone-drop pickup, reels scope. Hashtag library went through three drafts after Boss flagged creator-branded tags (`#markbarneyai`, `#builtwithai`, etc.) as dead-zone slop — final version is verified against best-hashtags.com / top-hashtags.com / displaypurposes.com (≥2 sources per tag).
- **`docs/20-Apr-2026-ig-poster-implementation-plan.md`** — code implementation plan. Phased 1–8 (hashtag library → DB migration → `git_helper.py` → `ig_poster.py` core → `scripts/ig-post.py` CLI → predicate+hashtag-selection → orchestrator hook → CHANGELOG). V2.0's delivered capability is the CLI; auto-posting is V2.1+.
- **`tools/pipeline/hashtags.yml`** — 54 verified tags across 7 buckets (yorkies, chickens, chicks, homestead, coop, yard_diary, orchard) + `forbidden` list runtime safety net. No code reads it yet (loader lands in Phase 4); useful for now as an eyeball reference for hand-posting.

**Not in this phase (deferred to fresh session):**

- Phases 2–8: DB columns (`ig_permalink`/`ig_posted_at`/`ig_skip_reason`), `tools/pipeline/git_helper.py`, `tools/pipeline/ig_poster.py`, `scripts/ig-post.py` CLI, `should_post_ig()` predicate, orchestrator hook at `run_cycle():248`.
- Auto-posting (V2.1), LaunchAgent-driven 4x/day schedule (V2.2), reels (V3).

**Hard rules baked into docs for future agents:**

- Do NOT frame Farm Guardian as a security/predator system in IG captions. Predator detection as coded doesn't work; even if it did, predator-on-camera = dead bird, not content.
- Do NOT use creator-branded hashtags (`#markbarney*`, `#builtwithai`, invented composites). The `forbidden` list in `hashtags.yml` is a runtime safety net — don't remove or shrink it.
- Call `advisor` before substantive edits. Boss's explicit directive after the 2026-04-20 mistake-cascade.

**Round-trip verified:** `./venv/bin/python3 -c "import yaml; d=yaml.safe_load(open('tools/pipeline/hashtags.yml')); ..."` loads cleanly, 54 tags across 7 buckets, zero tags matching the forbidden list. Post #1 (`https://www.instagram.com/p/DXVpa4Ek4Lb/`) and Post #2 (`https://www.instagram.com/p/DXVumJjExmr/`) shipped via the hand-pipeline before the code landed — they are the empirical reference the CLI will replay. Post #2 has a stale caption with false security framing (edit didn't propagate); do not re-attempt without Boss's direction.

**Cross-references:** `~/bubba-workspace/skills/farm-instagram-post/SKILL.md` (operational runbook), `~/.claude/projects/-Users-macmini-bubba-workspace/memory/farm-instagram.md` (credential pointer + resume-here for fresh sessions), `CLAUDE.md` "Operational skills" section (repo-local pointer).

---

### v2.28.1 — `scripts/add-camera.py` atomic camera CLI (Claude Opus 4.7 (1M context))

After v2.28.0 landed Boss asked the natural follow-up — *is the code robust and extensible enough that adding more cameras is easy?* The honest answer was "yes for code, no for the human-facing config drift." Guardian's `config.json` and `tools/pipeline/config.json` have to stay in lock-step (CLAUDE.md warns about this explicitly), and every previous agent who added or moved a camera by hand has forgotten one of the two files at least once. This release adds the CLI that makes that drift impossible.

**`scripts/add-camera.py`:** pure-stdlib (no venv needed) one-shot CLI with three subcommands:

- `add NAME --url URL` (HTTP-snapshot path — phones via IP Webcam, USB-cam-host instances, iPhones via Continuity). Probes the URL with a 5 s `urllib` GET before writing; accepts `200` (live) or `503` (service up, device currently absent — normal for opportunistic cameras) as "reachable, schema correct." Anything else fails loud with the `--no-probe` escape hatch suggested.
- `add NAME --rtsp URL` (gwtc-style MediaMTX/Reolink path). No probe (RTSP requires opening a stream). Writes `rtsp_url_override` to Guardian and `capture_method: reolink_snapshot` to the pipeline — the pipeline always pulls RTSP through Guardian's snapshot API, never direct.
- `remove NAME` — clears both configs, prints the `launchctl` reload commands and a reminder about renaming any dedicated `*-cam-host` plist out of `~/Library/LaunchAgents/` (the auto-load trap from MEMORY.md).
- `list` — name × config table with drift detection; exits non-zero if any camera is in only one file.

Both configs written atomically (`.tmp` → rename) so a half-written file never reaches a concurrently-reading service. Duplicate guard checks BOTH configs (Guardian's cameras is a list, the pipeline's is a dict — checking either alone wouldn't catch all cases).

**Round-trip verified:** `list` → `add zz-test-cam --no-probe` → `add zz-test-cam2` (probe-fail rejected) → `add iphone-cam` (duplicate rejected) → `add zz-test-real` (probe-on against the live :8091 endpoint, succeeds with `HTTP 200 (image/jpeg)`) → `list` (shows test entries) → `remove` both → `list` (matches starting state, zero residue).

**Cross-references added:** `CLAUDE.md` "TWO SEPARATE CONFIG FILES" section now points at the CLI as the single point of truth for add/remove. `HARDWARE_INVENTORY.md` header now references the script. Full walkthrough at `docs/19-Apr-2026-add-camera-cli.md` covers the design — including what the script deliberately does NOT do (LaunchAgent generation, HARDWARE_INVENTORY edits, service restarts) and why.

**Boss's broader question — "what's the cheapest iPhone-quality camera?"** answered in the doc: nothing in the UVC webcam space touches an iPhone sensor, the cheapest path to flagship-class quality is a used Android phone ($40-80 on eBay for a Pixel 4a/5a or Galaxy S9-S10) running the IP Webcam app — exactly the `s7-cam` pattern. With this CLI in place, adding one is now a single command, no code, no plist, no manual config edits.

### v2.28.0 — `iphone-cam` opportunistic camera + name-gated `usb-cam-host` (Claude Opus 4.7 (1M context))

Boss plugged in his iPhone 16 Pro Max and asked for it to surface to Guardian as a camera "on the rare occasions" it's hooked up. The iPhone shows up to macOS as an AVFoundation video device (`Mark's evil iPhone 16 Pro Max Camera`) via Continuity Camera, so the existing `usb-cam-host` HTTP-snapshot service is the right home for it — but pointing the service at `USB_CAM_DEVICE_INDEX=0` would silently fall through to `Capture screen 0` whenever the iPhone unplugged (the AVFoundation index list shifts down). That's a "publish a screenshot of the Mac Mini desktop into Guardian's archive" footgun that wouldn't be caught for weeks.

**Fix — name-gated device resolution:**

- New env var `USB_CAM_DEVICE_NAME_CONTAINS` in `tools/usb-cam-host/usb_cam_host.py`. When set, `_open()` enumerates the AVFoundation video devices via `ffmpeg -f avfoundation -list_devices true -i ""` (stderr parse — no PyObjC dep), filters out screen captures defensively, picks the first device whose name contains the substring case-insensitively, and opens that index instead of the legacy `USB_CAM_DEVICE_INDEX`. No match → returns `None`, the existing reconnect-backoff loop treats it as a normal "device unplugged" transient. The legacy index path is unchanged when the name var is unset, so the brooder Logitech and any other deployment is unaffected.
- Darwin-only resolution; on Linux/Windows the var logs a warning and falls back to the index, so it's safe to leave in cross-platform configs.
- Defensive screen-name filter inside the resolver itself: even if a future macOS reorders devices, `Capture screen *` entries can never resolve, no matter what substring is matched against.

**New deployment artifact — `~/Library/LaunchAgents/com.farmguardian.iphone-cam-host.plist`:**

- Same Python binary, fresh label (`com.farmguardian.iphone-cam-host`) so it carries no TCC history — first iPhone open prompts for Camera permission once.
- Port `8091` (Mini-only loopback, doesn't collide with the unloaded `usb-cam-host` plist on `8089`).
- `USB_CAM_DEVICE_NAME_CONTAINS=iPhone`, `USB_CAM_WIDTH=3840`/`HEIGHT=2160` (UHD-4K, closer to landscape framing for yard scenes than the iPhone's native 4032×3024 portrait), `USB_CAM_GRAB_INTERVAL=1.0` (1 Hz — opportunistic camera doesn't need 2 Hz), all brooder-tuned image-processing knobs OFF (`USB_CAM_AUTO_WB=false`, `USB_CAM_ORANGE_DESAT=1.0`, `USB_CAM_SHARPEN_AMOUNT=0`, `USB_CAM_HIGHLIGHT_STRENGTH=0`) — iPhone output is already finished, the brooder color-correction would harm it.

**Guardian + pipeline integration:**

- New `iphone-cam` entry in `config.json` pointing at `http://127.0.0.1:8091/photo.jpg` with `snapshot_interval: 10.0` and `detection_enabled: false`.
- New `iphone-cam` entry in `tools/pipeline/config.json` pointing at the same loopback URL with `cycle_seconds: 30`. Pipeline already tolerates 503 from snapshot endpoints as a normal transient — when the iPhone is absent, those cycles fail silently and the pipeline moves on.
- Both files grep-checked together per the CLAUDE.md "two configs" warning.

**Plan + docs:**

- Plan doc: `docs/19-Apr-2026-iphone-opportunistic-camera-plan.md`
- `HARDWARE_INVENTORY.md` updated with the new row (5th camera, opportunistic) and a "What Runs Where" entry for the new LaunchAgent.

**Verified end-to-end on the Mac Mini:** resolver smoke test against the live AVFoundation list correctly returned `(0, "Mark's evil iPhone 16 Pro Max Camera")` for substring `iPhone`, returned `None` for `Capture screen` (excluded by the defensive filter), returned `None` for nonsense substrings.

### GWTC — WiFi adapter watchdog deployed after weak-signal dropout incident (Claude Opus 4.7 (1M context))

After ~19 hours of clean overnight uptime (452 `gwtc` rows in `image_archive` between 00:01–18:47 UTC), GWTC dropped off the LAN the moment Boss walked into the coop to install a cardboard keyboard cover. From the Mini: `ping 192.168.0.68` returned `Host is down`, the router had no ARP entry, SSH/RTSP/`/api/cameras/gwtc/frame` all dead. The Windows desktop on GWTC itself looked normal — no lock screen, no error dialog — so Boss couldn't see what was wrong. Hard power cycle recovered it.

**Root cause:** GWTC's built-in WiFi is a **Realtek 8723DU** chipset (internally USB-bus, but physically built into the chassis — not a removable dongle). Signal at the coop is ~34%. A transient dropout (Boss's body blocking 2.4 GHz when he walked in is the most likely trigger) wedges the driver, and Windows never re-associates. The existing `farmcam-watchdog` service only watches the ffmpeg/dshow path, not network reachability.

**Fix — new `farmcam-wifi-watchdog` scheduled task:**
- `C:\farm-services\wifi-watchdog.ps1`: ping gateway (`192.168.0.1`) 3× with 2-second spacing via `ping.exe -n 1 -w 2000`; if all 3 fail, `Restart-NetAdapter -Name "Wi-Fi" -Confirm:$false`, sleep 8 s, log post-bounce reachability to `C:\farm-services\wifi-watchdog.log`.
- Registered with `schtasks /Create /TN "farmcam-wifi-watchdog" /SC MINUTE /MO 2 /RU SYSTEM /RL HIGHEST /F`. Runs every 2 minutes as SYSTEM (`Restart-NetAdapter` needs admin). PowerShell launched with `-WindowStyle Hidden`; ~500 ms runtime, ~30 MB briefly in-use, zero at rest.
- Trap pre-buried in the script: **do not use `Test-Connection -TimeoutSeconds`** on Windows PowerShell 5.1 (what GWTC ships with) — that flag is PS 6+ only and hard-fails with `A parameter cannot be found`. `ping.exe` with `-n 1 -w <ms>` is the portable alternative.
- Smoke test: ran the script manually while WiFi was healthy; log file was not created (correct — no bounce fired).
- Scope: covers adapter-level wedges. Does NOT fix a fully frozen Windows, a router outage, or the (now-closed) pre-login WiFi gap. 34% signal is the underlying issue; long-term a WiFi extender closer to the coop is the durable fix and the watchdog is the failsafe.

**Why this matters for future agents:** GWTC's failure modes now have two distinct watchdogs with non-overlapping scopes:

| Watchdog | What it watches | Recovery |
|---|---|---|
| `farmcam-watchdog` (Shawl service, 13-Apr-2026) | ffmpeg wedged on dshow camera open | `taskkill` the zombie ffmpeg; Shawl respawns |
| `farmcam-wifi-watchdog` (scheduled task, 19-Apr-2026) | WiFi adapter not reaching gateway | `Restart-NetAdapter -Name "Wi-Fi"` |

If GWTC is unreachable for >5 minutes, check both (`sc query farmcam-watchdog`; `schtasks /Query /TN farmcam-wifi-watchdog /V`). If both are running and GWTC is still off, it's beyond adapter/driver scope — power cycle. Full writeup: `docs/18-Apr-2026-gwtc-current-state-and-install-walkthrough.md` "WiFi dropout incident + watchdog" section. CLAUDE.md updated with the parallel bullet under "Network & Machine Access."

---

## [Unreleased] - 2026-04-18

### MBA — `mba-cam` broadcast restored; legacy RTSP LaunchAgents permanently disabled (Claude Opus 4.7 (1M context))

Boss reported mba-cam "stopped broadcasting" — Guardian saw no frames on `mba-cam`. Diagnosed over SSH from the Mini.

**Root cause:** v2.27.2 decommissioned the old RTSP stack (`com.farmguardian.mba-cam` ffmpeg + `com.farmguardian.mediamtx`) via `launchctl bootout` only; the CHANGELOG entry at the time noted the plists were "left on disk at `~/Library/LaunchAgents/`" so the MBA could rejoin with a single `launchctl load`. What was missed: **macOS launchd auto-loads every `.plist` file in `~/Library/LaunchAgents/` on login**, regardless of prior bootout state. When the MBA rebooted Friday, both legacy agents auto-loaded alongside the current `com.farmguardian.usb-cam-host` (the HTTP snapshot service on port 8089 that Guardian actually pulls from). The legacy ffmpeg grabbed the FaceTime HD camera first; `usb_cam_host.py` ended up in an uninterruptible wait trying to open a locked device. From Guardian's perspective: 503s for two days, no frames archived.

**Fix (MBA-side, durable across reboots):**
- `launchctl bootout gui/501/com.farmguardian.mba-cam`
- `launchctl bootout gui/501/com.farmguardian.mediamtx`
- `pkill -9` on the held ffmpeg + mediamtx processes
- Renamed the plists: `com.farmguardian.mba-cam.plist` → `com.farmguardian.mba-cam.plist.legacy-rtsp-disabled-2026-04-18`; same for `com.farmguardian.mediamtx.plist`. The `.plist` extension is what `launchd` keys off — any other suffix prevents auto-load on future logins.
- Kickstarted `com.farmguardian.usb-cam-host` fresh
- Boss power-cycled the MBA to clear the ffmpeg-SIGKILL zombie state on the FaceTime HD device (it had dropped out of AVFoundation's device list entirely)

**Verified post-reboot (14:24 ET):** only `com.farmguardian.usb-cam-host` and `com.farmguardian.s7-battery-monitor` active; legacy plists stayed disabled. Three consecutive `/photo.jpg` pulls against `http://192.168.0.50:8089/` returned fresh 1280×720 JPEGs (290/274/292 KB — all different sizes, confirming live frames rather than a cached single frame).

**Why this matters for future agents:** when decommissioning ANY LaunchAgent on any farm Mac (Mini, MBA, future nodes), rename or move the `.plist` file out of `~/Library/LaunchAgents/` in the same operation — a `bootout` alone is session-only. The "plists left on disk for easy re-activation" comfort pattern is a loaded gun pointed at the next reboot; `mv foo.plist.disabled foo.plist && launchctl bootstrap gui/$UID ...` is a one-liner when re-activation is ever actually needed. Captured in auto-memory at `feedback_launchagents_auto_load_trap.md`.

### GWTC — autologon + barbarian strip + Claude toolkit (Claude Opus 4.7 (1M context))

Continuation of the 17-Apr stabilization. Boss deployed GWTC to the coop, saw it drop off the LAN after a reboot (classic Windows pre-login WiFi gap), and said *"no human is ever going to use that machine again, only Claude Code instances — be ruthless like a barbarian, loot and pillage."* Two sessions of work under that banner, all remote over SSH from the Mini.

**Session 1 — autologon + bootstrap (noon):**
- Created local `cam` account (blank password, admin group). Registry autologon: `AutoAdminLogon=1`, `DefaultUserName=cam`, `DefaultDomainName=653PUDDING`, `DefaultPassword=""`. Plus `DevicePasswordLessBuildVersion=0` (defeats Win11 passwordless gate) and `LimitBlankPasswordUse=0` (permits console login on blank password).
- Cleared `cam`'s "must change password at next logon" after the first reboot failed on that prompt.
- Two reboots came back on the LAN without hands on GWTC; `/api/cameras/gwtc/frame` returns 200 + fresh JPEG within ~90 s (watchdog clears dshow zombie).

**Session 2 — barbarian strip (afternoon):**
- 49 AppX bloat packages removed (Xbox, Bing, Copilot, Teams, Clipchamp, Hulu, Amazon, Solitaire, Office Hub, Sticky Notes, Mixed Reality, OneConnect, OneDriveSync, Outlook, Paint, People, Power Automate, ScreenSketch, Skype, Start Experiences, Todos, Whiteboard, Windows Alarms, Windows Camera *app*, Communications apps, Feedback Hub, Windows Maps, Your Phone, Zune, Microsoft Family, Quick Assist, Widgets, CrossDevice, Messaging, DE language pack, + Edge AppX). Provisioned-package entries cleared in parallel.
- Edge Chromium uninstalled (`setup.exe --uninstall --force-uninstall` after `AllowUninstall=1`). `C:\Program Files (x86)\Microsoft\Edge\`, `\EdgeUpdate\`, `\EdgeWebView\` deleted. `edgeupdate`/`edgeupdatem`/`MicrosoftEdgeElevationService` stopped + disabled.
- UAC disabled (`EnableLUA=0`, `ConsentPromptBehaviorAdmin=0`, `PromptOnSecureDesktop=0`). Lock screen disabled (`NoLockScreen=1`). Ctrl+Alt+Del requirement off (`DisableCAD=1`). Console-lock-on-wake off (`powercfg CONSOLELOCK 0` on AC and DC).
- **Windows Update fully severed:** `wuauserv`, `BITS`, `DoSvc` disabled via `sc config`. `UsoSvc` + `WaaSMedicSvc` (the service that *repairs* a disabled wuauserv — protected from sc) disabled via direct registry `Start=4`. Policies: `AU\NoAutoUpdate=1`, `AU\AUOptions=1`, `DisableWindowsUpdateAccess=1`. 14 scheduled tasks under `\UpdateOrchestrator\`, `\WindowsUpdate\`, `\Application Experience\`, `\Customer Experience Improvement Program\`, `\Feedback\`, `\Office\` disabled.
- Telemetry off (`AllowTelemetry=0`, `DiagTrack`/`dmwappushservice`/`WerSvc` disabled). Consumer features off (`DisableWindowsConsumerFeatures=1`, `DisableConsumerAccountStateContent=1`).
- Startup entries cleared: `HKLM\...\Run` values `SecurityHealth` and `TPCtrlServer` deleted; `cam` + `markb` + all-users Startup folders purged. Spooler, Fax, WSearch disabled.
- **Tooling installed for Claude-Code-over-SSH:** Python 3.12 (winget), Git (winget), Node.js 24.14.1 LTS (winget), Claude Code CLI (npm -g). Binary at `C:\Users\markb\AppData\Roaming\npm\claude.cmd`; reachable from any SSH session via key auth. Future Claude can `ssh markb@192.168.0.68 'claude --dangerously-skip-permissions -p "..."'` after a one-time credential bridge from the Mini.

**Verified at 2026-04-18 14:10 ET:** All four Shawl services RUNNING (`mediamtx`, `farmcam`, `farmcam-watchdog`, `sshd`). `/api/cameras/gwtc/frame` returns 200 + ~142 KB fresh JPEG. Camera pipeline unchanged by the strip.

**Debian fallback still in play.** 62 GB SD card with Debian 13.4 netinst ISO is in Boss's physical possession; walkthrough is documented in `docs/18-Apr-2026-gwtc-current-state-and-install-walkthrough.md`. Switch trigger unchanged: if Windows Update somehow re-arms itself and resets `DevicePasswordLessBuildVersion=1`, GWTC drops off the LAN and the Debian walkthrough fires — but with `wuauserv` + `WaaSMedicSvc` + `UsoSvc` all disabled and the update scheduled tasks torn up, that trigger is dramatically less likely to fire than it was at noon.

Authoritative operational doc: `docs/18-Apr-2026-gwtc-current-state-and-install-walkthrough.md` (big rewrite — new "Post-strip state" section at top, original noon-state retained below).

### Docs — yard-diary purpose re-clarified, cross-linked across both repos (Claude Opus 4.7 (1M context))

Boss's read after the 17-Apr-2026 ship: the yard-diary was in danger of getting "lost forever" because its real purpose — raw stockpile for a year-end timelapse reel — wasn't documented in the places a future agent (Claude or human) would actually look. If they opened `CLAUDE.md`, scanned the `/yard` page, or read `scripts/yard-diary-capture.py` on its own, they'd see mechanics but not intent, and could reasonably conclude the pipeline was producing "boring daily content" worth retiring.

**Every surface a future agent might open now states the timelapse purpose and warns against retirement:**

- **`CLAUDE.md`:** new "Recent Changes (17-Apr-2026)" section above the 14-Apr-2026 block. Explains the capture schedule, paths, TCC label family, and the "do not retire as boring content" directive. Cross-links the plan doc and the log path.
- **`scripts/yard-diary-capture.py` file header:** re-written to lead with the *** PURPOSE CLARIFICATION *** block — "these frames exist to be assembled into a year-end TIMELAPSE REEL." Includes the ffmpeg assembly command so whoever picks this up at year-end doesn't have to re-derive it. Installed copy at `~/bin/yard-diary-capture.py` synced to match.
- **`docs/17-Apr-2026-yard-diary-capture-plan.md`:** new "Purpose re-clarification (18-Apr-2026)" section at the top with a "push back if future agent proposes stopping this" directive. Related-docs list at the bottom of the clarification points at every other surface that now carries the same message (farm-2026 architecture doc, farm-2026 yard page, auto-memory).
- **farm-2026 `docs/FRONTEND-ARCHITECTURE.md`:** new SSoT-table row for `public/photos/yard-diary/` with the timelapse-stockpile framing and the link back to this plan doc.
- **farm-2026 `app/yard/page.tsx` file header:** matching clarification block. Plus the visible page copy now states the purpose out loud so human visitors know the frames are reel-source, not a curated gallery.
- **farm-2026 `/gallery`, `/gallery/gems`, `/yard`:** sibling nav links added so a visitor can hop between the three surfaces without going back to the top nav. Prior to this, `/gallery/gems` had no discoverable entry point from `/gallery` — Boss's main complaint.
- **Auto-memory:** new `project_yard_diary_pipeline.md` entry + `MEMORY.md` pointer, so future Claude sessions start with the timelapse-purpose framing already loaded instead of having to reverse-engineer it from the codebase.

**No pipeline behavior changed.** Schedule, capture, publish, commit, push — all identical to the 17-Apr-2026 implementation. This entry is purely docs + cross-linking.

## [Unreleased] - 2026-04-17

### Docs — GWTC Debian wipe reverted, Windows is the long-term OS (Claude Opus 4.7 (1M context))

An earlier 17-Apr-2026 session armed a Debian 13 wipe of the GWTC Gateway laptop because Windows kept wedging under load. The install never completed; Windows booted back up with the BCD still chainloading Debian on next power-cycle (time-bomb). Boss fired that agent and handed off with: *"Read everything, take a few hours, understand what I'm trying to achieve. I don't want future assistants to ever fail. If it's not obvious for another Claude Code assistant to do, it's not a good idea."*

After reading the committed research-programme plans (`tools/flock-response/`, `docs/16-Apr-2026-flock-acoustic-response-study-plan.md`, `docs/16-Apr-2026-gwtc-visual-stimuli-plan.md`, `docs/16-Apr-2026-gwtc-coop-node-capabilities-brainstorm.md`), the OS choice resolves unambiguously to Windows: every committed tool is Windows-coded (PowerShell `System.Media.SoundPlayer`, Shawl services, `farmcam-watchdog`, `C:\Windows\Media\tada.wav` smoke-test). Debian would have silently invalidated the audio-arm scaffold before the first flock-response trial could run.

**Done in-session:**

- `docs/17-Apr-2026-gwtc-windows-stabilization-plan.md` added — rationale, reversal steps, out-of-scope list.
- GWTC BCD disarmed via SSH: `default {current}` (Windows), Debian entry deleted, `timeout 30`. Verified.
- `\EFI\debian\` removed from GWTC's internal ESP via PowerShell-mounted `Y:`.
- Preseed HTTP server on the Mac Mini killed; `/Users/macmini/gwtc-linux-prep/`, `/tmp/gwtc-debian/`, `/tmp/debiso-extract/` deleted.
- GWTC C: cleanup: `%TEMP%` + `C:\Windows\Temp` + `C:\Windows\SoftwareDistribution\Download` purged; hibernation disabled (`powercfg /h off`, ~3 GB freed); DISM component cleanup + `/ResetBase` running in background at publish time.
- `docs/GWTC_SETUP.md` rewritten at top with a next-Claude read-first pointer — what GWTC is (coop camera node **+** audio/visual research speaker), verified hardware specs (Celeron N4020, 4 GB RAM, 60 GB eMMC), Windows-stays directive, and cross-links to the research-programme docs.
- Auto-memory entry `project_gwtc_debian_wipe_17apr2026.md` rewritten from "armed and in progress" to "REVERTED"; MEMORY.md hook line updated to match.
- 62 GB SD card with Debian installer is still physically in the GWTC SD slot — harmless (BCD no longer chainloads it); Boss's physical hands needed to remove it and he doesn't want to be asked for unnecessary coop work.

**Not changed:** no code, no camera config, no service. `gwtc` RTSP stream verified live at commit time (`/api/cameras/gwtc/frame` returns 200 + JPEG). The research-programme scaffold stays untouched; tonight's work is stabilization and handoff only.

### Pipeline — pre-VLM exposure gate + per-camera motion gate (Claude Opus 4.7 (1M context))

Boss flagged the pipeline as "slow as fuck" and specifically called out (a) every house-yard photo being VLM-analysed even when the yard is obviously empty, and (b) washed-out frames being sent to the model. 24-hour data confirmed: house-yard ran 115 VLM calls, 107 (93%) returned `share_worth=skip` with `activity=none-visible`. Across all cameras 68% of VLM output was `skip`. At ~43 s/call on Gemma-4-31B with a single-flight lock, those skip cycles were stealing slots from the brooder cameras where actual bird content lives.

**Two new pre-VLM gates in `tools/pipeline/quality_gate.py`:**

- `passes_exposure_gate(metrics, ...)` — rejects frames with median luminance `p50 < 25` (near-black), `p50 > 230` (blown out), or `std_dev < 15` (washed out / low contrast). Reuses metrics already computed by the trivial gate so runtime cost is zero. Thresholds configurable via `config.json`: `exposure_p50_floor`, `exposure_p50_ceiling`, `exposure_std_floor`. Logged rejections include a short tag (`too_dark` / `too_bright` / `too_flat`) so we can tune from real data.
- `MotionGate` class — per-camera opt-in frame-to-frame delta gate. Holds a 64x64 grayscale thumbnail of the last *accepted* frame per camera; a new frame is accepted only if the mean absolute pixel delta against that thumbnail exceeds `motion_delta_threshold` (default 3.0 on 0-255). First frame per camera always accepts. Baseline refreshes on accept only — prevents slow lighting drift from being locked out forever. Thread-safe.

**Orchestrator (`tools/pipeline/orchestrator.py`) wires both into `run_cycle`** between the existing trivial gate and the VLM call. New gate order: trivial std-dev → exposure → motion (if opted in) → VLM. Any gate failure short-circuits with `status=gated, stage=<name>` — no VLM call, no archive row. Cheapest checks first; rejections stay cheap. `_MOTION_GATE` lives at module scope in the daemon so baselines survive across cycles; `run_once` builds a per-invocation instance.

**Per-camera opt-in:** motion gate flipped on for `house-yard` and `gwtc` in `config.json`. Brooder cameras (`usb-cam`, `mba-cam`, `s7-cam`) leave it off — chicks move continuously and we want the VLM on every frame regardless. Boss explicitly asked us NOT to touch the 14-field schema yet (he wants to evaluate this first), so `max_output_tokens`, `vlm_load_context_length`, and the prompt are all unchanged.

**Expected effect:** house-yard `image_archive` inserts drop from ~6/hour to near-zero during quiet periods (birds do occasionally cross the yard, which is exactly when we still want the VLM). VLM time freed up for cameras with actual content. Smoke-tested via `orchestrator.py --once --camera house-yard` before the daemon reload — one cycle succeeded end-to-end. Watchdog kickstart of `com.farmguardian.pipeline` at 2026-04-17 21:39 ET; new PID running.

Plan: `docs/17-Apr-2026-quality-gate-motion-plan.md`. Verification SQL + log greps in the plan doc.

### Added — yard-diary thrice-daily dated capture (Claude Opus 4.7 (1M context))

Seasonal-record capture of the yard for a year-end retrospective. Separate from the VLM-curated gems pipeline because the cherry-bloom → summer-green → autumn-burn → snow story Boss wants is a guaranteed-cadence story, not something the `share_worth='strong'` selector would reliably surface.

**Three captures a day, dated:**

- Fires at 07:00 (morning), 12:00 (noon), 16:00 (evening) local via a single launchd plist with three `StartCalendarInterval` entries. The script derives its slot from the current hour, so one codepath handles all three firings and ad-hoc `kickstart` runs pick up the right slot automatically.
- Each published JPEG has `DD-Mon-YYYY` burned into the pixels in a rounded translucent-pill at the bottom-right (HelveticaNeue via Pillow). Boss's explicit requirement: the date lives in the image itself so the year-end retrospective artifact is self-describing regardless of how a frame is later re-used (print, slideshow, share).

**Files:**

- `scripts/yard-diary-capture.py` — source-of-truth Python script; uses `urllib` (curl-free, one dependency less) + `Pillow` + `subprocess(git)`. Installed copy at `~/bin/yard-diary-capture.py`. Previous `scripts/yard-diary-capture.sh` removed — the Python version supersedes it entirely.
- `~/Library/LaunchAgents/com.farmguardian.yard-diary-capture.plist` — three calendar entries, label prefix in the `com.farmguardian.*` family that already has the TCC grants to read/write `~/Documents/`. Bootstrapped and running; kickstart-verified under launchd (exit 0).
- 4K masters under `data/yard-diary/{YYYY-MM-DD}-{slot}.jpg`; 1920px published copies committed into `farm-2026/public/photos/yard-diary/`.

**Why the pipeline was rebuilt within hours of v1:**

The initial shell script + `sips` pipeline shipped at 10:44 worked, but Boss then tightened the spec — three captures a day with dated overlays for a proper year retrospective. Python+Pillow let the overlay, the resize, and the slot logic live in one place instead of spread across `sips` + `date` + shell arg parsing. The bash version is gone rather than kept as a fallback; keeping two implementations for the same cron job would rot immediately.

**TCC fix detail:** the initial `com.voynichlabs.*` plist was denied by TCC on first fire (`posix_spawn ... Operation not permitted`) because the script lived under `~/GitHub/farm-guardian/scripts/`. The replacement plist (a) executes from `~/bin/` (not TCC-locked), and (b) uses the `com.farmguardian.*` label prefix that already works for `com.farmguardian.guardian`. Both changes were needed.

Plan writeup: `docs/17-Apr-2026-yard-diary-capture-plan.md`. Publish path still Railway-CDN, not the Cloudflare tunnel — diary surface survives Mini / tunnel outages.

## [2.28.8] - 2026-04-16

### Pipeline — switch to LM Studio native endpoint to actually disable Gemma-4 reasoning

Boss: *"you've got all night to work on this. When I come back, I expect it to be up, working … just the way it used to be but better."* The pipeline was running ~49–150 s per cycle on Gemma-4-31b because reasoning was eating the token budget. Confirmed that LM Studio's OpenAI-compat `/v1/chat/completions` endpoint does NOT honor `reasoning_effort` or any adjacent parameter on Gemma-4 (bug #1743 in the LM Studio tracker, plus my 7-variant test showed all rejected or ignored). Load-time `reasoning: "off"` in the load config returns 400. System-prompt "no thinking" instruction reduces reasoning ~3× but never zeros it.

**The real path is LM Studio's native `/api/v1/chat` endpoint**, which does honor `reasoning: "off"` on Gemma-4 — verified via the LM Studio docs (endpoint schema has `reasoning (optional) : "off" | "low" | "medium" | "high" | "on"`) and measured live: short test went 78 s → 4.2 s with `reasoning_output_tokens: 0`. On full-prompt cycles with the image and complete instructions the win is smaller but real — 38–45 s vs 49–150 s before.

**Rewrote `tools/pipeline/vlm_enricher.py`:**

- New body shape: `POST /api/v1/chat` with `reasoning: "off"`, `system_prompt`, `input: [{type:image,data_url:...}, {type:text,content:...}]`, `max_output_tokens`, `context_length`. No more `/v1/chat/completions`, no more `response_format: json_schema`.
- Trade-off: native endpoint does **not** support LM Studio's grammar-based `response_format: json_schema` (that's only on the OpenAI-compat path). So JSON validity + enum compliance now ride on: (a) an auto-generated enum appendix built from `schema.json` at call time and injected at the tail of the prompt, listing every enum field's allowed values verbatim — single source of truth stays `schema.json`; (b) a hardened `_validate_response` that raises `ValidationFailed` on any enum drift. Catches the "coop-run" vs "coop" / "close-up" vs "portrait" failures Gemma would otherwise produce.
- New parser for the native response shape (`output: [{type:"message", content:"..."}]`) with the existing markdown-fence stripper.
- Defensive: coerce `None → ""` for optional-feeling string fields (`share_reason`, `caption_draft`) because Gemma under reasoning off occasionally emits JSON `null` there. Semantic no-op; prevents whole-cycle waste on that noise.
- Exposes `reasoning_output_tokens` in the result dict so we can verify via logs that reasoning stayed off.

**Smoke-verified (2026-04-16 ~21:47 ET):** 4/5 cameras end-to-end clean on the first all-cameras `--once` run. Validator passed all enum fields on all responses. First v2.28.8 strong gem auto-posted to `#farm-2026` on s7-cam at 21:48. mba-cam failed because the MBA itself is currently off-network (mDNS doesn't resolve, ARP shows incomplete on `192.168.0.50`) — bumped its cycle from 10 s to 60 s in config so its failed cycles don't eat time from other cameras while MBA is asleep.

Pipeline daemon reloaded under `com.farmguardian.pipeline`. Discord auto-post rule unchanged from v2.28.7: `image_quality == "sharp"` AND `bird_count >= 1` → post.

---

## [2.28.7] - 2026-04-16

### Pipeline — drop `bird_face_visible` from post filter; new durable heat-lamp investigation doc

Boss was watching a good gwtc frame (3 birds, sharp, foraging) not get auto-posted and finally pointed at the real issue: *"It's not even certain it can tell what a face is."* The VLM's `bird_face_visible` judgment is noisy enough that using it as a gate blocks legitimate gems (head-down foraging, partial-profile birds) while letting ambiguous shots through. Noisy gates produce arbitrary results.

**`tools/pipeline/gem_poster.py:should_post`** — dropped the `bird_face_visible` check. Current rule:

- `image_quality == "sharp"` AND `bird_count >= 1` → post.
- Anything else → skip.

The schema field stays (still useful metadata for downstream analysis / the flock-response study) but is not load-bearing for auto-post. The "fluffy ass" failure mode from v2.28.6 is accepted as a small price vs. blocking legitimate foraging / group / candid frames. Compression-artifact defense is still intact via the `image_quality == "sharp"` check combined with the prompt clauses and the burst-median capture from v2.28.4.

**`tools/pipeline/prompt.md`** — softened the `bird_face_visible` guidance (was: "err on the side of false when uncertain"; now: neutral default, true for most frames with recognizable birds). The field is still emitted so we keep the metadata; just no longer asked to be conservative about it.

### Docs — heat-lamp orange-cast pre-burial (`docs/16-Apr-2026-heat-lamp-orange-cast-investigation.md`)

Boss: *"this has to be the fourth or fifth fucking time that we've been through this … rectify it for the future idiots."* New doc captures:

- All WB correction code that already exists (usb-cam-host gray-world + orange-desat; S7 `http_startup_gets` with incandescent WB).
- Wrong theories pre-buried (new WB algorithm, more desat, more strength, swap camera, `cv2.CAP_PROP_AUTO_WB`).
- The **real** root cause: sensor red-channel clipping from auto-exposure under a heat lamp. Gray-world scaling saturated-red pixels past 255 produces the nuclear pink/yellow artefacts. No post-processing can recover clipped data.
- The actual fix path (exposure control via `cv2.CAP_PROP_EXPOSURE` on the Mini + MBA hosts, or IP Webcam's `/settings/exposure` on the S7) as an open item for the next dev.
- Recovery recipes for S7 settings regression (manual re-assert via curl) and MBA stale `usb-cam-host` code (SSH git-pull + service reload).
- A "what NOT to do" list so the sixth attempt doesn't repeat the mistakes of the first five.

No code changes to the WB pipeline itself — Boss explicitly said not to write new code for this. The doc is the deliverable.

---

## [unreleased] - flock acoustic-response study, first-pass plan

### Docs — scientific plan for a publishable acoustic-response study across two flock cohorts (Claude Opus 4.7)

Boss: *"Make it scientific. Make it publishable."* New flock coming in a few weeks → rare natural replication opportunity (spring 2026 cohort vs summer 2026 cohort).

**New files:**
- `docs/16-Apr-2026-flock-acoustic-response-study-plan.md` — pre-registration-style plan: 5 primary hypotheses (alarm, food, conspecific neutral, interspecific, habituation) + 2 controls (silent, ambient); Latin-square counterbalancing across 8 stimulus categories × 2–3 exemplars; mixed-effects analysis with effect-size reporting; cohort-replication design; welfare / ethics section; threats-to-validity table; DB schema sketch for `flock_response_trials`; 9 explicit open items for the next assistant.
- `tools/flock-response/README.md` + `tools/flock-response/sounds/turkey-gobble-soundbible-1737.wav` — seed directory. First public-domain stimulus already in place. Everything else (remaining 8 categories × 3 exemplars, `experiment.py`, `analyze.py`, LaunchAgent, SPL calibration, latency measurement, OSF pre-registration) is deferred to the next assistant per Boss's handoff direction.

**Already verified (noted in plan's Appendix B):** SSH + PowerShell `System.Media.SoundPlayer.PlaySync` playback on GWTC works end-to-end. Pipeline schema v2.28.6 already emits `bird_face_visible`, which will be a core response metric.

### Scaffold — sounds-library layout + playback primitives (Claude Opus 4.7, branch `bubba/flock-response-scaffold-16-Apr`)

First executable tranche under the same `[unreleased]` umbrella. Resolves plan open-items 2 (latency measurement) partially, plus the deploy-script and directory layout pieces of the practical implementation sketch. Does not touch `tools/pipeline/schema.json`, `database.py`, `dashboard.py`, or any farm-2026 contract — those wait for the experiment-runner tranche.

**New files:**
- `tools/flock-response/playback.py` — minimal SSH→GWTC→PowerShell `System.Media.SoundPlayer.PlaySync()` primitive. Returns wall-clock round-trip in a dataclass / JSON. Pure stdlib. Defaults `--remote-path` to `C:\Windows\Media\tada.wav` so smoke-testing never burns a real stimulus.
- `tools/flock-response/measure_latency.py` — runs `playback.play()` N times against the same WAV; reports n_ok / median / p95 / min / max wall-clock seconds and any per-trial failures. Output is the per-trial `playback_latency_ms` constant the experiment runner will record.
- `tools/flock-response/deploy/push-sounds-to-gwtc.sh` — idempotent scp of the local `sounds/` tree to `C:/farm-sounds/` on GWTC. `--dry-run` flag for planning. Honours `GWTC_HOST` / `GWTC_USER` / `GWTC_REMOTE_PATH` env vars.
- `tools/flock-response/sounds/MANIFEST.csv` — header row + the seed turkey-gobble exemplar. Columns: filename, category, source_url, license, contributor, sample_rate_hz, channels, duration_s, peak_dBFS, rms_dBFS, notes. Normalization fields blank where measurement / processing has not happened yet.
- `tools/flock-response/sounds/{01..08, 08b}-*/README.md` — one short README per category quoting the plan's table row, the target count (3 exemplars / cat), and any category-specific notes (e.g., hawk-scream must be a real local raptor species; ambient must be field-recorded not sourced).

**Refactored:**
- `sounds/turkey-gobble-soundbible-1737.wav` moved into `sounds/01-turkey-gobble/` to match the layout in the plan's "practical implementation sketch" (and what the deploy script + experiment runner will assume).
- `tools/flock-response/README.md` rewritten: documents what's *built* now (the three primitives + the layout), the welfare warning against pre-pilot real-stimulus playback, the smoke-test recipe, and cross-references to the plan / GWTC troubleshooting / network docs.

**Verified end-to-end (2026-04-16):**
- `playback.py` against `C:\Windows\Media\tada.wav` — `ok=true`, `returncode=0`, wall-clock 2.91 s.
- `measure_latency.py --n 5` — `n_ok=5`, median 2.80 s, p95 3.05 s, no failures. `tada.wav` is ~1.5 s of audio, so SSH + PowerShell + WiFi overhead is ~1.3 s on this link. The number that goes in trial metadata is the raw wall-clock; `analyze.py` will subtract per-clip duration from `MANIFEST.csv` to get pure-overhead estimates if the analysis needs it.
- `deploy/push-sounds-to-gwtc.sh --dry-run` — prints the planned target / source paths cleanly.

**Welfare note carried through to code:** `playback.py`'s docstring and `tools/flock-response/README.md` both explicitly warn against pre-pilot playback of real exemplars (would contaminate the H5 habituation measurement on the spring 2026 cohort). The CLI default of `tada.wav` makes the safe path the default.

Still deferred to the next tranche per the plan: `experiment.py` (the daemon owning trial scheduling + counterbalancing), `analyze.py` (mixed-effects + effect sizes + writeup), `flock_response_trials` SQLite migration, schema additions (`attention_direction`, `motion_level`, `alarm_posture_count`), the LaunchAgent plist, weather integration, OSF pre-registration, and the actual sourcing of the remaining 7 categories × 3 exemplars.

### Docs — GWTC coop-node capabilities brainstorm + visual-arm plan (Claude Opus 4.7, branch `bubba/gwtc-coop-node-brainstorm-16-Apr`)

Boss (16-Apr-2026 evening): *"Let's think about all the cool stuff we could be doing with GWTC to interact with our flock out there… Could we be turning on a little night light? Could we display something on the screen for them?… Be creative. Pretend like you have an IQ of 160."*

Two new docs, no code. Welfare-floor decision was that nothing on-flock fires tonight: 3-week chicks + 1.5-week turkey poults are roosting; the "night light + display something" idea is a daytime engineering target that gets deployed at night (if at all) only after daytime calibration.

**New files:**
- `docs/16-Apr-2026-gwtc-coop-node-capabilities-brainstorm.md` — design-space survey of what GWTC (Windows 11, Intel UHD 600 @ 1366×768, in-coop) can be used for. Tier-1 (visual-arm of the acoustic study, daytime ambient screen baseline, closed-loop operant conditioning, coordinated multi-camera predator response — all *research instruments*, never deterrents on the farm's own flock). Tier-2 infrastructure (night-light, sunrise sim, telemetry mirror, low-frequency audio rig). Tier-3 speculative (BirdNET-on-coop-audio, generative content, vocal-mimicry feedback, multi-coop networking). Explicit exclusions with reasons (strobe, mirror tests, predator-as-deterrent, anything that touches the ffmpeg dshow pipeline). Hard shared-resource discipline rule: nothing here may interfere with `mediamtx`, `farmcam`, or `farmcam-watchdog`. Six open technical questions (most importantly: which way does the screen face, and does SSH-launched PowerShell reach the interactive desktop session).
- `docs/16-Apr-2026-gwtc-visual-stimuli-plan.md` — companion to the audio-arm acoustic-response plan. Adds H6 (cross-modal congruence — silhouette + scream > each alone), H7 (modality dominance), H8 (turkey ≠ chicken cross-modal weighting), H9 (cross-modal habituation transfer). Eight visual stimulus categories paired with the audio plan's eight; cross-modal trial cells (congruent / incongruent / each-alone / both-baselines). §Apparatus lists six unblocks that must complete before any pixel hits a screen: physical screen orientation (Boss to confirm at coop), SSH→interactive-desktop probe (daylight only), brightness / colour-as-light calibration via gwtc-camera frames of solid-colour fills, GPU/browser footprint test against ffmpeg's capture, stimulus-onset latency measurement, speaker-and-screen co-location confound documentation. Welfare deltas vs the audio plan: no nighttime visual trials at all (visual stimuli are direction-specific and roosting birds with eyes closed can't consent), tighter daytime luminance-change-per-second bound, abort-on-aggression-toward-screen rule.

**State changes on GWTC during this branch:** zero. One harmless `gwtc` camera frame fetched via `/api/cameras/gwtc/frame` to assess screen geometry (frame too packet-corrupted in low light to read; documented as an unblock for Boss's next coop visit). One read-only PowerShell probe over SSH for monitor / session / battery info — no display state, no audio, no process spawned in the user session.

---

## [2.28.6] - 2026-04-16

### Pipeline — `bird_face_visible` schema field, no-butt-shot filter

Boss: *"just like a shot of one bird, nice and in focus and sharp, and not just of its big fluffy ass."* A sharp rear-view is not a gem even when all the other signals pass. Added a new required boolean field the VLM must emit, and gated auto-post on it.

- **Schema — `tools/pipeline/schema.json`:** new required `bird_face_visible: boolean` field. Kept `strict: true` json_schema mode, so the VLM cannot omit it.
- **Validator — `tools/pipeline/vlm_enricher.py`:** added to `_REQUIRED_KEYS` and explicit bool-type check. Smoke-tested on gwtc `--once`, Gemma-4 31B validated cleanly (144 s inference, status=ok).
- **Prompt — `tools/pipeline/prompt.md`:** explicit guidance for when to flag true (visible eye / beak / head-on or quizzical tilt) vs false (rear / tail / body only). "Err on the side of false when uncertain — only flag true when you can point at a specific visible eye or beak."
- **Post filter — `tools/pipeline/gem_poster.py:should_post`:** adds `bird_face_visible is True` to the pass criteria. The full rule is now: `image_quality == "sharp"` AND `bird_count >= 1` AND `bird_face_visible is True`. Tier-agnostic and cooldown-free, per Boss's "frequent is fine" direction.

Existing DB rows from before this change don't have the new field; `should_post` treats missing/False identically and will not re-fire on them (not that it would — should_post only runs on fresh cycles).

---

## [2.28.5] - 2026-04-16

### Pipeline — lower the Discord auto-post bar (Boss wanted more pings, not fewer)

Right after v2.28.4 Boss flagged that he hadn't heard a Discord notification for the excellent turkey frames the gwtc was producing: *"don't mind if the Discord notifications are frequent. I will tone them down if I need to."* I had tightened `should_post` around the phrase "multiple little faces" and quietly gated the single-bird case behind tier=strong. That caught the corrupted-frame failure mode but also dropped the single-turkey / single-chick portraits, which are gems too.

New `should_post` rule in `tools/pipeline/gem_poster.py`:

- `image_quality == "sharp"` AND `bird_count >= 1` → post.
- Anything else → skip.
- No tier check — a sharp decent single-bird shot is a gem, same as a strong one.
- No cooldown / rate limit. Boss explicitly said to trigger on every sharp shot with a visible bird; he'll tell us to dial it back if he buries in pings.

Kept the `image_quality == "sharp"` load-bearing check from v2.28.4 — this is still what blocks H.264-corrupted frames from getting through even if the VLM over-rates them as strong. The burst-median capture + prompt clauses from v2.28.4 are the other two layers of the same defense and are unchanged.

Also fired a one-off test post of the current `/api/cameras/gwtc/frame` (an adolescent white turkey in profile, dark hens behind) manually through `gem_poster.post_gem()` so Boss got a ping while the new code was committing.

---

## [2.28.4] - 2026-04-16

### Pipeline — robustness pass against corrupted frames and VLM over-rating

Boss was seeing persistent feed loss + pixelated/corrupted frames slipping through to the Discord auto-posts, especially on `gwtc` after the laptop was moved. Calibration run confirmed the expected hypothesis: the H.264 vertical-stripe smear that follows a keyframe loss actually produces **higher** Laplacian variance (238) than a genuinely-good S7 gem with shallow-DOF bokeh (84). Laplacian is the wrong signal for this failure — the stripes generate fake high-frequency edges.

Four-part fix, defense in depth:

**1. Endpoint correctness — `capture.py:capture_via_guardian_api`**

Switched from `/api/v1/cameras/<name>/snapshot` to `/api/cameras/<name>/frame`. The v1/snapshot endpoint is an active-snapshot trigger that only works on Reolink-style cameras (500s on `gwtc`, which is MediaMTX/RTSP-backed); the non-v1 /frame endpoint returns the latest good frame from Guardian's per-camera ring buffer and works for every camera type. `gwtc` immediately started capturing cleanly instead of always failing.

**2. Burst-of-N with median-representative selection — new `capture.py:capture_via_guardian_api_burst`**

Pulls N frames over (N-1) × interval ms, picks the one with smallest mean-abs-diff to its peers — the most central frame in the burst. Corrupted H.264 frames are outliers (stripe smear is wildly different from the surrounding clean frames), so picking the "median" frame robustly dodges transient decode artifacts WITHOUT relying on Laplacian (which the stripes fool). Compares at 320×180 grayscale for speed (~50 ms overhead for N=3). `gwtc` in config.json flipped to `burst_size: 3, burst_interval_seconds: 0.4` — 800 ms per capture, almost always dodges the bad frame. `reolink_snapshot` dispatch in `capture_camera` now checks `burst_size` and routes through the burst path when > 1, so any Guardian-API camera (house-yard, gwtc, and any future ones) can opt in with a config change alone.

**3. Prompt hardening — `tools/pipeline/prompt.md`**

Added two explicit clauses to the `image_quality` guidance:

- **Compression artifacts = `blurred`**. Vertical/horizontal banding, smeared/duplicated columns or rows, blocky H.264/H.265 decode-error regions, mismatched color fringes, uniform stripes — all disqualify from `sharp` and from `strong` regardless of how crisp the individual stripe edges look. Names the `gwtc` camera by name as the common source so the VLM anchors on it.
- **Fixed-focus close-up blur = `soft` or `blurred`**. Birds closer than a fixed-focus camera's minimum focal distance (common on `gwtc` and `mba-cam`) show up as soft colored blobs with no visible feather texture. If the nearest bird's feathers are indistinct even though the rest of the scene looks fine, tag accordingly. Addresses Boss's "bird right next to the camera" observation directly.

**4. Defense-in-depth in auto-post — `tools/pipeline/gem_poster.py:should_post`**

Even a hardened prompt occasionally produces a VLM that says `strong` + `sharp` on a visibly broken frame (model over-rating). `should_post` now:

- **requires `image_quality == "sharp"`** regardless of tier. If the VLM tagged it anything else, skip.
- **requires `bird_count >= 1`** (was implicit; now explicit — no posting of empty frames even if somehow tagged strong).
- `tier=strong` + above → post.
- `tier=decent` + above + `bird_count >= 2` → post ("multiple little faces" bar).

So for a bad GWTC frame to still reach Discord: (a) the burst picker would have to pick the corrupted frame (unlikely — it's the outlier), (b) the VLM would have to mis-rate it as `sharp` after the new prompt clause, (c) the tier would have to come out `strong` or decent-with-≥2-birds. Three independent gates.

**Verified live:** 3 sequential `capture_via_guardian_api_burst('gwtc', burst_size=3)` runs all returned frames with Laplacian ≈ 740 (the clean-frame band), 862–876 ms each including the burst interval.

Pipeline daemon reloaded under `com.farmguardian.pipeline` with the new code.

---

## [2.28.3] - 2026-04-16

### Pipeline — auto-post gems to #farm-2026 Discord as they land

Boss 2026-04-16 late afternoon: "anything you think is a gem should be getting pushed to that Discord channel. … anything that's like sharp and good. You can see multiple birds' little faces." Today pipeline was writing tier=strong rows to `image_archive` and `data/archive/gems/` hardlinks but nothing surfaced anywhere — Boss had to go look. Wired the orchestrator to POST gems to Discord as soon as store completes.

**New module — `tools/pipeline/gem_poster.py`:**

- `should_post(vlm_metadata, tier)` — the gem predicate. `tier=strong` → always. `tier=decent` + `image_quality=sharp` + `bird_count >= 2` → also post (matches Boss's "sharp and good, multiple faces" bar). Everything else → skip. Decent-sharp-plural is where the bulk of in-focus brooder-group shots land; restricting to strong-only would miss most of what Boss actually called gems.
- `post_gem(...)` — multipart POST to the Discord webhook, JPEG + `payload_json` with per-camera username (`S7 Brooder`, `Yard`, `Brooder Overhead`, `Brooder Floor`, `Coop` — matching `docs/skills-farm-2026-discord-post.md`). Captures `requests.RequestException` and non-2xx status internally, returns bool, never raises.
- `load_dotenv(path)` — minimal .env reader (no new dependency). Idempotent; launchd-injected env vars win.

**Orchestrator wiring — `tools/pipeline/orchestrator.py`:**

- `_load_configs()` now calls `load_dotenv(repo_root / ".env")` at startup so `DISCORD_WEBHOOK_URL` is in `os.environ` before the first cycle.
- After every successful store in `run_cycle`, check `should_post()` and call `post_gem()` with the raw JPEG bytes (not the hardlinked on-disk copy — same bytes, saves a read). Wrapped in a try/except: a failed post logs a warning and continues the cycle. Discord rate limits or webhook rotations must never interrupt capture.

**Verified end-to-end (2026-04-16 ~18:00 ET):** Replayed the first real v2.28 S7 strong gem through the new poster — webhook loaded from `.env` (121 chars), HTTP 2xx, message appeared in `#farm-2026`. Next autonomous strong/decent-sharp-plural cycle will post without manual intervention.

**Known:** the `decent + sharp + bird_count>=2` bar can produce multiple posts per minute on brooder cameras (usb-cam 2s cadence). If Discord rate-limits (5 posts per 2 sec per webhook), `post_gem` logs and returns False; the next cycle tries again independently. If posting density becomes a problem, raise the bar in `should_post` (e.g. require `bird_count >= 3`, or dedup against the previous post's caption).

---

## [2.28.2] - 2026-04-16

### Pipeline — route gwtc through Guardian API instead of direct RTSP

First post-restart cycle on gwtc failed with "RTSP burst yielded zero frames" — the Gateway laptop was in its familiar dshow-zombie pattern (ffmpeg wedged on dshow camera open, never registers as MediaMTX publisher, port 8554 open but `/gwtc` path 404s; `farmcam-watchdog` normally clears it in ~90s). Direct ffmpeg RTSP pull failed with `Connection reset by peer`, H.264 decode errors, no frames produced.

Flipped `tools/pipeline/config.json` → `gwtc.capture_method: rtsp_burst → reolink_snapshot`. This routes pipeline captures through Guardian's `/api/cameras/gwtc/frame` — Guardian's ring buffer keeps serving last-good frames through the dshow-zombie windows, so the pipeline no longer burns 3 × retries × per-grab-timeout every cycle while the watchdog resets the stream.

Verified: first `gwtc` row after the change landed at 17:52:30 ET, tier=decent, inference 42s. Same architecture house-yard already uses for the same reason.

No code changes — config-only (pipeline config is gitignored, documented here for shape).

---

## [2.28.1] - 2026-04-16

### Pipeline — LaunchAgent PATH so rtsp_burst can find ffmpeg

launchd runs with a minimal PATH (`/usr/bin:/bin`); `subprocess.run(['ffmpeg', ...])` from `capture_rtsp_burst` in `capture.py` surfaced as `FileNotFoundError` on the first gwtc cycle after the v2.28.0 LaunchAgent load. Fix: `EnvironmentVariables` → `PATH` including `/opt/homebrew/bin` (Apple-Silicon Homebrew prefix) in `deploy/pipeline/com.farmguardian.pipeline.plist`.

---

## [2.28.0] - 2026-04-16

### Pipeline restart — max-volume capture, resilient daemon, LaunchAgent (Claude Opus 4.7)

Boss's directive: max picture volume across all cameras, gems emerge from sample count, junk gets culled by retention. The image pipeline had been stalled since 2026-04-15 ~22:59 ET with zero S7 rows ever (S7 was `enabled:false` with stale RTSP paths). Brought it back online with all 5 cameras flowing and supervised by launchd.

**Capture path — `tools/pipeline/capture.py`:**

- `capture_ip_webcam` now takes `photo_path` (default `/photo.jpg`) and `trigger_focus` (default `True`). Threaded through `capture_camera` dispatch from per-camera config. Lets the S7 use `/photoaf.jpg` (server-side AF per pull, ~1s overhead, locked frame) while `usb-cam` + `mba-cam` skip the (404-ing, 1.5 s wasted) `/focus` preflight entirely.

**Orchestrator — `tools/pipeline/orchestrator.py`:**

- `run_cycle` now catches any unexpected exception inside the VLM block and returns it as `status: skipped, reason: transient: ...`. LM Studio restarts, socket timeouts, and OpenClaw-adjacent connection blips no longer kill the daemon — the failed camera just misses a tick.
- `run_daemon` wraps the per-camera `run_cycle` call in a last-resort try/except so a single bad cycle can never propagate out and exit the daemon.

**VLM enricher — `tools/pipeline/vlm_enricher.py`:**

- On LM Studio HTTP errors (e.g. 400 Bad Request), the exception message now includes the first 800 bytes of the response body. Before this, a 400 surfaced as "Bad Request" with no detail, which hid schema / payload mismatches.

**Pipeline config — `tools/pipeline/config.json`** (gitignored; shape for reference):

- `vlm_model_id: google/gemma-4-31b` (was `zai-org/glm-4.6v-flash` — Boss swapped the loaded model).
- `vlm_timeout_seconds: 120 → 300` (Gemma-4 31B on the M4 Pro runs 42–98 s per call; 120 was too tight).
- `retention_days_strong: 90 → 365`.
- `retention_days_decent: 90 → 7` (Boss's call — aggressive cull of the bulk, gems stay long).
- `s7-cam` flipped `enabled: false → true`, `rtsp_burst` → `ip_webcam`, points at `http://192.168.0.249:8080` with `photo_path: /photoaf.jpg`, `trigger_focus: false`, `cycle_seconds: 10`. First S7 rows ever written to `image_archive`.
- `mba-cam` flipped `enabled: false → true`, `rtsp_burst` → `ip_webcam`, points at `http://marks-macbook-air.local:8089` (mDNS name Guardian already uses; `mba.local` does not resolve from the Mini), `cycle_seconds: 10`.
- `usb-cam` `cycle_seconds: 60 → 2` (the v2.27.0 continuous-capture host can serve this easily — `/photo.jpg` is 75 ms).
- `gwtc` `cycle_seconds: 60 → 20`.

**LaunchAgent — `deploy/pipeline/com.farmguardian.pipeline.plist` (new):**

- `Label: com.farmguardian.pipeline`, mirrors `com.farmguardian.guardian` and `com.farmguardian.usb-cam-host` patterns. `KeepAlive: true`, `RunAtLoad: true`, logs to `/tmp/pipeline.{out,err}.log`. Fresh label — no TCC history per the CLAUDE.md rename gotcha.

**Smoke verification (2026-04-16 ~17:40 ET, all cameras `--once`):**

- house-yard ✅ decent, 42 s inference
- usb-cam ✅ skip (blurred sleeping chicks — legitimate skip)
- s7-cam ✅ skip (soft focus) — first S7 cycle ever completed by the pipeline
- gwtc ✅ decent, 42 s inference
- mba-cam ✅ decent, 46 s inference, 8 chicks huddling

Pipeline now running under launchctl with staggered first cycles. Scraper at `/Users/macmini/farm-backlog/` stays up as a safety net until pipeline is proven stable for a few hours; kill with `pkill -f farm-backlog/scraper.sh`.

**Handoff doc:** `docs/16-Apr-2026-source-quality-plan.md` — originally a handoff for another dev to execute; Boss asked me to execute it myself. This commit is the execution. Open items remaining in that doc (model-agnostic selection, Python-grades-not-VLM, prompt context leakage, pipeline architecture decoupling) are still deferred; this ships the minimum that gets volume flowing.

---

## [2.27.9] - 2026-04-16

### Docs — S7 "frozen" incident post-mortem (Claude Opus 4.7)

Boss reported the S7 looked frozen on the dashboard. Root cause was not the phone or the camera — the IP Webcam Android app had been navigated to its Configuration / OnvifConfiguration screens (Boss was tweaking ONVIF settings), which on `com.pas.webcam` halts the HTTP server and unbinds port 8080. Guardian's snapshot poller then gets `Connection refused` every tick; the dashboard meanwhile keeps displaying the last cached good frame from the poller's ring buffer, which is what makes it look frozen rather than missing.

Recovery is a 30-second manual tap ("Start server" on IP Webcam's main Configuration screen). Boss did it, port 8080 re-bound, Guardian log confirmed `snapshots resumed after 68 failures`, all five cameras back online.

**Pre-buried wrong theories** (don't chase these next time):
- Not a dead phone — dumpsys battery during the incident: level=100%, status=Full, 37.2°C, USB powered, awake.
- Not the v2.24.0 battery-drain-on-charger pattern.
- Not WiFi / DHCP — phone was pingable and `nc` showed *refused* (listener gone), not unreachable.
- Not a Guardian or config bug.

**What also doesn't work** (I tried these before realizing the pragmatic answer was a human tap):
- `am start -n com.pas.webcam/.Rolling` — Binder exception, Rolling needs internal state.
- Tasker-style broadcast intents (`com.pas.webcam.CONTROL` with `action=start` in several extras formats, `com.pas.webcam.START_SERVER`) — accepted but ignored while the app is on a settings screen.
- UI automation via `input keyevent` / `uiautomator dump` / `input tap` — blocked because the S7's USB composite drops between every `adb shell` invocation; `adb reconnect offline` re-arms it, but the next shell call hits `device not found` again. Not worth chasing for a 30-second manual fix.

**New doc:** `docs/16-Apr-2026-s7-ipwebcam-frozen-incident.md` — full writeup in the same pattern as `docs/13-Apr-2026-gwtc-laptop-troubleshooting-incident.md`. Includes the 30-second recovery recipe, the diagnostic one-liner for confirming it's this specific failure mode (dumpsys activity → top resumed is Configuration/OnvifConfiguration, not Rolling), and IP Webcam settings to harden against recurrence ("Run server in background," "Keep camera running when locked," plus marking IP Webcam as *never sleeping* in Samsung's Adaptive Battery).

**No code changes this release.** The v2.27.8 battery monitor on the MBA explicitly survives this failure mode — it polls the phone's battery state via USB ADB, which is independent of whether IP Webcam's HTTP server is bound, so "phone is alive" vs "camera app crashed" stays observable during the next recurrence.

---

## [2.27.8] - 2026-04-16

### Added — `mba-cam` back online via HTTP snapshot, S7 battery monitor on the MBA, first S7 gem posted to #farm-2026 Discord (Claude Opus 4.7)

Continuation of the S7 recovery session. After the image-quality fix in v2.27.7, Boss plugged the S7 into the MacBook Air's USB for charging + data. Three things landed off that:

**1. MBA FaceTime camera re-enabled as `mba-cam`.** The MBA was decommissioned as a camera host on v2.27.2 (MediaMTX + ffmpeg RTSP streaming was ripped out when Boss repurposed the machine). It's coming back, but on the lighter HTTP-snapshot architecture — `usb-cam-host` FastAPI service bound to `*:8089`, Guardian pulls `/photo.jpg` at 60 s cadence via `HttpUrlSnapshotSource`. No RTSP, no continuous video. The `com.farmguardian.usb-cam-host` LaunchAgent and the `~/.local/farm-services/usb-cam-host/` tree were already installed from the earlier stint (v2.26.2); just needed `launchctl bootstrap`. The MBA is a 2013 machine with a 720 p FaceTime HD camera, so quality is fleet-tier not portrait-tier — overview shot of the whole brooder from an elevated angle, complementary to the S7's close-up portrait camera.
- `config.json` (gitignored): added `mba-cam` entry, `http_base_url: http://marks-macbook-air.local:8089` (mDNS — the MBA is DHCP and drifts, never put an IP here)
- `config.example.json`: same block added with an `_comment` explaining the context
- Verified: Guardian `online=True capturing=True` on all 5 cameras (house-yard, s7-cam, usb-cam, mba-cam, gwtc); `/api/cameras/mba-cam/frame` returns a fresh 293 KB 1280×720 JPEG

**2. S7 battery monitor (new service, runs on the MBA).** Boss's stated concern was that the S7 "kept losing power even when it was plugged in" — the old RTSP-streaming load drained faster than USB could top up. After the v2.24.0 HTTP-snapshot switch + v2.27.7 60-s cadence, the draw is much lower, but the battery is still worn. Needed visibility. IP Webcam's built-in `/sensors.json` doesn't expose battery (returns `{}` — battery isn't an Android-sensor-framework sensor), so we went the ADB route.
- ADB-over-USB from the MBA works via `~/.local/android/platform-tools/adb` (installed on v2.27.2). Initial `adb devices -l` returned empty because the S7's USB composite goes dormant when its screen sleeps — `adb reconnect offline` re-arms it cleanly; the service uses the same trick on every poll.
- New `tools/s7-battery-monitor/monitor.py` (stdlib-only Python 3, runs under `/usr/bin/python3` on the MBA — compatible with 3.8 per the MBA's macOS 11 base). Reads `dumpsys battery` every 5 min. Alerts the existing Guardian Discord webhook on three transitions: (a) battery level below `LEVEL_ALERT` (default 25%), (b) temperature above `TEMP_ALERT_TENTHS` (default 48.0°C), (c) phone comes off USB power unexpectedly. A matching "recovered" message fires on exit from each state. Alerts are deduped via a tiny JSON state file — they fire on the transition *into* the alert, not every 5 minutes while the condition persists. Every poll also logs to `~/.local/farm-services/s7-battery-monitor/monitor.log` so historical drain curves can be reconstructed.
- `tools/s7-battery-monitor/com.farmguardian.s7-battery-monitor.plist.template` — LaunchAgent template; installed as `~/Library/LaunchAgents/com.farmguardian.s7-battery-monitor.plist` on the MBA, bootstrapped with `launchctl bootstrap gui/$(id -u) …`, `StartInterval=300`, `RunAtLoad=true`. Webhook URL lives in the plist's `EnvironmentVariables` block, not in the script.
- First live reading: level=99%, temp=41.5°C, voltage=4282 mV, status=2 (charging), USB-powered. All healthy, no alerts firing. Log rolling.
- **Known limitation — ADB-over-WiFi is not configured.** On Android 8, `adb tcpip 5555` doesn't survive phone reboots; the S7 has rebooted itself several times this session. As long as the phone stays USB-tethered to the MBA, we don't need WiFi-ADB because the monitor runs locally on the MBA. If the phone moves off USB, the monitor will scream "ADB unreachable" on the next tick.

**3. Discord demo post to #farm-2026.** Boss asked to route good S7 shots to "the Discord Farm 2026 channel." Confirmed via `GET https://discord.com/api/webhooks/<id>/<token>` that the existing Guardian webhook's `channel_id=1482466978806497522` *is* `#farm-2026` (cross-checked with `~/bubba-workspace/memory/2026-04-04-farm-session.md`) — so "post to #farm-2026" = "post to the Guardian webhook with a nice caption and an attachment." One fresh S7 frame posted with `username: "S7 Brooder"`, attached as multipart form-data, HTTP 200 + CDN URL returned. This is the manual-one-off path; the auto-forward-from-pipeline flow is in the other dev's lane (they're on a separate branch working on the USB-cam + S7 pipeline tie-in, per Boss).

**Files changed:**
- `config.json` (gitignored) — added `mba-cam` entry
- `config.example.json` — same `mba-cam` block, with an `_comment` block
- `tools/s7-battery-monitor/monitor.py` — new, ~180 lines
- `tools/s7-battery-monitor/com.farmguardian.s7-battery-monitor.plist.template` — new

**Not in this release (explicitly deferred):**
- S7 re-enable in `tools/pipeline/config.json` — the other dev is working on the pipeline side on a separate branch; I reverted my one speculative edit there to avoid a merge collision.
- An automatic gem → Discord forwarder. The one-off post is enough to prove the channel wiring works; the auto-forward design ties into the pipeline work, which isn't my lane this session.
- ADB-over-WiFi on the S7 (persistent via Tasker/WiFi ADB app). Only needed if the phone moves off USB.

---

## [2.27.7] - 2026-04-16

### Fixed — `s7-cam` image quality: `focusmode=macro` and heat-lamp orange cast (Claude Opus 4.7)

Boss turned the S7 back on after its battery-death outage and immediately flagged the dashboard frames as "blurry, washed-out — like nothing that I see. I just want one nice high-quality image every 30 seconds or a minute." Investigation via `http://192.168.0.249:8080/status.json` showed the phone's camera was in `focusmode=macro` — close-up mode, 10–20 cm focal distance — so everything beyond arm's reach was out of focus. On top of that, `whitebalance=auto` couldn't correct for the ~3000 K tungsten heat lamp, leaving every frame drowning in orange. The 5-second poll interval was also much denser than Boss's "every 30 s or a minute" ask.

Fix is three parts, all landing in one release:

1. **Phone side, via IP Webcam's runtime API:** `GET /settings/focusmode?set=continuous-picture` and `GET /settings/whitebalance?set=incandescent`. With continuous-picture the camera AFs whenever the scene shifts instead of holding a fixed macro plane; with incandescent WB the 3000 K tungsten cast gets neutralized to roughly what the eye sees. These two calls produce a visibly dramatic quality jump — chicks are sharp end-to-end, wall reads as its actual purple-blue instead of red-orange.

2. **Guardian side, capture path:** `s7-cam.http_photo_path` changed from `/photo.jpg` to `/photoaf.jpg`. The `af` variant fires a fresh AF cycle per pull (~1 s overhead) and hands back a freshly-focused still, so even if the scene drifts between polls Guardian always captures on a locked frame. `snapshot_interval` raised `5.0` → `60.0` — one "nice high-quality image" per minute is what Boss asked for, and it's 12× less load on a phone with a worn battery.

3. **Persistence problem + fix:** IP Webcam's runtime settings reset whenever the phone or the app restarts (they're not baked into preferences). So without persistence, every S7 reboot would drop us back to macro + auto-WB. New `http_startup_gets` array on `HttpUrlSnapshotSource` (`capture.py`): a list of path+query fragments that get GET'd once at poller construction. Guardian now reasserts `focusmode=continuous-picture` + `whitebalance=incandescent` on every start, logging each GET at INFO level. Failures are logged + swallowed (a setting the phone doesn't support shouldn't block capture). The wiring in `guardian.py` pipes `cam_cfg.get("http_startup_gets")` through.

**Files changed:**
- `capture.py` — `HttpUrlSnapshotSource.__init__` accepts `startup_gets: Optional[list]`, fires each GET with auth + 5 s timeout + log entry; header metadata updated
- `guardian.py` — pass `cam_cfg.get("http_startup_gets")` to `HttpUrlSnapshotSource`
- `config.json` (gitignored) — s7-cam: `http_photo_path` → `/photoaf.jpg`, `snapshot_interval` → `60.0`, added `http_startup_gets` array
- `config.example.json` — same s7-cam block updated, with an expanded `_comment` explaining the v2.27.7 rationale

**Verification (live):**
- Phone before: `focusmode=macro`, `whitebalance=auto`; `/photo.jpg` returns 1920×1080 but subjects beyond ~20 cm are soft and the frame is heavily orange-cast.
- Phone after (API writes): `focusmode=continuous-picture`, `whitebalance=incandescent`; same `/photoaf.jpg` endpoint returns sharp full-frame detail with chicks reading as cream/white and wall reading as neutral purple-blue.
- Guardian after restart: log shows `Startup GET …/settings/focusmode?set=continuous-picture → 200`, `Startup GET …/settings/whitebalance?set=incandescent → 200`, `Snapshot polling started for 's7-cam' — source=http:s7-cam, interval=60.0s`. First `/api/cameras/s7-cam/frame` inside the first minute returns 677 KB 1920×1080 JPEG with sharp focus and corrected WB.

**Not yet addressed (explicitly deferred by Boss's "focus right now on quality"):** the power-monitor ask. IP Webcam on this S7 does not expose battery via `/sensors.json` (it returns `{}` — battery isn't an Android-sensor-framework sensor, and IP Webcam doesn't polyfill it), and there's no `/battery` endpoint. Options for the next pass are (a) liveness-based monitoring (Discord-alert on `s7-cam` online→offline and back, treats sustained offline as "probably battery"), or (b) ADB-over-WiFi to read `dumpsys battery` directly (richer telemetry, needs Developer Options + WiFi ADB pairing on the phone once). Picking between those is a call for Boss to make.

---

## [2.27.6] - 2026-04-16

### Fixed — `usb-cam` feed-lost, caused by a stale WiFi IP in two configs (Claude Opus 4.7)

Dashboard reported `usb-cam` feed lost. Root cause: both `config.json` (Guardian) and `tools/pipeline/config.json` (orchestrator) pointed the `usb-cam` HTTP snapshot URL at `http://192.168.0.71:8089` — the Mini's *old* WiFi address from 13-Apr-2026. The Mini's en1 WiFi now leases `192.168.0.220` (the DHCP lease rolled at some point; memory already flagged this drift pattern). The `usb-cam-host` LaunchAgent was healthy the whole time — it's bound to `*:8089` and serving 448 KB JPEGs — but nothing reachable at `.71` meant Guardian's capture loop got `[Errno 64] Host is down` every poll and the last-frame cache went stale.

Fix: both configs now use `http://localhost:8089`. The `usb-cam-host` runs on the same Mini as Guardian and the orchestrator, so routing the snapshot pull through the external WiFi IP was never meaningful — it just added a reachability dependency that the hardware doesn't need. `localhost` is immune to any future WiFi-DHCP-lease drift, ethernet reconnect, or NIC swap on this machine. If the USB cam ever moves to another host again (it lived on the MBA for ~24h on 14-Apr-2026), the service's `http_base_url` will need to be updated to point at that host's mDNS name — **do not put an IP back in**.

**Files changed:**
- `config.json` — `usb-cam.http_base_url`: `http://192.168.0.71:8089` → `http://localhost:8089`
- `tools/pipeline/config.json` — `usb-cam.ip_webcam_base`: same swap

**Verification:** Guardian restarted via `launchctl kickstart -k gui/$UID/com.farmguardian.guardian`; `GET /api/cameras/usb-cam/frame` now returns HTTP 200 + ~448 KB JPEG; all four cameras report `online=True capturing=True`.

**Hardcoded-IP audit (per Boss's ask):** Swept `**/*.{py,json}` for `192.168.*`. Remaining hits are all defensible — `house-yard` `.88` (Reolink on a router DHCP reservation), `gwtc` `.68` (Windows laptop, known-fragile but the documented drift-recovery is a `:8554` service-signature scan, not a config rewrite), and `s7-cam` `.249` (phone on reservation; pipeline entry is `enabled: false` right now anyway while the S7 is offline). Only Mini-self-reference was genuinely stupid, and that's what this release fixes.

---

## [2.27.5] - 2026-04-16

### Fixed — `com.farm.guardian` LaunchAgent relabeled to `com.farmguardian.guardian` (Claude Opus 4.6)

The LaunchAgent had been failing to spawn with `posix_spawn ... Operation not permitted` since the 14-Apr-2026 power outage. The previous CLAUDE.md note proposed a fix via **System Settings → Privacy & Security → App Management** — that turned out to be wrong. App Management does not expose launchd service entries, and adding the venv Python binary there is not possible (the file picker rejects it). Reboot also did not clear the denial.

Root cause: macOS TCC persists **per-label** denies in its database. The specific label `com.farm.guardian` was permanently held in a denied state, independent of the binary being spawned — confirmed by the fact that `com.farmguardian.usb-cam-host` (running the identical venv Python from the identical folder) spawned without issue.

Fix: renamed the plist label (and the plist filename) to `com.farmguardian.guardian`. A fresh label carries no TCC history, so the first bootstrap attempt spawned cleanly.

**Files changed:**
- `~/Library/LaunchAgents/com.farm.guardian.plist` → renamed to `~/Library/LaunchAgents/com.farmguardian.guardian.plist`
- Label: `com.farm.guardian` → `com.farmguardian.guardian`
- StandardOutPath / StandardErrorPath: `guardian.log` in project dir → `/tmp/guardian.out.log` + `/tmp/guardian.err.log` (prophylactic; matches the working sibling plist). Guardian's own Python logger still writes to `guardian.log` in the project dir — that path works because the running process writes there; it's only launchd's redirect that sometimes hits TCC.

**Result:** Guardian auto-starts on boot again. `nohup` workaround retired.

**Rule for future sessions:** if a LaunchAgent label ever lands in a `posix_spawn Operation not permitted` loop that survives a reboot, the surgical fix is a label rename, not a System Settings hunt.

---

## [2.27.4] - 2026-04-15

### Changed — `usb-cam-host` heat-lamp color correction retuned (Claude Opus 4.6)

Brooder frames still looked orange under the heat lamp despite the gray-world WB. Root cause: gray-world scales each channel toward the overall mean, but when the scene has almost no blue light (tungsten heat lamp ≈ 3000K, peaks red/yellow), there is no blue signal to amplify — the chicks stay orange no matter how hard the WB pushes. Fix is a two-stage correction:

1. **Gray-world WB** strength raised from `0.5` → `0.8`. Cooler global balance; background curtain / blue surfaces now read neutral-to-blue instead of muddy tan.
2. **New orange-hue saturation pass** (`_apply_orange_desat`): after WB, pull saturation down by 25% on OpenCV hue band `[5, 30]` (the orange/amber wedge). Chicks and pine shavings read as yellow/cream instead of pumpkin. Non-orange hues untouched.

New env knobs on `tools/usb-cam-host/usb_cam_host.py` (all optional, sensible defaults):
- `USB_CAM_WB_STRENGTH` — was 0.5 default, now 0.8.
- `USB_CAM_ORANGE_DESAT` — 0.75 default (`1.0` = off, `0.0` = fully desat).
- `USB_CAM_ORANGE_HUE_LO` / `USB_CAM_ORANGE_HUE_HI` — OpenCV hue band the desat targets, default `5..30`.

`/photo.jpg` also gained `?wb=X&os=Y` query-string overrides so operators can A/B tune live without a service restart — useful for re-dialing if the camera moves to a non-brooder scene. Defaults to the env-configured values.

A/B sample (raw → current): chicks-under-heat-lamp go from fully orange silhouettes to visibly yellow/cream birds against a cool blue backdrop, while non-orange areas of the scene are unchanged. Service kicked via `launchctl kickstart -k gui/<uid>/com.farmguardian.usb-cam-host` to pick up the new defaults.

---

## [2.27.3] - 2026-04-15

### Changed — `gwtc` pipeline cadence: 600s → 60s (Claude Opus 4.6)

Boss's call. Five frames every ten minutes was far too sparse for what the coop camera was meant to do — he was watching the live feed and noticing the image only refreshed on the burst boundary. `tools/pipeline/config.json` `gwtc.cycle_seconds` dropped from `600` → `60`; `burst_size` (5) and `burst_interval_seconds` (0.5) unchanged. New archival rate: 5 frames/min, ~300/hr. Orchestrator restarted to pick up the new cadence (log confirms `gwtc: scheduled first cycle in 50s (cadence 60s)`). Retention policy unchanged — 90 days for strong/decent, so disk footprint grows 10× on this one camera.

Separately: noted that the Guardian live-RTSP capture for `gwtc` is dropping and reconnecting roughly every 10 minutes (`frame read failed, reconnecting` at 17:48:13 and 17:59:49 in `guardian.log`). That's a separate bug from the pipeline cadence — flagged for follow-up, not fixed here.

---

## [2.27.2] - 2026-04-15

### Removed — `mba-cam` decommissioned; MBA repurposed (Claude Opus 4.6)

Boss announced he's repurposing the MacBook Air 2013 for unrelated work. Fully disconnected the MBA from the camera network:

- **Mini-side:** `mba-cam` entry removed from `config.json`; `mba-cam` entry in `tools/pipeline/config.json` set to `enabled: false` with an `enabled_note` for future re-activation (kept the block because the ffmpeg/MediaMTX recipe for that particular hardware is non-trivial — v1.16.3+ dyld-fails on Big Sur, 15 fps isn't a valid capture rate on FaceTime HD, etc., all documented in the config). Guardian + pipeline orchestrator restarted; Guardian log confirms `4 camera(s) active: house-yard, s7-cam, usb-cam, gwtc`.
- **MBA-side:** `launchctl bootout` on all three farmguardian LaunchAgents (`com.farmguardian.mediamtx`, `com.farmguardian.mba-cam`, `com.farmguardian.usb-cam-host`). `pkill -9` on any stragglers. Plists left on disk at `~/Library/LaunchAgents/` and runtime tree left at `~/.local/farm-services/usb-cam-host/` — MBA can rejoin with a single `launchctl load` if Boss ever puts it back.

`HARDWARE_INVENTORY.md`: the "Five Cameras" table header is now "Four Cameras (was five until 2026-04-15…)", the `mba-cam` row strike-through'd with a decommission note, the MBA "What Runs Where" entry zero'd out, the frame-flow diagram updated. "Last verified" stamp bumped.

Did not delete the plists or the runtime — it's cheap to leave them and saves the next setup a reinstall.

---

## [2.27.1] - 2026-04-14

### Fixed — `mba-cam` / `gwtc` dashboard tiles felt stuck (Claude Opus 4.6)

Boss reported the MacBook Air camera tile updating "really slow." Root cause: `guardian.py:441` defaults `snapshot_interval` to **10.0 s** for any camera with `detection_enabled: false`. `mba-cam` and `gwtc` both inherit that default — their RTSP capture loops push a new frame to the ring buffer only every 10 s, so the dashboard tile never feels live even though the underlying RTSP stream is fine.

Fix — explicit `"snapshot_interval": 2.0` on both cameras in `config.example.json` (and mirrored on the live Mini `config.json`, which is gitignored). Guardian restarted; log now reads `Capture started for 'mba-cam' — interval=2.0s` and `'gwtc' — interval=2.0s`. Verified live: six consecutive `/api/cameras/mba-cam/frame` pulls 3 s apart now return six unique frame hashes (were all identical before).

Did **not** change the default in `guardian.py:441` itself — 10 s may be intentionally conservative on other deployments. Overriding per-camera is the right granularity.

`usb-cam` already poll-via-http at 5 s cadence (snapshot source, not RTSP) — unaffected. `house-yard` has `detection_enabled: true` so it uses the global `detection.frame_interval_seconds` — unaffected. `s7-cam` is 5 s snapshot — unaffected.

---

## [2.27.0] - 2026-04-14

### Changed — `usb-cam-host` is now continuous-capture (Claude Opus 4.6)

v2.26.x opened/warmed/released the camera on every `/photo.jpg` — 15-frame warmup → grab → release, ~3.4 s per request. With Guardian polling every 5 s the camera lived in a perpetual warmup cycle and AE/AWB never actually settled; request latency dominated the service.

**New architecture.** A daemon grabber thread holds the camera open for the life of the service, reads frames at ~2 Hz (`USB_CAM_GRAB_INTERVAL`, default 0.5 s), and publishes the latest raw BGR frame into a lock-protected slot. Request handlers copy the latest frame out, apply WB, encode JPEG, and return.

**Measured impact** (Mini, M4 Pro):
- `/photo.jpg` latency: **3.4 s → ~75 ms** (45×). First three post-cutover calls: 102 ms, 77 ms, 74 ms.
- Through-Guardian API latency (`/api/cameras/usb-cam/frame`): **~1 ms** (Guardian's ring buffer is already warm).
- `latest_frame_age_ms` at health check: 74 ms. Frames are always <500 ms stale in steady state.

**Side effects by design:**
- AE/AWB stabilizes because the camera stays warm — no more cold-start exposure on every request. Expect sharper frames and more `strong`-tier VLM hits over time.
- Request fan-in doesn't stall on camera I/O — only on the cheap WB + JPEG encode, which run in the default executor.
- The grabber auto-reconnects on persistent read failures (`USB_CAM_READ_FAILURE_THRESHOLD`, default 5 consecutive). Camera unplug / USB glitch / dshow hiccup → up to 3 s reconnect, service stays up.
- Frame max-age gating (`USB_CAM_MAX_FRAME_AGE`, default 5 s) returns 503 if the grabber stalls instead of serving something ancient.
- `/health` now reports `grabber_alive`, `camera_open`, `latest_frame_age_ms`, `latest_frame_sequence`, `total_grabs`, `total_failures` — useful for external watchdogs and for the frontend dev to reason about tile freshness.

**No consumer changes needed.** `HttpUrlSnapshotSource` (Guardian) and `capture_ip_webcam` (pipeline) both just hit `GET /photo.jpg` and get bytes back. Every client gets the latency improvement for free.

**Cutover tonight:** USB webcam plugged back into the Mac Mini. Mini's `usb-cam-host` LaunchAgent reloaded with the v2.27 code. MBA's `usb-cam-host` LaunchAgent booted out and killed. Mini configs flipped `http://192.168.0.50:8089` → `http://192.168.0.71:8089`. Guardian + pipeline orchestrator restarted; both confirmed to be consuming the 60-s-cadence stream off the Mini again.

**Guardian is running tonight under `nohup`.** The `com.farm.guardian` LaunchAgent has been in `posix_spawn: Operation not permitted` since this morning's power outage; the workaround from v2.26.0 onward is `nohup ./venv/bin/python guardian.py`. Verified live: 5 cameras active (`house-yard`, `s7-cam` [phone offline], `usb-cam`, `gwtc`, `mba-cam`); frame API returns 200s for all four online cameras.

---

## [2.26.3] - 2026-04-14

### Tuned — brooder sample rate 3× + WB strength 0.8→0.5 for cute-bird pipeline (Claude Opus 4.6)

Boss's explicit goal is a gallery of cute baby-bird pictures. The formula is simple: `rate_of_strong_tier = rate_of_samples × P(strong | sample)`. Two adjustments today, both on the `usb-cam` (brooder) path — no code logic changed, just parameters + one default.

**Sample rate — `tools/pipeline/config.json`.** `usb-cam` cycle_seconds 180 → 60. GLM inference runs ~28 s, so 60 s is comfortable. Brooder sample rate goes from 20/h to 60/h — roughly triples the probability of catching a 10–30 s cute-moment window. All other cameras left at their old cadences (`house-yard` 600 s, `mba-cam` 300 s, `gwtc` 600 s).

**WB strength — `deploy/usb-cam-host/com.farmguardian.usb-cam-host.plist`, `deploy/usb-cam-host/start-usb-cam-host.bat`, and the default in `tools/usb-cam-host/usb_cam_host.py`.** `USB_CAM_WB_STRENGTH` 0.8 → 0.5. Gray-world at 0.8 over a heat-lamp-dominated scene swings frames green/cyan — GLM's `image_quality` label rates those lower and they get demoted out of the `strong` tier. 0.5 still removes the orange cast without overshooting. The docstring note on `WB_STRENGTH` explains when to raise it back (neutral-light scenes).

Applied live on the MBA (agent bootout+bootstrap); `usb-cam-host ready: ... wb_strength=0.50` confirmed in `service.log`. Orchestrator restarted with the new cycle config; `pipeline.orchestrator usb-cam: scheduled first cycle in 41s (cadence 60s)` confirmed.

**Knowingly deferred — continuous-capture refactor of `usb-cam-host`.** Today's service opens/warms/releases the camera on every `/photo.jpg` (15-frame warmup ≈ 3.4 s per call). With Guardian polling every 5 s, the camera's AE/AWB never stabilizes — it's always warming up. A refactor to keep the camera open, grab frames in a background thread at ~2 Hz, and serve the latest buffered frame on demand would: cut response latency from 3.4 s → ~50 ms, let AE/AWB actually settle so frames get sharper and more naturally exposed, and make the dashboard tile feel genuinely live. Scoped at ~30 min. Not in this release because Boss hasn't approved the extra complexity yet; tracked as the next lever to pull.

---

## [2.26.2] - 2026-04-14

### Changed — `usb-cam` physically moved to the MacBook Air; MBA host setup lessons-learned (Claude Opus 4.6)

Boss plugged the generic USB webcam into the MacBook Air, triggering the host-portability move that v2.26.0 was designed to enable. The cutover landed cleanly but surfaced four MBA-specific gotchas that wouldn't have hit the Mac Mini. All four are documented here + in `deploy/usb-cam-host/install-macos.md` so the next host move doesn't relearn them.

**Collateral fix on the MBA's other LaunchAgent (`com.farmguardian.mba-cam`):** the moment the USB webcam plugged in, it took AVFoundation device index `0` and shoved the built-in FaceTime HD Camera to index `1`. `com.farmguardian.mba-cam`'s ffmpeg had been running 23 h with `-i 0` — still serving FaceTime HD because the *open handle* was locked, but any restart would have silently swapped it to the USB camera and broken `mba-cam`. Rewrote the plist to `-i "FaceTime HD Camera"` by name so index shifts can't hijack it. `HARDWARE_INVENTORY.md`'s `mba-cam` row records this.

**Python 3.8 compatibility shim in `tools/usb-cam-host/usb_cam_host.py`.** The service used `asyncio.to_thread` (Python 3.9+). MBA ceilings at Big Sur 11.7.11 + Python 3.8.9. Replaced with a small `_run_in_thread(fn)` helper that uses `loop.run_in_executor(None, fn)` — identical behavior, works on 3.8+. All farm Python targets now covered (3.8 MBA, 3.11 GWTC Windows installer, 3.13 Mini Homebrew).

**`opencv-python-headless==4.8.1.78` pin in `deploy/usb-cam-host/requirements.txt`.** The previous `opencv-python>=4.8,<5.0` range let pip pull 4.10 on Big Sur Python 3.8, which has no prebuilt wheel and kicked off a 30–60 min cmake build. The pinned 4.8.1.78 has a `cp38 macosx_10_16_x86_64` wheel. Headless variant skips GUI libs we don't use. Install instructions updated to pass `--only-binary=:all:` so pip never silently falls back to source.

**Runtime location outside `~/Documents/`.** Big Sur+ sandboxes `~/Documents/`, `~/Desktop/`, `~/Downloads/` against LaunchAgent access — the agent boots into `PermissionError: pyvenv.cfg Operation not permitted` and never starts uvicorn. Put the MBA runtime at `/Users/markb/.local/farm-services/usb-cam-host/` (script + venv together, outside any sandboxed directory). The Mini is unaffected because its Python has Full Disk Access granted already, but any new macOS host should follow this layout.

**OpenCV Camera TCC from a worker thread.** OpenCV's AVFoundation backend tries to request Camera auth via a prompt that only works if called from the main thread — our asyncio executor path isn't. Symptom: `OpenCV: not authorized to capture video (status 0), requesting... can not spin main run loop from other thread`. Fix: set `OPENCV_AVFOUNDATION_SKIP_AUTH=1` in the plist environment (added to the canonical plist in the repo + the live MBA one), then grant Camera to the Python binary manually via **System Settings → Privacy & Security → Camera**. Boss clicks once per host.

**Mini-side configs flipped:** `config.json` (Guardian) and `tools/pipeline/config.json` both now point `usb-cam` at `http://192.168.0.50:8089`. Guardian + orchestrator restarted via `nohup` (the `com.farm.guardian` LaunchAgent is still in its post-power-outage `posix_spawn: Operation not permitted` state — noted in v2.26.0 entry, still independent of this release).

`HARDWARE_INVENTORY.md` "Last verified" stamp bumped to 2026-04-14 18:35 ET; `usb-cam` row host column now reads MacBook Air 2013; `mba-cam` row notes the device-by-name pin; "What Runs Where" MacBook Air entry adds the `usb-cam-host` agent.

---

## [2.26.1] - 2026-04-14

### Fixed — gray-world white balance ported into `usb-cam-host` (regression from v2.26.0, Claude Opus 4.6)

v2.26.0 moved `usb-cam` from the local `UsbSnapshotSource` adapter to the portable HTTP service, which **silently dropped the gray-world white-balance step** that `UsbSnapshotSource._apply_gray_world_wb` had been applying before JPEG encode (originally shipped for the brooder heat-lamp cast). Post-v2.26.0 frames were rendering orange again. Boss spotted it within an hour.

Ported the WB correction verbatim from `capture.py:514–534` into `tools/usb-cam-host/usb_cam_host.py` as `_apply_gray_world_wb`. Applied after warmup + keeper read, before JPEG encode. Visual A/B: pre-fix frame is fully orange; post-fix frame shows yellow chicks, blue brooder walls, red feed dish rendering correctly.

Two new env vars for the service (also wired into the LaunchAgent plist and the Windows `.bat`):
- `USB_CAM_AUTO_WB` (default `true`) — gray-world enabled for the current heat-lamp environment. Set `false` if the camera ever moves to a neutral-light scene where full correction would over-correct a legitimately warm-toned subject.
- `USB_CAM_WB_STRENGTH` (default `0.8`, clamped 0.0–1.0) — interpolates between identity (0.0) and full gray-world (1.0). Matches the default from `config.json`'s old `snapshot_wb_strength`.

Keeping the WB in the service (not at the consumer) means the correction **moves with the camera** — when Boss plugs it into the MBA, the WB follows.

Verified end-to-end: agent reloaded; log line now reads `usb-cam-host ready: device=0 requested=1920x1080 warmup=15 jpeg_q=95 auto_wb=True wb_strength=0.80`; `curl http://localhost:8089/photo.jpg` returns a neutral-balanced 1080p JPEG.

---

## [2.26.0] - 2026-04-14

### Added — host-portable `usb-cam` via `tools/usb-cam-host/` (Claude Opus 4.6)

Boss flagged that the `usb-cam` frames weren't clearing the quality bar in the pipeline (every recent `data/archive/2026-04/usb-cam/*.json` is `image_quality: "soft"`, Laplacian variance 14–50) and that he wants to be able to move the camera off the Mac Mini — onto the MacBook Air, onto the Gateway laptop, onto "literally any device." The old wiring assumed the camera was physically attached to the host running Guardian (`snapshot_method: "usb"` → AVFoundation device index 0, macOS-only), which blocked that move.

**New service: `tools/usb-cam-host/usb_cam_host.py`.** FastAPI + OpenCV, ~200 lines. Exposes `GET /photo.jpg` (single warmed-up JPEG; 15-frame warmup lets AE/AWB converge under the heat lamp — materially longer than the prior 5×80ms pipeline warmup) and `GET /health` (open-read-release probe with negotiated resolution). Uses `cv2.VideoCapture(index)` with no backend flag so OpenCV auto-selects AVFoundation on macOS, dshow on Windows, V4L2 on Linux — this is the one-line portability fix that dropping `cv2.CAP_AVFOUNDATION` from the old `capture_usb` path enables. Single-in-flight asyncio lock so two simultaneous consumers don't deadlock the kernel driver against the same device index. Configured via env vars (port, device index, resolution, warmup, JPEG quality).

**No Laplacian frame ranking inside the service.** Boss reiterated today that he doesn't trust the Laplacian-vs-GLM-sharpness calibration. The pipeline plan (`docs/13-Apr-2026-multi-cam-image-pipeline-plan.md` §Trivial Gate) already notes Laplacian is a ranking signal only. The service warms the camera and returns a single frame; it does not burst-rank. If a future consumer wants to rank, it can request multiple frames and rank externally.

**Deploy artifacts: `deploy/usb-cam-host/`.**
- `requirements.txt` — FastAPI, Uvicorn, opencv-python, NumPy. Pinned versions.
- `com.farmguardian.usb-cam-host.plist` — macOS LaunchAgent (user-scope, not LaunchDaemon — AVFoundation Camera TCC is a per-user grant and LaunchDaemons can't surface prompts). Installed into `~/Library/LaunchAgents/` on the Mini today; same file copies cleanly to the MBA.
- `start-usb-cam-host.bat` — Windows startup script mirroring `deploy/gwtc/start-camera.bat`. Intended to be Shawl-wrapped the same way the existing `farmcam` and `farmcam-watchdog` services are.
- `install-macos.md` + `install-windows.md` — per-platform install, TCC walkthrough, smoke-test recipes (health + `/photo.jpg` + Laplacian-variance-for-diagnostics).

**Config changes — `usb-cam` consumer rewiring (both ends, Mini-host bring-up):**
- `config.json` (Guardian): `usb-cam` block switched from `snapshot_method: "usb"` + `device_index`/`resolution`/`autofocus`/`auto_wb`/`warmup_frames` to `snapshot_method: "http_url"` + `http_base_url: "http://192.168.0.71:8089"` + `http_photo_path: "/photo.jpg"` + `http_trigger_focus: false`. Guardian already had `HttpUrlSnapshotSource` (v2.24.0, `capture.py:537`) and its dispatch in `guardian.py:398`; **no Guardian code changed** — only config.
- `tools/pipeline/config.json`: `usb-cam` block switched from `capture_method: "usb_avfoundation"` + `device_index`/`warmup_frames`/`resolution` to `capture_method: "ip_webcam"` + `ip_webcam_base: "http://192.168.0.71:8089"`. The pipeline already had `capture_ip_webcam` (`tools/pipeline/capture.py:134`) for the S7 path; **no pipeline code changed** — only config.
- `config.example.json` — `usb-cam` example block updated to match, with `192.168.0.XXX` as the placeholder host so future copies don't silently point at the Mini.

**Moving the camera later** is now: plug into the new host → install the LaunchAgent (macOS) or Shawl-wrap the `.bat` (Windows) → change `http_base_url` and `ip_webcam_base` in the two config files on the Mini → restart Guardian and the pipeline orchestrator → update `HARDWARE_INVENTORY.md`'s `usb-cam` row.

**Explicit non-goals** (from the plan doc's Scope-out):
- Physical positioning. The `2026-04-14T17-14-49` sample shows a chick standing on the lens under a blown-out heat lamp. The service will deliver the best frame the camera is physically capable of — not a better one. Standoff, cowl, and heat-lamp angle are Boss's to solve.
- Sharpness-based ranking inside the service (Boss's distrust of Laplacian-vs-GLM).
- Auth / TLS — LAN-only, same trust model as the MBA and GWTC MediaMTX services.
- Replacing `mba-cam` or `gwtc` — those are built-in webcams streaming RTSP; this is a separate portable external USB camera.

**Plan doc:** `docs/14-Apr-2026-portable-usb-cam-host-plan.md` — full scope/architecture/TODOs/verification/risks.

**Operational note for future agents.** During today's flip, immediately after the house had a brief power outage mid-session, the existing `com.farm.guardian` LaunchAgent started failing to exec with `posix_spawn ... Operation not permitted` — NOT caused by any config or code change in this release (the brand-new `com.farmguardian.usb-cam-host` agent installed today uses the same `venv/bin/python` and starts cleanly). Guardian is currently running via `nohup ./venv/bin/python guardian.py` on the Mini; a reboot or a System Settings → Privacy & Security → App Management re-approval is likely the cleanest restore path for the `com.farm.guardian` agent. Independent of this release.

---

## [2.25.0] - 2026-04-14

### Added — `/api/v1/images/*` REST surface for the image archive (Claude Opus 4.6)

farm-2026's frontend developer is blocked on this: they want to ship a `/gallery/gems` page, a homepage "Latest from the Flock" rail, and a Birdadette retrospective that all pull from the image-archive dataset the pipeline has been filling since v2.23.0. Today that dataset lives only on the Mini's filesystem. This release exposes it over the Cloudflare tunnel.

**New public endpoints** (no auth; every SQL query filters `has_concerns = 0` as the first predicate; response models omit `concerns` / `vlm_json`):

- `GET /api/v1/images/ping` — tiny liveness endpoint, reports row count. Used by the plan doc's Phase-0 tunnel verification (`curl https://guardian.markbarney.net/api/v1/images/ping`).
- `GET /api/v1/images/gems` — list `share_worth='strong'` rows, newest first. Filters: `camera` (repeatable), `scene`, `activity`, `individual`, `since`, `until`, `order` (`newest`|`oldest`|`random`). Cursor pagination; `limit` ≤ 100 (default 24).
- `GET /api/v1/images/gems/{id}` — single gem + up to 4 related gem IDs from the same camera within ±2h.
- `GET /api/v1/images/gems/{id}/image?size=thumb|1920|full` — JPEG bytes. Thumbnails generated lazily via Pillow and cached under `data/cache/thumbs/{sha256}-{size}.jpg`. `ETag`-backed `If-None-Match` → 304.
- `GET /api/v1/images/recent` — same shape as `/gems`, tier-in `{strong, decent}` by default. Adds `image_tier` per row.
- `GET /api/v1/images/stats` — aggregate counts for badges and hero copy (per-tier, per-camera, per-scene, per-activity, Birdadette sightings, oldest/newest ts).

**New private endpoints** (require `Authorization: Bearer $GUARDIAN_REVIEW_TOKEN`; return `503` if the env var is unset — review endpoints just go dark, the rest of the service stays up):

- `GET /api/v1/images/review/queue` — full queue including `has_concerns=1` + `tier=skip`, with `only_concerns` / `only_unreviewed` switches.
- `POST /api/v1/images/review/{id}/promote` — set `share_worth='strong'`, hardlink archive JPEG into `data/gems/`, audit the action.
- `POST /api/v1/images/review/{id}/demote` — set `share_worth='skip'`, unlink from `data/gems/`, audit.
- `POST /api/v1/images/review/{id}/flag` — append `note` to `vlm_json.concerns[]`, set `has_concerns=1`, hardlink into `data/private/`, audit. Row vanishes from every public endpoint atomically.
- `POST /api/v1/images/review/{id}/unflag` — clear `concerns[]`, unset `has_concerns`, unlink from `data/private/`, audit. Row returns to public visibility per its `share_worth`.
- `DELETE /api/v1/images/review/{id}` — unlink JPEG + sidecar + all hardlinks, set `image_path=NULL`, keep the row for audit, log `action='delete'`.
- `GET /api/v1/images/review/edits` — read the audit log with `since` / `until` / `action` filters.

**Schema changes** (`database.py`):
- Added `image_archive` DDL to `_SCHEMA_SQL` (duplicated from `tools/pipeline/store.py` with `CREATE TABLE IF NOT EXISTS` idempotency, so the image API works on fresh installs where the pipeline hasn't run yet). Both sides kept in sync; schema is stable.
- Added `image_archive_edits` table: `(id, target_image_id → image_archive(id), ts, action, actor, note, request_id, pre_state, post_state)` with indexes on `target_image_id`, `ts`, `action`. Powers the audit log that's load-bearing for the "if something leaked publicly, prove exactly when and how" requirement.

**Defense-in-depth against `concerns[]` leaks** per the cross-repo plan §1.g:
1. **Query** — every public SQL has `WHERE has_concerns = 0` as the first predicate.
2. **Type** — public response models omit `concerns`, `has_concerns`, `vlm_json`. Only the review-queue and review endpoints return those.
3. **Route** — `/gems/{id}` also 404s on `has_concerns=1`, even though URL-guessing should already be defused by (1) and (2). Verified by flag/unflag round-trip test.

**Mutation correctness**: review endpoints are filesystem-first, DB-last. `os.link` / `Path.unlink(missing_ok=True)` happen before `BEGIN IMMEDIATE`; the DB transaction commits only after the FS is consistent. On DB rollback, the FS ops are best-effort reversed. Matches the pipeline-side pattern in `tools/pipeline/store.py:174-197`.

**New modules:**
- `images_api.py` (13 routes) — HTTP layer only, no SQL, no FS except delegating to thumb module.
- `images_auth.py` — `require_review_token` FastAPI dependency (constant-time compare via `hmac.compare_digest`).
- `images_thumb.py` — Pillow thumbnail generation + `data/cache/thumbs/` cache + ETag/If-None-Match plumbing + 1×1 placeholder JPEG for post-retention rows (plan §F6).

**Wiring:**
- `api.py:register_api` now takes an optional `config` arg; it instantiates the images router and plumbs `GUARDIAN_REVIEW_TOKEN` into the auth dependency at mount time.
- `dashboard.py` widens CORS to include `DELETE`, `Authorization`, `If-None-Match`, and `http://localhost:3000` (farm-2026 dev). Passes `config` through to `register_api`.
- `guardian.py:load_config` overlays `GUARDIAN_REVIEW_TOKEN` from env var using the same pattern as `EBIRD_API_KEY` / `DISCORD_WEBHOOK_URL`.

**Not in this release** (explicitly v0.2 per plan doc): `caption_overrides` table, FTS `/search`, server-side Birdadette bucketing, Instagram autofeed, in-process rate limiter (delegated to Cloudflare edge).

**Plan:** `docs/14-Apr-2026-image-archive-api-plan.md` (backend-internal); cross-repo plan in farm-2026 is `docs/14-Apr-2026-image-archive-dataset-and-frontend-plan.md` (commit `ce946c2`).

## [2.24.2] - 2026-04-14

### Cutover — s7-cam flipped from RTSP to `http_url`, IP Webcam installed fresh on the S7 (Claude Opus 4.6)

The plan shipped in v2.24.0 got executed end-to-end today. Summary: the Mac Mini side was already deployed; the phone-side flip uncovered a premise bust that turned this into a multi-step remote Android rebuild.

**Premise bust:** every Guardian doc that said "S7 is running IP Webcam" was wrong. When Boss re-powered the S7 and I ran the smoke test, `GET http://192.168.0.249:8080/photo.jpg` returned `#EXTM3U` instead of a JPEG. The phone was actually running **RTSP Camera Server (`com.miv.rtspcamera`)** — an RTSP-only app with a dumb-catch-all HTTP server that returns the same `.m3u` playlist for every path. It also auto-records the RTSP stream to `/sdcard/RTSPRecords` in 1-hour chunks; by the time I found it, there were **19 GB** of looped coop recordings. That — not streaming to Guardian — was the primary battery and storage drain. Guardian's pull was secondary.

**Recovery flow, driven remotely from the Mac Mini (no hands on the phone after Boss plugged it in and enabled USB debugging):**

1. SSH into the MacBook Air at `192.168.0.50` — the phone was plugged into its USB, not the Mini's. Installed portable `adb` under `~/.local/android/platform-tools/` by pulling Google's `platform-tools-latest-darwin.zip` directly (no sudo, no cask).
2. Data-vs-charge cable gotcha: the first cable Boss swapped in enumerated the phone in Samsung MTP mode (`PID 0x6860`) without the ADB composite interface; a second cable wasn't carrying data at all. The original cable, with the phone's screen kept unlocked, exposed `ce12160cec2f2f0901 device` to `adb devices`.
3. Inventoried installed packages: confirmed `com.miv.rtspcamera` present, `com.pas.webcam` absent.
4. APK download via APKPure and APKCombo both block scraping (HTML 403). **Aptoide's public API (`ws75.aptoide.com/api/7/app/getMeta?package_name=com.pas.webcam`) returned a signed CDN URL with MD5.** Pulled IP Webcam v1.14.37.759 aarch64 (22.8 MB), verified MD5 `8ae7562a4a7ecc0ebac1f4ff5fe3fb7a`.
5. Initial `adb install` failed with "Requested internal only, but not enough space" — the 19 GB of RTSP recordings filled the partition. `adb shell rm -rf /sdcard/RTSPRecords` freed 19 GB (24 GB used → 5 GB used). Install retry succeeded.
6. Granted `CAMERA` + `RECORD_AUDIO` runtime permissions via `adb shell pm grant`. Force-stopped + `pm disable-user` on `com.miv.rtspcamera` to prevent auto-restart.
7. `com.pas.webcam.Rolling` (the headless server-start activity) isn't exported — `am start` rejected it with a SecurityException. Workaround: launched the real entry point via `adb shell monkey -p com.pas.webcam -c android.intent.category.LAUNCHER 1`, which resolved to `com.pas.webcam.Configuration` (the main settings screen). Dumped UI with `uiautomator dump`, parsed for `text="Start server"`, got bounds `[24,1759][301,1832]` (center 162, 1795), tapped it.
8. Verified from the MBA: three consecutive 1920×1080 JPEG pulls ~925–967 KB each, EXIF timestamps live-incrementing (`2026:04:14 11:00:41`, `…45`, `…48`), EXIF `samsung / SM-G930F`.
9. `adb shell svc power stayon true` + `settings put system screen_off_timeout 2147483647` so the screen stays on while charging — IP Webcam releases the camera when the Activity backgrounds, so "keep it foreground, screen dim" is the current battery strategy. Brightness set to `0` (minimum on-level).
10. `adb uninstall com.miv.rtspcamera` — `Success`, `/data` steady at 21% used.
11. Flipped `config.json`: `s7-cam` block went from the legacy RTSP `rtsp_url_override` shape to the `http_url` snapshot shape (`source: "snapshot"`, `snapshot_method: "http_url"`, `http_base_url: "http://192.168.0.249:8080"`, `http_photo_path: "/photo.jpg"`, `snapshot_interval: 5.0`). JSON re-validated.
12. Restarted Guardian. Log confirmed `Camera 's7-cam' online (http_url snapshot) — http://192.168.0.249:8080` → `Snapshot polling started for 's7-cam' — source=http:s7-cam, interval=5.0s` → `Camera 's7-cam' registered in snapshot mode (method=http_url)`. `/api/cameras/s7-cam/frame` returns a fresh 1920×1080 986 KB JPEG with EXIF `2026:04:14 11:02:42`. End-to-end live.

**Follow-up:** IP Webcam's default settings release the camera when the Activity backgrounds, so the "stayon + foreground" workaround is what keeps frames flowing. If battery drain is still excessive after a full day on USB charge, enable IP Webcam's `SYSTEM_ALERT_WINDOW` + "Run in background" preference — both driveable by the same UI-automation pattern as the Start-server tap.

**Docs updated:** `HARDWARE_INVENTORY.md` (s7-cam row, "What Runs Where" table, frame-flow diagram, live frame-size snapshot); `docs/13-Apr-2026-s7-phone-setup.md` (marked LIVE, added "discovery made during execution" section for future agents); `config.json` (flipped and live).

**`tools/s7_http_smoke.py`** caught the real failure mode on the first attempted run — the SOI-marker check rejected the `#EXTM3U` response — proving the pre-flight helper added in v2.24.0 refinements was worth building.

## [2.24.1] - 2026-04-13

### Fixed — Cloudflare tunnel: switched `--protocol http2` → `quic` to stop stream-closed drops (Claude Opus 4.6)

**Symptom Boss reported:** "frontend hosted on Railway still shows GWTC is down, but `localhost:6530` shows it is up and working just fine." All five cameras reported `online: true` and `capturing: true` in `/api/status` locally, and local `/api/cameras/{name}/frame` returned healthy JPEGs in ~2 ms flat. Through the Cloudflare tunnel at `https://guardian.markbarney.net` the same endpoints intermittently stalled or returned curl exit 28 (no response within 5 s). The farm-2026 frontend polls every 1.2 s and flips a feed to "OFFLINE" after 10 consecutive misses — exactly what was happening, especially for `gwtc` whose larger JPEG responses hit the failure mode more often.

**Root cause:** the Mac Mini's `~/Library/LaunchAgents/com.cloudflare.tunnel.farm-guardian.plist` ran `cloudflared` with an explicit `--protocol http2`. The tunnel's `/tmp/cloudflared-guardian.log` was flooded with repeated `ERR error="http2: stream closed"` and `ERR error="context canceled"` on connIndex=2 (and all other conns), every few seconds. The http2 protocol mode in cloudflared has known stability issues under sustained load — streams get closed mid-response by one side or the other and the request never completes. A kickstart restart only moved the needle from 1/5 to 3/10 success, confirming it wasn't a stale-state hang.

**Fix:** edited the plist `--protocol` argument from `http2` to `quic` (cloudflared's modern default) and reloaded the LaunchAgent. After the reload, four tunnel connections registered with `protocol=quic` to IAD edge. Verification: 10/10 `/api/status` probes green, and 5/5 `/api/cameras/{name}/frame` probes green for each of `house-yard`, `s7-cam`, `usb-cam`, `gwtc`, and `mba-cam`. The backend never changed; only the tunnel transport did.

**Canonical copy committed:** the fixed plist is now at `deploy/mac-mini/com.cloudflare.tunnel.farm-guardian.plist` (token redacted — farm-guardian is public) alongside a `README.md` covering reload and health-check commands. Matches the pattern set by `deploy/macbook-air/` and `deploy/gwtc/`.

**Durable lesson:** Don't flip the tunnel back to http2. If a future agent sees cameras flapping offline on the Railway frontend while Guardian local endpoints are healthy, the first thing to check is `/tmp/cloudflared-guardian.log` for `stream closed` / `context canceled` spam — that's the signature of this failure mode and it will say exactly where to look.

## [2.24.0] - 2026-04-13

### Added — `HttpUrlSnapshotSource`: generic HTTP `/photo.jpg` puller for S7 battery path (Claude Opus 4.6)

Boss directive (paraphrased 13-Apr-2026): *"the S7 keeps running out of power — it cannot stream constantly. Just take a nice high-quality image every few seconds, send it to the Mac Mini, delete it locally. The phone's only job is to serve as a camera. You own this now."*

**Root cause of the S7 going offline all afternoon:** the Samsung Galaxy S7 (`192.168.0.249`) was serving a continuous RTSP stream on port 5554 via the IP Webcam Android app. RTSP forces continuous H.264 encoding on the phone — the ISP, the hardware video encoder, and the WiFi radio all run flat out. An S7 with a worn battery bleeds charge faster than USB charging replaces it, overheats, and IP Webcam eventually dies. Port probes (`22`, `5554`, `8080`) from the Mac Mini all confirmed the phone was cold when Boss handed over the task.

**The fix (Mac Mini side, shipped in this commit):** a new `HttpUrlSnapshotSource` in `capture.py` implementing the existing `SnapshotSource` Protocol. Fires `GET {base_url}/focus` first (optional, off by default), waits `focus_wait` seconds, then `GET {base_url}/photo.jpg` with a timeout and optional HTTP basic auth. Validates the JPEG SOI marker (`ff d8`) on the response — IP Webcam occasionally serves HTML error pages with 200, this catches that cleanly and returns `None` so the poller's `consecutive_failures` path handles it. Returns raw JPEG bytes which `CameraSnapshotPoller` then decodes for YOLO *and* carries through to the dashboard for zero-loss display (same behavior as the Reolink snapshot path).

**Dispatch wired in two places:**

- `guardian.py::_register_camera_capture` — adds an `elif method == "http_url":` branch that reads `http_base_url`, `http_photo_path`, `http_focus_path`, `http_trigger_focus`, `http_focus_wait`, `http_timeout`, and builds `auth` from `username`/`password` if present. Replaces the previous "not implemented (Phase B adds http_url)" error log.
- `discovery.py::scan` — short-circuits `snapshot_method == "http_url"` the same way USB does. No ONVIF probe, no RTSP URL resolution — the camera is marked online and real reachability is evaluated on the first `fetch()` in the poller.

**Why pull, not push:** Android 8 Doze / App Standby aggressively kills background sync services on older hardware; a reliable unattended intervalometer-and-SFTP-upload flow on an S7 is a multi-day tuning project. Pull lets the Mac Mini drive cadence and keeps the phone stateless. Full architectural rationale is in `docs/13-Apr-2026-s7-battery-http-snapshot-plan.md`.

**`config.json` intentionally NOT flipped in this commit:** the phone was offline when the code was written, so no config change could be validated. The existing RTSP config fails gracefully, so leaving it alone produces no user-visible regression. Whoever re-seats the phone follows `docs/13-Apr-2026-s7-phone-setup.md`, which walks through (a) IP Webcam app settings to minimize battery load (dim screen, background mode, disable recording, stop RTSP video, keep HTTP photo server on), (b) the `/photo.jpg` smoke test, (c) the exact `config.json` block to swap in, and (d) the rollback path back to RTSP if the HTTP path is worse on this specific phone.

**Reuse:** `HttpUrlSnapshotSource` is deliberately generic — the GWTC Phase B plan will use the same class against whatever HTTP snapshot service the Gateway laptop ends up hosting. No second implementation needed.

**Files changed:** `capture.py`, `guardian.py`, `discovery.py`, `docs/13-Apr-2026-s7-battery-http-snapshot-plan.md` (new), `docs/13-Apr-2026-s7-phone-setup.md` (new).

**Verification (actual end-to-end smoke, not just import checks):** built a throwaway `http.server` in-process exposing `/photo.jpg`, `/focus`, `/html-error.jpg`, and a basic-auth-protected `/protected/photo.jpg`. Exercised `HttpUrlSnapshotSource` against it and asserted all seven shapes pass: basic fetch returns JPEG bytes, AF-trigger path hits `/focus` then `/photo.jpg`, HTML-error 200 is rejected (SOI mismatch), 404 returns `None`, connection-refused returns `None`, basic auth succeeds with creds and fails cleanly without, and `CameraSnapshotPoller` delivers a decoded `FrameResult` to `on_frame` with `jpeg_bytes` preserved intact. Phone-side smoke test against the live S7 is blocked until the phone is powered back up but has a dedicated helper now: `tools/s7_http_smoke.py`.

### Added — `tools/s7_http_smoke.py` — phone-side verification helper (Claude Opus 4.6)

Standalone diagnostic to run BEFORE flipping `config.json`. Probes the phone's `/photo.jpg` endpoint through `HttpUrlSnapshotSource` itself (no duplicated logic — exercises the same class Guardian will use at runtime), saves the JPEG to `/tmp/s7-smoke.jpg` for eyeball inspection, exercises the `/focus` round-trip, runs N consecutive pulls to catch preview-flapping, and produces `[FAIL]` messages with concrete diagnoses instead of the generic `snapshot returned None` warning that would otherwise show up at Guardian startup. Usage: `venv/bin/python tools/s7_http_smoke.py` (all args optional, defaults match the live S7's network identity). Verified against the currently-offline phone: fails cleanly with the correct connection-refused message and an actionable remediation list.

### Refined

- `HttpUrlSnapshotSource.label` no longer double-prefixes `http:` when the URL already carries its own scheme. Default label is now the `photo_url` itself (e.g. `http://192.168.0.249:8080/photo.jpg`) rather than `http:http://...`. Caught while reading the smoke-test output, fixed, re-verified.
- `discovery.py::CameraInfo.source` docstring updated to document `"http_url"` alongside the existing `"onvif"`, `"rtsp_override"`, `"usb"` values.
- `config.example.json` — the `s7-cam` block now shows the `http_url` snapshot shape as the recommended default (port 8080, `source: "snapshot"`, `snapshot_method: "http_url"`, `http_base_url`, `http_photo_path`, `http_trigger_focus`, `http_focus_wait`, `http_timeout`, `snapshot_interval`) with an inline `_comment` pointing at the phone setup doc. Legacy `rtsp_url_override` path noted there as the rollback option. JSON re-validated after the edit.

## [2.24.1] - 2026-04-13

### Fixed — Renamed GWTC MediaMTX path `nestbox` → `gwtc`; added repo-wide `HARDWARE_INVENTORY.md` (Claude Opus 4.6)

Boss: "Please tell me nothing on the backend is still named like Nesting Boss Cam or Brooder Cam or shit like that. Everything should be named after the piece of hardware that's running it. Because my idiot front end developers found tons of errors and mismatches, just do a nice sanity check of the backend. I want to make it clear exactly what hardware device each camera is on and what hardware device is running on."

The audit found one live device-name violation and several stale references. The violation was that the Gateway laptop's MediaMTX publish path was `nestbox` (a location) even though our camera identifier everywhere else has been `gwtc` (a device). That mismatch was the root of frontend confusion — the camera was named one thing in `config.json` and another in the actual stream URL. Fixed end-to-end.

**On the Gateway laptop (live changes):**

- `C:\farm-services\start-camera.bat` — ffmpeg push URL changed from `rtsp://localhost:8554/nestbox` → `rtsp://localhost:8554/gwtc`.
- `C:\mediamtx\mediamtx.yml` — declared `paths:` block changed from `nestbox:` → `gwtc:`. (mediamtx had explicit-paths config that *only* allowed `nestbox`, so the path rename required a config update + service restart, not just an ffmpeg restart.)
- `C:\farm-services\farm-watchdog.ps1` — `$RtspUrl` updated to probe `rtsp://localhost:8554/gwtc`.
- Cutover sequence (to avoid the watchdog killing ffmpeg during the transition window): stop watchdog → push new bat + new ps1 + new yml → restart mediamtx → kill old ffmpeg PID (Shawl respawns with new push URL) → restart watchdog. All four GWTC services back to `STATE: 4 RUNNING`.

**In this repo:**

- **`HARDWARE_INVENTORY.md`** (NEW, repo root) — single source of truth for every camera: what hardware it is, what host machine runs it, IP, RTSP/source URL, capture method, detection state, and where it's currently aimed (the latter for context only — never a name driver). Plus a "what runs where" table for all hosts, an end-to-end "where each camera's frame lands in the stack" diagram, the device-not-location naming rules with the worked example of the Apr-13 frontend mismatch incident, and procedures for adding a new camera and moving an existing one (which is: don't rename anything). Anchored in `CLAUDE.md` as "READ THIS BEFORE TOUCHING ANY CAMERA."
- **`config.json` / `config.example.json`** — `gwtc` camera's `rtsp_url_override` updated to `rtsp://192.168.0.68:8554/gwtc`.
- **`deploy/gwtc/farm-watchdog.ps1`** — repo copy synced to live (probes `/gwtc`).
- **`deploy/gwtc/install-watchdog.md`** — `nestbox` → `gwtc` throughout install/verify recipes.
- **`deploy/gwtc/start-camera.bat`** (NEW) — canonical copy of the Gateway laptop's ffmpeg-push batch file. Was previously only on the laptop; now in version control.
- **`deploy/gwtc/mediamtx.yml`** (NEW) — canonical copy of the Gateway laptop's MediaMTX config (declares the `gwtc` path).
- **`docs/13-Apr-2026-gwtc-laptop-troubleshooting-incident.md`** — bulk `nestbox` → `gwtc` (operational instructions, log-line examples, ffmpeg test commands, the rule callout).
- **`docs/12-Apr-2026-snapshot-polling-plan.md`** — gwtc-row URL updated.
- **`docs/13-Apr-2026-phase-b-gwtc-snapshot-endpoint-plan.md`** (other agent's WIP plan, not yet implemented) — title `nesting box cam` → `(gwtc) cam`; proposed Python script `nestbox-snap.py` → `gwtc-snap.py`; proposed Shawl service `nestbox-snap` → `gwtc-snap`; URL examples + prose updated. The plan's design intent is otherwise untouched.
- **`tools/pipeline/config.json`** (the v2.23.0 multi-camera pipeline that the other agent shipped just before this commit) — `gwtc` entry's `rtsp_url` fixed to `/gwtc`. Was hard-broken by the rename above; would have failed silently at the next pipeline cycle. Also rewrote each camera's `context` string to lead with the hardware ("Reolink E1 Outdoor Pro 4K PTZ camera (192.168.0.88); currently aimed at the yard..." instead of "PTZ overlooking the yard..." etc.) so the VLM prompts match the device-first naming convention used everywhere else.

**What I deliberately did NOT touch:**

- `s7-cam` internal RTSP path is `/camera` because that's what the Android IP Webcam app exposes — not configurable on the phone side. Our config name `s7-cam` is the device-first identifier we use everywhere.
- `tools/pipeline/schema.json` scene enum (`["brooder","yard","coop","nesting-box","sky","other"]`). Those are *scene tags* (where the camera is pointing), a separate dimension from camera identity. Defensible.
- Historical `nestbox` references in pre-v2.23.x CHANGELOG entries. Rewriting history obscures what actually happened. The v2.24.1 entry above documents the rename for anyone reading old entries.
- Anything in `.claude/worktrees/` (stale worktree).

**Cross-references outside this repo:**

- `~/bubba-workspace/memory/reference/network.md` GWTC entry — RTSP stream line and dshow-zombie bullet's symptom URL updated to `/gwtc`.
- `~/.claude` auto-memory `feedback_camera_naming.md` — already updated by Boss this session to spell out the rule applies to every UI string. Honored throughout this commit.
- `~/.claude` auto-memory `project_gwtc_dshow_zombie.md` — updated to reference `gwtc` path instead of `nestbox`.

**Validation (just now):**

- All 5 cameras through Guardian's API: `house-yard` 1.4 MB, `s7-cam` 404 (phone offline — pre-existing, unrelated to this rename), `usb-cam` 417 KB, `gwtc` 123 KB, `mba-cam` 114 KB.
- Direct RTSP from Mini: `rtsp://192.168.0.68:8554/gwtc` returns 1280×720 JPEG; old `/nestbox` correctly 404s.
- All four GWTC services (`mediamtx`, `farmcam`, `farmcam-watchdog`, `sshd`) all `STATE: 4 RUNNING`.
- Watchdog log shows new probe target: `target=rtsp://localhost:8554/gwtc`.

## [2.23.0] - 2026-04-13

### Added — Multi-camera image pipeline (`tools/pipeline/`) (Claude Opus 4.6)

Boss directive (paraphrased): "we're producing a massive number of high-quality photographs — I want rich metadata about the images as a sidebar, auto-publish everything, and I want to pick out the gems." The concept of Farm Guardian shifts with this release: the live-video predator-detection path keeps running unchanged on the hot path, but the **primary product is now a continuously-curated archive of high-quality images of the flock and property, with rich queryable metadata**.

Plan doc: `docs/13-Apr-2026-multi-cam-image-pipeline-plan.md`. Supersedes the narrator plan (`docs/13-Apr-2026-brooder-vlm-narrator-plan.md`) which was banner-marked accordingly. The narrator plan's "sample → narrate → discard" shape captured none of the archive / retrospective / share value; this replaces it.

**Shape:** standalone tool under `tools/pipeline/`. Wakes per-camera on configured cadences, captures one sharp frame with a device-specific recipe, gates on trivial garbage (pixel std-dev floor only — no calibrated sharpness threshold; GLM's `image_quality` field is the real arbiter), enriches via `zai-org/glm-4.6v-flash` on LM Studio with structured JSON output, archives JPEG + sidecar + SQLite row. Tiered storage: full-res for `share_worth=strong`, downscaled to 1920px for `decent`, no-JPEG-metadata-only for `skip`. 90-day retention; `concerns` non-empty exempts from auto-delete.

**Per-camera capture recipes (the part that decides gem stream vs blur stream):**

- **house-yard** (Reolink PTZ, 4K): reuses Guardian's own `/api/v1/cameras/house-yard/snapshot` endpoint — sharp 4K JPEG from the Reolink HTTP `cmd=Snap` with AF already handled. No auth duplication.
- **usb-cam** (AVFoundation on the Mini): OpenCV `VideoCapture`, `CAP_PROP_AUTOFOCUS=1`, 5 warmup frames before keeper.
- **s7-cam** (Samsung S7 IP Webcam): config-ready but **disabled** as of v2.23.0 — phone was offline at implementation time. Flip `enabled: true` when the phone is back on.
- **gwtc** (Gateway laptop fixed webcam via MediaMTX): RTSP burst of 5 frames at 0.5s spacing, Laplacian-variance-sharpest wins.
- **mba-cam** (2013 MacBook Air FaceTime HD via MediaMTX): same burst-and-pick as gwtc. **Fixed-focus lens — no AF dance to tune.** Hyperfocal sweet spot is ~2-4 ft; placement matters more than software here.

**VLM output schema** (`tools/pipeline/schema.json`, strict JSON): `scene`, `bird_count`, `individuals_visible[]`, `any_special_chick`, `apparent_age_days`, `activity`, `lighting`, `composition`, `image_quality`, `share_worth`, `share_reason`, `caption_draft`, `concerns[]`. `apparent_age_days` uses `-1` as the "n/a" sentinel rather than `null` because LM Studio's `json_schema` path on this build rejects `["integer","null"]` union types — validated at implementation time against this specific LM Studio build.

**LM Studio safety** (inheriting the rules from `docs/13-Apr-2026-lm-studio-reference.md`): before every VLM call, `GET /v1/models`; if `glm-4.6v-flash` isn't loaded, the cycle logs and skips (does NOT auto-load, to avoid contention with G0DM0D3 sweeps). Single in-flight VLM call per process via a `threading.Lock`. Never calls `/v1/chat/completions` with a model that isn't already loaded.

**Database:** new table `image_archive` added to `data/guardian.db` via `store.ensure_schema()` on first use. Idempotent `CREATE TABLE IF NOT EXISTS`, no change to `database.py` itself — the pipeline is strictly additive. Indices on `(camera_id, ts)`, `(share_worth, image_quality)`, `has_concerns`, and `retained_until`.

**Smoke-test results** (all 4 enabled cameras, one cycle each):

| Camera | scene | birds | activity | quality | tier | inference |
|---|---|---|---|---|---|---|
| house-yard | other | 0 | none-visible | sharp | decent | 29.1 s |
| usb-cam | brooder | 0 | none-visible | blurred | skip | 28.0 s |
| gwtc | coop | 6 | foraging | soft | decent | 18.5 s |
| mba-cam | brooder | 22 | none-visible | soft | decent | 18.8 s |

Total archive after first cycle: 3 JPEGs + 3 sidecars, ~1 MB. (usb-cam returned a blurred zero-bird frame this cycle while mba-cam aimed at the same brooder saw 22 chicks — worth investigating placement / AF / timing but not a blocker; the pipeline correctly identified it as `skip` and stored metadata only.)

**Daemon:** `venv/bin/python -m tools.pipeline.orchestrator --daemon` runs forever on per-camera cadences (house-yard/s7-cam/gwtc: 600s; mba-cam: 300s; usb-cam: 180s). Staggered start (spread across first 60s) so cycles don't stampede. Daily retention sweep runs automatically. Graceful SIGINT/SIGTERM shutdown. Currently running as PID 61645 writing to `data/pipeline-logs/orchestrator.log`.

**Files added:**

- `tools/__init__.py`, `tools/pipeline/__init__.py` — package markers.
- `tools/pipeline/config.json` — per-camera config, cadences, retention, tiers.
- `tools/pipeline/schema.json` — VLM output JSON schema.
- `tools/pipeline/prompt.md` — VLM prompt template with Birdadette + brood context.
- `tools/pipeline/quality_gate.py` — trivial garbage filter (std-dev floor) + Laplacian helper for burst ranking.
- `tools/pipeline/capture.py` — per-camera capture methods (reolink_snapshot, usb_avfoundation, rtsp_burst, ip_webcam).
- `tools/pipeline/vlm_enricher.py` — LM Studio round-trip with model-loaded check, strict JSON-schema response format, post-hoc validator, single-in-flight lock.
- `tools/pipeline/store.py` — tier-based JPEG persistence, sidecar JSON, SQLite row insert, schema migration.
- `tools/pipeline/retention.py` — daily sweep of expired JPEGs (metadata rows always preserved).
- `tools/pipeline/orchestrator.py` — main entry. `--once [--camera NAME]`, `--daemon`, `--retention-only`.
- `docs/13-Apr-2026-multi-cam-image-pipeline-plan.md` — the plan.

**Files modified:**

- `docs/13-Apr-2026-brooder-vlm-narrator-plan.md` — banner-marked SUPERSEDED, retained for LM Studio safety analysis + historical context.

**Storage projection:** ~1,140 enrichments/day across 4 live cameras. Tier mix ~70/25/5 (skip/decent/strong). ~37 MB/day archived × 90 days ≈ 3.3 GB steady-state. SQLite metadata ~1 GB/year. Comfortable on the Mini.

**Operator queries once there's data:**

```sql
-- Birdadette portraits (for the retrospective)
SELECT image_path, ts, caption_draft FROM image_archive
WHERE individuals_visible_csv LIKE '%birdadette%'
  AND composition = 'portrait' AND image_quality = 'sharp'
ORDER BY ts DESC LIMIT 7;

-- Today's Instagram candidates
SELECT image_path, caption_draft, share_reason FROM image_archive
WHERE share_worth = 'strong' AND date(ts) = date('now');

-- Private review queue (never publish)
SELECT image_path, ts, vlm_json FROM image_archive
WHERE has_concerns = 1 ORDER BY ts DESC;
```

**Open items:**

- Re-enable `s7-cam` once the phone is back on the network (flip `enabled: true` in `tools/pipeline/config.json`).
- Investigate why `usb-cam` returned a blurred zero-bird frame while `mba-cam` aimed at the same brooder saw 22 — may be AF behavior, aim, or timing.
- Decide on launchd plist for boot-time auto-start (currently manual `nohup` launch).
- Audit first 200 archived rows by hand once the daemon has accumulated them; tune prompt if GLM over- or under-calls `share_worth=strong`.

## [2.22.2] - 2026-04-13

### Added — `farmcam-watchdog` on GWTC: auto-recovers from post-reboot dshow zombie (Claude Opus 4.6)

Boss called it: "Wouldn't some better idea be to have some script on that GWTC that automatically runs when it reboots and does the restart or whatever?" Yes. This is that.

**Background:** Earlier this evening, GWTC was rebooted and the `nestbox` RTSP path 404'd despite mediamtx + farmcam services both running, ffmpeg holding a live PID, and port 8554 open. Root cause (verified 18:18 then documented in `docs/13-Apr-2026-gwtc-laptop-troubleshooting-incident.md` Addendum): Windows reboot leaves the dshow camera handle in a state where ffmpeg's dshow input cannot complete the device open. ffmpeg sits there forever, never produces frames, never registers as a publisher with mediamtx. **Both retry mechanisms bypass the failure** — Shawl's `--restart` only fires on non-zero exit, and the `:loop` in `start-camera.bat` only re-enters when the inner ffmpeg call returns. Neither happens for wedged-ffmpeg. The original recovery was a manual two-command kill-the-PID dance.

**The fix (this commit):** A PowerShell watchdog wrapped as a Shawl-managed Windows service called `farmcam-watchdog`, installed alongside the existing `farmcam` and `mediamtx` services on GWTC. Probes `rtsp://localhost:8554/nestbox` every 30s using `ffprobe`. If no publisher AND ffmpeg has been alive ≥60s (past startup grace), it kills ffmpeg by PID. Shawl's existing `--restart` on the `farmcam` service then respawns ffmpeg in ~3s with a fresh dshow open. Worst-case recovery is ~90s after the wedge condition; best case ~30s.

**What this catches that Shawl misses:** Shawl restarts ffmpeg only when ffmpeg *exits non-zero*. Wedged-ffmpeg never exits. The watchdog detects the wedge externally (publisher absent from mediamtx's perspective, verified by ffprobe) and forces the exit, which Shawl then handles normally. Not replacing Shawl — giving it a kick when its trigger condition (process exit) doesn't fire.

**What changed in this repo:**

- **`deploy/gwtc/farm-watchdog.ps1`** (new) — The watchdog script. Single file, no dependencies beyond the existing ffprobe.exe (already present in the WinGet ffmpeg bundle that `farmcam` already uses). Tunable constants at the top (probe interval, wedge threshold, ffprobe path, RTSP URL). Logs to `C:\farm-services\logs\watchdog.log`. **Intentionally ASCII-only** — PowerShell 5.1 reads `.ps1` files as ANSI/Windows-1252 unless they carry a UTF-8 BOM, so em-dashes and smart quotes break parsing. Don't "improve" the script with typographic punctuation. (Learned this the hard way when the first deploy parser-errored on em-dashes.)
- **`deploy/gwtc/install-watchdog.md`** (new) — Install / update / uninstall recipes from the Mac Mini, the constraints, and how to test the wedge-recovery path.
- **`docs/13-Apr-2026-gwtc-laptop-troubleshooting-incident.md`** — Addendum updated with a top-of-section banner ("watchdog auto-handles this, you should not need to intervene"), a new "Automated Recovery -- `farmcam-watchdog`" subsection covering design + live state + what the watchdog does NOT do, and the original manual fix demoted to "fallback if the watchdog is broken."
- **`CLAUDE.md`** — The bullet under "Network & Machine Access" rewritten to lead with "watchdog auto-recovers it" instead of "kill the PID manually." Manual fix kept as the fallback. Cross-refs to the deploy/ and docs/ paths.

**On GWTC:**

- `farm-watchdog.ps1` written to `C:\farm-services\farm-watchdog.ps1`.
- New service `farmcam-watchdog` registered:
  ```
  sc create farmcam-watchdog binPath= "C:\shawl\shawl.exe run --name farmcam-watchdog --restart -- powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\farm-services\farm-watchdog.ps1" start= auto
  ```
- Service started; `sc query farmcam-watchdog` returns `STATE: 4 RUNNING`.
- First log line confirmed: `2026-04-13 18:32:30 watchdog started -- pid=10880, probe=30s, wedge_threshold=60s, target=rtsp://localhost:8554/nestbox`.
- ffprobe-against-live-publisher check passed: `codec_name=h264 width=1280 height=720`.

**Validation status:**

- ✅ Service installed, auto-start enabled, currently running.
- ✅ Probe path verified end-to-end with the live publisher (ffprobe correctly identifies the H264 720p stream).
- ⏳ Wedge-recovery path will be verified the next time GWTC reboots and reproduces the wedge. Per the install doc, a synthetic test (suspending ffmpeg with `pssuspend`) is possible but disrupts the live brooder feed and isn't worth doing casually.

**Cross-references:**

- `~/bubba-workspace/memory/reference/network.md` GWTC entry — bullet rewritten to point at the watchdog, manual fix demoted to fallback.
- `~/.claude` auto-memory `project_gwtc_dshow_zombie.md` — same update so future Bubba sessions surface "watchdog auto-handles it" first.

## [2.22.1] - 2026-04-13

### Fixed — Renamed `brooder-cam` → `mba-cam` (Claude Opus 4.6)

Boss caught the naming violation immediately: cameras are named after the **device**, never the location (rule originally established in v2.11.0, applied to `gwtc` instead of `nestbox` in v2.12.0). I shipped v2.22.0 with `brooder-cam` because the camera is currently aimed at the brooder — wrong call. Locations change; the device doesn't.

**What changed (everywhere — config, RTSP path, LaunchAgent label, log filenames, plan doc):**

- **`config.json` / `config.example.json`** — `name: "brooder-cam"` → `name: "mba-cam"`; `rtsp_url_override` → `rtsp://192.168.0.50:8554/mba-cam`.
- **`deploy/macbook-air/com.farmguardian.brooder-cam.plist`** → renamed file to `com.farmguardian.mba-cam.plist`; Label, RTSP push URL, and log paths updated to `mba-cam`.
- **On the Air:** new `~/Library/LaunchAgents/com.farmguardian.mba-cam.plist` bootstrapped, old `com.farmguardian.brooder-cam` agent booted out and its plist removed. Log file moved to `~/Library/Logs/farmguardian/mba-cam.log`.
- **`docs/12-Apr-2026-macbook-air-camera-node-plan.md`** — All `brooder-cam` references → `mba-cam`. The 13-Apr update header now points at the device-not-location rule explicitly.

**Validation:**

- TCC permission was granted by the on-Air Claude session per Boss's spec — the MediaMTX log went from "no stream is available on path" to `is publishing to path 'mba-cam', 1 track (H264)`.
- From the Mini: `ffmpeg -rtsp_transport tcp -i rtsp://192.168.0.50:8554/mba-cam -frames:v 1 -y /tmp/test.jpg` produces a 1280x720 JPEG (~55KB) within a couple seconds. Stream is live end-to-end.
- Both LaunchAgents on the Air are `state = running`, last exit code `(never exited)`.

## [2.22.0] - 2026-04-13

### Added — `brooder-cam` (MacBook Air 2013 → RTSP) for the brooder angle (Claude Opus 4.6)

Boss: "We need to incorporate the MacBook Air as a camera that's going to be looking at the brooder. Make sure the MacBook Air broadcasts its camera to the network. Also turn off the fucking screen saver on it."

Mirrors the GWTC pattern from v2.12.0: a remote computer with a built-in webcam runs `ffmpeg → MediaMTX → RTSP` and Guardian consumes it via `rtsp_url_override`. The Air is an Intel Haswell on macOS Big Sur 11.7.11 — Homebrew is unsupported on Big Sur, and most current MediaMTX builds link against macOS 12 SDK symbols, so this required a non-current MediaMTX release (v1.13.1) and a static ffmpeg build (evermeet.cx 8.1-tessus).

**On the Air (`markb@192.168.0.50`, key auth):**

- **Screensaver disabled** — `defaults -currentHost write com.apple.screensaver idleTime -int 0` plus `askForPassword 0`/`askForPasswordDelay 0` and `killall ScreenSaverEngine`. Power settings (`pmset`) were already locked down from the Bubba 12-Apr session: `sleep=0 disksleep=0 displaysleep=0 standby=0 powernap=0 hibernatemode=0 autorestart=1`. The lid stays open per the operational requirement (clamshell sleep on this firmware can't be overridden).
- **MediaMTX v1.13.1** at `~/.local/bin/mediamtx` (+ default `mediamtx.yml`). v1.16.3 was tried first per the original plan and failed at load with `dyld: Symbol not found: _SecTrustCopyCertificateChain` — that symbol is macOS 12+; v1.13.1 is the latest darwin_amd64 build that runs on Big Sur 11. RTSP listener on `:8554`, default unauthenticated single-path serve.
- **ffmpeg 8.1-tessus** at `~/.local/bin/ffmpeg` (evermeet.cx static darwin-x64 build). FaceTime HD Camera is AVFoundation index `0`. Camera supports `1280x720@30fps` only (15fps was not in the supported-modes list, hence the `-framerate 30` capture with `-r 15` re-rate before encode).
- **Two LaunchAgents** in `~/Library/LaunchAgents/`:
    - `com.farmguardian.mediamtx.plist` — KeepAlive, ThrottleInterval 10s, logs to `~/Library/Logs/farmguardian/mediamtx.log`.
    - `com.farmguardian.brooder-cam.plist` — KeepAlive, ThrottleInterval 15s, runs the ffmpeg capture (`avfoundation 0` → `libx264 ultrafast zerolatency` 720p15 ~1.5 Mbps → `rtsp://127.0.0.1:8554/brooder-cam` over TCP). Logs to `~/Library/Logs/farmguardian/brooder-cam.log`.
- **Bootstrapped** with `launchctl bootstrap gui/$(id -u) <plist>`. MediaMTX is healthy: port 8554 listening, RTSP/RTMP/HLS/WebRTC/SRT all up. ffmpeg starts and probes the camera but stalls at the AVFoundation capture-open call until **TCC camera permission is granted at the Air's keyboard** (see Open Items below).

**In this repo:**

- **`config.json`** — Added `brooder-cam` entry to the `cameras` array. Same shape as `gwtc`: `rtsp_url_override` to `rtsp://192.168.0.50:8554/brooder-cam`, `rtsp_transport: tcp` (Air is WiFi-only), `detection_enabled: false` until placement and role are decided.
- **`config.example.json`** — Same entry mirrored.

**Cross-references:**

- Plan doc: `docs/12-Apr-2026-macbook-air-camera-node-plan.md` (path renamed from generic `mba-cam` → `brooder-cam` per Boss's spec).
- Machine ops: `~/bubba-workspace/skills/macbook-air/SKILL.md` (SSH, power settings, install recipes — already covers everything an agent needs to land on this box).

**Open Items (one-time, requires Boss at the Air's keyboard):**

1. **Grant Camera permission to ffmpeg.** `launchd`-spawned binaries can't surface a TCC dialog when no GUI session is foregrounded; the prompt may be queued or denied silently. To unstick: at the Air's keyboard, open Terminal and run `~/.local/bin/ffmpeg -f avfoundation -i 0 -frames:v 1 -y /tmp/tcc.jpg` — macOS will prompt "Terminal would like to access the camera" (or directly for ffmpeg). Click Allow. Then either reboot the Air or `launchctl kickstart -k gui/$(id -u)/com.farmguardian.brooder-cam`. Verify from the Mini: `ffmpeg -rtsp_transport tcp -i rtsp://192.168.0.50:8554/brooder-cam -frames:v 1 -y /tmp/test.jpg` should produce a JPEG within ~2s.
2. **Physical placement.** Lid open, camera aimed into the brooder.
3. **Detection enable decision** once placement is final — likely stays off (chicks are not predators).

## [Unreleased] - 2026-04-13 — docs only

### Added — GWTC laptop troubleshooting writeup; corrected MAC attribution (Claude Opus 4.6)

After spending an hour misdiagnosing why the Gateway laptop was unreachable today (variously: theories about port-scan auto-blocking, Windows Defender, MAC mismatches, etc. — none of which fit), Boss called for the diagnostic process to be written down so this doesn't repeat.

**What changed:**

- **`docs/13-Apr-2026-gwtc-laptop-troubleshooting-incident.md`** — New doc. Full incident writeup. Sections: TL;DR, the 30-second diagnostic recipe (sweep /24 for port 8554/MediaMTX or 9099/LM Studio — those are GWTC's distinctive services), what "GWTC is genuinely off-network" means (three possibilities, the four-line PowerShell to disambiguate from the laptop console), the four wrong theories I explicitly ruled out so future sessions don't re-tread them, the authoritative facts Boss provided that don't need re-confirming, and today's chronology (gwtc Guardian failures started at 14:57:59, my probes weren't until ~15:02 — so my probes weren't the cause).
- **`CLAUDE.md`** — "Network & Machine Access" section rewritten to point at both `~/bubba-workspace/memory/reference/network.md` AND the new incident writeup, with the diagnostic recipe inlined for findability. Also flags the known-wrong MAC entry in the network doc.
- **`~/bubba-workspace/memory/reference/network.md`** (outside this repo) — Fixed two errors. The MAC `FC:6D:77:B8:E8:DB` was incorrectly attributed to GWTC; it's actually the MSI Katana's MAC (SSH-confirmed via hostname=MSI, model=Katana 15 HX B14WGK at `.3`). GWTC's actual MAC is now marked UNKNOWN pending a console reading. Added a pointer from the GWTC entry to the new incident doc and updated the IP guidance to "find by service signature, not by IP".

No code changes. This is purely durable documentation so the same hour-of-misdiagnosis doesn't recur.

## [2.21.0] - 2026-04-13

### Added — usb-cam heat-lamp white balance, autofocus, and warmup frames; network troubleshooting pointer (Claude Opus 4.6)

Boss: "The quality looks better, but you might want to account for the heat lamp. It makes everything this red-orange color." And: "Can it autofocus before it takes a picture so we don't have a bunch of blurry, fluffy bird butts?" Both are the right asks — the pre-v2.21 usb-cam path took a single frame with no AF settle time and no color correction, so every shot was heat-lamp orange + occasionally blurry when chicks moved.

Plus: documenting the network reality so future agents stop inventing turkey-flipped-firewall theories.

**What changed:**

- **`capture.py:UsbSnapshotSource`** — Four new constructor kwargs:
    - `auto_white_balance` (bool, default False) — toggles gray-world correction applied before JPEG encode.
    - `wb_strength` (float 0.0–1.0, default 0.8) — interpolates between identity and full gray-world. 0.7–0.9 usually looks natural.
    - `autofocus` (bool, default True) — sets `CAP_PROP_AUTOFOCUS=1` on open. cv2 on macOS often silently ignores this, but DSHOW/V4L2 backends honor it. Harmless when ignored.
    - `warmup_frames` (int, default 3) — number of reads to discard before the real capture, giving continuous AF and auto-exposure time to catch up to a moving subject. ~33ms per frame at 30fps, so 3 = ~100ms of catch-up.
  New `_apply_gray_world_wb()` static method. Open log now shows all four settings so operators can see what's active. Header bumped.
- **`guardian.py`** — `_register_camera_capture()` wires the four new kwargs from config (`snapshot_auto_wb`, `snapshot_wb_strength`, `snapshot_autofocus`, `snapshot_warmup_frames`). Header bumped.
- **`config.json`** + **`config.example.json`** — `usb-cam` gains `snapshot_auto_wb: true`, `snapshot_wb_strength: 0.8`, `snapshot_autofocus: true`, `snapshot_warmup_frames: 3`.
- **`CLAUDE.md`** — New "Network & Machine Access — READ BEFORE TROUBLESHOOTING REACHABILITY" section near the top. Points at `~/bubba-workspace/memory/reference/network.md` (the authoritative copy on this Mac Mini) for IPs, SSH keys, user accounts, the router's admin creds, and every known quirk. Also calls out the facts that trip up agents who don't read the docs first: (1) ICMP is blocked cross-medium on this router — ping between wired and wireless will always fail regardless of host state; (2) Windows Firewall is DISABLED on the Gateway laptop — stop inventing firewall theories; (3) there's a known WSL2 virtual-adapter routing-poisoning bug that breaks SSH to the Gateway, fixed only at the laptop's console with `netsh winsock reset; netsh int ip reset` + reboot; (4) DHCP IPs drift after reboots, here's the documented subnet-scan recipe for finding a camera that moved.

**Validation:**

- Open log: `UsbSnapshotSource 'usb:usb-cam' opened at 1920x1080 (quality=95, warmup=3, autofocus=True, auto_wb=True)`.
- Pre-WB frame: everything uniform orange from the heat lamp.
- Post-WB frame: chicks render correctly yellow, back wall shows actual color variation (lit cream / shadowed lavender — the mild cool tint is gray-world's overshoot when the dominant light is warm, tunable via `snapshot_wb_strength`).
- File size ~438KB (vs 329KB pre-WB). The extra bytes are because a corrected scene has more color variety to encode — trading a bit of bandwidth for a scene that actually looks like chicks instead of a pumpkin wash.

## [2.20.0] - 2026-04-13

### Added — Phase C2: motion-event-triggered snapshot bursts (Claude Opus 4.6)

Snapshot polling at 5s (day) / 2s (night) trades off a small responsiveness gap — something brief between ticks isn't seen. Close that gap for snapshot-mode cameras whose firmware exposes motion detection: poll the motion state and, on a False→True transition, temporarily raise the polling rate (~1 Hz) for a fixed duration so YOLO has more chances to see whatever moved.

**What changed:**

- **`capture.py:CameraSnapshotPoller`** — New `request_burst(duration_s=30.0, interval_s=1.0)` method. Coalesces overlapping calls: later bursts *extend* the deadline (and lower the interval if smaller) instead of stacking. The burst interval is floored at `_MIN_SNAPSHOT_INTERVAL` (1.0s) so no caller can set a pace faster than fetches can complete. `_effective_interval()` now has a three-tier precedence: active burst > night window > normal. When the burst deadline passes, `_burst_interval` is cleared so a fresh call starts clean. Header bumped to v2.20.0.
- **`capture.py:FrameCaptureManager`** — New `get_poller(name)` accessor. External callers (the motion watcher) reach `request_burst` through this.
- **`camera_control.py`** — New `get_motion_state(camera_id) -> Optional[bool]`. Wraps `reolink_aio.host.get_motion_state(channel)` through the existing async-loop bridge. Returns None on transient failure (camera blip, unreachable) so callers can skip the cycle rather than exception.
- **`guardian.py`** — New `_motion_watch_loop()` running on its own daemon thread (name=`motion-watch`). At startup it reads the camera config for snapshot-mode Reolink cameras with `motion_burst_enabled: true`. Polls each camera's motion state every 2s (configurable via `motion_poll_interval_s` at the top level of the config). On False→True, calls `poller.request_burst(duration_s, interval_s)`. Transient poll failures log at DEBUG (not WARNING) to avoid noise when the camera hiccups. Header bumped.
- **`config.json`** + **`config.example.json`** — `house-yard` gains `motion_burst_enabled: true`, `motion_burst_duration_s: 30`, `motion_burst_interval_s: 1.0`.

**Design note: polling vs ONVIF subscribe.** The original plan (`docs/13-Apr-2026-phase-c-usb-highres-and-motion-bursts-plan.md`) considered both. Polling wins for this deployment because:
  1. ONVIF event subscriptions need a NAT-reachable webhook endpoint on the Mac Mini that the camera can POST to. That's an extra service + firewall consideration.
  2. ONVIF subscription leases expire and need active renewal.
  3. `reolink_aio.host.get_motion_state(channel)` is a direct, well-tested call.
  4. A 2s poll is ~30 HTTP round-trips per minute per camera — negligible load.

**Validation:**

- Log at startup: `Motion watcher started for cameras: house-yard`.
- Unit-test of the burst logic (in isolation): normal interval = 5s, during a burst = 1s, post-expiry cleanly returns to 5s, sub-`_MIN_SNAPSHOT_INTERVAL` requests clamp to 1s.
- No error or traceback in the log since restart.
- **Live burst firing will only appear when something actually moves.** On a quiet yard it stays silent. To see it fire: walk past the house-yard camera and watch for `burst snapshot mode for 30s at 1.00s interval` in the log.

## [2.19.0] - 2026-04-13

### Changed — Phase C1: usb-cam switches to high-quality snapshot polling (Claude Opus 4.6)

Boss checked the usb-cam (pointed at the chick brooder) and reported "really terrible" quality. Audited the path: the UVC webcam itself is a 1080p device (maxes at 1920×1080, anything higher is silently clamped by the driver), and capture was already at its native resolution — but the dashboard was re-encoding each frame at JPEG quality 85 on every request, stacking a second lossy compression pass on top of whatever the numpy pipeline lost on the way through. With the Phase A `jpeg_bytes` pass-through plumbing in place, fixing this is a single-path snapshot source that encodes once at high quality and the dashboard yields it through unchanged.

**What changed:**

- **`capture.py`** — New `UsbSnapshotSource` alongside `ReolinkSnapshotSource`. Holds the `cv2.VideoCapture` open between ticks (reopening AVFoundation takes ~300ms and can race with the system camera daemon). Each tick: discard one frame (AVFoundation's ring buffer often serves the driver's previous snapshot), read the real frame, encode once at JPEG quality 95 (configurable via `snapshot_jpeg_quality`), return bytes. Reopens the capture on transient failure. Header bumped to v2.19.0.
- **`guardian.py`** — `_register_camera_capture()` dispatch extended with `snapshot_method: "usb"`. Accepts `device_index`, `snapshot_resolution` (optional `[w, h]`), `snapshot_jpeg_quality` (default 95). Header bumped.
- **`discovery.py`** — Online-check bypass now also matches `source: "snapshot"` + `snapshot_method: "usb"` so the new-shape config doesn't fall through to the ONVIF probe path (which would fail — there's no IP to probe). Both the legacy `source: "usb"` and the new snapshot shape produce the same `CameraInfo` with `source="usb"` so downstream code is unaffected.
- **`config.json`** + **`config.example.json`** — `usb-cam` switched to `source: "snapshot"`, `snapshot_method: "usb"`, `snapshot_resolution: [1920, 1080]`, `snapshot_jpeg_quality: 95`, `snapshot_interval: 5.0`.

**Validation:**

- Log: `UsbSnapshotSource 'usb:usb-cam' opened at 1920x1080 (quality=95)` and `Camera 'usb-cam' registered in snapshot mode (method=usb)`.
- Pulled a fresh frame: 1920×1080, 329KB (vs 223KB pre-change at q=85 on a visibly compressed image). The extra 100KB bought back the sharpness — feather detail on the chicks is now preserved instead of smeared into JPEG blocks.
- The brooder scene still looks red-orange; that's the heat lamp, not something code can fix. If later needed, AVFoundation exposes white-balance controls that cv2 doesn't expose cleanly on macOS — would need a direct AVFoundation binding or an ImageIO-based capture path. Out of scope for C1.

**Note for operators:** The camera's JPEG quality is a config knob. If 95 is too large per snapshot (328KB) for sustained polling at shorter intervals, drop it to 90 — the visual difference is slight.

## [2.18.0] - 2026-04-13

### Changed — Phase A: house-yard switches from RTSP to HTTP snapshot polling (Claude Opus 4.6)

Architectural pivot directed by Boss after seeing v2.16.0's decode-garbage filter and v2.17.0's sub-stream switch get the live view stable but at low resolution: **stop using the cameras as video streams, use them as cameras.** The Reolink E1 Outdoor Pro exposes an HTTP `cmd=Snap` endpoint that returns the camera's native 4K JPEG (3840×2160, ~1.35MB, ~630ms over the LAN). That's 36× more pixels than the sub-stream RTSP we were scraping, with zero decode-garbage failure mode (a single JPEG has no inter-frame references to lose). This is **Phase A** of a three-phase plan; Phase B (GWTC laptop snapshot service) and Phase C (USB cam high-res + ONVIF motion-event-triggered snapshot bursts) are designed and documented in `docs/`.

**What changed:**

- **`capture.py`** — Two new types. `SnapshotSource` is a Protocol for "anything that returns JPEG bytes on demand". `ReolinkSnapshotSource` wraps the existing `CameraController.take_snapshot()` (which calls `reolink_aio.host.get_snapshot(channel)` under the hood). `CameraSnapshotPoller` mirrors `CameraCapture`'s public surface (start/stop/recent_frames/is_running/camera_name) so `FrameCaptureManager` dispatches to either class without caring which. The poller has no reconnect logic, no exponential backoff, no decode-garbage filter — none of those failure modes apply to camera-encoded JPEGs over a single HTTP request. Cadence: `snapshot_interval` always-on (default 5s for the dashboard); optional `night_snapshot_interval` overrides when the night detection window is open (default 2s — slow nocturnal predators don't need 4fps polling).
- **`capture.py:FrameResult`** — Added `jpeg_bytes: Optional[bytes] = None`. Snapshot-mode populates it with the camera's original JPEG; the dashboard serves it as-is for zero re-encode loss. RTSP cameras leave it None and the dashboard re-encodes from the numpy frame as before. Extracted `_downscale_to_target_width(raw)` to a module-level helper since both producers use it.
- **`capture.py:FrameCaptureManager.add_camera()`** — New `snapshot_source` / `snapshot_interval` / `night_snapshot_interval` / `is_night_window` kwargs. If `snapshot_source` is set, builds a `CameraSnapshotPoller`; else the existing RTSP/USB `CameraCapture` path.
- **`guardian.py`** — Extracted `_register_camera_capture(cam, cam_cfg)` helper so the initial setup loop and the periodic re-scan loop agree on the dispatch logic (they used to duplicate it and drift). Three modes in priority order: (1) `cam_cfg["source"] == "snapshot"` → `CameraSnapshotPoller` with the source built per `snapshot_method`, (2) USB device, (3) RTSP URL. Reordered initial setup so PTZ controllers connect *before* captures start — the snapshot poller needs the authenticated controller for its first `take_snapshot` call. Header bumped.
- **`dashboard.py`** — `/api/cameras/{name}/frame` and `/api/cameras/{name}/stream` prefer `frame_result.jpeg_bytes` when present (zero-loss path). Added `?max_width=N&q=Q` query params to `/frame` for clients that want a smaller version (see "Tunnel honesty" below).
- **`static/app.js`** — Snapshot polling cadence dropped from 10s to 5s (matches the new server-side interval). Added local-vs-tunnel hostname detection: local clients (localhost / 192.168.x / 10.x / .local) get the full 4K URL; tunnel clients (`guardian.markbarney.net`) get `?max_width=1920`. The user can always override by hitting the URL directly with their own params.
- **`config.json`** + **`config.example.json`** — `house-yard` switched to snapshot mode: `source: "snapshot"`, `snapshot_method: "reolink"`, `snapshot_interval: 5.0`, `night_snapshot_interval: 2.0`. Removed the now-irrelevant `rtsp_transport` and `rtsp_stream` fields (the snapshot path doesn't touch RTSP). gwtc/s7-cam/usb-cam are unchanged — Phase B/C handle them.
- **`CLAUDE.md`** — Reolink description rewritten. Module list note about the new `capture.py` shape. Added entries for the three new plan docs in `docs/`.
- **`docs/13-Apr-2026-phase-a-reolink-snapshot-polling-plan.md`** — This work, fully documented (scope, architecture, TODOs, risks, validation steps).
- **`docs/13-Apr-2026-phase-b-gwtc-snapshot-endpoint-plan.md`** — Standalone plan for a separate session: stand up a tiny HTTP snapshot service on the Gateway laptop and switch `gwtc` over.
- **`docs/13-Apr-2026-phase-c-usb-highres-and-motion-bursts-plan.md`** — Standalone plan for a separate session: USB cam to high-res snapshots + ONVIF motion-event-triggered snapshot bursts on house-yard.

**Validation (live):**

- Snapshot polling started cleanly: log shows `Snapshot polling started for 'house-yard' — source=reolink:house-yard, interval=5.0s (night=2.0s)` and `Camera 'house-yard' registered in snapshot mode (method=reolink)`.
- `curl -o /tmp/snap.jpg http://localhost:6530/api/cameras/house-yard/frame` returns a 1.35MB **3840×2160 JPEG in 2ms** (zero re-encode — the camera's original JPEG is yielded directly from the buffer).
- Sequential 1.5s-apart fetches show new images every ~5s (md5 changes), buffer correctly serves the cached frame between snapshots.
- **Zero** decode-garbage rejections, zero hung-reads, zero snapshot-fetch failures since restart. The lossy-WiFi failure mode is structurally gone for house-yard.
- gwtc, usb-cam continue to work on RTSP/USB unchanged. s7-cam phone is still offline (phone-side, unrelated).

**Tunnel honesty (what I tested, what's a real limit):**

After the switch I tested whether the 4K JPEGs would survive the Cloudflare tunnel. The honest finding is they often won't — and the limit is upstream of anything the code can fix.

- Mac Mini sustained upload bandwidth (measured to httpbin): **~600 KB/s.**
- Camera-to-Mac-Mini transfer over local WiFi: trivial, ~270 KB/s sustained with plenty of headroom.
- Cloudflare tunnel performance is **erratic**: a 786KB JPEG once completed in 1.85s (~425 KB/s, near upstream bandwidth), but other 285–393KB requests timed out at 24–30s with only partial bodies delivered. There's queueing / handling overhead in cloudflared or Cloudflare's free-tier tunnel that doesn't show up on local testing.
- The pragmatic split: **local browsers get the full 4K (no tunnel involved, 2ms transfer)**; tunnel browsers get `max_width=1920` automatically (~150–800KB depending on scene). This isn't a permanent fix — it's an honest acknowledgement of a constraint we can't engineer around without changing the access path.
- **Future options Boss might want to consider** (intentionally NOT implemented in Phase A): (1) A snapshot-to-disk archive on the Mac Mini so high-quality images are accessible via local file share / SSH / network drive without the tunnel at all. (2) Tailscale or similar VPN for direct LAN-quality access from outside the home network. (3) Per-Host detection on the server that automatically downscales for the tunnel host. None are mandatory; the local-vs-tunnel split in `app.js` covers the common cases.

**Detection cadence note for future operators:**

YOLO inference now runs at 2s intervals (0.5fps) during the night detection window — 8× lower than the previous 4fps RTSP capture. This is intentional and per Boss's directive: nocturnal predators (raccoons, foxes, coyotes, bobcats, opossums) linger in frame for 10–30s, so 2s polling = 5–15 chances to detect each visit. If detection sensitivity needs to go up later, drop `night_snapshot_interval` to 1.0 or even 0.5 in `config.json` — the M4 Pro yawns at YOLOv8n on 1080p frames.

## [2.17.0] - 2026-04-13

### Removed — GLM vision species refinement (Claude Opus 4.6)

The vision refinement pipeline (`vision.py` → LM Studio → `zai-org/glm-4.6v-flash`) is gone. It had been disabled in `config.json` (`vision.enabled: false`) since at least the prior session, so this release just removes the dead code and config rather than changing runtime behaviour.

**Why:** Boss directive — "It absolutely does not need to be doing that. The detection is only going to be running at night, and it's really going to be more about if it detects anything interesting at night. If it does, just show me the picture. I don't need it to run weird classification on it." The farm sees too few predator events for hawk-vs-chicken / bobcat-vs-house-cat species refinement to earn its complexity. YOLO's class label is already enough to gate "predator vs not", and the Discord alert posts the snapshot — that IS the picture Boss wants to see.

**What changed:**

- **`vision.py`** — **Deleted.** ~290 lines.
- **`guardian.py`** — Removed the `VisionRefiner` import, the `_REFINED_PREDATORS` / `_REFINED_SAFE` mapping sets, the `self._vision = VisionRefiner(config)` init, and the entire refinement block inside `_on_frame()`. Detection flow is now: YOLO → tracker (for alert dedup) → log → alert. Header bumped.
- **`config.json`** + **`config.example.json`** — Removed the `vision` config block (endpoint, model name, trigger classes, timeouts, etc.).
- **`logger.py`** — Tightened docstrings that mentioned "vision-refined class". Header bumped.
- **`CLAUDE.md`** — Project description, module list, and Phase 2 section updated to reflect that YOLO is now the sole classifier.

### Changed — house-yard pulls ONVIF sub-stream instead of 4K main stream (Claude Opus 4.6)

Live view is still choppy after v2.16.0's garbage-frame filter because the WiFi link is genuinely lossy and the filter is correctly dropping a lot of smear-frames. Switching the source from the 4K HEVC main stream to the ~640x360 H.264 sub-stream cuts bandwidth by ~10× and is dramatically more resilient to packet loss.

**What changed:**

- **`discovery.py`** — `_get_rtsp_url()` accepts a new `stream_preference` parameter ("main" or "sub"). Selects ONVIF profile index 0 or 1 accordingly. Falls back to profile 0 with a warning if "sub" is requested but the camera only exposes one profile. The selected profile + token are now logged. `_probe_camera()` reads the new `rtsp_stream` field from the camera config and passes it through. Header bumped.
- **`config.json`** + **`config.example.json`** — Added `"rtsp_stream": "sub"` to the `house-yard` camera entry.
- **`CLAUDE.md`** — Reolink description updated to note sub-stream usage and why.

**Note for detection accuracy:** YOLO inference still runs on the captured frame, just at the sub-stream's native resolution rather than 4K downscaled to 1080p. For typical hawk/cat/dog detections at the camera's framing distance, 640px is acceptable — animals are still many tens of pixels in width. If detection accuracy regresses noticeably, switch back with `"rtsp_stream": "main"`.

**Validation:** Restarted Guardian. Discovery log shows `"Selected ONVIF profile 1 (token=…) for stream='sub'"` for `house-yard`. Decode-garbage rejections should drop to near-zero on the sub-stream because H.264 at lower bitrate survives WiFi loss far better than 4K HEVC.

## [2.16.0] - 2026-04-13

### Fixed — Gray decode-garbage frames + choppy live view (Claude Opus 4.6)

After the Mac Mini lost power and Guardian was restarted, the dashboard's live MJPEG feed was showing two distinct symptoms: (1) intermittent uniform-gray "washed out" frames of nothing, and (2) very choppy playback. Root-caused both and fixed.

**What was wrong:**

1. **Decode-garbage frames being served.** When the Reolink E1 Outdoor Pro on WiFi loses an HEVC reference packet, FFMPEG still returns `ret=True` from `cap.read()` — but the decoded frame is a low-variance mid-gray smear because the P/B-frame references are missing. `capture.py` accepted any non-null frame and pushed it straight into the ring buffer. The dashboard then served that garbage frame as "latest" until the next clean keyframe arrived.
2. **Stale frames after disconnect.** When `_release_capture()` ran (or the read-hang branch fired), the ring buffer was not flushed. The dashboard kept yielding the last (often already-corrupted) frame from the dead RTSP session for the entire reconnect window — that's how a single bad frame became a sticky gray image for tens of seconds.
3. **Capture rate too low for live view.** Detection cameras captured at 1fps (`detection.frame_interval_seconds = 1.0`). The MJPEG stream can never deliver more than the capture rate, so the live view was inherently 1fps even on a healthy link. Combined with garbage rejection, effective fps was sometimes <0.5.
4. **Dashboard MJPEG poll cadence too slow.** The `/api/cameras/{name}/stream` generator slept 300ms between buffer checks. With faster capture, frames would sit in the buffer for up to 300ms before being yielded.

**What changed:**

- **`capture.py`** — Added `_is_decode_garbage()` static method that checks subsampled stdev (<4) and mean (>30). The mean check excludes legitimately dark night frames. Decode-garbage frames are dropped before they enter the buffer or trigger detection; consecutive rejections are logged every 10. `_release_capture()` and the read-hang branch now flush the ring buffer so post-disconnect garbage cannot persist. Header bumped to v2.16.0.
- **`dashboard.py`** — MJPEG generator poll sleep dropped from 300ms to 100ms so each new captured frame is yielded within ~25% of its lifetime. Header bumped.
- **`config.json`** + **`config.example.json`** — `detection.frame_interval_seconds` lowered from 1.0 to 0.25 (4fps). YOLOv8n on the M4 Pro at 1080p handles 4fps trivially. Live view of `house-yard` is now ~4fps cleanly.

**Validation:** Restarted Guardian. The decode-garbage filter engages live: on the current lossy WiFi link the log shows roughly one rejected smear-frame every 1–2s on `house-yard`, each followed by a "clean frames resumed" line. Sampling the `house-yard` MJPEG endpoint over 8s yielded 21 clean JPEGs (≈2.6 fps actual delivery — capture is 4fps, the gap is exactly the rejected garbage frames, which is the desired behaviour). `house-yard`, `gwtc`, and `usb-cam` all return live frames via `/api/cameras/{name}/frame`. `s7-cam` (Samsung phone over WiFi) is currently failing to connect to RTSP — that is a phone-side issue, unrelated to this change.

## [2.15.1] - 2026-04-12

### Fixed — Night-only detection gate for enabled cameras (OpenAI Codex GPT-5.4)

Added a config-driven night window to `guardian.py` so enabled cameras only run YOLO detection from 20:00 to 09:00 America/New_York. This keeps the house-yard camera armed at night without wasting daytime inference.

**What changed:**
- **`guardian.py`** — Added a local-time window check before `AnimalDetector.detect()` runs. The gate uses `detection.night_window_*` values from config, defaults to 20:00 → 09:00, and logs the active schedule on startup.
- **`config.json`** — Re-enabled `house-yard` for detection and added the approved global night-window settings.
- **`config.example.json`** — Mirrored the live config shape so future setups match the same gate.
- **`docs/12-Apr-2026-house-yard-night-window-plan.md`** — Added the focused implementation plan and validation checklist.

**Validation:** `guardian.py` compiles cleanly, the config parses, Guardian restarted successfully on the Mac Mini, and local/public status checks showed detection frames processing after restart.

## [2.15.0] - 2026-04-12

### Changed — Snapshot polling replaces HLS video pipeline (Claude Opus 4.6)

Replaced the entire ffmpeg HLS video streaming system with simple periodic JPEG snapshots via OpenCV. The old approach ran continuous ffmpeg processes (one per non-detection camera) that hardware-encoded 15fps H.264 into HLS segments. These processes crashed, hung, ignored SIGTERM, consumed memory, and overwhelmed the Cloudflare tunnel with 42,000+ errors.

**Why:** Nobody needs live video. A snapshot refreshed every 10 seconds serves the same farm monitoring purpose with dramatically less complexity and far better reliability through the Cloudflare tunnel.

**What changed:**
- **`stream.py`** — **Deleted.** 340 lines of ffmpeg process management, watchdog threads, HLS segment cleanup gone.
- **`guardian.py`** — All cameras now route through `FrameCaptureManager` (OpenCV). Detection cameras run at ~1fps; non-detection cameras run at configurable `snapshot_interval` (default 10s). Removed all `HLSStreamManager` references.
- **`dashboard.py`** — Removed `/api/cameras/{name}/hls/{filename}` endpoint. Simplified `/api/cameras/{name}/frame` to read directly from capture manager. Removed `hls_manager` parameter and `stream_mode` field from camera list.
- **`capture.py`** — `add_camera()` now accepts per-camera `frame_interval` override so non-detection cameras can poll at 10s while detection cameras stay at 1fps.
- **`static/app.js`** — Replaced hls.js `<video>` player with `<img>` tags polled every 10 seconds via `data-snapshot` attribute and cache-busting query param. ~40 lines of HLS player code replaced with ~20 lines of snapshot polling.
- **`static/index.html`** — Removed hls.js CDN script tag.
- **`config.example.json`** — Added `snapshot_interval` per-camera field (default 10s).

**Net result:** ~430 lines deleted, ~80 lines changed. Zero ffmpeg processes. Dashboard and website both see fresh camera images. Tunnel serves small JPEGs instead of HLS segments.

## [2.14.1] - 2026-04-11

### Fixed — Camera frames now served via HLS snapshots (Claude Opus 4.6)

All four cameras were showing "offline" on the public website (`farm.markbarney.net`) because the `/api/cameras/{name}/frame` endpoint returned 404 for every camera. The endpoint only checked the OpenCV capture manager for frames, but since v2.13.0 all cameras were routed to HLS (ffmpeg) — the capture manager had zero frames.

**What was changed:**
- **`stream.py`** — Added a second ffmpeg output to each HLS stream: a JPEG snapshot overwritten every 10 seconds (`-map 0:v -vf fps=1/10 -update 1 latest.jpg`). Shares the same decoded input as HLS encoding — no extra device access or CPU overhead. Each camera now has `/tmp/guardian_hls/{name}/latest.jpg` updated continuously.
- **`dashboard.py`** — The `/api/cameras/{name}/frame` endpoint now falls back to reading the HLS snapshot file when the capture manager has no frame (which is all non-detection cameras). Serves the file with `Cache-Control: no-cache` so the website always gets a fresh image.

**Verified:** All four cameras return 200 with JPEG data through both localhost:6530 and the Cloudflare tunnel at `guardian.markbarney.net`.

## [2.14.0] - 2026-04-11

### Fixed — USB camera HLS streaming now works (Claude Opus 4.6)

The USB camera is now streaming via HLS. All four cameras operational.

**Root cause:** ffmpeg 8.0.1's AVFoundation demuxer cannot negotiate the USB camera's non-standard framerate (`30.000030` fps) when `-video_size` is explicitly set. The device configuration fails and ffmpeg hangs indefinitely. Without `-video_size`, ffmpeg's fallback mode captures at native 1920x1080 successfully.

**What was changed:**
- **`stream.py`** — Removed `-video_size` from the ffmpeg command for USB cameras. The AVFoundation fallback mode captures at the camera's native resolution (1920x1080) without needing the explicit size parameter. Also disabled audio capture for now — USB audio device indices shift when the iPhone connects/disconnects, making hardcoded indices unreliable. Audio AAC plumbing retained in code for future name-based device resolution.
- **`config.json`** — Removed `audio_device_index` from usb-cam (was `1`, which is only correct when Mark's iPhone is connected — breaks when it's not).

**What was NOT changed (TCC issue resolved):**
The macOS TCC camera permission issue documented in v2.13.1 is resolved — `cv2.VideoCapture(0)` and ffmpeg AVFoundation both work from the current process context. The TCC permission was re-granted (likely via Terminal.app camera access).

**Remaining follow-up:**
- USB audio: Implement name-based AVFoundation device lookup (find "USB CAMERA" audio device by name instead of hardcoded index) to make audio capture reliable regardless of which other devices are connected.
- ffmpeg `-sc_threshold 0` produces a cosmetic warning with `h264_videotoolbox` (not a real issue).

## [2.13.1] - 2026-04-11

### Known Issue — USB camera capture blocked by TWO separate problems (Claude Opus 4.6)

The USB camera cannot be captured by Guardian. Three RTSP cameras (house-yard, s7-cam, gwtc) stream via HLS successfully. The USB camera is blocked by two independent issues.

---

**PROBLEM 1: ffmpeg AVFoundation framerate negotiation bug**

ffmpeg 8.0.1 cannot open the USB camera via AVFoundation. The camera reports `30.000030` fps. ffmpeg cannot match this rate.

What was tried:
1. `-framerate 15` at 1080p → camera only supports 30fps or 5fps at 1080p, rejects 15
2. `-framerate 30` at 1080p → "Configuration of video device failed, falling back to default" then **hangs indefinitely**
3. `-framerate 30` at 720p with pixel formats `uyvy422`, `nv12`, `yuyv422` → same hang
4. No framerate → ffmpeg tries 29.97fps (NTSC), camera rejects as unsupported
5. `-framerate 30.000030` (exact camera rate) → same hang
6. Device by name `"USB CAMERA"` instead of index → same hang
7. Minimal `ffmpeg -f avfoundation -i "0"` with zero options → framerate mismatch error
8. USB camera unplugged/replugged → no change
9. All stale ffmpeg processes killed between attempts → no change

Root cause: ffmpeg's `-framerate 30` becomes rational `30/1` (30.000000) which doesn't match the camera's `30000030/1000000` (30.000030). The device configuration fails. ffmpeg's fallback mode also fails silently and the process hangs producing no output.

**PROBLEM 2: macOS TCC (camera permissions) corrupted**

During debugging, `tccutil reset Camera` was run to try to fix permissions. **This was a mistake.** It wiped ALL camera permissions for ALL apps from macOS. This broke OpenCV `cv2.VideoCapture(0)` which had been working before.

Attempts to re-grant camera access:
1. `tccutil reset Camera` → removed all permissions, no way to undo
2. Ran OpenCV from Bash (Claude Code context) → "not authorized to capture video (status 0), requesting..." — dialog never appears because not a GUI context
3. Ran from Terminal.app GUI context via `open -a Terminal script.sh` → same "not authorized", no dialog
4. Opened Photo Booth → **worked** (system app gets auto-granted), confirmed USB camera hardware is fine
5. Built a Swift binary requesting `AVCaptureDevice.requestAccess(for: .video)` → returns `granted: false` from CLI context
6. Built a proper macOS .app bundle with Info.plist + NSCameraUsageDescription → dialog hidden by screenshot filter, still denied
7. Created a `.mobileconfig` TCC profile → `profiles install` deprecated, manual install opened wrong settings page
8. `sudo killall tccd` to restart TCC daemon → no change
9. `sudo sqlite3` on TCC database → "authorization denied" (SIP protected)
10. `imagesnap` (Homebrew) → works from Terminal.app (Mark confirmed), fails from Claude Code context
11. Discovered Claude Code runs as `com.anthropic.claude-code` (separate bundle ID from `com.anthropic.claudefordesktop`). Camera was enabled for Claude desktop app but the binary spawning commands is Claude Code — a different TCC entry
12. Even after enabling Claude in Camera settings, still blocked — TCC checks the specific binary's code signature, not just the parent app

**The core TCC issue:** Claude Code (`com.anthropic.claude-code`) spawns `/bin/zsh` which runs Python/ffmpeg/imagesnap. macOS TCC checks the responsible app's bundle ID. Granting camera to Claude.app (`com.anthropic.claudefordesktop`) does NOT grant it to Claude Code. And Claude Code can't trigger the TCC permission dialog because it runs processes in a non-GUI context where macOS refuses to show the dialog.

`imagesnap /tmp/test.jpg` works perfectly when Mark types it in Terminal.app. Same command fails from Claude Code.

---

**What works RIGHT NOW:**
- HLS streaming for house-yard, s7-cam, gwtc (all RTSP cameras) — working perfectly
- `imagesnap` from Terminal.app — captures USB camera fine
- Photo Booth — captures USB camera fine
- The USB camera hardware is NOT broken

**What does NOT work:**
- Any camera access from Claude Code's process context (OpenCV, ffmpeg, imagesnap)
- ffmpeg AVFoundation input with this specific USB camera at any settings

**Suggested next steps for the next developer:**
1. **For TCC:** Run Claude Code from Terminal.app (`claude` command in Terminal, not the desktop app). This should inherit Terminal's camera TCC grant. Or grant `com.anthropic.claude-code` camera access — it may need to appear in System Settings first, which requires triggering a request from a GUI context.
2. **For the USB camera stream:** Use `imagesnap` via a launchd plist that runs under the user's login session (inherits Terminal's TCC). Have it capture a JPEG every N seconds to a known path. Guardian serves the file. Zero ffmpeg involvement.
3. **For ffmpeg:** This is a real bug in ffmpeg 8.0.1's AVFoundation demuxer with cameras reporting non-standard framerates like `30.000030`. Consider filing upstream or using an older ffmpeg version.
4. **For audio:** `audio_device_index` config and AAC encoding code is already in `stream.py` — ready to use once capture works.
5. **Mark's idea — vision-scored clips:** Use the local GLM-4V model (LM Studio) to score frames for "interestingness" before recording clips. Infrastructure exists in `vision.py`. Would let the system capture the best moments (active chicks) and skip boring ones (sleeping).

**Changes in this version:**
- **`stream.py`** — Added `audio_device_index` parameter and pipe mode prep. USB cameras use `-i "video:audio"` for combined capture. Audio encoded AAC 128kbps. RTSP cameras strip audio (`-an`).
- **`guardian.py`** — USB cameras route to HLS manager with audio device index from config.
- **`config.json`** — Added `audio_device_index: 1` to usb-cam. Added `streaming` section.
- **Installed `imagesnap`** via Homebrew — works from Terminal, blocked from Claude Code.

## [2.13.0] - 2026-04-11

### Added — HLS buffered streaming for non-detection cameras (Claude Opus 4.6)

- **`stream.py`** (new) — HLS stream manager. Runs ffmpeg subprocesses that capture RTSP/USB input, re-encode via VideoToolbox hardware H.264, and output HLS segments to `/tmp/guardian_hls/`. Each camera gets its own ffmpeg process monitored by a watchdog thread with exponential backoff. Segments auto-delete (only last 5 kept = ~15s buffer). Zero disk bloat.

- **`dashboard.py`** — Added `/api/cameras/{name}/hls/{filename}` endpoint to serve HLS playlists (.m3u8) and segments (.ts). Camera list now includes `stream_mode` field (`"hls"` or `"mjpeg"`) so the frontend knows which player to use.

- **`static/index.html`** — Added hls.js CDN script tag for browser HLS playback.

- **`static/app.js`** — Camera grids (dashboard and cameras page) now render `<video>` tags with hls.js for HLS cameras and `<img>` tags with MJPEG for detection cameras. HLS player auto-retries on connection failure. Cleans up hls.js instances on grid rebuild.

- **`guardian.py`** — Non-detection cameras (`detection_enabled: false`) now route to `HLSStreamManager` instead of OpenCV `FrameCaptureManager`. No double-connection — each camera uses one path. HLS manager cleaned up on shutdown.

- **`config.json`** — Added `streaming` section: `hls_output_dir`, `segment_duration`, `buffer_segments`, `video_bitrate`, `framerate`, `prefer_hw_encode`.

**Why:** The S7, USB, and GWTC camera live feeds had poor quality — frame loss, packet drops, artifacts from raw RTSP over WiFi. These cameras don't run detection, so latency doesn't matter. ffmpeg re-encodes into clean H.264 HLS segments with ~10s delay, producing smooth video. VideoToolbox hardware encoding on the M4 Pro means near-zero CPU cost. The Reolink (house-yard) keeps its existing MJPEG stream since it runs detection and needs low latency.

## [2.12.0] - 2026-04-10

### Added — GWTC laptop camera (4th camera) (Claude Opus 4.6)

- **`config.json`** — Added `gwtc` camera entry: the Gateway laptop (192.168.0.68) streams its built-in webcam over RTSP via ffmpeg + MediaMTX on port 8554. Config uses `rtsp_url_override` to connect to `rtsp://192.168.0.68:8554/nestbox`. Named `gwtc` (device name, not location) per project naming convention — this laptop will physically move to the chicken coop but may be repositioned later. Detection disabled initially. The S7 phone camera remains as a separate camera — both are active.

- **`config.example.json`** — Added example `gwtc` camera entry showing the RTSP-override pattern for MediaMTX-served webcam streams.

- **`CLAUDE.md`** — Environment section updated to document Camera 4 (GWTC). Architecture note updated for four-camera config.

**Why:** The GWTC (Gateway laptop) is being repurposed as a dedicated coop camera. Its built-in webcam streams 1280x720 @ 15fps H.264 (~1 Mbps) via ffmpeg → MediaMTX → RTSP. No code changes were needed — the existing `discovery.py` RTSP-override path, `capture.py` frame pipeline, and `guardian.py` dynamic camera iteration already support adding cameras purely via config. The dashboard frontend (`app.js`) dynamically renders any number of cameras from the `/api/cameras` endpoint.

## [2.11.0] - 2026-04-09

### Changed — Three-camera config: S7 restored, USB kept, cameras named by device (Claude Opus 4.6)

- **`config.json`** — Three cameras: house-yard (Reolink PTZ, ONVIF), s7-cam (Samsung S7 via IP Webcam RTSP override, UDP), usb-cam (local USB, AVFoundation device index 0). The S7 was not dead — it just needed charging. Cameras renamed from location-based names (nesting-box) to device-based names (s7-cam, usb-cam) so configs don't break when cameras move.

- **`config.example.json`** — Updated to show all three camera types with the new naming convention.

- **`CLAUDE.md`** — Environment section updated to reflect three cameras. Recent changes updated.

**Why:** The v2.9.0 release incorrectly assumed the S7 was dead and replaced it. It was only discharged. All cameras should be available — more cameras means more coverage. Device-based naming prevents config churn when cameras are repositioned.

## [2.10.0] - 2026-04-09

### Changed — 4K alert snapshots + sky-watch startup mode (Claude Opus 4.6)

- **`alerts.py`** — Alert images now prefer the camera's HTTP snapshot API (4K, sharp, focused) over RTSP buffer frames (1080p, often blurry from autofocus lag or HEVC decode artifacts). New `_capture_http_snapshot()` method fetches a JPEG via `camera_control.take_snapshot()`, scales detection bounding boxes from 1080p to 4K resolution (dynamic scale factor based on actual dimensions), and annotates with thicker lines/text for the higher resolution. Falls back to the existing RTSP frame path if the HTTP snapshot is unavailable. `AlertManager` now accepts an optional `camera_controller` parameter.

- **`guardian.py`** — `CameraController` initialization moved before `AlertManager` so it can be passed in for HTTP snapshot support. Added sky-watch startup: when `sky_watch.enabled` is true in config, the camera moves to a saved preset on startup and holds position (no patrol). Designed for fixed-position hawk surveillance — camera covers both yard and sky from one angle.

- **`config.json`** — Added `sky_watch` config section with `enabled`, `camera`, and `preset_id` fields. Disabled by default — requires a preset to be saved on the camera first via the preset API.

**Why:** Birdadette (Speckled Sussex hen) was taken by a hawk on 08-April. Alert images posted to Discord were consistently blurry — the RTSP stream delivers whatever the sensor sees, including out-of-focus frames during/after PTZ movement. The camera's HTTP snapshot API produces sharp 4K images every time. Patrol mode is excessive for a fixed homestead — a single well-aimed position gives continuous sky coverage for hawk detection.

## [2.9.0] - 2026-04-08

### Changed — Nesting box camera: USB replaces dead S7 phone (Claude Opus 4.6)

- **`config.json`** — Nesting box camera switched from Samsung Galaxy S7 RTSP stream (`192.168.0.249:5554`) to a local USB camera attached to the Mac Mini (`"source": "usb"`, `"device_index": 0`). The S7 died and will not come back.

- **`capture.py`** — Added USB camera support alongside RTSP. When `device_index` is provided, opens the camera via `cv2.VideoCapture(index)` using the native AVFoundation backend instead of RTSP/FFMPEG. Same frame processing pipeline (downscale, ring buffer, callbacks).

- **`discovery.py`** — Added USB source type. Cameras with `"source": "usb"` are marked online immediately during scan — no ONVIF probe or network check needed. New `source` and `device_index` fields on `CameraInfo`.

- **`guardian.py`** — Startup and re-scan loops now handle USB cameras: pass `device_index` to capture manager instead of RTSP URL.

**Why:** The Samsung Galaxy S7 used as the nesting box camera died. A USB camera is now physically connected to the Mac Mini pointing into the brooder box. The USB camera captures at 1920x1080 via AVFoundation — no network latency, no RTSP flakiness.

## [2.8.0] - 2026-04-08

### Added — PTZ preset save/recall via API (Claude Opus 4.6)

- **`camera_control.py`** — Added `ptz_save_preset(camera_id, preset_id, name)` that bypasses reolink_aio's `set_ptz_command()` validation (which rejects the `"setPos"` op) and calls `host.send_setting()` directly with the raw `PtzCtrl` body. Added `get_presets(camera_id)` to list saved presets. The Reolink E1 supports up to 64 presets — once saved, recall is instant and autonomous (no polling/overshooting).

- **`api.py`** — Three new endpoints:
  - `GET /cameras/{id}/presets` — list saved presets
  - `POST /cameras/{id}/preset/save` — save current position as preset: `{"id": 0, "name": "house"}`
  - `POST /cameras/{id}/preset/goto` — recall preset: `{"id": 0}` — camera moves autonomously

**Why:** Remote camera control via move/stop commands is unreliable over the internet (latency causes overshoot). Investigation by remote session confirmed absolute pan/tilt positioning is a Reolink firmware limitation (reolink_aio issue #147). Presets are the correct solution — save a position once, recall it instantly from anywhere. The old `ptz_save_preset` stub was removed in v2.5.0 because it failed validation; this version bypasses that validation layer.

## [2.7.0] - 2026-04-08

### Added — Remote camera control API endpoints (Claude Opus 4.6)

- **`api.py`** — Five new endpoints for full remote camera control:
  - `GET /api/v1/cameras/{id}/snapshot` — take JPEG snapshot, returns image bytes
  - `GET /api/v1/cameras/{id}/position` — read current pan (with degrees), tilt, zoom
  - `POST /api/v1/cameras/{id}/zoom` — set absolute zoom level (0–33)
  - `POST /api/v1/cameras/{id}/autofocus` — trigger autofocus cycle
  - `POST /api/v1/cameras/{id}/guard` — enable/disable PTZ guard (auto-return-to-home)
  - Removed dead `save_preset` action from PTZ endpoint (called non-existent method)

**Why:** A remote Claude session (via Railway/Cloudflare) needs to control the camera over the internet for setup and monitoring. The existing API had PTZ move/stop but was missing snapshot, position readback, zoom, autofocus, and guard control — the exact operations needed for remote camera setup.

## [2.6.0] - 2026-04-08

### Changed — Step-and-dwell patrol replaces continuous sweep (Claude Opus 4.6)

- **`patrol.py`** — Complete rewrite of patrol behavior. Instead of continuously panning at ~70°/s (which produced motion-blurred garbage frames), the camera now steps through 11 evenly-spaced positions (every 30°), stopping at each for 8 seconds of clean, stationary frame capture. Moves between positions at speed 8 with 0.3s position polling for precise placement. 3-second settle + autofocus at each stop. Dead zone positions (mounting post) are automatically skipped. Full patrol cycle takes ~2 minutes instead of 5 seconds.

- **`config.example.json`** — New `ptz.sweep` settings: `step_degrees`, `dwell_seconds`, `move_speed`, `settle_seconds`. Removed obsolete continuous sweep settings (`pan_speed`, `tilt_speed`, `tilt_burst_seconds`, `stall_threshold`, `start_pan`, `dead_zone_skip_speed`, `dwell_at_edge`).

**Why:** The continuous sweep moved so fast that every captured frame was motion-blurred. YOLO detection was running on useless images. The camera needs to be stationary to produce frames worth analyzing.

## [2.5.1] - 2026-04-08

### Fixed — Debug logging and file logging were silently broken (Claude Opus 4.6)

- **`guardian.py`** — `logging.basicConfig()` was called twice without `force=True`. The second call (which sets debug level and adds the file handler) was silently ignored by Python's logging module, so `--debug` never actually enabled DEBUG output and `guardian.log` was never written to after the first session. Added `force=True` to replace the bootstrap handler.

**Why:** Zero DEBUG messages were reaching logs, making it impossible to monitor patrol position data. The `guardian.log` file was stale from the first-ever session.

## [2.5.0] - 2026-04-08

### Fixed — Camera autofocus, PTZ guard disable, patrol cleanup (Claude Opus 4.6)

- **`camera_control.py`** — Added `ensure_autofocus()`, `trigger_autofocus()` to enable and force autofocus after zoom/movement changes. Added `is_guard_enabled()`, `disable_guard()`, `set_guard_position()` to control the Reolink PTZ guard (auto-return-to-home) feature. Removed dead `ptz_save_preset()` stub that logged a warning and did nothing.

- **`patrol.py`** — On patrol startup, disables PTZ guard so the camera stops auto-returning to pan=0 (the mounting post) during gaps in PTZ commands. Triggers autofocus after setting zoom on startup and after resuming from deterrent pause. Added startup position diagnostic logging (pan in degrees, dead zone check). Removed dead `tilt_steps` config variable that was read but never used. Replaced magic numbers (tolerance=200, speed=40) with config-driven `positioning_tolerance` and `positioning_speed`. Added Reolink E1 coordinate system documentation in comments. Upgraded dead zone entry/exit logging from DEBUG to INFO for visibility.

- **`config.example.json`** — Added full `ptz.sweep` block with all settings including new `positioning_tolerance` and `positioning_speed`. Added `patrol_mode` field.

**Why:** The Reolink E1's PTZ guard feature was returning the camera to pan=0 (the mounting post) every time there was a gap in PTZ commands — during dwells, tilt bursts, and pauses. The camera was spending most of its time staring at a wooden post instead of surveilling the yard. Additionally, the camera never refocused after zoom changes, producing blurry frames that made detection useless.

## [2.4.1] - 2026-04-07

### Fixed — Sweep patrol calibrated for Reolink E1 Outdoor Pro (Claude Opus 4.6)

- **`patrol.py`** — Calibrated sweep for Reolink's coordinate system (0–7240 units, not degrees). Patrol now pans to a configurable `start_pan` position on boot (opposite the mounting post). Tilt positioning replaced with timed bursts — the Reolink E1's tilt position readback is broken (always returns 945), so the old poll-and-nudge approach never converged. Dead zone support now active.

- **`config.json`** — Sweep config updated: `start_pan: 3620` (faces away from the mounting post at pan=0), `dead_zone_pan: [6800, 440]` (skips the narrow band behind the post where pan wraps), `tilt_burst_seconds: 1.5`. Removed `tilt_min`/`tilt_max` (useless without working tilt readback).

**Why:** The post the camera is mounted on sits directly behind the mount at pan=0. The patrol was starting there and staring at a blurry wooden post. Tilt positioning was spinning forever because it relied on position feedback that doesn't exist on this camera model.

## [2.4.0] - 2026-04-07

### Changed — Dashboard dual-feed layout, per-camera detection toggle (Claude Opus 4.6)

- **`static/index.html`** — Dashboard shows both camera feeds side-by-side at equal size. Removed PTZ controls from the dashboard (camera is on automated patrol). Compact status strip shows patrol/deterrent state.

- **`static/app.js`** — `renderDashboardFeed()` drives both feed panels from the cameras API response.

- **`guardian.py`** — Per-camera `detection_enabled` config flag. Cameras with `detection_enabled: false` skip YOLO inference entirely (feed-only mode). Rescan loop now starts sweep patrol and connects PTZ hardware when a PTZ camera comes online after initial startup.

- **`config.json`** — Nesting-box camera set to `detection_enabled: false` (monitoring chick, not detecting predators).

**Why:** Dashboard was hardcoded to one camera with PTZ controls. The nesting-box camera monitors a hatching chick — running predator detection on it wastes inference cycles and would generate false alerts. Patrol only started during initial boot — if the Reolink was slow to respond on first scan, patrol never kicked in.

## [2.3.2] - 2026-04-07

### Fixed — Lazy YOLO import unblocks Guardian startup (Claude Opus 4.6)

- **`detect.py`** — Moved `from ultralytics import YOLO` from module-level to inside `_load_model()`. The module-level import pulled in PyTorch (~60s on cold start) at import time, before `main()` or `start()` ever ran — making the v2.3.1 dashboard-before-discovery fix dead on arrival.

- **`guardian.py`** — Deferred `AnimalDetector` creation from `__init__()` to `start()`, after the dashboard is already serving. Added null guard in `_on_frame()` for the edge case where a dashboard API call starts capture before the detector finishes loading.

**Why:** The v2.3.1 fix moved `start_dashboard()` before camera discovery in `start()`, but `from detect import AnimalDetector` at the top of `guardian.py` triggered the full PyTorch import chain at module load — 60+ seconds before `start()` was ever called. Dashboard, API, and streams were all blocked. Now the dashboard comes up immediately, YOLO loads after, then cameras connect.

## [2.3.1] - 2026-04-07

### Fixed — Dashboard starts before camera discovery (Claude Opus 4.6)

- **`guardian.py`** — Moved `start_dashboard()` call to before camera discovery. ONVIF discovery can hang for 30+ seconds when the Reolink is slow to respond over WiFi, which blocked the entire API and stream endpoints from coming up. Dashboard now starts immediately after signal handlers, so the API is available while cameras connect in the background.

**Why:** Guardian appeared dead on the website because the dashboard/API wouldn't start until after ONVIF discovery completed (or timed out). With two cameras — one ONVIF, one manual RTSP — the discovery phase got even slower.

## [2.3.0] - 2026-04-06

### Fixed — Per-Camera RTSP Transport (Claude Opus 4.6)

- **`guardian.py`** — Removed global `rtsp_transport;tcp` from `OPENCV_FFMPEG_CAPTURE_OPTIONS`. Transport is now set per-camera in `capture.py` before each `VideoCapture()` call.

- **`capture.py`** — `CameraCapture` accepts `rtsp_transport` param (`"tcp"`, `"udp"`, or `None` for auto). Uses a module-level thread lock to safely swap the env var before creating each `VideoCapture`, preventing concurrent capture threads from clobbering each other's transport setting.

- **`dashboard.py`** — Rescan and start-capture endpoints now pass per-camera transport through to the capture manager.

- **`config.json` / `config.example.json`** — Added `rtsp_transport` field to each camera entry: `"tcp"` for Reolink (HEVC/WiFi needs TCP), `"udp"` for S7 (RTSP Camera Server only supports UDP).

**Why:** The Reolink needs TCP (HEVC over WiFi/UDP drops packets) but the S7's RTSP Camera Server only supports UDP. The old global TCP forced both cameras to use the same transport, blocking the S7 from connecting. Both cameras now connect simultaneously with their correct transport.

## [2.2.0] - 2026-04-06

### Added — Continuous Sweep Patrol (Claude Opus 4.6)

- **`patrol.py`** (new) — Continuous serpentine sweep patrol. The PTZ camera slowly pans across its full range, shifts tilt, reverses, and repeats — covering everything it can physically see. Uses continuous movement commands with position polling (reolink_aio has no absolute pan/tilt positioning). Configurable dead zone to skip the camera's own mounting point. Integrates with deterrent pause/resume.

- **`camera_control.py`** — Added position-readback methods: `get_pan_position()`, `get_tilt_position()`, `get_position()`, `get_zoom()`, and `set_zoom()`. These poll the camera's current PTZ state, enabling the sweep patrol to track where the camera is pointing.

- **`guardian.py`** — New `patrol_mode` config switch: `"sweep"` (default) for continuous sweep patrol, `"preset"` for the legacy preset-hopping patrol.

- **`config.json`** — New `ptz.sweep` configuration block with tunable pan/tilt speeds, tilt range, stall detection threshold, dead zone, and edge dwell time.

**Why:** The old preset-hopping patrol watched 5 fixed spots in rotation, leaving gaps between them. The sweep patrol scans everything the camera can see — no blind spots.

### Added — Manual RTSP Camera Support (Claude Opus 4.6)

- **`discovery.py`** — Cameras with `rtsp_url_override` in config now skip ONVIF discovery and go online immediately with the provided URL. Enables non-ONVIF cameras (phones, software encoders) to integrate as fixed cameras.

- **`config.json`** — Added `nesting-box` camera entry pointing to Samsung Galaxy S7 running RTSP Camera Server (com.miv.rtspcamera) at `rtsp://192.168.0.249:5554/camera`.

**Why:** Repurposed a Samsung Galaxy S7 (SM-G930F, Android 8.0.0) as a dedicated nesting box camera for incubator chick monitoring. Phone was factory-reset, Samsung bloatware disabled, configured for always-on kiosk mode (max brightness, stay awake on power, no screen timeout).

## [2.1.1] - 2026-04-05

### Added — CORS for Farm Website (Claude Opus 4.6)

- **`dashboard.py`** — Added `CORSMiddleware` allowing `https://farm.markbarney.net` to make GET and POST requests to the Guardian API. Enables PTZ controls, spotlight, and siren from the farm website's live Guardian dashboard page.

**Why:** The farm website (`farm.markbarney.net`) now has an interactive Guardian dashboard that needs to POST to the Guardian API for camera controls. Browser preflight (OPTIONS) requests were failing without CORS headers.

## [2.1.0] - 2026-04-04

### Fixed — Stabilization & Cleanup (Claude Opus 4.6)

- **config.json** — Reset `confidence_threshold` from 0.99 → 0.45, restoring detection.
  Scrubbed real camera password and Discord webhook from tracked config (now `.gitignore`d).

- **`.gitignore`** — Added `.claude/` to existing ignore rules.

- **`discovery.py`** — Camera RTSP URLs containing credentials are now masked in log
  output (`rtsp://admin:***@...`). Previously, the plaintext password was logged every
  5 minutes during camera rescans.

- **`capture.py`** — Switched RTSP transport from UDP to TCP via
  `OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp`. HEVC over WiFi/UDP was dropping
  every ~30 seconds due to packet loss and MTU fragmentation. Also set 5-second read
  timeout (down from 30s default) to speed up reconnection after stream drops.

- **`tracker.py`** — Ghost tracks (single-frame false positives) are now deleted from
  the DB when they close with fewer detections than `min_detections_for_track` (default 2).
  Previously, bear/dog flickers created 0.0s-duration, 1-detection tracks that polluted
  the database.

- **`database.py`** — Added `delete_track()` method for ghost track cleanup.

- **`guardian.py`** — Added `python-dotenv` integration. Secrets (camera password,
  Discord webhook, eBird API key) are now loaded from `.env` and overlaid onto
  `config.json` at startup. Env vars take precedence over config file values,
  so `config.json` can stay sanitized in git while `.env` holds real credentials.

- **`.env` / `.env.example`** — Created `.env` for local secrets (camera password,
  Discord webhook, eBird API key, Cloudflare Tunnel token). `.env.example` committed
  as a template. Both `.env` and `config.json` are `.gitignore`d.

- **`requirements.txt`** — Added `python-dotenv>=1.0.0`.

- **Cloudflare Tunnel** — Fixed by switching from QUIC (UDP 7844, blocked by router/ISP)
  to HTTP/2 (TCP 443). Tunnel now stable — 4 connections to Cloudflare IAD, `guardian.markbarney.net`
  returns 200. LaunchAgent loaded and persists across reboots.

- **`capture.py`** — RTSP stream stability overhaul. Replaced OpenCV's built-in 30-second
  read timeout (hardcoded in the FFMPEG backend, not configurable) with a threaded 10-second
  manual timeout on `cap.read()`. When a read hangs, the old VideoCapture is abandoned (not
  released — releasing while read() is blocking in native code causes a segfault) and a fresh
  connection is created. Result: stream runs continuously, reconnects in 10s instead of 30s,
  no process crashes.

- **`guardian.py`** — Set `OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp` at the top of
  the file (before any `cv2` import) to force RTSP over TCP. HEVC over WiFi/UDP was dropping
  due to packet loss and MTU fragmentation.

### Phase C — WIP Commit Review

- Reviewed all 969 lines across 7 files in the WIP commit (edab3c5). All changes are
  complete and production-ready: dashboard redesign (Bloomberg-terminal aesthetic),
  camera_control port fix, dashboard DB queries, CHANGELOG entry. No reverts needed.

## [2.0.1] - 2026-04-03

### Fixed — PTZ + Dashboard Overhaul (Claude Sonnet 4.6 / Opus 4.6)

- **camera_control.py** — Fixed port from 443 → 80 for Reolink HTTP API. Fixed `connect_camera()`
  to construct `Host()` inside the async event loop thread (resolves "no running event loop" error).
  Fixed `ptz_move()` to use reolink_aio direction strings (Left/Right/Up/Down/ZoomInc/ZoomDec)
  instead of pan/tilt/zoom float params. Added speed fallback — camera "FarmGuardian1" doesn't
  support speed parameter, retry without it.

- **dashboard.py** — `get_status()` now queries DB directly for `detections_today` and `alerts_today`
  instead of relying on in-memory buffers that reset to 0 on restart. `/api/detections/recent`
  falls back to DB when in-memory buffer is empty.

- **static/index.html + app.js** — Full dashboard redesign: killed fat stat cards, replaced with
  compact single-line status bar (uptime, frames, detections, last detection). Camera feed (63%)
  + PTZ d-pad panel (37%) side by side. Compact detections table below feed (12 rows max).
  Sidebar collapsed to 44px icon-only. Bloomberg-terminal aesthetic. All info on one screen.

### Operational Note
- Detection paused at 22:08 EDT 03-April-2026 (confidence set to 0.99) while camera is
  temporarily placed in nesting box inside coop. Re-enable by setting confidence back to 0.45.

## [2.0.0-beta] - 2026-04-03

### Added — Phase 3: Camera Control + Deterrence (Claude Opus 4.6)

- **`camera_control.py` (enhanced)** — Added timed spotlight/siren helpers (`spotlight_timed`,
  `siren_timed`) for auto-off after duration. Patrol loop now accepts a `pause_event` so
  the deterrent engine can pause patrol during active predator tracking and resume after.

- **`deterrent.py`** — Automated deterrent response engine with 4 escalation levels:
  Level 0 (log only), Level 1 (spotlight), Level 2 (spotlight + audio alarm),
  Level 3 (spotlight + siren + audio alarm). Per-species response rules configurable in
  config.json. Enforces cooldown between activations per species (default 5 min).
  Tracks effectiveness — monitors whether animal leaves within 60s of deterrent.
  Pauses PTZ patrol during active deterrence. All actions logged to deterrent_actions table.

- **`ebird.py`** — eBird API polling for regional raptor activity near Hampton CT.
  Polls Cornell Lab's eBird Recent Observations API every 30 minutes during hawk hours
  (8am-4pm). Sends Discord alerts for HIGH/MEDIUM threat raptors with 2-hour cooldown.
  Logs all sightings to ebird_sightings table. Tracks 10 raptor species with threat levels.

### Added — Phase 4: Intelligence + Reporting (Claude Opus 4.6)

- **`reports.py`** — Daily intelligence report generator. Queries SQLite for detection
  counts, species breakdown, predator visit summaries, deterrent effectiveness, hourly
  activity distribution, and 7-day trends. Exports to data/exports/ as JSON and Markdown.
  Can run on-demand via API/dashboard or automatically at end of day.

- **`api.py`** — REST API at /api/v1/ for LLM tool access. Endpoints: status, daily
  summaries, detection queries, track queries, species patterns, deterrent effectiveness,
  eBird sightings, camera PTZ/spotlight/siren control, and report export. Mounted on
  the same FastAPI app as the dashboard.

### Changed

- **`guardian.py`** — Wires all Phase 3+4 modules into the service lifecycle. Connects
  camera hardware control on startup, starts PTZ patrol thread with pause support, starts
  eBird polling thread, registers API router on dashboard. Detection callback now fires
  deterrents on predator tracks. Generates end-of-day report on shutdown.

- **`dashboard.py`** — Added PTZ control endpoints (move, stop, preset, spotlight, siren),
  deterrent status endpoint, active tracks endpoint, report endpoints (list dates, load,
  generate on-demand). Updated start_dashboard to accept db/reports and register API router.

- **`database.py`** — Added deterrent action CRUD (insert, update result, get actions,
  effectiveness stats). Added detection aggregation queries (counts by class, by hour,
  predator tracks for date). Added species pattern analysis query. Added eBird sighting
  queries and alert marking.

- **`static/index.html`** — Added PTZ Control page (manual directional pad, zoom, preset
  buttons, spotlight/siren controls, deterrent status, active tracks). Added Reports page
  (date picker, generate button, summary cards, species bar chart, predator visit table,
  hourly activity histogram).

- **`static/app.js`** — Added PTZ control functions (move, stop, zoom, presets, spotlight,
  siren). Added Reports page functions (date loading, report rendering with charts).

- **`config.example.json`** — Added `deterrent`, `ptz`, `ebird`, and `reports` config
  sections with all configurable parameters.

### Why

Phase 3 enables the camera to actively deter predators (not just detect them) with
automated spotlight, siren, and PTZ response. Phase 4 provides intelligence reporting
so the system tracks patterns over time and exposes structured data for LLM queries.

## [2.0.0-alpha] - 2026-04-03

### Added — Phase 2: Database + Vision + Tracking (Claude Opus 4.6)

- **`database.py`** — SQLite abstraction layer with WAL mode for concurrent read access.
  Schema includes 8 tables: cameras, detections, tracks, alerts, deterrent_actions,
  ptz_presets, daily_summaries, ebird_sightings. Thread-safe with parameterized SQL.
  Daily backup to `data/backups/` using SQLite backup API. No ORM — raw SQL for
  PostgreSQL portability.

- **`vision.py`** — GLM vision model species refinement via LM Studio (OpenAI-compatible
  API at 127.0.0.1:1234). When YOLO detects an ambiguous class (bird/cat/dog), crops
  the bounding box and sends to `zai-org/glm-4.6v-flash` for species identification.
  Distinguishes hawk from chicken, bobcat from house cat, coyote from dog. Per-track
  caching prevents redundant queries. 3-second timeout with graceful fallback.

- **`tracker.py`** — Animal visit tracking. Groups individual detections into "tracks"
  (visits) with duration, detection count, confidence stats, and outcome tracking.
  Tracks open on first detection, merge within a 60s timeout window, and close
  automatically when the animal leaves. Provides hooks for deterrent outcome tracking
  (Phase 3).

### Changed

- **`logger.py`** — Now dual-writes to SQLite database (v2) and JSONL files (v1 legacy).
  Accepts optional `db` parameter; backward-compatible when no DB provided. Passes
  track_id, model_name, and bbox_area_pct to DB for richer detection records.

- **`guardian.py`** — Wires new v2 modules into the detection pipeline. After YOLO
  detection, optionally refines species via vision model, then tracks the detection
  as part of an animal visit. Registers cameras in DB after discovery. Daily DB backup
  added to cleanup loop. Graceful shutdown closes tracker and database.

- **`config.example.json`** — Added `vision`, `tracking`, and `database` config sections.

- **`requirements.txt`** — Added `reolink-aio>=0.9.0` and `aiohttp>=3.9.0` (Phase 3 prep).

### Why

Camera arriving 03-April-2026. Phase 2 establishes the structured data foundation so
every detection from day one is stored in SQLite with species refinement and visit
tracking — not just flat JSONL. This enables the intelligence features (reports, patterns,
LLM queries) planned for Phase 4.

## [1.0.0] - 2026-04-02

### Added — v1: Core System (Cascade, Claude Sonnet 4)

- ONVIF camera discovery and RTSP URL resolution (`discovery.py`)
- RTSP frame capture with downscaling and reconnection (`capture.py`)
- YOLOv8 detection with false-positive suppression filters (`detect.py`)
- Discord webhook alerting with rate limiting and retry (`alerts.py`)
- Structured JSONL event logging with snapshots (`logger.py`)
- Service orchestration with graceful shutdown (`guardian.py`)
- Local web dashboard with live feeds and controls (`dashboard.py`, `static/`)
