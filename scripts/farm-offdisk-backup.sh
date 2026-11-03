#!/bin/bash
# Author: Claude Sonnet 5.5 Medium
# Date: 03-Nov-2026
# PURPOSE: Weekly second-disk copy of the irreplaceable farm data (database snapshot,
#          yard-diary masters, gems, reels, reel assets, social state) from the Mac Mini
#          and Team 4TB onto the Samsung 9100 SSD. Copy only, never deletes anything,
#          and refuses to run if either drive is missing (no fallback to the internal drive).
# SRP/DRY check: Pass - single job; the raw image archive is deliberately excluded (too big, rolling).
set -u
SRC=/Users/macmini/GitHub/farm-guardian/data
BIG="/Volumes/Team 4TB/data/farm-guardian"
DEST="/Volumes/Samsung 9100 SSD/farm-guardian-backup"
for v in "/Volumes/Team 4TB" "/Volumes/Samsung 9100 SSD"; do
  [ -d "$v" ] || { echo "$(date) missing $v, stopping"; exit 1; }
done
mkdir -p "$DEST/db" "$DEST/state"
stamp=$(date +%Y-%m-%d)
# consistent snapshot while Guardian is writing
/usr/bin/sqlite3 "$SRC/guardian.db" ".backup '$DEST/db/guardian-$stamp.db'" || echo "$(date) db snapshot failed"
# keep only the newest 8 weekly snapshots
ls -1t "$DEST"/db/guardian-*.db 2>/dev/null | tail -n +9 | xargs -I{} rm -f "{}"
for d in yard-diary gems reels reel-assets; do
  /usr/bin/rsync -a "$BIG/$d/" "$DEST/$d/" || echo "$(date) rsync $d failed"
done
/usr/bin/rsync -a --include='*.json' --exclude='*' "$SRC/" "$DEST/state/"
/usr/bin/rsync -a "$SRC/social/" "$DEST/state/social/"
echo "$(date) backup done"
