"""Score a hardware series: the registered outcome of the readout test and what is reported with it.

Without ``--unseal`` this reads each run's ``job.json`` only and prints what is stored: how
many runs count, why the others do not, which days they cover, and which documents exist. No
count and no stored device property is opened, so it can be run at any time during a series.

With ``--unseal`` it opens the counts and the stored documents and prints the outcome
(docs/hardware-preregistration.md, sections 4 to 6). The pre-registration allows that once,
after the series has ended.

    python scripts/hardware_outcome.py --runs C:\\some\\folder
    python scripts/hardware_outcome.py --runs C:\\some\\folder --unseal --out results/x/outcome.json
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from noise_refresh.series import (
    DOCUMENT_LAGS_HOURS,
    counted_runs,
    document_path,
    list_runs,
)

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--runs", type=Path, required=True, help="the folder the collector wrote its runs to")
parser.add_argument(
    "--documents",
    type=Path,
    action="append",
    default=[],
    help="a further folder of device-properties documents, pooled after the series' own; may be repeated",
)
parser.add_argument("--shots", type=int, default=8192, help="the shots a run of the series asked for")
parser.add_argument("--margin", type=float, default=0.25)
parser.add_argument("--minimum-days", type=int, default=14)
parser.add_argument("--unseal", action="store_true", help="open the counts and the stored documents")
parser.add_argument("--skip-ghz", action="store_true", help="leave out the GHZ distances")
parser.add_argument("--out", type=Path, help="where the full output is written, with --unseal")
args = parser.parse_args()

if not args.runs.is_dir():
    sys.exit(f"{args.runs} is not a folder")
runs = list_runs(args.runs)
kept, reasons = counted_runs(runs, args.shots)
print(f"{args.runs}: {len(runs)} run folders; {len(kept)} count by their job records at {args.shots} shots")
for reason, number in sorted(Counter(reasons.values()).items()):
    print(f"  left out, {number}: {reason}")
if kept:
    started = sorted(run.started for run in kept)
    days = {moment.date() for moment in started}
    spanned = (started[-1].date() - started[0].date()).days + 1
    print(
        f"executed from {started[0]:%Y-%m-%d %H:%M} to {started[-1]:%Y-%m-%d %H:%M} UTC: "
        f"{spanned} UTC days spanned, {len(days)} with a run"
    )
    present = {
        lag: sum(document_path(args.runs, run, lag).exists() for run in kept) for lag in DOCUMENT_LAGS_HOURS
    }
    print(
        "documents stored for those runs: "
        + ", ".join(f"{number} as of {lag:g} h before" for lag, number in present.items())
    )
    same = len({run.circuits for run in kept}) == 1
    print(f"every run that counts sent the same circuits: {'yes' if same else 'NO'}")

if not args.unseal:
    print("\ncounts and stored device properties were not opened. --unseal opens them; the")
    print("pre-registration allows that once the series has ended.")
    sys.exit(0)
if not kept:
    sys.exit("no run counts, so there is nothing to score")

from _common import provenance, write  # noqa: E402

from noise_refresh.series import ghz_distances, load_series, readout_report  # noqa: E402

series = load_series(args.runs, args.shots, args.documents)
report = readout_report(series, margin=args.margin, minimum_days=args.minimum_days)


def interval(share: dict | None) -> str:
    if share is None:
        return "no day has a share"
    return f"{share['estimate']:.3f} [{share['low']:.3f}, {share['high']:.3f}] over {share['days']} days"


print(
    f"\nopened: {report['runs']} runs on {report['days_with_a_run']} UTC days; "
    f"{report['documents']} documents, {report['unreadable_documents']} without properties"
)
for name, reason in sorted(series.left_out.items()):
    print(f"  {name} left out: {reason}")

primary = report["primary"]
print(f"\nPRIMARY OUTCOME, lag {primary['lag_hours']:g} hours, margin {args.margin:g}")
print(f"  share confirmed, median over days: {interval(primary['share'])}")
print(f"  verdict: {primary['verdict']}")
print(
    f"  entries scored {primary['entries']}, left out {primary['left_out_entries']}; "
    f"one calibration date with two values: {primary['two_values_for_one_date']}"
)

print("\nreported without a verdict")
for lag, row in report["lags"].items():
    print(f"  lag {lag:>3} hours: {interval(row['share'])}; entries {row['entries']}")
print(f"  pooled over all days:             {interval(report['pooled'])}")
print(f"  squared loss, median over days:   {interval(report['squared']['typical'])}")
print(f"  squared loss, pooled:             {interval(report['squared']['pooled'])}")
print(f"  offset kept, median over days:    {interval(report['absolute_offset_kept']['typical'])}")
print(f"  offset kept, pooled:              {interval(report['absolute_offset_kept']['pooled'])}")
for label in ("small_changes", "large_changes"):
    row = report[label]
    print(f"  within {label.replace('_', ' ')}, pooled: {interval(row['share'])}; entries {row['entries']}")

print("\noffset removed, per qubit: read 0 after preparing 1, read 1 after preparing 0")
for qubit, (first, second) in zip(series.qubits, report["offset"], strict=True):
    print(f"  qubit {qubit:>3}: {first:+.4f}  {second:+.4f}")


def number(value: float | None) -> str:
    return "none" if value is None else f"{value:.4f}"


conventions = report["conventions"]
print(f"\nmean absolute error of the newest reading, {conventions['entries']} entries")
print(f"  two assignment probabilities: {number(conventions['assignment_probabilities'])}")
print(f"  single readout_error:         {number(conventions['single_readout_error'])}")
print("by the reading's age at the run")
for label, row in report["by_age"].items():
    print(f"  {label:>12}: {number(row['mean_absolute_error'])} over {row['entries']} entries")

print("\ntotal variation, first five qubits, measured against what the readings predict (median over runs)")
for name, row in report["five_qubits"].items():
    print(
        f"  {name:5s}: newest {number(row['newest'])}, old {number(row['old'])}, "
        f"sampling floor {number(row['floor'])}; {row['runs']} runs"
    )

payload = {
    "provenance": provenance(None),
    "runs_folder": str(args.runs),
    "shots": args.shots,
    "qubits": list(series.qubits),
    "counted_runs": [run.name for run in series.runs],
    "readout": report,
}
if not args.skip_ghz:
    distances = ghz_distances(series)
    payload["ghz"] = distances
    median = distances["median"]
    print(
        f"\nGHZ on qubits {distances['qubits']}, total variation (median over {len(distances['runs'])} runs)"
    )
    print(f"  measured to the model of the newest calibration: {number(median['measured_to_newest'])}")
    print(
        f"  measured to the model {distances['lag_hours']:g} hours older:            "
        f"{number(median['measured_to_old'])}"
    )
    print(f"  between the two models:                          {number(median['newest_to_old'])}")
    print(
        f"  sampling floor at {args.shots} shots: {number(median['floor_newest'])} and "
        f"{number(median['floor_old'])}"
    )
    for reason, count in sorted(Counter(distances["left_out_runs"].values()).items()):
        print(f"  left out, {count}: {reason}")

if args.out:
    write(args.out, payload)
