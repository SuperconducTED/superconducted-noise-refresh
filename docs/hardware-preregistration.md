# Hardware test of readout staleness: pre-registration

State of this document. Draft. Nothing here is registered. It binds when a commit titled
`hardware: pre-register` lands, and that commit must come before the first job of the series.
Section 9 lists what is decided and what is still open; the document cannot be registered
while any open item there is unsettled. Every number below is exploratory (`PROTOCOL.md` section 3) and comes from
`results/hardware-sizing`.

Refreshed on 2026-12-11, after `protocol: freeze` (commit `a79f17f`, 2026-12-10). Section 9 was
rewritten: it now separates what is decided from what is still proposed. The passages marked
"proposed" in the other sections are the author's to settle and are listed there.

What is known as this draft is written, and will be known at registration. The confirmatory
simulation results on held-out `ibm_fez` (2026-11-13 to 2026-12-10, `results/stage2`) have been
read: a readout refresh removes over 90% of the 7-day distance of the GHZ circuits, and over
half of the 7-day changes between readout readings are within their own estimation noise. The
other devices of stage 3 are being scored; which of their results are known is added here at
registration. Two trial jobs have run on `ibm_fez` (section 8); their
status, charge, times and validity were read, their counts and saved properties were not. No
count of any job has been opened.

## 1. Question

Question 5 of the protocol, for readout: at the moment a circuit runs, is the device closer to
the newest readout calibration than to an older one, and by how much?

The study's staleness distances are measured between two models. That is not yet a statement
about the device, because a reading is an estimate from a finite number of shots. Every
assignment probability in the archive lies on a grid of 1/4096. Round by round, the new
readings fit counts out of 4,096 shots in 570 of 732 device-wide rounds, out of 2,048 in 145
and out of 1,024 in 17; the archive does not state the shot count. Measured against two
4,096-shot estimates, the least noisy of the three, 55% of the readings on the study's chain
that changed over 7 days moved by less than two standard errors, and 12% by more than five.
The test measures how much of the change between readings the device confirms.

## 2. What is run

- Device: `ibm_fez`.
- Qubits: the study's chain, physical qubits 0 to 9 (the first path of 10 qubits from qubit 0),
  the same for the whole series.
- Two circuits on those qubits, written directly in the device's gates so that no transpiler
  pass changes them. Zeros: measure all ten. Ones: an `x` on each, then measure all ten.
- A third circuit, decided by the author on 2026-12-10: a GHZ state on the first five qubits of
  the chain, 0 to 4, measured. It is written in the device's gates (`rz`, `sx`, `cz`) and is,
  instruction for instruction, the study's "GHZ, 5 qubits" circuit
  (`noise_refresh.hardware.ghz_circuit`; a test asserts the identity). It takes no part in the
  primary outcome or the verdict; section 6 says what is reported from it.
- One run is one Sampler job holding the three circuits, with the same number of shots each. A
  fingerprint of each circuit sent is stored with every run.
- Options, stated even where they are the default: no gate twirling, no measurement twirling,
  no dynamical decoupling, no error mitigation, the device's default repetition delay, qubits
  initialised before each shot, classified measurement.
- Schedule: runs are submitted at fixed UTC times every day for a fixed number of days from
  the first job. Proposed: 2 runs a day (06:00 and 18:00 UTC) and 21 days. Shots: 8,192,
  decided by the author on 2026-12-10 (section 8 says why not 16,384).
- Stored with each run: the job identifier, the times the service reports for it, the options
  sent, the counts of the three circuits, and the device properties as served at submission.
- Stored after each run (added 2026-12-11): the device properties as of the moment the run
  executed and as of 6, 24, 168 and 720 hours before it, asked of the service by
  `scripts/hardware_documents.py`. These are the documents the old readings come from
  (section 3). No job is submitted for them and nothing is charged.
- Counts, saved properties and these documents stay outside the repository and unopened until
  the series has ended. Nothing is scored before that. `scripts/hardware_outcome.py` without
  `--unseal` lists the runs from their job records alone and may be run at any time.

Jobs are submitted by the author from the author's own IBM Quantum account. No credential
enters the repository.

