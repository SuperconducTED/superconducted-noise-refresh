"""Store the device properties that the readings of each hardware run are taken from.

The readout test compares each run with the newest readout reading and with one calibrated at
least a lag earlier (docs/hardware-preregistration.md, section 3). The collector saves the
device properties at submission only, so the earlier readings have to be asked for: the
service returns the properties a device had at a past date.

For every run folder whose job completed and whose result says when the circuits executed,
this asks for the properties as of that moment and as of 6, 24, 168 and 720 hours before it,
and stores each under ``<runs>/documents/<run folder>/lag-NNNh.json``. A document that is
already stored is not asked for again, so the script is meant to be started after every run
of a series: how far back the service answers is not known beyond a few weeks.

Nothing is charged: no job is submitted. No value of a document is read or printed; the
documents stay unopened until the series has ended, like the counts.

    python scripts/hardware_documents.py --runs C:\\some\\folder --account NAME
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

from noise_refresh.series import DOCUMENT_LAGS_HOURS, fetch_documents, list_runs

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--runs", type=Path, required=True, help="the folder the collector writes its runs to")
parser.add_argument("--account", help="the name of the saved account to ask (scripts/save_account.py)")
parser.add_argument("--backend", default="ibm_fez")
parser.add_argument(
    "--lags",
    type=float,
    nargs="+",
    default=list(DOCUMENT_LAGS_HOURS),
    help="hours before each run's execution at which a document is asked for",
)
args = parser.parse_args()


def log(message: str) -> None:
    line = f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S} UTC  {message}"
    print(line, flush=True)
    with (args.runs / "documents.log").open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


if not args.runs.is_dir():
    sys.exit(f"{args.runs} is not a folder; nothing was contacted")
runs = list_runs(args.runs)
timed = [run for run in runs if run.status == "DONE" and run.started is not None]
log(f"{len(runs)} run folders, {len(timed)} of them completed with an execution time")
if not timed:
    sys.exit(0)

from qiskit_ibm_runtime import QiskitRuntimeService  # noqa: E402
from qiskit_ibm_runtime.accounts.exceptions import AccountNotFoundError  # noqa: E402

try:
    service = QiskitRuntimeService(name=args.account) if args.account else QiskitRuntimeService()
except AccountNotFoundError:
    wanted = f"account named '{args.account}'" if args.account else "default account"
    sys.exit(
        f"no {wanted} is saved on this computer. Save one with "
        "scripts/save_account.py --name NAME and give --account NAME. Nothing was contacted."
    )
backend = service.backend(args.backend)


def properties_at(moment: datetime) -> dict | None:
    """The device properties as of ``moment``, in the service's own layout, or None."""
    properties = backend.properties(datetime=moment)
    return None if properties is None else properties.to_dict()


tally = fetch_documents(timed, properties_at, args.runs, lags_hours=args.lags, backend=backend.name)
log(
    f"documents: {tally['stored']} stored, {tally['present']} already present, "
    f"{tally['not answered']} not answered by the service, {tally['failed']} failed"
)
if tally["failed"]:
    log("a request that failed is asked again by the next start of this script")
