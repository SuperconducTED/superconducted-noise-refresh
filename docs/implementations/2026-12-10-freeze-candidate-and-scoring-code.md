# 2026-12-10: freeze-candidate-and-scoring-code

## Problem / Motivation

Roadmap stage 1 ends with a commit titled `protocol: freeze`, and nothing held out may be read
before it. Until now the protocol stated each hypothesis as one sentence and a threshold. That
was not enough to freeze. The scripts spread their evaluation files evenly over a whole archive,
with no period and no stated times; nothing said which statistic "removes" meant, what happens
to an evaluation time at which the engine's rule switches a qubit off, or what is concluded
from weeks in which a device's readout is never renewed; and nothing printed passed or failed.
Each of those would have been decided after the held-out data was open.

This change writes the rules down twice, as text in `PROTOCOL.md` and as code, and rehearses
the code on a period inside the exploratory data. The author's course report at the end of 2026
rests on the confirmatory run this makes possible; the hardware series follows its own
registration and timetable.

Nothing held out was read. The freeze itself is the author's commit and has not been made.

## What changed

| File | One-sentence description |
| --- | --- |
| `PROTOCOL.md` | A freeze candidate: definitions the rules need, a record of every contact with the held-out period, each hypothesis with what is counted, its pass rule and its not-evaluable rule, H7 to H9 added and H6 dropped, the eight open decisions settled as proposals, and a section on what may change after the freeze. |
| `src/noise_refresh/confirm.py` | New: the rules as functions, one per hypothesis, each returning passed, failed or not evaluable. |
| `tests/test_confirm.py` | Eighteen tests, among them regression checks against the committed pilot and stage 5 outputs. |
| `scripts/confirm.py` | New: runs every hypothesis on one device and one period and prints the verdicts. |
| `scripts/replay_device.py` | New: replays one device of the public dataset into the files `scripts/confirm.py` reads. |
| `src/noise_refresh/experiment.py` | `run_sweep` simulates all circuits of a model in one simulator call. |
| `src/noise_refresh/archive.py` | `compact_documents` accepts a generator, so thousands of replayed states fit in memory. |
| `src/noise_refresh/public.py` | Gains `grid_moments` and `document_moments`. |
| `tests/test_public.py` | Two more tests. |

## Implementation approach

**Rules as pure functions.** `noise_refresh.confirm` takes arrays and the records the experiment
functions return. It reads no file and simulates nothing, so every rule can be tested on
constructed inputs and on the result files already committed.

Contracts:

- `window(compact, after, until=None)`: first and last file index with `after < time <= until`.
  Raises `ValueError` on an empty period or a time without a zone.
- `grid_indices(compact, after, until=None, hours=(0, 12))`: the file in force at each grid
  time, without repeats.
- `usable_files(compact, qubits)`, `older_index(compact, index, lag)`,
  `eligible(compact, indices, lags, qubits)`: which evaluation files count; the second return
  value of `eligible` lists those left out with the reason.
- `family_changed(compact, new, old, qubits, family)`: whether a family differs between two
  files on a circuit's qubits.
- `removed(stale, left, positions=None)`: one minus a ratio of medians.
- `pilot_cases(edges)`, `sweep_cases(edges)`: the circuits and chains, as the earlier scripts
  built them; a test asserts the sweep's labels against the committed stage 5 file.
- `h1_batches`, `h2_front_loaded`, `h3_readout_on_shallow`, `h4_gate_error_overtakes`,
  `h5_t1t2_redundant`, `h7_t1t2_on_delays`, `h8_bound`, `h9_changes_within_noise`: each returns
  a `Verdict(hypothesis, outcome, statistic, counted, note)`.
- `bound_agreement(sweep_records)`: the bound's score, as `scripts/sweep.py` computes it.
- `reading_shots(readings)`: the grid a device's readings lie on, as a number of shots.
- `across_devices(verdicts, reference="ibm_fez")`: `holds`, `does not hold` or `undecided`.

**One script for every device.** `scripts/confirm.py` chooses nothing: it takes a device's
files and a period, calls `run_staleness` and `run_sweep` at the evaluation times the rules
name, and prints the verdicts. For `ibm_fez` the files are the hourly archive. For a device of
the public dataset `scripts/replay_device.py` first writes a document at every evaluation time
and at each lag before it, and the device's state at every full hour for H1 and H9.

**A faster sweep.** A simulator call with a noise model has a fixed cost that dominates small
circuits (`docs/lessons-learned.md`). `run_sweep` made one call per circuit and model; it now
makes one call per model for all its circuits, through `outcome.exact_distributions`, which
existed and was tested for that.

## Mathematical / Statistical details

All of these are stated in `PROTOCOL.md` sections 2 and 4; this is the same in notation.

- **Evaluation times.** `G` is the set of 00:00 and 12:00 UTC moments of the period. For `t` in
  `G` the calibration in force is the newest with time at most `t`; `E` is the set of distinct
  calibrations so found, less those left out.