No job of the series has been run; two trial jobs have (section 8), into a folder of their own
that is not part of the series. `scripts/hardware_collect.py` submits the runs and stores what
comes back without opening it. Since 2026-12-09 a series is a
scheduler starting `hardware_collect.py --once` at the fixed times: each start submits one run
and exits, and what has been charged is kept in a ledger beside the runs, so the budget holds
across starts (`docs/implementations/2026-12-09-collector-single-run-and-ledger.md`). On 2026-11-14 a pilot on an
account shared with another experiment was prepared and then not run: the service reported
that account's usage period as a rolling 28 days, so any use would have come out of the other
experiment's allowance. Nothing was submitted; only the account's usage figures and the
device's status were read.

## 3. Readings

A reading is one qubit's `prob_meas0_prep1` or `prob_meas1_prep0` with the calibration date
the device attaches to it.

- Newest reading of a run: the latest reading calibrated before the job started executing, by
  the time the service reports. Proposed on 2026-12-09, and the author's to settle: that time
  is the start of the first execution span in the job's result, in UTC, which
  `scripts/hardware_collect.py` now stores with each run. It is not the job's `running`
  timestamp: in the trial job of that day the service marked the job as running at 09:38:22
  and the device ran its circuits from 09:40:25 to 09:40:27.
- Old reading at lag L: the latest reading calibrated at least L before that moment.
- Lags: 168 hours is primary, the lag of H3 to H5. 6, 24 and 720 hours are secondary.
- Age is counted from the reading's own calibration date, not from the time a snapshot was
  archived. In 120 archived files spread over the exploratory period, the chain's readout was
  a median of 3.8 hours old by its own date, and more than 18.6 hours old in 5% of them.
- Source (proposed on 2026-12-11; section 9, item 4): the documents stored for the series and
  no others. The document as of a run's execution holds the latest reading published before
  it, and the document as of a lag before it the latest reading published at least that lag
  before it. All stored documents are pooled and the reading is picked by its calibration date,
  never by which document it came from.
- A reading is published shortly after its calibration date, not at it. In the one case probed
  (2026-11-01, exploratory), a reading dated 01:37:08 UTC was absent from the document as of one
  minute later and present in the one as of five minutes later. A run that executes inside
  that gap gets the previous reading as its newest unless a later stored document carries the
  new one. With about four readout rounds a day and a gap of a few minutes, that concerns on the
  order of one run in a hundred; it is not corrected for.
- Order of the pool, which matters only where one calibration date carries two values: run by
  run in the order of submission, the properties saved with the run first, then its documents
  from the shortest lag to the longest (`noise_refresh.series.document_paths`).
- A reading that no stored document carries is missing, and its entry is left out (section 7).

## 4. Score and primary outcome

Notation, for run r, qubit q and direction k (read 0 after preparing 1, read 1 after
preparing 0):

- m: the measured frequency. From the ones circuit, the share of shots in which q reads 0;
  from the zeros circuit, the share in which it reads 1.
- n and o: the newest and the old reading.
- An entry (r, q, k) is usable when both readings exist and are below 0.5.
- Offset b(q, k): the median over runs of m - (n + o) / 2 on usable entries. It estimates a
  constant difference between this measurement and the calibration's own procedure, and the
  midpoint treats both readings alike.
- Contrast: |m - b - o| - |m - b - n|. It is positive where the newest reading is closer.
- Change: |n - o|.
- A day is the UTC day on which a run started executing. A day's share is its summed contrast
  divided by its summed change, over the usable entries of its runs. A day on which no usable
  reading changed has no share.

Primary outcome: the median over days of the day's share, at a lag of 168 hours. It is 1 if the
device sits at the newest reading and 0 if the newest reading is no closer than the old one.

Interval: days are resampled with replacement 10,000 times (seed 0) and the 5th and 95th
percentiles of the resampled medians are taken.

Verdict, one of three:

- Better: the interval lies above 0.
- No advantage above the margin: the interval lies below the margin and not above 0.
- Inconclusive: anything else.

An interval that lies between 0 and the margin counts as better; the share is reported with it.
Proposed margin: 0.25, that is, the device confirms less than a quarter of the change between
readings.

