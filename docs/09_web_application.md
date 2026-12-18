# Local research explorer and paper discovery

The local Streamlit app has seven pages: Home, Research Landscape (RQ1–RQ6),
Topic Explorer, Paper Explorer, Classify My Research, Reading List and
Methodology/Model Evaluation. Start it with `streamlit run dashboard/app.py --server.address
127.0.0.1`. It is a research prototype, not a public hosted service.
Each page has its own address, for example `/landscape`, `/topics`,
`/papers`, `/classify`, `/reading_list` or `/methodology`. `.streamlit/config.toml` sets the
always-light theme (for projectors), accent colour, heading sizes, corner radius and
chart colours, and hides developer-only toolbar controls; restart the server
after changing it. Pages keep one short "Source: …" line per section; caveats
and checksums sit in its tooltip.

`dashboard/app.py` sets up the sidebar navigation and data-status card; each
page is a script in `dashboard/views/`, and shared display helpers live in
`ai_research_trends.web.ui`.

Both Paper Explorer sources share their filtering, sorting and paging
(`analysis/paper_query.py`). Their topic filters differ on purpose: the sample
matches any of a work's topics, the synced works only its primary topic.

Browser → `dashboard/app.py` → `ai_research_trends.web.service` → verified
`ResearchData`/web package. Only “Suggest topics” loads the trusted frozen
TF-IDF/Linear SVM bundle on demand. Manual Topic Explorer needs neither the
model nor a live OpenAlex request. “Find similar papers” loads a separately
built, checksum-verified TF-IDF/cosine index (original sample, with optional
validated recent application papers). Neither normal
browsing nor inference calls OpenAlex.

## User workflow

The main use is finding a way into a new topic. With a thesis on segmenting
brain tumours in MRI scans, for example:

1. **Topic brief.** Home opens the example topic, *Medical Image Segmentation
   Techniques*; Topic Explorer has all fourteen. The brief describes the topic,
   its growth and its related topics.
2. **Papers.** *Find papers on this topic*, right below the description, opens
   Paper Explorer with only that topic selected (466 works of the sample). The
   keyword `MRI` narrows it to 29. Every filter can be changed there, and *Clear
   filters* removes them all.
3. **Reading list.** *Save* keeps a paper, once per OpenAlex Work ID. Paper
   Explorer and the similar-paper results of *Classify My Research* both have
   it and add to the same list. The list,
   the filters and the page number stay while you visit other pages. *Reading
   List* shows the saved papers and downloads them as CSV with title, year and
   a DOI link, or the OpenAlex page when there is no DOI. The list is kept in
   `data/application/reading_list.json` (Git-ignored; `AI_TRENDS_READING_LIST`
   changes the path), so it stays after a reload, in a second tab and after a
   restart. The app listens on 127.0.0.1 for one person, so there is one list
   per installation. The filters and page number last for the browser session.

