#!/bin/bash
# Author: Claude Opus 5.5 Medium
# Date: 30-November-2026 (01-Dec-2026: reconcile rounds for the raw-sweep race; reuse an existing NAS copy)
# PURPOSE: Move finished months of the bird-photo archive onto the 12 TB UGREEN NAS
#          (NFS share /volume1/farm, autofs-mounted on the Mini at ~/farm-nas, set up by
#          the Jethro/Cletus storage session). For each month given:
#            1. rsync the month to ~/farm-nas/farm-guardian/archive/<month>
#            2. verify file count and total bytes match the source (second rsync pass first)
#            3. repoint data/archive/<month> (a link inside Team 4TB/.../archive) at the NAS copy
#            4. retire the old local copy, keeping TWO copies of every photo in total, because the
#               NAS is a single disk with no mirror:
#                - months whose verified backup already exists under BACKUP_ROOT: delete the old copy
#                - months with no verified backup: the old copy is moved (same disk, instant) into
#                  BACKUP_ROOT and becomes the backup
#          image_archive.image_path stores "archive/<month>/...", so no database row or code changes.
#          Never run it on the CURRENT month (capture writes there, UTC month names).
#          Usage: scripts/move-archive-months-to-nas.sh 2026-04 2026-05 ...
# SRP/DRY check: Pass — reuses the per-month symlink layout made on 01-Nov-2026 (Samsung move).
set -euo pipefail

NAS_ARCHIVE="/Users/macmini/farm-nas/farm-guardian/archive"
LINK_DIR="/Volumes/Team 4TB/data/farm-guardian/archive"
BACKUP_ROOT="/Volumes/Team 4TB/backups/farm-guardian/samsung-farm-data/archive"
CURRENT_MONTH="$(date -u +%Y-%m)"
JETHRO="son@100.106.31.61"                       # DGX Spark, wired to the NAS, mounts it at /mnt/farm
JETHRO_ARCHIVE="/mnt/farm/farm-guardian/archive"

log() { echo "$(date '+%F %T') $*"; }
count_bytes() { find "$1" -type f -print0 | xargs -0 stat -f %z | awk '{n++; s+=$1} END {print n+0, s+0}'; }

[ -d "/Users/macmini/farm-nas/farm-guardian" ] || { log "NAS not mounted; stopping (no fallback)"; exit 1; }
mkdir -p "$NAS_ARCHIVE"

for month in "$@"; do
  [ "$month" = "$CURRENT_MONTH" ] && { log "$month is the current month; skipped"; continue; }
  entry="$LINK_DIR/$month"
  src="$(cd "$entry" && pwd -P)"           # real location: Samsung SSD or Team 4TB itself
  dst="$NAS_ARCHIVE/$month"
  case "$src" in /Users/macmini/farm-nas/*|/System/Volumes/Data/Users/macmini/farm-nas/*) log "$month already on NAS"; continue;; esac

  # Writing thousands of small files over NFS from the Mini's Wi-Fi runs at ~1 MB/s (each file is
  # several round trips). One tar stream to Jethro, which is wired to the NAS and extracts onto its
  # own NFS mount, runs at Wi-Fi bulk speed. Measured 30-Nov-2026: 42 MB/s bulk vs ~1 MB/s per-file.
  # COPYFILE_DISABLE / --no-mac-metadata: otherwise macOS tar adds ._* helper files on Linux.
  if ssh "$JETHRO" "test -d '$JETHRO_ARCHIVE/$month'"; then
    log "$month: NAS copy already exists; reconciling it instead of re-copying"
  else
    log "$month: copying $src -> $dst (tar stream via Jethro)"
    COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -C "$src" -cf - . | ssh -o ConnectTimeout=10 "$JETHRO" \
      "mkdir -p '$JETHRO_ARCHIVE/$month' && tar -C '$JETHRO_ARCHIVE/$month' -xf - --no-same-owner 2>/dev/null"
  fi
  # Verify file by file: every relative path with its size, listed on the Mini (source) and on
  # Jethro (NAS side, wired, fast); an rsync pass over the Mini's NFS mount is as slow as the copy.
  # A long copy races the hourly raw sweep, which deletes old raw frames from the source meanwhile,
  # so up to 3 rounds reconcile: NAS-only paths are deleted on the NAS, missing or different files
  # are re-sent. Anything still different after that stops the move before anything is swapped.
  src_list="/tmp/nasmove-$month-src.txt"; nas_list="/tmp/nasmove-$month-nas.txt"
  matched=no
  for round in 1 2 3; do
    ( cd "$src" && find . -type f -print0 | xargs -0 stat -f '%N %z' ) | LC_ALL=C sort > "$src_list"
    ssh "$JETHRO" "cd '$JETHRO_ARCHIVE/$month' && find . -type f -printf '%p %s\n' | LC_ALL=C sort" > "$nas_list"
    if cmp -s "$src_list" "$nas_list"; then matched=yes; break; fi
    extra="$(LC_ALL=C comm -13 "$src_list" "$nas_list" | sed 's/ [0-9]*$//')"
    need="$(LC_ALL=C comm -23 "$src_list" "$nas_list" | sed 's/ [0-9]*$//')"
    log "$month: round $round reconcile: $(printf '%s' "$extra" | grep -c . || true) NAS-only, $(printf '%s' "$need" | grep -c . || true) to re-send"
    if [ -n "$extra" ]; then
      printf '%s\n' "$extra" | ssh "$JETHRO" "cd '$JETHRO_ARCHIVE/$month' && tr '\n' '\0' | xargs -0 rm -f --"
    fi
    if [ -n "$need" ]; then
      printf '%s\n' "$need" | (cd "$src" && COPYFILE_DISABLE=1 tar --no-xattrs --no-mac-metadata -cf - -T -) | \
        ssh "$JETHRO" "tar -C '$JETHRO_ARCHIVE/$month' -xf - --no-same-owner 2>/dev/null"
    fi
  done
  if [ "$matched" != yes ]; then
    log "$month: MISMATCH between source and NAS file lists after reconciling; left untouched"
    diff "$src_list" "$nas_list" | head -5; exit 1
  fi
  read -r sn sb < <(count_bytes "$src")
  log "$month: verified $sn files, $sb bytes, every path and size identical"

  backup="$BACKUP_ROOT/$month"
  have_backup=no
  if [ -d "$backup" ]; then
    read -r bn bb < <(count_bytes "$backup")
    [ "$bn" = "$sn" ] && [ "$bb" = "$sb" ] && have_backup=yes
  fi

  # Repoint the month at the NAS. For a real directory (Team-resident month) move it aside first,
  # on the same disk, so the path is only absent for an instant.
  if [ -L "$entry" ]; then
    ln -s "$dst" "$entry.nas.tmp" && mv -h "$entry.nas.tmp" "$entry"
    old="$src"
  else
    old="$LINK_DIR/.$month.moving"
    mv "$entry" "$old" && ln -s "$dst" "$entry"
  fi
  log "$month: now served from the NAS"

  if [ "$have_backup" = yes ]; then
    rm -rf "$old"; log "$month: old copy removed (verified backup kept at $backup)"
  else
    [ -e "$backup" ] && mv "$backup" "$backup.partial-$(date +%Y%m%d)"
    mv "$old" "$backup"; log "$month: old copy kept as the backup at $backup"
  fi
done
log "done"