Coded and tested in `noise_refresh.hardware` before any count exists: the measured
frequencies, the offset, the contrast, the share, the interval and the verdict, and since
2026-12-09 the choice of the newest and the old reading by calibration date (`readings_at`),
the assignment of runs to UTC days (`utc_days`) and the 14-day minimum of section 7
(`primary_outcome`). Coded and tested on 2026-12-11, on invented runs only: reading the stored
runs back, deciding which count, pooling the documents, and printing the outcome and
everything section 6 lists (`noise_refresh.series`, `scripts/hardware_outcome.py`). A test
checks that an invented series gives the same primary outcome through the files as directly
from the arrays it was made of. The registration commit records the analysis together with the
scripts that submit the runs and store the documents.

Proposed, and the author's to settle before registration: where one calibration date carries
two values among the stored documents, the first document's value is taken, in the order of
section 3, and the number of such entries is reported. That is what the code does now.

The score reads the two assignment probabilities themselves and builds no model, so the open
choices of model and of unusable qubits (`PROTOCOL.md` section 7, decisions 2 and 3) do not
enter it.

## 5. Hypothesis and pass rule (proposed)

On `ibm_fez`, the newest readout reading is closer to the measured assignment probabilities
than a reading 7 days old.

- Passed: the verdict is "better".
- Failed: the verdict is "no advantage above the margin".
- Otherwise it is reported as inconclusive, and not as either.

`PROTOCOL.md` is frozen and its section 6 leaves the hardware test to this document, so the
hypothesis is named here and not in section 4 of the protocol. Proposed name: HW1.

## 6. Reported without a verdict

All of the following is coded in `noise_refresh.series` and printed by
`scripts/hardware_outcome.py` (2026-12-11).

- The pooled share: summed contrast over summed change across all days.
- The share with the squared loss, and with the absolute loss without removing the offset, each
  both as the median over days and pooled.
- The lags of 6, 24 and 720 hours.
- The share within small changes (under two standard errors of two 4,096-shot estimates) and
  within large ones (over five).
- The offset b for each qubit and direction, with its sign.
- Both readout conventions: the mean absolute error of the newest reading with the two
  assignment probabilities, and with the single `readout_error` used for both directions.
- The mean absolute error of the newest reading by its age at the run, in three groups: under 6
  hours, 6 to 24 hours, 24 hours or more.
- The total variation between the measured output frequencies of the first five chain qubits
  and the output the readings predict, taking the qubits as independent, for the newest and
  for the 168-hour-old readings, with the sampling floor beside them. Median over runs.
- From the GHZ circuit (added 2026-12-10; proposed, and the author's to settle before
  registration): the total variation between the measured output frequencies and the output of
  the study's model built from the newest calibration, and from one 168 hours older, per run,
  with the sampling floor of 8,192 shots beside both; and the same distance between the two
  models. Medians over runs.
  - The model is the one `PROTOCOL.md` froze on 2026-12-10, built by the same calls as the
    pilot's "GHZ, 5 qubits" circuit (`noise_refresh.series.model_distribution`).
  - Proposed on 2026-12-11: the model of the newest calibration is built from the document as
    of the run's execution, and the old one from the document as of 168 hours before it. This
    is how the study compares two models: one whole document against an older whole document.
  - A run is left out of this part, with its reason counted, when its GHZ counts are missing or
    short, when one of the two documents was not obtained, or when the frozen builder cannot
    build a model from one of them.

## 7. Exclusions and stopping

- A run counts if its job completed and returned the requested shots for the zeros and the ones
  circuit. A run that does not is not replaced.
- Proposed on 2026-12-11, with the third circuit in mind: a GHZ result that is missing or short
  does not remove a run from the readout test; the run is left out of the GHZ distances only.
- A run is scored at the time it executed, however long it queued.
- Proposed on 2026-12-11: a job still unfinished 11 hours after its submission is cancelled, so
  that the next scheduled start does not find an open run and refuse to submit. It is counted as
  a run that did not complete and is not replaced.
- Proposed on 2026-12-11: a run whose result carries no execution span is left out and counted.
  The time it was submitted is never used in its place. The first trial job is such a run.
- Proposed on 2026-12-11: a run that sent other circuits, or to other qubits, than the first run
  that counts is left out and counted. Every run stores a fingerprint of each circuit it sent.
