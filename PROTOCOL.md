# Study protocol

**Working title.** What a stale calibration costs a simulator noise model, and which fields
are worth refreshing.

**State of this document.** Frozen. Sections 2 to 6 and section 8 are binding from the commit
titled `protocol: freeze` that introduces this sentence, and section 8 says what may still
change. The code that scores the hypotheses is the code at that commit: `noise_refresh.confirm`,
`scripts/confirm.py`, `scripts/replay_device.py` and what they call. No held-out data of
section 3 was read before it.

## 1. Questions

1. How do calibration changes arrive: a few components at a time, or whole families at once?
2. How does the output of a noise model degrade with the age of the calibration it was built
   from?
3. Which calibration family carries that degradation, and how does the answer depend on the
   circuit?
4. Given 1 to 3, what is the cheapest refresh rule that keeps a model within a stated distance
   of the current one, and does forecasting the next calibration improve on it?
5. Does any of this hold against the device itself, and not only against the newest model?

## 2. Definitions

- **Family.** `t1t2` (each qubit's T1 and T2), `readout` (each qubit's two assignment
  probabilities), `gate_error` (each gate's reported error, analysed per gate type).
- **Model.** `noise_refresh.models.build_model`: the engine's thermal-relaxation channels
  composed with a depolarizing error sized by Aer's own rule so that each gate's infidelity
  equals its reported error, plus per-qubit readout error from the two assignment
  probabilities, plus thermal relaxation on `delay` instructions for their duration (added
  2026-11-13). A qubit with missing T1 or T2, or with T2 > 2 T1, receives no error.
- **Standard model.** `noise_refresh.standard.standard_model`: Aer's
  `NoiseModel.from_backend` on the backend that IBM's own converter builds from a snapshot.
  Section 7 lists how the two differ. Which of them the confirmatory runs use is not decided.
- **Current model at time t.** The model built from the newest snapshot at t.
- **Model stale by L.** The model built from the newest snapshot at least L older than t.
- **Distance.** Total variation between exact output distributions (density-matrix
  simulation, readout applied analytically), so no sampling noise enters.
- **Sampling floor.** Mean distance between two independent 4,096-shot samples of the current
  model's distribution. Reported beside every distance as a scale.

Added for the freeze (2026-12-10). Each is a function of `noise_refresh.confirm`, named in
brackets.

- **Evaluation times.** 00:00 and 12:00 UTC of every day of a device's period. The calibration
  in force at an evaluation time is the newest one at or before it; two evaluation times with
  no new file between them count once (`grid_indices`).
- **Left out.** An evaluation time is left out, and counted, when a calibration of one of the
  lags does not exist, when a model cannot be built, or when a qubit of the circuits' chains
  has no usable T1 and T2 in the current calibration or in the calibration of any lag
  (`eligible`). The last rule keeps out the evaluations in which the engine's skip rule
  switches a qubit's whole error off.
- **Lags.** 1, 6, 24, 168 and 720 hours. Attribution, one family refreshed at a time, is at
  168 hours.
- **A family changed.** Between the current calibration and the one 168 hours older, at least
  one value of the family differs on the circuit's qubits; for gate error, on a gate whose
  qubits all belong to the circuit's chain (`family_changed`).
- **What a refresh removes.** One minus the median distance left after the refresh over the
  median distance with everything old, both medians taken over the evaluation times counted.
  A ratio of medians, as in the pilot's tables (`removed`).
- **Chains.** On every device: the first path of ten qubits from qubit 0, of which five-qubit
  circuits use the first five, and for the second GHZ circuit the first path of five qubits
  from qubit 60 (`circuits.find_chain` on the edges of the newest calibration).
- **Outcomes.** A hypothesis on a device is passed, failed or not evaluable. Not evaluable
  means that the period holds fewer than the stated number of evaluation times, rounds, pairs
  or readings of the kind the hypothesis is about. It is reported as such and never counted as
  passed or failed.

## 3. Exploratory and held-out data

Everything measured so far is exploratory: `ibm_fez`, `calibration-data` at
`00c9a1c7229f2cf2488656575d2722c63ad8cdd5`, snapshots up to 2026-11-13T11:07:46Z.

Held out, and not read by anyone on this study until the freeze:

- `ibm_fez` snapshots after 2026-11-13T11:07:46Z.
- Every other device in the public `qiskit-calibration-drift` dataset.

Not used at all: the public dataset's `ibm_fez` rows from before the archive's first file
(2026-05-13). They are neither exploratory nor part of any confirmatory period.

**What has been seen of the held-out period before the freeze.** No held-out calibration value
has been read. These are the contacts there were, recorded so that a reader can judge them:

- 2026-12-09, literature search. It read the public dataset's card, which says in words that
  the families of the other devices are calibrated on separate schedules and that gates cycle
  device-wide; this bears on H1. It read the summary of a preprint of 2026-11-24 that measures
  readout on `ibm_fez`, `ibm_kingston` and `ibm_marrakesh` against published values
  (Zenodo 10.5281/zenodo.24514868), and the README of a course-project repository on queue
  delays of 1 to 48 hours. None of these was opened further.
- 2026-12-09 and 2026-12-10, the author's own account. Four requests for the account's usage
  and the device's status. Two trial jobs on `ibm_fez`, of which status, charge, times and a
  yes or no on validity were read; their counts and saved properties are unopened. One request
  for the device's properties at 2026-11-01, inside the exploratory period, of which dates were
  read.
- The identifier, date and title of the newest commit of the archive's branch, read on
  2026-12-09 to see that the collector still runs and on 2026-12-10 to name the ref above. The
  second title says that one new document was added that morning.
- 2026-12-10, the public dataset. Its listing was read for the newest revision's identifier,
  date, file size and hash. The file at the revision named above was downloaded, and of it only
  the `ibm_fez` rows calibrated up to the exploratory cut-off were read, to check the replay
  against the archive.

The confirmatory periods, fixed here:

- `ibm_fez`: after 2026-11-13T11:07:46Z, up to the last file of the engine's
  `calibration-data` branch at `5b227ec7754bcb2fe1e5d57ed051f4305ff67e76`, a commit of
  2026-12-10T09:57:11Z.
- Every other device of the public dataset that reports a `cz` gate error
  (`public.list_backends`): from 31 days after the device's first event, so that a calibration
  720 hours old exists, to its last event. The dataset is Hugging Face
  `phanerozoic/qiskit-calibration-drift` at revision
  `0c298c2ba07f9b230a81a0e5fa8d993dcd2cf37d`, file `data/train-00000-of-00001.parquet`,
  98,141,114 bytes, SHA-256
  `dbb53131a6c2c96732e5be070c6ad1621b7d90cb052298975d78d6bbd86fcc73`. Its `ibm_fez` rows end
  on 2026-10-23, and every device is read up to 2026-10-24T00:00:00Z. This is the revision the
  replay was checked against the archive with; later revisions exist and are not used.

## 4. Hypotheses

Frozen with the commit. H1 to H5 are the pilot's, with the same thresholds; their evaluation
sets and the not-evaluable rule are stated here for the first time. H7 to H9 were added on
2026-12-10, after the exploratory data, and their thresholds were set with the exploratory
result files open; the last column says where each exploratory value comes from. There is no
H6: forecasting against change detection is not part of this freeze, and cannot later be
called confirmatory on these periods.

**Primary and secondary.** H1, H3, H5, H7, H8 and H9 are primary. H2 and H4 are secondary,
decided by the author on 2026-12-10, before the freeze and with their thresholds unchanged. The
reason is in the exploratory data: scored over two stretches of two to three weeks of the
exploratory archive, H2 failed in both, each time on a different circuit, and H4 failed in one
and passed the other by five points, while over the pilot's six months both passed
(`docs/implementations/2026-12-10-freeze-candidate-and-scoring-code.md`). The primary
hypotheses passed in every stretch looked at. What the standing means: the study's conclusions
are drawn from the primary hypotheses. A secondary hypothesis is scored by the same rules, on
the same evaluation times, and reported in the same table whatever its outcome; it is never
left out of a report, and its outcome is not used to support or to weaken a primary one.

| # | Hypothesis | Counted | Passes when | Not evaluable when | Exploratory value |
| --- | --- | --- | --- | --- | --- |
| H1 | T1/T2 and readout change in whole-family batches | Rounds: two consecutive hourly states of the period. For each of the two families, the rounds in which it changes | For every evaluable family, more than 75% of its components change in at least 90% of those rounds | A family has fewer than 20 such rounds; H1 is not evaluable if neither family is | 100% and 97% of rounds exceed 95% of components (pilot) |
| H2 (secondary) | Staleness loss is front-loaded | All evaluation times; the four pilot circuits | For every circuit, the median distance at 24 h is at least 60% of the median at 720 h | Fewer than 20 evaluation times | 70% to 86% (pilot) |
| H3 | Readout carries the loss on shallow circuits | The two 5-qubit GHZ circuits; evaluation times at which readout changed | On both circuits a readout refresh removes at least 70% of the 168-hour distance | Fewer than 20 such times on either circuit | 89% and 96% (pilot) |
| H4 (secondary) | Gate error overtakes readout as two-qubit gates accumulate | The QFT circuit; evaluation times at which gate error and readout both changed | The median distance left by a gate-error refresh is below that left by a readout refresh | Fewer than 20 such times | 48% removed against 29% (pilot) |
| H5 | T1/T2 is nearly redundant where gate error is reported and nothing waits | The four pilot circuits, none of which has a delay; evaluation times at which T1/T2 changed | On every circuit a T1/T2 refresh removes at most 25% of the 168-hour distance | Fewer than 20 such times on any circuit | at most 14% (pilot) |
| H7 | On delays T1/T2 carries the loss | Idle circuits on five qubits that wait 20, 50 and 100 microseconds; evaluation times at which T1/T2 changed | On every one a T1/T2 refresh removes at least 50% of the 168-hour distance | Fewer than 20 such times on any circuit | 87% and 95% at 20 and 100 microseconds (`results/stage5`) |
| H8 | The simulation-free bound holds and names the family to refresh | The 23 sweep circuits at every evaluation time; a pair is one circuit at one time | No measured distance exceeds its bound by more than 1e-9, and the family with the largest one-old bound is the best single refresh in at least 75% of pairs | Fewer than 100 pairs | 0 of 3,864 exceeded; 89.7% of 552 pairs (`results/stage5`) |
| H9 | Most changes between readout readings are within their own estimation noise | Every hourly state of the period; each readout reading of the ten-qubit chain against the same reading at least 168 hours older, where both are below 0.5 and differ | At least 40% of those differences are below two standard errors of two binomial estimates | Fewer than 200 such differences | 55% (`results/hardware-sizing`) |

Notes that are part of the rules:

- H8's first clause is a statement about the model `build_model` builds and is proved in
  `docs/implementations/2026-11-13-stage5-sweep-and-shift-bound.md`. A measured distance above
  its bound would be a fault in the code or the proof, and is reported as a failure of H8.
- H9's standard error assumes 4,096 shots a reading, or more where the device's readings in
  the period lie on a finer grid (`confirm.reading_shots`). It never assumes fewer, so it can
  only understate how many differences are within the noise.
- H3, H4, H5 and H7 count only evaluation times at which the family they are about changed. A
  hypothesis on what a refresh removes says nothing about weeks in which there was nothing to
  refresh. In the exploratory period 97% of the chain's readings changed over 168 hours, so
  the pilot's values were formed over almost all times.

**Across devices.** Each hypothesis is reported per device. It is said to hold across devices
when it passed on every device where it was evaluable, was evaluable on at least two, and one
of those is not `ibm_fez`. It is said not to hold when it failed on any device. Otherwise it is
undecided (`confirm.across_devices`).

A hypothesis that fails is reported as failing. No threshold, circuit, period or rule is
changed after the freeze.

## 5. Stages

1. **Freeze.** This document and the code that scores it; commit.
2. **`ibm_fez`, held out.** Export the archive at the ref named in section 3 and run
   `scripts/confirm.py` on the period of section 3.
3. **Other devices.** Replay each device of section 3 from the public dataset and run
   `scripts/confirm.py` on its period. Events the table flags as failed calibrations are left
   out of the replay. A document is replayed at every evaluation time and at each lag before
   it; H1 and H9 read the device's state at every full UTC hour.
4. **The method beyond the bound.** The refresh rule and its comparison with a level forecast
   stay exploratory in this study.
5. **Hardware.** Question 5. See section 6.

## 6. Hardware arm

Decided on 2026-12-09: the author's own jobs, from an account of the author's own. The test
has its own pre-registration, `docs/hardware-preregistration.md`, which binds with a commit
titled `hardware: pre-register`. This freeze does not wait for that registration and does not
depend on it. Counts and saved properties of hardware runs stay unopened until the series has
ended and this freeze exists.

## 7. Known gaps

Updated 2026-11-13 after exploratory work on stages 3 to 5. Section 4 was not changed by it.

- The "current model" is built from the newest reading, which the team's measurements show is
  a slowly moving level plus scatter. Agreement with it is not agreement with the device.
- **Delays.** The model now adds relaxation to `delay` instructions. H5 speaks of "every
  circuit of calibrated gates" and the exploratory sweep agrees with it there (T1/T2 old by
  itself costs at most 0.0011). On delays the same sweep has T1/T2 as the best single refresh
  from 5 microseconds of waiting for excited qubits, and from 20 microseconds for a held GHZ
  state, where readout is still slightly ahead at 5 (`results/stage5`). Whether H5 should name
  delays, and whether a hypothesis about delays is added, is open.
