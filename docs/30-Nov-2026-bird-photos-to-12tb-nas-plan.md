# 30-Nov-2026 — bird photo storage onto the 12 TB NAS (plan)

Author: Claude Opus 5.5 Medium. Approved by the Boss in chat 30-Nov-2026 ("Yeah, go ahead").

## Scope
- In: finished months of `data/archive/<YYYY-MM>` (bird photos), and the ~13k "decent" s7 frames kept by the
  false-concerns bug (they live in those months), moved onto the UGREEN NAS at `192.168.0.66`.
- Out: the current month (stays on Team 4TB so a NAS or Wi-Fi drop never stops capture), `guardian.db`
  (SQLite over a network share is unsafe), reels, caches, story/reel assets. No code change to capture.

## The NAS
UGREEN UGOS Pro "NAS12TB", farm LAN `192.168.0.66` (DHCP, not reserved), admin `http://192.168.0.66:9999`.
One drive, Basic pool (no mirror), Volume 1 ext4, 10.8 TB. Set up by the Jethro/Cletus storage session
(playbook: `~/bubba-workspace/machine-status/FARM-NAS.md`): one share `/volume1/farm`, NFS v3, open to all
clients, mounted on the Mini by autofs at `~/farm-nas` and on Jethro/Cletus at `/mnt/farm`. Guardian uses the
subfolder `farm-guardian/archive/<YYYY-MM>`. Do not change the NAS's share, NFS or user settings from here.

## Architecture (reuse, no new code)
Same per-month symlink pattern already used for 2026-04..10 (`data/archive/<month> -> <drive>/archive/<month>`).
Images are addressed in `image_archive.image_path` as `archive/<month>/...`, so moving a month and pointing its
symlink at the NAS changes no database rows and no code. Retention sweeps and the images API follow the link.

## Steps
1. (Done by the storage session) NFS share and mounts.
2. `scripts/move-archive-months-to-nas.sh <month>...`: tar stream Mini -> Jethro over ssh, Jethro extracts onto
   `/mnt/farm` (wired). Writing small files over NFS from the Mini's Wi-Fi measured ~1 MB/s vs 42 MB/s bulk, so
   the Mini never writes photos over NFS itself. Verify every relative path and size (Mini list vs Jethro
   list), then repoint `data/archive/<month>` at `~/farm-nas/...`.
3. ~~Two copies always~~ Superseded 18-Dec-2026 (Boss: the NAS is the backup): the old copy is deleted once the
   NAS copy is verified; the second copies on Team 4TB were cleared (CHANGELOG v2.89.6).
4. `com.farmguardian.archive-to-nas` (2nd of each month, 04:40) moves the previous month.
5. April tested first: 4,155 files verified, link swapped, a strong photo served 200 through the images API.
6. Docs: CLAUDE.md storage note, HARDWARE_INVENTORY.md, CHANGELOG.

## Risks
- Single drive, no mirror: accepted by the Boss on 18-Dec-2026; the NAS is the backup (step 3).
- NAS offline → old photos 404 on the site; capture and the current month are unaffected.
- Path depends on Jethro being up with `/mnt/farm` mounted and ssh as `son` working; the job stops if not.
