# Scheduled application data and model candidates

The research snapshot (2020–2025), original 12,000 works, Phase 3/4 tables,
2025 final-test result, and frozen `models/topic_placement_v2/` are immutable.
These jobs operate only on the separate mutable application store and a
versioned quarterly model directory. They do not update population trend
charts or re-open the final test. When a new model passes the gates below,
the website switches to it through an atomic local pointer; the original
frozen bundle remains available as fallback.

## 1. Every 14 days: bounded application sync

`openalex-sync-if-due` is intended to run from a **daily calendar timer**. It
reads the latest covered publication date (`window_end` in the sync
`state.json`) and invokes the existing `openalex-sync-application` once that
date is 14 or more days before today (UTC). Because the check follows coverage
rather than the time of the last successful window, a run that commits some
windows and then fails is retried at the next daily timer firing, and the
cadence stays at 14 days even though each run finishes a few minutes after the
timer fires. The daily check also catches up after a sleeping laptop wakes; a
fixed weekday cron expression is not a reliable 14-day interval. The underlying collector counts each day, groups
consecutive days into windows of about 20,000 works and syncs them in date
order, so a 14-day run usually rebuilds the index once rather than once per
day. It applies the approved AI/CV subfield/type/non-retraction filter to a
separate 2026+ application window, verifies cursor checkpoints, preserves raw
pages, and atomically publishes the new application index only on success.

```bash
python -m pip install -e ".[dev,web]"
openalex-sync-if-due --interval-days 14           # no API call
openalex-sync-if-due --interval-days 14 --execute # requires ignored .env key
```

Prerequisites are `OPENALEX_API_KEY` in the ignored `.env`, restored original
Parquet and web artifacts, a verified original Paper Discovery index, sufficient
quota and persistent disk. On the first run the default lookback initializes
only the last 14 publication dates, **not a complete 2026 backfill**. After
that, each run re-observes the last 14 covered days and then covers every day
up to the current date, subject to the 45-day invocation guard and a
3,000-work *per-day* cap. With the 14-day cadence, every date is therefore
observed at least once more about two weeks after it was first collected, which
picks up works OpenAlex indexes late.

1 January needs special handling. OpenAlex dates works that state only a year
to 1 January, so that day is very large (46,247 works for 2026-01-01) and keeps
growing all year. It gets its own cap of 60,000 works
(`--year-start-max-records`), so the first run of a new year does not stop
there. Every regular run also re-observes 1 January of the current year when
its window does not include it (`--no-rescan-year-start` turns this off). That
re-observation is kept in `pending_rescans.json`, apart from the covered date. If
it fails after the regular windows were published, the sync is no longer due, but
the next daily check still retries the pending day and nothing else.

