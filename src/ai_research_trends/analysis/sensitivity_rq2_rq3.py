"""Check whether the RQ2 and RQ3 conclusions hold for articles and preprints separately.

The RQ2–RQ3 analysis pools all 12,000 sampled works, but the work types differ a lot:
preprints are 22% of the sample, none of them has FWCI, and 2,506 of the 3,559 Green Open
Access works are preprints. This module reruns the main estimates for articles only and for
preprints only, and reports for each one whether its direction matches the pooled result.

* RQ2: citation skew, the age–citation correlation, and a citation gap for each OpenAlex
  topic group and for subfield 1707 (computer vision) against 1702 (AI), adjusted for
  publication year, subfield and (in the pooled run) work type.
* RQ3: the open-versus-closed contrast and the six-status model of
  ``open_access_analysis.oa_models``, refitted inside each work type.

Every model is OLS on ``ln(1 + citations)`` with HC3 standard errors, as in RQ3. The pooled
six-status run reproduces the published ``adjusted_status_year`` coefficients. Reviews (57
works) are too few for their own run and stay in the pooled one. Retracted works cannot be
added: the sample query excluded them, so ``is_retracted`` is false for all 12,000 works.

This check was added after the main analysis; it is a robustness check, not a prespecified
test. Run ``openalex-sensitivity-rq2-rq3`` from the repository root.
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402

from ai_research_trends.analysis.open_access_analysis import OA_ORDER  # noqa: E402
from ai_research_trends.analysis.statistical_tests import benjamini_hochberg, ols_hc3  # noqa: E402

PROCESSED = Path("data/processed/openalex_stratified/stratified_20261019T155909Z")
OUTPUT = Path("reports/research/2_rq1-rq4_landscape")
SCENARIOS = {"all": "All works", "article": "Articles only", "preprint": "Preprints only"}
MIN_GROUP = 30  # fewer works than this and a group gets no coefficient of its own
YEARS = range(2021, 2026)  # 2020 is the reference year
SUBFIELD_TERM = "subfield_1707"
COLUMNS = ["work_id", "publication_year", "work_type", "cited_by_count", "log1p_citations",
           "publication_age_years", "is_oa", "oa_status", "primary_subfield_id", "is_retracted"]


def label(term: str) -> str:
    if term == SUBFIELD_TERM:
        return "Subfield 1707 (CV) vs 1702 (AI)"
    if term == "oa_open":
        return "Any OA vs closed (unadjusted)"
    if term.startswith("oa_"):
        return f"{term[3:].capitalize()} vs closed"
    return term.replace("_", " ").capitalize().replace(" ai", " AI")


def direction(low: float, high: float) -> str:
    """Sign of an estimate whose 95% interval excludes zero; otherwise unclear."""
    if math.isnan(low) or math.isnan(high):
        return "too few"
    if low > 0:
        return "positive"
    if high < 0:
        return "negative"
    return "unclear"


def subset(works: pd.DataFrame, scenario: str) -> pd.DataFrame:
    return works if scenario == "all" else works.loc[works.work_type.eq(scenario)]


def controls(frame: pd.DataFrame, *, subfield: bool = True) -> dict[str, np.ndarray]:
    """Year dummies, work-type dummies when the frame mixes types, and the subfield dummy."""
    columns = {f"year_{year}": (frame.publication_year == year).to_numpy(dtype=float) for year in YEARS}
    if frame.work_type.nunique() > 1:
        for kind in ("preprint", "review"):
            if (frame.work_type == kind).any():
                columns[f"type_{kind}"] = (frame.work_type == kind).to_numpy(dtype=float)
    if subfield:
        columns[SUBFIELD_TERM] = (frame.primary_subfield_id == "1707").to_numpy(dtype=float)
    return columns


def fit(frame: pd.DataFrame, exposures: dict[str, np.ndarray], extra: dict[str, np.ndarray]):
    columns = {**exposures, **extra}
    x = np.column_stack([np.ones(len(frame)), *columns.values()])
    return ols_hc3(frame.log1p_citations.to_numpy(dtype=float), x, ["intercept", *columns])


def row(section: str, scenario: str, measure: str, term: str, n: int, **values) -> dict:
    base = {"section": section, "scenario": scenario, "measure": measure, "term": term,
            "label": label(term), "n": n, "n_exposed": math.nan, "estimate": math.nan,
            "ci_low": math.nan, "ci_high": math.nan, "p_value": math.nan, "q_value": math.nan}
    return {**base, **values}


def coefficient(fitted, term: str) -> dict:
    index = fitted.terms.index(term)
    return {"estimate": float(fitted.coefficients[index]), "ci_low": float(fitted.ci_low[index]),
            "ci_high": float(fitted.ci_high[index]), "p_value": float(fitted.p_values[index])}


def rq2(frame: pd.DataFrame, groups: dict[str, set[str]], scenario: str) -> list[dict]:
    cited = frame.cited_by_count
    rows = [row("RQ2", scenario, "mean_citations", "citations", len(frame), estimate=float(cited.mean())),
            row("RQ2", scenario, "median_citations", "citations", len(frame), estimate=float(cited.median())),
            row("RQ2", scenario, "zero_citation_percent", "citations", len(frame),
                estimate=float(100 * (cited == 0).mean()))]
    paired = frame[["publication_age_years", "cited_by_count"]].dropna()
    rho = stats.spearmanr(paired.publication_age_years, paired.cited_by_count)
    rows.append(row("RQ2", scenario, "age_citation_spearman", "publication_age_years", len(paired),
                    estimate=float(rho.statistic), p_value=float(rho.pvalue)))
    for group, members in groups.items():
        exposed = frame.work_id.isin(members).to_numpy(dtype=float)
        n_exposed = int(exposed.sum())
        values = {}
        if MIN_GROUP <= n_exposed <= len(frame) - MIN_GROUP:
            values = coefficient(fit(frame, {group: exposed}, controls(frame)), group)
        rows.append(row("RQ2", scenario, "adjusted_citation_gap", group, len(frame),
                        n_exposed=n_exposed, **values))
    is_cv = (frame.primary_subfield_id == "1707").to_numpy(dtype=float)
    values = coefficient(fit(frame, {SUBFIELD_TERM: is_cv}, controls(frame, subfield=False)), SUBFIELD_TERM)
    rows.append(row("RQ2", scenario, "adjusted_citation_gap", SUBFIELD_TERM, len(frame),
                    n_exposed=int(is_cv.sum()), **values))
    return rows


def rq3(frame: pd.DataFrame, scenario: str) -> list[dict]:
    rows = []
    binary = frame.dropna(subset=["is_oa", "log1p_citations"])
    is_open = binary.is_oa.astype(bool).to_numpy(dtype=float)
    unadjusted = fit(binary, {"oa_open": is_open}, {})
    rows.append(row("RQ3", scenario, "open_vs_closed", "oa_open", len(binary),
                    n_exposed=int(is_open.sum()), **coefficient(unadjusted, "oa_open")))
    observed = frame.dropna(subset=["oa_status", "log1p_citations", "publication_year",
                                    "work_type", "primary_subfield_id"])
    counts = observed.oa_status.value_counts()
    kept = [status for status in OA_ORDER if counts.get(status, 0) >= MIN_GROUP]
    if "closed" not in kept:
        raise ValueError(f"{scenario}: fewer than {MIN_GROUP} closed works; no reference group")
    model_frame = observed.loc[observed.oa_status.isin(kept)]
    exposures = {f"oa_{status}": (model_frame.oa_status == status).to_numpy(dtype=float)
                 for status in kept if status != "closed"}
    fitted = fit(model_frame, exposures, controls(model_frame))
    estimates = {term: coefficient(fitted, term) for term in exposures}
    q_values = dict(zip(estimates, benjamini_hochberg([e["p_value"] for e in estimates.values()]), strict=True))
    for status in OA_ORDER:
        if status == "closed":
            continue
        term = f"oa_{status}"
        values = {**estimates[term], "q_value": float(q_values[term])} if term in estimates else {}
        rows.append(row("RQ3", scenario, "status_vs_closed", term, len(model_frame),
                        n_exposed=int(counts.get(status, 0)), **values))
    return rows


def load_inputs(root: Path) -> dict[str, pd.DataFrame]:
    processed = root / PROCESSED
    return {"works": pd.read_parquet(processed / "works.parquet", columns=COLUMNS),
            "categories": pd.read_parquet(processed / "category_membership.parquet")}


def analyse(inputs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    works = inputs["works"]
    if works.work_id.duplicated().any():
        raise ValueError("Sensitivity analysis requires one row per work")
    native = inputs["categories"]
    native = native.loc[native.analytical_layer.eq("openalex_native")]
    groups = {name: set(part.work_id) for name, part in native.groupby("category")}
    rows = []
    for scenario in SCENARIOS:
        frame = subset(works, scenario)
        rows += rq2(frame, groups, scenario) + rq3(frame, scenario)
    table = pd.DataFrame(rows)
    table["direction"] = [direction(low, high) if measure in {"adjusted_citation_gap", "open_vs_closed",
                                                              "status_vs_closed"} else ""
                          for measure, low, high in zip(table.measure, table.ci_low, table.ci_high)]
    spearman = table.measure.eq("age_citation_spearman")
    table.loc[spearman, "direction"] = [
        ("positive" if rho > 0 else "negative") if p < 0.05 else "unclear"
        for rho, p in zip(table.loc[spearman, "estimate"], table.loc[spearman, "p_value"])]
    pooled = table.loc[table.scenario.eq("all")].set_index(["measure", "term"]).direction
    table["matches_all"] = [
        "" if scenario == "all" or not pooled.get((measure, term)) or found == "too few"
        else ("yes" if found == pooled[(measure, term)] else "no")
        for scenario, measure, term, found in zip(table.scenario, table.measure, table.term, table.direction)]
    table.attrs["retracted_in_sample"] = int(works.is_retracted.sum())
    table.attrs["reviews"] = int(works.work_type.eq("review").sum())
    return table


def _interval(found: pd.Series) -> str:
    if math.isnan(found.estimate):
        return f"too few ({int(found.n_exposed)})"
    mark = {"positive": "+", "negative": "−", "unclear": "0"}[found.direction]
    return f"{found.estimate:+.3f} [{found.ci_low:+.3f}; {found.ci_high:+.3f}] {mark}"


def _wide(table: pd.DataFrame, measures: set[str]) -> list[str]:
    part = table.loc[table.measure.isin(measures)]
    lines = []
    for term in dict.fromkeys(part.term):
        cells = [_interval(part.loc[part.term.eq(term) & part.scenario.eq(s)].iloc[0]) for s in SCENARIOS]
        lines.append(f"| {label(term)} | " + " | ".join(cells) + " |")
    return lines


def figure(table: pd.DataFrame, path: Path) -> None:
    colours = {"all": "#257de0", "article": "#f47230", "preprint": "#00b894"}
    markers = {"all": "o", "article": "s", "preprint": "^"}
    panels = [("RQ2: citation gap by topic group\n(adjusted for year, subfield, work type)", {"adjusted_citation_gap"}),
              ("RQ3: Open Access vs closed\n(six-status model; top row unadjusted)", {"open_vs_closed", "status_vs_closed"})]
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.4))
    for ax, (title, measures) in zip(axes, panels):
        part = table.loc[table.measure.isin(measures)]
        terms = list(dict.fromkeys(part.term))[::-1]
        for offset, scenario in zip((0.22, 0.0, -0.22), SCENARIOS):
            rows = part.loc[part.scenario.eq(scenario)].set_index("term").reindex(terms)
            y = np.arange(len(terms)) + offset
            ok = rows.estimate.notna().to_numpy()
            ax.errorbar(rows.estimate[ok], y[ok],
                        xerr=[(rows.estimate - rows.ci_low)[ok], (rows.ci_high - rows.estimate)[ok]],
                        fmt=markers[scenario], color=colours[scenario], ecolor=colours[scenario],
                        elinewidth=2, markersize=6, capsize=0, label=SCENARIOS[scenario])
        ax.axvline(0, color="#94a3b8", linewidth=1)
        ax.set_yticks(np.arange(len(terms)), [label(term) for term in terms], fontsize=9)
        ax.set_xlabel("β on ln(1 + citations), 95% interval", fontsize=9)
        ax.set_title(title, fontsize=10, loc="left")
        ax.grid(axis="x", color="#e5e7eb")
        ax.spines[["top", "right"]].set_visible(False)
    handles, names = axes[0].get_legend_handles_labels()
    fig.legend(handles, names, loc="lower center", ncol=3, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def report(table: pd.DataFrame, figure_name: str) -> str:
    directional = table.loc[table.matches_all.isin(["yes", "no"])]
    summary = []
    for scenario in ("article", "preprint"):
        part = directional.loc[directional.scenario.eq(scenario)]
        changed = part.loc[part.matches_all.eq("no")]
        flips = [row for row in changed.itertuples() if reversed_sign(_pooled(table, row), row.direction)]
        listed = "; ".join(f"{row.label} ({_pooled(table, row)} → {row.direction})" for row in changed.itertuples())
        summary.append(f"- **{SCENARIOS[scenario]}:** {int(part.matches_all.eq('yes').sum())} of {len(part)} "
                       f"directional results keep the pooled direction; {len(flips)} reverse{'s' if len(flips) == 1 else ''} it."
                       + (f" Changed: {listed}." if listed else ""))
    describe = table.loc[table.measure.isin({"mean_citations", "median_citations", "zero_citation_percent",
                                             "age_citation_spearman"})].pivot(index="scenario", columns="measure")
    skewed = all(describe.loc[s, ("estimate", "mean_citations")] > describe.loc[s, ("estimate", "median_citations")]
                 for s in SCENARIOS)
    lines = [
        "# Sensitivity of RQ2 and RQ3 to work type",
        "",
        "The [RQ1–RQ4 analysis](analysis_report.md) pools articles, preprints and reviews. Preprints are 22%",
        "of the sample, none has FWCI, and most Green Open Access works are preprints, so a pooled result",
        "could come from the mix of work types rather than from the topic or OA status. This report reruns",
        "the main RQ2 and RQ3 estimates for articles only and for preprints only and checks whether each",
        "keeps the direction it has in the pooled data. Regenerate with `openalex-sensitivity-rq2-rq3`.",
        "",
        "This check was added after the main analysis. It tests robustness; it is not a prespecified test.",
        "",
        "## Result",
        "",
        *summary,
        "",
        "A direction is *positive* or *negative* when the 95% interval excludes zero and *unclear* otherwise.",
        "Most changes are between a clear sign and *unclear*; a reversal means the sign itself flips.",
        "",
        "What this means for the conclusions:",
        "",
        "- **RQ2, citation skew and age.** Both hold in each work type: the mean stays above the median and",
        "  older works have more citations (Spearman ρ above zero for every work type).",
        "- **RQ2, topic groups.** Explainable AI, multimodal applications and reinforcement learning are",
        "  cited more than other works of the same type in articles and in preprints. Computer vision is",
        f"  higher among articles ({_say(table, 'article', 'computer_vision')}) but not clearly among preprints.",
        "  NLP shows no gap in the pooled data because the two types go opposite ways: lower among",
        f"  articles ({_say(table, 'article', 'natural_language_processing')}), higher among preprints",
        f"  ({_say(table, 'preprint', 'natural_language_processing')}). The subfield gap stays small in every column.",
        "- **RQ3, adjusted model.** Gold and Green stay above closed among articles (Gold",
        f"  {_say(table, 'article', 'oa_gold')}, Green {_say(table, 'article', 'oa_green')}); Diamond and",
        "  Bronze stay below, and the small Hybrid gap becomes unclear. Among preprints Green stays above",
        "  closed; Gold is unclear because only a few preprints are closed access.",
        "- **RQ3, raw contrast.** Any OA versus closed is negative in the pooled data",
        f"  ({_say(table, 'all', 'oa_open')}) and among articles, but positive among preprints",
        f"  ({_say(table, 'preprint', 'oa_open')}). This supports the published reading that the pooled",
        "  raw sign mixes work types (most Green OA works are preprints, which have fewer citations); it",
        "  is still no causal OA effect.",
        "",
        "## RQ2 — citations",
        "",
        "| Works | n | Mean citations | Median | Zero citations | Age–citation Spearman ρ |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for scenario, name in SCENARIOS.items():
        values = describe.loc[scenario, "estimate"]
        lines.append(f"| {name} | {int(describe.loc[scenario, ('n', 'mean_citations')]):,} | "
                     f"{values.mean_citations:.2f} | {values.median_citations:.0f} | "
                     f"{values.zero_citation_percent:.1f}% | {values.age_citation_spearman:+.3f} "
                     f"(p = {describe.loc[scenario, ('p_value', 'age_citation_spearman')]:.1e}) |")
    lines += [
        "",
        ("The mean is above the median in every group, so citations stay right-skewed after the split."
         if skewed else "In at least one group the mean is not above the median; see the table."),
        "",
        "Citation gap of each OpenAlex topic group against the other sampled works of the same type,",
        "adjusted for publication year, subfield and (pooled only) work type. Groups overlap; a work can",
        "belong to several. Mark: + higher, − lower, 0 unclear.",
        "",
        "| Group | All works | Articles only | Preprints only |",
        "|---|---:|---:|---:|",
        *_wide(table, {"adjusted_citation_gap"}),
        "",
        "## RQ3 — Open Access",
        "",
        "Same six-status model as the published `adjusted_status_year` (year, subfield and work-type",
        "controls, closed reference, HC3), refitted inside each work type. The *All works* column",
        "reproduces the published coefficients. A status with fewer than "
        f"{MIN_GROUP} works in a column gets no coefficient and its works leave that model.",
        "",
        "| Contrast | All works | Articles only | Preprints only |",
        "|---|---:|---:|---:|",
        *_wide(table, {"open_vs_closed", "status_vs_closed"}),
        "",
    ]
    closed = table.loc[table.measure.eq("status_vs_closed") & table.scenario.eq("preprint")]
    closed_n = int(closed.n.iloc[0] - closed.n_exposed.where(closed.estimate.notna(), 0).sum())
    lines += [
        f"Only {closed_n} preprints are closed access, so every OA contrast inside preprints rests on a",
        "small reference group and has a wide interval.",
        "",
        f"![Coefficients by work type]({figure_name})",
        "",
        "## How to read this",
        "",
        "- Coefficients are on `ln(1 + citations)`; `exp(β) − 1` is a relative change in the conditional",
        "  geometric mean of 1 + citations, not in raw citations. All associations are observational.",
        "- Within one work type the type controls drop out; year and subfield controls stay.",
        f"- Reviews ({table.attrs.get('reviews', 57)} works) are too few for their own column; they are in *All works*.",
        "- Retracted works could not be added. The sample query excluded them "
        f"({table.attrs.get('retracted_in_sample', 0)} of 12,000 sampled",
        "  works are retracted). In the population they are 5,332 of 942,825 works (0.57%), so adding",
        "  them in proportion would change about 68 sampled works.",
        "",
    ]
    return "\n".join(lines)


def reversed_sign(pooled: str, found: str) -> bool:
    return {pooled, found} == {"positive", "negative"}


def _say(table: pd.DataFrame, scenario: str, term: str) -> str:
    found = table.loc[table.scenario.eq(scenario) & table.term.eq(term) & table.estimate.notna()
                      & ~table.measure.isin({"mean_citations", "median_citations", "zero_citation_percent"})]
    if found.empty:
        return "not estimated"
    found = found.iloc[0]
    return f"{found.estimate:+.3f} [{found.ci_low:+.3f}; {found.ci_high:+.3f}]"


def _pooled(table: pd.DataFrame, found) -> str:
    match = table.loc[table.scenario.eq("all") & table.measure.eq(found.measure) & table.term.eq(found.term)]
    return str(match.direction.iloc[0])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."), help="Repository root")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="Report folder, relative to the root")
    args = parser.parse_args(argv)
    table = analyse(load_inputs(args.root))
    output = args.root / args.output
    (output / "figures").mkdir(parents=True, exist_ok=True)
    table.to_csv(output / "sensitivity_rq2_rq3.csv", index=False, float_format="%.6g")
    figure(table, output / "figures" / "sensitivity_rq2_rq3.png")
    (output / "sensitivity_rq2_rq3.md").write_text(report(table, "figures/sensitivity_rq2_rq3.png"))
    checked = table.matches_all.isin(["yes", "no"])
    print(f"{int(table.matches_all.eq('yes').sum())}/{int(checked.sum())} split results keep the pooled "
          f"direction; wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
