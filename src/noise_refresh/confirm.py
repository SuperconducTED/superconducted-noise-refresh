"""Score the study's hypotheses on one device and one period, by rules fixed before the data is read.

``PROTOCOL.md`` section 4 states each hypothesis in words. This module is the same rules as
code: which evaluation times count, which statistic is formed, and which of three outcomes
follows. It is written and tested on exploratory data and pinned by the freeze commit, so that
no choice about the analysis is left to be made after held-out data has been seen.

Three outcomes, not two. ``passed`` and ``failed`` are what the pass rule says. ``not
evaluable`` means the period does not hold enough of what the hypothesis is about: a hypothesis
on what a readout refresh removes says nothing about weeks in which the device's readout was
never renewed. The minimum counts are part of the rule.

Every function here takes arrays or the records the experiment functions return, and touches
no file and no device.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any

import numpy as np
import numpy.typing as npt

from . import FAMILIES
from .archive import QUBIT_FIELDS, Compact
from .changes import changed_components, family_views
from .circuits import find_chain, ghz, ghz_hold, idle, idle_delay, mirror, qft
from .experiment import Case

BoolArray = npt.NDArray[np.bool_]

OUTCOMES: tuple[str, str, str] = ("passed", "failed", "not evaluable")
PASSED, FAILED, NOT_EVALUABLE = OUTCOMES

GRID_HOURS: tuple[int, ...] = (0, 12)  # evaluation times, UTC hours of every day
LAGS_HOURS: tuple[float, ...] = (1.0, 6.0, 24.0, 168.0, 720.0)
ATTRIBUTION_LAG_HOURS = 168.0
MINIMUM_TIMES = 20  # evaluation times a hypothesis needs on a device
MINIMUM_ROUNDS = 20  # rounds in which a family changed, for H1
MINIMUM_PAIRS = 100  # circuit-and-time pairs, for H8
MINIMUM_READINGS = 200  # changed readings, for H9

SECONDARY: frozenset[str] = frozenset({"H2", "H4"})
"""Hypotheses scored and reported like the others, from which no conclusion of the study is
drawn. They were unstable over short stretches of the exploratory archive (``PROTOCOL.md``
section 4). Every other hypothesis is primary."""

GHZ_CASES: tuple[str, str] = ("GHZ, 5 qubits", "GHZ, 5 qubits, second chain")
QFT_CASE = "QFT, 5 qubits"
LONG_IDLE_CASES: tuple[str, ...] = tuple(f"idle, 5 qubits, {t} us delay" for t in (20, 50, 100))


@dataclass(frozen=True)
class Verdict:
    """One hypothesis on one device.

    ``statistic`` holds the numbers the rule was applied to, ``counted`` how many evaluation
    times, rounds, pairs or readings they rest on, and ``note`` what decided a ``not
    evaluable``.
    """

    hypothesis: str
    outcome: str
    statistic: dict[str, float] = field(default_factory=dict)
    counted: dict[str, int] = field(default_factory=dict)
    note: str = ""

    @property
    def standing(self) -> str:
        """``primary`` or ``secondary``, by :data:`SECONDARY`."""
        return "secondary" if self.hypothesis in SECONDARY else "primary"

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "standing": self.standing}


# -------------------------------------------------------------------------------------------
# The circuits, placed by one rule on every device.
# -------------------------------------------------------------------------------------------


def pilot_cases(edges: Sequence[tuple[int, int]]) -> list[Case]:
    """The four circuits of H2 to H5, as ``scripts/staleness.py`` builds them.

    The first chain is the first path of five qubits from qubit 0 and the second the first
    path of five from qubit 60, by ``circuits.find_chain``.
    """
    first, second = tuple(find_chain(edges, 5, 0)), tuple(find_chain(edges, 5, 60))
    return [
        Case(GHZ_CASES[0], ghz(5), first),
        Case(GHZ_CASES[1], ghz(5), second),
        Case(QFT_CASE, qft(5), first),
        Case("idle, 5 qubits, 400 identities", idle(5, 400), first, optimization_level=0),
    ]


def sweep_cases(edges: Sequence[tuple[int, int]]) -> dict[str, list[Case]]:
    """The 23 circuits of H7 and H8 by group, as ``scripts/sweep.py`` builds them."""
    chain = tuple(find_chain(edges, 10, 0))
    five, waits = chain[:5], (1, 5, 20, 50, 100)
    return {
        "depth": [
            Case(f"mirror, 5 qubits, {layers} layers", mirror(5, layers), five, optimization_level=0)
            for layers in (1, 2, 4, 8, 16, 32)
        ],
        "width": [Case(f"GHZ, {n} qubits", ghz(n), chain[:n]) for n in (2, 3, 4, 5, 6, 8, 10)],
        "idle": [Case(f"idle, 5 qubits, {t} us delay", idle_delay(5, t * 1e-6), five) for t in waits],
        "hold": [Case(f"GHZ hold, 5 qubits, {t} us", ghz_hold(5, t * 1e-6), five) for t in waits],
    }


# -------------------------------------------------------------------------------------------
# Which evaluation times count.
# -------------------------------------------------------------------------------------------


def _hours(moment: datetime) -> float:
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError(f"{moment!r} does not say which time zone it is in")
    return moment.timestamp() / 3600.0


def window(compact: Compact, after: datetime, until: datetime | None = None) -> tuple[int, int]:
    """First and last file index with ``after < time <= until``; ``until`` None means the end.

    Raises ``ValueError`` if no file lies in the period.
    """
    hours = compact.hours
    first = int(np.searchsorted(hours, _hours(after), side="right"))
    last = len(hours) - 1 if until is None else int(np.searchsorted(hours, _hours(until), side="right")) - 1
    if first > last:
        raise ValueError("no file lies in the period")
    return first, last


def grid_indices(
    compact: Compact, after: datetime, until: datetime | None = None, hours: Sequence[int] = GRID_HOURS
) -> list[int]:
    """The file in force at each grid time of the period, without repeats.

    A grid time is a UTC hour of ``hours`` on any day, later than ``after`` and not later than
    ``until`` (or than the last file). The file in force is the newest one at or before it. A
    grid time before the first file of the period has none; two grid times with no new file
    between them give the same file, which is kept once.
    """
    first, last = window(compact, after, until)
    file_hours = compact.hours
    start, end = file_hours[first], file_hours[last] if until is None else _hours(until)
    chosen: list[int] = []
    day = np.floor(start / 24.0) * 24.0
    while day <= end:
        for hour in sorted(hours):
            moment = day + hour
            if moment < start or moment > end:
                continue
            index = int(np.searchsorted(file_hours, moment, side="right")) - 1
            if index >= first and (not chosen or chosen[-1] != index):
                chosen.append(index)
        day += 24.0
    return chosen


def usable_files(compact: Compact, qubits: Sequence[int]) -> BoolArray:
    """Per file: do all of ``qubits`` have usable T1 and T2 under the engine's rule?

    The rule is the one ``sensitivity._qubit`` applies: both finite and positive, and T2 not
    above 2 T1. A model built from a file where it fails gives that qubit no error at all.
    """
    t1 = compact.qubit[:, list(qubits), QUBIT_FIELDS.index("T1")]
    t2 = compact.qubit[:, list(qubits), QUBIT_FIELDS.index("T2")]
    with np.errstate(invalid="ignore"):
        good = np.isfinite(t1) & np.isfinite(t2) & (t1 > 0.0) & (t2 > 0.0) & (t2 <= 2.0 * t1)
    return good.all(axis=1)


def older_index(compact: Compact, index: int, lag_hours: float) -> int:
    """The newest file at least ``lag_hours`` older than file ``index``, or -1 if there is none."""
    hours = compact.hours
    return int(np.searchsorted(hours, hours[index] - lag_hours, side="right")) - 1


def eligible(
    compact: Compact, indices: Iterable[int], lags_hours: Sequence[float], qubits: Sequence[int]
) -> tuple[list[int], list[dict[str, Any]]]:
    """Split evaluation files into those that count and those left out, with the reason.

    A file is left out when a calibration of one of the lags does not exist, or when any of
    ``qubits`` is unusable in the file itself or in the file of any lag. The second rule keeps
    out the evaluations in which the engine's skip rule switches a qubit's whole error off.
    """
    good = usable_files(compact, qubits)
    kept, left_out = [], []
    for index in indices:
        older = [older_index(compact, index, lag) for lag in lags_hours]
        if min(older, default=0) < 0:
            left_out.append({"stamp": compact.stamps[index], "reason": "no calibration that old"})
        elif not (good[index] and all(good[o] for o in older)):
            left_out.append({"stamp": compact.stamps[index], "reason": "a qubit without usable T1/T2"})
        else:
            kept.append(index)
    return kept, left_out


def family_changed(compact: Compact, new: int, old: int, qubits: Sequence[int], family: str) -> bool:
    """Does ``family`` differ between two files on ``qubits``?

    For ``gate_error`` the gates are those whose qubits all lie in ``qubits``. A value that
    appears or disappears counts as a change.
    """
    if family == "t1t2":
        a, b = (compact.qubit[i][list(qubits)][:, :2] for i in (new, old))
    elif family == "readout":
        a, b = (compact.qubit[i][list(qubits)][:, 2:4] for i in (new, old))
    elif family == "gate_error":
        inside = [
            j for j, (_, gate_qubits) in enumerate(compact.gate_keys) if set(gate_qubits) <= set(qubits)
        ]
        a, b = compact.gate_error[new, inside], compact.gate_error[old, inside]
    else:
        raise ValueError(f"unknown family {family!r}; choose from {FAMILIES}")
    return bool(((a != b) & ~(np.isnan(a) & np.isnan(b))).any())


def _times_where_changed(
    record: Mapping[str, Any], compact: Compact, families: Sequence[str], lag_hours: float
) -> list[int]:
    """Positions in ``record['evaluated']`` at which every one of ``families`` changed over the lag."""
    index = {stamp: i for i, stamp in enumerate(compact.stamps)}
    kept = []
    for position, stamp in enumerate(record["evaluated"]):
        new = index[stamp]
        old = older_index(compact, new, lag_hours)
        if old >= 0 and all(family_changed(compact, new, old, record["chain"], f) for f in families):
            kept.append(position)
    return kept


def _median(values: Sequence[float], positions: Sequence[int] | None = None) -> float:
    chosen = list(values) if positions is None else [values[p] for p in positions]
    return float(np.median(chosen)) if chosen else float("nan")


def removed(stale: Sequence[float], left: Sequence[float], positions: Sequence[int] | None = None) -> float:
    """What a refresh removes: one minus the median distance left over the median stale distance.

    A ratio of medians over the evaluation times, as in the pilot's tables. ``nan`` when the
    median stale distance is 0.
    """
    before = _median(stale, positions)
    return float("nan") if not before > 0.0 else 1.0 - _median(left, positions) / before


def _at_lag(record: Mapping[str, Any], lag_hours: float) -> Sequence[float]:
    """A staleness record's distances at one lag, whether its keys were written as 24 or 24.0."""
    stale = record["stale"]
    for key in (str(lag_hours), f"{lag_hours:g}"):
        if key in stale:
            return stale[key]
    raise ValueError(f"the record holds no distances at {lag_hours:g} h")


