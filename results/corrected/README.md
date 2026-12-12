# Corrected output of stages 2 and 3, 2026-12-11

Confirmatory, under `PROTOCOL.md` section 8. After stage 3, a fault was found in the frozen code:
`archive.compact_documents` took the list of gates from the first document only, so the compact
arrays of the three replayed devices held no gate and H4 counted nothing. The correction is
commit `9046601`; see `docs/implementations/2026-12-11-compact-gate-set-correction.md`. This
folder holds every device scored again with the corrected code, beside the frozen output in
`results/stage2` and `results/stage3`. The comparison and its reading are in
`results/stage3/README.md`.

| | |
| --- | --- |
| Periods and arguments | the same as stage 2 (`ibm_fez`) and stage 3 (the replayed devices) |
| Code, `ibm_fez` and `ibm_torino` | `9046601f6f55ab8cc8c42275cba777d2ef64b661` (`code_commit.txt`) |
| Code, `ibm_kingston` and `ibm_marrakesh` | `00f51e71c25a7ddbbb11a2616b03c9f78ff5f2b3` (`code_commit_1323.txt`); it differs from `9046601` only by `results/sensitivity-observed-start/README.md` |
| Arrays and replays | new: `ibm_fez_corrected.npz` beside the archive, `replay-B-corrected` folders for the replayed devices; the frozen ones were left as they were |
| Runners | `run_corrected_first.sh` (first attempt), `run_corrected.sh` (second version) |

## Result

Every value of every device is identical to the frozen output except H4 and the run time.

| | `ibm_fez` | `ibm_kingston` | `ibm_marrakesh` | `ibm_torino` |
| --- | --- | --- | --- | --- |
| H4, frozen | failed | not evaluable | not evaluable | not evaluable |
| H4, corrected | failed | failed | passed | failed |

The cross-device verdict of every hypothesis is the same for both outputs.

## How the run went

`chain.log` is the full record. On the first attempt `ibm_fez` and `ibm_torino` were scored;
`ibm_marrakesh` crashed with "bad allocation" (out of memory) inside an Aer simulation, and
`ibm_kingston` stopped after about two hours with no output, its cause unrecorded because the
output was buffered. The first runner logged "confirm exit 0" for both, because it read the exit
status after `$(date)`; the frozen runner of stage 3 has the same fault, so in every folder a
device counts as scored only because its result file exists. The second version reads the
status at once, writes output unbuffered and tries a device up to three times. It scored
`ibm_kingston` and `ibm_marrakesh` on the first try, alone on the machine. The simulation is
exact (no shots), so a repeat cannot give different numbers.
