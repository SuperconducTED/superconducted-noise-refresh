"""The hardware series read back from disk: which runs count, which readings belong to them,
and everything that is reported from them.

``scripts/hardware_collect.py`` stores one folder per run: ``job.json`` (status, times, shots,
fingerprints of the circuits sent), ``counts.json`` and ``properties.json`` (the device
properties as served at submission). This module reads those folders back. The arithmetic of
the readout test is in ``noise_refresh.hardware``; this module decides what is handed to it.

Sealed data. The pre-registration keeps counts and stored device properties unopened until the
series has ended. :func:`list_runs` and :func:`counted_runs` read ``job.json`` only.
:func:`fetch_documents` writes device properties to disk without reading a value from them.
:func:`load_series` is the one function that opens counts and properties, and
:func:`ghz_distances` reads the documents it builds its models from; nothing calls either
unless asked.

Stored documents. The old reading of a run is calibrated at least a lag before the run, so it
must come from a document older than the series itself. :func:`fetch_documents` asks the
service for the device properties as of each run's execution and as of each lag before it and
stores them under ``documents/<run folder>/lag-NNNh.json``. The order in which documents are
pooled is fixed by :func:`document_paths`, because where one calibration date carries two
values the first document's value is the one kept.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from superconducted.types import CalibrationSnapshot

from noise_refresh.circuits import coupling_edges, ghz, place
from noise_refresh.hardware import (
    READOUT_FIELDS,
    BoolArray,
    FloatArray,
    IntArray,
    Share,
    TimeArray,
    confirmed_share,
    contrast,
    document_readings,
    measured_assignment,
    primary_outcome,
    reading_change,
    readings_at,
    sums_by_day,
    symmetric_offset,
    to_utc,
    usable,
    utc_days,
)
from noise_refresh.models import build_model
from noise_refresh.outcome import exact_distribution, sampling_floor, total_variation

PRIMARY_LAG_HOURS = 168.0
SECONDARY_LAGS_HOURS: tuple[float, ...] = (6.0, 24.0, 720.0)
# The moments, counted back from a run's execution, at which a document is asked for.
DOCUMENT_LAGS_HOURS: tuple[float, ...] = (0.0, 6.0, 24.0, 168.0, 720.0)
READOUT_CIRCUITS: tuple[str, str] = ("zeros", "ones")
GHZ_CIRCUIT = "ghz"
GHZ_QUBITS = 5
SINGLE_FIELD = "readout_error"
# A change between two readings is small or large against the standard error of the difference
# of two estimates of this many shots, as in scripts/hardware_sizing.py.
READING_SHOTS = 4096
SMALL, LARGE = 2.0, 5.0
# Edges of the age groups of the newest reading, in hours.
AGE_EDGES_HOURS: tuple[float, float] = (6.0, 24.0)
NO_RECORD = "NO RECORD"


# -------------------------------------------------------------------------------------------
# Runs, from job.json alone.
# -------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class StoredRun:
    """What ``job.json`` says about one run folder. Nothing here comes from counts or properties.

    ``started`` is the start of the first execution span, in UTC, or None when the result
    carried none. ``circuits`` holds ``(name, sha256)`` of each circuit sent, in order.
    """

    name: str
    folder: Path
    status: str
    kind: str
    shots: int
    qubits: tuple[int, ...]
    started: datetime | None
    circuits: tuple[tuple[str, str], ...]


def _moment(text: str) -> datetime:
    """A stored time as a UTC ``datetime``. Raises ``ValueError`` if it names no zone."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{text!r} does not say which time zone it is in")
    return parsed.astimezone(UTC)


