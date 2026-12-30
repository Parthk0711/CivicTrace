# CivicTrace synthetic evaluation

Run `python -m app.evaluate` with `PYTHONPATH=backend` from the project root. The command uses a temporary SQLite database and writes [machine-readable results](datasets/evaluation-results.json). The fixed routing dataset contains 108 labelled examples across nine categories. The evaluation script creates the duplicate, image, escalation and analytics fixtures deterministically.

| Check | Synthetic cases | Observed result |
| --- | ---: | --- |
| TF-IDF logistic regression routing | 27 held out, 81 training | 77.78% accuracy, 75.95% macro F1 |
| Keyword routing baseline | 27 held out | 100% accuracy, 100% macro F1 |
| Duplicate complaint detection | 8 | 100% precision, 75% recall, 85.71% F1 |
| Evidence reuse, SHA-256 alone | 36 pairs | 100% precision, 50% recall, 66.67% F1 |
| Evidence reuse, SHA-256 or perceptual hash | 36 pairs | 100% precision, 100% recall, 100% F1 |
| SLA sweep after two evaluations | 12 | 12 correct outcomes, six breaches and six non-breaches |
| Initial ownership traceability | 12 | 12 recorded initial assignments |
| Citizen-verified closure traceability | 46 | 46 paired citizen acceptance events and resolution decisions |
| CivicLens recurring-breach rule conformance | 25 subsets | 100% precision and recall against the stated threshold |

The manual simulation assumes one deadline check per complaint and a separate record for each breach. It requires 12 manual checks and six escalation entries. One automatic sweep produced six escalations. The second sweep checked idempotency. This compares operations and does not measure staff time.

The keyword baseline uses the same phrase list from which the synthetic examples were constructed, which favors keyword matching. The classifier split holds out rows and can share phrasing across splits. Image cases include exact copies, brightness changes with JPEG re-encoding, and different procedural illustrations. Evidence figures describe image reuse among those fixtures, not fraud or repair verification. The CivicLens figure measures threshold conformance rather than predictive performance against independently confirmed misconduct. Field validity and subgroup performance remain unmeasured.

## Round 2 visual and workflow checks

[Measured results and sample sources](UPGRADE_REPORT.md) cover additional quality, category and privacy tests. The 36 original image pairs measure reuse only. The offline relevance calibration set is too small to estimate field accuracy. The larger synthetic fixture set changes the number of eligible closures and road subsets. The original routing split and algorithms are unchanged.