- **The model is not `from_backend`.** Gate and delay channels are the same to 2e-15 on the
  keys both carry (`results/stage4`). They differ in readout (two assignment probabilities
  here, the single `readout_error` there), in unusable qubits (no error here, T2 truncated or
  assumed there) and in gate sets. The readout difference moves outputs by a median of 0.013 to
  0.025, as much as the 7-day staleness the pilot measured. Run under both conventions
  (`results/readout-convention`), a readout refresh removes 87% to 96% of the 7-day distance on
  GHZ up to 5 qubits with assignment probabilities and 85% to 94% with the single error. Gate
  error leads on QFT either way and by either statistic, in 16 or 17 of the 24 files. The
  distance itself is 14% to 36% smaller with the single error on GHZ circuits of 2 to 10 qubits.
  H3 does not say whether "removes" is a ratio of medians or a median of per-file fractions; the
  ranges above cover both.
- **The skip rule can switch a qubit's whole error off.** A qubit whose T2 exceeds 2 T1 in one
  snapshot has no gate, delay or readout error in that snapshot's model. This happens to a
  chain qubit in 2 of 2,926 files for the first chain; 27 of the 156 qubits are affected at
  some time. `run_staleness` still applies the snapshot's readout to such a qubit; `run_sweep`
  does not, as the model would not.