- **Left out.** `t` is left out if for some lag `L` no calibration is at least `L` older, or if
  any qubit `q` of the circuits has, in the calibration at `t` or at any `t - L`, T1 or T2
  missing, not positive, or `T2 > 2 T1`.
- **Removes.** With `d(t)` the distance when every family is 168 hours old and `d_f(t)` the
  distance when family `f` alone has been refreshed,
  `removed_f = 1 - median_t d_f(t) / median_t d(t)`, the medians over the times counted.
- **Counted for H3, H4, H5, H7.** The times in `E` at which the family, or both families for
  H4, differ between the calibration at `t` and the one 168 hours older, on the circuit's
  qubits.
- **H1.** For a family, a round is a pair of consecutive hourly states; its fraction is the
  share of the family's components that differ. Over the rounds with a positive fraction, the
  share with fraction above 0.75 must be at least 0.90.
- **H2.** `median_t d_24(t) >= 0.60 median_t d_720(t)` for every pilot circuit.
- **H8.** With `B_f(c, t)` the bound when family `f` alone is old and `d_f(c, t)` the distance
  left when `f` alone is refreshed, a pair `(c, t)` is a hit when
  `argmax_f B_f = argmin_f d_f`. The share of hits must be at least 0.75 and no measured
  distance may exceed its bound by more than 1e-9.
- **H9.** For a reading `a` and the same reading `b` at least 168 hours older, both below 0.5
  and different, the standard error is `sqrt((a (1 - a) + b (1 - b)) / N)` with `N` 4,096 or
  the device's finer grid. The share with `|a - b| < 2` standard errors must be at least 0.40.
- **Minimum counts.** 20 evaluation times, 20 rounds, 100 pairs, 200 readings. Below them the
  outcome is not evaluable.

## Design decisions

- **Three outcomes.** The exploratory archive ends in a stretch where the device's readout was
  renewed about once a day and then not at all. With two outcomes, a period like that fails H3
  for a reason that has nothing to do with H3. "Not evaluable" with a stated minimum keeps the
  hypothesis and the period apart.
- **Hypotheses about a refresh count only times at which there was something to refresh.** In
  the exploratory period this changes almost nothing, since 97% of the chain's readings changed
  over 168 hours. It was chosen for the periods where it does matter.
- **The engine's skip rule stays in the model; affected evaluation times are left out.** The
  alternative considered and first recommended, Aer's truncation of T2, would have changed the
  model after it was validated against `from_backend` and after every exploratory value was
  computed with it, days before a freeze. Leaving out and counting is transparent and touches
  no validated code. It also removes the one difference between `run_staleness` and
  `run_sweep`, which treat a skipped qubit's readout differently.
- **A ratio of medians for "removes".** It is the statistic that reproduces the pilot's column
  (89% and 96%); the median of per-time fractions differs by up to 19 points on one circuit
  (`docs/lessons-learned.md`).
- **A 12-hour grid.** Every distinct state, as stage 2 first said, cannot be afforded on devices
  with most of a year of history. Twice a day at fixed UTC hours is a rule that needs no look
  at the data. The rehearsal gives the cost of one evaluation time.
- **H9's shot count is never below 4,096.** Late rounds of the exploratory archive lie on a
  1/1024 grid, where the true standard error is twice as large. Assuming 4,096 there can only
  lower the share that is called noise.
- **No H6, no refresh rule.** They are not written, and writing them in days would have meant
  untested rules in the freeze. They stay exploratory, and the protocol says they cannot later
  be confirmatory on these periods.