def read_run(folder: str | Path) -> StoredRun:
    """One run folder's ``job.json``. A folder without one is a run whose record was never written."""
    folder = Path(folder)
    path = folder / "job.json"
    if not path.exists():
        return StoredRun(folder.name, folder, NO_RECORD, "", 0, (), None, ())
    record = json.loads(path.read_text(encoding="utf-8"))
    start = (record.get("executed") or {}).get("start")
    return StoredRun(
        name=folder.name,
        folder=folder,
        status=str(record.get("status")),
        kind=str(record.get("kind", "run")),
        shots=int(record.get("shots", 0)),
        qubits=tuple(int(q) for q in record.get("qubits", ())),
        started=None if start is None else _moment(str(start)),
        circuits=tuple((str(c["name"]), str(c["sha256"])) for c in record.get("circuits", ())),
    )


def list_runs(root: str | Path) -> list[StoredRun]:
    """Every ``run-*`` folder under ``root``, in the order of their names, which is by submission."""
    return [read_run(folder) for folder in sorted(Path(root).glob("run-*")) if folder.is_dir()]


def counted_runs(runs: Sequence[StoredRun], shots: int) -> tuple[list[StoredRun], dict[str, str]]:
    """The runs that count, and for every other run the reason it does not.

    Decided from ``job.json`` alone. A run counts when its job completed, it is a run of the
    series and not a trial job, it asked for ``shots`` shots, its result says when the circuits
    executed, and it sent the same circuits to the same qubits as the first run that counts. A
    run without an execution span is left out: the time it was submitted is never used in its
    place, since a job can queue for hours. Whether the counts hold the requested shots is
    checked when they are opened (:func:`load_series`).
    """
    kept: list[StoredRun] = []
    reasons: dict[str, str] = {}
    for run in runs:
        if run.status == NO_RECORD:
            reasons[run.name] = "no job record was written"
        elif run.status != "DONE":
            reasons[run.name] = f"the job ended as {run.status}"
        elif run.kind != "run":
            reasons[run.name] = f"a {run.kind} job, not a run of the series"
        elif run.shots != shots:
            reasons[run.name] = f"{run.shots} shots, not {shots}"
        elif run.started is None:
            reasons[run.name] = "the result carries no execution span"
        elif kept and (run.qubits, run.circuits) != (kept[0].qubits, kept[0].circuits):
            reasons[run.name] = "other qubits or circuits than the first run that counts"
        else:
            kept.append(run)
    return kept, reasons


# -------------------------------------------------------------------------------------------
# Documents: where they are stored, in which order they are pooled, how they are fetched.
# -------------------------------------------------------------------------------------------


def document_name(lag_hours: float) -> str:
    return f"lag-{round(lag_hours):03d}h.json"


def document_path(root: str | Path, run: StoredRun, lag_hours: float) -> Path:
    """Where the device properties as of ``lag_hours`` before ``run`` executed are stored."""
    return Path(root) / "documents" / run.name / document_name(lag_hours)


def document_paths(
    root: str | Path, runs: Sequence[StoredRun], extra: Iterable[str | Path] = ()
) -> list[Path]:
    """Every stored document that exists, in the one order in which documents are pooled.

    Run by run in the order of the folder names: the run's own ``properties.json``, then its
    fetched documents from the shortest lag to the longest. After all runs, the ``*.json``
    files under each folder of ``extra``, by path. All run folders contribute, whether or not
    the run counts: a document describes the device, not the run.
    """
    paths: list[Path] = []
    for run in runs:
        own = run.folder / "properties.json"
        if own.exists():
            paths.append(own)
        folder = Path(root) / "documents" / run.name
        if folder.is_dir():
            paths.extend(sorted(folder.glob("lag-*h.json")))
    for folder in extra:
        paths.extend(sorted(Path(folder).rglob("*.json")))
    return paths


def properties_of(document: Any) -> Mapping[str, Any] | None:
    """The device-properties part of a stored document, or None if it holds none.

    A run's ``properties.json`` is the properties themselves. A fetched document and an archived
    snapshot carry them under ``properties``. The collector writes ``null`` when the service
    served no properties.
    """
    if isinstance(document, Mapping):
        if "qubits" in document:
            return document
        inner = document.get("properties")
        if isinstance(inner, Mapping) and "qubits" in inner:
            return inner
    return None


