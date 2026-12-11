# 2026-12-11: hardware-series-outcome-and-documents

## Problem / Motivation

Roadmap stage 6, the hardware test of readout staleness. The pre-registration draft
(`docs/hardware-preregistration.md`) could not be registered, for three reasons.

1. The script that reads the stored runs and prints the outcome did not exist. A registration
   that does not pin the code that will score the counts leaves the scoring open until after
   the counts are seen.
2. Nothing stored the documents the old readings come from. The readout test compares each run
   with a reading calibrated at least 168 hours before it, and the collector saves the device
   properties at submission only. A series that started with no documents of its own would
   have had no old reading for its first week.
3. The GHZ circuit was sent with every run since 2026-12-10, but what is reported from it was
   not coded, because the model it is compared with was undecided. `protocol: freeze`
   (2026-12-10) decided the model.

The draft's list of open items also predated the freeze and the confirmatory result on held-out
`ibm_fez`, and still asked questions that had been answered.

## What changed

| File | One-sentence description |
| --- | --- |
| `src/noise_refresh/series.py` | New. Reads a series back from disk: which runs count, which documents are pooled and in which order, the registered outcome, everything reported without a verdict, and the GHZ distances. |
| `scripts/hardware_outcome.py` | New. Without `--unseal` lists a series from its job records alone; with it opens the counts and documents and prints and writes the outcome. |
| `scripts/hardware_documents.py` | New. Asks the service for the device properties as of each run's execution and as of 6, 24, 168 and 720 hours before it, and stores them unopened. |
| `tests/test_series.py` | New. 14 tests on run folders written from an invented device. |
| `docs/hardware-preregistration.md` | Refreshed: what is known at registration, the source and order of the documents, the exclusions for three circuits, the GHZ rule, no starting condition, and section 9 split into decided and open. |
| `README.md`, `ROADMAP.md`, `docs/lessons-learned.md` | The new module and scripts, the state of stage 6, and four lessons. |

No existing code file was changed. While this was written, stage 3 was still scoring devices
with the code frozen at `a79f17f`, and each device starts in a new process that loads whatever
is on disk. Everything is therefore in new files; the one small thing that would otherwise
have gone into `noise_refresh.hardware`, a reader for the single `readout_error`, is local to
the new module.

## Implementation approach

A series on disk is a folder of `run-*` folders, written by `scripts/hardware_collect.py`: each
holds `job.json`, `counts.json` and `properties.json`. The new code adds
`documents/<run folder>/lag-NNNh.json` beside them.

The module is in four layers, ordered by what they are allowed to open.

**Job records only.** These read `job.json` and nothing else.

- `read_run(folder) -> StoredRun`. Input: a run folder. Output: status, kind, shots, qubits, the
  start of the first execution span as a UTC `datetime` (None if the result carried none), and
  the `(name, sha256)` of each circuit sent. A folder without `job.json` is returned with the
  status `NO RECORD`. Raises `ValueError` if the stored execution time names no zone. No side
  effects.
- `list_runs(root) -> list[StoredRun]`. Every `run-*` folder in the order of the folder names,
  which is the order of submission.
- `counted_runs(runs, shots) -> (kept, reasons)`. A run counts when its job ended as `DONE`, its
  kind is `run` (not a trial job), it asked for `shots` shots, it has an execution time, and
  its qubits and circuit fingerprints equal those of the first run that counts. Every other run
  gets one reason. Invariant: a run without an execution time is never placed by its
  submission time.

**Documents, written without being read.**

- `fetch_documents(runs, properties_at, root, lags_hours=..., backend=..., clock=...) -> tally`.
  `properties_at(moment)` is a callable returning the device properties as of a UTC moment in
  the service's layout, or None. For every run that completed with an execution time, and every
  lag, the document as of `started - lag` is stored unless it already exists. A request that
  raises is counted as failed and skipped. Side effect: files under `root/documents`. Each is
  written under a `.part` name and renamed, so a file that exists is whole. Invariant: no value
  of a document is read. The script passes `backend.properties(datetime=moment).to_dict()`; the
  tests pass an invented device.
