# Models

| Path | What it is |
|---|---|
| `topic_placement_v2/` | The frozen topic classifier used by the app |
| `finalization_p3/topic_placement_v2` | Symbolic link to the same folder, at the path recorded in older manifests |

The bundle contains:

| File | Contents |
|---|---|
| `model.joblib` | The fitted TF-IDF + Linear SVM pipeline (Git LFS) |
| `frozen_config.json` | Model family, version, features and the open-set rejection threshold |
| `topic_catalogue.json` | The 14 OpenAlex topics the model can suggest |
| `manifest.json` | SHA-256 of every file above and of the inference code |

The pipeline was saved with scikit-learn 1.9.1. Install with
[`-c constraints.txt`](../constraints.txt) to get that version; another one may
load the file with a warning or predict differently.

The app loads the model only after these checksums pass. The bundle is never
modified. A quarterly retrain writes a new candidate under
`data/application/model_refresh/` and switches to it only if it passes the
evaluation gates; otherwise this frozen bundle stays in use. See
[docs/07_model_and_data_artifacts.md](../docs/07_model_and_data_artifacts.md)
and [docs/10_scheduled_updates.md](../docs/10_scheduled_updates.md).

Classify a draft from the command line:

```bash
openalex-package-topic-model infer --model-dir models/topic_placement_v2 \
  --title "..." --abstract "..."
```