def _record(records: Iterable[Mapping[str, Any]], case: str) -> Mapping[str, Any]:
    for record in records:
        if record["case"] == case:
            return record
    raise ValueError(f"no record for circuit {case!r}")


# -------------------------------------------------------------------------------------------
# The hypotheses.
# -------------------------------------------------------------------------------------------


def h1_batches(compact: Compact, first: int, last: int) -> Verdict:
    """H1: T1/T2 and readout change in whole-family batches.

    A round compares two consecutive files of the period. For each of the two families: in at
    least 90% of the rounds where it changes, more than 75% of its components change. A family
    with fewer than ``MINIMUM_ROUNDS`` such rounds is not evaluable. H1 passes if every
    evaluable family passes, and is not evaluable if neither is.
    """
    views = family_views(compact)
    statistic, counted, outcomes = {}, {}, []
    for family in ("t1t2", "readout"):
        fraction = changed_components(views[family][first : last + 1]).mean(axis=1)
        when = fraction[fraction > 0.0]
        counted[f"{family} rounds changed"] = len(when)
        if len(when) < MINIMUM_ROUNDS:
            continue
        share = float((when > 0.75).mean())
        statistic[f"{family}: share of changed rounds above 75% of components"] = share
        outcomes.append(share >= 0.90)
    if not outcomes:
        return Verdict("H1", NOT_EVALUABLE, statistic, counted, f"fewer than {MINIMUM_ROUNDS} changed rounds")
    return Verdict("H1", PASSED if all(outcomes) else FAILED, statistic, counted)


