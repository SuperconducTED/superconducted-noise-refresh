# 2026-12-11: compact-gate-set-correction

A correction of a fault in the frozen code, under section 8 of `PROTOCOL.md`. Approved by the
author on 2026-12-11, before any corrected output existed.

## Problem / Motivation

`noise_refresh.archive.compact_documents` reduces calibration documents to arrays. It took the
list of gates, `gate_keys`, from the first document only, and dropped every gate of a later
document that was not in that list. For the team's archive this is harmless: its first
document lists every gate of the device.

A replay of the public dataset (stage 3) starts at the device's first event, before the device
has published any gate. On `ibm_kingston` the first ten replayed documents, 17 to 22 January
2026, list no gate at all, so the arrays of the whole replay hold no gate error. H4 counts the
evaluation times at which both the gate errors and the readout of the QFT chain changed over
168 hours; with no gate error in the arrays it counted none, and the frozen code reported H4
as not evaluable on `ibm_kingston`. That outcome is an artefact of the fault, not a property
of the device.

The fault was found on 2026-12-11 by an exploratory look at the scored `ibm_kingston` arrays,
after the frozen code had scored that device and while it was scoring `ibm_marrakesh`.

## What changed

| File | One-sentence description |
| --- | --- |
| `src/noise_refresh/archive.py` | `compact_documents` takes every gate that reports a `gate_error` in any document, in the order the gates first appear, and fills a gate's rows before it appears with NaN; the `Compact` docstring says so. |
| `tests/test_changes_and_archive.py` | A new test: a first document without gates, and a second with one, still give the full gate set, and a gate-error change is seen. It fails on the frozen code. |
| `docs/implementations/2026-12-11-compact-gate-set-correction.md` | This document. |

Outside the repository, `~\noise-refresh-public\run_corrected.sh` scores all four
devices again with the corrected code, writing to `results/corrected/`.

## Implementation approach

`compact_documents(documents)` still reads the documents one at a time, so a generator of
thousands of replayed states fits in memory. Its contract is unchanged except for the gates:

- **Input:** `(stamp, properties)` pairs in time order.
- **Output:** a `Compact` with one row per document. `gate_keys` now lists every unitary gate
  (`measure` and `reset` excluded, as before) that reports a `gate_error` in any document, in
  the order of first appearance. `gate_error[file, gate]` and `gate_length[file, gate]` are NaN
  where the document does not report the value, including every row before the gate first
  appears.
- **Side effects:** none.

Each row is built at the width of the gate list as it stands when the document arrives; at the
end the rows are padded with NaN to the final width.

## Mathematical / Statistical details

None of the rules changes. What changes is the input to one of them. `family_changed(compact,
new, old, chain, "gate_error")` asks whether any gate whose qubits lie in the chain has a
different `gate_error` in the two files, a value that appears or disappears counting as a
change (unchanged, frozen). With the frozen arrays of a replayed device that set of gates was
empty, so the answer was always no.

## Design decisions

- **The union over all documents,** chosen before any corrected output existed. Two other
  rules were considered and rejected:
  - *The first document that lists any gate:* on `ibm_kingston` that document lists two `cz`
    gates only, so most gates would still be dropped.
  - *The gates of the last document:* it needs every document read twice, or held in memory.
- **A consequence of the union, accepted:** a gate type that a device starts to report part
  way through a period appears in the arrays from then on, and its appearance counts as a
  gate-error change, as the frozen docstring of `family_changed` already says.
- **Which hypotheses can move.** A search of `src` and `scripts` for readers of
  `gate_keys`, `gate_error` and `gate_length` on a compact finds `confirm.family_changed` (H4),
  `changes.family_views` (H1 uses only its T1/T2 and readout parts), and the exploratory
  `scripts/change_structure.py`. The circuits' models are built from the documents, not from
  the arrays. So only H4 can change; the rerun checks this.
