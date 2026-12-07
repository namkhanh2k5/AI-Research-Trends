# Configuration

| File | Purpose |
|---|---|
| `topics.yaml` | The study definition: date range, work types, subfields 1702/1707, sampling seed and the OpenAlex topics used as RQ1 lenses |
| `application.yaml` | Where the app finds its data package, model bundle and paper-search index, and when to warn that the sync is stale. **The only file to edit for the app.** |
| `phase6b_catalogue.yaml`, `phase6b_topic_metadata.csv` | The candidate topic catalogues of the RQ6 validation, with OpenAlex topic descriptions; `catalogue_b` is the 14-topic catalogue used by the classifier |
| `finalization_p3_frozen_evaluation.yaml` | The frozen model settings, fixed before the 2025 test |
| `final_test_2025_amendment.yaml` | The approved decision of 2026-11-20 to run the 2025 test once without human review |
| `historical/` | Settings of earlier stages, kept byte-for-byte: extra-data collection, integration and the first five-topic catalogue |

The three files at the top level that point into `historical/`
(`finalization_phase1_collection.yaml`, `finalization_phase2_integration.yaml`,
`phase6_topic_catalogue.yaml`) are symbolic links kept for old manifests.

Apart from `application.yaml`, these files are recorded by checksum in data
manifests. Changing them makes stored results fail verification, so treat them
as read-only.