def h2_front_loaded(records: Sequence[Mapping[str, Any]]) -> Verdict:
    """H2: for every pilot circuit the median distance at 24 h is at least 60% of that at 30 days."""
    statistic, counted, outcomes = {}, {}, []
    for record in records:
        times = len(record["evaluated"])
        counted[record["case"]] = times
        day, month = _median(_at_lag(record, 24.0)), _median(_at_lag(record, 720.0))
        if times < MINIMUM_TIMES or not month > 0.0:
            return Verdict("H2", NOT_EVALUABLE, statistic, counted, f"{record['case']}: too few times")
        statistic[record["case"]] = day / month
        outcomes.append(day >= 0.60 * month)
    return Verdict("H2", PASSED if all(outcomes) else FAILED, statistic, counted)


def _removal_verdict(
    name: str,
    records: Sequence[Mapping[str, Any]],
    cases: Sequence[str],
    family: str,
    compact: Compact,
    passes,
    *,
    stale_of,
    left_of,
) -> Verdict:
    """Shared by H3, H5 and H7: what refreshing ``family`` alone removes on each of ``cases``.

    Only evaluation times at which ``family`` changed on the circuit's qubits over the
    attribution lag count. Any circuit with fewer than ``MINIMUM_TIMES`` of them makes the
    hypothesis not evaluable; otherwise it passes if ``passes`` holds for every circuit.
    """
    statistic, counted, outcomes = {}, {}, []
    for case in cases:
        record = _record(records, case)
        positions = _times_where_changed(record, compact, [family], ATTRIBUTION_LAG_HOURS)
        counted[case] = len(positions)
        share = removed(stale_of(record), left_of(record), positions)
        if len(positions) < MINIMUM_TIMES or np.isnan(share):
            return Verdict(name, NOT_EVALUABLE, statistic, counted, f"{case}: {family} changed too rarely")
        statistic[case] = share
        outcomes.append(bool(passes(share)))
    return Verdict(name, PASSED if all(outcomes) else FAILED, statistic, counted)


