# Exploratory: stage 3 from the start of the dataset's observation

**Declared on 2026-12-11, before it was run and before any corrected output of stage 3
existed.** This is an analysis `PROTOCOL.md` does not name, so under section 8 it is
exploratory. It does not replace any confirmatory verdict.

## Why

The public dataset began observing every device on 2026-01-31 at about 17:00 UTC. Its rows
carry the date each value was calibrated, and some values observed on that day had been
calibrated months before. The frozen period of a replayed device starts 31 days after its
first *calibration date* (`PROTOCOL.md` section 3), so part of each period lies before the
dataset observed the device, where the replay rebuilds a partial state from the few values
whose calibration was older than the observation:

| Device | First calibration date in the file | First observed | Frozen period starts |
| --- | --- | --- | --- |
| `ibm_kingston` | 2026-01-16 | 2026-01-31 17:00:00 | 2026-02-16 |
| `ibm_marrakesh` | 2025-05-15 | 2026-01-31 17:05:03 | 2025-06-15 |
| `ibm_torino` | 2025-06-22 | 2026-01-31 17:05:03 | 2025-07-23 |

No simulated evaluation time of the frozen output lies before the observation began: the rule
that leaves out a time when a qubit has no usable T1/T2 removed all of them. H1 and H9 count
rounds and readings over every hour of the period, so they do include the rebuilt hours.

## What was seen before this was declared

- On `ibm_torino` the frozen H1 failed (T1/T2 share 0.783 over 60 rounds). Split at the start
  of observation, the 11 rounds before it give 0.091 and the 49 after it give 0.939. That split
  is the reason this analysis exists, and it was seen first.
- The frozen verdicts of all four devices, and the cross-device verdicts of the frozen rule.
- That `ibm_torino` reports no gate length in the file, and that on its gate circuits a
  refresh of T1/T2 or of gate error leaves the 168-hour distance exactly unchanged at every
  evaluation time. Its models respond to readout only. This is reported, not corrected here.
- Not seen: any output of the corrected code (`results/corrected`).

## The rule

For each of `ibm_kingston`, `ibm_marrakesh` and `ibm_torino`:

1. `scripts/replay_device.py` with the same file and `--until 2026-10-24T00:00:00+00:00` as
   stage 3, and `--after` set to the device's first observed time plus 31 days:
   - `ibm_kingston`: `2026-03-03T17:00:00+00:00`
   - `ibm_marrakesh`: `2026-03-03T17:05:03+00:00`
   - `ibm_torino`: `2026-03-03T17:05:03.496046+00:00`
2. `scripts/confirm.py` on that replay, with the code at the correction commit `9046601`.

All eight hypotheses are scored by the frozen rules and thresholds, and `confirm.across_devices`
is applied with the held-out `ibm_fez` output of the corrected code. The output is compared
with `results/corrected`, which differs from it only in the start of the period. Whatever it
shows is reported beside the confirmatory verdicts, in full.

It runs after the corrected rerun has ended, one device at a time.

## Added after the corrected rerun, before any result of this check was read

Written on 2026-12-11 at about 18:45 UTC, while `ibm_kingston` was being scored. Not committed
before the results exist, so the time rests on this note and `chain.log` only.

- **What has been seen since the declaration:** the corrected output of all four devices
  (`results/corrected`). It differs from the frozen output only in H4.
- **Code.** The run uses commit `00f51e7`, not `9046601` as step 2 says. The two differ only by
  this README, so the code that scores is the same. `code_commit.txt` records it.
- **The run was interrupted once.** It started at 13:21 UTC, when the corrected rerun wrote
  "chain finished" although two devices had no result, and was stopped by hand during the
  `ibm_kingston` replay, before anything was scored. It restarted at 18:31 UTC from an empty
  replay folder, with the same periods and arguments (`run_sensitivity_first.sh`,
  `run_sensitivity.sh`).
- **How "not evaluable" will be read.** `ibm_torino`'s period here is about four weeks, so some
  hypotheses may fall under their minimum counts on it. `confirm.across_devices` ignores a
  device where a hypothesis is not evaluable. If H1 or H7 "holds" here because `ibm_torino`
  dropped out, that is a statement about three devices, not a reversal of the confirmatory
  verdict, and it will be reported as such.
- **What cannot change.** This check replaces no confirmatory verdict, whatever it shows
  (`PROTOCOL.md` section 8). `ibm_torino`'s readout-only models do not depend on the period, so
  its H3, H5 and H8 stay uninformative here too.

## Results

Read on 2026-12-11 after 23:24 UTC, once all three devices had finished. Exploratory, under
`PROTOCOL.md` section 8: this replaces no confirmatory verdict.

### How the run went

