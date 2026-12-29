# Local benchmark pilot — 2026-12-29

This is a **local pilot**, not an official score. It was run while the official
Harbor evaluation gateway was failing with `Gateway HTTP 400` (the platform
later confirmed this was not a package-format issue). The purpose was to measure
the practical cost and evidence quality of the Skill against a no-Skill run on
the same tasks, then remove the friction we found. It is also a cautionary
example: one run per condition was misleading, so a second repetition was added
for every case.

**Official follow-up (2026-12-29 evening):** attempt 198029 using v0.8.0 was
later re-evaluated by the platform and scored **64.3333/100** (partial, final),
which is **below** 185858's 73/100 (v0.2.0). The official viewer remains 401 and
no per-dimension breakdown was disclosed. This local pilot therefore did **not**
predict official scoring: all local runs being successful with QA/verify does
not imply a higher official score. Treat the pilot only as workflow/efficiency
evidence, not as a predictor of the official rubric.

At 20:29 the organizers clarified that 198029's 64.3333 is considered **normal
evaluation fluctuation**; its GitHub link bonus is pending review
(`work_match_needs_review`) and not yet counted. Attempts 197856/197906 are
terminal evaluation errors and are **not queued for re-evaluation**. The
organizers also confirmed `quota_charged=0` for 197804, 197856, 197906 and
198029. This does not change the local pilot's conclusions; it reinforces that
local runs and single official scores should not be over-interpreted.

**Later official result (21:46 Beijing time):** attempt 198478 using v0.10.0
scored **32.3333/100** (partial, final), below both 73 and 64.3333. The
organizers have not yet responded to 198478; the platform record shows
`countsTowardQuota=false`. We therefore rolled back to the v0.2.0 package
(commit `dcf5b6cb`, 32 files, 383,315 bytes) for attempt 198501 and stopped
adding to the heavier workflow. Attempt 198501 then scored **39.0** (partial,
final); the 185858 record for the same v0.2.0 source also says 32 files and
383,315 bytes (the original bundle is not downloadable, so per-file hashes
could not be compared). We then replayed the exact 185858 submission: its
35-message trace plus the rebuilt package produced a **903,787-byte** bundle
(matching the 185858 record) and scored **53.0** (attempt 198511, partial,
final). The same v0.2.0 source therefore scored 73, 39 and 53 across three
submissions. This remains unexplained. We then reconstructed the exact v0.3.0
submission (197804 record) with its original 54-message trace; the preflight
bundle was **1,064,975 bytes**, matching the 197804 record. Submitting it
failed with HTTP 429 `contest_quota_exceeded` (`used_submissions=5`,
`max_submissions=5`); attempt 198524 was created but never uploaded or
evaluated. The submission quota is now exhausted, so v0.3.0 still has no score.
The official package downloaded later confirms
the fixed cases use UCI Concrete(1030), Iris(150) and Wine(178) snapshots plus
SQLite; it does not expose the per-case question files, output contracts or
Harbor grading details. The local pilot below was run with v0.8, not v0.2 or
v0.10, and did not predict official scores. Treat it only as workflow and
efficiency evidence.

## Scope and controls

