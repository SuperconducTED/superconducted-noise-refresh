# 2026-12-09: hardware-readings-by-calibration-date

## Problem / Motivation

The draft pre-registration of the hardware readout test (`docs/hardware-preregistration.md`,
roadmap stage 6) says in its section 4 that three parts of the analysis were not yet coded and
must be written before the registration commit: choosing a run's newest and old reading by
calibration date, assigning runs to days, and the 14-day minimum of its section 7. Until they
exist and are tested, the document cannot be registered and no job of the series can run. This
change writes them. It needed no decision of the author's and no data.

On the same day the budget for the series became known: 10 minutes (600 seconds) of processor
time on an account that reaches `ibm_fez`. Before that budget is spent, the sizing left one
question open: it replayed readings renewed about four times a day, while the archive's last
weeks show about one round a day and then none. A second, synthetic sizing asks how few rounds
the design tolerates.

No job was run, no account was touched, and no calibration value was read.

## What changed

| File | One-sentence description |
| --- | --- |
| `src/noise_refresh/hardware.py` | Gains `to_utc`, `document_readings`, `readings_at`, `utc_days` and `primary_outcome`, with the `Readings` and `Outcome` records. |
| `tests/test_hardware.py` | Twelve more tests, on constructed inputs. |
| `scripts/hardware_sparse_rounds.py` | New: simulates the proposed design on synthetic readings renewed between 4.3 and 0.1 times a day, for devices that drift by four amounts. |
| `results/hardware-sparse-rounds/` | The script's printed table, its JSON and a README. |
| `docs/hardware-preregistration.md` | Section 4 names what is now coded and proposes a rule for a date with two values; section 8 points to the synthetic sizing and proposes a starting condition; section 10 states the limit of the offset. |
| `ROADMAP.md`, `README.md` | Say what exists for stage 6. |
| `docs/lessons-learned.md` | Four rows on the score and on simulating a device; two entries of the "not verified" list changed (continuous integration has run; one repository's README has been read). |

## Implementation approach

Pure functions added to the module that already holds the scoring, so that the whole analysis
from stored documents to a verdict is fixed and tested before any count exists. None of them
reads a file or talks to a device. Arrays of readings keep the module's convention: the last
axis follows `READOUT_FIELDS`.

Contracts:

- `to_utc(moments)`. Input: `datetime` objects or ISO 8601 text, or `None`. Output: a
  `datetime64[us]` array in UTC, `NaT` for `None`. Raises `ValueError` on a time that carries no
  offset. No side effects. The conversion counts whole microseconds since the epoch, so it does
  not depend on the machine's zone.
- `document_readings(documents, qubits)`. Input: device properties in the device's own layout
  (`document["qubits"][q]` is a list of entries with `name`, `value`, `date`), and the physical
  qubits wanted. Output: `(calibrated, value)`, both `[document, qubit, field]`; a reading a
  document lacks is `NaT` and `nan`. The archive's snapshots have this layout, and so do the
  properties `scripts/hardware_collect.py` saves from the simulated device (checked, see
  Verification); what the real service returns has not been seen.
- `readings_at(calibrated, value, moments, lag_hours=0.0)`. Input: the two arrays above, the
  moment each run started executing, and a lag. Output: `Readings(value, calibrated, conflicts)`
  with arrays `[run, qubit, field]`. Raises `ValueError` on a negative lag, on arrays that are
  not three-dimensional and equal in shape, and on a run without a moment. The order of the
  documents matters only where one calibration date carries two values.
- `utc_days(moments)`. Output: `(day, days)`, each run's day counted from the UTC day of the
  earliest run, and the number of days from the first to the last, both included.
- `primary_outcome(measured, newest, old, day, days, *, margin, minimum_days=14, level=0.90,
  resamples=10_000, seed=0)`. Output: `Outcome(share, verdict, usable, left_out, offset)`.
  `share` is `None` when no day has a share. Raises `ValueError` on shapes that do not match.
  It calls the functions that were already there (`usable`, `symmetric_offset`, `contrast`,
  `reading_change`, `sums_by_day`, `confirmed_share`, `verdict`) and adds one rule.

## Mathematical / Statistical details

**Which reading.** For one qubit and one direction, let the stored documents carry readings
`v_j` with calibration dates `c_j`, and let a run start executing at `t`.

- Newest reading: the `v_j` with the largest `c_j` among those with `c_j < t`.
- Old reading at lag `L`: the `v_j` with the largest `c_j` among those with `c_j <= t - L`.

The first is strict because the draft says "calibrated before the job started executing", the
second is not because it says "at least `L` before". The two differ only when a date equals the
limit to the microsecond. The date a document was stored never enters. If no `c_j` qualifies,
the reading is missing and the entry is left out by the existing rule.

The same reading appears in every document stored while it was in force, with one date and one
value. If one date carries two values, the value of the first document in the given order is
taken and the entry is counted in `conflicts`. The reported count says how often that happened.

**Which day.** A run's day is `floor(t / 1 day) - floor(t_first / 1 day)` in UTC, with
`t_first` the earliest run.

**The outcome.** With `m`, `n`, `o` the measured value, the newest and the old reading of an
entry (run, qubit, direction):

1. An entry is usable when `n` and `o` exist and are below 0.5, and `m` is a number.
2. Offset `b` per qubit and direction: the median over runs of `m - (n + o) / 2` on usable
   entries.
3. Contrast `|m - b - o| - |m - b - n|`; change `|n - o|`.
4. A day's share is its summed contrast over its summed change. A day whose summed change is 0
   has none.
5. The estimate is the median of the days' shares. The interval is the 5th and 95th percentile
   of that median over 10,000 resamples of the days with replacement, seed 0.
6. If fewer than 14 days have a share, the verdict is "inconclusive". Otherwise it is "better"
   when the interval lies above 0, "no advantage above the margin" when it lies below the
   margin, and "inconclusive" in between.

Steps 1 to 5 are what `scripts/hardware_sizing.py` computes as "typical, absolute, offset
removed". Step 6 is new in code and is section 7 of the draft.

**A limit of step 2.** If a qubit's newest reading differs from its old one by the same amount
`d` in every run, and the device sits exactly at the newest reading, then `m - (n + o) / 2 =
d / 2` in every run, so `b = d / 2`, and the contrast is `|d / 2| - |d / 2| = 0`. A gap between
two readings that never changes sign cannot be told from a constant offset of the measurement,
and that entry then says "no advantage" for a device that follows the newest reading. The
offset is harmless where a qubit's `n - o` changes sign from run to run, which is the case when
readings are renewed often and most changes are noise. It is a reason to want several rounds
inside the series.

**The synthetic sizing.** The device: each probability is `p(t) = level * exp(s * x(t))`, with
level 0.013 or 0.006 and `x` a stationary Gaussian process of unit variance and correlation
`exp(-|dt| / 168 h)`, drawn exactly at the moments of rounds and runs (`x' = k x + sqrt(1 - k^2)
z`, `k = exp(-dt / 168 h)`, `z` standard normal). The drift `s` is 0, 0.1, 0.2 or 0.4. The
readings: rounds fall at uniform random moments, a Poisson number with mean `r` a day, and renew
all twenty readings together; a reading is `Binomial(S, p) / S` at the moment of its round, with
`S` 4,096 or 1,024. The measured value is `Binomial(16384, p) / 16384` at the moment of the run.
Each of 300 series is scored by `primary_outcome` with 500 resamples and margin 0.25. The drift
does not depend on `r`.

## Design decisions

- **One function for both readings, with the lag as its argument.** Two functions would have
  repeated the search. The price is that a lag of zero means "strictly before" and a positive
  lag means "at least"; the docstring and a test pin both.
- **Ties keep the first document and are counted, not raised.** The public dataset keeps the
  first value per timestamp, and a raised error would stop an analysis that may run only once.
  The count is reported. Open, and the author's: whether a nonzero count should void the entry.
- **Times without a zone are refused.** A date read as local time moves a run across midnight
  and changes which day it counts in. Refusing costs a clear error; guessing costs a wrong day
  that nothing would show.
- **`primary_outcome` takes arrays, not files.** Where the readings come from is open item 4 of
  the draft, and the form of a job's timing record is not known until a job has run. The script
  that opens stored runs is therefore not written yet.
- **An entry also needs a measured value.** The draft defines usable by the two readings. A run
  that failed is excluded as a whole before this point, so the extra condition changes nothing
  for the registered analysis and protects against a missing number.
- **The synthetic sizing is kept apart from the archive sizing.** It uses an invented device and
  must not be read as a description of `ibm_fez`.
- **The simulated drift is set apart from the rounds.** The first version of the script gave the
  device a random step at every round. A device calibrated more often then also drifted more,
  and the table said "better" in at least 93% of series from one round a day. With a drift that
  runs in time, the same design gives every series or 77% of them at a moderate drift, by the
  shots behind a reading. The first table was discarded before anything rested on it; the
  script now prints the size of the simulated changes beside the archive's.
- Not done: the script that reads stored runs and prints the outcome; the reported quantities of
  the draft's section 6; any change to `PROTOCOL.md`.
- Open, and the author's: every item of the draft's section 9. This change adds a proposal for
  one more: a condition on the number of readout rounds before the first job, checked on
  calibration dates alone.

## Verification

```bash
pytest -q
ruff check . && ruff format --check .
python scripts/hardware_sparse_rounds.py --out results/run/sparse_rounds.json
```

Last run on 2026-12-09, Windows 11, Python 3.12: `89 passed`; `All checks passed!`; every file
formatted. The twelve new tests cover the conversion to UTC and its refusal of a time without a
zone, the reading of documents, the strict and the inclusive limit, documents stored out of
order, a date with two values, the UTC day across midnight and across an offset, the outcome
against the same steps done by hand, the 14-day rule in three forms, readings that never change,
one path from documents to a verdict, and the limit of the offset.

Against the collector's own output, on the simulated device and with no account:

```bash
python scripts/hardware_collect.py --out /some/folder/outside --dry-run --runs 2
```

Both runs' `properties.json` went through `document_readings` for qubits 0 to 9: no reading
missing, every date placed. The dates are stored as text with a space and an offset that is not
UTC, which `to_utc` converts. `job.json` carries `submitted` with an offset and a `metrics`
record with `timestamps`. `readings_at` found a newest and a 168-hour-old reading for every
entry, with no conflict. Only shapes and formats were printed.

The synthetic sizing, exploratory and not about any device: from one round in two days upwards
every day has a share and a device that never moves is called "no advantage" in 89% to 98% of
300 series; at one round in ten days two series in three are inconclusive whatever the device
does. For a device that moves, the verdict depends on the drift and on the shots behind a
reading. No simulated row matches the size of the archive's changes. The table is in
`results/hardware-sparse-rounds/README.md`.

Not verified: anything against the service or a real stored run. Which of a job's timestamps is
the moment it started executing, and the form of the dates the service serves, will be known
only after a first job.

## Related docs

- `docs/hardware-preregistration.md`, sections 3, 4, 7 and 8
- `docs/implementations/2026-11-14-hardware-preregistration-draft.md`
- `docs/implementations/2026-11-14-hardware-collection-script.md`
- `results/hardware-sizing/`, `results/hardware-sparse-rounds/`
- `PROTOCOL.md` sections 3, 6 and 7; `ROADMAP.md` stage 6
