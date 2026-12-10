"""The record of what a series of jobs has been charged."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from noise_refresh.ledger import NAME, append, entry, read, standing

T0 = datetime(2026, 12, 15, 6, 0, tzinfo=UTC)


def test_an_empty_folder_has_spent_nothing(tmp_path: Path) -> None:
    assert read(tmp_path) == []
    now = standing([])
    assert (now.counted, now.runs, now.open, now.last_submitted, now.known) == (0.0, 0, (), None, {})


def test_a_closed_run_counts_its_charge_and_not_its_estimate(tmp_path: Path) -> None:
    append(tmp_path, entry("run-a", "submitted", T0, 16384, 34.8))
    append(
        tmp_path,
        entry(
            "run-a",
            "closed",
            T0 + timedelta(minutes=2),
            16384,
            9.5,
            charge_seconds=9.5,
            charge_final=True,
            status="DONE",
        ),
    )
    now = standing(read(tmp_path))
    assert now.counted == pytest.approx(9.5)
    assert (now.runs, now.open) == (1, ())
    assert now.last_submitted == T0
    assert now.known == {16384: 9.5}


def test_a_run_that_was_never_closed_is_counted_at_its_estimate_and_named(tmp_path: Path) -> None:
    # The script died after submitting the second job: its end was never seen.
    append(tmp_path, entry("run-a", "submitted", T0, 16384, 34.8))
    append(
        tmp_path,
        entry("run-a", "closed", T0, 16384, 9.5, charge_seconds=9.5, charge_final=True, status="DONE"),
    )
    append(tmp_path, entry("run-b", "submitted", T0 + timedelta(hours=12), 16384, 9.5))
    now = standing(read(tmp_path))
    assert now.counted == pytest.approx(19.0)
    assert now.open == ("run-b",)
    assert now.last_submitted == T0 + timedelta(hours=12)


def test_a_charge_that_is_not_final_does_not_become_the_known_charge(tmp_path: Path) -> None:
    # The service still called the charge pending, so the larger of it and the estimate is
    # counted, and the next job of that size is still predicted from the estimate.
    append(tmp_path, entry("run-a", "submitted", T0, 1024, 11.5, kind="probe"))
    append(
        tmp_path,
        entry("run-a", "closed", T0, 1024, 11.5, kind="probe", charge_seconds=0.0, status="DONE"),
    )
    append(tmp_path, entry("run-b", "submitted", T0, 16384, 34.8))
    append(tmp_path, entry("run-b", "closed", T0, 16384, 34.8, charge_seconds=None, status="CANCELLED"))
    now = standing(read(tmp_path))
    assert now.counted == pytest.approx(46.3)
    assert now.known == {}
    assert now.open == ()


def test_the_latest_closed_run_of_a_size_sets_the_known_charge(tmp_path: Path) -> None:
    for name, charge in (("run-a", 9.0), ("run-b", 10.0)):
        append(tmp_path, entry(name, "submitted", T0, 16384, 34.8))
        append(
            tmp_path,
            entry(name, "closed", T0, 16384, charge, charge_seconds=charge, charge_final=True, status="DONE"),
        )
    assert standing(read(tmp_path)).known == {16384: 10.0}
    assert standing(read(tmp_path)).counted == pytest.approx(19.0)


def test_moments_keep_their_zone_and_compare_across_zones(tmp_path: Path) -> None:
    local = T0.astimezone(timezone(timedelta(hours=3)))
    append(tmp_path, entry("run-a", "submitted", local, 16384, 1.0))
    append(tmp_path, entry("run-b", "submitted", T0 - timedelta(hours=1), 16384, 1.0))
    assert standing(read(tmp_path)).last_submitted == T0


def test_lines_that_make_no_sense_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="event must be"):
        entry("run-a", "finished", T0, 16384, 1.0)
    with pytest.raises(ValueError, match="time zone"):
        entry("run-a", "submitted", datetime(2026, 12, 15, 6), 16384, 1.0)
    with pytest.raises(ValueError, match="negative"):
        entry("run-a", "submitted", T0, 16384, -1.0)


def test_a_ledger_that_cannot_be_read_stops_the_reader(tmp_path: Path) -> None:
    append(tmp_path, entry("run-a", "submitted", T0, 16384, 34.8))
    with (tmp_path / NAME).open("a", encoding="utf-8") as handle:
        handle.write("\n")  # an empty line is not a fault
        handle.write('{"run": "run-b", "event": "submitted"\n')  # a line cut short is
    with pytest.raises(ValueError, match="line 3 cannot be read"):
        read(tmp_path)
    (tmp_path / NAME).write_text('{"run": "run-b", "event": "submitted", "at": "x"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="line 1 cannot be read"):
        read(tmp_path)
