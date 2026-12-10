# 2026-12-09: collector-single-run-and-ledger

## Problem / Motivation

The draft pre-registration (`docs/hardware-preregistration.md` section 2) schedules runs at fixed
UTC times every day for 21 days. `scripts/hardware_collect.py` could not keep that schedule. It
was one loop that waited `--every` minutes between jobs, so its times were relative to its
start and a computer had to stay awake for three weeks. If it was started again, it forgot what
earlier starts had been charged and sent its small first job once more. With a budget of 600
seconds of processor time and a 60-second reserve, a budget that resets at every start is the
one fault the script must not have.

No job was run and no account was touched. Everything below ran on the client's simulated
device.

## What changed

| File | One-sentence description |
| --- | --- |
| `src/noise_refresh/ledger.py` | New: an append-only record, `ledger.jsonl` in the output folder, of every job submitted and what is counted for it. |
| `tests/test_ledger.py` | Eight tests of the record. |
| `scripts/hardware_collect.py` | Gains `--once`, `--wait-hours` and `--acknowledge-open`; counts the budget over the ledger; refuses a submission too soon after the last one or while an earlier run was never closed; marks each run as `probe` or `run`. |
| `scripts/save_account.py` | New: saves an API key from the clipboard under a name, showing only its length, and clears the clipboard. |
| `docs/hardware-preregistration.md` | Section 2 says how a series is started; section 9, item 2, records what the author stated about the account. |
| `README.md`, `ROADMAP.md`, `docs/lessons-learned.md` | Name the module and what was learned. |

## Implementation approach

**A ledger written before the charge is known.** A line is appended when a job is submitted,
counting it at the charge it is expected to cost, and another when the job has ended, with the
charge to count. The later line of a run replaces the earlier one. A script that dies between
the two leaves a run that is still counted and is reported as open.

Contracts of `noise_refresh.ledger`:

- `entry(run, event, at, shots, counted_seconds, *, kind, charge_seconds, charge_final, status)`:
  one line as a dictionary. Raises `ValueError` on an event other than `submitted` or `closed`,
  a moment without a time zone, or a negative count. No side effects.
- `append(folder, line)`: adds the line to `folder/ledger.jsonl`. Side effect: the file.
- `read(folder)`: every line in order, or an empty list without a file. Raises `ValueError`
  naming the line if one cannot be read. A collection must not start on a ledger it cannot read.
- `standing(lines)`: `Standing(counted, runs, open, last_submitted, known)`. `counted` sums the
  last line of each run; `open` names runs whose last line is a submission; `known` maps shots
  to the final charge of the latest closed run of that size.

**The collector.** The loop is kept and gains a second way of running:

- `--once` submits one run of `--shots` shots, waits for it and exits. It never sends the small
  first job. A scheduler that starts the same command at 06:00 and 18:00 UTC gives the
  registered schedule, and the computer needs to be awake only while a run is in flight.
- `--stop` is, with `--once`, the end of the series: no start after it submits anything.
  `--wait-hours` bounds one job: a job unfinished that long after submission is cancelled, with
  the cancellation confirmed as before.
- `--budget` is counted over the whole ledger, so it holds across starts.
- Refusals before anything is submitted: the ledger cannot be read; an earlier run is open; the
  last submission was less than `--every` minutes ago; the ledger has used the budget.
- `--acknowledge-open` is for the one case no rule covers: the script died with a job queued and
  the author cancelled it by hand. The open run is closed in the ledger with status
  `ACKNOWLEDGED`, stays counted at its expected charge, and later starts proceed.
- A loop started on a ledger that already holds runs goes straight to `--shots`.
- `job.json` gains `kind`: `probe` for the small first job, `run` otherwise, so that the analysis
  can leave probes out, and `executed`: the start and stop of the result's execution spans in
  UTC, or null where the result carries none.
- `--account NAME` loads the saved account of that name instead of the client's default, and
  `job.json` records the name. Two accounts with the same allowance exist, one of them shared
  with another experiment, and the client's default is whichever was saved as such. A missing
  account now ends with one line that says what to do, before anything is contacted.