| Device | Period | Documents | Evaluation times | H2 to H5 counted / left out | H7 and H8 counted / left out | Run time |
| --- | --- | --- | --- | --- | --- | --- |
| `ibm_kingston` | 2026-03-03 17:00 to 2026-10-23 | 1,461 | 467 | 429 / 38 | 443 / 24 | 136 min |
| `ibm_marrakesh` | 2026-03-03 17:05 to 2026-10-23 | 1,461 | 467 | 459 / 8 | 467 / 0 | 146 min |
| `ibm_torino` | 2026-03-03 17:05 to 2026-04-01 | 234 | 58 | 49 / 9 | 58 / 0 | 3 min |

Each device succeeded on its first attempt (`chain.log`), at commit `00f51e7`
(`code_commit.txt`). As before, the "confirm exit 0" lines are not the evidence; the result
files `confirm_<device>.json` and `.txt` are. Every left-out time was left out for a qubit
without usable T1/T2.

**No hypothesis was "not evaluable" on any device.** The case the note above prepared for,
`ibm_torino` dropping under a minimum count, did not happen. Every cross-device verdict below
is therefore a statement about all four devices.

### Across devices

`confirm.across_devices` with the corrected held-out `ibm_fez` output
(`results/corrected/confirm_ibm_fez.json`) and the three outputs of this check:

