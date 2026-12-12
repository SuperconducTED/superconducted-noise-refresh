# Stage 3: the other devices, 2026-12-11

Confirmatory. Stage 3 of `PROTOCOL.md` section 6: every device of the public dataset that reports
a `cz` gate error is replayed and scored by the frozen code, and each hypothesis is then judged
across devices by `confirm.across_devices`. The frozen output is in this folder. After the run,
a fault was found in the frozen code (section 8); the corrected output of all four devices is in
`results/corrected`, and both are reported here, as section 8 requires.

| | |
| --- | --- |
| Devices | `public.list_backends` lists `ibm_fez`, `ibm_kingston`, `ibm_marrakesh` and `ibm_torino` (`devices.txt`). `ibm_fez` is scored from the archive in stage 2; the other three are replayed. |
| Dataset | Hugging Face `phanerozoic/qiskit-calibration-drift` at revision `0c298c2ba07f9b230a81a0e5fa8d993dcd2cf37d`, `data/train-00000-of-00001.parquet`, 98,141,114 bytes, SHA-256 `dbb53131…fcc73`, read up to 2026-10-24T00:00:00Z. Licence CC BY 4.0. |
| Code | this repository @ `a79f17f56fbbc3e6066ac9d6777b0b25f839bd4c` (`protocol: freeze`), no tracked file changed (`code_commit.txt`, `chain.log`) |
| Machine | Windows 11, Intel processor with 20 logical cores, Python 3.12.10, qiskit 2.4.1, qiskit-aer 0.17.2, numpy 2.4.4 |
| Commands | `python -I scripts/replay_device.py --parquet FILE --backend B --until 2026-10-24T00:00:00+00:00 --root DIR`, then `python scripts/confirm.py --archive DIR --compact DIR/B.npz --hourly DIR/B_hourly.npz --backend B --after A --until U --out results/stage3/confirm_B.json` with `A` and `U` from `DIR/B_replay.json`. The runner is `run_stage3.sh`. |

For each device, `replay_B.txt` is the replay's output, `confirm_B.txt` the printed output and
`confirm_B.json` the full output with every distance and bound.

## Periods and evaluation times

| Device | Period (section 3) | Documents | Evaluation times | H2 to H5: counted, left out | H7 and H8: counted, left out | Run time |
| --- | --- | --- | --- | --- | --- | --- |
| `ibm_kingston` | 2026-02-16 to 2026-10-23 | 1,554 | 498 | 436, 62 | 474, 24 | 144 min |
| `ibm_marrakesh` | 2025-06-15 to 2026-10-23 | 3,027 | 989 | 462, 527 | 516, 473 | 180 min |
| `ibm_torino` | 2025-07-23 to 2026-04-01 | 1,575 | 505 | 53, 452 | 90, 415 | 9 min |

Every evaluation time left out was left out for the same reason: a chain qubit without usable
T1/T2 in the file itself or in the file of some lag. The chains are qubits 0 to 9 and, for the
second GHZ circuit, 60, 61, 62, 63 and 56, on every device.

## Verdicts, frozen code

