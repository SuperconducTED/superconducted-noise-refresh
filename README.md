# superconducted-noise-refresh

What does a stale calibration cost a quantum simulator's noise model, and which calibration
fields are worth refreshing?

A simulator noise model built from a device's calibration is exact for one moment. The device
is re-measured many times a day, so the model ages. This repository measures, on archived IBM
calibration history, how fast that ageing shows up in simulated output and which parts of the
calibration are responsible, so that a simulator user knows what to refresh and what to leave.

**Status on 2026-12-11: the protocol is frozen, and the confirmatory simulation results of
stages 2 and 3 are in.** [`PROTOCOL.md`](PROTOCOL.md) fixes what is tested, on which held-out
data, and what counts as failing; it was frozen by the commit `protocol: freeze` on 2026-12-10,
which was pushed before any held-out data was parsed. On four weeks of held-out `ibm_fez` data
all six primary hypotheses passed ([`results/stage2/`](results/stage2/)). Across four devices,
four of the six primary hypotheses hold and two do not, each because it failed on `ibm_torino`
alone ([`results/stage3/`](results/stage3/)). A fault found in the frozen code after stage 3
was corrected under section 8; it changed only the secondary H4 and no cross-device verdict
([`results/corrected/`](results/corrected/)). No hardware series has run.
[`ROADMAP.md`](ROADMAP.md) is the plan from here to a journal article.

The sections "What the pilot found" and "Since the pilot" below are exploratory: one device,
24 evaluation times, thresholds set on the same data. They are the basis of the hypotheses,
not results.

## Held-out `ibm_fez` (confirmatory)

`ibm_fez` from 2026-11-13 to 2026-12-10, 711 snapshots, 44 evaluation times, scored by the code
at the freeze commit. Full output: [`results/stage2/`](results/stage2/).

| | Standing | Outcome | Statistic |
| --- | --- | --- | --- |
| H1 Changes arrive in whole-family batches | primary | passed | 100% of T1/T2 rounds and 99% of readout rounds |
| H2 Staleness loss is front-loaded | secondary | passed | 24 h over 720 h: 0.66 to 0.89 |
| H3 Readout carries the loss on shallow circuits | primary | passed | a readout refresh removes 93% and 96% |
| H4 Gate error overtakes readout on QFT | secondary | **failed** | gate error removes 29%, readout 57% |
| H5 T1/T2 is nearly redundant without delays | primary | passed | a T1/T2 refresh removes at most 18% |
| H7 On delays T1/T2 carries the loss | primary | passed | a T1/T2 refresh removes 84% to 94% |
| H8 The bound holds and names the family to refresh | primary | passed | 0 of 7,084 exceeded; right in 88.6% of 1,012 pairs |
| H9 Most readout changes are within their own noise | primary | passed | 59% of 13,754 within two standard errors |

These are distances between two models. A 168-hour staleness distance is 0.018 to 0.077 here,
against 0.019 to 0.033 between two 4,096-shot samples of one distribution, so what the result
is worth in practice waits for the hardware test.

## Four devices (confirmatory)

`ibm_kingston`, `ibm_marrakesh` and `ibm_torino` replayed from the public dataset
`phanerozoic/qiskit-calibration-drift` (CC BY 4.0) and scored by the frozen code; `ibm_fez` from
stage 2. Full output, limits and attribution: [`results/stage3/`](results/stage3/).

