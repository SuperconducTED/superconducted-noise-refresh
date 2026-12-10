"""Score a readout calibration against counts measured on the device.

Two circuits are run on the same qubits, one after the other: every qubit left in 0, and every
qubit flipped to 1. The share of shots in which a qubit reads the wrong value estimates its two
assignment probabilities, the quantities a calibration reports as ``prob_meas1_prep0`` and
``prob_meas0_prep1``. A reading of some age is scored by its distance from those frequencies,
and an old reading is set against the newest one:

    contrast = loss(measured - old) - loss(measured - newest)

It is positive where the newest reading lies closer to the device. Summed over qubits and both
directions and divided by the same sum of ``loss(newest - old)``, it gives the confirmed
share: 1 if the device sits exactly at the newest reading, 0 if the newest reading is no closer
than the old one, negative if it is further away. :func:`confirmed_share` forms it either over
the whole series at once or day by day.

With the squared loss, and writing ``d = newest - old`` and ``e = measured - newest``,

    contrast = d^2 + 2 d e

so an error ``e`` of the newest reading that is unrelated to the change ``d`` leaves the
expected contrast at ``d^2``, whatever its size. A constant difference between this
measurement and the calibration's own procedure is such an error. The absolute loss has no
such property: once ``|e|`` exceeds ``|d|`` the contrast is ``+d`` or ``-d`` by the sign of
``e`` and averages to nothing. :func:`symmetric_offset` estimates a constant difference without
favouring either reading, for scoring with the absolute loss after removing it.

Nothing here talks to a device; ``scripts/hardware_collect.py`` does, with the two circuits
built here. The module holds the scoring so that it is fixed, and tested, before any count
exists.

Which reading is the newest and which the old one for a run is decided by each reading's own
calibration date (:func:`readings_at`), and the day a run belongs to is the UTC day on which
it started executing (:func:`utc_days`). :func:`primary_outcome` puts the pieces together into
the one number and the one verdict the pre-registration names. All times are UTC, and
:func:`to_utc` refuses a time that does not say which zone it is in.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import math
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import numpy.typing as npt
from qiskit import QuantumCircuit

FloatArray = npt.NDArray[np.float64]
BoolArray = npt.NDArray[np.bool_]
IntArray = npt.NDArray[np.int_]
TimeArray = npt.NDArray[np.datetime64]

# The order of the last axis of every reading and measurement in this module.
READOUT_FIELDS: tuple[str, str] = ("prob_meas0_prep1", "prob_meas1_prep0")
# A reading at or above this is a readout that tells nothing; such a pair is left out.
UNUSABLE = 0.5
LOSSES: dict[str, Callable[[FloatArray], FloatArray]] = {"squared": np.square, "absolute": np.abs}
VERDICTS: tuple[str, str, str] = ("better", "no advantage above the margin", "inconclusive")


def readout_circuits(qubits: Sequence[int], device_qubits: int) -> tuple[QuantumCircuit, QuantumCircuit]:
    """The two circuits of one run, at device width: every qubit left in 0, every qubit flipped.

    Physical qubit ``qubits[i]`` is measured into classical bit ``i`` of a register named
    ``c``. The circuits use only ``x`` and ``measure``, so a device that has both needs no
    transpiler pass. Raises ``ValueError`` on a repeated or out-of-range qubit.
    """
    if len(set(qubits)) != len(qubits) or not all(0 <= q < device_qubits for q in qubits):
        raise ValueError(f"qubits must be distinct and below {device_qubits}: {list(qubits)}")
    zeros = QuantumCircuit(device_qubits, len(qubits), name="zeros")
    ones = QuantumCircuit(device_qubits, len(qubits), name="ones")
    for q in qubits:
        ones.x(q)
    for circuit in (zeros, ones):
        circuit.measure(list(qubits), list(range(len(qubits))))
    return zeros, ones


def ghz_circuit(
    qubits: Sequence[int], device_qubits: int, cz_pairs: Collection[tuple[int, int]] | None = None
) -> QuantumCircuit:
    """A GHZ state on a chain of physical qubits, measured, written in the device's own gates.

    ``qubits`` must be a chain: each one coupled to the next. The circuit is a Hadamard on the
    first qubit and a controlled-NOT from each qubit to the next, spelled out as ``rz``, ``sx``
    and ``cz`` (a Hadamard is ``rz(pi/2) sx rz(pi/2)``; a controlled-NOT is a ``cz`` between two
    Hadamards on its target). Instruction for instruction it is what ``circuits.place`` compiles
    ``circuits.ghz`` to, which a test asserts, so the device runs the circuit the study
    simulates. Writing it out means no transpiler pass stands between this function and the
    device. Qubit ``qubits[i]`` is measured into classical bit ``i`` of a register named ``c``.

    ``cz_pairs`` are the ordered pairs on which the device lists ``cz``. A ``cz`` acts the same
    on both orders, so each one is written in an order the device lists. Without ``cz_pairs``
    the chain's own order is used. Raises ``ValueError`` on fewer than two qubits, a repeated or
    out-of-range qubit, or a neighbouring pair the device does not list.
    """
    if len(qubits) < 2:
        raise ValueError("a GHZ state needs at least two qubits")
    if len(set(qubits)) != len(qubits) or not all(0 <= q < device_qubits for q in qubits):
        raise ValueError(f"qubits must be distinct and below {device_qubits}: {list(qubits)}")
    circuit = QuantumCircuit(device_qubits, len(qubits), name="ghz")

    def hadamard(q: int) -> None:
        circuit.rz(math.pi / 2, q)
        circuit.sx(q)
        circuit.rz(math.pi / 2, q)

    hadamard(qubits[0])
    for control, target in itertools.pairwise(qubits):
        pair = (control, target)
        if cz_pairs is not None and pair not in cz_pairs:
            pair = (target, control)
            if pair not in cz_pairs:
                raise ValueError(f"the device lists no cz between qubits {control} and {target}")
        hadamard(target)
        circuit.cz(*pair)
        hadamard(target)
    circuit.measure(list(qubits), list(range(len(qubits))))
    return circuit


def fingerprint(circuit: QuantumCircuit) -> str:
    """A SHA-256 of the circuit's instructions: name, qubits, classical bits and parameters.

    Two circuits with the same fingerprint send the device the same instructions in the same
    order. Stored with every run, it shows that the series ran one circuit throughout.
    Parameters are rounded to twelve decimals, so the value does not depend on the last bit of
    a floating-point angle.
    """
    listing = [
        [
            instruction.operation.name,
            [circuit.find_bit(q).index for q in instruction.qubits],
            [circuit.find_bit(c).index for c in instruction.clbits],
            [round(float(p), 12) for p in instruction.operation.params],
        ]
        for instruction in circuit.data
    ]
    text = json.dumps([circuit.num_qubits, circuit.num_clbits, listing])
    return hashlib.sha256(text.encode()).hexdigest()


def prepared_values_read(
    zeros: Mapping[str, int], ones: Mapping[str, int], width: int, least: float = 0.8
) -> bool:
    """Whether every qubit reads the value it was prepared in, in at least ``least`` of the shots.

    A yes or no about the run itself: the right qubits were flipped and the bits are in the
    expected order. It says nothing about the size of any readout error.
    """
    return bool(np.all(measured_assignment(zeros, ones, width) <= 1.0 - least))


def marginal_ones(counts: Mapping[str, int], width: int) -> FloatArray:
    """The share of shots in which each classical bit reads 1.

    ``counts`` maps bitstrings to shot counts in Qiskit's order, bit 0 rightmost. Spaces
    between registers are ignored. Raises ``ValueError`` on a bitstring of another width or
    on an empty result.
    """
    ones = np.zeros(width)
    shots = 0
    for bits, count in counts.items():
        bits = bits.replace(" ", "")
        if len(bits) != width:
            raise ValueError(f"bitstring {bits!r} does not have {width} bits")
        shots += count
        for position, bit in enumerate(reversed(bits)):
            if bit == "1":
                ones[position] += count
    if shots == 0:
        raise ValueError("no shots in the counts")
    return ones / shots


def measured_assignment(zeros: Mapping[str, int], ones: Mapping[str, int], width: int) -> FloatArray:
    """Both assignment probabilities of each qubit, shaped ``[qubit, field]``.

    ``zeros`` are the counts of the circuit that leaves every qubit in 0 and ``ones`` those of
    the circuit that flips every qubit. The fields follow :data:`READOUT_FIELDS`: the share
    reading 0 after preparing 1, then the share reading 1 after preparing 0.
    """
    return np.stack([1.0 - marginal_ones(ones, width), marginal_ones(zeros, width)], axis=-1)


def usable(*readings: FloatArray, cap: float = UNUSABLE) -> BoolArray:
    """Where every reading is a number below ``cap``."""
    mask = np.ones(np.broadcast_shapes(*(np.shape(r) for r in readings)), dtype=bool)
    for reading in readings:
        reading = np.asarray(reading, dtype=float)
        mask &= np.isfinite(reading) & (reading < cap)
    return mask


def contrast(measured: FloatArray, newest: FloatArray, old: FloatArray, loss: str = "squared") -> FloatArray:
    """``loss(measured - old) - loss(measured - newest)``, element by element."""
    f = LOSSES[loss]
    return f(np.asarray(measured) - old) - f(np.asarray(measured) - newest)


def reading_change(newest: FloatArray, old: FloatArray, loss: str = "squared") -> FloatArray:
    """``loss(newest - old)``: the contrast a device sitting exactly at the newest reading gives."""
    return LOSSES[loss](np.asarray(newest) - old)


def symmetric_offset(
    measured: FloatArray, newest: FloatArray, old: FloatArray, mask: BoolArray
) -> FloatArray:
    """A constant difference between measurement and readings, per qubit and field.

    The median over runs (the first axis) of ``measured - (newest + old) / 2``, over the
    entries ``mask`` keeps. The midpoint treats both readings alike, so removing the estimate
    moves the measurement towards neither. Where no run is kept the offset is 0.
    """
    gap = np.where(mask, np.asarray(measured) - (np.asarray(newest) + old) / 2.0, np.nan)
    kept = mask.any(axis=0)
    offset = np.zeros(gap.shape[1:])
    offset[kept] = np.nanmedian(gap[:, kept], axis=0)
    return offset


def sums_by_day(values: FloatArray, mask: BoolArray, day: npt.NDArray[np.int_], days: int) -> FloatArray:
    """Sum ``values[run, ...]`` over the entries ``mask`` keeps, into the day each run fell on."""
    per_run = np.where(mask, values, 0.0).reshape(len(values), -1).sum(axis=1)
    return np.bincount(day, weights=per_run, minlength=days).astype(np.float64)


@dataclass(frozen=True)
class Share:
    """A confirmed share with its bootstrap interval over days."""

    estimate: float
    low: float
    high: float
    days: int


STATISTICS: tuple[str, str] = ("pooled", "typical")


def confirmed_share(
    contrast_by_day: FloatArray,
    change_by_day: FloatArray,
    *,
    statistic: str = "typical",
    level: float = 0.90,
    resamples: int = 10_000,
    seed: int = 0,
) -> Share:
    """The share of the readings' change that the device confirms, with a percentile interval.

    ``pooled`` is the contrast summed over all days divided by the change summed over all
    days. A few days with a large change decide it. ``typical`` is the median over days of
    each day's own ratio, which no single day decides. Days on which the readings did not
    change have no ratio and are left out of both.

    The interval comes from resampling days with replacement, numerator and denominator
    together, so runs that share a day stay together. ``level`` is the two-sided coverage:
    0.90 puts 5% beyond each end, which makes each end a one-sided 95% bound. Raises
    ``ValueError`` if the readings never changed, or on an unknown ``statistic``.
    """
    if statistic not in STATISTICS:
        raise ValueError(f"statistic must be one of {STATISTICS}, not {statistic!r}")
    changed = np.asarray(change_by_day, dtype=float) > 0.0
    top = np.asarray(contrast_by_day, dtype=float)[changed]
    bottom = np.asarray(change_by_day, dtype=float)[changed]
    days = len(bottom)
    if days == 0:
        raise ValueError("the readings never changed, so there is no share to estimate")
    picks = np.random.default_rng(seed).integers(0, days, size=(resamples, days))
    if statistic == "pooled":
        estimate = float(top.sum() / bottom.sum())
        ratios = top[picks].sum(axis=1) / bottom[picks].sum(axis=1)
    else:
        daily = top / bottom
        estimate = float(np.median(daily))
        ratios = np.median(daily[picks], axis=1)
    tail = (1.0 - level) / 2.0
    low, high = np.quantile(ratios, [tail, 1.0 - tail])
    return Share(estimate, float(low), float(high), days)


def verdict(share: Share, margin: float) -> str:
    """One of :data:`VERDICTS`.

    ``better`` when the whole interval is above 0; ``no advantage above the margin`` when it
    is entirely below ``margin`` and not entirely above 0; ``inconclusive`` otherwise.
    """
    if share.low > 0.0:
        return VERDICTS[0]
    if share.high < margin:
        return VERDICTS[1]
    return VERDICTS[2]


# -------------------------------------------------------------------------------------------
# Which reading belongs to a run, and which day a run belongs to.
# -------------------------------------------------------------------------------------------

_NOT_A_TIME = np.datetime64("NaT")
_MICROSECOND = timedelta(microseconds=1)
_EPOCH = datetime.fromisoformat("1970-01-01T00:00:00+00:00")


def to_utc(moments: Iterable[datetime | str | None]) -> TimeArray:
    """Moments as UTC ``datetime64[us]``; ``None`` becomes ``NaT``.

    A moment is a ``datetime`` or ISO 8601 text, and it must say which zone it is in (an
    offset or ``Z``). Stored dates may be written with any offset, and one written without an
    offset cannot be placed on a UTC day. Raises ``ValueError`` on such a time.
    """
    converted = []
    for moment in moments:
        if moment is None:
            converted.append(_NOT_A_TIME)
            continue
        parsed = datetime.fromisoformat(moment) if isinstance(moment, str) else moment
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{moment!r} does not say which time zone it is in")
        # Whole microseconds since the epoch: exact, and free of the local zone.
        converted.append(np.datetime64((parsed - _EPOCH) // _MICROSECOND, "us"))
    return np.array(converted, dtype="datetime64[us]")


def document_readings(
    documents: Sequence[Mapping[str, Any]], qubits: Sequence[int]
) -> tuple[TimeArray, FloatArray]:
    """The readout readings of ``qubits`` in each device-properties document, with their dates.

    ``documents`` are properties in the device's own layout: ``document["qubits"][q]`` is a
    list of entries with ``name``, ``value`` and ``date``. Returns ``(calibrated, value)``, both
    shaped ``[document, qubit, field]`` with the fields in the order of :data:`READOUT_FIELDS`.
    A reading a document does not carry is ``NaT`` and ``nan``.
    """
    shape = (len(documents), len(qubits), len(READOUT_FIELDS))
    calibrated = np.full(shape, _NOT_A_TIME, dtype="datetime64[us]")
    value = np.full(shape, np.nan)
    for d, document in enumerate(documents):
        for i, q in enumerate(qubits):
            for entry in document["qubits"][q]:
                if entry.get("name") in READOUT_FIELDS and entry.get("value") is not None:
                    k = READOUT_FIELDS.index(entry["name"])
                    calibrated[d, i, k] = to_utc([entry.get("date")])[0]
                    value[d, i, k] = float(entry["value"])
    return calibrated, value


@dataclass(frozen=True)
class Readings:
    """For each run, qubit and field: the reading chosen, and when it was calibrated.

    ``value`` is ``nan`` and ``calibrated`` is ``NaT`` where no reading qualifies. ``conflicts``
    counts the entries whose chosen calibration date appears with more than one value among the
    documents; the first document's value is the one kept.
    """

    value: FloatArray
    calibrated: TimeArray
    conflicts: int


def readings_at(
    calibrated: TimeArray, value: FloatArray, moments: TimeArray, lag_hours: float = 0.0
) -> Readings:
    """The latest reading calibrated early enough before each of ``moments``.

    ``calibrated`` and ``value`` are shaped ``[document, qubit, field]``: what each stored
    document reports and the calibration date the device attached to it. The same reading
    usually appears in many documents; the order of the documents matters only where one date
    carries two values. ``moments`` is when each run started executing.

    With ``lag_hours == 0`` a reading qualifies when it was calibrated before the moment: this
    is the newest reading of a run. With ``lag_hours > 0`` it qualifies when it was calibrated
    at least that long before the moment: this is the old reading. Among those that qualify
    the latest calibration date is taken, so a reading's age is counted from its own date and
    never from the time a document was stored.

    Returns values and dates shaped ``[run, qubit, field]``. Raises ``ValueError`` on a
    negative lag or on shapes that do not match.
    """
    if lag_hours < 0.0:
        raise ValueError("lag_hours must not be negative")
    calibrated = np.asarray(calibrated, dtype="datetime64[us]")
    value = np.asarray(value, dtype=float)
    moments = np.asarray(moments, dtype="datetime64[us]")
    if calibrated.shape != value.shape or calibrated.ndim != 3:
        raise ValueError("calibrated and value must both be shaped [document, qubit, field]")
    if np.isnat(moments).any():
        raise ValueError("every run needs the moment it started executing")
    limits = moments - np.timedelta64(round(lag_hours * 3.6e9), "us")
    side = "left" if lag_hours == 0.0 else "right"  # strictly before, or at least the lag before

    shape = (len(moments), *calibrated.shape[1:])
    chosen = np.full(shape, np.nan)
    dates = np.full(shape, _NOT_A_TIME, dtype="datetime64[us]")
    conflicts = 0
    for q in range(calibrated.shape[1]):
        for k in range(calibrated.shape[2]):
            present = ~np.isnat(calibrated[:, q, k]) & np.isfinite(value[:, q, k])
            order = np.argsort(calibrated[present, q, k], kind="stable")
            when, what = calibrated[present, q, k][order], value[present, q, k][order]
            last = np.searchsorted(when, limits, side=side) - 1
            for r in np.flatnonzero(last >= 0):
                # Every document that carries this calibration date, in the order given.
                first = int(np.searchsorted(when, when[last[r]], side="left"))
                chosen[r, q, k], dates[r, q, k] = what[first], when[first]
                conflicts += bool(np.any(what[first : last[r] + 1] != what[first]))
    return Readings(chosen, dates, conflicts)


def utc_days(moments: TimeArray) -> tuple[IntArray, int]:
    """The UTC day each run started executing on, counted from the day of the earliest run.

    Returns ``(day, days)``: the day index of each run and the number of days from the first
    run's day to the last run's, both included. A day without a run is counted in ``days``.
    """
    moments = np.asarray(moments, dtype="datetime64[us]")
    if moments.size == 0 or np.isnat(moments).any():
        raise ValueError("every run needs the moment it started executing")
    whole = moments.astype("datetime64[D]")
    day = (whole - whole.min()).astype(np.int_)
    return day, int(day.max()) + 1


@dataclass(frozen=True)
class Outcome:
    """The registered primary outcome of the readout test.

    ``share`` is ``None`` when no day has a share. ``usable`` and ``left_out`` count the
    entries (run, qubit, field) that were scored and that were excluded; ``offset`` is the
    constant difference removed from the measurement, per qubit and field.
    """

    share: Share | None
    verdict: str
    usable: int
    left_out: int
    offset: FloatArray


def primary_outcome(
    measured: FloatArray,
    newest: FloatArray,
    old: FloatArray,
    day: IntArray,
    days: int,
    *,
    margin: float,
    minimum_days: int = 14,
    level: float = 0.90,
    resamples: int = 10_000,
    seed: int = 0,
) -> Outcome:
    """The median over days of the day's confirmed share, its interval and its verdict.

    ``measured``, ``newest`` and ``old`` are shaped ``[run, qubit, field]``; ``day`` is each
    run's day and ``days`` their number, as :func:`utc_days` gives them. The steps are those of
    the pre-registration: leave out entries where a reading is missing or at 0.5 or above;
    remove the symmetric offset; score with the absolute loss; sum contrast and change by day;
    take the median over the days that have a share; bootstrap over days.

    The verdict is ``inconclusive`` by rule when fewer than ``minimum_days`` days have a share,
    whatever the interval says: with few days the percentile interval is too narrow.
    """
    measured, newest, old = (np.asarray(a, dtype=float) for a in (measured, newest, old))
    if not measured.shape == newest.shape == old.shape or measured.ndim != 3:
        raise ValueError("measured, newest and old must all be shaped [run, qubit, field]")
    if len(day) != len(measured):
        raise ValueError("day must name one day per run")
    mask = usable(newest, old) & np.isfinite(measured)
    offset = symmetric_offset(measured, newest, old, mask)
    top = sums_by_day(contrast(measured - offset, newest, old, "absolute"), mask, day, days)
    bottom = sums_by_day(reading_change(newest, old, "absolute"), mask, day, days)
    counted, left_out = int(mask.sum()), int((~mask).sum())
    if not (bottom > 0.0).any():
        return Outcome(None, VERDICTS[2], counted, left_out, offset)
    share = confirmed_share(top, bottom, statistic="typical", level=level, resamples=resamples, seed=seed)
    decided = verdict(share, margin) if share.days >= minimum_days else VERDICTS[2]
    return Outcome(share, decided, counted, left_out, offset)