- `document_paths(root, runs, extra=()) -> list[Path]`. The one order in which documents are
  pooled: run by run in folder order, the run's `properties.json`, then its fetched documents
  from the shortest lag to the longest; then the files of any extra folder, by path.
- `properties_of(document)`. The properties part of a stored document: the document itself for
  a run's `properties.json`, the value under `properties` for a fetched document or an archived
  snapshot, None for the `null` the collector writes when the service served nothing.

**Opening the series.**

- `load_series(root, shots, extra_documents=()) -> Series`. Opens `counts.json` of the runs that
  count, leaves out a run whose counts are missing or whose zeros or ones circuit did not
  return `shots` shots, computes the measured assignment probabilities
  (`hardware.measured_assignment`), and reads the readout readings of the run's qubits from
  every document, one document at a time so that memory stays at the size of one document.
  Raises `ValueError` when no run counts.
- `readout_report(series, margin=..., minimum_days=14, resamples=10_000, seed=0) -> dict`. The
  registered outcome through `hardware.readings_at`, `hardware.utc_days` and
  `hardware.primary_outcome`, which were written and tested on 2026-12-09, and the items of
  section 6 of the draft.

**The GHZ circuit.**

- `snapshot_from_properties(properties, backend, moment)`. Stored properties wrapped as the
  `CalibrationSnapshot` the engine's builder takes, with no target and no configuration.
- `model_distribution(properties, chain, moment) -> FloatArray`. The same calls as
  `experiment.run_staleness` makes for the pilot's "GHZ, 5 qubits": `circuits.place` of
  `circuits.ghz`, `models.build_model` on the chain with gate error, `outcome.exact_distribution`
  with the document's own readout. Raises `ValueError` where the builder does.
- `ghz_distances(series, lag_hours=168, seed=0) -> dict`. Per run, the distances defined below.

The seal is kept by structure, not by convention: the listing mode of the script imports only
the first layer, and a test puts text that is not JSON into `counts.json` and
`properties.json` and checks that the listing still runs.

## Mathematical / Statistical details

Notation as in the draft: for run r, qubit q and direction k, m is the measured frequency, n
the newest reading and o the old one.

**Readings.** All stored documents are pooled into arrays shaped `[document, qubit, field]` of
values and calibration dates. For a run that started executing at t, n is the reading with the
latest calibration date before t, and o at lag L the one with the latest calibration date at
or before t − L. Why the stored documents are enough: the document as of t holds, for each
reading, the latest one published before t, and the document as of t − L the latest one
published before t − L. A reading is published within minutes of its calibration date (one
case probed: absent one minute after, present five minutes after), so the pool contains the
two readings the rule picks except for a run that executes inside that gap. Such a run gets
the previous reading unless a later stored document carries the new one. This is stated in
section 3 of the draft and not corrected for.

**Primary outcome.** Unchanged from 2026-12-09: entries with a missing reading or one at 0.5 or
above are left out; the offset b(q, k) is the median over runs of m − (n + o)/2; the contrast is
|m − b − o| − |m − b − n| and the change |n − o|; a UTC day's share is its summed contrast over
its summed change; the outcome is the median over days, with a 90% percentile interval from
10,000 resamples of days (seed 0); fewer than 14 days with a share is inconclusive by rule.

**Reported without a verdict.**

- Pooled share: summed contrast over summed change across all days, same interval.
- Squared loss: the contrast is (m − b − o)² − (m − b − n)² and the change (n − o)². Offset kept:
  the absolute loss with b = 0. Each as the median over days and pooled.
- Small and large changes: z = |n − o| / sqrt((n(1 − n) + o(1 − o)) / 4096), the change in
  standard errors of the difference of two 4,096-shot estimates. The pooled share over entries
  with z < 2, and with z > 5. The offset is estimated on all usable entries in both cases.