- A trial job is not a run of the series. The two that exist are stored in a folder of their own.
- An entry is left out when either of its readings is missing or at 0.5 or above. The number
  left out is reported. In the exploratory archive 79 chain readings, in 23 of 2,926 files, are
  that high.
- The series ends on the planned day, whatever has been collected. It is neither extended nor
  cut short, and no count is looked at before it ends.
- Proposed on 2026-12-11: a scheduled start that submits no job is not made up at another time.
  The scheduler is set not to run a missed start late. The number of such starts is reported.
  Over 21 days that include the New Year this is the likeliest way to lose runs: the series is
  started by the author's own computer, which has to be awake at both hours of every day.
- If fewer than 14 days have a share, the result is inconclusive by rule.

## 8. Sizing

What the device does is unknown, so the archived readings were replayed under six assumptions
about it (`scripts/hardware_sizing.py`, 300 simulated series each). The table is for the
design as first proposed: 168 hours, 2 runs a day, 21 days, 16,384 shots, margin 0.25. The series
will run at 8,192 shots, which was not simulated; it lies between the 4,096 and the 16,384 that
were, and the verdicts did not differ between those.

| Assumed device | Better | No advantage | Inconclusive | Share, median [5%, 95%] |
| --- | --- | --- | --- | --- |
| Sits at the newest reading | 100% | 0% | 0% | 0.88 [0.84, 0.91] |
| The newest reading is a 4,096-shot estimate of it | 100% | 0% | 0% | 0.75 [0.69, 0.81] |
| Follows a reading only where it is far from the slow level | 100% | 0% | 0% | 0.51 [0.39, 0.65] |
| Sits at the slow level (28-day median of the readings) | 2% | 88% | 10% | -0.01 [-0.19, 0.12] |
| At the newest reading, measured 0.01 higher | 100% | 0% | 0% | 0.85 [0.80, 0.89] |
| At the newest reading, measured 0.03 higher | 100% | 0% | 0% | 0.82 [0.76, 0.86] |

What the sizing shows:

- Score. Of six ways of scoring, only the absolute loss with the offset removed gave the
  intended verdict under every assumption. Without removing the offset, a measurement 0.03
  higher than the calibration's own was called better in 48% of series. With the squared loss,
  a device at the slow level was left inconclusive in 65% of series, because a few large
  changes decide a sum of squares.
- Days. With the device at the slow level the verdict is "no advantage" in 55% of series at 7
  days, 79% at 14, 88% at 21 and 96% at 28, and wrongly "better" in 9%, 3%, 2% and 2%. Under
  the other five assumptions it is "better" in every series from 14 days on. This is the reason
  for the 14-day minimum of section 7.
- Shots. The verdict does not depend on the shots between 4,096 and 65,536, because large
  changes carry it. Shots decide how well the small changes are resolved: with the device
  exactly at the newest reading, the share within small changes reads 0.51 at 4,096 shots, 0.67
  at 16,384 and 0.76 at 65,536, where 1 is the true value.
- Runs a day. With the device at the slow level, "no advantage" is returned in 80% of series
  at 1 run a day, 88% at 2 and 90% at 4.
- The share reads below 1 even for a device exactly at the newest reading (0.88), because the
  measured frequency has shot noise of its own.

The sizing says what the test would report under each assumption. It does not say which
assumption holds, and the simulated series overlap, since they are drawn from 118 days of one
device.

The device's readout rounds changed shortly before the cut-off. Before 2026-10-27 there were
4.3 rounds a day, 568 of 713 on the 1/4096 grid. From that day to the end of the archive there
were 1.1 a day, 16 of 19 on the 1/1024 grid, and none after 2026-11-09. The simulated series
lie almost entirely before that day, so the sizing describes the earlier pattern. If the later
one continues, readings are renewed about once a day and each is a coarser estimate.

How few rounds the design tolerates was simulated on synthetic readings, with no device and no
archive (`scripts/hardware_sparse_rounds.py`, `results/hardware-sparse-rounds`, added
2026-12-09). The device there is invented and matches the archive's changes in no row, so only
what holds for every device simulated is taken from it. From one round in two days upwards
every day has a share, and a device that never moves is called "no advantage" in 89% to 98% of
300 series and wrongly "better" in 2% to 7%. At one round in ten days about half the days have
no share and two series in three are inconclusive whatever the device does; with no round
inside the lag and the series no day has a share. For a device that moves, the share and the
verdict depend on how much it moves and on the shots behind a reading: at one round a day and a
moderate drift, "better" in every series with 4,096-shot readings and in 77% with 1,024-shot
ones. Whether the device renews its readout now was held-out information when this was written,
and a condition for starting the series was proposed, checked on calibration dates alone.

