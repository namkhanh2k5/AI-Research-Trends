# Deployment and release guide

Current supported deployment is **local/private localhost**, not public cloud. The public repository now contains retained OpenAlex research artifacts, the web package and the frozen model through Git LFS. This publication did **not** establish metadata/abstract redistribution rights. Public hosting requires a separate rights and security review.

Release checklist:

1. Install pinned-compatible dependencies with `pip install -e ".[dev,web]"` in an isolated venv; run `pip check` and offline tests.
2. Run selective `git lfs pull` for the model, web index and original `works.parquet`, or use the checksum-verified copy command in [the artifact contract](MODEL_AND_DATA_ARTIFACTS.md) with an approved source. Verify with `openalex-build-web-data verify ...` and the model loader; `openalex-verify-final-ml ...` checks the broader experiment run, not a substitute for checking the bundle itself. Build the independent retrieval index once with `openalex-paper-discovery build` and verify it with `openalex-paper-discovery verify`; it is not automatically built at app startup.
3. Point `AI_TRENDS_WEB_DATA`, `AI_TRENDS_MODEL` and `AI_TRENDS_DISCOVERY_INDEX` to absolute local paths when appropriate. Use a read-only service account, keep files outside a web-accessible static directory, bind `127.0.0.1` unless a reviewed reverse proxy/authentication is added.
4. Run `streamlit run dashboard/app.py --server.address 127.0.0.1 --server.port 8501`, or install the localhost-only `deploy/systemd/ai-research-trends-web.service` to keep it running (see [scheduled updates](SCHEDULED_UPDATES.md)). Check health endpoint and all six pages.
5. Confirm the public UI labels data scope, states that metrics measure agreement with OpenAlex silver labels, and shows the single 2025 hold-out result. Historical reports may still describe the 2025 test as sealed at their original snapshot. Confirm no secret or `.env` is staged for Git.
6. For a future cloud deployment, document artifact licensing, secure storage, authentication/rate limits, resource budget, reproducible build and a rollback before switching from local/private status.

The site is **not deployed to a public URL** by this phase. GitHub source availability is not equivalent to a running app. The implementation uses no OpenAlex requests at browse/inference time. Only the optional local scheduled jobs in [SCHEDULED_UPDATES.md](SCHEDULED_UPDATES.md) refresh the application index every 14 days and may promote a gated quarterly model; the research snapshot and the frozen model never change.

Chrome E2E tests target desktop/laptop at 1440 × 900 and 1280 × 800. They do not establish production security, hosting rights, accessibility conformance or real-user usefulness. CI downloads retained LFS artifacts for offline tests, but does not run the opt-in Chrome walkthrough. A local demo can be ready while public deployment remains blocked by rights and security review.