- Conventions: the mean of |m − n| over entries where both the two-field reading and the single
  `readout_error` e exist and are below 0.5, and the mean of |m − e| over the same entries, e
  being used for both directions.
- By age: the mean of |m − n| in three groups of t minus the calibration date of n: under 6
  hours, 6 to 24 hours, 24 hours or more.
- Five qubits: for the zeros circuit qubit i reads 1 with probability p_i = `prob_meas1_prep0`;
  for the ones circuit with p_i = 1 − `prob_meas0_prep1`. The predicted distribution over the
  32 outcomes of the first five qubits is the product of the five Bernoulli distributions. The
  total variation between the measured frequencies and that prediction, for n and for o, with
  the sampling floor (mean total variation between two samples of the newest prediction at
  8,192 shots, 40 repeats). Median over runs.

**GHZ.** For a run at t: P_new is the model output from the document as of t, P_old from the
document as of t − 168 h, and f the measured frequencies over the 32 outcomes. Reported per
run: TV(f, P_new), TV(f, P_old), TV(P_new, P_old), and the sampling floors of P_new and P_old at
8,192 shots; medians over runs. TV(p, q) = ½ Σ |p_i − q_i|.

**Bit order.** Outcome i of a frequency vector has bit b of i equal to classical bit b, and the
circuits measure chain qubit b into classical bit b. `save_probabilities` over the chain uses
the same order. All-zeros and all-ones read the same in both directions and so cannot test this;
the tests use outcomes in which only the first qubit reads 1.

## Design decisions

- **New files only.** Editing `noise_refresh.hardware` would have changed a module that sits in
  the same package as the frozen scoring code while a device was still being scored. The cost
  is one small local helper that repeats the loop of `hardware.document_readings`.
- **Fetch documents after every run, not at the end.** The service answered for a date 39 days
  back on 2026-12-10 and 31 days back on 2026-12-11; nothing says how much further it goes. A
  series of 21 days needs documents 30 days before its first run, which at its end would be 51
  days back. Fetching after each run keeps every request within 30 days.
- **A separate fetcher, not a step inside the collector.** The collector has met the real
  service and is the only code that spends budget. Keeping it unchanged means a fault in the
  fetcher cannot leave a job unrecorded. The fetcher can be started again at any time and
  fills what is missing.
- **The document as of the execution, not only the one saved at submission.** A job can queue,
  and the device can be recalibrated between submission and execution. The newest reading is
  defined at execution, so a document is asked for as of that moment.
- **Own documents only, not the team's archive added to the pool.** The stored documents
  already contain the readings the rule picks, up to the publication gap described above. Adding a second source would make the
  result depend on a collector the author does not run, and on the pooling order.
- **The model of the newest calibration is a whole document.** The alternative was to assemble
  a model from each field's newest reading across documents. The study never does that: its
  staleness distance is between two whole snapshots. Using whole documents keeps the GHZ
  distance comparable with the simulation results.
- **A missing GHZ result does not exclude a run.** The GHZ circuit carries no verdict, so it
  should not be able to change the primary outcome by removing runs.
- **No fallback to the submission time.** The first trial job stored no execution span. Placing
  such a run by its submission would assign readings by a time that was two minutes off in
  that job and can be hours off in a queue.
- **`--unseal` as an explicit flag.** The alternative, a script that always scores, makes the
  seal depend on nobody running it. The default now cannot open a count.

Every one of these that is a rule of the test, and not only of the code, is listed in section 9
of the draft as a proposal for the author.

## Verification

Run on 2026-12-11, with stage 3 scoring `ibm_marrakesh` on the same machine. The full test suite
and the collector's simulated run were not run, to leave that process its memory.

```
python -m pytest tests/test_series.py -q        # 14 passed in 24 s
python -m ruff check .                          # All checks passed
python -m ruff format --check .                 # 71 files already formatted
```

