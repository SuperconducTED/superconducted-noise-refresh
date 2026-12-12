# Roadmap to a journal article

**Goal.** One journal article, separate from the SuperconducTED noise-engine article, on what
a stale calibration costs a simulator noise model and which calibration fields are worth
refreshing.

**State on 2026-11-13.** A pilot on one device, a tested package and a draft protocol. Nothing
is confirmed. Dates below are proposed targets, not commitments.

**Progress on exploratory data, 2026-11-13.** Work that needed neither held-out data nor a
decision was brought forward; each stage below says what exists. None of it is a result, the
protocol is not frozen, and `PROTOCOL.md` section 7 lists six decisions it leaves open.

**State on 2026-12-11.** The protocol is frozen (`protocol: freeze`, 2026-12-10, pushed before
any held-out data was parsed). Stage 1 and stage 4 are done. Stage 2 is scored: on held-out
`ibm_fez` all six primary hypotheses passed, H2 passed and H4 failed (`results/stage2`). Stage 3
is scored: across four devices H3, H5, H8 and H9 hold, and H1 and H7 do not, each because of
`ibm_torino` alone (`results/stage3`). The hardware test is designed and not registered. The target dates below were
written on 2026-11-13 and several have passed; each stage's last paragraph says where it
stands.

## What the article has to show

A measurement on one device is a short paper. Each of these is needed for more:

| # | Requirement | Why a reviewer asks for it | Where it is done |
| --- | --- | --- | --- |
| R1 | The findings hold on data that was not looked at | The pilot chose its own thresholds | Stage 2 |
| R2 | They hold on more than one device | One device is an anecdote | Stage 3 |
| R3 | The model is the one people use | Results about a home-made model do not transfer | Stage 4 |
| R4 | A method, not only a measurement | A journal wants something a reader can apply | Stage 5 |
| R5 | Agreement with the device, not only with the newest model | The newest calibration is itself a noisy reading | Stage 6 |
| R6 | A position in the literature checked against full texts | The pilot's search read summaries only | Stage 1 |

## Stages

### Stage 1. Freeze the protocol (target: November 2026)

- Review every hypothesis and threshold in [`PROTOCOL.md`](PROTOCOL.md) section 4.
- Fix the circuit list and the evaluation grid.
- Choose the hardware route (protocol section 6).
- Full-text literature check, written up as a related-work table with what each paper does
  and does not claim.
- Commit `protocol: freeze`. No held-out data is read before it.

Done when: the freeze commit exists and the related-work table is in the repository.

Exists: a draft table from a full-text search, `docs/related-work-draft.md`, spot-checked on
five claims. Still to do: the author's own reading of the closest papers, the one repository
the search did not open, and the freeze itself.

On 2026-12-11: done. The freeze commit exists, with H7 to H9 added, H6 dropped and H2 and H4
marked secondary before it. The related-work table is still a draft that the author has not
read against the papers.

### Stage 2. Confirm on held-out `ibm_fez` data (target: December 2026)

- Export a later ref of the calibration archive; evaluate only at times after
  2026-11-13T11:07:46Z, every distinct state.
- Report each hypothesis as passed or failed against its frozen rule.

Done when: a results folder holds the three scripts' output at a pinned ref, and the README
states pass or fail per hypothesis.

On 2026-12-11: scored, on 44 evaluation times from 2026-11-13 to 2026-12-10, at the archive ref
the protocol names. Pass or fail per hypothesis is in `results/stage2` and in the README.

### Stage 3. Other devices (target: December 2026 to January 2027)

- Read the public `qiskit-calibration-drift` dataset and replay it into snapshot documents.
  The engine repository already does this replay for `ibm_fez`
  (`docs/evidence/public-archive-overlap-2026-10/compare_public_archive.py`) and reproduces
  the team's archive from it.
- Rerun stage 2 on every Heron device in the dataset.
- Check the dataset's licence terms and IBM's terms for republishing calibration values before
  any derived table is committed.

Done when: the same pass or fail table exists per device.

