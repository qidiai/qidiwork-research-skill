# Benchmark pilot inputs — 2026-12-29

Local, honest pilot for the QidiWork Research Analysis Skill. It is **not an
official challenge case and not an official score**.

- `concrete/` — local UCI Concrete task (1030 rows × 9 columns); duplicate
  count, top-3 correlations with strength, high/low Welch comparison.
- `iris/` — local UCI Iris (Bezdek variant) task (150 rows × 5 columns);
  duplicate count, per-species petal-length summary, ANOVA and virginica−setosa
  Welch contrast.
- `wine/` — local UCI Wine task (178 rows × 14 columns); duplicate count,
  per-class alcohol summary, ANOVA, class3−class1 Welch contrast and top-3
  correlations with alcohol.
- `wine_join/` — Wine measurements plus a three-row `cultivars` lookup table;
  the Agent must inspect and JOIN two SQLite tables before doing the same kind
  of alcohol comparison and correlation analysis.
- Each case has `input/task.md`, `input/case.json`, the SQLite copy, and a
  `_ground_truth.json` computed independently with pandas/scipy. All rows are
  retained; correlations are pairwise complete; group CIs use Welch df and the
  t critical value.

## Measured pilot results

See [`docs/BENCHMARK-2026-12-29.md`](../../docs/BENCHMARK-2026-12-29.md) for the
table of model requests, tool calls, elapsed time, output size, QA and
verification results for the baseline and Skill v0.6/v0.7/v0.8 across all four
cases, including two repetitions for baseline and Skill v0.8 on every case.

The raw agent outputs and session logs live outside the repository; this
directory keeps the case inputs and ground truth so the comparison can be
rerun. The source corpus is local UCI data already documented in
`examples/data/README.md`; do not present this pilot as an official case or
official score.
