# 30-Jul-2026 — Stop archiving a dead camera's last good frame — plan

**Status:** ⏸ AWAITING APPROVAL — no code changed yet.
**Authors:** Claude Fable 5 (investigation + first draft), Claude Opus 5 (reconciled draft).
**Background:** [`docs/30-Jul-2026-reolink-s7-offline-incident.md`](30-Jul-2026-reolink-s7-offline-incident.md)
— ⚠️ **currently untracked**; commit it or this cross-reference is a dead link.

> **Reconciliation note.** Two sessions independently drafted a plan at this exact path — one in the
> main checkout, one in the `claude/eager-bose-33a633` worktree. This file is the merge of both.
> **Before merging the branch, delete the untracked copy in the main checkout** or the checkout will
> conflict on an untracked path. A companion plan for the discovery bugs already exists at
> `docs/30-Jul-2026-discovery-identity-binding-plan.md` (also untracked).

---

## The problem, with live evidence

When a camera dies, Guardian keeps serving its last good frame forever and the pipeline keeps
archiving it as a fresh capture. It is happening **right now**: `duo2` is physically off the network
and unpowered, yet still accruing archive rows at 6/minute.

Today's `duo2` frame history — **the camera froze at 09:04:26 UTC (05:04 local**; its burned-in OSD
reads 05:04:21):

| Frame | Dimensions | Rows | Span (UTC) |
|---|---|---|---|
| unique every cycle | 4608x1728 | 1 each | up to 09:04:16 — camera genuinely live |
| `a3a5dd2081` | 4608x1728 | **1,867** | 09:04:26 → 14:18:24 |
| `655f61a9c4` | 2304x864 | **331+** | 14:18:31 → still growing |

Plus 32 duplicate `house-yard` rows (`99d6f60ff1`) during its outage. That is **~2,200 junk rows and
~7 GB of duplicated JPEG** from a single day — and worse, it makes a dead camera look healthy.
Nobody noticed `s7-cam` had been down for nearly a day.

⚠️ **Two corrections to earlier accounts of this incident, both verified before writing this plan:**

1. An earlier claim that duo2 "froze at 10:18" was **wrong** — it came from querying for the earliest
   row matching the *latest* sha, which skipped the larger, earlier frozen block. Group by hash
   across the whole window instead. The freeze is 09:04:26 UTC.
2. The 14:18 resolution change was **not** a main→sub RTSP stream fallback. The pipeline process
   started at **10:18:25 local = 14:18:25 UTC** (`ps -o lstart`), which is the v2.55.2 restart
   applying `raw_max_long_edge_px: 2304` to duo2. 4608 halved is exactly 2304. **The sha changed
   with zero new camera input, purely because the archive re-encode changed.** See "why both
   guards" below — this is the load-bearing fact.

### Verified mechanism

- [`tools/pipeline/capture.py:45`](../tools/pipeline/capture.py) — `capture_via_guardian_api()` requests
  `/api/cameras/<name>/frame` with `allow_stale: bool = True` as its **default**.
- [`dashboard.py:268`](../dashboard.py) — that endpoint calls `get_latest_frame(name, allow_stale=allow_stale)`
  with **no maximum age**, so the cached frame is served indefinitely.
- [`capture.py:988`](../capture.py) — `get_latest_frame()` returns a `FrameResult` carrying a
  `timestamp: float` (line 126). **The age signal we need already exists.**

`allow_stale` was added in v2.37.13 to ride out brief RTSP reconnect windows on GWTC. That intent is
still valid; the defect is only the absence of a ceiling. Only `reolink_snapshot` cameras
(`house-yard`, `duo2`) route through this endpoint — which is exactly the two cameras with
duplicates. The `ip_webcam` cameras hit their host directly and fail honestly.

## Scope

**In scope**

1. An **opt-in** `max_age_seconds` bound on the frame endpoint, so existing consumers are untouched.
2. The pipeline passing that bound and recording a **capture failure** instead of archiving.
3. A consecutive-duplicate-sha256 backstop at the archive-write boundary.
4. Log/digest visibility so a frozen camera is legible without reading SQL.

**Out of scope** — real problems, each deserving its own change:

- Changing the endpoint default for the dashboard UI or the farm-2026 public site. They legitimately
  want a last-known-good image rather than a hole. **Only the pipeline opts in.**
- Deleting the ~2,200 existing junk rows. Proposed separately below; **destructive, needs Mark's
  explicit approval.**
- The discovery match-by-name / false-`online` bugs (duo2 declared "online (manual RTSP)" four
  seconds after concluding it is powered off; `house-yard` mis-bound to a second device claiming
  `FarmGuardian1` at `.2`) — covered by `docs/30-Jul-2026-discovery-identity-binding-plan.md`.
- The dead `reolink_base: "http://192.168.0.89"` key in `tools/pipeline/config.json` — nothing answers
  there and `reolink_snapshot` routes via `localhost:6530`.