Exists: the reader (`noise_refresh.public`), tested, and checked on `ibm_fez` rows of the
exploratory period only (`results/stage3-prep`). Still to do: decide how flagged failed
calibrations are replayed, check the licence and IBM's terms, and, after the freeze, run it on
the other devices.

On 2026-12-11: running. The reader is checked by outcome on `ibm_fez` (the archive's verdict on
seven of eight hypotheses over two weeks), flagged failed calibrations are left out by the
frozen protocol, and the dataset's devices are `ibm_kingston`, `ibm_marrakesh` and
`ibm_torino`. `ibm_kingston` is being scored. The check of the licence and of IBM's terms is
still open and comes before any table derived from these devices is committed.

Later on 2026-12-11: scored, by the frozen code, on all three devices (`results/stage3`). Across
the four devices, H3, H5, H8 and H9 hold; H1 and H7 do not, each failing on `ibm_torino` alone;
H2 and H4 (secondary) do not. A fault in the frozen code was found after the run and corrected
under protocol section 8 (`9046601`); every device was scored again (`results/corrected`), and
only H4 changed, on the three replayed devices, with no change across devices. `ibm_torino`
carries no gate durations, so its gate circuits respond to readout only, and the dataset
observed the devices only from 2026-01-31; both are reported as limits, and an exploratory check
from the start of observation was declared before it ran (`results/sensitivity-observed-start`).
It ran that night: `ibm_torino`'s H1 passes there, exactly at its threshold, so H1 holds on all
four devices in that check; its H7 still fails. Exploratory; the confirmatory verdicts stand.
Licence: the dataset is CC BY 4.0, and the derived tables carry its attribution. IBM's terms
could not be read in full; no clause against publishing derived statistics was found on the
pages that could be reached.

### Stage 4. Make the model the standard one (target: January 2027)

- Add relaxation on `delay` instructions, as Aer's device model does. Without it the role of
  T1 and T2 during idling is untested.
- Validate `build_model` against `NoiseModel.from_backend` on a device target built from a
  snapshot, channel by channel.
- Replace the untuned builder so that device-wide timings are fair, and time
  `from_backend` itself.

Done when: a test asserts agreement with `from_backend`, and the timing table uses it.

Exists: all three items, with their tests and `results/stage4`. Gate and delay channels agree
with `from_backend`; readout and the treatment of unusable qubits do not, by construction.
Still to do: choose between the two (protocol section 7, decisions 1 to 3).

On 2026-12-11: done. The freeze settles the choice: `build_model` with the two assignment
probabilities, and an evaluation time at which the engine's skip rule applies is left out.

### Stage 5. The method (target: January to February 2027)

- Sweep depth, width and idle time until the family that carries the loss changes.
- A per-circuit sensitivity score, computable without simulating, that predicts which family
  to refresh. Test it against the measured attribution.
- The refresh rule: the cheapest set of families to refresh that keeps a model within a stated
  distance of the current one. Compare it with full rebuild, never rebuild, periodic rebuild
  and a level forecast (hypothesis H6).

Done when: the score's predictions and the rule's cost and accuracy are reported on held-out
data for every device.

Exists: the sweep and a score, a rigorous upper bound on the output shift computed from the
instruction list (`noise_refresh.sensitivity`, `results/stage5`), developed and scored on the
exploratory period. Still to do: a pass rule for it in the protocol, the refresh rule and its
comparison with the baselines and a level forecast (H6), and the held-out evaluation.

On 2026-12-11: partial. The bound has a pass rule (H8) and passed on held-out `ibm_fez`. The
refresh rule and the comparison with a forecast are not written; the freeze leaves them
exploratory, and they cannot later be confirmatory on these periods.

### Stage 6. Hardware (starts as early as stage 1 allows; runs for weeks)

- Pre-register the readout test before the first job: circuits, shots, qubits, schedule,
  scoring and pass rule.
- Run it repeatedly over days and score readout values of different ages against the counts.
- This stage is bound by calendar time and by the monthly QPU allowance, so it starts first
  and finishes last.

