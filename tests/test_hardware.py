"""The scoring of readout calibrations against device counts, on constructed inputs."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import numpy as np
import pytest
from qiskit_aer import AerSimulator

from noise_refresh.circuits import ghz, place
from noise_refresh.hardware import (
    READOUT_FIELDS,
    VERDICTS,
    Share,
    confirmed_share,
    contrast,
    document_readings,
    fingerprint,
    ghz_circuit,
    marginal_ones,
    measured_assignment,
    prepared_values_read,
    primary_outcome,
    reading_change,
    readings_at,
    readout_circuits,
    sums_by_day,
    symmetric_offset,
    to_utc,
    usable,
    utc_days,
    verdict,
)


def test_the_two_circuits_measure_the_named_qubits_in_order() -> None:
    qubits = (5, 1, 7)
    zeros, ones = readout_circuits(qubits, device_qubits=9)
    assert zeros.num_qubits == ones.num_qubits == 9
    assert zeros.count_ops() == {"measure": 3}
    assert ones.count_ops() == {"x": 3, "measure": 3}
    flipped = [ones.find_bit(i.qubits[0]).index for i in ones.data if i.operation.name == "x"]
    assert sorted(flipped) == [1, 5, 7]
    measured = [
        (zeros.find_bit(i.qubits[0]).index, zeros.find_bit(i.clbits[0]).index)
        for i in zeros.data
        if i.operation.name == "measure"
    ]
    assert measured == [(5, 0), (1, 1), (7, 2)]
    with pytest.raises(ValueError, match="distinct"):
        readout_circuits((1, 1), device_qubits=9)
    with pytest.raises(ValueError, match="below 9"):
        readout_circuits((1, 9), device_qubits=9)


def test_ideal_counts_of_the_two_circuits_give_no_assignment_error() -> None:
    # End to end without noise: circuits, simulator, bit order, measured assignment.
    zeros, ones = readout_circuits((5, 1, 7), device_qubits=9)
    counts = AerSimulator().run([zeros, ones], shots=200).result().get_counts()
    assert counts == [{"000": 200}, {"111": 200}]
    assert np.array_equal(measured_assignment(counts[0], counts[1], 3), np.zeros((3, 2)))
    assert prepared_values_read(counts[0], counts[1], 3)


def test_the_validity_check_catches_a_qubit_that_was_not_flipped() -> None:
    zeros = {"000": 100}
    assert prepared_values_read(zeros, {"111": 95, "110": 5}, 3)
    # Bit 1 reads 0 in every shot of the circuit that should have flipped it.
    assert not prepared_values_read(zeros, {"101": 100}, 3)
    # A circuit that leaves qubits in 0 and reads mostly 1 fails too.
    assert not prepared_values_read({"001": 60, "000": 40}, {"111": 100}, 3)


def test_marginals_follow_qiskit_bit_order() -> None:
    # Bit 0 is the rightmost character: "001" has bit 0 set.
    ones = marginal_ones({"001": 30, "100": 10, "000": 60}, 3)
    assert ones.tolist() == [0.3, 0.0, 0.1]
    with pytest.raises(ValueError, match="does not have 3 bits"):
        marginal_ones({"01": 1}, 3)
    with pytest.raises(ValueError, match="no shots"):
        marginal_ones({}, 3)


def test_measured_assignment_reads_each_direction_from_its_circuit() -> None:
    zeros = {"00": 90, "01": 10}  # qubit 0 reads 1 in 10% of the shots that prepared 0
    ones = {"11": 80, "01": 20}  # qubit 1 reads 0 in 20% of the shots that prepared 1
    measured = measured_assignment(zeros, ones, 2)
    # [qubit, (read 0 after 1, read 1 after 0)]
    assert np.allclose(measured, [[0.0, 0.1], [0.2, 0.0]])


def test_usable_drops_missing_and_broken_readings() -> None:
    newest = np.array([0.01, np.nan, 0.02, 0.5])
    old = np.array([0.02, 0.01, 0.9, 0.01])
    assert usable(newest, old).tolist() == [True, False, False, False]


def test_squared_contrast_is_the_change_squared_plus_a_cross_term() -> None:
    rng = np.random.default_rng(1)
    measured, newest, old = rng.uniform(0, 0.1, size=(3, 40))
    d, e = newest - old, measured - newest
    assert np.allclose(contrast(measured, newest, old), d**2 + 2 * d * e)


@pytest.mark.parametrize("loss", ["squared", "absolute"])
def test_share_is_one_at_the_newest_reading_and_minus_one_at_the_old(loss: str) -> None:
    rng = np.random.default_rng(2)
    newest, old = rng.uniform(0, 0.1, size=(2, 6, 10, 2))
    change = reading_change(newest, old, loss).sum()
    assert contrast(newest, newest, old, loss).sum() == pytest.approx(change)
    assert contrast(old, newest, old, loss).sum() == pytest.approx(-change)


def test_a_constant_offset_hides_the_change_from_the_absolute_loss_only() -> None:
    # Four runs on one qubit and direction. The newest reading is the device up to an offset
    # of 0.02, and the old reading lies 0.005 above or below the newest equally often.
    newest = np.full((4, 1, 1), 0.010)
    old = newest + np.array([0.005, -0.005, 0.005, -0.005]).reshape(4, 1, 1)
    measured = newest + 0.02
    mask = usable(newest, old)

    squared = contrast(measured, newest, old, "squared").sum() / reading_change(newest, old, "squared").sum()
    absolute = (
        contrast(measured, newest, old, "absolute").sum() / reading_change(newest, old, "absolute").sum()
    )
    assert squared == pytest.approx(1.0)
    assert absolute == pytest.approx(0.0)

    offset = symmetric_offset(measured, newest, old, mask)
    assert offset == pytest.approx(0.02)
    corrected = contrast(measured - offset, newest, old, "absolute").sum()
    assert corrected / reading_change(newest, old, "absolute").sum() == pytest.approx(1.0)


def test_symmetric_offset_ignores_masked_runs_and_is_zero_without_any() -> None:
    newest = np.array([[[0.01, 0.01]], [[0.01, 0.01]], [[0.01, 0.9]]])
    old = np.full((3, 1, 2), 0.01)
    measured = newest + np.array([0.004, 0.006, 0.3]).reshape(3, 1, 1)
    mask = usable(newest, old)
    mask[:, 0, 1] = False
    offset = symmetric_offset(measured, newest, old, mask)
    assert offset[0, 0] == pytest.approx(0.006)  # the median of 0.004, 0.006 and 0.3
    assert offset[0, 1] == 0.0


def test_sums_by_day_keep_runs_of_a_day_together() -> None:
    values = np.arange(12, dtype=float).reshape(4, 3)
    mask = np.ones((4, 3), dtype=bool)
    mask[1, 0] = False
    day = np.array([0, 0, 2, 2])
    # Day 0: 0+1+2 and 4+5; day 1: no run; day 2: 6+7+8 and 9+10+11.
    assert sums_by_day(values, mask, day, 3).tolist() == [12.0, 0.0, 51.0]


@pytest.mark.parametrize("statistic", ["pooled", "typical"])
def test_confirmed_share_and_its_interval(statistic: str) -> None:
    change = np.array([1.0, 2.0, 1.5, 0.5, 1.0, 2.0, 1.0, 1.0])
    same = confirmed_share(0.6 * change, change, statistic=statistic, resamples=500, seed=4)
    # Every day confirms the same share, so every resample does too.
    assert (same.estimate, same.low, same.high) == pytest.approx((0.6, 0.6, 0.6))
    assert same.days == 8

    contrasts = change * np.random.default_rng(5).normal(0.6, 0.3, size=8)
    noisy = confirmed_share(contrasts, change, statistic=statistic, resamples=2000, seed=4)
    assert noisy.low < noisy.estimate < noisy.high
    # The interval depends on the seed, not on the moment it is computed.
    assert noisy == confirmed_share(contrasts, change, statistic=statistic, resamples=2000, seed=4)

    with pytest.raises(ValueError, match="never changed"):
        confirmed_share(np.zeros(3), np.zeros(3), statistic=statistic)


def test_one_day_decides_the_pooled_share_and_not_the_typical_one() -> None:
    # Nine days confirm nothing; on the tenth the readings jump and the device follows.
    change = np.array([1.0] * 9 + [100.0])
    contrasts = np.array([0.0] * 9 + [100.0])
    assert confirmed_share(contrasts, change, statistic="pooled", resamples=200).estimate == pytest.approx(
        100 / 109
    )
    assert confirmed_share(contrasts, change, statistic="typical", resamples=200).estimate == 0.0
    # A day on which nothing changed has no ratio and is left out.
    padded = confirmed_share(
        np.append(contrasts, 0.0), np.append(change, 0.0), statistic="typical", resamples=200
    )
    assert padded.days == 10
    with pytest.raises(ValueError, match="statistic must be"):
        confirmed_share(contrasts, change, statistic="mean")


def test_the_three_verdicts() -> None:
    assert verdict(Share(0.6, 0.2, 0.9, 20), margin=0.25) == VERDICTS[0]
    assert verdict(Share(0.1, 0.05, 0.2, 20), margin=0.25) == VERDICTS[0]  # small, and still above 0
    assert verdict(Share(0.05, -0.1, 0.2, 20), margin=0.25) == VERDICTS[1]
    assert verdict(Share(0.2, -0.1, 0.6, 20), margin=0.25) == VERDICTS[2]


# ---------------------------------------------------------------------------------------------
# Which reading belongs to a run, which day a run belongs to, and the registered outcome.
# ---------------------------------------------------------------------------------------------


def _times(*texts: str) -> np.ndarray:
    return to_utc(texts)


def _series(dated: list[tuple[str, float]]) -> tuple[np.ndarray, np.ndarray]:
    """One qubit and one field: each document's calibration date and value."""
    calibrated = to_utc([d for d, _ in dated]).reshape(-1, 1, 1)
    value = np.array([v for _, v in dated], dtype=float).reshape(-1, 1, 1)
    return calibrated, value


