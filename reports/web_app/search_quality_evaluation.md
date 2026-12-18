# Paper-discovery search quality (automatic measures)

500 papers were drawn at random (seed 20251019) from the searchable part of the
12,000-work sample and used as queries. Regenerate with `openalex-evaluate-search`. No
OpenAlex request is made and no person judged relevance; both measures use the sample itself.
0 drawn papers were replaced because their title or abstract is below the search's
minimum length.

| Test | Measure | Value |
|---|---|---:|
| Known item: search by the paper's title | Hit@1 | 96.0% |
| | Hit@10 | 99.6% |
| | Mean reciprocal rank (top 20) | 0.974 |
| Same topic: search by title and abstract, the paper itself excluded | Precision@10 | 62.5% |
| | Random pick of papers | 1.8% |
| | Ratio to random | 34.7× |
| | Queries above random | 91.0% |
| Speed | Median search time | 156 ms |

## How to read this

- **Known item** checks that a visitor who knows a paper's title finds that paper. Titles
  are weighted twice in the index, so this is mostly a check that the index and the text
  cleaning work; misses come from short or generic titles that other papers share.
- **Same topic** counts how many of the ten results share the query paper's OpenAlex primary
  topic. That label is machine-assigned and each paper has only one, so a useful result from
  a neighbouring topic counts as a miss. The measure shows topic coherence well above
  chance; it does not show that a researcher would find the papers relevant.
- Precision@K, Recall@K and nDCG against human relevance judgements are still not measured.
  Results are ranked by text similarity only; citations never affect the order.
