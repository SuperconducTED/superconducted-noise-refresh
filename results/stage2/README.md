# Stage 2: held-out `ibm_fez`, 2026-12-10

Confirmatory. This is the first output of the frozen analysis: the hypotheses, their pass rules
and the code that scores them were fixed by the commit `protocol: freeze` (`a79f17f`), which was
pushed at 2026-12-10T10:54:29Z, before any snapshot of this period was parsed. Nothing in
`PROTOCOL.md` sections 2 to 6 was changed afterwards.

| | |
| --- | --- |
| Period | `ibm_fez` after 2026-11-13T11:07:46Z; files 2026-11-13T12:27 to 2026-12-10T09:47, 711 snapshots |
| Archive | `calibration-data` @ `5b227ec7754bcb2fe1e5d57ed051f4305ff67e76`, exported from a fetch of that commit alone |
| Code | this repository @ `a79f17f56fbbc3e6066ac9d6777b0b25f839bd4c`, no tracked file changed (`code_commit.txt`) |
| Engine | `superconducted-noise-engine` @ `667972c597892b54f4b8c5105229e345280e9da0` |
| Machine | Windows 11, Intel processor with 20 logical cores, Python 3.12.10, qiskit 2.4.1, qiskit-aer 0.17.2, numpy 2.4.4 |
| Command | `python scripts/confirm.py --archive DIR --compact DIR/ibm_fez.npz --backend ibm_fez --after 2026-11-13T11:07:46+00:00 --out results/stage2/confirm_ibm_fez.json` |

`confirm_ibm_fez.txt` is the printed output and `confirm_ibm_fez.json` the full output with
provenance, every distance and every bound. The run took 46.3 minutes.

## Evaluation times

44 evaluation times on the grid of 00:00 and 12:00 UTC. None was left out: every lag had a
calibration, every chain qubit had usable T1 and T2, and no model failed to build. The chains
are qubits 0 to 9 and, for the second GHZ circuit, 60, 61, 62, 63 and 56.

## Verdicts

| | Standing | Outcome | What the rule was applied to | Counted |
| --- | --- | --- | --- | --- |
| H1 | primary | passed | More than 75% of components change in 100% of the rounds where T1/T2 changes and in 99.1% of those where readout changes; threshold 90% | 23 and 113 rounds |
| H2 | secondary | passed | Median distance at 24 h over median at 720 h: 0.84, 0.66, 0.87, 0.89; threshold 0.60 on every circuit | 44 times each |
| H3 | primary | passed | A readout refresh removes 92.5% and 96.0% of the 168-hour distance on the two GHZ circuits; threshold 70% | 43 times each |
| H4 | secondary | **failed** | On QFT a gate-error refresh removes 28.6% and a readout refresh 57.2%; the rule needs gate error to leave less | 43 times |
| H5 | primary | passed | A T1/T2 refresh removes -2.9%, 1.5%, 0.2% and 18.0% on the four pilot circuits; threshold at most 25% | 43 times each |
| H7 | primary | passed | A T1/T2 refresh removes 84.4%, 93.5% and 94.4% on idles of 20, 50 and 100 microseconds; threshold 50% | 43 times each |
| H8 | primary | passed | 0 of 7,084 measured distances above their bound; the family with the largest bound is the best single refresh in 88.6% of pairs; threshold 75% | 1,012 pairs |
| H9 | primary | passed | 59.2% of readout differences over 168 hours are within two standard errors of two 4,096-shot estimates; threshold 40% | 13,754 differences |

All six primary hypotheses passed. Of the two secondary ones, H2 passed and H4 failed. H3, H4,
H5 and H7 count the evaluation times at which the family they are about changed, which is 43 of
the 44.

The negative value in H5 is a refresh that leaves the median distance slightly larger than no
refresh; it is within the rule, which bounds the share from above.

## The distances themselves (medians over the 44 evaluation times; not part of any rule)

| Circuit | Whole noise effect | Sampling floor | 1 h old | 6 h | 24 h | 168 h | 720 h |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GHZ, 5 qubits | 0.099 | 0.019 | 0.000 | 0.019 | 0.022 | 0.018 | 0.026 |
| GHZ, 5 qubits, second chain | 0.137 | 0.022 | 0.000 | 0.023 | 0.026 | 0.035 | 0.040 |
| QFT, 5 qubits | 0.205 | 0.020 | 0.000 | 0.017 | 0.027 | 0.023 | 0.031 |
| Idle, 5 qubits, 400 identity gates | 0.685 | 0.033 | 0.000 | 0.011 | 0.062 | 0.077 | 0.070 |

A 168-hour-old model with one family refreshed, same distance:

| Circuit | Nothing refreshed | T1/T2 only | Readout only | Gate error only |
| --- | --- | --- | --- | --- |
| GHZ, 5 qubits | 0.018 | 0.019 | 0.001 | 0.018 |
| GHZ, 5 qubits, second chain | 0.035 | 0.034 | 0.001 | 0.034 |
| QFT, 5 qubits | 0.023 | 0.023 | 0.010 | 0.016 |
| Idle, 5 qubits, 400 identity gates | 0.077 | 0.063 | 0.068 | 0.037 |

The sweep, at 168 hours: which single refresh leaves the least.

| Varied | Best single refresh |
| --- | --- |
| Depth, mirror circuits on 5 qubits | readout up to 32 `cz` gates, gate error from 64 |
| Width, GHZ on 2 to 10 qubits | readout at every width |
| Idle time on delays, 5 excited qubits | readout at 1 microsecond, T1/T2 from 5 |
| A 5-qubit GHZ state held on delays | readout at 1 microsecond, T1/T2 from 5 |

In the exploratory sweep gate error overtook readout between 16 and 32 `cz` gates; here it does
so between 32 and 64. This table is descriptive and no hypothesis rests on it.

## Limits

- One device and four weeks. Whether a hypothesis holds across devices needs stage 3.
- Model against model. A staleness distance at 168 hours is 0.018 to 0.077 here, and the
  distance between two 4,096-shot samples of one distribution is 0.019 to 0.033 on the same
  circuits. Whether the device itself follows the newest calibration is the hardware test's
  question, and no job of that series has run.
- H9 assumes 4,096 shots a reading, the smallest standard error the grid allows, so it can only
  understate the share of differences within the noise.
- One workstation; continuous integration has not run on the commit that scored this.