- **Readings are estimates** (added 2026-11-14). Every assignment probability in the archive
  lies on a grid of 1/4096. Round by round, the new readings fit counts out of 4,096 shots in
  570 of 732 device-wide rounds, out of 2,048 in 145 and out of 1,024 in 17; the archive does
  not state the shot count. Measured against two 4,096-shot estimates, 55% of the first
  chain's readings that changed over 7 days moved by less than two standard errors and 12% by
  more than five (`results/hardware-sizing`). The distances of H2 and H3 are between two models
  and include this estimation noise; they do not say how far the device moved. A hardware test
  that would separate the two is drafted in `docs/hardware-preregistration.md`. It assumes the
  author's own jobs, which section 6 leaves open, and is not registered.
- **The readout rounds changed before the cut-off** (added 2026-11-14). Before 2026-10-27 the
  device's readout was renewed 4.3 times a day, mostly on the 1/4096 grid. From that day to the
  end of the exploratory period it was renewed 1.1 times a day, 16 of 19 rounds on the 1/1024
  grid, and not at all after 2026-11-09 (`results/hardware-sizing`). The pilot values of
  section 4 come almost entirely from the earlier pattern, and the held-out period begins in
  the later one.
- **Snapshots without a configuration.** 1,119 of the 2,926 archived snapshots carry none, and
  `from_backend` cannot be replayed on them without borrowing one from another snapshot.