Before anything else, a check with `--execute` looks for a run that finished but
was never published, because the process stopped between the two writes. It
verifies that run and publishes it if the store has not changed since. If the
published snapshot itself is damaged, the job exits with code 1, changes nothing
and prints the runs that could replace it; see
[snapshot states](09_web_application.md#snapshot-states).

A long outage or a day above its cap stops and needs a reviewed manual
backfill; the scheduler must never skip that date. Such a run keeps failing
visibly every day until it is fixed. This publication-date fallback is not
full OpenAlex change-data capture. See [the detailed sync contract](09_web_application.md#optional-openalex-application-sync).

`config/application.yaml` sets `sync_stale_hours: 360` (15 days) to match this
schedule. The app marks the sync overdue when either the last successful sync
or the end of the latest covered publication day is older than that, so a sync
stuck on one day is flagged even if it keeps re-scanning earlier days
successfully. `AI_TRENDS_SYNC_STALE_HOURS` overrides it for one process. This only changes the
warning threshold; it does not make the data complete or current between runs.
Still monitor failed sync jobs.

Each committed window stores a full cumulative snapshot and index, so the
service then runs `openalex-prune-application-sync --keep 2 --execute`. This
runs only after a successful check or sync, holds the sync lock, and removes
only the snapshots and indexes of completed runs older than the newest two. It
keeps the active state's files, every raw page, manifest and checkpoint, and
every incomplete run, and appends each deletion to `retention_log.jsonl`. Run
it without `--execute` to preview. See
[the storage notes](09_web_application.md#optional-openalex-application-sync).

## 2. Every three months: evaluated model and conditional auto-promotion

From the 15th of January/April/July/October, `openalex-refresh-model` attempts
to train a new TF-IDF + Linear SVM (`C=1`) using every checksum-verified
labelled 2020–2025 work of the integrated split (2020–2023 train, 2024
development and 2025 test tables) plus eligible new application works
**earlier** than the most recently completed calendar quarter. That quarter is an untouched
temporal holdout. Exact Work ID, DOI and normalized-title overlaps are excluded
across train/holdout. As in the integrated split, a training work whose title
nearly matches a holdout title (similarity ≥ 0.96) is also excluded; this
catches a preprint and its later journal version, which have different DOIs.
Application works dated 1 January of the quarter's own year are left out of
training for every quarter after the first: OpenAlex gives that date to
year-only works, whose real date may lie inside the holdout quarter. Both sources use the original ML cohort's nonblank title,
non-boilerplate and minimum 30-word abstract rule. The 2024 and 2025 tables
already served their one-off evaluation of the frozen model, so later
candidates learn from them; each candidate is judged only on the recent quarter.
The frozen catalogue and approved baseline model are checksum-verified.
The recent quarter is deterministically divided into disjoint calibration and
evaluation halves. Each half must contain at least 100 works, at least 70
selected-topic works, at least 20 outside-catalogue works, and at least three
works in each of the 14 classes. The fit set needs at least 100 new pre-quarter
training papers. Works with missing or malformed primary-topic IDs are counted
in the run manifest but excluded from both evaluation halves; they are **not**
treated as outside-catalogue negatives. The SVM decision-margin rejection threshold is calibrated
**only** on the calibration half. The lower bound of the "needs your
confirmation" band is the lower quartile of all calibration margins, the same
rule as the frozen bundle. The evaluation half must then pass all gates:
closed-set macro-F1 no more than 0.02 below the incumbent, outside false
acceptance no more than 25% and no more than 5 percentage points above the
incumbent, selected-topic acceptance at least 50%, and correctly accepted
selected-topic placement no more than 2 percentage points below the incumbent.
These are engineering guardrails, not independent semantic validation. A
failure leaves the active model unchanged and records a non-promotable,
immutable candidate for inspection.

The incumbent is the currently active model. It is the frozen original until
the first promotion, then the last promoted candidate. When a promoted model is
the incumbent, the candidate must also pass the same comparative gates against
the frozen original. Successive promotions therefore cannot each lose a little
and drift below the evaluated baseline. A corrupt active pointer stops the run
instead of training against an unknown incumbent.

Each quarter gets **one attempt**. The timer fires daily from the 15th to the
28th of the month after the quarter. Once a candidate directory or a
`skipped_<start>_<end>.json` record exists for that quarter, later firings exit
immediately. Failures are handled by type:

- **Sync not yet at the quarter end:** retryable. The command exits non-zero
  and the next daily firing tries again.
- **Data shortfall:** recorded as a skip and not retried. This includes too
  few new training works, a quarter below the support minimums, or a sync store
  whose coverage starts after the quarter start.
- **Missed quarter:** if the retry window passes with neither a candidate nor a
  skip record (the machine was off, or the sync never reached the quarter end),
  the next attempt writes `missed_<start>_<end>.json`, which includes the
  command to try that quarter by hand with `--as-of`. This record does not
  block that manual attempt.

Coverage is the contiguous run of completed sync windows that ends at the
latest covered date; a gap cuts it. The collector never backfills on its own,
but an explicit backfill does (`openalex-sync-application --backfill`, see the
[web sync guide](09_web_application.md#optional-openalex-application-sync)). This
store's backfill completed on 2026-12-08, so its coverage runs without a gap
from 2026-01-01, and 2026-Q4 is the first quarter attempted, on 2027-01-15.

```bash
openalex-refresh-model --as-of 2027-01-15          # dry run, no training
openalex-refresh-model --as-of 2027-01-15 --execute --promote-on-pass
```

`--execute` alone only writes the candidate. `--promote-on-pass` additionally
verifies its model/config/catalogue hashes, class order and website-data
manifest, then atomically replaces only
`data/application/model_refresh/active.json`. Streamlit reads this pointer on
each rerun and uses the model path as its cache key, so a newly promoted model
is loaded without changing the frozen model or restarting the website. Old
draft suggestions are cleared when the model path changes. If the active
pointer or bundle is corrupt, the website displays a warning and falls back
to the frozen model. The previous candidate remains on disk. A verified
quarterly package or skip record is never overwritten; re-attempting a quarter
requires deliberately removing it after review.

Two manual commands change only the pointer:

```bash
openalex-refresh-model --promote candidate_20261001_20261231  # activate a candidate whose gates passed
openalex-refresh-model --rollback                              # previous candidate, or the frozen model
```

`--promote` covers a candidate made without `--promote-on-pass`; it still
verifies the bundle and refuses one whose gates failed. Refresh, promotion and
rollback hold one lock (`.refresh.lock` in the model folder), so they cannot
overlap; a second command reports that the folder is busy and exits with code 1
without changing anything. `--rollback` re-activates the previously active
candidate after verifying it, or, when there is none, moves `active.json` aside
(kept as `inactive_<time>.json`) so the website uses the frozen model. A
damaged active bundle blocks neither command. Every pointer change is appended
to `activation_log.jsonl` in the model folder.

**Judged against which model.** A candidate's manifest records, as
`scored_against`, the model that was served when its gates were computed (the
active pointer's folder and manifest hash, or `null` for the frozen model).
Both automatic and manual promotion refuse a candidate whose recorded model is
no longer the one served: its gate result compared it with a different model.
Train a new candidate instead. A rollback skips this check, because it returns
to a model that was served before.

**Interrupted activation.** If the run that wrote a passed candidate stopped
before the pointer moved (power cut, killed process), the next timer firing in
the retry window finishes the job without training again. It activates the
candidate only if it was made with `--promote-on-pass`, its gates passed, it
was never served before (a rolled-back candidate stays rolled back), and its
recorded model is still served. When that model has changed, the candidate is
left alone and `stale_<candidate>.json` records why; later firings do not try
it again.

These gates cannot prove human semantic correctness, full OpenAlex coverage,
or improvement for every class. The outside group means works whose OpenAlex
primary topic is not in the 14-topic catalogue, not expert-confirmed
out-of-scope examples. Quarterly training can be skipped when there are too
few new, complete, correctly labelled records; **the schedule is an attempt,
not a guarantee of a changed model every three months**. A quarter used for
promotion is development evidence and must not be presented as an untouched
final test. Monitor the manifest and user-service logs, and use `--rollback`
if a promoted model misbehaves.

## 3. Install the Ubuntu user timers (optional)

The checked-in units under `deploy/systemd/` use `%h`, systemd's name for your
home directory. They assume the clone is at `~/Projects/AI-Research-Trends`
with its `.venv` inside, and write logs to `~/.local/state/ai-research-trends/`.
If your clone or `.venv` is elsewhere, edit `WorkingDirectory=` and every
`ExecStart*=` path in a copy before installing. Installing timers causes future
API calls, so first run the dry runs, validate data/index/model artifacts and
confirm quota and available disk. Units are **not installed or enabled by this
repository**. If an older copy of a unit is already installed, compare it
before replacing it. After pulling changes to these units, copy them again and
run `systemctl --user daemon-reload`.

```bash
mkdir -p ~/.config/systemd/user ~/.local/state/ai-research-trends
cp deploy/systemd/ai-research-trends-{sync,model}.{service,timer} deploy/systemd/ai-research-trends-web.service ~/.config/systemd/user/
systemd-analyze calendar '*-01,04,07,10-15..28 05:15:00'
systemctl --user daemon-reload
systemctl --user enable --now ai-research-trends-sync.timer ai-research-trends-model.timer
systemctl --user enable --now ai-research-trends-web.service   # optional, see below
systemctl --user list-timers 'ai-research-trends-*'
journalctl --user -u ai-research-trends-sync.service -u ai-research-trends-model.service
```

The optional `ai-research-trends-web.service` keeps the website running at
<http://127.0.0.1:8501>, restarts it after a crash, and sends no Streamlit
usage statistics. It binds to localhost only. Public hosting still needs the
rights and security review in the [deployment guide](11_deployment_guide.md).
Stop it with `systemctl --user disable --now ai-research-trends-web.service`
before running Streamlit by hand on the same port. Logs go to
`~/.local/state/ai-research-trends/{sync,model,web}.log`.

The user timer runs only while the user manager is active; `Persistent=true`
causes a missed calendar event to run after the timer is reactivated. If this
is a laptop logged out for weeks, inspect backlog manually before enabling
the timer. The sync job runs first at 03:15 and the model job at 05:15 on the
quarterly date, but the latter **checks** that the preceding quarter was fully
covered; ordering alone is not a guarantee. Monitor logs, API quota, storage,
and incomplete manifests. Do not use ephemeral CI runners for these mutable
local datasets.