Since the freeze that question has an answer from the confirmatory run itself, with no further
look (`results/stage2`, held-out `ibm_fez`, 2026-11-13 to 2026-12-10). H1 counted 113 readout
rounds in those 27 days, about four a day, 99% of them renewing more than three quarters of the
device's readout readings. H9 counted 13,754 readings of the ten-qubit chain that differed from
the same reading 168 hours earlier. The rare rounds of early November did not continue.
Proposed on 2026-12-11: no starting condition. What the device does during the series itself
stays unknown until the series ends; the 14-day minimum of section 7 covers a series in which
too few days have a changed reading.

Cost. One shot repeats every 251.7 microseconds (default delay, `x` and `measure`), so a run
of two circuits executes in 2.1 seconds at 4,096 shots, 8.2 at 16,384 and 33.0 at 65,536. The
proposed series of 42 runs executes in 5.8 minutes. This is shots times the repetition period;
what the service charges for a job is not known here. The account checked on 2026-11-14 is
allowed 600 seconds in any 28 days, which would cover the series only if the charge stays close
to the execution time.

One job has been run (2026-12-09, the author's own account, the small first job of the
collector: two circuits, 1,024 shots, ten qubits). Only its status, its charge, its times and
the yes or no on validity were read; its counts and saved properties are unopened. The service
reported 0.529 seconds of circuit execution, one execution span of 1.607 seconds, and a charge
of 3 seconds, which is what the account's remaining usage fell by. A job therefore costs more
than its execution time, by something between 1.4 and 2.5 seconds here; whether that part
grows with the shots is not known from one job. If it does not, a run of 16,384 shots executes
in 8.5 seconds and is charged about 11, and 42 runs about 462 of the 537 seconds that remain
after the reserve; a run of 8,192 shots is charged about 7, and 42 runs about 294.

The author chose 8,192 shots with the GHZ circuit over 16,384 shots without it (2026-12-10).
Three circuits of 8,192 shots execute in about 6.4 seconds; on the same assumption a run is
charged 8 to 9 seconds and 42 runs 336 to 378 of the 537. Three circuits of 16,384 shots would
need 630 to 672 and do not fit. What is given up is resolution within small changes: for a
device exactly at the newest reading the share within small changes reads 0.51 at 4,096 shots
and 0.67 at 16,384.

A job of this size was run on 2026-12-10, into the trial folder and apart from the series: three
circuits of 8,192 shots executed in 6.36 seconds, in one execution span of 7.47 seconds, and
were charged 9 seconds. With the first job (0.53 seconds executed, 3 charged) the charge is the
execution time plus about 2.5 seconds, rounded up. 42 runs are then 378 seconds. The account
has 588 seconds left in its rolling 28 days, 528 after the reserve, so the series leaves about
150 seconds unused. Of this job too, only status, charge, times and validity were read.

## 9. Decided, and open before registration

Rewritten on 2026-12-11. The first table is closed. The second is what the author still has to
settle; each row carries a proposal, and the document cannot be registered while a row is open.

### Decided

| Item | Decision | When |
| --- | --- | --- |
| The route of `PROTOCOL.md` section 6 | The author's own jobs, from an account of the author's own | 2026-12-09 |
| The account | `noise-refresh`, open plan, separate from the team's. 600 seconds (10 RU) in a rolling 28 days, reaches `ibm_fez`; 588 seconds were left after the two trial jobs | 2026-12-09 |
| Shots and circuits | 8,192 shots; zeros, ones and a 5-qubit GHZ circuit in every run | 2026-12-10 |
| What one run is charged | 9 seconds, measured on a job of the series' own size; 42 runs are 378 seconds (section 8) | 2026-12-10 |
| Whether jobs may start before `protocol: freeze` | No longer a question: the freeze exists (commit `a79f17f`, 2026-12-10) | 2026-12-10 |

### Open, each with a proposal

