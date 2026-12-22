# Guardian restarts itself when its web page stops answering

Author: Claude Opus 5.6 Low. 22-Dec-2026. Approved by the Boss in chat ("Add self-restart").

## What happened
At about 00:56 EST on 22-Dec-2026 the web server inside Guardian stopped answering. Port 6530 still accepted
connections and then reset them, the public site returned 502, and the pipeline lost house-yard and duo2 (it gets
those frames through Guardian's API). Camera capture kept running, the process never exited, so launchd's
`KeepAlive` had nothing to react to. A manual kickstart at 01:50 fixed it in 6 seconds.

**Cause not proven.** Ruled out: file-handle exhaustion (32 numbered handles against a 256 cap), disk space, a dead
process. A native stack sample showed only one thread waiting on a kqueue although the process held two, which
suggests the web server's thread had left its loop. "Interrupted system call" was logged at 00:56:20 by the thumbnail
cache scan; that is close in time, but the same message appears at other times with no stall. Nothing logged the
server ending: `dashboard.py` was silent if `uvicorn.run` returned normally.

## Scope
In: a watchdog that restarts Guardian, evidence saved before each restart, a log line when the server ends.
Out: Discord posts, any change to capture, detection or alerts, the nightly 03:00 restart.

## Architecture
- `tools/guardian-web-watchdog/watchdog.py`, run every 60 s by `com.farmguardian.guardian-web-watchdog`. It is outside
  Guardian on purpose: a check inside the process dies or hangs with it.
- Probes the existing `/api/health` (10 s limit). It is an async route that touches no camera, database or disk, so a
  slow camera cannot fail it. It fails only when the web server is not serving.
- Three failures in a row restart Guardian (about 2 to 4 minutes after a stall).
- Does nothing when: the job is not loaded (someone stopped it on purpose), launchd is already relaunching it, the
  process is under 3 minutes old, or the last restart was under 10 minutes ago.
- Before restarting it saves a native sample and Python stacks (`faulthandler` on SIGUSR1, registered in
  `guardian.py`) so the next stall can be explained.

## TODO
1. Build the three pieces. 2. Test against a throwaway launchd job: healthy, stalled, resetting, stopped on purpose,
just started, cooling down. 3. Go live, confirm healthy ticks. 4. CHANGELOG, CLAUDE.md, commit, push.