def test_times_are_placed_in_utc_whatever_offset_they_are_written_with() -> None:
    same = to_utc(
        [
            "2026-12-15T09:00:00+03:00",
            "2026-12-15T06:00:00Z",
            "2026-12-15 06:00:00+00:00",  # how json writes a datetime with default=str
            datetime(2026, 12, 15, 6, tzinfo=UTC),
            datetime(2026, 12, 15, 1, tzinfo=timezone(timedelta(hours=-5))),
        ]
    )
    assert same.dtype == np.dtype("datetime64[us]")
    assert (same == np.datetime64("2026-12-15T06:00:00", "us")).all()
    assert np.isnat(to_utc([None])).all()
    # Microseconds survive, so two calibrations a moment apart stay in order.
    assert to_utc(["2026-12-15T06:00:00.000001Z"])[0] - same[0] == np.timedelta64(1, "us")
    with pytest.raises(ValueError, match="time zone"):
        to_utc(["2026-12-15T06:00:00"])
    with pytest.raises(ValueError, match="time zone"):
        to_utc([datetime(2026, 12, 15, 6)])


def test_readings_are_read_from_documents_with_their_own_dates() -> None:
    def entry(name: str, value: float | None, date: str) -> dict:
        return {"name": name, "value": value, "date": date, "unit": ""}

    filler = [entry("T1", 150.0, "2026-12-01T00:00:00Z")]
    first = {
        "qubits": [
            filler,
            [
                *filler,
                entry("prob_meas0_prep1", 0.02, "2026-12-14T23:30:00+03:00"),
                entry("prob_meas1_prep0", 0.01, "2026-12-14T20:31:00Z"),
            ],
            [entry("prob_meas0_prep1", None, "2026-12-14T20:30:00Z")],
        ]
    }
    second = {"qubits": [filler, [entry("prob_meas1_prep0", 0.03, "2026-12-15T02:00:00Z")], filler]}
    calibrated, value = document_readings([first, second], qubits=(1, 2))
    assert calibrated.shape == value.shape == (2, 2, 2)
    assert READOUT_FIELDS == ("prob_meas0_prep1", "prob_meas1_prep0")
    assert value[0, 0].tolist() == [0.02, 0.01]
    assert calibrated[0, 0, 0] == np.datetime64("2026-12-14T20:30:00", "us")
    assert calibrated[0, 0, 1] == np.datetime64("2026-12-14T20:31:00", "us")
    # A field a document does not carry, or carries without a value, is missing.
    assert np.isnan(value[0, 1]).all() and np.isnat(calibrated[0, 1]).all()
    assert np.isnan(value[1, 0, 0]) and value[1, 0, 1] == 0.03
    assert np.isnan(value[1, 1]).all()


