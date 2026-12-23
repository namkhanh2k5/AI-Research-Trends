"""Compare the 12,000-work sample with the population on topics it was not stratified by.

The sample was stratified by publication year only. This module asks whether the
share of works in each OpenAlex topic or topic group, estimated from the sample,
agrees with the share counted over the whole population. It uses files already
on disk and sends no OpenAlex request.

Two comparisons, each with the population side defined exactly as it was queried:

* 14 catalogue topics by **primary topic** (``topic_year_population.csv``);
* 5 OpenAlex-native topic groups by **any topic** of the work
  (``population_year_counts.parquet`` and ``category_membership.parquet``).

The sample share is the stratified estimate ``sum_y (N_y / N) * p_y`` with
variance ``sum_y (N_y / N)^2 * p_y (1 - p_y) / n_y``. That variance assumes simple
random sampling inside each year, which OpenAlex does not guarantee; a population
share outside the interval is therefore a sign of selection by OpenAlex's
``sample`` (or of index changes between query dates), not a formal test.

Run ``openalex-sample-representativeness`` from the repository root.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

PROCESSED = Path("data/processed/openalex_stratified/stratified_20261019T155909Z")
TOPIC_POPULATION = Path("data/analysis/finalization_p2_topic_population_20261101_v2/topic_year_population.csv")
CATALOGUE = Path("config/phase6b_topic_metadata.csv")
OUTPUT = Path("reports/research/1_data_collection")
POPULATION_SERIES = "study_population_primary_non_retracted"
Z = 1.959963984540054


def short_id(value: str) -> str:
    return str(value).rsplit("/", 1)[-1]


def stratified_share(sample: pd.DataFrame, population_n: pd.Series) -> tuple[float, float]:
    """Estimated population share and its standard error from per-year sample hits.

    ``sample`` has one row per year with columns ``n`` (sampled works) and ``hits``.
    ``population_n`` is the population size per year, indexed by year.
    """
    total = float(population_n.sum())
    share, variance = 0.0, 0.0
    for year, row in sample.iterrows():
        weight = population_n.loc[year] / total
        p = row.hits / row.n
        share += weight * p
        variance += weight ** 2 * p * (1 - p) / row.n
    return share, math.sqrt(variance)


def compare(hits: pd.DataFrame, population_counts: pd.DataFrame, sample_n: pd.Series,
            population_n: pd.Series, labels: dict[str, str], definition: str) -> pd.DataFrame:
    """One row per group: population share, sample estimate, 95% interval and verdict.

    ``hits`` has columns ``group``, ``year``, ``hits`` (sampled works in the group);
    ``population_counts`` has ``group``, ``year``, ``work_count``.
    """
    rows = []
    for group in sorted(population_counts.group.unique(), key=lambda g: labels.get(g, g)):
        counts = population_counts[population_counts.group.eq(group)].set_index("year").work_count
        found = hits[hits.group.eq(group)].set_index("year").hits.reindex(sample_n.index, fill_value=0)
        per_year = pd.DataFrame({"n": sample_n, "hits": found})
        estimate, se = stratified_share(per_year, population_n)
        truth = float(counts.reindex(population_n.index, fill_value=0).sum() / population_n.sum())
        low, high = estimate - Z * se, estimate + Z * se
        rows.append({
            "group": group, "label": labels.get(group, group), "definition": definition,
            "population_works": int(counts.sum()), "population_share": truth,
            "sample_works": int(found.sum()), "sample_share": estimate,
            "ci_low": max(low, 0.0), "ci_high": high,
            "difference_points": 100 * (estimate - truth),
            "within_interval": bool(low <= truth <= high),
        })
    return pd.DataFrame(rows)


def load_inputs(root: Path) -> dict[str, pd.DataFrame]:
    processed = root / PROCESSED
    return {
        "works": pd.read_parquet(processed / "works.parquet", columns=["work_id", "publication_year", "primary_topic_id"]),
        "categories": pd.read_parquet(processed / "category_membership.parquet"),
        "population": pd.read_parquet(processed / "population_year_counts.parquet"),
        "topic_population": pd.read_csv(root / TOPIC_POPULATION),
        "catalogue": pd.read_csv(root / CATALOGUE),
    }


def _comparisons(inputs: dict[str, pd.DataFrame]):
    """Sample sizes, population sizes and the two (hits, counts, labels, definition) comparisons."""
    works = inputs["works"]
    population = inputs["population"]
    population_n = population[population.series.eq(POPULATION_SERIES)].set_index("year").work_count.sort_index()
    sample_n = works.groupby("publication_year").size().reindex(population_n.index, fill_value=0)

    catalogue = inputs["catalogue"]
    topic_labels = dict(zip(catalogue.topic_id.map(short_id), catalogue.name.astype(str)))
    topic_hits = (works.assign(group=works.primary_topic_id.map(lambda v: short_id(v) if isinstance(v, str) else None))
                  .dropna(subset=["group"]).groupby(["group", "publication_year"]).size()
                  .rename("hits").reset_index().rename(columns={"publication_year": "year"}))
    topic_population = inputs["topic_population"].rename(columns={"topic_id": "group"})

    native = inputs["categories"]
    native = native[native.analytical_layer.eq("openalex_native")].merge(works, on="work_id")
    group_hits = (native.drop_duplicates(["work_id", "category"]).groupby(["category", "publication_year"]).size()
                  .rename("hits").reset_index().rename(columns={"category": "group", "publication_year": "year"}))
    suffix = "_primary_non_retracted"
    group_population = population[population.series.str.endswith(suffix) & population.series.ne(POPULATION_SERIES)]
    group_population = group_population.assign(group=group_population.series.str.removesuffix(suffix))
    group_labels = {g: g.replace("_", " ").capitalize().replace(" ai", " AI") for g in group_population.group.unique()}
    return sample_n, population_n, [
        (topic_hits, topic_population[["group", "year", "work_count"]], topic_labels, "primary topic"),
        (group_hits, group_population[["group", "year", "work_count"]], group_labels, "any topic (topic group)"),
    ]


def analyse(inputs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    sample_n, population_n, parts = _comparisons(inputs)
    return pd.concat([compare(h, c, sample_n, population_n, labels, d) for h, c, labels, d in parts],
                     ignore_index=True)


def compare_by_year(hits: pd.DataFrame, population_counts: pd.DataFrame, sample_n: pd.Series,
                    population_n: pd.Series, labels: dict[str, str], definition: str) -> pd.DataFrame:
    """One row per group and year: the year's population share against the year's sample share.

    Inside one year the sample is a single draw, so the interval is p +/- 1.96 * sqrt(p(1-p)/n).
    """
    rows = []
    for group in sorted(population_counts.group.unique(), key=lambda g: labels.get(g, g)):
        counts = population_counts[population_counts.group.eq(group)].set_index("year").work_count
        found = hits[hits.group.eq(group)].set_index("year").hits
        for year, n in sample_n.items():
            k = int(found.get(year, 0))
            p = k / n
            se = math.sqrt(p * (1 - p) / n)
            truth = float(counts.get(year, 0) / population_n.loc[year])
            low, high = p - Z * se, p + Z * se
            rows.append({
                "group": group, "label": labels.get(group, group), "definition": definition, "year": int(year),
                "population_share": truth, "sample_works": k, "sample_share": p,
                "ci_low": max(low, 0.0), "ci_high": high, "difference_points": 100 * (p - truth),
                "within_interval": bool(low <= truth <= high),
            })
    return pd.DataFrame(rows)


def analyse_by_year(inputs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    sample_n, population_n, parts = _comparisons(inputs)
    return pd.concat([compare_by_year(h, c, sample_n, population_n, labels, d) for h, c, labels, d in parts],
                     ignore_index=True)


def figure(table: pd.DataFrame, path: Path) -> None:
    ordered = table.sort_values(["definition", "population_share"])
    fig, ax = plt.subplots(figsize=(8, 7.5))
    y = range(len(ordered))
    ax.errorbar(100 * ordered.sample_share, y,
                xerr=[100 * (ordered.sample_share - ordered.ci_low), 100 * (ordered.ci_high - ordered.sample_share)],
                fmt="o", color="#2563eb", ecolor="#93c5fd", capsize=3, label="Sample estimate, 95% interval")
    ax.scatter(100 * ordered.population_share, y, marker="|", s=220, color="#dc2626", label="Population share")
    ax.set_yticks(list(y), [f"{label} ({'group' if d.startswith('any') else 'topic'})"
                            for label, d in zip(ordered.label, ordered.definition)], fontsize=8)
    ax.set_xlabel("Share of works, 2020–2025 (%)")
    ax.set_title("Sample estimate vs population share by topic")
    ax.grid(axis="x", color="#e5e7eb")
    ax.legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def report(table: pd.DataFrame, figure_name: str, by_year: pd.DataFrame) -> str:
    inside = int(table.within_interval.sum())
    worst = table.loc[table.difference_points.abs().idxmax()]
    outside = ", ".join(table.loc[~table.within_interval, "label"]) or "none"
    lines = [
        "# Sample representativeness by topic",
        "",
        "The 12,000-work sample was stratified by publication year only. This check asks whether it",
        "also reproduces the population's topic mix, which it was not designed to control. It uses",
        "the stored population counts and the processed sample; no OpenAlex request is made.",
        "Regenerate with `openalex-sample-representativeness`.",
        "",
        f"**Result:** for {inside} of {len(table)} topics and topic groups, the population share lies",
        "inside the sample's 95% interval. With this many comparisons about one miss is expected by",
        f"chance. Outside the interval: {outside}. The largest gap is {worst.label}",
        f"({worst.difference_points:+.2f} percentage points).",
        "",
        "| Topic or group | Defined by | Population share | Sample estimate [95% interval] | Gap (points) | Inside |",
        "|---|---|---:|---:|---:|:---:|",
    ]
    for row in table.itertuples():
        lines.append(
            f"| {row.label} | {row.definition} | {100 * row.population_share:.2f}% | "
            f"{100 * row.sample_share:.2f}% [{100 * row.ci_low:.2f}; {100 * row.ci_high:.2f}] | "
            f"{row.difference_points:+.2f} | {'yes' if row.within_interval else '**no**'} |")
    lines += [
        "",
        f"![Sample estimate and population share by topic]({figure_name})",
        "",
        "## Year by year",
        "",
        "The same comparison inside each year, where the sample is one draw of a fixed size. Each year has",
        "fewer works than the pooled sample, so its intervals are wider.",
        "",
        f"**Result:** {int(by_year.within_interval.sum())} of {len(by_year)} population shares lie inside the",
        f"year's 95% interval; about {0.05 * len(by_year):.1f} misses are expected by chance.",
        "",
        "| Year | Inside |",
        "|---|---:|",
    ]
    for year, part in by_year.groupby("year"):
        lines.append(f"| {year} | {int(part.within_interval.sum())} of {len(part)} |")
    lines += ["", "Outside the interval:", ""]
    for row in by_year[~by_year.within_interval].itertuples():
        lines.append(f"- {row.label}, {row.year}: sample {100 * row.sample_share:.2f}%, population "
                     f"{100 * row.population_share:.2f}% ({row.difference_points:+.2f} points)")
    lines += [
        "",
        "## How to read this",
        "",
        "- The population side is a full count from OpenAlex aggregates: 14 catalogue topics by primary",
        "  topic (queried 2026-11-01) and five OpenAlex topic groups by any topic of the work (queried",
        "  2026-10-19, the day the sample was drawn). The sample side uses the same definitions.",
        "- The interval treats each year as a simple random sample. OpenAlex's `sample` does not",
        "  guarantee that, so a population share outside the interval points to selection by the API",
        "  or to index changes between the two query dates. It is not a formal hypothesis test.",
        "- Agreement on these topics does not prove the sample is representative on other variables",
        "  (work type, subfield, Open Access, citations), whose population counts were not collected.",
        "  The nominal weights in the [collection report](collection_report.md) stay nominal.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository root")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Report folder, relative to the root")
    args = parser.parse_args(argv)
    inputs = load_inputs(args.root)
    table, by_year = analyse(inputs), analyse_by_year(inputs)
    output = args.root / args.output
    (output / "figures").mkdir(parents=True, exist_ok=True)
    table.to_csv(output / "sample_representativeness.csv", index=False, float_format="%.6f")
    by_year.to_csv(output / "sample_representativeness_by_year.csv", index=False, float_format="%.6f")
    figure(table, output / "figures" / "sample_representativeness.png")
    (output / "sample_representativeness.md").write_text(
        report(table, "figures/sample_representativeness.png", by_year))
    inside = int(table.within_interval.sum())
    print(f"{inside}/{len(table)} population shares inside the sample's 95% interval "
          f"({int(by_year.within_interval.sum())}/{len(by_year)} year by year); wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
