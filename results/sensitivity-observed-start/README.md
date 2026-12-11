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