Paper Explorer always has the 2020–2025 sample. Its second source, works synced
from 2026 onward, appears only when the local sync store passes verification
([snapshot states](#snapshot-states)).

What each page shows, and how to read it:

- Home and Research Landscape distinguish complete defined-population RQ1
  counts from original-sample RQ2–RQ4 results. Topic Briefs show official
  descriptions, population trends and sample context for the selected topic.
- Home, RQ1 and Topic Briefs also show **exploratory 2026 year-to-date counts**
  from `openalex-ytd-counts`: the same population definition counted from
  1 January to the snapshot date, and over the same span of 2025 from the same
  live snapshot. They live in `data/application/ytd_counts/`, outside the
  checksummed research package. OpenAlex keeps re-indexing earlier years (live
  2025 was 203,421 works on 2026-12-07, against 232,476 in the study snapshot),
  so 2026 is compared only with the same-snapshot 2025 span, never with the
  study's annual series. The sync unit refreshes the snapshot when it is 14 or
  more days old.
- Classification requires a nonblank title and an abstract of at least 50
  characters/eight words. Top-three topic suggestions and raw SVM score-strength
  statuses are **not calibrated probabilities**. `no_confident_match` means
  possible absence from fourteen chosen topics, not from all AI. A person must
  confirm or manually override. Draft edits invalidate previous suggestions.
  The draft, the choices and any results are kept for the browser session when
  you visit another page and come back.
- Paper Explorer filters and paginates either the original 12,000 sampled works
  or the verified synced works from 2026 onward (keyword, primary topic, type, publication
  month). Synced works are not a sample, and their citation counts are very
  young. OpenAlex dates works that state only a year as 1 January, so the month
  filter lists "Dated 1 January" separately (46,247 works for 2026) and
  "January" covers 2–31 January. Literal keyword search is distinct from
  similarity-based discovery.
- Paper Discovery requires a descriptive title of at least five words/20
  characters; a supplied abstract needs eight words/50 characters. It returns
  up to 20 lexically similar indexed papers, with optional year,
  primary-topic and work-type filters. Unknown/zero overlap is omitted; ties
  break by Work ID. The indexed sample had 11,558 eligible papers; only 9,075
  have usable title **and** abstract for default comparisons. Title-only
  candidates are opt-in because their scores are not directly comparable.
  Each result with an indexed abstract shows its first 300 characters, with
  *Read the full abstract* for the rest (an abstract that only repeats the
  title is not shown), and a *Save* button for the reading list.

The discovery builder checks the Phase 3 works and web-package source hashes,
deduplicates exact DOI and normalized title/abstract matches, repeats the title
twice, and fits word unigram/bigram TF-IDF (`min_df=2`, ≤50,000 features,
sublinear TF, English stop words, float32). Above 30,000 papers the vocabulary
and IDF are fitted on every historical paper plus synced papers in SHA-256(Work
ID) order up to 30,000, and all papers are transformed in batches, which keeps
peak memory near 2 GB for a full year of synced works. It saves a sparse matrix, portable
vocabulary/IDF JSON and display metadata, with SHA-256 and sizes in an immutable
manifest. The index keeps no abstracts. After a search, the page reads the
abstracts of the results by Work ID from the original works file and the
synced store, and only from a file whose SHA-256 is the one the index
recorded. The synced store is sorted by Work ID and written in row groups of
5,000 works, so this lookup skips most of the file (about 0.1 s; a store
written before this change is a single row group and takes about 1.4 s). If
the abstracts cannot be read, the results are shown without them. The index is
Git-ignored and rebuildable; no full-text paper collection,
live API call or automatic app-start rebuild is performed. Non-English content
is retained but English-centric vocabulary can underperform. Search ranking
is not a relevance, novelty or plagiarism judgement. No human relevance
evaluation is part of this project; see the
[technical evaluation](../reports/web_app/paper_discovery_evaluation.md).
Two automatic measures stand in for it in the
[search quality report](../reports/web_app/search_quality_evaluation.md):
known-title lookup (mean reciprocal rank) and how many of ten results share the
query paper's OpenAlex topic (Precision@10), rebuilt with `openalex-evaluate-search`.

## Build and inspect

After the [LFS restoration and installation](08_reproducibility.md):

```bash
openalex-build-web-data verify data/artifacts/web/topic_explorer
openalex-paper-discovery build
openalex-paper-discovery verify --works data/processed/openalex_stratified/stratified_20261019T155909Z/works.parquet --web-dir data/artifacts/web/topic_explorer
openalex-paper-discovery search --title "Neural translation with multilingual attention models" --top-k 5
streamlit run dashboard/app.py --server.address 127.0.0.1
```

`AI_TRENDS_WEB_DATA`, `AI_TRENDS_MODEL` and `AI_TRENDS_DISCOVERY_INDEX`
override the checked defaults in `config/application.yaml`.
The app needs no `.env` key. For deployment and rights cautions see the
[deployment guide](11_deployment_guide.md).

`AI_TRENDS_APPLICATION_SYNC_ROOT` points the web app to a nondefault sync
store. Only the web process reads it: give the scheduled commands the same
location explicitly, with `--root` for `openalex-sync-application`,
`openalex-sync-if-due` and `openalex-prune-application-sync`, and `--sync-root`
for `openalex-refresh-model` (edit the systemd units accordingly).

## Optional OpenAlex application sync

The application has a separate, mutable `data/application/openalex_sync/`
store. It does not alter the original 2020–2025 sample, population aggregates,
Phase 3/4 outputs, evaluation splits, or the frozen SVM. Research charts
remain original-sample / original-snapshot views. Synced papers appear only in
Paper Explorer's separate "Synced works" source and in similarity-based Paper
Discovery, never mixed into the research sample. The sidebar
(under *Details*) and the tooltip on the discovery page show the last successful sync time, latest covered
publication date, cumulative application-paper count, eligible indexed
application-paper count, and whether the active index includes synchronized
data. These are local application counts, not complete OpenAlex population
counts. If the last successful sync, or the end of the latest covered
publication day, is older than `sync_stale_hours` in `config/application.yaml`
(360 hours, matching the 14-day schedule; 48 if the key is absent), the app warns
that the sync is overdue. `AI_TRENDS_SYNC_STALE_HOURS` (1–8760) overrides it for one process.
If no valid sync exists, discovery falls back to the original index.

### Snapshot states

The dashboard, the sync commands and the model refresh all read the store
through `web/sync_state.py`, which checks the files behind `state.json` against
their recorded checksums and returns one of three states:

| State | Meaning | Dashboard | `openalex-sync-if-due` |
|---|---|---|---|
| `missing` | Nothing was ever published | "Not synced"; original sample only | Starts the first sync |
| `valid` | The published run verifies | Synced works shown | Syncs when due |
| `invalid` | Published once, but a file is damaged, missing or does not match | "Sync data damaged" with the reason; original sample only | Stops with exit code 1 and changes nothing |

An `invalid` store is never treated as a first sync, because starting over would
publish a store holding only the last days. The message lists completed runs
that still have their files. Check one, then publish it:

```bash
openalex-sync-application --republish sync_YYYYMMDDTHHMMSSZ_XXXXXXXX            # verifies only
openalex-sync-application --republish sync_YYYYMMDDTHHMMSSZ_XXXXXXXX --execute
```

Returning to an older run moves the covered date back, so the next sync collects
the difference again. The damaged pointer is kept as `state.invalid_<time>.json`.
`--republish` makes no API request and refuses to replace a valid snapshot that
the run was not built on.

If a process stops after a run is finished but before `state.json` points to it,
the next check with `--execute` verifies that run again and publishes it,
provided it was built on the snapshot that is still published.

The fallback queries OpenAlex works with publication dates in a bounded 2026+
window, the same approved primary AI/CV subfields (1702/1707), article/review/
preprint types, and explicit non-retracted status. It re-observes the last 14
covered days (`--lookback-days`, so it starts 13 days before the last covered
date) and caps every day at 3,000 works, except 1 January, which has its own
cap of 60,000 (`--year-start-max-records`) because OpenAlex dates year-only
works to that day. With `--execute` it
first counts each day (one request per day), then groups consecutive days into
windows of about `--window-records` works (default 20,000), so the full index is
rebuilt once per window rather than once per day. A day above the cap runs as a
window of its own and fails there. A failed window stops before any later date
is processed; no incomplete window is published. At most 45 days are processed
per invocation by default. With `--rescan-year-start` (which the scheduler
passes), a regular run also re-observes 1 January of the current year when its
window does not include it, because works with only a year keep arriving there.
That re-observation is recorded in `pending_rescans.json` before the regular
windows start and removed once a published run covers the day. If it fails, the
regular windows stay published and the next daily check retries only the missing
part; `openalex-sync-application --pending-rescans --execute` does the same by
hand. Use
explicit `--from-date` and `--to-date` for a bounded manual
backfill. The 2020–2025 research corpus definition is not changed.

**Works that leave a re-scanned window.** When a window is scanned again, any
stored Work ID from that window that the scan no longer returns is looked up by
ID (up to 100 IDs per request, `filter=openalex:W…|W…`). A work that is now
retracted, out of scope (type, subfield, or a date outside 2026 to today) or
gone is removed from the store, so it leaves Paper Explorer, Paper Discovery and
the quarterly refresh training data at the next published run. OpenAlex answers
a merged ID with the work it was merged into; the old ID is removed and the new
one is kept if it is in scope. A work that is still in scope under the same ID
(its publication date moved) is kept with its new metadata. If the lookup fails,
nothing is removed and the run is still published; the manifest's `rechecked`
entry records the error, and the next re-scan of that window tries again. The
manifest also lists the removed IDs by reason, and `changes.removed_ids` counts
them. Only re-scanned windows are checked: there is no reconciliation of older
dates.

OpenAlex [documents](https://help.openalex.org/api/filtering/) that
`from_created_date`, `from_updated_date` and their `to_` counterparts require
Member+/Partner or older Premium/Institutional access. The free publication-date
fallback cannot reliably find works with old publication dates newly indexed
today, or metadata updates, merges and deletions outside the rolling window. The
manifest distinguishes *newly observed IDs* from *observed metadata updates*;
it cannot certify which IDs are newly indexed globally. An in-window work may
have been published earlier than its sync timestamp. Counts from this mutable
store must not be interpreted as population publication trends.

Prerequisites: restore the original works LFS file and web data package, build
the original index, and set `OPENALEX_API_KEY` in ignored `.env`. No API key is
needed for web browsing. Run from the repository root:

```bash
openalex-sync-application --lookback-days 14 --max-records 3000 --max-days 45
openalex-sync-application --lookback-days 14 --max-records 3000 --max-days 45 --execute
openalex-sync-application --resume sync_YYYYMMDDTHHMMSSZ_XXXXXXXX --execute
```

The default command previews the days and filter to be synced. `--execute` uses the
existing retry/rate-limit client and cursor pagination (100 records per page).
Each response body is persisted atomically under `runs/<run-id>/raw_pages/`
with a SHA-256 checkpoint. On resume every prior page's ordered Work IDs,
cursor and total count are probed again; a mismatch stops the run and preserves
the old raw evidence. This is a practical consistency probe, **not** an
OpenAlex snapshot guarantee: metadata or unseen pages can still change.
Uncheckpointed orphan pages are quarantined. No published application state is
changed until all records validate, the cumulative Parquet store is hashed,
and a complete TF-IDF index is built and verified. The atomic `state.json`
pointer selects the last working index. If the API or index build fails, the
web app keeps using the last validated index; inspect the incomplete manifest
and resume or start a new run after a membership mismatch. Do not edit a
completed run. A lock prevents concurrent local sync jobs.

For an API failure, inspect the incomplete run manifest and resume that run
with the **same** page size, or retry the failed window as a fresh run if its
checkpoint no longer matches the live API. A multi-day window's cap is the sum
of its days' caps; the manifest records it (`max_records`) and `--resume` reuses
it unless a larger `--max-records` is given. Do not combine mismatched
pages. If a newer successful run already covers the same or a later day, the
older incomplete run is **superseded** and cannot be resumed; its raw evidence
is preserved. A lookback re-scan may publish refreshed application metadata
and a new index, but never moves the latest covered publication date backward.
A multi-day range is grouped into windows from live per-day counts, and a day
above its cap gets a window of its own and stops there; an oversized **single
day** cannot be split by this policy. 1 January is the expected large day
(46,247 works for 2026-01-01) and is covered by its own 60,000 cap. For any
other oversized day, stop, inspect its `expected_count`/`last_error`, and
increase `--max-records` only if the complete day fits the supported
60,000-record cap and available API quota. Otherwise leave the date incomplete
and arrange a separately reviewed collection method; do not advance the
checkpoint to a later date. For a
backlog exceeding `--max-days`, invoke consecutive explicit date chunks in
chronological order. A manually chosen range that starts after the next
unprocessed date is rejected instead of silently creating a gap. A complete
but empty day still advances coverage, while
collecting zero application records.

To fill an earlier range in one go, `--backfill --from-date A --to-date B`
counts every day first, then groups consecutive days into windows of about
`--window-records` works (default 20,000; a day above that gets its own window)
and runs one verified sync per window, so the index is rebuilt once per window
rather than once per day. A failed window stops the backfill; rerun it from that
window's start date. This store's backfill of 2026-01-01 to 2026-11-02 ran on
2026-12-07 and 2026-12-08 in 14 windows and retrieved 283,280 works, matching
the count made before it started. It was interrupted twice, once by a 6 GB
memory limit (the index rebuild has since been made leaner) and once by a
shutdown, and each time it was rerun from the failed window's start. With the
earlier daily syncs, the store then held 299,913 works covering 2026-01-01 to
2026-11-25 without a gap. The backfill used:

```bash
openalex-sync-application --backfill --from-date 2026-01-01 --to-date 2026-11-02 \
  --max-records 60000 --window-records 20000           # dry run: counts and window plan
openalex-sync-application --backfill --from-date 2026-01-01 --to-date 2026-11-02 \
  --max-records 60000 --window-records 20000 --execute
openalex-prune-application-sync --keep 2 --execute
```

Each completed run retains raw pages, a manifest, a cumulative application
Parquet snapshot and, when nonempty, a rebuilt TF-IDF index. The manifest
records approximate per-run `storage_bytes` at completion. Disk use thus grows
with both run count and cumulative index size; a three-day lookback also
revisits already covered dates. Without pruning, storage therefore grows with
the square of the collection size. `openalex-prune-application-sync` (dry run
by default; `--execute` deletes) removes only the Parquet snapshot and index
of completed runs older than the newest two. It never touches the snapshot or
index that `state.json` points to, raw API pages, manifests, checkpoints or
incomplete runs, and it holds the sync lock while deleting. Each deletion is
appended to `retention_log.jsonl` in the sync root. Still monitor
`du -sh data/application/openalex_sync` and free disk space: raw pages grow
linearly and are never pruned.

For scheduling, use the systemd user units in
[`deploy/systemd/`](../deploy/systemd/) and the
[scheduling guide](10_scheduled_updates.md). They sync every 14 days, prune after
each successful run, and attempt a gated model refresh once per quarter.
`config/application.yaml` sets the matching 360-hour stale warning. Cron is not
recommended on a laptop, because it skips a run silently when the machine is off
or asleep. A user timer runs only while the user's systemd instance is running,
that is, while the user is logged in, unless `loginctl enable-linger` is set. A
failed run leaves an incomplete manifest; because the schedule follows the
latest covered date, the next daily firing starts a fresh run from the last
successful checkpoint, so one missed or failed run self-heals. Once coverage is
more than 31 days behind, the range (with the 14-day lookback) exceeds
`--max-days 45` and the job stops; process the backlog with explicit
`--from-date`/`--to-date` chunks as described above.

Run manually first, check `data/application/openalex_sync/state.json` and the
run manifest, and monitor quota/disk. Scheduled jobs need a continuously
available host and secure local `.env`; GitHub Actions runners do not persist
this ignored store between executions. Current web-data and model artifacts
also require rights review before any public deployment. Rebuilding the TF-IDF
index updates corpus-wide IDF but does not retrain the 14-topic SVM; only the
separately gated quarterly refresh can activate a new model, and the frozen
2025-evaluated bundle is never modified. A reliable deployment also requires
persistent storage, monitoring/alerting for failed jobs and disk/quota
exhaustion, a single writer, backup/restore testing and manual resolution of
API snapshot changes. A successful scheduled job does not prove complete
OpenAlex change capture.