What the tests establish:

- An invented series of 32 runs on 16 days gives the same primary outcome through the files as
  `hardware.primary_outcome` gives directly from the arrays the device was made of (share equal
  to 1e-12, same interval, same verdict).
- A device at the newest reading is called "better", one that never moves "no advantage above
  the margin", and a 10-day series "inconclusive" although its interval lies above 0.
- Each reason a run does not count, and that short or missing counts leave a run out while a
  missing GHZ result does not.
- The fetcher asks for exactly the execution moment and each lag before it, stores each
  document once, counts a failed and an unanswered request, and leaves no partial file.
- The pooling order.
- The model output from stored properties equals, to the last bit, that of the full synthetic
  snapshot with its configuration.
- GHZ distances: a device that is the newest model sits within twice that model's sampling
  floor, with a first qubit that misreads 30% of the time so that a reversed bit order would
  show as a distance near 0.3.

Checks against real documents, all on dates inside the exploratory period (before 2026-11-13):

- The archived `ibm_fez` file `20261101T115511000000Z`: the GHZ output of a model built from its
  properties alone, after a JSON round trip, differs from that of the full snapshot by 0.
- The service's document for 2026-11-01 12:00 UTC, from the account `noise-refresh`: all 20
  readout readings of the chain equal the archived file's, in value and in calibration date;
  the latest readout date in it is 01:37 UTC, before the moment asked for; the model built from
  it gives the archived model's GHZ output, total variation 0.

- How soon a reading is published: the chain reading dated 2026-11-01 01:37:08 UTC is absent
  from the service's document as of 01:38 (last updated 01:28) and present in the one as of
  01:42 (last updated 01:37). One case; the gap is under five minutes there.

Check against the real service, stored unopened:

```
python scripts/hardware_documents.py --runs <trial folder> --account noise-refresh
    2 run folders, 1 of them completed with an execution time
    documents: 5 stored, 0 already present, 0 not answered by the service, 0 failed
python scripts/hardware_documents.py --runs <trial folder> --account noise-refresh
    documents: 0 stored, 5 already present, 0 not answered by the service, 0 failed
python scripts/hardware_outcome.py --runs <trial folder>
    2 run folders; 1 count by their job records at 8192 shots
    left out, 1: a probe job, not a run of the series
```

Not verified:

- `--unseal` has run on invented series only. No real count has been opened, by design.
- The GHZ distances have never met a real document pair for one run; the two trial documents
  exist but are sealed.
- Whether the service answers 30 days back on every day of a series. A document that is not
  obtained leaves its entries out and is counted.
- The full test suite was last run on 2026-12-10 (122 passed). It must be run again once stage
  3 has finished, together with a check that `git diff a79f17f -- src scripts pyproject.toml`
  shows no change to an existing file.

How a series is run, once the draft is registered (two commands per scheduled start, at 06:00
and 18:00 UTC):

```
python scripts/hardware_collect.py --out <series folder> --account noise-refresh --once --shots 8192 --ghz 5 --budget 400 --wait-hours 11
python scripts/hardware_documents.py --runs <series folder> --account noise-refresh
```

`--wait-hours 11` cancels a job that is still unfinished 11 hours after submission, so that the
next scheduled start, 12 hours later, does not find an open run and refuse to submit. It is a
rule of the test and is listed in section 9 of the draft as a proposal.

## Related docs

- `docs/hardware-preregistration.md`, sections 3, 4, 6, 7 and 9.
- `docs/implementations/2026-12-09-hardware-readings-by-calibration-date.md`: the functions the
  outcome is computed with.
- `docs/implementations/2026-12-09-collector-single-run-and-ledger.md`: the collector and the
  layout of a run folder.
- `PROTOCOL.md`, section 6 (hardware arm) and section 8 (after the freeze).
- `results/stage2/README.md`: the confirmatory result the draft now cites for readout rounds.
