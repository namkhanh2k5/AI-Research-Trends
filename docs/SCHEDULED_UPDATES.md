# Scheduled application data and model candidates

The research snapshot (2020–2025), original 12,000 works, Phase 3/4 tables,
2025 final-test result, and frozen `models/topic_placement_v2/` are immutable.
These jobs operate only on the separate mutable application store and a
versioned **candidate** model directory. They do not update population trend
charts, re-open the final test, or replace the active model.

## 1. Every 14 days: bounded application sync

`openalex-sync-if-due` is intended to run from a **daily calendar timer**. It
checks the last *successful* sync timestamp and invokes the existing
`openalex-sync-application` only when at least 14 days have elapsed. A failed
attempt is retried at the next daily timer firing. The daily check also catches
up after a sleeping laptop wakes; a fixed weekday cron expression is not a
reliable 14-day interval. The underlying collector still checks each day in
order, applies the approved AI/CV subfield/type/non-retraction filter to a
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
only the last three publication dates, **not a complete 2026 backfill**. After
that, the sync covers every day from the last successful checkpoint up to the
current date, subject to the 31-day invocation guard and 3,000-work *per-day*
cap. A long outage or oversized day stops and needs a reviewed manual backfill;
the scheduler must never skip that date. This publication-date fallback is not
full OpenAlex change-data capture. See [the detailed sync contract](WEB_APPLICATION.md#optional-openalex-application-sync).

The normal Streamlit freshness warning is 48 hours; a 14-day schedule should
use `AI_TRENDS_SYNC_STALE_HOURS=360` (15 days) for the *web process* while still
monitoring failed sync jobs. This only changes the warning threshold; it does
not make the data complete or current between runs.

## 2. Every three months: evaluated model candidate

On the 15th of January/April/July/October, `openalex-refresh-model` attempts
to train a new TF-IDF + Linear SVM (`C=1`) using the checksum-verified original
2020–2023 training split plus eligible new application works **earlier** than
the most recently completed calendar quarter. That quarter is an untouched
temporal holdout. Exact Work ID, DOI and normalized-title overlaps are excluded
across train/holdout. Both sources use the original ML cohort's nonblank title,
non-boilerplate and minimum 30-word abstract rule. No 2024 development labels or 2025 final-test labels are
read. The frozen catalogue and approved baseline model are checksum-verified.
The candidate needs at least 100 new training papers, at least 100 recent
holdout papers including 70 selected-topic papers, at least three holdout
papers per each of the 14 classes, and recent closed-set macro-F1 no more
than 0.02 below the incumbent on the *same* holdout. Failing any gate raises
an error and leaves the production model untouched. Passing writes an immutable
candidate `model.joblib` plus a manifest under ignored
`data/application/model_refresh/`.

```bash
openalex-refresh-model --as-of 2027-01-15          # dry run, no training
openalex-refresh-model --as-of 2027-01-15 --execute
```

This is a **candidate refresh, not automatic deployment**. The old open-set
margin threshold may not transfer to a newly fitted SVM; a closed-set F1 check
alone cannot establish safe out-of-catalogue rejection, human semantic
correctness, or improvement for every class. Before activation, an independent
review must evaluate a newly held-out open-set cohort, set/verify a candidate
threshold, inspect per-class performance and provenance, and explicitly approve
the model. The deployed model loader continues using the frozen bundle until
that workflow exists. Quarterly training can be skipped when there are too few
new, complete, correctly labelled records; **the schedule is an attempt, not a
guarantee of a changed model every three months**. A completed candidate is
immutable; reruns for the same quarter fail rather than overwrite it.

## 3. Install the Ubuntu user timers (optional)

The checked-in units under `deploy/systemd/` use this project's current
absolute path. If your clone or `.venv` is elsewhere, edit those paths in a
copy before installing. Installing timers causes future API calls, so first
run the dry runs, validate data/index/model artifacts and confirm quota and
available disk. Units are **not installed or enabled by this repository**.
This checkout previously used a weekly `ai-research-trends-sync.timer`; the
new unit has the **same name** and replaces that schedule, rather than
installing a competing crawler. Inspect the active user unit before copying.

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd/ai-research-trends-{sync,model}.{service,timer} ~/.config/systemd/user/
systemd-analyze calendar '*-01,04,07,10-15 05:15:00'
systemctl --user daemon-reload
systemctl --user enable --now ai-research-trends-sync.timer ai-research-trends-model.timer
systemctl --user list-timers 'ai-research-trends-*'
journalctl --user -u ai-research-trends-sync.service -u ai-research-trends-model.service
```

The user timer runs only while the user manager is active; `Persistent=true`
causes a missed calendar event to run after the timer is reactivated. If this
is a laptop logged out for weeks, inspect backlog manually before enabling
the timer. The sync job runs first at 03:15 and the model job at 05:15 on the
quarterly date, but the latter **checks** that the preceding quarter was fully
covered; ordering alone is not a guarantee. Monitor logs, API quota, storage,
and incomplete manifests. Do not use ephemeral CI runners for these mutable
local datasets.
