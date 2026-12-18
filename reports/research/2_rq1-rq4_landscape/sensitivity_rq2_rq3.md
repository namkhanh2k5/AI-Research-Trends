# Sensitivity of RQ2 and RQ3 to work type

The [RQ1–RQ4 analysis](analysis_report.md) pools articles, preprints and reviews. Preprints are 22%
of the sample, none has FWCI, and most Green Open Access works are preprints, so a pooled result
could come from the mix of work types rather than from the topic or OA status. This report reruns
the main RQ2 and RQ3 estimates for articles only and for preprints only and checks whether each
keeps the direction it has in the pooled data. Regenerate with `openalex-sensitivity-rq2-rq3`.

This check was added after the main analysis. It tests robustness; it is not a prespecified test.

## Result

- **Articles only:** 10 of 13 directional results keep the pooled direction; 0 reverse it. Changed: Natural language processing (unclear → negative); Subfield 1707 (CV) vs 1702 (AI) (unclear → positive); Hybrid vs closed (positive → unclear).
- **Preprints only:** 6 of 10 directional results keep the pooled direction; 1 reverses it. Changed: Computer vision (positive → unclear); Natural language processing (unclear → positive); Any OA vs closed (unadjusted) (negative → positive); Gold vs closed (positive → unclear).

A direction is *positive* or *negative* when the 95% interval excludes zero and *unclear* otherwise.
Most changes are between a clear sign and *unclear*; a reversal means the sign itself flips.

What this means for the conclusions:

- **RQ2, citation skew and age.** Both hold in each work type: the mean stays above the median and
  older works have more citations (Spearman ρ above zero for every work type).
- **RQ2, topic groups.** Explainable AI, multimodal applications and reinforcement learning are
  cited more than other works of the same type in articles and in preprints. Computer vision is
  higher among articles (+0.301 [+0.220; +0.381]) but not clearly among preprints.
  NLP shows no gap in the pooled data because the two types go opposite ways: lower among
  articles (-0.110 [-0.216; -0.005]), higher among preprints
  (+0.203 [+0.114; +0.292]). The subfield gap stays small in every column.
- **RQ3, adjusted model.** Gold and Green stay above closed among articles (Gold
  +0.473 [+0.404; +0.543], Green +0.116 [+0.015; +0.217]); Diamond and
  Bronze stay below, and the small Hybrid gap becomes unclear. Among preprints Green stays above
  closed; Gold is unclear because only a few preprints are closed access.
- **RQ3, raw contrast.** Any OA versus closed is negative in the pooled data
  (-0.330 [-0.384; -0.277]) and among articles, but positive among preprints
  (+0.366 [+0.152; +0.580]). This supports the published reading that the pooled
  raw sign mixes work types (most Green OA works are preprints, which have fewer citations); it
  is still no causal OA effect.

## RQ2 — citations

| Works | n | Mean citations | Median | Zero citations | Age–citation Spearman ρ |
|---|---:|---:|---:|---:|---:|
| All works | 12,000 | 11.24 | 2 | 37.8% | +0.297 (p = 2.0e-242) |
| Articles only | 9,265 | 12.77 | 2 | 31.9% | +0.243 (p = 1.7e-124) |
| Preprints only | 2,678 | 5.47 | 0 | 58.3% | +0.508 (p = 1.2e-175) |

The mean is above the median in every group, so citations stay right-skewed after the split.

Citation gap of each OpenAlex topic group against the other sampled works of the same type,
adjusted for publication year, subfield and (pooled only) work type. Groups overlap; a work can
belong to several. Mark: + higher, − lower, 0 unclear.

| Group | All works | Articles only | Preprints only |
|---|---:|---:|---:|
| Computer vision | +0.249 [+0.183; +0.315] + | +0.301 [+0.220; +0.381] + | +0.081 [-0.021; +0.183] 0 |
| Explainable AI | +0.373 [+0.206; +0.540] + | +0.575 [+0.285; +0.864] + | +0.149 [+0.006; +0.293] + |
| Multimodal machine learning applications | +0.308 [+0.198; +0.418] + | +0.399 [+0.224; +0.575] + | +0.263 [+0.130; +0.395] + |
| Natural language processing | -0.002 [-0.075; +0.072] 0 | -0.110 [-0.216; -0.005] − | +0.203 [+0.114; +0.292] + |
| Reinforcement learning | +0.319 [+0.203; +0.435] + | +0.424 [+0.249; +0.599] + | +0.155 [+0.022; +0.288] + |
| Subfield 1707 (CV) vs 1702 (AI) | +0.044 [-0.001; +0.090] 0 | +0.057 [+0.004; +0.110] + | -0.005 [-0.081; +0.072] 0 |

## RQ3 — Open Access

Same six-status model as the published `adjusted_status_year` (year, subfield and work-type
controls, closed reference, HC3), refitted inside each work type. The *All works* column
reproduces the published coefficients. A status with fewer than 30 works in a column gets no coefficient and its works leave that model.

| Contrast | All works | Articles only | Preprints only |
|---|---:|---:|---:|
| Any OA vs closed (unadjusted) | -0.330 [-0.384; -0.277] − | -0.123 [-0.180; -0.065] − | +0.366 [+0.152; +0.580] + |
| Hybrid vs closed | +0.113 [+0.018; +0.208] + | +0.089 [-0.006; +0.185] 0 | too few (0) |
| Bronze vs closed | -0.423 [-0.539; -0.306] − | -0.447 [-0.564; -0.330] − | too few (0) |
| Diamond vs closed | -0.672 [-0.735; -0.609] − | -0.690 [-0.753; -0.627] − | too few (5) |
| Green vs closed | +0.178 [+0.087; +0.269] + | +0.116 [+0.015; +0.217] + | +0.417 [+0.198; +0.636] + |
| Gold vs closed | +0.463 [+0.396; +0.531] + | +0.473 [+0.404; +0.543] + | +0.237 [-0.026; +0.501] 0 |

Only 41 preprints are closed access, so every OA contrast inside preprints rests on a
small reference group and has a wide interval.

![Coefficients by work type](figures/sensitivity_rq2_rq3.png)

## How to read this

- Coefficients are on `ln(1 + citations)`; `exp(β) − 1` is a relative change in the conditional
  geometric mean of 1 + citations, not in raw citations. All associations are observational.
- Within one work type the type controls drop out; year and subfield controls stay.
- Reviews (57 works) are too few for their own column; they are in *All works*.
- Retracted works could not be added. The sample query excluded them (0 of 12,000 sampled
  works are retracted). In the population they are 5,332 of 942,825 works (0.57%), so adding
  them in proportion would change about 68 sampled works.