| | Standing | `ibm_fez` | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` | Across devices |
| --- | --- | --- | --- | --- | --- | --- |
| H1 | primary | passed | passed | passed | **failed** | **does not hold** |
| H2 | secondary | passed | failed | passed | failed | does not hold |
| H3 | primary | passed | passed | passed | passed | holds |
| H4 | secondary | failed | failed* | passed* | failed* | does not hold |
| H5 | primary | passed | passed | passed | passed | holds |
| H7 | primary | passed | passed | passed | **failed** | **does not hold** |
| H8 | primary | passed | passed | passed | passed | holds |
| H9 | primary | passed | passed | passed | passed | holds |

\* After the correction of `9046601`; under the frozen code H4 was "not evaluable" on the three
replayed devices. Every other entry is the same under both.

Two things weigh on `ibm_torino`, and the article has to report them beside its failures. Its
documents carry no gate durations, so its gate circuits respond to readout only, and its passes
on H3, H5 and H8 test nothing about T1/T2 or gate error. And the public dataset observed every
device only from 2026-01-31, while `ibm_torino`'s period starts in July 2025, so H1 counts
back-filled calibration rounds there. A check from the start of observation was declared before
it ran ([`results/sensitivity-observed-start/`](results/sensitivity-observed-start/)); it is
exploratory and changes no verdict. In it `ibm_torino`'s H1 passes, exactly at its threshold
(27 of 30 T1/T2 rounds), so H1 holds on all four devices there; its H7 still fails.

## What the pilot found

`ibm_fez`, 2,926 hourly snapshots over 184 days. Full output and provenance:
[`results/pilot/`](results/pilot/).

**Calibration changes arrive in whole-family batches.** In 63% of hourly rounds nothing
changes. When T1 and T2 change (171 rounds, about once a day) more than 95% of qubits change
together, every time. Readout changes in 743 rounds and covers more than 95% of qubits in 720
of them. Each gate type is re-measured in its own batch. There is no regime in which a small
fraction of a family moves.

**Most of the loss is in after one day.** Total variation distance between the output of a
model built from the current calibration and one built from an older calibration, median over
24 evaluation times:

| Circuit | Whole noise effect | 6 h old | 24 h old | 7 days old | 30 days old |
| --- | --- | --- | --- | --- | --- |
| GHZ, 5 qubits | 0.091 | 0.016 | 0.020 | 0.021 | 0.028 |
| GHZ, 5 qubits, second chain | 0.145 | 0.032 | 0.050 | 0.043 | 0.071 |
| QFT, 5 qubits | 0.202 | 0.018 | 0.030 | 0.035 | 0.036 |
| Idle, 5 qubits, 400 identity gates | 0.680 | 0.023 | 0.065 | 0.070 | 0.075 |

For scale, two independent 4,096-shot samples of the same distribution differ by about 0.02
to 0.03 on these circuits.

**The loss sits in different families for different circuits.** A 7-day-old model with one
family refreshed, same distance:

| Circuit | Nothing refreshed | Readout only | Gate error only | T1/T2 only |
| --- | --- | --- | --- | --- |
| GHZ, 5 qubits | 0.021 | 0.002 | 0.017 | 0.021 |
| GHZ, 5 qubits, second chain | 0.043 | 0.002 | 0.043 | 0.043 |
| QFT, 5 qubits | 0.035 | 0.025 | 0.018 | 0.036 |
| Idle, 5 qubits, 400 identity gates | 0.070 | 0.068 | 0.036 | 0.060 |

Readout carries the loss on shallow circuits and gate error takes over as gates accumulate.
Refreshing T1 and T2 alone recovers little anywhere. In Aer's device model the reported gate
error fixes each gate's total infidelity, so T1 and T2 only decide how that infidelity is
split between relaxation and depolarizing.

**Scoping the model to the circuit's qubits outweighs any update scheme.** Building the model
for all 156 qubits took 12.5 s and each 5-qubit run then took 4.8 s. Building it for the
circuit's 5 qubits took 0.26 s and a run took 0.13 s.

## Since the pilot

Exploratory, same device and period, a second machine. Each folder's README has the tables.

**The model against the one people use** ([`results/stage4/`](results/stage4/)). The model now
adds thermal relaxation on `delay` instructions, as Aer's `NoiseModel.from_backend` does, and
is compared with `from_backend` built on the same snapshot through IBM's own target converter.
On 24 snapshots the gate channels agree to 2e-15, the delay relaxation agrees, and circuit
outputs are identical when measurement is ideal. The models differ in three explained ways:

- Readout. This study's model uses each qubit's two assignment probabilities; `from_backend`
  uses the single `readout_error` for both. That alone moves the output by a median of 0.013
  to 0.025 in total variation, the size of a week of staleness, and by 0.45 on one snapshot.
  Run under both ([`results/readout-convention/`](results/readout-convention/)), the attribution
  keeps its direction: a readout refresh removes 85% to 96% of the 7-day distance on GHZ up to
  5 qubits either way, and the best single refresh is the same in 25 of 26 circuits. What changes
  is the size of the distance, which is 14% to 36% smaller on the eight GHZ circuits under the
  single error.
- Unusable qubits. The engine's rule gives a qubit with missing T1/T2, or T2 > 2 T1, no error at
  all; Aer truncates or assumes T2. One to three of 156 qubits are affected in each snapshot.
- Gate sets. `rx` and `rzz` only here; relaxation on `reset` and `measure_2` only in Aer.

Which model the article uses is not decided. The rewritten builder reproduces the pilot's
per-file distances to 1e-13. With Aer's own builder, a whole-device model took 3.4 s to build
and 1.4 s per 5-qubit run; scoped to the circuit's 5 qubits, 0.08 s and 0.09 s.

**Where the family that carries the loss changes** ([`results/stage5/`](results/stage5/)). A
sweep at 7 days of staleness, median over 24 evaluation times:

| Varied | Best single refresh |
| --- | --- |
| Depth, mirror circuits on 5 qubits | readout up to 16 cz gates, gate error from 32 |
| Width, GHZ on 2 to 10 qubits | readout at every width |
| Idle time on delays, 5 excited qubits | readout at 1 microsecond, T1/T2 from 5 |
| A 5-qubit GHZ state held on delays | readout up to 5 microseconds, T1/T2 from 20 |

On circuits without delays, T1 and T2 being old costs at most 0.0011 by itself. On delays it
is most of the loss, which the pilot's identity-gate circuit could not show.

**A bound that needs no simulation** (`noise_refresh.sensitivity`). From a circuit's
instruction list and two calibrations, an upper bound on the distance between the two models'
outputs, in total and per family. It was exceeded in 0 of 3,864 measured distances. The family
with the largest bound was the family that costs most by itself in 90% of 552 circuit-and-time
pairs, and the best single refresh in 90%; where one family costs at least twice the next
(418 pairs), it was right in 97%. It is loose: the measured distance is about a third of it at
the median. It was developed on the data it is scored on here.

**The public dataset can be replayed, with one unsolved problem**
([`results/stage3-prep/`](results/stage3-prep/)). A reader rebuilds device states from the
public event table. On 24 `ibm_fez` documents it reproduces T1, T2 and the readout fields
exactly. Gate errors are not always reproduced: the table holds failed calibrations that the
device's served documents did not keep, and an event table cannot say that a device went back
to an older calibration.

**A hardware test of readout is drafted, not registered**
([`docs/hardware-preregistration.md`](docs/hardware-preregistration.md),
[`results/hardware-sizing/`](results/hardware-sizing/)). Every assignment probability in the
archive lies on a grid of 1/4096, and round by round the new readings fit counts out of 4,096,
2,048 or 1,024 shots. Measured against two 4,096-shot estimates, 55% of the chain's readings
that changed over 7 days moved by less than two standard errors. The model-to-model distances
above therefore include the estimation noise of the readings. The draft proposes two circuits
run repeatedly on the device and a score for how much of the change between readings the device
confirms. The code for all of it exists: the scoring, the script that submits the runs, the one
that stores the calibration documents the old readings come from, and the one that scores a
finished series. Two trial jobs have run; no job of the series has, and no count has been opened.
The same look at the archive shows
that readout was renewed 4.3 times a day before 2026-10-27 and 1.1 times a day from then on.
On synthetic readings ([`results/hardware-sparse-rounds/`](results/hardware-sparse-rounds/)) the
design needs rounds inside the series: at one round in ten days two series in three are
inconclusive whatever the device does, and with coarser readings a moderately drifting device
is called better less often.

A draft related-work table from a full-text literature check is in
[`docs/related-work-draft.md`](docs/related-work-draft.md). It has been spot-checked only.

## Reproduce

Python 3.11 or newer. The calibration archive lives on the `calibration-data` branch of the
noise engine and is never copied here; one script exports a pinned ref of it.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest

git clone https://github.com/SuperconducTED/superconducted-noise-engine.git ../engine
scripts/export_archive.sh ../engine archive
python scripts/compact_archive.py   --archive archive --out archive/ibm_fez.npz
python scripts/change_structure.py  --archive archive --compact archive/ibm_fez.npz --out results/run/change_structure.json
python scripts/build_cost.py        --archive archive --out results/run/build_cost.json
python scripts/staleness.py         --archive archive --compact archive/ibm_fez.npz --out results/run/staleness.json
python scripts/validate_model.py    --archive archive --compact archive/ibm_fez.npz --out results/run/model_validation.json
python scripts/sweep.py             --archive archive --compact archive/ibm_fez.npz --out results/run/sweep.json
python scripts/hardware_sizing.py   --archive archive --compact archive/ibm_fez.npz --out results/run/hardware_sizing.json
```