Done when: the pre-registered rule has been applied to the collected counts, whichever way it
comes out.

Exists (2026-11-14): a draft pre-registration, `docs/hardware-preregistration.md`, with its
scoring code (`noise_refresh.hardware`) and a sizing simulation on the exploratory archive
(`results/hardware-sizing`), and `scripts/hardware_collect.py`, which submits the runs and
has run only against a simulated device. Added 2026-12-09: the parts of the analysis that pick
readings by calibration date, assign runs to UTC days and apply the 14-day minimum, and a
synthetic sizing of the design under rare readout rounds (`results/hardware-sparse-rounds`).
The budget for the series is 10 minutes of processor time on an account that reaches
`ibm_fez`. The script that submits the runs can now be started once per run by a scheduler,
with its charges kept in a ledger. One trial job ran on 2026-12-09 (3 seconds charged). Decided on
2026-12-10: 8,192 shots and a 5-qubit GHZ circuit as a third circuit of every run. Still to do: the nine open items the draft lists, what one job is charged, the
script that reads the stored runs, the registration commit, and the series itself.

On 2026-12-11: blocked on the registration commit only. The design is decided (8,192 shots,
two readout circuits and a 5-qubit GHZ circuit, two runs a day for 21 days), the analysis and
the collector are written, and two trial jobs have fixed the cost at 9 seconds a run.

Later on 2026-12-11: the last code the registration needed is written and tested on invented
runs (`noise_refresh.series`, `scripts/hardware_outcome.py`, `scripts/hardware_documents.py`):
reading a series back, storing the documents the old readings come from, the outcome, and the
GHZ distances against the frozen model. The draft's section 9 now lists five decisions and
eighteen open items, each with a proposal. Still to do: the author's settling of those items,
the registration commit, the scheduler entries, and the series itself.

### Stage 7. Course deliverable (end of the Fall 2026 semester)

The CMPE 490 report is written from whatever stages 1 to 3 have produced by then. It does not
wait for stages 4 to 6.

On 2026-12-11: the second progress report is written. The author decided on 2026-12-10 that
the course's final paper reports stages 1 to 3 only, and that the full experiment, the hardware
series included, is for the journal article.

### Stage 8. Manuscript (target: draft March 2027, submission April to May 2027)

- Draft in this repository.
- Archive the code and the result files with a DOI, and tag the release the article cites.
- Circulate the draft to everyone named in the acknowledgements and to the course supervisor
  before submission.
- Post a preprint, then submit.

## Choosing the journal

Decide after stage 3, when it is clear how general the result is. The nearest published work
appeared in these venues, which makes them the natural candidates:

| Venue | Neighbouring work published there |
| --- | --- |
| ACM Transactions on Quantum Computing | Dasgupta and Humble on the stability of noisy devices |
| EPJ Quantum Technology | Bravo-Montes et al. on selecting noise models through emulators |
| IEEE Transactions on Computer-Aided Design | QuBound, per the engine repository's novelty check |
| Physical Review Applied | Ji et al. on data-efficient noise modelling |

Before choosing, check for each candidate: scope, article length, open-access fees, the data
and code availability policy, and the policy on disclosing AI-assisted tools.

## What would change the plan

- **H1 to H3 fail on other devices.** The result is specific to one machine. Write it as a
  short paper about that machine and stop at stage 3.
- **The hardware test shows fresh readout predicts the device no better than old readout.**
  The article becomes a negative result: refreshing does not matter. It is still an article,
  and the pre-registration is what makes it one.
- **Stage 4 changes the attribution.** If delay relaxation makes T1 and T2 matter, H5 is
  rewritten before the freeze, or reported as failed after it.
- **A full-text search finds the same study.** Reposition around what remains: the method of
  stage 5 or the hardware result of stage 6.

## Boundaries

- This article does not claim that a level predicts the device better than the latest reading
  for T1 decay. That is the noise-engine team's question and stays in their article.
- Data from the team's hardware test is used here only with its owners' written agreement.
- The calibration archive is read at a pinned ref and never copied into this repository.