def fetch_documents(
    runs: Sequence[StoredRun],
    properties_at: Callable[[datetime], Mapping[str, Any] | None],
    root: str | Path,
    *,
    lags_hours: Sequence[float] = DOCUMENT_LAGS_HOURS,
    backend: str = "",
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> dict[str, int]:
    """Store the device properties as of each run's execution and as of each lag before it.

    ``properties_at(moment)`` returns the properties the device had at ``moment`` (a UTC
    ``datetime``) in the service's own layout, or None when the service has none. A document
    that is already stored is not asked for again, so this can be run as often as wanted. A
    request that raises is counted and skipped; the next start asks again. Each file is written
    under another name and renamed, so a file that exists is whole.

    No value of a document is read here. Returns how many documents were stored, were already
    present, were not answered, and failed.
    """
    tally = {"stored": 0, "present": 0, "not answered": 0, "failed": 0}
    for run in runs:
        if run.status != "DONE" or run.started is None:
            continue
        for lag in lags_hours:
            path = document_path(root, run, lag)
            if path.exists():
                tally["present"] += 1
                continue
            moment = run.started - timedelta(hours=lag)
            try:
                properties = properties_at(moment)
            except Exception:
                tally["failed"] += 1
                continue
            if properties is None:
                tally["not answered"] += 1
                continue
            payload = {
                "backend": backend,
                "requested": moment.isoformat(),
                "fetched": clock().isoformat(),
                "properties": properties,
            }
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".part")
            partial.write_text(json.dumps(payload, default=str), encoding="utf-8")
            partial.replace(path)
            tally["stored"] += 1
    return tally


# -------------------------------------------------------------------------------------------
# Opening the series. Everything below reads counts or stored properties.
# -------------------------------------------------------------------------------------------


def _single_readings(properties: Mapping[str, Any], qubits: Sequence[int]) -> tuple[TimeArray, FloatArray]:
    """Each qubit's ``readout_error`` with its calibration date, shaped ``[qubit]``."""
    calibrated = np.full(len(qubits), np.datetime64("NaT"), dtype="datetime64[us]")
    value = np.full(len(qubits), np.nan)
    for i, q in enumerate(qubits):
        for entry in properties["qubits"][q]:
            if entry.get("name") == SINGLE_FIELD and entry.get("value") is not None:
                calibrated[i] = to_utc([entry.get("date")])[0]
                value[i] = float(entry["value"])
    return calibrated, value


@dataclass(frozen=True)
class Series:
    """A series opened from disk.

    ``measured`` is shaped ``[run, qubit, field]`` and ``moments`` ``[run]``. ``calibrated`` and
    ``value`` are the readings of every stored document, ``[document, qubit, field]``, in the
    order of :func:`document_paths`; the ``single_`` pair is the same for ``readout_error``,
    with one field. ``left_out`` gives the reason for every run folder that does not count,
    and ``unreadable`` the documents that held no properties.
    """

    root: Path
    runs: tuple[StoredRun, ...]
    left_out: dict[str, str]
    qubits: tuple[int, ...]
    shots: int
    moments: TimeArray
    measured: FloatArray
    counts: tuple[Mapping[str, Mapping[str, int]], ...]
    calibrated: TimeArray
    value: FloatArray
    single_calibrated: TimeArray
    single_value: FloatArray
    documents: int
    unreadable: int


