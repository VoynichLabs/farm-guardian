# 1-Dec-2026 — archive_reactions: per-rater reaction storage

Author: Claude Sonnet 5.5

## Why
`image_archive` keeps only a reaction COUNT (`discord_reactions`). Classifier work (CLIP / MLP /
Hopfield) needs WHO reacted with WHICH emoji. `image_labels` (arena-label-sync.py) already stores that
for Arena #farm since 18-Nov-2026 (841 rows, Larry/Boss vocabulary like/wrong/underscored). Everything
older, in #farm-2026, has no per-rater record. Scraping Discord each time is the thing to avoid.

## Scope
1. `archive_reactions` table (created by `store.ensure_schema`): one row per
   (discord_message_id, user_id, emoji) with gem_id, channel_id, username, first_seen_at,
   last_seen_at, removed_at. Raw emoji kept (variation selector stripped); no judgment label stored,
   because the mapping is a reading of the emoji, not a fact. `discord_reactions` stays unchanged.
2. `tools/pipeline/reaction_labels.py`: schema, upsert, emoji -> label mapping, export.
3. `scripts/discord-reaction-sync.py`: the per-emoji user lists it already fetches to count people
   are now also written as rows. No extra Discord requests.
4. `scripts/reaction-labels-backfill.py`: read-only against Discord. Pages channel history (100
   messages per request), then fetches reactor lists only for messages already in the archive.
   Counts every request, stops on the first 429, resumable (skips messages already recorded).
5. Export: `export_rows()` / `scripts/reaction-labels-export.py` return (image path, rater id,
   emoji, label) rows, unioning archive_reactions with image_labels (Arena) so one read covers both.

## Emoji -> label (Horst's mapping)
approve: thumbs up, heart (any colour), check mark, 100. reject: X, thumbs down.
unsure: thinking face, question mark. Anything else: no label (kept raw).
Note image_labels uses a different vocabulary (100 = "underscored", i.e. the model scored too low);
the export gives both the raw emoji and the Horst label so the classifier picks.

## Risks
Rate limits: backfill paces requests and stops on first 429. Only bots are filtered, as in the
count. Removals: a reaction gone from a fetched message gets removed_at; never deleted.
