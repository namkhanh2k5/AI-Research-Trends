"""Automatic quality measures for the paper-discovery search; no human relevance labels.

Two questions, both answered from the 12,000-work sample itself:

* **Known item.** A visitor types the title of a paper they know. Is that paper
  first? Reported as Hit@1, Hit@10 and mean reciprocal rank over the top 20.
* **Same topic.** A visitor pastes a title and abstract. Do the ten results share
  the query paper's OpenAlex primary topic? Reported as Precision@10, next to the
  precision a random pick of papers would get (the topic's share of the index).

The topic label is OpenAlex's machine-assigned silver label, so Precision@10
measures topic coherence, not whether a researcher would find the papers useful.
Run ``openalex-evaluate-search`` from the repository root after building the index.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from ai_research_trends.web.paper_discovery import DEFAULT_WORKS

OUTPUT = Path("reports/web_app")
SEED = 20251019
QUERIES = 500
Search = Callable[..., dict]


def reciprocal_rank(work_ids: list[str], target: str) -> float:
    return next((1 / rank for rank, work_id in enumerate(work_ids, 1) if work_id == target), 0.0)


def topic_precision(result_topics: list[str | None], topic: str) -> float | None:
    """Share of results with the query's topic; None when the search returned nothing."""
    if not result_topics:
        return None
    return sum(found == topic for found in result_topics) / len(result_topics)


def usable(title: object, abstract: object) -> bool:
    """The same minimum the search itself enforces, so no query is rejected."""
    if not isinstance(title, str) or not isinstance(abstract, str):
        return False
    title, abstract = " ".join(title.split()), " ".join(abstract.split())
    return (len(title.split()) >= 5 and len(title) >= 20 and len(abstract) >= 50
            and len(abstract.split()) >= 8 and len(title) <= 500 and len(abstract) <= 20000)


def evaluate(search: Search, queries: pd.DataFrame, prevalence: pd.Series, searchable: int) -> dict:
    """Run both tests over ``queries`` (work_id, title, abstract, primary_topic_id).

    ``prevalence`` counts default-searchable papers per primary topic; ``searchable``
    is their total, so a random pick of other papers has precision
    ``(prevalence[topic] - 1) / (searchable - 1)`` for a query from that topic.
    """
    ranks, hits1, hits10, precisions, baselines, latencies = [], 0, 0, [], [], []
    for query in queries.itertuples():
        known = search(query.title, top_k=20)
        found = [item["work_id"] for item in known["items"]]
        rank = reciprocal_rank(found, query.work_id)
        ranks.append(rank)
        hits1 += rank == 1
        hits10 += query.work_id in found[:10]
        latencies.append(known["latency_ms"])
        if not isinstance(query.primary_topic_id, str):
            continue
        similar = search(query.title, query.abstract, top_k=10, exclude_work_id=query.work_id)
        precision = topic_precision([item["primary_topic_id"] for item in similar["items"]], query.primary_topic_id)
        if precision is None:
            continue
        precisions.append(precision)
        baselines.append((prevalence.get(query.primary_topic_id, 1) - 1) / (searchable - 1))
    n = len(queries)
    precision, baseline = float(np.mean(precisions)), float(np.mean(baselines))
    return {
        "queries": n,
        "known_item": {"hit_at_1": hits1 / n, "hit_at_10": hits10 / n, "mrr_at_20": float(np.mean(ranks))},
        "same_topic": {
            "queries": len(precisions), "precision_at_10": precision, "random_baseline": baseline,
            "lift": precision / baseline if baseline else None,
            "share_above_baseline": float(np.mean(np.array(precisions) > np.array(baselines))),
        },
        "median_latency_ms": statistics.median(latencies),
    }


def report(result: dict, skipped: int) -> str:
    known, topic = result["known_item"], result["same_topic"]
    return "\n".join([
        "# Paper-discovery search quality (automatic measures)",
        "",
        f"{result['queries']} papers were drawn at random (seed {SEED}) from the searchable part of the",
        "12,000-work sample and used as queries. Regenerate with `openalex-evaluate-search`. No",
        "OpenAlex request is made and no person judged relevance; both measures use the sample itself.",
        f"{skipped} drawn papers were replaced because their title or abstract is below the search's",
        "minimum length.",
        "",
        "| Test | Measure | Value |",
        "|---|---|---:|",
        f"| Known item: search by the paper's title | Hit@1 | {100 * known['hit_at_1']:.1f}% |",
        f"| | Hit@10 | {100 * known['hit_at_10']:.1f}% |",
        f"| | Mean reciprocal rank (top 20) | {known['mrr_at_20']:.3f} |",
        f"| Same topic: search by title and abstract, the paper itself excluded | Precision@10 | {100 * topic['precision_at_10']:.1f}% |",
        f"| | Random pick of papers | {100 * topic['random_baseline']:.1f}% |",
        f"| | Ratio to random | {topic['lift']:.1f}× |",
        f"| | Queries above random | {100 * topic['share_above_baseline']:.1f}% |",
        f"| Speed | Median search time | {result['median_latency_ms']:.0f} ms |",
        "",
        "## How to read this",
        "",
        "- **Known item** checks that a visitor who knows a paper's title finds that paper. Titles",
        "  are weighted twice in the index, so this is mostly a check that the index and the text",
        "  cleaning work; misses come from short or generic titles that other papers share.",
        "- **Same topic** counts how many of the ten results share the query paper's OpenAlex primary",
        "  topic. That label is machine-assigned and each paper has only one, so a useful result from",
        "  a neighbouring topic counts as a miss. The measure shows topic coherence well above",
        "  chance; it does not show that a researcher would find the papers relevant.",
        "- Precision@K, Recall@K and nDCG against human relevance judgements are still not measured.",
        "  Results are ranked by text similarity only; citations never affect the order.",
        "",
    ])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--queries", type=int, default=QUERIES)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    from ai_research_trends.web.service import load_discovery

    discovery = load_discovery()
    papers = discovery.papers
    searchable = papers[papers.text_status.eq("title_and_abstract")]
    works = pd.read_parquet(DEFAULT_WORKS, columns=["work_id", "title", "abstract"])
    pool = searchable[["work_id", "primary_topic_id"]].merge(works, on="work_id")
    pool = pool.sample(frac=1, random_state=SEED).reset_index(drop=True)
    ok = pool.apply(lambda row: usable(row.title, row.abstract), axis=1)
    queries = pool[ok].head(args.queries)
    skipped = int((~ok.loc[: queries.index[-1]]).sum()) if len(queries) else int((~ok).sum())
    result = evaluate(discovery.search, queries, searchable.primary_topic_id.value_counts(), len(searchable))
    result["seed"], result["skipped"] = SEED, skipped
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "search_quality_evaluation.json").write_text(json.dumps(result, indent=2) + "\n")
    (args.output / "search_quality_evaluation.md").write_text(report(result, skipped))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