- **H2 and H4 are secondary** (the author's decision, 2026-12-10). Their thresholds and rules
  are unchanged, they are scored on the same evaluation times and printed in the same table,
  and `Verdict.standing` carries the word into the result file. What changes is which
  hypotheses the study's conclusions are drawn from. The alternative of moving their thresholds
  until the short stretches passed was not taken: that would have fitted the rule to the data
  it had just been scored on.
- Open, and the author's: every line of the freeze candidate. In particular the minimum counts,
  the three new thresholds, the rule for "holds across devices", and the archive ref and
  dataset revision that the freeze commit will name.

## Verification

```bash
pytest -q
ruff check . && ruff format --check .
python scripts/sweep.py    --archive archive --compact archive/ibm_fez.npz --out results/run/sweep_batched.json
python scripts/confirm.py  --archive archive --compact archive/ibm_fez.npz --after 2026-10-27T00:00:00+00:00 --out results/run/rehearsal_confirm.json
```

Every number below is exploratory. The archive is the pinned ref `00c9a1c`, exported from a
fetch of that commit alone.

- The regression tests reproduce, from the committed result files, the pilot's 70% to 86% for
  H2, 89% and 96% for H3, 48% against 29% for H4, at most 14% for H5, and the stage 5 score of
  the bound (0 of 3,864 exceeded; the best single refresh named in 495 of 552 pairs).
- The sweep with one simulator call per model gave the committed `results/stage5/sweep.json`
  again with a largest difference of 0.0 over every measured distance and bound, in 6.6 minutes
  against 31.

- A rehearsal of `scripts/confirm.py` on a mock period inside the exploratory archive, after
  2026-10-27 to its end on 2026-11-13, the stretch in which the readout rounds became rare. It
  ran from start to verdicts in 20.5 minutes for 34 evaluation times, 36 seconds each (16 for
  the four pilot circuits at five lags, 19 for the 23 sweep circuits), with none left out.
  What the rules reported there:

  | | Outcome | Applied to |
  | --- | --- | --- |
  | H1 | not evaluable | 17 rounds in which T1/T2 changed and 19 in which readout did, against a minimum of 20 |
  | H2 | failed | 24 h over 720 h: 0.86, 0.74 and 0.75 on the GHZ and QFT circuits, 0.39 on the circuit of 400 identity gates |
  | H3 | passed | a readout refresh removes 92% and 98% |
  | H4 | passed | a gate-error refresh removes 38%, a readout refresh 33% |
  | H5 | passed | a T1/T2 refresh removes at most 7% |
  | H7 | passed | a T1/T2 refresh removes 77%, 89% and 92% at 20, 50 and 100 microseconds |
  | H8 | passed | 0 of 5,474 distances above their bound; the best single refresh named in 90.2% of 782 pairs |
  | H9 | passed | 47% of 10,942 changed readings within two standard errors |

  Two things this shows about the rules, both before the freeze. The not-evaluable outcome does
  its work: eighteen days with about one round a day do not reach H1's minimum. And H2, with
  the pilot's threshold, fails in this stretch on one circuit: on the circuit of identity gates
  the 24-hour distance is 0.028 against 0.065 in the pilot, while the 720-hour distance is
  unchanged. The share of the loss that arrives within a day seems to depend on how often the
  device is recalibrated. This is exploratory data, so the author may reword H2 before the
  freeze or leave it and let it be tested; the rehearsal is recorded here either way. A first
  attempt at the rehearsal ended with a memory error while a test run shared the computer's
  16 GB; alone it completed.

- The replay, checked by outcome (2026-12-10, with the author's permission to download the
  file). `train-00000-of-00001.parquet` at revision `0c298c2`, 98,141,114 bytes, SHA-256
  `dbb53131...fcc73` as recorded in `results/stage3-prep`. `scripts/replay_device.py` read
  `ibm_fez` rows up to the exploratory cut-off and nothing else: 9,685,825 events from
  2025-05-16 to 2026-10-23, of which 212,289 flagged as failed calibrations were left out. It
  wrote 126 documents and 515 hourly states in 1.1 minutes. `scripts/confirm.py` was then run
  twice over the same period, after 2026-10-09 until 2026-10-23, on the replay and on the
  archive, with 28 evaluation times each and the same two left out:

  | | Archive | Replay | Statistic, archive against replay |
  | --- | --- | --- | --- |
  | H1 | passed | passed | 1.000 and 1.000 (94 and 73 rounds in which readout changed) |
  | H2 | failed | passed | lowest circuit 0.53 against 0.66; threshold 0.60 |
  | H3 | passed | passed | 0.939, 0.970 against 0.934, 0.965 |
  | H4 | failed | failed | gate error 0.37, readout 0.54 against 0.39, 0.59 |
  | H5 | passed | passed | at most 0.03 against at most 0.14 |
  | H7 | passed | passed | 0.769, 0.899, 0.902 against 0.769, 0.891, 0.887 |
  | H8 | passed | passed | 0.896 against 0.899; none exceeded in either |
  | H9 | passed | passed | 0.500 against 0.496 (7,702 and 6,644 changed readings) |

  The replay gives the archive's outcome on seven of the eight, and on H3, H7, H8 and H9 the
  statistic itself to within 0.02. It is not the archive: it holds the state at the exact
  evaluation time where the archive holds the last hourly file, it has fewer readout rounds,
  and its median distances differ by up to a quarter at 24 hours (0.028 against 0.035 on one
  circuit). A statistic that lies near its threshold can therefore fall on the other side, as
  H2's did. On another device there is no archive to say which side is right.

  The same two runs show something about the hypotheses themselves. H2 and H4 are not stable
  over two to three weeks of the exploratory archive: H2 failed in this stretch and in the
  rehearsal's, each time on a different circuit, and H4 failed here and passed there by five
  points, where over the pilot's six months it passed by nineteen. H3, H5, H7, H8 and H9
  passed in every stretch looked at, with room. The held-out period of `ibm_fez` is four weeks
  long. Whether H2 and H4 keep the standing of the others in the freeze is the author's
  decision; these looks are exploratory and are recorded here so that the decision is made
  with them in view. The author decided the same day to mark H2 and H4 as secondary, with
  their thresholds unchanged (`PROTOCOL.md` section 4).

## Related docs

- `PROTOCOL.md`, all sections; `ROADMAP.md` stages 1 to 3
- `docs/implementations/2026-11-13-stage5-sweep-and-shift-bound.md`
- `docs/implementations/2026-11-13-public-dataset-replay.md`
- `results/pilot`, `results/stage5`, `results/stage3-prep`, `results/hardware-sizing`