- **Every device is scored again,** `ibm_fez` included, because the union could add columns to
  its arrays too. Section 8 asks for both outputs; the frozen ones stay in `results/stage2` and
  `results/stage3`, the corrected ones go to `results/corrected`.
- **The cross-device verdict of H4 cannot change.** H4 failed on held-out `ibm_fez`, and
  `confirm.across_devices` says a hypothesis that fails on any device does not hold.

### A separate limit, not corrected

On `ibm_kingston` every gate the study's circuits use on qubits 0 to 4 has a gate error only
from the document of 15 February 2026; on the second chain (60, 61, 62, 63, 56) from 31 January
2026. No scored evaluation time uses an earlier document at the lags of 1 to 168 hours, so H3,
H5, H7 and H8 are not touched. At the 720-hour lag, 4 of the 407 scored times on the first chain
and 4 of the 436 on the second do, which reaches H2 (secondary). The rules handle a document
that exists but is incomplete as they handle any other document; this is how the public dataset
begins, not a fault in the code, and it is reported as a limit.

Corrected on 2026-12-11, after the rerun: the first version of this paragraph said "46 of the
463". That count was made before the write-up with a check that did not use each circuit's own
qubits; it was recounted per circuit, over the times each circuit actually scored, from the
replayed documents and the stored evaluation times.

## Verification

Run on 2026-12-11, after the frozen run of stage 3 had ended at 08:56 UTC and before any
corrected output existed.

1. **The frozen arrays can be rebuilt from disk.** With the frozen code, compacting the stored
   documents of each device reproduces the arrays the frozen run used, identical in stamps,
   gate list and every value (NaN equal to NaN):

   | Device | Files | Gates in the frozen arrays |
   | --- | --- | --- |
   | `ibm_fez` (archive) | 3,637 | 1,484 |
   | `ibm_kingston` (replay) | 1,554 | 0 |
   | `ibm_marrakesh` (replay) | 3,027 | 0 |
   | `ibm_torino` (replay) | 1,575 | 0 |

   So the fault reaches all three replayed devices, and the corrected run differs from the
   frozen run only by the correction.
2. **The new test catches the fault.** `pytest tests/test_changes_and_archive.py` gave
   1 failed, 6 passed on the frozen code, and 7 passed on the corrected code.
3. **Identical where the frozen code was right.** A draft test outside the repository found
   the corrected function's arrays identical to the frozen function's when the first document
   lists every gate, and the applied code identical to the draft that was tested.
4. **Full suite and lint:** 137 passed; `ruff check` and `ruff format --check` clean.
5. **The rerun.** `run_corrected.sh` (a copy is in `results/corrected/`) scored all four
   devices again into `results/corrected/`. Compared leaf by leaf with the frozen outputs, every
   value of every device is identical except H4 and the run time. H4 went from "not evaluable"
   to failed on `ibm_kingston` (407 times) and `ibm_torino` (47), and to passed on
   `ibm_marrakesh` (461); on `ibm_fez` it is unchanged. `confirm.across_devices` gives the same
   verdict for every hypothesis on the frozen and on the corrected outputs. Details:
   `results/stage3/README.md`.

   Two operational faults, neither in the scored code: on the first attempt `ibm_kingston` and
   `ibm_marrakesh` crashed for lack of memory (marrakesh with "bad allocation" in Aer; kingston
   left no output), while the runner logged "exit 0" for both because it read the exit status
   after `$(date)`. The second version of the runner reads the status at once, writes output
   unbuffered and tries a device up to three times; both devices were scored by it, alone, at
   commit `00f51e7`, whose only change from `9046601` is a README. The simulation is exact, so a
   repeat cannot give different numbers.

## Related docs

- `PROTOCOL.md` section 8 (after the freeze), section 4 (H4, across devices)
- `results/stage2/README.md`, `results/stage3/`, `results/corrected/`
- `docs/implementations/2026-12-10-freeze-candidate-and-scoring-code.md`