def _staleness_stale(record: Mapping[str, Any]) -> Sequence[float]:
    return _at_lag(record, ATTRIBUTION_LAG_HOURS)


def h3_readout_on_shallow(records: Sequence[Mapping[str, Any]], compact: Compact) -> Verdict:
    """H3: on both 5-qubit GHZ circuits a readout refresh removes at least 70% of the 7-day distance."""
    return _removal_verdict(
        "H3",
        records,
        GHZ_CASES,
        "readout",
        compact,
        lambda share: share >= 0.70,
        stale_of=_staleness_stale,
        left_of=lambda r: r["refreshed"]["readout"],
    )


def h4_gate_error_overtakes(records: Sequence[Mapping[str, Any]], compact: Compact) -> Verdict:
    """H4: on QFT a gate-error refresh leaves less of the 7-day distance than a readout refresh.

    Counted over the evaluation times at which both families changed on the circuit's qubits.
    """
    record = _record(records, QFT_CASE)
    positions = _times_where_changed(record, compact, ["gate_error", "readout"], ATTRIBUTION_LAG_HOURS)
    counted = {QFT_CASE: len(positions)}
    if len(positions) < MINIMUM_TIMES:
        return Verdict("H4", NOT_EVALUABLE, {}, counted, "gate error and readout changed together too rarely")
    stale = _staleness_stale(record)
    statistic = {
        "removed by gate error": removed(stale, record["refreshed"]["gate_error"], positions),
        "removed by readout": removed(stale, record["refreshed"]["readout"], positions),
    }
    left_gate = _median(record["refreshed"]["gate_error"], positions)
    left_readout = _median(record["refreshed"]["readout"], positions)
    return Verdict("H4", PASSED if left_gate < left_readout else FAILED, statistic, counted)