- **Cases:** four local cases with pre-fixed numeric answers:
  - `concrete-pilot-01` — 1030-row SQLite; duplicate count, top-3 Pearson correlations with strength, high/low group statistics, Welch test, directional CI.
  - `iris-pilot-01` — 150-row SQLite; duplicate count, per-species petal-length summary, one-way ANOVA, virginica−setosa Welch contrast and CI.
  - `wine-pilot-01` — 178-row SQLite; duplicate count, per-class alcohol summary, one-way ANOVA, class3−class1 Welch contrast and CI, top-3 correlations with alcohol.
  - `wine-join-pilot-01` — the same Wine measurements joined to a three-row `cultivars` lookup table; the Agent must inspect two tables, write the JOIN itself, then report duplicate count, cultivar summaries, ANOVA, Cultivar 3−Cultivar 1 Welch contrast and top alcohol correlations.
  Inputs and ground truth are committed under
  [`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md).
- **Conditions:** a baseline with no Skill for all four cases, and Skill v0.8
  for all four. Concrete additionally has v0.6 and v0.7 runs (first repetition
  only) to measure the effect of the fixes. Each run used a separate output
  directory.
- **Model / harness:** the same default `qidi-reason` subagent model and the
  same local tools were used for every condition. The Skill condition was told
  to read and follow `SKILL.md`; the baseline was told not to read or use any
  Skill/project directory.
- **Task:** both conditions received the same `task.md`, `case.json` and data
  for each case. All runs were asked for code, at least one figure, a report and
  reproducible evidence; the two conditions differed only in whether the Skill
  was provided.
- **Repetitions:** two per case/condition (16 primary runs, plus two auxiliary
  Concrete versions). This is still small, but it already showed large
  run-to-run variance. The four runs in each repetition batch executed
  concurrently, so wall-clock is noisy.

## Objective results

Every run's required fields and target numbers were checked against the
pre-fixed ground truth; all passed within rounding tolerance (some baseline Wine
runs rounded to 6 decimals). Ground truth is committed next to each case.

### Repetition 1

| Case | Condition | Result status | QA | Verify | Model requests* | Tool calls* | Session elapsed | Output files / bytes |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Concrete | Baseline | not in Skill envelope | n/a | n/a | 23 | 25 | 2.95 min | 13 / 278,296 |
| Concrete | Skill v0.6.0 | success | 9/9 | 7/7 | 59 | 65 | 11.65 min | 53 / 1,897,158 |
| Concrete | Skill v0.7.0 | success | 9/9 | 7/7 | 37 | 44 | 6.33 min | 52 / 1,842,774 |
| Concrete | Skill v0.8.0 | success | 9/9 | 7/7 | 23 | 29 | 4.57 min | 53 / 1,761,380 |
| Iris | Baseline | not in Skill envelope | n/a | own verify 22/22 | 23 | 27 | 4.96 min | 14 / 287,392 |
| Iris | Skill v0.8.0 | success | 9/9 | 7/7 | 27 | 30 | 5.27 min | 53 / 1,021,476 |
| Wine | Baseline | not in Skill envelope | n/a | own verify 93/93 | 27 | 31 | 7.31 min | 16 / 353,209 |
| Wine | Skill v0.8.0 | success | 9/9 | 7/7 | 13 | 19 | 2.34 min | 48 / 1,353,451 |
| Wine JOIN | Baseline | not in Skill envelope | n/a | n/a | 26 | 31 | 8.92 min | 14 / 489,585 |
| Wine JOIN | Skill v0.8.0 | success | 9/9 | 7/7 | 32 | 36 | 6.88 min | 54 / 1,729,881 |
| **Total** | **Baseline (r1)** | — | — | — | **99** | **114** | **24.14 min** | **57 / 1,408,482** |
| **Total** | **Skill v0.8 (r1)** | — | — | — | **95** | **114** | **19.06 min** | **208 / 5,866,188** |

### Repetition 2 (v0.8 baseline and Skill)

| Case | Condition | Result status | QA | Verify | Model requests* | Tool calls* | Session elapsed | Output files / bytes |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Concrete | Baseline | not in Skill envelope | n/a | own verify 66/66 | 15 | 20 | 7.91 min | 16 / 419,259 |
| Concrete | Skill v0.8.0 | success | 9/9 | 7/7 | 16 | 20 | 3.36 min | 50 / 1,740,699 |
| Iris | Baseline | not in Skill envelope | n/a | self-checks | 25 | 33 | 9.93 min | 20 / 946,772 |
| Iris | Skill v0.8.0 | success | 9/9 | 7/7 | 36 | 44 | 7.30 min | 53 / 989,171 |
| Wine | Baseline | not in Skill envelope | n/a | own verify 33/33 | 19 | 21 | 4.26 min | 16 / 350,764 |
| Wine | Skill v0.8.0 | success | 9/9 | 7/7 | 26 | 30 | 4.30 min | 48 / 1,362,560 |
| Wine JOIN | Baseline | not in Skill envelope | n/a | self-checks | 31 | 39 | 15.76 min | 15 / 540,807 |
| Wine JOIN | Skill v0.8.0 | success | 9/9 | 7/7 | 31 | 40 | 8.79 min | 53 / 1,459,758 |
| **Total** | **Baseline (r2)** | — | — | — | **90** | **113** | **37.86 min** | **67 / 2,257,602** |
| **Total** | **Skill v0.8 (r2)** | — | — | — | **109** | **134** | **23.75 min** | **204 / 5,552,188** |

\* Model requests and tool calls are counted from session JSONL event logs
(`assistant/message` and `tool/call` events). Session elapsed runs from the first
to the last event in each session, including tool execution and waiting time.
The agents' self-reported `trial_meta.json` wall times for Concrete were 2m45s
(baseline r1), 10m09s (v0.6), 5m49s (v0.7), 4m07s (v0.8 r1), 7m57s (baseline r2)
and 3m15s (v0.8 r2). Token counts are not included.

### Two-repetition totals

| Case | Baseline requests / tools / minutes | Skill v0.8 requests / tools / minutes |
|---|---|---:|
| Concrete | 38 / 45 / 10.86 | 39 / 49 / 7.93 |
| Iris | 48 / 60 / 14.89 | 63 / 74 / 12.57 |
| Wine | 46 / 52 / 11.57 | 39 / 49 / 6.64 |
| Wine JOIN | 57 / 70 / 24.68 | 63 / 76 / 15.67 |
| **Total** | **189 / 227 / 62.00 min** | **204 / 248 / 42.81 min** |
| Outputs | 124 files / 3,666,084 bytes | 412 files / 11,418,376 bytes |

## What the pilot showed

1. **A well-prompted baseline can solve these small tasks correctly.** Across
   both repetitions the baseline produced correct answers, code and figures in
   every case, and wrote independent verification scripts in several runs
   (for example 22/22, 93/93, 33/33, 66/66 checks). The pilot therefore does
   **not** claim that the Skill improves core correctness on these tasks.
2. **v0.6.0 was too expensive on Concrete.** It used 59 model requests and 11.65
   minutes. Session inspection showed the Agent reading quality/verifier source
   code, manually writing a supplemental recomputation to flip the
   `high - low` sign, hitting numeric-traceability failures on legitimate
   derived values, and patching hashes after post-assembly edits.
3. **v0.7.0 fixed the direction problem** with `--contrast LEFT:RIGHT`; Concrete
   dropped to 37 requests and 6.33 minutes. v0.8.0 additionally made QA
   recognize custom JSON evidence and task constants, and told the Agent not to
   duplicate `verify` with a full recomputation script. Concrete r1 dropped to
   23 requests and 4.57 minutes.
4. **Single runs were misleading.** Concrete baseline went from 2.95 to 7.91
   minutes between repetitions; Wine baseline from 7.31 to 4.26; Iris Skill
   from 5.27 to 7.30; Wine Skill from 2.34 to 4.30. No single-run efficiency
   ranking should be treated as stable.
5. **Two-run totals favor different metrics.** Skill v0.8 used more model
   requests (**204 vs 189**, +8%) and more tool calls (**248 vs 227**, +9%), but
   lower observed wall-clock (**42.81 vs 62.00 min**, −31%). All runs were
   executed in batches of four concurrent agents, so wall-clock includes
   contention noise; request/tool counts favor the baseline slightly. It also
   produced **412 vs 124 files** and **11.42 MB vs 3.67 MB** because it always
   emits source snapshot, row audit, code snapshot, QA and independent
   verification. The efficiency result is mixed, not a win either way.
6. **Consistency value:** every Skill run (all 8 primary runs, plus the two
   Concrete auxiliary versions) has the same success gate (QA 9/9 and
   independent replay 7/7) and a complete evidence bundle. Baseline verification
   depth varied (it wrote its own verifier in some runs and not in the Concrete
   r1 or Wine JOIN r1 runs). On the official three fixed cases, this consistency
   may matter more than these short local tasks suggest.

## Honest limitations

- Four locally constructed tasks, two repetitions per condition, one model; not
  the official fixed cases and not the official rubric score.
- The baseline was asked to deliver code and evidence in each task file, so this
  is a strong baseline. Official base-agent runs may differ.
- Correctness here is the pre-fixed numeric checks plus presence of the required
  fields; report prose quality was not independently graded. All checks passed
  with rounding tolerance (some baseline Wine values were rounded to 6 decimals).
- The Skill condition could in principle have read a baseline directory; it was
  explicitly told not to, and its session showed no baseline reads. This remains
  an honor-system control.
- Output size grew substantially because of the evidence-chain artifacts; runtime
  artifacts are allowed by the task, but a reviewer may find the 54-file runs
  heavy.

## Reproduce the inputs

Task files, databases and ground truth for all four cases are in
[`benchmarks/pilot-20261229/`](../benchmarks/pilot-20261229/README.md). Raw
agent outputs and session logs are kept outside the repository for size and
provenance reasons; this note records measured artifacts and hashes can be
recomputed from the inputs once the conditions are rerun.

Next step: a third repetition (ideally serialized to remove concurrency noise)
and the official fixed-case comparison before claiming stable gains.
