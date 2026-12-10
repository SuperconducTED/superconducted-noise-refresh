r"""Replay one device of the public calibration dataset into the files scripts/confirm.py reads.

python scripts/replay_device.py --parquet FILE --backend ibm_marrakesh --until 2026-12-01T00:00:00+00:00 \
    --root DIR
python scripts/replay_device.py --parquet FILE --list

--list prints every device the file holds and whether it reports a cz gate error, which is the
protocol's rule for the devices of stage 3, and does nothing else. It reads the names of every
device's rows, so it is for after the freeze.

The dataset is a table of events (noise_refresh.public). This script turns one device's events
into three things under --root, which must lie outside the repository:

  snapshots/...            a document at every evaluation time and at each lag before it
  <backend>.npz            those documents reduced to arrays (--compact of scripts/confirm.py)
  <backend>_hourly.npz     the device's state at every full UTC hour (--hourly), for H1 and H9
  <backend>_replay.json    the period and the counts, and the --after to give scripts/confirm.py

The rules are those of PROTOCOL.md: events the table flags as failed calibrations are left out;
the period starts 31 days after the device's first event, so that a calibration 720 hours old
exists, and ends at its last event at or before --until; evaluation times are 00:00 and 12:00
UTC. --after moves the start later and is for rehearsals on a device's exploratory period.

Only rows of --backend calibrated at or before --until are read from the file.
"""

import argparse
import json
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from noise_refresh import confirm
from noise_refresh.archive import compact_documents
from noise_refresh.public import (
    IBM_FEZ_OMITTED,
    document_moments,
    grid_moments,
    list_backends,
    read_events,
    replay,
    write_archive,
)

REPOSITORY = Path(__file__).resolve().parents[1]
WARM_UP = timedelta(days=31)

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--parquet", type=Path, required=True)
parser.add_argument("--list", action="store_true", help="print the file's devices and stop")
parser.add_argument("--backend", default=None)
parser.add_argument("--until", default=None, help="latest calibration time to read, with an offset")
parser.add_argument("--after", default=None, help="start of the period, with an offset; default: see above")
parser.add_argument("--root", type=Path, default=None, help="folder outside the repository")
args = parser.parse_args()
started = time.perf_counter()

if args.list:
    for name, has_cz in list_backends(args.parquet).items():
        print(f"{name:24s} {'cz' if has_cz else 'no cz gate error'}")
    sys.exit(0)
if args.backend is None or args.until is None or args.root is None:
    sys.exit("a replay needs --backend, --until and --root")

root = args.root.resolve()
if root == REPOSITORY or REPOSITORY in root.parents:
    sys.exit("--root must lie outside the repository: replayed calibration data is not committed")
until = datetime.fromisoformat(args.until)
omitted = IBM_FEZ_OMITTED if args.backend == "ibm_fez" else ()
events = read_events(args.parquet, args.backend, until, omitted=omitted, failure_ceilings=False)
first_event, last_event = events.span
start = first_event + WARM_UP
if args.after is not None:
    start = max(start, datetime.fromisoformat(args.after))
end = min(until, last_event)
if start >= end:
    sys.exit(f"the period is empty: it would start at {start.isoformat()} and end at {end.isoformat()}")

grid = grid_moments(start, end, confirm.GRID_HOURS)
moments = document_moments(grid, confirm.LAGS_HOURS, first_event)
print(
    f"{args.backend}: {len(events)} events from {first_event.isoformat()} to {last_event.isoformat()}; "
    f"{events.failure_ceilings} flagged as failed calibrations and left out; "
    f"{events.rescaled} T1/T2 rows rescaled; {events.dropped} rows of omitted keys dropped\n"
    f"period after {start.isoformat()} until {end.isoformat()}: {len(grid)} evaluation times, "
    f"{len(moments)} documents"
)
write_archive(events, moments, root)
compact_documents((stamp, document["properties"]) for stamp, document in replay(events, moments)).save(
    root / f"{args.backend}.npz"
)

# Every full UTC hour from 168 hours before the period, which H9 looks back over, to its end.
hour = (start - timedelta(hours=confirm.ATTRIBUTION_LAG_HOURS)).astimezone(UTC)
hour = max(hour, first_event).replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
hours = []
while hour <= end:
    hours.append(hour)
    hour += timedelta(hours=1)
compact_documents((stamp, document["properties"]) for stamp, document in replay(events, hours)).save(
    root / f"{args.backend}_hourly.npz"
)

elapsed = (time.perf_counter() - started) / 60.0
manifest = {
    "backend": args.backend,
    "parquet": args.parquet.name,
    "events": len(events),
    "first_event": first_event.isoformat(),
    "last_event": last_event.isoformat(),
    "failure_ceilings_left_out": events.failure_ceilings,
    "rescaled": events.rescaled,
    "dropped": events.dropped,
    "after": start.isoformat(),
    "until": end.isoformat(),
    "evaluation_times": len(grid),
    "documents": len(moments),
    "hourly_states": len(hours),
    "run_minutes": elapsed,
}
(root / f"{args.backend}_replay.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
print(
    f"{len(hours)} hourly states; run time {elapsed:.1f} minutes\n"
    f"next: python scripts/confirm.py --archive {root} --compact {root / (args.backend + '.npz')} "
    f"--hourly {root / (args.backend + '_hourly.npz')} --backend {args.backend} "
    f"--after {start.isoformat()} --until {end.isoformat()} --out results/x/confirm_{args.backend}.json"
)
