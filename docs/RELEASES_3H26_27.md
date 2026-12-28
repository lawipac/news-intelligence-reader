# Reader v3H.26 and the v3H.27 compatibility review

## Completed and activated

- [x] v3H.26 runs on port 8080 for all authenticated Miniflux accounts. Translation Studio restarted on 8881. No Miniflux schema change is required.
- [x] Detect empty or identifier-only feed stubs from the headline and excerpt without visiting publisher links. A broken link alone does not qualify. Keep short meaningful titles, acronyms and non-Latin text.
- [x] Separate **Meaningless** from **Failed translations**. Show “no meaningful text to translate” and skip translation, playback and background narration in every language. Confirm before hiding an entry locally. Changed text can qualify for processing again.
- [x] Preserve the companion Studio changes in [finance](translation-studio-finance.patch), [percentage wording](translation-studio-cloud-rates.patch) and [quantity validation](translation-studio-quantities.patch). These are external service patch records, outside the Reader build. Check each against the target revision before applying. The previous [release notes](RELEASES_3H23_25.md) cover earlier patches.

## Verification record

- [x] Offline Reader checks passed with 244 backend tests, 14 frontend unit tests, Ruff, ESLint, Vue type checking and a separate Vite build. Synthetic browser coverage in frontend/meaningless-review.cjs checked the counter, cancellation, local removal and reload.
- [x] The live admin view initially showed exactly IDs 1779 and 1780 under Meaningless. Both were read and unstarred. Activation preserved 6,632 translation versions and 686 recordings.
- [x] After operator maintenance, authenticated Miniflux GET requests for both IDs returned 404 under the verified owner. Reader cleanup deleted exactly two local category rows after matching account, ID and source fingerprint. Neither had translation or audio assets. The post-cleanup comparison against a fresh local backup found no unrelated changes across 707 files, comparing SQLite tables by row content. Three accounts, 358 activity records, 6,632 translation versions and 686 recordings remained. Both category and failure counts were zero.
- [x] Upstream verification was read-only. The 404s establish absence for that account. No independent audit of the entire upstream database or its tombstones was performed.

## v3H.27 blocked

At [Miniflux 2.3.5 commit faecfa2f](https://github.com/miniflux/v2/tree/faecfa2f), the [entry validator](https://github.com/miniflux/v2/blob/faecfa2f/internal/validator/entry.go) accepts only read and unread. An offline Go harness using the extracted validator and [route patterns](https://github.com/miniflux/v2/blob/faecfa2f/internal/api/api.go) rejected removed and returned 405 for DELETE on both the collection and a single entry. Eleven focused Reader tests passed. No destructive live API probe was needed.

**Never substitute flush-history.** It covers all eligible read entries for the user. The proposed permanent deletion and bulk controls remain unshipped. Recheck the API before revisiting this decision.

## Manual maintenance

This is an exceptional operator procedure for the verified schema, outside the Reader. The application remains REST-only. The two recorded IDs are already gone. Do not rerun the cleanup on them.

1. Obtain separate authorization, identify the exact owner and targets, and make a restricted backup. For a Compose service named db, run these commands from the deployment directory. Check the exit codes and verify a restore in isolation before destructive work.

   ~~~sh
   umask 077
   dump="miniflux-$(date +%Y%m%d-%H%M%S).dump"
   docker compose exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$dump"
   docker compose exec -T db pg_restore -l < "$dump"
   docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
   ~~~

2. In psql, set owner, first_id, second_id, first_title and second_title with the backslash-set command using independently verified values. This two-entry template follows [Miniflux storage cleanup](https://github.com/miniflux/v2/blob/faecfa2f/internal/storage/entry.go#L487). Stop if the schema differs.

   ~~~sql
   \set ON_ERROR_STOP on
   BEGIN;
   CREATE TEMP TABLE targets ON COMMIT DROP AS
   SELECT id, user_id, title, feed_id, hash FROM entries
   WHERE user_id = :'owner'::bigint AND status = 'read'
     AND starred IS FALSE AND share_code = '' AND hash <> ''
     AND ((id = :'first_id'::bigint AND title = :'first_title')
       OR (id = :'second_id'::bigint AND title = :'second_title'))
   FOR UPDATE;
   SELECT id, user_id, title, feed_id FROM targets;
   ~~~

3. Require exactly two intended rows. On any discrepancy issue ROLLBACK. Otherwise run the following in the same transaction.

   ~~~sql
   WITH deleted AS (
     DELETE FROM entries e USING targets t
     WHERE e.id = t.id AND e.user_id = t.user_id
       AND (SELECT count(*) FROM targets) = 2
     RETURNING e.id, e.feed_id, e.hash
   ), recorded AS (
     INSERT INTO entry_tombstones (feed_id, hash)
     SELECT feed_id, hash FROM deleted
     ON CONFLICT (feed_id, hash) DO NOTHING
   )
   SELECT id FROM deleted;
   SELECT t.id, e.id IS NULL AS gone, d.hash IS NOT NULL AS recorded
   FROM targets t LEFT JOIN entries e ON e.id = t.id
   LEFT JOIN entry_tombstones d ON d.feed_id = t.feed_id AND d.hash = t.hash;
   ~~~

4. Require both exact deleted IDs and two true values per verification row. Only then issue COMMIT. Otherwise issue ROLLBACK. After commit, recovery requires the backup. Do not overwrite newer data with a wholesale restore.
5. Verify the owner with GET /v1/me and require authenticated 404s on both entry URLs. Stop on authorization or transport errors. Back up Reader data before local cleanup. If the UI can still resolve the entries, use Delete from Reader. For stale rows, an authorized operator can use a transaction on the owner's Reader translation database, matching meaningless_entries by article ID and saved source fingerprint. Require exactly the intended rows, verify both are gone and compare all other tables and files to backup. Never delete rows across accounts by ID alone.