def test_the_newest_reading_is_the_latest_one_calibrated_before_the_run() -> None:
    calibrated, value = _series(
        [
            ("2026-12-01T00:00:00Z", 0.010),
            ("2026-12-08T00:00:00Z", 0.020),
            ("2026-12-08T00:00:00Z", 0.020),  # the same reading, in a later document
            ("2026-12-10T12:00:00Z", 0.030),
        ]
    )
    runs = _times(
        "2026-11-30T00:00:00Z",  # before any reading
        "2026-12-08T00:00:00Z",  # at the very moment of a calibration: not yet before it
        "2026-12-08T00:00:01Z",
        "2026-12-10T12:00:00.000001Z",
    )
    newest = readings_at(calibrated, value, runs)
    assert newest.value.shape == (4, 1, 1)
    assert np.isnan(newest.value[0, 0, 0]) and np.isnat(newest.calibrated[0, 0, 0])
    assert newest.value[1:, 0, 0].tolist() == [0.010, 0.020, 0.030]
    assert newest.calibrated[2, 0, 0] == np.datetime64("2026-12-08T00:00:00", "us")
    assert newest.conflicts == 0


def test_the_old_reading_was_calibrated_at_least_the_lag_before_the_run() -> None:
    calibrated, value = _series(
        [
            ("2026-12-01T00:00:00Z", 0.010),
            ("2026-12-08T00:00:00Z", 0.020),
            ("2026-12-14T00:00:00Z", 0.030),
        ]
    )
    runs = _times(
        "2026-12-14T23:59:59Z",  # 168 h earlier is one second short of the second reading
        "2026-12-15T00:00:00Z",  # exactly 168 h after it: at least the lag, so it qualifies
        "2026-12-07T23:00:00Z",  # 168 h earlier is before every reading
    )
    old = readings_at(calibrated, value, runs, lag_hours=168.0)
    assert old.value[:2, 0, 0].tolist() == [0.010, 0.020]
    assert np.isnan(old.value[2, 0, 0])
    with pytest.raises(ValueError, match="negative"):
        readings_at(calibrated, value, runs, lag_hours=-1.0)
    with pytest.raises(ValueError, match="started executing"):
        readings_at(calibrated, value, to_utc([None]))
    with pytest.raises(ValueError, match="shaped"):
        readings_at(calibrated[:, 0], value[:, 0], runs)