def h5_t1t2_redundant(records: Sequence[Mapping[str, Any]], compact: Compact) -> Verdict:
    """H5: on every pilot circuit, none of which has a delay, a T1/T2 refresh removes at most 25%."""
    return _removal_verdict(
        "H5",
        records,
        [record["case"] for record in records],
        "t1t2",
        compact,
        lambda share: share <= 0.25,
        stale_of=_staleness_stale,
        left_of=lambda r: r["refreshed"]["t1t2"],
    )


def h7_t1t2_on_delays(sweep_records: Sequence[Mapping[str, Any]], compact: Compact) -> Verdict:
    """H7: on idle circuits that wait 20, 50 and 100 microseconds a T1/T2 refresh removes at least 50%."""
    return _removal_verdict(
        "H7",
        sweep_records,
        LONG_IDLE_CASES,
        "t1t2",
        compact,
        lambda share: share >= 0.50,
        stale_of=lambda r: r["measured"]["stale"],
        left_of=lambda r: r["measured"]["refreshed:t1t2"],
    )


def bound_agreement(sweep_records: Sequence[Mapping[str, Any]]) -> dict[str, float]:
    """The simulation-free bound against the measurement, over circuit-and-time pairs.

    ``exceeded`` counts measured distances above their bound by more than 1e-9, over every
    kind of old model. ``picks_best_single_refresh`` is the share of pairs in which the family
    with the largest one-old bound is the family whose refresh alone leaves the least distance;
    ties go to the first family in the order of ``FAMILIES``, as in ``scripts/sweep.py``.
    """
    exceeded = distances = pairs = hits = 0
    for record in sweep_records:
        for kind, measured in record["measured"].items():
            exceeded += int((np.asarray(measured) > np.asarray(record["bound"][kind]) + 1e-9).sum())
            distances += len(measured)
        for i in range(len(record["evaluated"])):
            bound = {f: record["bound"][f"alone:{f}"][i] for f in FAMILIES}
            left = {f: record["measured"][f"refreshed:{f}"][i] for f in FAMILIES}
            pairs += 1
            hits += max(bound, key=bound.get) == min(left, key=left.get)
    return {
        "exceeded": float(exceeded),
        "distances": float(distances),
        "pairs": float(pairs),
        "picks_best_single_refresh": hits / pairs if pairs else float("nan"),
    }