- Why the cameras died. That is hardware.

## Architecture

### Why the endpoint default must NOT change

The public site embeds `<tunnel>/api/cameras/<name>/frame` every ~1.2 s (`HARDWARE_INVENTORY.md:82`)
and the dashboard's `app.js` passes `allow_stale=1` (CHANGELOG v2.37.13). Tightening the default
would blank the public site during exactly the outages we are diagnosing. So **`max_age_seconds`
defaults to 0 = unbounded = today's behavior, byte for byte.**

### Reuse the bound the dashboard already computes

`dashboard.py:186-205` (camera-status) already derives:

```python
stale_after = max(30.0, 3.0 * interval)   # one missed cycle of slack, 30s floor
```

That shape is already tuned not to flap on 3-second cameras. Lift it into **one shared helper** so
the status endpoint, the frame endpoint, and the pipeline all agree — three copies of this constant
is exactly the DRY violation to avoid. Pipeline values: `duo2` (10 s) → 30 s; `house-yard` (45 s) → 135 s.

### Where the age check goes: `dashboard.py`, not the capture layer

`FrameCaptureManager.get_latest_frame` has two branches — the `latest_frame(allow_stale=…)` branch
and a `recent_frames[-1]` fallback that **silently drops `allow_stale`**. Both `CameraCapture` (line
143) and `CameraSnapshotPoller` (line 701) do expose `latest_frame`, so the fallback is dead for our
cameras today — but threading a new kwarg down through that shape would make the guard conditional
on camera type for anything added later. Compute the age in `camera_frame` from
`frame_result.timestamp` **after** retrieval: uniform across both capture classes, and it reuses the
primitive the status endpoint already applies ~60 lines above.

### Responsibilities

| Where | Change |
|---|---|
| `dashboard.py` | extract `stale_after_seconds(interval)` helper; repoint the status endpoint at it; add `max_age_seconds: float = 0` to `/api/cameras/{name}/frame`; return **409** when exceeded — "exists but too old" is distinct from 404 "no frame ever" |
| `tools/pipeline/capture.py` | `capture_via_guardian_api()` + burst variant gain `max_age_seconds`; map 409 → `CaptureError` |
| `tools/pipeline/store.py` | previous-sha lookup **before any disk write**; return a duplicate marker from `store_raw` and `store_gem` |
| `tools/pipeline/orchestrator.py` | derive the bound from `cycle_seconds`; surface the duplicate marker as `status=gated, stage=duplicate_sha`; single log line on entering/leaving the stale state |

### Why both guards — neither is redundant

Both were checked against the real rows rather than assumed:

- **Age bound — catches it, and is the primary guard.** During both frozen spans the ring buffer was
  not updating at all, so `FrameResult.timestamp` goes stale within one cycle.
- **Consecutive-sha equality — also catches it.** 1,867 then 331 byte-identical rows.

They fail in **different** situations, and today's data proves it:

- The 14:18 event changed the sha with **no new camera frame at all** (v2.55.2's downscale re-encode).
  A sha-only guard **re-arms on any encode change** — config edit, restart, quality tweak — and lets
  a fresh duplicate stream start. The age bound does not care.
- Conversely, an age bound cannot catch a camera that is powered but frozen while still stamping
  fresh buffer timestamps (a wedged IP Webcam serving unchanged pixels). The sha guard does.
- Guardian polls duo2/house-yard at 5 s while the pipeline cycles at 10 s / 45 s, so a 30 s ceiling
  still admits ~3 duplicate rows at the start of an outage. That is 71 → ~3, **not** 71 → 0. The sha
  guard closes the gap.

**Do not remove either as "redundant."** That is the reason this section exists.

### The sha guard must run before the disk write

`store_raw` writes the JPEG at [`store.py:413`](../tools/pipeline/store.py) and inserts at 419;
`store_gem` has the same shape (write 297, insert 345). A guard placed only in front of the INSERT
would leave an orphan JPEG on disk with no row pointing at it — and `retention.sweep_raw()` works off
the DB, so those orphans would never be swept. Disk keeps filling while the row count looks clean.
This is not hypothetical: `data/archive/2026-07/duo2/raw/` is taking a 358,415-byte identical JPEG
every 10 seconds right now.

Query: `SELECT sha256 FROM image_archive WHERE camera_id = ? ORDER BY id DESC LIMIT 1` — ordered by
`id`, **not** `ts`, because `ts` is second-granularity and ties.

In `store_raw` the sha is computed after the optional `raw_max_long_edge_px` downscale
(orchestrator:400-402). Fine — the re-encode is deterministic, so identical input yields identical
output.

### Error taxonomy, and log-spam control

| Condition | Status | Rationale |
|---|---|---|
| Frame older than `max_age_seconds` | `status=error, stage=capture` | The camera is dead; this must be loud in the error path. |
| sha256 identical to the previous row | `status=gated, stage=duplicate_sha` | Defense-in-depth, not a fault. Uses the existing `gated` vocabulary so it does not pollute error counts. |

**Exception type matters.** A 409 makes `r.raise_for_status()` raise `requests.HTTPError`, which
lands in orchestrator's **generic** `except Exception` branch — the one calling `log.exception`. At
duo2's 10 s cadence that is a stack trace every 10 seconds for the length of an outage. So
`capture_via_guardian_api` detects the stale response and re-raises `CaptureError`, taking the
`except CaptureError` / `log.warning` branch.

Beyond that: log **one line on entering and one on leaving** the stale state, not per cycle. A frozen
camera must not produce 6 log lines a minute. Surface frozen cameras in `scripts/pipeline-digest.py`.

## TODOs (ordered)

1. `dashboard.py` — extract `stale_after_seconds(interval)`; repoint the status endpoint (no behavior
   change).
2. `dashboard.py` — add `max_age_seconds` to `camera_frame`; 409 with an explicit
   `stale frame: age Ns > max Ns` detail. Verify the dashboard UI and farm-2026 live view are
   unaffected (they pass no `max_age_seconds`).
3. `tools/pipeline/capture.py` — thread `max_age_seconds` through `capture_via_guardian_api` and the
   burst variant; map 409 → `CaptureError`; derive the bound in `capture_camera` from
   `camera_cfg["cycle_seconds"]`.
4. `tools/pipeline/orchestrator.py` — confirm the runner records a failure without archiving; add
   enter/leave stale logging.
5. `tools/pipeline/store.py` — consecutive-sha guard ahead of the disk write in `store_raw` and
   `store_gem`; orchestrator surfaces it as `gated / duplicate_sha`.
6. `scripts/pipeline-digest.py` — report frozen cameras.
7. Update file headers on every Python file touched (per repo standards).
8. `CHANGELOG.md` — top entry, **v2.56.0** (minor: new endpoint param + new gate status).
9. Verification (below).

## Verification steps

Real services, real cameras — no mocks. `duo2` is still frozen and unreachable, so the regression
fixture is live.

1. **Public path provably untouched:** `curl` `/api/cameras/house-yard/frame` with no params before
   and after; byte-identical response and identical `Content-Length`. Confirm
   `https://guardian.markbarney.net` live view still serves frames.
2. **Stale rejection:** `/api/cameras/duo2/frame?max_age_seconds=30` → **409** (it currently returns
   200 + 3.8 MB with an age of ~21,650 s).
3. **Live acceptance:** same call against `mba-cam` and `house-yard` → 200 + JPEG.
4. **Pipeline behavior:** after reloading `com.farmguardian.pipeline`, duo2 must produce **zero** new
   archive rows. **`house-yard` (live at `.2`) and `mba-cam` (90 unique frames/15 min) must be
   completely unaffected** — those are the controls, and if either goes quiet the change is wrong no
   matter how good the duo2 numbers look.
5. **Brief-blip tolerance preserved:** confirm a gap shorter than `3 × cycle` still yields a frame —
   this is the GWTC/`usb-cam` reconnect case `allow_stale` exists for.
6. **No new duplicate rows:** re-run `SELECT camera_id, COUNT(*), COUNT(DISTINCT sha256) …` and
   confirm count == distinct going forward.
7. **No orphan JPEGs:** confirm `data/archive/2026-07/duo2/raw/` stops growing during the outage.

## Risks

- **Over-tight bound blanks a working camera.** Mitigated by reusing the already-tuned
  `max(30, 3 × interval)` and leaving the default unbounded.
- **A publishing lane that assumed a frame always exists** may now see a gap. Gaps are correct —
  but grep the reel/story runners for code assuming continuity before shipping.
- **Fewer rows will look like a regression** in frame-count dashboards. It is the fix working.
- **A genuinely static scene** (empty pen at night) could trip the sha guard. Acceptable: a
  byte-identical JPEG carries no new information, and `gated` keeps it visible in the logs.

## Follow-up needing separate approval (destructive — NOT part of this change)

~2,200 known-junk rows from today (1,867 + 331 `duo2`, 32 `house-yard`) and their JPEGs. Proposal:
**mark** them — a frozen flag / `ig_skip_reason` — rather than delete, so the reel and story lanes
skip them while the evidence survives. Deleting rows or files needs Mark's explicit go-ahead and
will not happen as part of this plan.

## Docs / changelog touchpoints

- `CHANGELOG.md` — top entry, SemVer minor, what/why/how, author.
- `CLAUDE.md` — two lines under the pipeline notes: frame counts are **not** a liveness signal; and
  the endpoint default is deliberately unbounded for the public site (the obvious-looking "fix" of
  tightening it breaks farm.markbarney.net).
- `docs/30-Jul-2026-reolink-s7-offline-incident.md` — append a "fixed by" pointer, apply the two
  corrections above, and **commit the file**.
- Python file headers on every file touched.