| | Standing | `ibm_fez` | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` | This check | Confirmatory |
| --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | primary | passed | passed | passed | **passed** | **holds** | does not hold |
| H2 | secondary | passed | failed | passed | failed | does not hold | does not hold |
| H3 | primary | passed | passed | passed | passed | holds | holds |
| H4 | secondary | failed | failed | passed | failed | does not hold | does not hold |
| H5 | primary | passed | passed | passed | passed | holds | holds |
| H7 | primary | passed | passed | passed | failed | does not hold | does not hold |
| H8 | primary | passed | passed | passed | passed | holds | holds |
| H9 | primary | passed | passed | passed | passed | holds | holds |

One per-device verdict changed: `ibm_torino`'s H1.

### What it shows, and what it does not

- **`ibm_torino`'s H1 passes, exactly on its threshold.** The rule needs at least 90% of the
  rounds in which a family changed to change more than 75% of its components. T1/T2 reaches
  0.900, which is 27 of 30 rounds; one more partial round would have failed it. Readout reaches
  0.952 (118 of 124).
- **This pass is not independent evidence.** The check was declared after the frozen H1
  failure had been split at the start of observation (0.091 over the 11 rounds before it,
  0.939 over the 49 after it). The 30 rounds here lie within those 49. A pass was therefore
  largely foreseeable when the rule was written.
- **The confirmatory verdict stands.** H1 does not hold across devices, by the frozen period
  rule. What this check adds is that the failure is consistent with the back-dated rounds
  before the dataset observed `ibm_torino`. It does not show that those rounds caused it.
- **`ibm_torino`'s H7 still fails, and by more.** A T1/T2 refresh removes 0.469 of the
  168-hour distance at 20 µs (0.496 in the confirmatory run), 0.689 at 50 µs (0.721) and 0.808
  at 100 µs (0.854), against at least 0.50 on every one. The start of observation does not
  explain this failure. Of the two primary hypotheses that `ibm_torino` alone made fail, only
  H1 changes here.
- **`ibm_kingston`'s H2 still fails** (GHZ 0.119), in a period where no evaluation time uses a
  720-hour document without gate errors. Those incomplete documents do not explain it either.
- **Every other verdict is unchanged**, and the statistics move little. The largest shifts are
  `ibm_torino`'s H7 (up to 0.046) and H1 (0.117). On `ibm_kingston` and `ibm_marrakesh` none
  moves by more than 0.027 (`ibm_marrakesh`'s H1 for T1/T2, 0.937 to 0.964).
- **Why the numbers differ at all.** Both runs evaluate on the same 00:00 and 12:00 UTC grid.
  This check drops the times before 2026-03-03 17:00. That removes a few staleness times, up to
  about four weeks of sweep times (H7 and H8), and every hour before that date from H1 and H9.
- **`ibm_torino`'s readout-only models** are untouched by the period, as stated above. Its H3,
  H5 and H8 passes and its H4 failure test nothing about T1/T2 or gate error here either.

### In full

Every hypothesis on the three replayed devices, the confirmatory corrected output against this
check. Generated from the stored JSON files, not copied by hand. "Counts" are the smallest and
largest counts stored with the verdict; they mix units for H8 (pairs and distances) and H9
(shots and changed readings).

| Device | Hyp. | Confirmatory (corrected) | Exploratory | Statistics, confirmatory → exploratory | Counts, confirmatory → exploratory |
| --- | --- | --- | --- | --- | --- |
| `ibm_kingston` | H1 | passed | passed | t1t2 0.967 → 0.971; readout 0.987 → 0.987 | 214 to 929 → 210 to 921 |
| `ibm_kingston` | H2 | failed | failed | GHZ 0.121 → 0.119; GHZ, second chain 0.735 → 0.742; QFT 0.429 → 0.438; idle 400 identities 0.615 → 0.609 | 407 to 436 → 403 to 429 |
| `ibm_kingston` | H3 | passed | passed | GHZ 0.939 → 0.940; GHZ, second chain 0.914 → 0.914 | 407 to 436 → 403 to 429 |
| `ibm_kingston` | H4 | failed | failed | gate error 0.413 → 0.416; readout 0.545 → 0.546 | 407 → 403 |
| `ibm_kingston` | H5 | passed | passed | GHZ 0.000 → 0.008; GHZ, second chain 0.001 → 0.006; QFT 0.033 → 0.031; idle 400 identities 0.111 → 0.100 | 407 to 434 → 403 to 427 |
| `ibm_kingston` | H7 | passed | passed | idle 20 us delay 0.800 → 0.805; idle 50 us delay 0.915 → 0.915; idle 100 us delay 0.952 → 0.953 | 461 → 441 |
| `ibm_kingston` | H8 | passed | passed | exceeded 0.000 → 0.000; names best family 0.879 → 0.878 | 10649 to 74543 → 10189 to 71323 |
| `ibm_kingston` | H9 | passed | passed | within 2 SE 0.564 → 0.576 | 4096 to 115438 → 4096 to 108493 |
| `ibm_marrakesh` | H1 | passed | passed | t1t2 0.937 → 0.964; readout 0.978 → 0.977 | 253 to 1312 → 220 to 1175 |
| `ibm_marrakesh` | H2 | passed | passed | GHZ 0.907 → 0.908; GHZ, second chain 0.777 → 0.777; QFT 0.847 → 0.845; idle 400 identities 0.852 → 0.852 | 455 to 461 → 455 to 459 |
| `ibm_marrakesh` | H3 | passed | passed | GHZ 0.899 → 0.899; GHZ, second chain 0.950 → 0.950 | 455 to 461 → 455 to 459 |
| `ibm_marrakesh` | H4 | passed | passed | gate error 0.506 → 0.506; readout 0.367 → 0.367 | 461 → 459 |
| `ibm_marrakesh` | H5 | passed | passed | GHZ 0.012 → 0.011; GHZ, second chain 0.001 → 0.001; QFT 0.020 → 0.020; idle 400 identities 0.159 → 0.159 | 455 to 461 → 455 to 459 |
| `ibm_marrakesh` | H7 | passed | passed | idle 20 us delay 0.802 → 0.815; idle 50 us delay 0.917 → 0.925; idle 100 us delay 0.952 → 0.955 | 515 → 467 |
| `ibm_marrakesh` | H8 | passed | passed | exceeded 0.000 → 0.000; names best family 0.869 → 0.868 | 11845 to 82915 → 10741 to 75187 |
| `ibm_marrakesh` | H9 | passed | passed | within 2 SE 0.500 → 0.491 | 4096 to 120177 → 4096 to 109126 |
| `ibm_torino` | H1 | failed | **passed** | t1t2 0.783 → 0.900; readout 0.936 → 0.952 | 60 to 251 → 30 to 124 |
| `ibm_torino` | H2 | failed | failed | GHZ 0.409 → 0.417; GHZ, second chain 0.167 → 0.177; QFT 0.444 → 0.403; idle 400 identities 0.317 → 0.314 | 51 → 49 |
| `ibm_torino` | H3 | passed | passed | GHZ 1.000 → 1.000; GHZ, second chain 1.000 → 1.000 | 47 to 51 → 47 to 49 |
| `ibm_torino` | H4 | failed | failed | gate error 0.000 → 0.000; readout 1.000 → 1.000 | 47 → 47 |
| `ibm_torino` | H5 | passed | passed | GHZ 0.000 → 0.000; GHZ, second chain 0.000 → 0.000; QFT 0.000 → 0.000; idle 400 identities 0.000 → 0.000 | 47 → 47 |
| `ibm_torino` | H7 | failed | failed | idle 20 us delay 0.496 → 0.469; idle 50 us delay 0.721 → 0.689; idle 100 us delay 0.854 → 0.808 | 76 → 56 |
| `ibm_torino` | H8 | passed | passed | exceeded 0.000 → 0.000; names best family 0.931 → 0.908 | 2024 to 14168 → 1334 to 9338 |
| `ibm_torino` | H9 | passed | passed | within 2 SE 0.505 → 0.477 | 4096 to 23041 → 4096 to 13340 |
