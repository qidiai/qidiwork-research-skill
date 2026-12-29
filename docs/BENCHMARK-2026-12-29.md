# Local benchmark pilot — 2026-12-29

This is a **local pilot**, not an official score. It was run while the official
Harbor evaluation gateway was failing with `Gateway HTTP 400` (the platform
later confirmed this was not a package-format issue). The purpose was to measure
the practical cost and evidence quality of the Skill against a no-Skill run on
the same task, then remove the friction we found.

## Scope and controls

- **Case:** `concrete-pilot-01`, a local UCI Concrete task with a 1030-row
  SQLite database. Input and ground truth are committed under
  [`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md).
- **Conditions:** one baseline run without any Skill, then three Skill runs
  (v0.6.0, v0.7.0 and v0.8.0) on the same task. Each run used a separate output
  directory.
- **Model / harness:** the same default `qidi-reason` subagent model and the
  same local tools were used for every condition. The Skill condition was told
  to read and follow `SKILL.md`; the baseline was told not to read or use any
  Skill/project directory.
- **Task:** both conditions received the same `task.md`, `case.json` and
  database. They had to report 25 exact duplicate rows, the top-3 Pearson
  correlations with `compressive_strength`, high/low group statistics, a
  two-sided Welch test, a directional 95% CI for `mean(high) - mean(low)`, a
  supporting figure, code and reproducible evidence.
- **Repetitions:** one per condition. This is enough to find workflow problems,
  **not** enough to claim stable gains. A three-case multi-repetition comparison
  remains to be done.

## Objective results

All four outputs were correct on the pre-fixed ground truth:
25 duplicates; top features `cement` r=0.4978327, `superplasticizer`
r=0.3661023, `age_days` r=0.3288770 (n=1030); low n=651 mean=25.5547 sd=9.4783,
high n=379 mean=53.4466 sd=10.5940; Welch p=1.0664e-197; mean difference
27.8919 MPa, 95% CI [26.5983, 29.1855]. See
[`_ground_truth.json`](../benchmarks/pilot-20261229/_ground_truth.json).

| Condition | Result status | QA | Independent verify | Model requests* | Tool calls* | Session elapsed | Output files / bytes |
|---|---|---|---:|---:|---:|---:|---:|
| Baseline (no Skill) | not structured as Skill envelope | n/a | n/a | 23 | 25 | 2.95 min | 13 / 278,296 |
| Skill v0.6.0 | success | 9 pass / 0 warn / 0 fail | 7/7 | 59 | 65 | 11.65 min | 53 / 1,897,158 |
| Skill v0.7.0 | success | 9 pass / 0 warn / 0 fail | 7/7 | 37 | 44 | 6.33 min | 52 / 1,842,774 |
| Skill v0.8.0 | success | 9 pass / 0 warn / 0 fail | 7/7 | 23 | 29 | 4.57 min | 53 / 1,761,380 |

\* Model requests and tool calls are counted from the session JSONL event logs
(`assistant/message` and `tool/call` events). Session elapsed runs from the first
to the last session event, including tool execution and waiting time. The
agents' self-reported `trial_meta.json` wall times were 2m45s (baseline) and
10m09s / 5m49s / 4m07s (v0.6 / v0.7 / v0.8); the difference reflects what is
inside the session window. Token counts are not included here.

## What the pilot showed

1. **A well-prompted baseline can solve this small task correctly.** The baseline
   wrote one Python script and produced a correct report, result JSON, figure
   and supporting CSV tables in under three minutes. The pilot therefore does
   **not** claim that the Skill improves core correctness on this case.
2. **v0.6.0 was too expensive.** It spent 59 model requests and 11.65 minutes.
   Session inspection showed the Agent reading quality/verifier source code,
   manually writing a supplemental recomputation to flip the `high - low` sign,
   hitting numeric-traceability failures on legitimate derived values, and
   patching hashes after post-assembly edits.
3. **v0.7.0 fixed the sign/direction problem.** `--contrast LEFT:RIGHT` now
   stores directional differences, CIs and effect sizes in `stats.json` and the
   report. Requests dropped to 37 and elapsed time to 6.33 minutes. It still
   wrote a redundant supplemental analysis, and QA did not yet recognize
   derived values in custom JSON evidence or task constants such as the 40 MPa
   threshold.
4. **v0.8.0 removed the remaining friction.** Numeric traceability now reads
   root-level custom JSON evidence and task-brief numbers, and `SKILL.md` says
   not to write a full recomputation script just to duplicate `verify`.
   Requests dropped to 23 — equal to baseline — and elapsed time to 4.57
   minutes, while keeping status `success`, strict QA 9/9 and independent
   verification 7/7. The Skill still took about 1.5× baseline wall time and
   produced a much larger evidence bundle (snapshot, row audit, code snapshot,
   QA and verification). On this single simple case it is therefore a
   **verifiability/completeness trade-off, not a demonstrated speed win**.

## Honest limitations

- One locally constructed task, one repetition per condition, one model; not the
  official fixed cases and not the official rubric score.
- The baseline run was asked to deliver code and evidence in the task file, so
  this is a strong baseline. Official base-agent runs may differ.
- Correctness here is the six pre-fixed numeric checks plus presence of the
  required fields; report prose quality was not independently graded.
- The Skill condition could in principle have read the baseline directory; it
  was explicitly told not to, output structures differ, and its session showed
  no baseline reads. This remains an honor-system control.
- The baseline wrote a single script and supporting CSV tables, but no formal
  QA report, independent replay verifier or code/snapshot manifest. The pilot
  measures what exists in the outputs, not whether a human would consider them
  sufficient for a particular journal.

## Reproduce the inputs

The task files, database and ground truth are in
[`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md). The raw
agent outputs are kept outside the repository for size and provenance reasons;
this note records the measured artifacts and hashes can be recomputed from the
inputs once the conditions are rerun.

Next step: run the same comparison on Iris and Wine (and at least one
multi-table SQLite case) with multiple repetitions, then compare Skill v0.8
against a matched baseline before claiming any official or stable gain.
