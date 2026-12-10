"""What a series of jobs has been charged, kept in a file so that it survives the script.

``scripts/hardware_collect.py`` may be started many times over the weeks of one series: once per
run from a scheduler, or again after a crash. Each start has to know what the earlier ones
spent, when the last job went out, and whether a job was left without its end being seen. This
module keeps that in ``ledger.jsonl`` in the output folder, one JSON object per line.

A line is written when a job is submitted, with the charge it is expected to cost, and another
when the job has ended, with the charge to count for it. The later line of a run replaces the
earlier one. A job whose script died is therefore still counted, at its expected charge, and is
reported as open. Lines are only ever appended.

Nothing here talks to a device, and the file holds no count and no calibration value.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

NAME = "ledger.jsonl"
EVENTS: tuple[str, str] = ("submitted", "closed")


def entry(
    run: str,
    event: str,
    at: datetime,
    shots: int,
    counted_seconds: float,
    *,
    kind: str = "run",
    charge_seconds: float | None = None,
    charge_final: bool = False,
    status: str | None = None,
) -> dict[str, Any]:
    """One line of the ledger.

    ``run`` names the run's folder. ``at`` is the moment of the event and must carry a time
    zone. ``counted_seconds`` is what the budget counts for the run from this line on: the
    expected charge at submission; at the end, the reported charge, or the larger of it and the
    expected one while the service still calls it pending. Raises ``ValueError`` on an unknown
    event, a time without a zone or a negative charge.
    """
    if event not in EVENTS:
        raise ValueError(f"event must be one of {EVENTS}, not {event!r}")
    if at.tzinfo is None or at.utcoffset() is None:
        raise ValueError("the moment of a ledger line must say which time zone it is in")
    if counted_seconds < 0.0:
        raise ValueError("a counted charge cannot be negative")
    return {
        "run": run,
        "event": event,
        "at": at.isoformat(),
        "kind": kind,
        "shots": int(shots),
        "counted_seconds": float(counted_seconds),
        "charge_seconds": None if charge_seconds is None else float(charge_seconds),
        "charge_final": bool(charge_final),
        "status": status,
    }


def append(folder: Path, line: Mapping[str, Any]) -> None:
    """Add ``line`` to the ledger in ``folder``, creating the file if it is not there."""
    with (folder / NAME).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(dict(line)) + "\n")


def read(folder: Path) -> list[dict[str, Any]]:
    """Every line of the ledger in ``folder``, in order; an empty list if there is no ledger.

    Raises ``ValueError`` naming the line if one cannot be read. A ledger that cannot be read
    must stop a collection: guessing what was spent is how a budget is passed.
    """
    path = folder / NAME
    if not path.exists():
        return []
    lines = []
    for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not text.strip():
            continue
        try:
            line = json.loads(text)
            float(line["counted_seconds"])
            datetime.fromisoformat(line["at"])
            if line["event"] not in EVENTS or not isinstance(line["run"], str):
                raise ValueError("unknown event or run")
            int(line["shots"])
        except (ValueError, KeyError, TypeError) as error:
            raise ValueError(f"{path} line {number} cannot be read ({error})") from error
        lines.append(line)
    return lines


@dataclass(frozen=True)
class Standing:
    """Where a series stands, from its ledger.

    ``counted`` is the seconds counted against the budget over all runs. ``open`` names the
    runs that were submitted and never closed, oldest first: a job of theirs may still be
    queued. ``last_submitted`` is the moment of the latest submission. ``known`` maps a number
    of shots to the final charge of the latest closed run of that size.
    """

    counted: float
    runs: int
    open: tuple[str, ...]
    last_submitted: datetime | None
    known: dict[int, float]


def standing(lines: Iterable[Mapping[str, Any]]) -> Standing:
    """Sum up a ledger. The last line of each run is the one that counts."""
    latest: dict[str, Mapping[str, Any]] = {}
    submitted: list[datetime] = []
    known: dict[int, float] = {}
    for line in lines:
        latest[line["run"]] = line
        if line["event"] == "submitted":
            submitted.append(datetime.fromisoformat(line["at"]))
        elif line.get("charge_final") and line.get("charge_seconds") is not None:
            known[int(line["shots"])] = float(line["charge_seconds"])
    return Standing(
        counted=float(sum(float(line["counted_seconds"]) for line in latest.values())),
        runs=len(latest),
        open=tuple(run for run, line in latest.items() if line["event"] == "submitted"),
        last_submitted=max(submitted) if submitted else None,
        known=known,
    )
