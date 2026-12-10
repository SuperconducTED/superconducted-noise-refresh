"""The rules that score the hypotheses, on constructed inputs and on the committed pilot output."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from noise_refresh.archive import Compact
from noise_refresh.confirm import (
    FAILED,
    GHZ_CASES,
    NOT_EVALUABLE,
    PASSED,
    SECONDARY,
    Verdict,
    across_devices,
    bound_agreement,
    eligible,
    family_changed,
    grid_indices,
    h1_batches,
    h2_front_loaded,
    h3_readout_on_shallow,
    h4_gate_error_overtakes,
    h5_t1t2_redundant,
    h7_t1t2_on_delays,
    h8_bound,
    h9_changes_within_noise,
    older_index,
    pilot_cases,
    reading_shots,
    removed,
    sweep_cases,
    usable_files,
    window,
)

RESULTS = Path(__file__).resolve().parents[1] / "results"
T0 = datetime(2026, 6, 1, tzinfo=UTC)


def _stamp(moment: datetime) -> str:
    return moment.strftime("%Y%m%dT%H%M%S%fZ")


def _compact(moments, qubits: int = 6, seed: int = 0, *, change: bool = True) -> Compact:
    """A device with ``qubits`` qubits on a line; every value is new in every file, or none is."""
    rng = np.random.default_rng(seed)
    files = len(moments)
    keys = tuple(("sx", (q,)) for q in range(qubits)) + tuple(("cz", (q, q + 1)) for q in range(qubits - 1))
    shape = (files if change else 1, qubits, 4)
    qubit = np.empty(shape)
    qubit[..., 0] = rng.uniform(100, 200, shape[:2])  # T1
    qubit[..., 1] = rng.uniform(50, 150, shape[:2])  # T2, always below 2 T1
    qubit[..., 2:] = rng.integers(20, 120, (*shape[:2], 2)) / 4096
    gate_error = rng.uniform(1e-4, 1e-2, (shape[0], len(keys)))
    if not change:
        qubit, gate_error = np.repeat(qubit, files, axis=0), np.repeat(gate_error, files, axis=0)
    return Compact(
        stamps=tuple(_stamp(m) for m in moments),
        qubit=qubit,
        gate_keys=keys,
        gate_error=gate_error,
        gate_length=np.full((files, len(keys)), 60.0),
    )


def _hourly(days: int, **kwargs) -> Compact:
    return _compact([T0 + timedelta(hours=h) for h in range(24 * days)], **kwargs)


# ---------------------------------------------------------------------------------------------
# Which evaluation times count.
# ---------------------------------------------------------------------------------------------


def test_the_window_is_after_the_cut_off_and_up_to_the_end() -> None:
    compact = _hourly(3)
    assert window(compact, T0 + timedelta(hours=10)) == (11, 71)  # the file at the cut-off is not in it
    assert window(compact, T0 + timedelta(hours=10, minutes=30), T0 + timedelta(hours=20)) == (11, 20)
    with pytest.raises(ValueError, match="no file"):
        window(compact, T0 + timedelta(days=9))
    with pytest.raises(ValueError, match="time zone"):
        window(compact, datetime(2026, 6, 1, 10))


def test_grid_times_are_noon_and_midnight_utc_inside_the_period() -> None:
    compact = _hourly(3)
    # After 10:00 on the first day: 12:00, then 00:00 and 12:00 of the two days that follow.
    assert grid_indices(compact, T0 + timedelta(hours=10)) == [12, 24, 36, 48, 60]
    assert grid_indices(compact, T0 + timedelta(hours=12)) == [24, 36, 48, 60]  # 12:00 is not after 12:00
    assert grid_indices(compact, T0 + timedelta(hours=10), T0 + timedelta(hours=36)) == [12, 24, 36]
    assert grid_indices(compact, T0 + timedelta(hours=10), hours=(6,)) == [30, 54]


def test_a_grid_time_takes_the_file_in_force_and_no_file_twice() -> None:
    # Files at 11:30 on day one and 13:00 on day two only.
    moments = [T0 + timedelta(hours=5), T0 + timedelta(hours=11.5), T0 + timedelta(hours=37)]
    compact = _compact(moments)
    # 12:00 day one -> the 11:30 file; 00:00 and 12:00 of day two -> still the 11:30 file, once.
    assert grid_indices(compact, T0 + timedelta(hours=6)) == [1]
    assert grid_indices(compact, T0 + timedelta(hours=6), T0 + timedelta(hours=48)) == [1, 2]


def test_files_with_an_unusable_qubit_are_left_out_with_the_reason() -> None:
    compact = _hourly(12)
    compact.qubit[100, 2, 1] = 2.5 * compact.qubit[100, 2, 0]  # T2 above 2 T1 in one file
    compact.qubit[200, 4, 0] = np.nan  # a qubit outside the chain
    good = usable_files(compact, (0, 1, 2, 3))
    assert not good[100] and good[200] and good.sum() == len(good) - 1

    assert older_index(compact, 268, 168.0) == 100
    assert older_index(compact, 50, 168.0) == -1
    compact.qubit[280, 0, 0] = np.nan  # and a chain qubit without T1 in a later file
    kept, left_out = eligible(compact, [50, 268, 270, 280], [24.0, 168.0], (0, 1, 2, 3))
    assert kept == [270]
    assert [(row["stamp"], row["reason"]) for row in left_out] == [
        (compact.stamps[50], "no calibration that old"),
        (compact.stamps[268], "a qubit without usable T1/T2"),  # the file 168 h older is the unusable one
        (compact.stamps[280], "a qubit without usable T1/T2"),  # the file itself is
    ]


def test_a_family_changed_means_on_the_circuit_s_own_qubits_and_gates() -> None:
    compact = _hourly(2, change=False)
    assert not any(family_changed(compact, 30, 6, (0, 1, 2), f) for f in ("t1t2", "readout", "gate_error"))
    compact.qubit[30, 1, 2] += 1 / 4096  # one readout value on the chain
    compact.qubit[30, 5, 0] += 1.0  # T1 of a qubit off the chain
    compact.gate_error[30, list(compact.gate_keys).index(("cz", (2, 3)))] += 1e-3  # a gate leaving the chain
    assert family_changed(compact, 30, 6, (0, 1, 2), "readout")
    assert not family_changed(compact, 30, 6, (0, 1, 2), "t1t2")
    assert not family_changed(compact, 30, 6, (0, 1, 2), "gate_error")
    assert family_changed(compact, 30, 6, (0, 1, 2, 3), "gate_error")
    compact.gate_error[30, 0], compact.gate_error[6, 0] = np.nan, np.nan  # missing in both: no change
    assert not family_changed(compact, 30, 6, (0, 1, 2), "gate_error")
    with pytest.raises(ValueError, match="unknown family"):
        family_changed(compact, 30, 6, (0, 1), "gate_length")


def test_removed_is_one_minus_a_ratio_of_medians() -> None:
    stale, left = [0.02, 0.04, 0.06], [0.01, 0.01, 0.03]
    assert removed(stale, left) == pytest.approx(1 - 0.01 / 0.04)
    assert removed(stale, left, positions=[0, 2]) == pytest.approx(1 - 0.02 / 0.04)
    assert np.isnan(removed([0.0, 0.0], [0.0, 0.0]))


def test_the_circuits_are_the_ones_the_scripts_build() -> None:
    edges = [(q, q + 1) for q in range(70)]
    pilot = pilot_cases(edges)
    assert [c.label for c in pilot][:2] == list(GHZ_CASES)
    # On a line the first path from qubit 60 runs towards its lower neighbour.
    assert pilot[0].chain == (0, 1, 2, 3, 4) and pilot[1].chain == (60, 59, 58, 57, 56)
    sweep = sweep_cases(edges)
    assert [len(group) for group in sweep.values()] == [6, 7, 5, 5]
    committed = json.loads((RESULTS / "stage5" / "sweep.json").read_text(encoding="utf-8"))
    assert {n: [c.label for c in g] for n, g in sweep.items()} == committed["groups"]


# ---------------------------------------------------------------------------------------------
# The hypotheses, on the committed exploratory output. These are regression checks of the
# rules against numbers already published in the repository, not results.
# ---------------------------------------------------------------------------------------------


def _pilot() -> list[dict]:
    return json.loads((RESULTS / "pilot" / "staleness.json").read_text(encoding="utf-8"))["records"]


def _sweep() -> list[dict]:
    return json.loads((RESULTS / "stage5" / "sweep.json").read_text(encoding="utf-8"))["records"]


def _compact_for(records: list[dict], *, change: bool) -> Compact:
    """A device whose files are the records' evaluation times and the times 168 h before them."""
    stamps = {s for r in records for s in r["evaluated"]}
    moments = {datetime.strptime(s, "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC) for s in stamps}
    moments |= {m - timedelta(hours=168) for m in moments}
    return _compact(sorted(moments), qubits=70, change=change)


def test_the_bound_s_score_is_the_one_the_sweep_printed() -> None:
    committed = json.loads((RESULTS / "stage5" / "sweep.json").read_text(encoding="utf-8"))["score"]
    score = bound_agreement(_sweep())
    assert score["exceeded"] == committed["bound_exceeded"] == 0
    assert score["distances"] == committed["distances"] == 3864
    assert score["pairs"] == committed["agreement"]["all"]["pairs"] == 552
    assert score["picks_best_single_refresh"] == pytest.approx(
        committed["agreement"]["all"]["picks_best_single_refresh"]
    )
    verdict = h8_bound(_sweep())
    assert verdict.outcome == PASSED and verdict.counted["pairs"] == 552
    assert h8_bound(_sweep()[:2]).outcome == NOT_EVALUABLE  # 48 pairs


def test_h2_on_the_pilot_gives_the_pilot_s_70_to_86_percent() -> None:
    verdict = h2_front_loaded(_pilot())
    assert verdict.outcome == PASSED
    assert min(verdict.statistic.values()) == pytest.approx(0.70, abs=0.01)
    assert max(verdict.statistic.values()) == pytest.approx(0.86, abs=0.01)
    assert set(verdict.counted.values()) == {24}
    short = [{**r, "evaluated": r["evaluated"][:19]} for r in _pilot()]
    assert h2_front_loaded(short).outcome == NOT_EVALUABLE


def test_h3_to_h5_on_the_pilot_give_the_pilot_s_values() -> None:
    records, compact = _pilot(), _compact_for(_pilot(), change=True)
    h3 = h3_readout_on_shallow(records, compact)
    assert h3.outcome == PASSED
    assert sorted(h3.statistic.values()) == pytest.approx([0.89, 0.96], abs=0.01)
    h4 = h4_gate_error_overtakes(records, compact)
    assert h4.outcome == PASSED
    assert h4.statistic["removed by gate error"] == pytest.approx(0.48, abs=0.01)
    assert h4.statistic["removed by readout"] == pytest.approx(0.29, abs=0.01)
    h5 = h5_t1t2_redundant(records, compact)
    assert h5.outcome == PASSED and max(h5.statistic.values()) == pytest.approx(0.14, abs=0.01)


def test_a_family_that_never_changed_makes_its_hypotheses_not_evaluable() -> None:
    records, quiet = _pilot(), _compact_for(_pilot(), change=False)
    for verdict in (
        h3_readout_on_shallow(records, quiet),
        h4_gate_error_overtakes(records, quiet),
        h5_t1t2_redundant(records, quiet),
    ):
        assert verdict.outcome == NOT_EVALUABLE
        assert set(verdict.counted.values()) == {0}


def test_a_hypothesis_fails_when_its_rule_is_not_met() -> None:
    records, compact = _pilot(), _compact_for(_pilot(), change=True)
    # A readout refresh that leaves the whole distance removes nothing.
    stubborn = [{**r, "refreshed": {**r["refreshed"], "readout": r["stale"]["168"]}} for r in records]
    assert h3_readout_on_shallow(stubborn, compact).outcome == FAILED
    assert h4_gate_error_overtakes(stubborn, compact).outcome == PASSED
    # A T1/T2 refresh that removes everything is far above 25%.
    helpful = [{**r, "refreshed": {**r["refreshed"], "t1t2": [0.0] * len(r["evaluated"])}} for r in records]
    assert h5_t1t2_redundant(helpful, compact).outcome == FAILED


def test_h7_on_the_sweep_gives_the_share_t1t2_removes_on_long_waits() -> None:
    records, compact = _sweep(), _compact_for(_sweep(), change=True)
    verdict = h7_t1t2_on_delays(records, compact)
    assert verdict.outcome == PASSED
    # 0.0855 -> 0.0108 at 20 microseconds and 0.2108 -> 0.0098 at 100, in results/stage5/README.md.
    assert verdict.statistic["idle, 5 qubits, 20 us delay"] == pytest.approx(1 - 0.0108 / 0.0855, abs=0.005)
    assert verdict.statistic["idle, 5 qubits, 100 us delay"] == pytest.approx(1 - 0.0098 / 0.2108, abs=0.005)
    assert h7_t1t2_on_delays(records, _compact_for(records, change=False)).outcome == NOT_EVALUABLE


def test_h1_tells_whole_family_batches_from_scattered_changes() -> None:
    batches = _hourly(4, change=False)
    for file in range(3, 96, 3):  # every third hour, every qubit's readout and T1 are new
        batches.qubit[file:, :, 2] += 1 / 4096
        batches.qubit[file:, :, 0] += 1.0
    assert h1_batches(batches, 0, 95).outcome == PASSED

    scattered = _hourly(4, change=False)
    for file in range(3, 96, 3):  # one qubit at a time
        scattered.qubit[file:, file % 6, 2] += 1 / 4096
        scattered.qubit[file:, file % 6, 0] += 1.0
    verdict = h1_batches(scattered, 0, 95)
    assert verdict.outcome == FAILED
    assert verdict.counted == {"t1t2 rounds changed": 31, "readout rounds changed": 31}

    # Readout in batches, T1/T2 never: the family that never changed is left out of the verdict.
    mixed = _hourly(4, change=False)
    for file in range(3, 96, 3):
        mixed.qubit[file:, :, 2] += 1 / 4096
    verdict = h1_batches(mixed, 0, 95)
    assert verdict.outcome == PASSED and verdict.counted["t1t2 rounds changed"] == 0
    assert h1_batches(_hourly(4, change=False), 0, 95).outcome == NOT_EVALUABLE
    assert h1_batches(batches, 0, 30).outcome == NOT_EVALUABLE  # ten rounds are too few


def test_readings_lie_on_the_grid_of_their_shots() -> None:
    rng = np.random.default_rng(3)
    assert reading_shots(rng.integers(0, 4096, 500) / 4096) == 4096
    assert reading_shots(rng.integers(0, 1024, 500) / 1024) == 1024
    assert reading_shots(rng.integers(0, 8192, 500) / 8192) == 8192
    with pytest.raises(ValueError, match="no grid"):
        reading_shots(rng.uniform(0, 1, 500))


def test_h9_counts_the_changes_that_two_estimates_of_one_value_would_show() -> None:
    rng = np.random.default_rng(4)
    still = _hourly(14, change=False)
    # A new 4,096-shot estimate of the same probability every six hours: noise and nothing else.
    for file in range(0, 24 * 14, 6):
        still.qubit[file : file + 6, :, 2:] = rng.binomial(4096, 0.012, (6, 2)) / 4096
    verdict = h9_changes_within_noise(still, range(6), 0, 24 * 14 - 1)
    assert verdict.outcome == PASSED
    assert verdict.statistic["share within two standard errors"] > 0.9
    assert verdict.counted["shots"] == 4096

    moving = _hourly(14, change=False)
    for file in range(0, 24 * 14, 6):  # every reading somewhere else each time
        moving.qubit[file : file + 6, :, 2:] = rng.integers(20, 400, (6, 2)) / 4096
    assert h9_changes_within_noise(moving, range(6), 0, 24 * 14 - 1).outcome == FAILED
    # Fewer changed readings than the minimum: only the last hours have a file 168 h older.
    assert h9_changes_within_noise(still, range(6), 0, 24 * 7 + 5).outcome == NOT_EVALUABLE
    # A coarser grid never lowers the shot count below 4,096.
    coarse = _hourly(14, change=False)
    for file in range(0, 24 * 14, 6):
        coarse.qubit[file : file + 6, :, 2:] = rng.binomial(1024, 0.012, (6, 2)) / 1024
    assert h9_changes_within_noise(coarse, range(6), 0, 24 * 14 - 1).counted["shots"] == 4096


def test_a_hypothesis_holds_across_devices_only_beyond_the_first_one() -> None:
    passed, failed, absent = (Verdict("H3", outcome) for outcome in (PASSED, FAILED, NOT_EVALUABLE))
    assert across_devices({"ibm_fez": passed, "ibm_marrakesh": passed, "ibm_torino": absent}) == "holds"
    assert across_devices({"ibm_fez": passed, "ibm_marrakesh": failed}) == "does not hold"
    assert across_devices({"ibm_fez": passed, "ibm_marrakesh": absent}) == "undecided"
    assert across_devices({"ibm_fez": absent, "ibm_marrakesh": passed, "ibm_torino": passed}) == "holds"
    assert across_devices({"ibm_fez": absent, "ibm_marrakesh": passed}) == "undecided"


def test_h2_and_h4_are_secondary_and_scored_like_the_others() -> None:
    assert frozenset({"H2", "H4"}) == SECONDARY
    names = ("H1", "H2", "H3", "H4", "H5", "H7", "H8", "H9")
    assert [name for name in names if Verdict(name, PASSED).standing == "secondary"] == ["H2", "H4"]
    # The standing travels with the verdict into the result file, and changes nothing else.
    verdict = h2_front_loaded(_pilot())
    assert verdict.outcome == PASSED and verdict.as_dict()["standing"] == "secondary"
    assert h8_bound(_sweep()).as_dict()["standing"] == "primary"