def test_age_is_counted_from_the_calibration_date_and_not_from_the_document() -> None:
    # The documents arrive out of order, and the last one stored carries the oldest reading.
    calibrated, value = _series(
        [
            ("2026-12-10T00:00:00Z", 0.030),
            ("2026-12-12T00:00:00Z", 0.040),
            ("2026-12-02T00:00:00Z", 0.010),
        ]
    )
    run = _times("2026-12-13T00:00:00Z")
    assert readings_at(calibrated, value, run).value[0, 0, 0] == 0.040
    assert readings_at(calibrated, value, run, lag_hours=24.0).value[0, 0, 0] == 0.040
    assert readings_at(calibrated, value, run, lag_hours=24.1).value[0, 0, 0] == 0.030
    assert readings_at(calibrated, value, run, lag_hours=168.0).value[0, 0, 0] == 0.010


def test_one_date_with_two_values_keeps_the_first_and_is_counted() -> None:
    calibrated, value = _series(
        [
            ("2026-12-08T00:00:00Z", 0.020),
            ("2026-12-01T00:00:00Z", 0.010),
            ("2026-12-08T00:00:00Z", 0.025),
        ]
    )
    runs = _times("2026-12-05T00:00:00Z", "2026-12-09T00:00:00Z", "2026-12-10T00:00:00Z")
    found = readings_at(calibrated, value, runs)
    assert found.value[:, 0, 0].tolist() == [0.010, 0.020, 0.020]
    assert found.conflicts == 2  # the two runs that chose the date with two values


