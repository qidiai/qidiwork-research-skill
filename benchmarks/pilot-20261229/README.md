# Benchmark pilot inputs — 2026-12-29

Local, honest pilot for the QidiWork Research Analysis Skill. It is **not an
official challenge case and not an official score**.

- `concrete/input/task.md` — the task (Chinese).
- `concrete/input/case.json` — output contract with nine required fields.
- `concrete/input/concrete.sqlite` — local UCI Concrete copy, table `concrete`,
  1030 rows × 9 columns.
- `_ground_truth.json` — pre-fixed numeric answers computed independently with
  pandas/scipy (all rows retained; pairwise complete Pearson; two-sided Welch
  high vs low; CI using Welch df and t critical value).

## Measured pilot results

See [`docs/BENCHMARK-2026-12-29.md`](../../docs/BENCHMARK-2026-12-29.md) for the
table of model requests, tool calls, elapsed time, output size, QA and
verification results for the baseline and Skill v0.6/v0.7/v0.8.

The raw agent outputs and session logs live outside the repository; this
directory keeps the case inputs and ground truth so the comparison can be
rerun. The source corpus is local UCI data already documented in
`examples/data/README.md`; do not present this pilot as an official case or
official score.
