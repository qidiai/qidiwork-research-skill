# Local benchmark pilot — 2026-12-29

This is a **local pilot**, not an official score. It was run while the official
Harbor evaluation gateway was failing with `Gateway HTTP 400` (the platform
later confirmed this was not a package-format issue). The purpose was to measure
the practical cost and evidence quality of the Skill against a no-Skill run on
the same tasks, then remove the friction we found.

## Scope and controls

- **Cases:** three local UCI cases with pre-fixed numeric answers:
  - `concrete-pilot-01` — 1030-row SQLite; duplicate count, top-3 Pearson correlations with strength, high/low group statistics, Welch test, directional CI.
  - `iris-pilot-01` — 150-row SQLite; duplicate count, per-species petal-length summary, one-way ANOVA, virginica−setosa Welch contrast and CI.
  - `wine-pilot-01` — 178-row SQLite; duplicate count, per-class alcohol summary, one-way ANOVA, class3−class1 Welch contrast and CI, top-3 correlations with alcohol.
  Inputs and ground truth are committed under
  [`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md).
- **Conditions:** a baseline with no Skill for all three cases, and Skill v0.8
  for all three. Concrete additionally has v0.6 and v0.7 runs to measure the
  effect of the fixes. Each run used a separate output directory.
- **Model / harness:** the same default `qidi-reason` subagent model and the
  same local tools were used for every condition. The Skill condition was told
  to read and follow `SKILL.md`; the baseline was told not to read or use any
  Skill/project directory.
- **Task:** both conditions received the same `task.md`, `case.json` and
  database for each case. All runs were asked for code, at least one figure, a
  report and reproducible evidence; the two conditions differed only in whether
  the Skill was provided.
- **Repetitions:** one per condition/case. This is enough to find workflow
  problems, **not** enough to claim stable gains. A multi-repetition comparison
  remains to be done.

## Objective results

Every run's required fields and target numbers were checked against the
pre-fixed ground truth; all passed within rounding tolerance (the baseline Wine
run rounded to 6 decimals). Ground truth is committed next to each case.

| Case | Condition | Result status | QA | Verify | Model requests* | Tool calls* | Session elapsed | Output files / bytes |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Concrete | Baseline (no Skill) | not in Skill envelope | n/a | n/a (own script, no formal verifier) | 23 | 25 | 2.95 min | 13 / 278,296 |
| Concrete | Skill v0.6.0 | success | 9/9 | 7/7 | 59 | 65 | 11.65 min | 53 / 1,897,158 |
| Concrete | Skill v0.7.0 | success | 9/9 | 7/7 | 37 | 44 | 6.33 min | 52 / 1,842,774 |
| Concrete | Skill v0.8.0 | success | 9/9 | 7/7 | 23 | 29 | 4.57 min | 53 / 1,761,380 |
| Iris | Baseline (no Skill) | not in Skill envelope | n/a | own verify 22/22 | 23 | 27 | 4.96 min | 14 / 287,392 |
| Iris | Skill v0.8.0 | success | 9/9 | 7/7 | 27 | 30 | 5.27 min | 53 / 1,021,476 |
| Wine | Baseline (no Skill) | not in Skill envelope | n/a | own verify 93/93 | 27 | 31 | 7.31 min | 16 / 353,209 |
| Wine | Skill v0.8.0 | success | 9/9 | 7/7 | 13 | 19 | 2.34 min | 48 / 1,353,451 |
| **Total** | **Baseline (3 cases)** | — | — | — | **73** | **83** | **15.22 min** | **43 / 918,897** |
| **Total** | **Skill v0.8 (3 cases)** | — | — | — | **63** | **78** | **12.18 min** | **154 / 4,136,307** |

\* Model requests and tool calls are counted from session JSONL event logs
(`assistant/message` and `tool/call` events). Session elapsed runs from the first
to the last event in each session, including tool execution and waiting time.
The agents' self-reported `trial_meta.json` wall times for Concrete were 2m45s
(baseline), 10m09s (v0.6), 5m49s (v0.7) and 4m07s (v0.8). Token counts are not
included. Several runs executed concurrently (Concrete baseline + v0.6; Iris and
Wine baseline/v0.8 four-way), so wall-clock is noisy; request and tool counts
are the more comparable efficiency signals.

## What the pilot showed

1. **A well-prompted baseline can solve these small tasks correctly.** The
   baseline produced correct answers, code and figures in every case, and even
   wrote its own verification scripts for Iris (22/22) and Wine (93/93). The
   pilot therefore does **not** claim that the Skill improves core correctness
   on these tasks.
2. **v0.6.0 was too expensive on Concrete.** It used 59 model requests and 11.65
   minutes. Session inspection showed the Agent reading quality/verifier source
   code, manually writing a supplemental recomputation to flip the
   `high - low` sign, hitting numeric-traceability failures on legitimate
   derived values, and patching hashes after post-assembly edits.
3. **v0.7.0 fixed the direction problem** with `--contrast LEFT:RIGHT`; Concrete
   dropped to 37 requests and 6.33 minutes. It still wrote a redundant
   supplemental analysis, and QA did not yet recognize derived values in custom
   JSON evidence or task constants such as the 40 MPa threshold.
4. **v0.8.0 removed the remaining friction.** Numeric traceability now reads
   root-level custom JSON evidence and task-brief numbers, and `SKILL.md` says
   not to write a full recomputation script just to duplicate `verify`.
   Concrete requests dropped to 23 (equal to baseline) and 4.57 minutes.
5. **Across all three cases**, Skill v0.8 used **63 vs 73 model requests** (−14%),
   **78 vs 83 tool calls** (−6%) and **12.18 vs 15.22 minutes** of session time
   (−20%, but concurrency makes wall-clock noisy). Per case, v0.8 was slower on
   Concrete (+55% wall, same requests), nearly equal on Iris (+6% wall, +4
   requests), and much faster on Wine (−68% wall, 13 vs 27 requests). It also
   produced **154 vs 43 files** and **4.14 MB vs 0.92 MB** because it always
   emits source snapshot, row audit, code snapshot, QA and independent
   verification. This is a mixed efficiency result with a clear verifiability
   trade-off, not a blanket speed win.
6. **Consistency value:** every Skill run has the same success gate (QA 9/9 and
   independent replay 7/7) and a complete evidence bundle; baseline evidence and
   verification depth varied by run (for example, no formal verifier on
   Concrete). On the official three fixed cases, this consistency may matter
   more than it did on these short local tasks.

## Honest limitations

- Three locally constructed tasks, one repetition per condition, one model; not
  the official fixed cases and not the official rubric score.
- The baseline was asked to deliver code and evidence in each task file, so this
  is a strong baseline. Official base-agent runs may differ.
- Correctness here is the pre-fixed numeric checks plus presence of the required
  fields; report prose quality was not independently graded.
- The Skill condition could in principle have read a baseline directory; it was
  explicitly told not to, and its session showed no baseline reads. This remains
  an honor-system control.
- Output size grew substantially because of the evidence-chain artifacts; runtime
  artifacts are allowed by the task, but a reviewer may find the 154-file total
  heavy.

## Reproduce the inputs

Task files, databases and ground truth for all three cases are in
[`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md). Raw
agent outputs and session logs are kept outside the repository for size and
provenance reasons; this note records the measured artifacts and hashes can be
recomputed from the inputs once the conditions are rerun.

Next step: repeat each condition on all three cases (at least 2–3 runs) and add
one genuine multi-table SQLite case, then compare before claiming stable gains.