def test_a_run_belongs_to_the_utc_day_it_started_executing_on() -> None:
    runs = _times(
        "2026-12-15T23:59:59Z",
        "2026-12-16T00:00:00Z",
        "2026-12-17T01:30:00+03:00",  # 22:30 UTC on the 16th
        "2026-12-19T06:00:00Z",
    )
    day, days = utc_days(runs)
    assert day.tolist() == [0, 1, 1, 4]
    assert days == 5  # the days without a run are counted
    # The earliest run sets day 0, wherever it stands in the list.
    assert utc_days(runs[::-1])[0].tolist() == [4, 1, 1, 0]
    with pytest.raises(ValueError, match="started executing"):
        utc_days(to_utc([]))


def _device_series(days: int, seed: int = 7) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Two runs a day on ten qubits: readings that change, and a device at the newest one."""
    rng = np.random.default_rng(seed)
    runs = 2 * days
    newest = rng.uniform(0.005, 0.03, size=(runs, 10, 2))
    old = newest + rng.normal(0.0, 0.004, size=newest.shape)
    measured = rng.binomial(16384, newest) / 16384
    return measured, newest, np.clip(old, 0.0, 0.4), np.repeat(np.arange(days), 2)


def test_the_primary_outcome_is_the_composition_the_sizing_used() -> None:
    measured, newest, old, day = _device_series(21)
    newest[3, 4, 1] = 0.6  # an unusable reading
    old[5, 0, 0] = np.nan  # a missing one
    outcome = primary_outcome(measured, newest, old, day, 21, margin=0.25, resamples=2000, seed=0)

    mask = usable(newest, old)
    offset = symmetric_offset(measured, newest, old, mask)
    top = sums_by_day(contrast(measured - offset, newest, old, "absolute"), mask, day, 21)
    bottom = sums_by_day(reading_change(newest, old, "absolute"), mask, day, 21)
    by_hand = confirmed_share(top, bottom, statistic="typical", resamples=2000, seed=0)

    assert outcome.share == by_hand
    assert outcome.share.estimate == pytest.approx(float(np.median(top / bottom)))
    assert outcome.share.days == 21
    assert (outcome.usable, outcome.left_out) == (42 * 20 - 2, 2)
    assert np.array_equal(outcome.offset, offset)
    # A device at the newest reading is called better; the share stays below 1 by shot noise.
    assert outcome.verdict == VERDICTS[0]
    assert 0.5 < outcome.share.estimate < 1.0


def test_fewer_than_fourteen_days_with_a_share_is_inconclusive_by_rule() -> None:
    measured, newest, old, day = _device_series(13)
    short = primary_outcome(measured, newest, old, day, 13, margin=0.25, resamples=500)
    assert short.share.low > 0.0  # the interval alone would say "better"
    assert short.share.days == 13
    assert short.verdict == VERDICTS[2]

    # Twenty days of runs, of which only thirteen saw a reading change.
    measured, newest, old, day = _device_series(20)
    old[day >= 13] = newest[day >= 13]
    few = primary_outcome(measured, newest, old, day, 20, margin=0.25, resamples=500)
    assert few.share.days == 13 and few.verdict == VERDICTS[2]

    # The rule is about days, not about the outcome: fourteen are enough.
    measured, newest, old, day = _device_series(14)
    assert primary_outcome(measured, newest, old, day, 14, margin=0.25, resamples=500).verdict == VERDICTS[0]


def test_readings_that_never_change_give_no_share_and_no_verdict() -> None:
    measured, newest, _, day = _device_series(21)
    outcome = primary_outcome(measured, newest, newest.copy(), day, 21, margin=0.25)
    assert outcome.share is None
    assert outcome.verdict == VERDICTS[2]
    with pytest.raises(ValueError, match="shaped"):
        primary_outcome(measured[0], newest[0], newest[0], day, 21, margin=0.25)
    with pytest.raises(ValueError, match="one day per run"):
        primary_outcome(measured, newest, newest, day[:-1], 21, margin=0.25)


def test_from_documents_and_run_times_to_the_outcome() -> None:
    # One qubit, one direction, a new reading every day at noon for 30 days. The device sits at
    # the reading in force, and a run at 18:00 UTC measures it without error.
    start = datetime(2026, 12, 1, 12, tzinfo=UTC)
    levels = 0.01 + 0.004 * (np.arange(30) % 2)
    documents = [
        {
            "qubits": [
                [
                    {"name": "prob_meas0_prep1", "value": float(level), "date": start + timedelta(days=i)},
                    {"name": "prob_meas1_prep0", "value": 0.004, "date": start},
                ]
            ]
        }
        for i, level in enumerate(levels)
    ]
    calibrated, value = document_readings(documents, qubits=(0,))
    runs = to_utc([start + timedelta(days=i, hours=6) for i in range(8, 30)])
    newest = readings_at(calibrated, value, runs)
    old = readings_at(calibrated, value, runs, lag_hours=168.0)
    assert newest.value[:, 0, 0].tolist() == levels[8:30].tolist()
    assert old.value[:, 0, 0].tolist() == levels[1:23].tolist()
    # The second field never changes: it is usable and adds nothing to either sum.
    assert (old.value[:, 0, 1] == 0.004).all()

    day, days = utc_days(runs)
    outcome = primary_outcome(newest.value, newest.value, old.value, day, days, margin=0.25, resamples=500)
    assert days == 22
    # Seven days apart in a two-day cycle: the reading always differs, up and down equally
    # often, so the symmetric offset is zero and every day confirms the whole change.
    assert outcome.share.days == 22
    assert outcome.offset[0, 0] == pytest.approx(0.0)
    assert (outcome.share.estimate, outcome.share.low, outcome.share.high) == pytest.approx((1.0, 1.0, 1.0))
    assert outcome.verdict == VERDICTS[0]


def test_the_offset_absorbs_a_change_that_keeps_one_sign_through_the_series() -> None:
    # A limit of the score, stated as a test so that nobody has to find it twice. One qubit
    # whose newest reading stands 1/128 above the old one in every run, and a device exactly at
    # the newest reading. A constant gap between readings looks like a constant offset of the
    # measurement: half of it is removed, and what is left favours neither reading. The values
    # are binary fractions, so the arithmetic is exact.
    runs = 42
    newest = np.full((runs, 1, 1), 1 / 64)
    old = np.full((runs, 1, 1), 1 / 128)
    day = np.repeat(np.arange(21), 2)
    outcome = primary_outcome(newest.copy(), newest, old, day, 21, margin=0.25, resamples=200)
    assert outcome.offset[0, 0] == 1 / 256
    assert outcome.share.estimate == pytest.approx(0.0)
    assert outcome.verdict == VERDICTS[1]  # "no advantage", for a device that sits at the newest reading


# ---------------------------------------------------------------------------------------------
# The GHZ circuit sent beside the two readout circuits.
# ---------------------------------------------------------------------------------------------


def _instructions(circuit) -> list[tuple]:
    return [
        (
            i.operation.name,
            tuple(circuit.find_bit(q).index for q in i.qubits),
            tuple(round(float(p), 12) for p in i.operation.params),
        )
        for i in circuit.data
    ]


def test_the_ghz_circuit_is_the_one_the_study_simulates() -> None:
    chain, device = (0, 1, 2, 3, 4), 9
    edges = [(i, i + 1) for i in range(device - 1)]
    written = ghz_circuit(chain, device)
    compiled = place(ghz(5), chain, edges, device)
    # The same gates on the same qubits in the same order; the written one also measures.
    gates = [row for row in _instructions(written) if row[0] != "measure"]
    assert gates == _instructions(compiled)
    assert written.count_ops() == {"rz": 18, "sx": 9, "cz": 4, "measure": 5}
    measured = [
        (written.find_bit(i.qubits[0]).index, written.find_bit(i.clbits[0]).index)
        for i in written.data
        if i.operation.name == "measure"
    ]
    assert measured == [(q, bit) for bit, q in enumerate(chain)]


def test_the_ghz_circuit_gives_all_zeros_or_all_ones() -> None:
    # On a chain that is not in index order, so that a wrong qubit or bit would show.
    circuit = ghz_circuit((5, 4, 3, 2), device_qubits=7)
    counts = AerSimulator().run(circuit, shots=2000, seed_simulator=1).result().get_counts()
    assert set(counts) == {"0000", "1111"}
    assert 800 < counts["0000"] < 1200


def test_each_cz_is_written_in_an_order_the_device_lists() -> None:
    # The device lists (1, 0) and (1, 2) only: the first cz has to be turned round.
    circuit = ghz_circuit((0, 1, 2), device_qubits=4, cz_pairs={(1, 0), (1, 2)})
    pairs = [
        tuple(circuit.find_bit(q).index for q in i.qubits) for i in circuit.data if i.operation.name == "cz"
    ]
    assert pairs == [(1, 0), (1, 2)]
    counts = AerSimulator().run(circuit, shots=500, seed_simulator=1).result().get_counts()
    assert set(counts) == {"000", "111"}
    with pytest.raises(ValueError, match="no cz between qubits 1 and 2"):
        ghz_circuit((0, 1, 2), device_qubits=4, cz_pairs={(0, 1)})
    with pytest.raises(ValueError, match="at least two"):
        ghz_circuit((0,), device_qubits=4)
    with pytest.raises(ValueError, match="distinct"):
        ghz_circuit((0, 0), device_qubits=4)


def test_a_fingerprint_changes_with_any_instruction_and_with_nothing_else() -> None:
    first = fingerprint(ghz_circuit((0, 1, 2, 3, 4), 156))
    assert first == fingerprint(ghz_circuit((0, 1, 2, 3, 4), 156))
    assert len(first) == 64
    assert first != fingerprint(ghz_circuit((0, 1, 2, 3), 156))  # one qubit fewer
    assert first != fingerprint(ghz_circuit((1, 2, 3, 4, 5), 156))  # other qubits
    assert first != fingerprint(ghz_circuit((0, 1, 2, 3, 4), 133))  # another device width
    turned = ghz_circuit((0, 1, 2, 3, 4), 156, cz_pairs={(1, 0), (1, 2), (2, 3), (3, 4)})
    assert first != fingerprint(turned)  # one cz written the other way round
    zeros, ones = readout_circuits(range(10), 156)
    assert len({fingerprint(zeros), fingerprint(ones), first}) == 3
    renamed = ghz_circuit((0, 1, 2, 3, 4), 156)
    renamed.name = "another name"
    assert fingerprint(renamed) == first
