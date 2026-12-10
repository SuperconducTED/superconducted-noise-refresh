r"""Score every hypothesis of PROTOCOL.md section 4 on one device and one period.

python scripts/confirm.py --archive DIR --compact DIR/ibm_fez.npz --after 2026-11-13T11:07:46+00:00 \
    --out results/x/confirm.json

The rules are in noise_refresh.confirm and are not chosen here: the evaluation times (00:00
and 12:00 UTC of every day of the period), the circuits and the chains they are placed on, the
lags, which evaluation times are left out, the statistic of each hypothesis, and the three
outcomes passed, failed and not evaluable. This script runs the simulations those rules need
and prints the verdicts.

--archive and --compact describe the files that are simulated. --hourly names a second compact
file with the device's state at every hour, for the two hypotheses that count rounds and
readings (H1 and H9); without it the first compact file is used, which is right when the
archive itself is hourly.

--until ends the period; without it the period runs to the last file. A period that lies
inside the exploratory data is a rehearsal of the rules and its output is not a result.
"""

import argparse
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from _common import provenance, write

from noise_refresh import confirm
from noise_refresh.archive import Compact, list_snapshots, load_snapshot
from noise_refresh.circuits import coupling_edges, find_chain
from noise_refresh.experiment import run_staleness, run_sweep

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--archive", type=Path, required=True)
parser.add_argument("--compact", type=Path, required=True)
parser.add_argument(
    "--hourly", type=Path, default=None, help="hourly states for H1 and H9; default --compact"
)
parser.add_argument("--backend", default="ibm_fez")
parser.add_argument("--after", required=True, help="start of the period, with an offset; not included")
parser.add_argument("--until", default=None, help="end of the period, with an offset; included")
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
started = time.perf_counter()

after = datetime.fromisoformat(args.after)
until = None if args.until is None else datetime.fromisoformat(args.until)
compact = Compact.load(args.compact)
hourly = compact if args.hourly is None else Compact.load(args.hourly)
paths = list_snapshots(args.archive, args.backend)
edges = coupling_edges(load_snapshot(paths[-1]))
pilot = confirm.pilot_cases(edges)
groups = confirm.sweep_cases(edges)
sweep = [case for group in groups.values() for case in group]
chain = tuple(find_chain(edges, 10, 0))

grid = confirm.grid_indices(compact, after, until)
pilot_qubits = sorted({q for case in pilot for q in case.chain})
pilot_times, pilot_left_out = confirm.eligible(compact, grid, confirm.LAGS_HOURS, pilot_qubits)
sweep_times, sweep_left_out = confirm.eligible(compact, grid, [confirm.ATTRIBUTION_LAG_HOURS], chain)
print(
    f"{args.backend}: period after {after.isoformat()}"
    + ("" if until is None else f" until {until.isoformat()}")
    + f"; {len(grid)} evaluation times on the grid\n"
    f"H2 to H5: {len(pilot_times)} counted, {len(pilot_left_out)} left out; "
    f"H7 and H8: {len(sweep_times)} counted, {len(sweep_left_out)} left out"
)

staleness = (
    run_staleness(paths, compact, pilot, pilot_times, confirm.LAGS_HOURS, confirm.ATTRIBUTION_LAG_HOURS)
    if pilot_times
    else []
)
staleness_minutes = (time.perf_counter() - started) / 60.0
swept = (
    run_sweep(paths, compact, sweep, sweep_times, confirm.ATTRIBUTION_LAG_HOURS)
    if sweep_times
    else {"records": [], "skipped": []}
)
sweep_minutes = (time.perf_counter() - started) / 60.0 - staleness_minutes

first, last = confirm.window(hourly, after, until)
nothing = confirm.Verdict("", confirm.NOT_EVALUABLE, note="no evaluation time counted")


def scored(name: str, rule, records) -> confirm.Verdict:
    """A hypothesis on simulated records, or not evaluable when there are none."""
    if not records:
        return confirm.Verdict(name, confirm.NOT_EVALUABLE, note=nothing.note)
    return rule(records)


verdicts = [
    confirm.h1_batches(hourly, first, last),
    scored("H2", confirm.h2_front_loaded, staleness),
    scored("H3", lambda r: confirm.h3_readout_on_shallow(r, compact), staleness),
    scored("H4", lambda r: confirm.h4_gate_error_overtakes(r, compact), staleness),
    scored("H5", lambda r: confirm.h5_t1t2_redundant(r, compact), staleness),
    scored("H7", lambda r: confirm.h7_t1t2_on_delays(r, compact), swept["records"]),
    scored("H8", confirm.h8_bound, swept["records"]),
    confirm.h9_changes_within_noise(hourly, chain, first, last),
]

print(f"\n{'':4s} {'standing':10s} {'outcome':14s} what the rule was applied to")
for verdict in verdicts:
    numbers = "; ".join(f"{name} {value:.3f}" for name, value in verdict.statistic.items())
    counts = ", ".join(f"{name}: {count}" for name, count in verdict.counted.items())
    print(
        f"{verdict.hypothesis:4s} {verdict.standing:10s} {verdict.outcome:14s} {numbers or verdict.note}\n"
        f"{'':30s} counted {counts}"
    )


def med(values) -> float:
    return float(np.median(values)) if len(values) else float("nan")


if staleness:
    print("\nmedian total variation over the counted evaluation times (not part of any rule)")
    lags = "  ".join(f"{lag:g} h".rjust(7) for lag in confirm.LAGS_HOURS)
    print(f"{'circuit':32s} {'noise':>7s} {'floor':>7s}  | stale by {lags}  | at 168 h, one family refreshed")
    for record in staleness:
        stale = "  ".join(f"{med(record['stale'][str(lag)]):7.4f}" for lag in confirm.LAGS_HOURS)
        part = "  ".join(f"{family} {med(values):.4f}" for family, values in record["refreshed"].items())
        print(
            f"{record['case']:32s} {med(record['noise_effect']):7.4f} {med(record['sampling_floor']):7.4f}"
            f"  |          {stale}  | {part}"
        )

elapsed = (time.perf_counter() - started) / 60.0
print(f"\nrun time {elapsed:.1f} minutes (staleness {staleness_minutes:.1f}, sweep {sweep_minutes:.1f})")
write(
    args.out,
    {
        "provenance": provenance(args.archive),
        "backend": args.backend,
        "after": after.isoformat(),
        "until": None if until is None else until.isoformat(),
        "first_file": hourly.stamps[first],
        "last_file": hourly.stamps[last],
        "grid_hours": list(confirm.GRID_HOURS),
        "grid_files": [compact.stamps[i] for i in grid],
        "chain": list(chain),
        "left_out": {"pilot": pilot_left_out, "sweep": sweep_left_out},
        "verdicts": [verdict.as_dict() for verdict in verdicts],
        "staleness": staleness,
        "sweep": swept,
        "run_minutes": elapsed,
    },
)