- **The "QFT" benchmark has a single correct answer.** The QFT of the uniform superposition is
  the all-zeros string. The circuit measures accumulated gate error; it is not a circuit with
  a spread-out output, and the circuit list has none.
- **The bound was scored on the data it was developed on.** `noise_refresh.sensitivity` and
  the sweep circuits were written against the exploratory period. Section 4 has no hypothesis
  or pass rule for the bound yet.
- **Replaying the public dataset.** T1, T2 and readout fields are reproduced exactly on
  `ibm_fez`; gate errors are not always, because the table holds failed calibrations that the
  served documents did not keep (`results/stage3-prep`). The treatment of those rows has to be
  fixed before the freeze, and for other devices it cannot be checked against an archive. The
  table was read on 2026-11-13 for `ibm_fez` only, at a revision dated 2026-10-23, by a reader
  that applies the device and the time limit while the file is scanned.
- Device-wide build times are now measured with Aer's own builder, on one desktop machine.
- Two machines so far: a Linux cloud container with Python 3.13 (the pilot) and a Windows
  desktop with Python 3.12. The second reproduces the pilot's per-file distances to 1e-13. CI
  targets 3.11 and 3.12 and has not run yet.
- A full-text literature check exists as a draft (`docs/related-work-draft.md`) that has been
  spot-checked only. It names no paper that does this study, four that overlap in part, and
  one repository that was not read.

