# 2026-12-11: stage2-held-out-ibm-fez

## Problem / Motivation

Roadmap stage 2 is done "when a results folder holds the output at a pinned ref, and the README
states pass or fail per hypothesis". The held-out `ibm_fez` period was scored on 2026-12-10,
after the freeze, but its output lay in an untracked folder without a description, and the
README and the roadmap still said that the protocol was not frozen and that no held-out data
had been read. A status check on 2026-12-11 found both. This change writes the result up and
brings the two documents up to date. It changes no code and nothing in `PROTOCOL.md`.

## What changed

| File | One-sentence description |
| --- | --- |
| `results/stage2/` | The frozen script's output on held-out `ibm_fez` (`confirm_ibm_fez.json`, `.txt`), the commit of the code that produced it, and a README with provenance, verdicts and limits. |
| `README.md` | The status paragraph says what is frozen and what is confirmed; a new section gives pass or fail per hypothesis; the pilot's sections are marked exploratory; the commands of the confirmatory run and two layout rows are added. |
| `ROADMAP.md` | A state line for 2026-12-11, and one dated paragraph at the end of each stage saying where it stands. |
| `docs/status/2026-12-11-status.md` | The status snapshot the gaps were found with. |
| `docs/lessons-learned.md` | Three rows on running the confirmatory scripts. |

## Implementation approach

Documentation only. Every number in the new text was read from
`results/stage2/confirm_ibm_fez.json`, not from memory of the run. The roadmap's original text
and target dates are kept as written on 2026-11-13, and the new paragraphs are dated, so that
what was planned and what happened stay apart.

The run itself, for the record:

- The freeze commit `a79f17f` was made at 2026-12-10T10:50:19Z and pushed at 10:54:29Z.
- The archive was exported at `5b227ec7754bcb2fe1e5d57ed051f4305ff67e76` from a fetch of that
  commit alone: 3,637 files, of which 711 lie after the exploratory cut-off.
- `scripts/confirm.py` ran on a working tree with no tracked file changed, and took 46.3 minutes.

## Mathematical / Statistical details

N/A for this change: it computes nothing new. The statistics are defined in `PROTOCOL.md`
sections 2 and 4 and in
`docs/implementations/2026-12-10-freeze-candidate-and-scoring-code.md`.

## Design decisions

- **The roadmap is annotated, not rewritten.** Its targets were proposals of 2026-11-13; three
  of them have passed. Replacing them would hide that the plan slipped and then moved quickly.
- **The README leads with the confirmatory table and keeps the pilot's tables below it, marked
  exploratory.** The pilot's numbers are what the thresholds were set on, so they stay, and a
  reader must not take them for the result.
- **H4's failure is in the README's table**, in bold. It is secondary, and the protocol says a
  secondary hypothesis is reported in the same table whatever its outcome.
- **The descriptive tables of `results/stage2/README.md` are marked as not part of any rule.**
  They show, for instance, gate error overtaking readout between 32 and 64 `cz` gates where the
  exploratory sweep had it between 16 and 32. No hypothesis rests on that, and it is not offered
  as a finding.
- Not done: any change to the frozen analysis; any reading of another device's output, which
  does not exist yet.

## Verification

Print each verdict from the stored output and compare it with the tables:

```bash
python -c "import json; [print(v['hypothesis'], v['standing'], v['outcome'], v['statistic'], v['counted']) for v in json.load(open('results/stage2/confirm_ibm_fez.json'))['verdicts']]"
```

Run on 2026-12-11 and compared line by line with the tables in `README.md` and
`results/stage2/README.md`: H1 passed (1.000 and 0.991; 23 and 113 rounds), H2 passed (0.838,
0.657, 0.866, 0.887), H3 passed (0.925, 0.960), H4 failed (0.286 against 0.572), H5 passed
(-0.029, 0.015, 0.002, 0.180), H7 passed (0.844, 0.935, 0.944), H8 passed (0 exceeded of 7,084;
0.886 of 1,012 pairs), H9 passed (0.592 of 13,754). These are confirmatory.

Not verified: the tests were not run again for this change, which touches no code, and
continuous integration has not run on the freeze commit or on anything after it.

## Related docs

- `PROTOCOL.md` sections 3 to 5; `ROADMAP.md` stage 2
- `results/stage2/README.md`
- `docs/implementations/2026-12-10-freeze-candidate-and-scoring-code.md`
- `docs/status/2026-12-11-status.md`