| # | Item | Proposed |
| --- | --- | --- |
| 1 | Runs a day and days | 2, at 06:00 and 18:00 UTC; 21 days |
| 2 | First and last day of the series, written into this document at registration | The first 06:00 or 18:00 UTC after the registration commit; the last run 21 days later |
| 3 | The margin and the pass rule | 0.25; section 5 |
| 4 | Where the readings come from | The documents stored for the series from the author's own account, and no others (section 3). See below |
| 5 | The primary lag | 168 hours |
| 6 | The moment a job executed | The start of the first execution span of its result, in UTC (section 3) |
| 7 | One calibration date with two values | The first document's value, in the order of section 3; the number of such entries is reported |
| 8 | A run without an execution span, or one that sent other circuits | Left out and counted (section 7) |
| 9 | A missing or short GHZ result | The run stays in the readout test and is left out of the GHZ distances (section 7) |
| 10 | What is reported from the GHZ circuit, and from which two documents its models are built | Section 6; the document as of the run and the one as of 168 hours before it |
| 11 | A condition for starting the series | None (section 8) |
| 12 | The name of the hypothesis | HW1, named in this document (section 5) |
| 13 | When the documents are asked for | After every run, by the same scheduler; a document that was not obtained leaves its entries out |
| 14 | When the counts are opened | Once, after the last scheduled run, by `scripts/hardware_outcome.py --unseal` |
| 15 | A second pair of circuits measuring all 156 qubits, reported without a verdict | Not included; it doubles the cost |
| 16 | A job that is still queued when the next run is due | Cancelled 11 hours after submission and not replaced (section 7) |
| 17 | A scheduled start that submits no job: the computer was off or asleep, the service did not answer, or the ledger refused | Not made up at another time; the number of such starts is reported (section 7) |
| 18 | A fault found in the code of the series after the counts are opened | Fixed in a commit that says so in its title, with the outcome before and after both reported; no rule of this document changes. This is the rule of section 8 of `PROTOCOL.md` |

Item 4. Two sources were possible: the study's archive, which depends on a collector the author
does not run, and the author's own account. The account was tried in two steps, both on a date
inside the exploratory period.

- 2026-12-10: asked for `ibm_fez` as of 2026-11-01 12:00 UTC, the service returned a document
  last updated at 11:48 UTC that day, with every readout date before the moment asked for. Only
  dates were read.
- 2026-12-11: the same request was compared with the archived file of that time
  (`20261101T115511000000Z`). All 20 readout readings of the chain agree, in value and in
  calibration date, with a largest difference of 0. The study's model built from the served
  document gives the output of the archived file's model for the GHZ circuit, total variation 0.

So the service's document for a past date is the archive's document of that date, and a series
that starts with no stored documents of its own can obtain the reading 168 hours before each
of its runs. How far back the service answers is known only by example: on 2026-12-11 it
answered for 2026-11-10, 31 days back, when the documents of the second trial job were stored.
That is the reason for item 13: a document is asked for soon after its run and not at the end
of the series.

Item 14. Until then `scripts/hardware_outcome.py` is run without `--unseal`: it reads each
run's job record only and prints how many runs count, which days they cover and which
documents are stored.

## 10. What the test cannot show

- Its verdict is about readout only. It says nothing about stale gate errors or stale T1 and T2.
  The GHZ circuit is reported beside it without a verdict: one circuit on five qubits cannot
  carry one, and its distance from a model mixes stale calibration with everything else the
  model leaves out.
- It covers ten qubits of one device, prepared all in 0 or all in 1.
- Measuring ten qubits together may differ from the calibration's own procedure, which the
  archive does not describe. A constant difference is estimated and removed (the offset); a
  difference that varies from run to run is not, and lowers the share.
- The offset cannot tell a constant difference of the measurement from a gap between two
  readings that keeps one sign through the series. For a qubit whose newest reading stands the
  same amount above its old one in every run, half the gap is removed and the entry confirms
  nothing, even if the device sits at the newest reading (added 2026-12-09; a test states it).
  This lowers the share where readings are renewed rarely.
- The measured value includes the error of the `x` gate and decay during the measurement.
- A device that confirms the readings confirms the model's readout input. It does not confirm
  the model's output on other circuits.