**Saving the key.** `scripts/save_account.py --name NAME` waits for Enter, reads the Windows
clipboard, refuses text that starts with `ApiKey-` (the key's identifier), is short or contains
spaces, saves it with the client's `save_account` under the name and not as the default, and
clears the clipboard. It prints the length of what it read and never the text. The client keeps
saved accounts in plain text in `~/.qiskit/qiskit-ibm.json`.

## Mathematical / Statistical details

With `B` the `--budget`, `L` the seconds the ledger counts for earlier runs, `R` the usage the
service reports as remaining and `r` the `--reserve`, a start may spend at most

    min(B - L, R - r)

and submits a job only if what it has counted so far plus the job's expected charge does not
pass that. The two terms guard different things: the first keeps the series inside its own
budget, the second keeps the account's reserve whatever else was run from it.

Seconds counted for a run: its expected charge `e` from submission until its end is seen; then
its reported charge `c` if the service calls it final; otherwise `max(c, e)`, or `e` if no
charge was reported. The expected charge is the final charge of the latest closed run of the
same size, or, before any, `3 * 2 * shots * 252 microseconds + 10 s` as before.

## Design decisions

- **A scheduler starts single runs; the script does not sleep until a time of day.** A script
  that waits 12 hours fails when the computer sleeps or restarts, and nobody sees it fail. A
  start that happens or does not happen is visible in the log of that day.
- **The ledger counts a job from submission.** Counting it only when the charge is known loses
  exactly the jobs whose script died, which are the ones most likely to be forgotten.
- **An open run stops the next start.** The rule "one job at a time" cannot be kept by a script
  that does not know whether its last job ended. Stopping costs one run of a series whose runs
  are not replaced (`docs/hardware-preregistration.md` section 7); a second job queued behind a
  forgotten one costs budget.
- **`--every` is reused for the shortest time between submissions across starts.** One meaning,
  minutes between submissions, in both ways of running. A scheduler that fires twice submits
  once.
- **A separate file, not the run folders.** The run folders hold counts and properties, which
  stay unopened; the ledger holds neither and can be read at any time.
- Not done: the scheduler entries themselves, which belong to the author's computer and to the
  registered schedule; a limit on the number of runs in a series beyond the stop time and the
  budget.
- Open, and the author's: shots and budget of the series, once a first job has shown what one
  job is charged (items 1 and 3 of the draft's section 9).

## Verification

```bash
pytest -q
ruff check . && ruff format --check .
python scripts/hardware_collect.py --out /some/folder/outside --dry-run --once
```

Last run on 2026-12-09, Windows 11, Python 3.12: `97 passed`; `All checks passed!`; every file
formatted.

Dry runs on the simulated device, each in a folder outside the repository:

| Start | What it printed |
| --- | --- |
| `--once` on an empty folder | one run of 16,384 shots, two ledger lines, exit |
| `--once` again 20 seconds later | "the last submission in the ledger was 0.3 minutes ago, less than --every 30; nothing is submitted" |
| `--once --every 0` | a second run, no small first job |
| `--once --runs 2` | "--once submits one run; give it without --runs" |
| `--once --stop` in the past | "inside the margin before the stop time; nothing more is submitted" |
| `--once` on a ledger with a run never closed | "the end of run-b was never seen ... Nothing is submitted." |
| the same with `--acknowledge-open --budget 25`, 19.0 s counted | "the next job is expected to charge 9.5 s, which would pass the budget; stopping" |
| `--once --budget 19` on that ledger | "the ledger has used the budget (19.0 s counted); nothing is submitted" |
| `--once --budget 40` on that ledger | one run submitted, without the flag |
| the loop, `--runs 2`, on an empty folder | a 1,024-shot job, then a 16,384-shot one |
| any start on a ledger with a line cut short | `ValueError: ... line 2 cannot be read` |

One of nine loop dry runs ended about 18 seconds after its first submission without a line in
the log and without counts. Its output was filtered at the time, so the cause was not seen. Six
repeats completed, three of them under the same filter, so the cause is not known. The next
start on that folder refused to submit and named the run, which is what the ledger is for.

On a computer with no saved account, `--check` printed "no default account is saved on this
computer ..." and with `--account noise-refresh` "no account named 'noise-refresh' is saved on
this computer ...", each without a traceback.

**The first job on the service.** Later the same day the author saved the account with
`scripts/save_account.py`, ran `--check` (0 of 600 seconds used, a rolling 28 days, `ibm_fez`
operational) and then the loop with `--runs 1 --budget 15`, which sends the small first job:

    run 1: submitted, 1024 shots
    run 1: DONE, charge 3.0 s, every qubit read its prepared value: yes

The ledger holds the two lines of that run, the second with the final charge. A `--check`
afterwards reported 597 seconds remaining. The job's record shows 0.529 seconds of circuit
execution. Its `running` timestamp is 09:38:22 UTC, while the execution span in the result's
metadata runs from 09:40:25.75 to 09:40:27.36, so the timestamp is not the moment the device
ran the circuits. The collector now stores the spans with each run (`executed` in `job.json`),
with the UTC zone attached, since the client returns them without one and `hardware.to_utc`
refuses a time without a zone. That function was run on the trial job's result fetched again
from the service, and `to_utc` accepted what it stores. Counts and saved properties were not
opened at any point.

Not verified against the service: `--once`, the cancellation at the stop time and at
`--wait-hours`, and the charge of a job of the series' own size. `scripts/save_account.py` was not
run by its writer beyond `--help`: running it reads and clears the clipboard of whoever is at
the computer, and only the author holds a key.

## Addition of 2026-12-10: a GHZ circuit as a third circuit

The author decided the series' design: 8,192 shots, and a 5-qubit GHZ circuit in every run,
reported without a verdict. It is the only hardware evidence beyond readout the series
collects, and it sets a model's distance from the device beside the distance between two
models of different ages.

| File | One-sentence description |
| --- | --- |
| `src/noise_refresh/hardware.py` | Gains `ghz_circuit` and `fingerprint`. |
| `tests/test_hardware.py` | Four more tests. |
| `scripts/hardware_collect.py` | Gains `--ghz N`; stores the counts of every circuit by name and, in `job.json`, each circuit's operations and fingerprint. |
| `docs/hardware-preregistration.md` | Sections 2, 6, 8, 9 and 10 state the design decided and what is reported from the GHZ circuit. |

Contracts:

- `ghz_circuit(qubits, device_qubits, cz_pairs=None)`: a measured GHZ circuit at device width on
  a chain of physical qubits, in `rz`, `sx` and `cz`. Qubit `qubits[i]` goes to classical bit
  `i`. With `cz_pairs`, each `cz` is written in an order the device lists. Raises `ValueError`
  on fewer than two qubits, a repeated or out-of-range qubit, or a neighbouring pair the device
  does not list. No side effects.
- `fingerprint(circuit)`: the SHA-256 of the circuit's instruction list (name, qubits, classical
  bits, parameters rounded to twelve decimals) and its widths. The circuit's name does not enter.

The mathematics. A Hadamard is `rz(pi/2) sx rz(pi/2)` up to a global phase, and a
controlled-NOT is a `cz` between two Hadamards on its target. The circuit is a Hadamard on the
first qubit and a controlled-NOT from each qubit to the next: 9 Hadamards and 4 `cz`, that is
18 `rz`, 9 `sx` and 4 `cz`. A `cz` is symmetric in its two qubits, so writing it in the order
the device lists changes nothing.

Design decisions:

- **Written out, not compiled.** The readout circuits are written in device gates so that no
  transpiler pass stands between the registration and the device; the same holds here. A test
  asserts that the written circuit equals, instruction for instruction, what `circuits.place`
  compiles `circuits.ghz(5)` to, which is the study's "GHZ, 5 qubits" case.
- **A fingerprint with every run.** A series of 42 jobs sent by 42 starts of a script should be
  able to show that each sent the same circuits. The fingerprint does, without storing a
  156-qubit circuit 42 times.
- **Counts are stored by circuit name.** `counts.json` now holds `zeros`, `ones` and, with
  `--ghz`, `ghz`. The validity check still reads the first two only; no yes or no is printed
  about the GHZ circuit, because any such figure would say something about the device.
- Not done: the analysis of the GHZ counts. It needs a model, whose form is open (`PROTOCOL.md`
  section 7, decisions 1 to 3), and calibrations of the gates and of T1 and T2 by age.

Verification, 2026-12-10: `101 passed`; lint clean. A dry run with `--once --shots 8192 --ghz 5`
on the simulated device stored three circuits of 8,192 shots each, the GHZ counts five bits
wide with `00000` and `11111` the two most frequent outcomes, and three different fingerprints.
`--ghz 1` and a GHZ on two qubits the device does not couple (`--qubits 0 5 --ghz 2`) were both
refused before anything was submitted.

On the service, the same day and with the author's go-ahead, one run of the series' own size
went into the trial folder (`--runs 1 --shots 8192 --ghz 5 --budget 35`):

    the ledger holds 1 runs counted at 3.0 s; 32 s of the budget are left
    run 1: submitted, 8192 shots
    run 1: DONE, charge 9.0 s, every qubit read its prepared value: yes

The loop went straight to `--shots` because the ledger already held a run, counted the earlier
3 seconds against the budget, and closed the run with a final charge 16 seconds after
submitting it. `job.json` holds the execution span (08:08:17.93 to 08:08:25.41 UTC, with its
zone) and the three fingerprints, which equal those of the dry run on the simulated device.
The device accepted the GHZ circuit as written. Counts and saved properties were not opened.

## Related docs

- `docs/hardware-preregistration.md`, sections 2, 7 and 9
- `docs/implementations/2026-11-14-hardware-collection-script.md`
- `docs/implementations/2026-12-09-hardware-readings-by-calibration-date.md`
- `ROADMAP.md` stage 6