| | Standing | `ibm_fez` (stage 2) | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` | Across devices |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | primary | passed | passed | passed | **failed** | **does not hold** |
| H2 | secondary | passed | failed | passed | failed | does not hold |
| H3 | primary | passed | passed | passed | passed | holds |
| H4 | secondary | failed | not evaluable | not evaluable | not evaluable | does not hold |
| H5 | primary | passed | passed | passed | passed | holds |
| H7 | primary | passed | passed | passed | **failed** | **does not hold** |
| H8 | primary | passed | passed | passed | passed | holds |
| H9 | primary | passed | passed | passed | passed | holds |

Four of the six primary hypotheses hold across devices: H3, H5, H8 and H9. H1 and H7 do not
hold, each because it failed on `ibm_torino` alone. Both secondary hypotheses do not hold.

What the rules were applied to, on the three replayed devices (stage 2 gives `ibm_fez`):

| | Rule | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` |
| --- | --- | --- | --- | --- |
| H1 | share of rounds with more than 75% of components changed, at least 0.90, T1/T2 and readout | 0.967 and 0.987 (214 and 929 rounds) | 0.937 and 0.978 (253 and 1,312) | **0.783** and 0.936 (60 and 251) |
| H2 | median at 24 h over median at 720 h, at least 0.60 on every circuit | **0.121**, 0.735, **0.429**, 0.615 | 0.907, 0.777, 0.847, 0.852 | **0.409**, **0.167**, **0.444**, **0.317** |
| H3 | readout refresh removes at least 70% on both GHZ circuits | 0.939, 0.914 | 0.899, 0.950 | 1.000, 1.000 |
| H5 | T1/T2 refresh removes at most 25% on the four pilot circuits | 0.000, 0.001, 0.033, 0.111 | 0.012, 0.001, 0.020, 0.159 | 0.000 on all four |
| H7 | T1/T2 refresh removes at least 50% on idles of 20, 50 and 100 µs | 0.800, 0.915, 0.952 | 0.802, 0.917, 0.952 | **0.496**, 0.721, 0.854 (76 times) |
| H8 | no distance above its bound; largest bound is the best single refresh in at least 75% of pairs | 0 above; 0.879 of 10,649 pairs | 0 above; 0.869 of 11,845 | 0 above; 0.931 of 2,024 |
| H9 | share of 168-hour readout differences within two standard errors, at least 0.40 | 0.564 of 115,438 | 0.500 of 120,177 | 0.505 of 23,041 |

The H2 circuits are, in order, GHZ on 5 qubits, GHZ on the second chain, QFT on 5 qubits and an
idle of 400 identity gates.

## The fault found after the run, and the corrected output

**What was wrong.** `archive.compact_documents` took the list of gates from the first document
only. Each replayed device's first documents list no gates, so its compact arrays held no gate
at all, and H4, which asks whether gate error and readout changed together, counted zero
evaluation times. Compacting the stored documents again with the frozen code reproduced the
frozen arrays exactly: 1,484 gates on `ibm_fez`, none on the three replayed devices. The circuit
models are built from the documents themselves, so only H4 could change.

