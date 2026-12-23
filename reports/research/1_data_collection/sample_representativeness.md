# Sample representativeness by topic

The 12,000-work sample was stratified by publication year only. This check asks whether it
also reproduces the population's topic mix, which it was not designed to control. It uses
the stored population counts and the processed sample; no OpenAlex request is made.
Regenerate with `openalex-sample-representativeness`.

**Result:** for 18 of 19 topics and topic groups, the population share lies
inside the sample's 95% interval. With this many comparisons about one miss is expected by
chance. Outside the interval: Generative Adversarial Networks and Image Synthesis. The largest gap is Advanced Neural Network Applications
(+0.41 percentage points).

| Topic or group | Defined by | Population share | Sample estimate [95% interval] | Gap (points) | Inside |
|---|---|---:|---:|---:|:---:|
| Advanced Neural Network Applications | primary topic | 6.63% | 7.03% [6.58; 7.49] | +0.41 | yes |
| Adversarial Robustness in Machine Learning | primary topic | 1.77% | 1.77% [1.53; 2.00] | -0.00 | yes |
| Domain Adaptation and Few-Shot Learning | primary topic | 1.92% | 1.77% [1.53; 2.00] | -0.15 | yes |
| Explainable Artificial Intelligence (XAI) | primary topic | 1.47% | 1.50% [1.28; 1.72] | +0.03 | yes |
| Generative Adversarial Networks and Image Synthesis | primary topic | 1.88% | 2.19% [1.93; 2.45] | +0.31 | **no** |
| Human Pose and Action Recognition | primary topic | 1.24% | 1.29% [1.09; 1.49] | +0.05 | yes |
| Medical Image Segmentation Techniques | primary topic | 2.78% | 2.69% [2.40; 2.98] | -0.08 | yes |
| Metaheuristic Optimization Algorithms Research | primary topic | 2.44% | 2.28% [2.02; 2.55] | -0.16 | yes |
| Natural Language Processing Techniques | primary topic | 1.65% | 1.63% [1.41; 1.86] | -0.01 | yes |
| Reinforcement Learning in Robotics | primary topic | 2.28% | 2.27% [2.01; 2.54] | -0.00 | yes |
| Sentiment Analysis and Opinion Mining | primary topic | 3.06% | 3.23% [2.92; 3.55] | +0.18 | yes |
| Speech Recognition and Synthesis | primary topic | 1.32% | 1.42% [1.21; 1.64] | +0.11 | yes |
| Topic Modeling | primary topic | 3.64% | 3.68% [3.35; 4.02] | +0.04 | yes |
| Video Surveillance and Tracking Methods | primary topic | 1.68% | 1.74% [1.51; 1.98] | +0.06 | yes |
| Computer vision | any topic (topic group) | 15.16% | 15.32% [14.67; 15.96] | +0.15 | yes |
| Explainable AI | any topic (topic group) | 2.00% | 2.05% [1.80; 2.30] | +0.05 | yes |
| Multimodal machine learning applications | any topic (topic group) | 3.47% | 3.58% [3.24; 3.91] | +0.11 | yes |
| Natural language processing | any topic (topic group) | 9.85% | 9.71% [9.18; 10.24] | -0.15 | yes |
| Reinforcement learning | any topic (topic group) | 3.26% | 3.18% [2.87; 3.50] | -0.08 | yes |

![Sample estimate and population share by topic](figures/sample_representativeness.png)

## Year by year

The same comparison inside each year, where the sample is one draw of a fixed size. Each year has
fewer works than the pooled sample, so its intervals are wider.

**Result:** 111 of 114 population shares lie inside the
year's 95% interval; about 5.7 misses are expected by chance.

| Year | Inside |
|---|---:|
| 2020 | 19 of 19 |
| 2021 | 17 of 19 |
| 2022 | 19 of 19 |
| 2023 | 19 of 19 |
| 2024 | 19 of 19 |
| 2025 | 18 of 19 |

Outside the interval:

- Sentiment Analysis and Opinion Mining, 2021: sample 3.70%, population 2.73% (+0.97 points)
- Multimodal machine learning applications, 2021: sample 1.15%, population 1.81% (-0.66 points)
- Multimodal machine learning applications, 2025: sample 6.55%, population 5.58% (+0.97 points)

## How to read this

- The population side is a full count from OpenAlex aggregates: 14 catalogue topics by primary
  topic (queried 2026-11-01) and five OpenAlex topic groups by any topic of the work (queried
  2026-10-19, the day the sample was drawn). The sample side uses the same definitions.
- The interval treats each year as a simple random sample. OpenAlex's `sample` does not
  guarantee that, so a population share outside the interval points to selection by the API
  or to index changes between the two query dates. It is not a formal hypothesis test.
- Agreement on these topics does not prove the sample is representative on other variables
  (work type, subfield, Open Access, citations), whose population counts were not collected.
  The nominal weights in the [collection report](collection_report.md) stay nominal.