def h8_bound(sweep_records: Sequence[Mapping[str, Any]]) -> Verdict:
    """H8: the bound is never exceeded, and it names the best single refresh in at least 75% of pairs."""
    score = bound_agreement(sweep_records)
    counted = {"pairs": int(score["pairs"]), "distances": int(score["distances"])}
    statistic = {k: score[k] for k in ("exceeded", "picks_best_single_refresh")}
    if score["pairs"] < MINIMUM_PAIRS:
        return Verdict("H8", NOT_EVALUABLE, statistic, counted, f"fewer than {MINIMUM_PAIRS} pairs")
    passed = score["exceeded"] == 0 and score["picks_best_single_refresh"] >= 0.75
    return Verdict("H8", PASSED if passed else FAILED, statistic, counted)


def reading_shots(readings: npt.NDArray[np.float64]) -> int:
    """The grid a device's readings lie on, as a number of shots.

    The smallest power of two ``N`` from 1,024 to 65,536 for which at least 99% of the readings
    are multiples of ``1 / N``. Readings on that grid can come from ``N`` shots or from fewer,
    never from more, so ``N`` gives the smallest standard error the grid allows. Raises
    ``ValueError`` if no such ``N`` fits.
    """
    values = readings[np.isfinite(readings)]
    for shots in (1024, 2048, 4096, 8192, 16384, 32768, 65536):
        if len(values) and np.mean(np.abs(values * shots - np.round(values * shots)) < 1e-6) >= 0.99:
            return shots
    raise ValueError("the readings lie on no grid of 1/1024 to 1/65536")


def h9_changes_within_noise(
    compact: Compact, qubits: Sequence[int], first: int, last: int, shots: int | None = None
) -> Verdict:
    """H9: at least 40% of the readout changes over 7 days are within two standard errors.

    For every file of the period, each readout reading of ``qubits`` is set against the same
    reading in the newest file at least 168 hours older. Pairs where both are below 0.5 and
    differ are counted. The standard error is that of the difference of two binomial estimates
    from ``shots`` shots each. By default ``shots`` is 4,096, as in the exploratory figure, or
    more where the device's readings in the period lie on a finer grid
    (:func:`reading_shots`). It is never fewer: a reading from fewer shots has a larger
    standard error, so this choice can only understate how many changes are within the noise.
    """
    readings = compact.qubit[:, list(qubits), 2:4]
    if shots is None:
        shots = max(4096, reading_shots(readings[first : last + 1]))
    small = changed = 0
    for index in range(first, last + 1):
        old = older_index(compact, index, ATTRIBUTION_LAG_HOURS)
        if old < 0:
            continue
        a, b = readings[index], readings[old]
        with np.errstate(invalid="ignore"):
            moved = np.isfinite(a) & np.isfinite(b) & (a < 0.5) & (b < 0.5) & (a != b)
            error = np.sqrt((a * (1.0 - a) + b * (1.0 - b)) / shots)
            small += int((moved & (np.abs(a - b) < 2.0 * error)).sum())
        changed += int(moved.sum())
    counted = {"changed readings": changed, "shots": shots}
    if changed < MINIMUM_READINGS:
        return Verdict("H9", NOT_EVALUABLE, {}, counted, f"fewer than {MINIMUM_READINGS} changed readings")
    share = small / changed
    return Verdict(
        "H9", PASSED if share >= 0.40 else FAILED, {"share within two standard errors": share}, counted
    )


def across_devices(verdicts: Mapping[str, Verdict], reference: str = "ibm_fez") -> str:
    """One hypothesis over the devices: ``holds``, ``does not hold`` or ``undecided``.

    ``holds`` when it passed on every device where it was evaluable, on at least two devices,
    one of them other than ``reference``. ``does not hold`` when it failed on any device.
    ``undecided`` otherwise.
    """
    evaluable = {device: v for device, v in verdicts.items() if v.outcome != NOT_EVALUABLE}
    if any(v.outcome == FAILED for v in evaluable.values()):
        return "does not hold"
    if len(evaluable) >= 2 and any(device != reference for device in evaluable):
        return "holds"
    return "undecided"