**What was done.** The correction, commit `9046601` ("Correct a fault in the frozen code:
compact the gates of every document, not of the first"), keeps every gate that appears in any
document and fills a missing value with NaN. It was committed and pushed before any corrected
number existed; CI passed. All four devices were then scored again into `results/corrected`.
See `docs/implementations/2026-12-11-compact-gate-set-correction.md`.

**What changed.** Compared leaf by leaf with the frozen output, every value of every device is
identical except H4 and the run time:

| | `ibm_fez` | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` | Across devices |
| --- | --- | --- | --- | --- | --- |
| H4, frozen | failed (43 times) | not evaluable (0) | not evaluable (0) | not evaluable (0) | does not hold |
| H4, corrected | failed (43) | **failed** (407) | **passed** (461) | **failed** (47) | does not hold |
| Removed by a gate-error refresh, corrected | 0.286 | 0.413 | 0.506 | 0.000 | |
| Removed by a readout refresh, corrected | 0.572 | 0.545 | 0.367 | 1.000 | |

H4 asks that on QFT a gate-error refresh removes more of the 168-hour distance than a readout
refresh. The cross-device verdict of every hypothesis is the same under the frozen and the
corrected code.

## The distances at 168 hours, with one family refreshed (medians; not part of any rule)

| Device | Circuit | Nothing refreshed | T1/T2 only | Readout only | Gate error only |
| --- | --- | --- | --- | --- | --- |
| `ibm_kingston` | GHZ, 5 qubits | 0.020 | 0.020 | 0.001 | 0.019 |
| | GHZ, second chain | 0.018 | 0.018 | 0.002 | 0.017 |
| | QFT, 5 qubits | 0.028 | 0.027 | 0.013 | 0.016 |
| | Idle, 400 identity gates | 0.087 | 0.077 | 0.079 | 0.042 |
| `ibm_marrakesh` | GHZ, 5 qubits | 0.023 | 0.023 | 0.002 | 0.022 |
| | GHZ, second chain | 0.074 | 0.074 | 0.004 | 0.073 |
| | QFT, 5 qubits | 0.034 | 0.034 | 0.022 | 0.017 |
| | Idle, 400 identity gates | 0.130 | 0.109 | 0.125 | 0.057 |
| `ibm_torino` | GHZ, 5 qubits | 0.041 | 0.041 | 0.000 | 0.041 |
| | GHZ, second chain | 0.034 | 0.034 | 0.000 | 0.034 |
| | QFT, 5 qubits | 0.051 | 0.051 | 0.000 | 0.051 |
| | Idle, 400 identity gates | 0.037 | 0.037 | 0.000 | 0.037 |

## Limits

- **`ibm_torino`'s gate circuits respond to readout only.** On its four pilot circuits a T1/T2
  or gate-error refresh leaves the distance exactly as it was, while a readout refresh removes
  all of it (table above). Its documents report no gate durations, and `models.build_model`
  puts noise only on the gates the engine gave a relaxation channel, which needs a duration;
  that is the likely cause, read from the code and not traced call by call. Its passes on H3, H5 and H8, and its corrected H4
  failure, therefore test nothing about T1/T2 or gate error. H7 is different: its idles are
  timed delays, which the models do relax, and it failed there on 76 evaluation times
  (0.496 against 0.50 at 20 µs).
- **The dataset observed the devices only from 2026-01-31.** Its rows from before then are
  back-dated calibration dates, not observations. The frozen periods of section 3 start 31 days
  after each device's first event, which for `ibm_marrakesh` and `ibm_torino` is in mid-2025.
  No evaluation time before 2026-01-31 was scored on any device (they were left out for lack of
  usable T1/T2), but H1 counts calibration rounds over the whole period. Seen after the result,
  and exploratory: on `ibm_torino` the 11 T1/T2 rounds before 2026-01-31 give a share of 0.091
  and the 49 after it 0.939. A check from the start of observation was declared before it ran,
  in `results/sensitivity-observed-start`; it does not change any verdict here. Its result,
  exploratory: from 2026-03-03 `ibm_torino`'s H1 passes, exactly at its threshold (27 of 30
  T1/T2 rounds), and its H7 still fails (0.469 at 20 µs). Nothing else changes verdict.
- **`ibm_torino`'s data ends on 2026-04-01,** so its period holds 53 evaluation times for H2 to
  H5, above the minimum of 20 but far fewer than the others.
- **`ibm_marrakesh` left out 527 of 989 evaluation times** for lack of usable T1/T2.
- **`ibm_kingston`'s first documents lack gate errors.** On qubits 0 to 4 every gate the
  circuits use has a gate error only from the document of 2026-02-15, on the second chain from
  2026-01-31. At the 1- to 168-hour lags no scored time uses an earlier document; at the
  720-hour lag 4 of 407 times on the first chain and 4 of 436 on the second do. That lag enters
  only H2 (secondary).
- **Model against model,** as in stage 2. Whether a device follows its newest calibration is
  the hardware test's question; no job of that series has run.
- **The replay of gate errors** could be checked against an archive only on `ibm_fez`
  (`results/stage3-prep`); on the other devices it rests on the treatment of flagged failed
  calibrations fixed before the freeze.
- **The run logs' "confirm exit 0" lines are not evidence.** The runner read the exit status
  after another command, so it always logged 0. A device counts as scored because its result
  file exists. In `results/corrected`, two devices crashed for lack of memory on the first
  attempt and were scored again alone; the simulation is exact, so a repeat gives the same
  numbers.

## Attribution

The calibration data of `ibm_kingston`, `ibm_marrakesh` and `ibm_torino` come from the dataset
`phanerozoic/qiskit-calibration-drift` on Hugging Face, licensed CC BY 4.0; the tables here are
derived from it. The devices are IBM Quantum systems. We acknowledge the use of IBM Quantum
services for this work; the views expressed are those of the authors and do not reflect the
official policy or position of IBM or the IBM Quantum team. IBM's terms of use for derived
calibration statistics have not been checked against the agreement's text, which could not be
reached.
