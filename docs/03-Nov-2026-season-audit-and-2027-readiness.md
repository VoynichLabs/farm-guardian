# 2026 season audit and 2027 readiness (03-Nov-2026)
Author: Claude Sonnet 5.5 Medium. Read-only audit by seven parallel checkers; nothing was changed on the live system.

## Verdict
Guardian, the VLM pipeline (qwen3-vl-4b, focus check working), all six cameras and all scheduled jobs are running. Nothing is on fire. Loose ends below.

## Fix before 2027 (priority order)
1. **No second copy of anything.** Only the internal-drive DB backup (15 days). Copy DB backups, gems, yard-diary masters to a second disk weekly; move backup dir to Team 4TB.
2. **Uncommitted live edits in the main checkout** (v2.79.1/2 incl. Team 4TB thumb-cache path). Review and commit so git matches what runs.
3. **39 farm diary entries never committed/pushed in farm-2026.** Find why the diary lane stopped committing in Oct.
4. **Yard-diary stockpile holes:** 21-29 Oct and 27-29 Sep missing; Apr-Jul 4K masters do not exist locally (CLAUDE.md claim is wrong). Add a 36 h staleness alarm to the digest.
5. **Nextdoor "today" lane dead 3+ months** (page layout changed). Re-record audience-picker selector; add to digest alarm.
6. **Reacted Stories starved by time-lapse backlog** (about 208 left). Reserve a few story slots or let it drain.
7. **s7-cam gaps** (30 Oct-2 Nov: 2-10 h/day, one blank day). Check phone over ADB (serial 4fad774d): charger, IP Webcam, trivial-burst gate in winter.
8. **Mac Mini rebooted unexpectedly twice in 12 days.** Check shutdown cause.
9. **farm-pi5:** SSH host key stale since rebuild; health beyond /health unverified. Fix known_hosts, check SD wear/throttling, consider a spare card.
10. **Housekeeping:** crash-looping ai.bubba.knee-review and failing ai.bubba.kaggle-runs-watch (retire or fix); archive-throwback agent does nothing; move dead .disabled plists out; Air camera URL uses a flaky .local name (use IP); launchd logs in /tmp vanish (point at persistent dir); requirements.txt missing numpy, PyYAML, cryptography, playwright; CHANGELOG top header says Unreleased 2026-08-01; stale worktrees/branches; CLAUDE.md too long and partly stale; verify Meta/VoynichLabs token expiry in digest; Linode IP still answers SSH (Boss to confirm deletion).

## Reuse in 2027
Mac Mini host; Guardian; VLM pipeline (s7-cam only, qwen3-vl-4b, focus_check); house-yard, duo2, s7-cam, farm-pi5 with usb webcam and dashcam; all daily/weekly/monthly reel lanes plus digest alarm; yard-diary capture; discord-reaction-sync; Team 4TB layout. Air camera optional (low value).
## Retire
GWTC and Dominator laptops (GWTC services never torn down), old water-damaged S7, Qi pad, Linode, throwback/on-this-day/reciprocate lanes.
## Hardware risks
Pi SD card, S7 battery/charger, Birdcatraz outdoor circuit (moisture), Reolink stock adapters, spider webs on duo2 lens.
