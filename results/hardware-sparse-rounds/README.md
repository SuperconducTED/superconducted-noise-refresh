# The readout test under rare calibration rounds, 2026-12-09

Exploratory, and synthetic throughout. No device and no archive were used: every number is
drawn from a random generator. Nothing here is a result about `ibm_fez`.

| | |
| --- | --- |
| Archive | none |
| Machine | Windows 11, Python 3.12, numpy 2.4.4 |
| Command | `scripts/hardware_sparse_rounds.py`, arguments at their defaults: 300 series per row, 500 resamples per interval, margin 0.25, seed 11 |

`sparse_rounds.txt` is the printed table and `sparse_rounds.json` the full output. The run took
under a minute and gives the same numbers when repeated.

## Why

The sizing in [`results/hardware-sizing`](../hardware-sizing/README.md) replays archived
readings that were renewed about four times a day. The same archive shows about one round a day
from 2026-10-27 and none after 2026-11-09. The test will meet whatever the device does when it
runs, so the question is how few rounds the proposed design tolerates, and how that depends on
how much the device really moves.

## The simulation

Ten qubits, two runs a day at 06:00 and 18:00 UTC, 21 days, 16,384 shots, an old reading 168
hours old, margin 0.25, scored by `noise_refresh.hardware.primary_outcome`.

- The device. Each assignment probability is its level (0.013 or 0.006) times `exp(x)`, where
  `x` wanders around 0 and forgets its past over a week. "Drift" is the standard deviation of
  `x`: 0 is a device that never moves, 0.4 one whose probabilities are typically 40% away from
  their level. The wander does not depend on how often the device is calibrated.
- The readings. All twenty are renewed together at random moments. A reading is a binomial
  estimate of the probability at that moment, from 4,096 or 1,024 shots. Between rounds the
  reading stands still while the device keeps moving.

## What it reports

Each cell: median confirmed share, then better / no advantage above the margin / inconclusive,
percent of 300 series.

| Drift | Rounds a day | Readings from 4,096 shots | Readings from 1,024 shots | Median days with a share |
| --- | --- | --- | --- | --- |
| 0 | 4.3 | 0.00; 3 / 97 / 0 | 0.00; 2 / 98 / 0 | 21 |
| 0 | 1.1 | 0.00; 5 / 95 / 0 | -0.01; 4 / 95 / 0 | 21 |
| 0 | 0.5 | 0.00; 6 / 90 / 4 | 0.00; 7 / 89 / 4 | 21 |
| 0 | 0.3 | 0.00; 9 / 77 / 14 | 0.00; 8 / 73 / 19 | 20 |
| 0 | 0.1 | 0.00; 5 / 28 / 67 | 0.00; 7 / 24 / 69 | 11 to 12 |
| 0.1 | 4.3 | 0.12; 91 / 9 / 0 | 0.04; 24 / 76 / 0 | 21 |
| 0.1 | 1.1 | 0.10; 73 / 27 / 0 | 0.03; 20 / 80 / 0 | 21 |
| 0.1 | 0.5 | 0.09; 54 / 40 / 5 | 0.03; 16 / 77 / 7 | 21 |
| 0.1 | 0.3 | 0.08; 42 / 42 / 16 | 0.03; 17 / 66 / 17 | 20 |
| 0.1 | 0.1 | 0.04; 14 / 23 / 63 | 0.02; 8 / 24 / 69 | 12 |
| 0.2 | 4.3 | 0.30; 100 / 0 / 0 | 0.13; 94 / 6 / 0 | 21 |
| 0.2 | 1.1 | 0.25; 100 / 0 / 0 | 0.11; 77 / 21 / 2 | 21 |
| 0.2 | 0.5 | 0.21; 95 / 3 / 2 | 0.09; 56 / 39 / 5 | 21 |
| 0.2 | 0.3 | 0.19; 84 / 8 / 8 | 0.08; 46 / 38 / 16 | 20 |
| 0.2 | 0.1 | 0.14; 25 / 9 / 65 | 0.04; 12 / 16 / 72 | 11 to 12 |
| 0.4 | 4.3 | 0.51; 100 / 0 / 0 | 0.32; 100 / 0 / 0 | 21 |
| 0.4 | 1.1 | 0.42; 100 / 0 / 0 | 0.27; 100 / 0 / 0 | 21 |
| 0.4 | 0.5 | 0.34; 98 / 0 / 1 | 0.23; 94 / 3 / 3 | 21 |
| 0.4 | 0.3 | 0.29; 89 / 1 / 10 | 0.20; 75 / 7 / 18 | 20 |
| 0.4 | 0.1 | 0.20; 31 / 3 / 66 | 0.15; 24 / 4 / 72 | 11 to 12 |

How large the simulated changes between readings are, against the archive. Median and mean
absolute difference between the newest and the 168-hour-old reading, where they differ, at one
round a day (the other rates differ in the last digit):

| | Median | Mean |
| --- | --- | --- |
| Archive, chain, about four rounds a day (`results/hardware-sizing`) | 0.0034 | 0.0089 |
| Drift 0, readings from 4,096 / 1,024 shots | 0.0015 / 0.0029 | 0.0018 / 0.0037 |
| Drift 0.1 | 0.0017 / 0.0029 | 0.0020 / 0.0038 |
| Drift 0.2 | 0.0020 / 0.0029 | 0.0025 / 0.0041 |
| Drift 0.4 | 0.0029 / 0.0039 | 0.0042 / 0.0054 |

What does not depend on the drift:

- **Days.** From one round in two days upwards every day has a share. At one round in ten days
  about half the days have none, the 14-day minimum decides, and two series in three are
  inconclusive whatever the device does. With no round inside the lag and the series, no day
  has a share.
- **A device that never moves** is called "no advantage" in 89% to 98% of series from one round
  in two days upwards, and wrongly "better" in 2% to 7%, against the 5% the one-sided interval
  allows. At one round in three days the wrong verdict reaches 9%.

What does:

- **The share is small even for a device that moves a great deal.** At drift 0.4 and four
  rounds a day it is 0.51, because a reading is itself an estimate and the device moves on
  after it. It falls with fewer rounds, since the newest reading is then older.
- **Coarse readings cut the share by half or more.** At one round a day and drift 0.2, the
  design calls the newest reading better in every series when readings come from 4,096 shots
  and in 77% when they come from 1,024, with "no advantage" in 21%.
- **A small drift is reported as "no advantage".** At drift 0.1 with 1,024-shot readings the
  share is 0.03 to 0.04 and three series in four say "no advantage above the margin". That
  verdict is then correct in its own terms: the device confirms far less than a quarter of the
  change between readings.

## Limits

- The model of the device is invented: one memory time, one drift for every qubit, rounds at
  random moments. No row matches the archive's changes. The archive's median lies above every
  4,096-shot row and its mean is 1.6 times the largest row's: a minority of large changes
  carries most of the archive's change, and this model has none.
- A constant difference between measurement and calibration, and one that varies from run to
  run, were not simulated here.
- An earlier version of this script, run on the same day, gave the device a random step at
  every round, so that a device calibrated more often also drifted more. It reported "better"
  in at least 93% of series from one round a day. That figure was an effect of the large drift
  and is withdrawn; the table above replaces it.
- Whether the device is renewing its readout now is held-out information (`PROTOCOL.md` section
  3) and was not looked at.