### How the freeze settles the decisions these gaps left open

Each line was drafted on 2026-12-10 and is the author's decision by the freeze commit.

1. **Readout in the confirmatory model:** the two assignment probabilities, as `build_model`
   installs them. Every exploratory value in section 4 was computed this way, and the hardware
   test scores these two numbers. The single-error convention is not part of the confirmatory
   analysis; `results/readout-convention` stands as exploratory.
2. **Unusable qubits:** the engine's skip rule stays in the model, and an evaluation time at
   which it applies to a qubit of the circuits is left out and counted (section 2). The
   alternative, Aer's truncation, would have changed the model after it was validated against
   `from_backend` and after every exploratory value was computed with it.
3. **The model:** `build_model`. Its gate and delay channels equal `from_backend`'s to 2e-15
   (`results/stage4`).
4. **H5 and delays:** H5 is about circuits without delays, as its wording now says, and H7 is
   the hypothesis about delays.
5. **The bound:** H8, on the 23 sweep circuits.
6. **Flagged failed calibrations:** left out of the replay. On the 24 `ibm_fez` documents
   checked, the replayed model's GHZ output then equals the archived model's on all of them
   (`results/stage3-prep`). A gate left without any gate error makes its evaluation time one
   at which no model can be built; it is left out and counted.
7. **The hardware pre-registration's open items:** settled in that document, not here
   (section 6).
8. **The change in the readout rounds on 2026-10-27:** no threshold is altered. The
   not-evaluable outcome is what answers it: if a device's readout is not renewed in a period,
   H1 for readout, H3 and H4 are not evaluable there, and they are not failed.

## 8. After the freeze

- A fault in the frozen code that is found after the freeze is corrected in a commit that says
  so in its title. If any held-out data had been read by then, the output of the frozen code
  and of the corrected code are both reported.
- Nothing else changes: not a threshold, not a circuit, not a period, not the evaluation
  times, not the minimum counts.
- An analysis that this document does not name may be run and reported, marked exploratory.