def load_series(root: str | Path, shots: int, extra_documents: Iterable[str | Path] = ()) -> Series:
    """Open the counts and the stored documents of the series under ``root``.

    A run that counts by :func:`counted_runs` is still left out here when its counts were not
    stored or when the zeros or the ones circuit did not return ``shots`` shots. The GHZ
    circuit takes no part in that: a run whose GHZ result is short stays in the readout test
    and is left out of the GHZ distances. Documents are read one at a time and only the
    readout readings of the run's qubits are kept. Raises ``ValueError`` when no run counts.
    """
    root = Path(root)
    every = list_runs(root)
    candidates, left_out = counted_runs(every, shots)
    runs: list[StoredRun] = []
    counts: list[Mapping[str, Mapping[str, int]]] = []
    for run in candidates:
        path = run.folder / "counts.json"
        if not path.exists():
            left_out[run.name] = "no counts were stored"
            continue
        stored = json.loads(path.read_text(encoding="utf-8"))
        short = [
            f"{name} returned {sum(stored.get(name, {}).values())} of {shots} shots"
            for name in READOUT_CIRCUITS
            if sum(stored.get(name, {}).values()) != shots
        ]
        if short:
            left_out[run.name] = "; ".join(short)
            continue
        runs.append(run)
        counts.append(stored)
    if not runs:
        raise ValueError(f"no run under {root} counts")
    qubits = runs[0].qubits
    measured = np.stack([measured_assignment(c["zeros"], c["ones"], len(qubits)) for c in counts])

    dates, values, single_dates, single_values = [], [], [], []
    unreadable = 0
    for path in document_paths(root, every, extra_documents):
        try:
            properties = properties_of(json.loads(path.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            properties = None
        if properties is None:
            unreadable += 1
            continue
        when, what = document_readings([properties], qubits)
        dates.append(when[0])
        values.append(what[0])
        when, what = _single_readings(properties, qubits)
        single_dates.append(when[:, None])
        single_values.append(what[:, None])
    shape = (-1, len(qubits))
    return Series(
        root=root,
        runs=tuple(runs),
        left_out=left_out,
        qubits=qubits,
        shots=shots,
        moments=to_utc([run.started for run in runs]),
        measured=measured,
        counts=tuple(counts),
        calibrated=np.array(dates, dtype="datetime64[us]").reshape(*shape, len(READOUT_FIELDS)),
        value=np.array(values, dtype=float).reshape(*shape, len(READOUT_FIELDS)),
        single_calibrated=np.array(single_dates, dtype="datetime64[us]").reshape(*shape, 1),
        single_value=np.array(single_values, dtype=float).reshape(*shape, 1),
        documents=len(dates),
        unreadable=unreadable,
    )


# -------------------------------------------------------------------------------------------
# What is reported from the readout circuits.
# -------------------------------------------------------------------------------------------


def frequencies(counts: Mapping[str, int], width: int, keep: int | None = None) -> FloatArray:
    """The share of shots in each outcome of the first ``keep`` classical bits.

    ``counts`` maps bitstrings to shot counts in Qiskit's order, bit 0 rightmost. Outcome ``i``
    of the result has bit ``b`` of ``i`` equal to classical bit ``b``, which is the order of
    ``save_probabilities`` over the same qubits. The other bits are summed over. Raises
    ``ValueError`` on a bitstring of another width or on an empty result.
    """
    keep = width if keep is None else keep
    shares = np.zeros(2**keep)
    for bits, count in counts.items():
        bits = bits.replace(" ", "")
        if len(bits) != width:
            raise ValueError(f"bitstring {bits!r} does not have {width} bits")
        shares[int(bits, 2) & ((1 << keep) - 1)] += count
    if shares.sum() == 0:
        raise ValueError("no shots in the counts")
    return shares / shares.sum()


def product_distribution(ones: Sequence[float]) -> FloatArray:
    """The distribution of independent bits, bit ``b`` reading 1 with probability ``ones[b]``.

    Outcome ``i`` has bit ``b`` of ``i`` equal to bit ``b``, as in :func:`frequencies`.
    """
    distribution = np.ones(1)
    for p in ones:
        distribution = np.concatenate([distribution * (1.0 - p), distribution * p])
    return distribution


def _share(share: Share | None) -> dict[str, float | int] | None:
    if share is None:
        return None
    return {"estimate": share.estimate, "low": share.low, "high": share.high, "days": share.days}


def _shares(
    measured: FloatArray,
    newest: FloatArray,
    old: FloatArray,
    day: IntArray,
    days: int,
    *,
    loss: str,
    remove_offset: bool,
    inside: BoolArray | None = None,
    resamples: int,
    seed: int,
) -> dict[str, Any]:
    """The confirmed share by both statistics, for one loss, with or without the offset removed.

    The offset is always estimated on every usable entry; ``inside`` then restricts which
    entries are summed. A statistic is None when no day has a share.
    """
    mask = usable(newest, old) & np.isfinite(measured)
    centred = measured - symmetric_offset(measured, newest, old, mask) if remove_offset else measured
    chosen = mask if inside is None else mask & inside
    top = sums_by_day(contrast(centred, newest, old, loss), chosen, day, days)
    bottom = sums_by_day(reading_change(newest, old, loss), chosen, day, days)
    result: dict[str, Any] = {"entries": int(chosen.sum())}
    for statistic in ("typical", "pooled"):
        try:
            share = confirmed_share(top, bottom, statistic=statistic, resamples=resamples, seed=seed)
        except ValueError:
            share = None
        result[statistic] = _share(share)
    return result


def _five_qubit_distances(
    series: Series, newest: FloatArray, old: FloatArray, seed: int
) -> dict[str, dict[str, float | int | None]]:
    """Total variation between the measured output of the first five qubits and what readings predict.

    For the zeros circuit a qubit reads 1 with its ``prob_meas1_prep0``; for the ones circuit it
    reads 1 with one minus its ``prob_meas0_prep1``. The prediction treats the qubits as
    independent. The floor is the mean distance between two samples of the newest prediction at
    the run's shots. A run is left out of a circuit when a reading of one of the five qubits is
    missing or unusable. Medians over runs.
    """
    rng = np.random.default_rng(seed)
    width, five = len(series.qubits), min(GHZ_QUBITS, len(series.qubits))
    result: dict[str, dict[str, float | int | None]] = {}
    for name in READOUT_CIRCUITS:
        rows = []
        for r, counts in enumerate(series.counts):
            if not usable(newest[r, :five], old[r, :five]).all():
                continue
            measured = frequencies(counts[name], width, five)
            predicted = [
                product_distribution(reading[r, :five, 1] if name == "zeros" else 1.0 - reading[r, :five, 0])
                for reading in (newest, old)
            ]
            rows.append(
                (
                    total_variation(measured, predicted[0]),
                    total_variation(measured, predicted[1]),
                    sampling_floor(predicted[0], series.shots, rng),
                )
            )
        medians = np.median(np.array(rows), axis=0) if rows else [None, None, None]
        result[name] = {
            "runs": len(rows),
            "newest": None if not rows else float(medians[0]),
            "old": None if not rows else float(medians[1]),
            "floor": None if not rows else float(medians[2]),
        }
    return result


def readout_report(
    series: Series,
    *,
    margin: float,
    minimum_days: int = 14,
    resamples: int = 10_000,
    seed: int = 0,
) -> dict[str, Any]:
    """Everything the pre-registration reports from the zeros and the ones circuit.

    ``primary`` is the registered outcome at 168 hours: the median over UTC days of the day's
    confirmed share, its interval, its verdict. The rest carries no verdict:

    - ``lags``: the same share at 6, 24 and 720 hours;
    - ``pooled``, ``squared`` and ``absolute_offset_kept``: other ways of scoring, at 168 hours;
    - ``small_changes`` and ``large_changes``: the pooled share within changes under 2 and over
      5 standard errors of the difference of two 4,096-shot estimates;
    - ``offset``: the constant removed, per qubit and field;
    - ``conventions``: the mean absolute error of the newest reading with the two assignment
      probabilities, and with the single ``readout_error`` used for both;
    - ``by_age``: the mean absolute error of the newest reading by its age at the run;
    - ``five_qubits``: see :func:`_five_qubit_distances`.
    """
    measured, moments = series.measured, series.moments
    day, days = utc_days(moments)
    newest = readings_at(series.calibrated, series.value, moments, 0.0)
    kwargs = {"resamples": resamples, "seed": seed}

    def at_lag(lag: float) -> tuple[Any, Any]:
        old = readings_at(series.calibrated, series.value, moments, lag)
        outcome = primary_outcome(
            measured, newest.value, old.value, day, days, margin=margin, minimum_days=minimum_days, **kwargs
        )
        return old, outcome

    old, outcome = at_lag(PRIMARY_LAG_HOURS)
    report: dict[str, Any] = {
        "runs": len(series.runs),
        "left_out_runs": dict(series.left_out),
        "days_spanned": days,
        "days_with_a_run": len(np.unique(day)),
        "documents": series.documents,
        "unreadable_documents": series.unreadable,
        "margin": margin,
        "minimum_days": minimum_days,
        "primary": {
            "lag_hours": PRIMARY_LAG_HOURS,
            "share": _share(outcome.share),
            "verdict": outcome.verdict,
            "entries": outcome.usable,
            "left_out_entries": outcome.left_out,
            "two_values_for_one_date": newest.conflicts + old.conflicts,
        },
        "lags": {},
    }
    for lag in SECONDARY_LAGS_HOURS:
        older, other = at_lag(lag)
        report["lags"][str(round(lag))] = {
            "share": _share(other.share),
            "entries": other.usable,
            "left_out_entries": other.left_out,
            "two_values_for_one_date": newest.conflicts + older.conflicts,
        }

    arrays = (measured, newest.value, old.value, day, days)
    absolute = _shares(*arrays, loss="absolute", remove_offset=True, **kwargs)
    report["pooled"] = absolute["pooled"]
    report["squared"] = _shares(*arrays, loss="squared", remove_offset=True, **kwargs)
    report["absolute_offset_kept"] = _shares(*arrays, loss="absolute", remove_offset=False, **kwargs)
    with np.errstate(invalid="ignore", divide="ignore"):
        n, o = newest.value, old.value
        z = np.abs(n - o) / np.sqrt((n * (1.0 - n) + o * (1.0 - o)) / READING_SHOTS)
    for label, inside in (("small_changes", z < SMALL), ("large_changes", z > LARGE)):
        group = _shares(*arrays, loss="absolute", remove_offset=True, inside=inside, **kwargs)
        report[label] = {"entries": group["entries"], "share": group["pooled"]}
    report["offset"] = outcome.offset.tolist()

    # Both readout conventions, on the entries where the two-field reading and the single one exist.
    single = readings_at(series.single_calibrated, series.single_value, moments, 0.0).value
    both = usable(newest.value, np.broadcast_to(single, newest.value.shape)) & np.isfinite(measured)
    report["conventions"] = {
        "entries": int(both.sum()),
        "assignment_probabilities": _mean(np.abs(measured - newest.value), both),
        "single_readout_error": _mean(np.abs(measured - single), both),
    }

    # The newest reading's error by its age at the run.
    fresh = usable(newest.value) & np.isfinite(measured)
    age = (moments[:, None, None] - newest.calibrated) / np.timedelta64(1, "h")
    error = np.abs(measured - newest.value)
    low, high = AGE_EDGES_HOURS
    groups = {
        f"under {low:g} h": age < low,
        f"{low:g} to {high:g} h": (age >= low) & (age < high),
        f"{high:g} h or more": age >= high,
    }
    report["by_age"] = {
        label: {"entries": int((fresh & inside).sum()), "mean_absolute_error": _mean(error, fresh & inside)}
        for label, inside in groups.items()
    }
    report["five_qubits"] = _five_qubit_distances(series, newest.value, old.value, seed)
    return report


def _mean(values: FloatArray, mask: BoolArray) -> float | None:
    return float(values[mask].mean()) if mask.any() else None


# -------------------------------------------------------------------------------------------
# What is reported from the GHZ circuit.
# -------------------------------------------------------------------------------------------


def snapshot_from_properties(
    properties: Mapping[str, Any], backend: str, moment: datetime
) -> CalibrationSnapshot:
    """Stored device properties as the snapshot the study's model builder takes.

    The archive's snapshots carry a target and a configuration beside the properties; a stored
    run does not. The builder reads gate errors, gate lengths, T1, T2 and readout from the
    properties alone; the configuration gives the sample time, which only ``delay``
    instructions need, and the GHZ circuit has none.
    """
    return CalibrationSnapshot(
        backend=backend,
        timestamp=moment,
        schema_version="1.0.0",
        properties=dict(properties),
        target=None,
        configuration=None,
    )


def model_distribution(properties: Mapping[str, Any], chain: Sequence[int], moment: datetime) -> FloatArray:
    """The study's model output for its "GHZ, 5 qubits" circuit on ``chain``, from stored properties.

    The same calls as ``experiment.run_staleness`` makes for that circuit: ``circuits.place``
    of ``circuits.ghz``, ``models.build_model`` on the chain with gate error, and
    ``outcome.exact_distribution`` with the document's own readout. Raises ``ValueError``
    where the builder does, for instance when a chain qubit has no usable T1 and T2.
    """
    snapshot = snapshot_from_properties(properties, "", moment)
    placed = place(ghz(len(chain)), chain, coupling_edges(snapshot), len(properties["qubits"]))
    return exact_distribution(placed, chain, build_model(snapshot, chain), snapshot)


def ghz_distances(series: Series, *, lag_hours: float = PRIMARY_LAG_HOURS, seed: int = 0) -> dict[str, Any]:
    """Per run, how far the measured GHZ output is from the study's model, new and old.

    The model of the newest calibration is built from the document as of the run's execution
    (``lag-000h.json``) and the old one from the document as of ``lag_hours`` before it. For
    each run: the total variation between the measured frequencies and each model's output,
    between the two outputs, and the sampling floor of each output at the run's shots. A run is
    left out, with its reason, when its GHZ counts are missing or short, when one of the two
    documents is not stored, or when a model cannot be built. Medians over the runs kept.
    """
    rng = np.random.default_rng(seed)
    chain = series.qubits[:GHZ_QUBITS]
    names = ("measured_to_newest", "measured_to_old", "newest_to_old", "floor_newest", "floor_old")
    rows: list[tuple[float, ...]] = []
    kept: list[str] = []
    left_out: dict[str, str] = {}
    for run, counts in zip(series.runs, series.counts, strict=True):
        stored = counts.get(GHZ_CIRCUIT)
        if stored is None or sum(stored.values()) != series.shots:
            left_out[run.name] = "no GHZ counts of the requested shots"
            continue
        documents = []
        for lag in (0.0, lag_hours):
            path = document_path(series.root, run, lag)
            properties = (
                properties_of(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else None
            )
            documents.append(properties)
        if documents[0] is None or documents[1] is None:
            missing = "as of the run" if documents[0] is None else f"{lag_hours:g} hours before the run"
            left_out[run.name] = f"no document {missing}"
            continue
        assert run.started is not None  # a run that counts has an execution span
        try:
            newest = model_distribution(documents[0], chain, run.started)
            old = model_distribution(documents[1], chain, run.started - timedelta(hours=lag_hours))
        except ValueError as error:
            left_out[run.name] = f"a model could not be built: {error}"
            continue
        measured = frequencies(stored, len(chain))
        rows.append(
            (
                total_variation(measured, newest),
                total_variation(measured, old),
                total_variation(newest, old),
                sampling_floor(newest, series.shots, rng),
                sampling_floor(old, series.shots, rng),
            )
        )
        kept.append(run.name)
    table = np.array(rows).reshape(len(rows), len(names))
    return {
        "lag_hours": lag_hours,
        "qubits": list(chain),
        "runs": kept,
        "left_out_runs": left_out,
        "median": {name: (float(np.median(table[:, i])) if rows else None) for i, name in enumerate(names)},
        "per_run": {name: table[:, i].tolist() for i, name in enumerate(names)},
    }