The confirmatory run of stage 2 needs the archive at the ref `PROTOCOL.md` section 3 names:

```bash
scripts/export_archive.sh ../engine ../heldout 5b227ec7754bcb2fe1e5d57ed051f4305ff67e76
python scripts/compact_archive.py --archive ../heldout --out ../heldout/ibm_fez.npz
python scripts/confirm.py --archive ../heldout --compact ../heldout/ibm_fez.npz --after 2026-11-13T11:07:46+00:00 --out results/run/confirm_ibm_fez.json
```

The export is about 4.6 GB; keep it outside any folder that is synchronised to a cloud drive.
The staleness script takes about ten minutes; the validation and the sweep take up to half an
hour each. `results/pilot` was produced by the scripts as they stood at commit `40faf5a`.

`scripts/validate_public_replay.py` also needs the public dataset's parquet file and
`pip install -e ".[public]"`; [`results/stage3-prep/`](results/stage3-prep/) names the revision.

## Layout

| Path | What it holds |
| --- | --- |
| `src/noise_refresh/archive.py` | Reads the exported archive and reduces it to arrays |
| `src/noise_refresh/changes.py` | Which families change in a round, and how much of each |
| `src/noise_refresh/models.py` | A device noise model from one snapshot, and snapshots refreshed one family at a time |
| `src/noise_refresh/standard.py` | Aer's `from_backend` on a backend replayed from a snapshot, and the comparison with `models.py` |
| `src/noise_refresh/circuits.py` | Benchmark circuits placed on physical qubits |
| `src/noise_refresh/outcome.py` | Exact output distributions and distances between them |
| `src/noise_refresh/sensitivity.py` | A bound on the output shift between two calibrations, from the circuit's instruction list |
| `src/noise_refresh/experiment.py` | The staleness experiment and the sweep |
| `src/noise_refresh/public.py` | Replays the public event table into snapshot documents |
| `src/noise_refresh/confirm.py` | The frozen rules: which evaluation times count, and each hypothesis as passed, failed or not evaluable |
| `src/noise_refresh/hardware.py` | Scores readout readings of different ages against counts measured on the device |
| `src/noise_refresh/ledger.py` | Keeps what a series of hardware runs has been charged, across starts of the script that submits them |
| `src/noise_refresh/series.py` | Reads a hardware series back from disk: which runs count, which calibration documents are pooled, the registered outcome and what is reported with it |
| `scripts/` | One command per measurement; each writes JSON with its provenance |
| `results/stage2/` | Confirmatory: held-out `ibm_fez` scored by the frozen code |
| `results/stage3/` | Confirmatory: the three replayed devices scored by the frozen code, and the verdicts across devices |
| `results/corrected/` | Confirmatory: all four devices scored again after the section 8 correction of `9046601` |
| `results/sensitivity-observed-start/` | Exploratory, declared before it ran: the replayed devices from the start of the dataset's observation |
| `results/pilot/` | The pilot's output |
| `results/stage4/`, `results/stage5/`, `results/stage3-prep/`, `results/readout-convention/`, `results/hardware-sizing/`, `results/hardware-sparse-rounds/` | Exploratory output since the pilot |
| `docs/hardware-preregistration.md` | The draft pre-registration of the hardware test |
| `docs/implementations/` | One document per change: why, how, the mathematics, how it was verified |
| `docs/lessons-learned.md` | Pitfalls found so far and what now guards each one; what is still not verified |

## Relation to the SuperconducTED noise engine

This study is independent of the engine's fuzzy layer. It depends on the engine at a pinned
commit for the calibration snapshot type and for the reference builder, whose rules decide
which qubits and gates receive an error, and it reads the engine's calibration archive at a
pinned ref. Nothing in the engine changes for it.

## Author and acknowledgements

Mert Efe Şensoy, TED University. The study began as a CMPE 490 project supervised by
Dr. Fırat Akba.

It stands on work by the SuperconducTED team: the calibration poller and archive
(Baha Jarad), the thermal-relaxation reference builder (Bengisu), and the Aer integration
and benchmark harness (Burak Öztekin). Stage 3 uses the public `qiskit-calibration-drift`
dataset by Charles Norton (CC-BY-4.0); the tables in `results/stage3`, `results/corrected` and
`results/sensitivity-observed-start` are derived from it. We acknowledge the use of IBM Quantum
services for this work; the views expressed are those of the authors and do not reflect the
official policy or position of IBM or the IBM Quantum team.

IBM, IBM Quantum, Qiskit and Qiskit Aer are trademarks of IBM. This is an independent student
project, not affiliated with or endorsed by IBM.

## Licence

MIT. See [`LICENSE`](LICENSE).
