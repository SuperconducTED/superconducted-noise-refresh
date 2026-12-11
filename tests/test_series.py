"""The hardware series read back from disk.

Every folder here is written into ``tmp_path`` in the collector's layout from an invented
device. No test reads a real run: the counts and stored properties of the real runs stay
unopened until the series has ended.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from qiskit import QuantumCircuit

from noise_refresh.circuits import coupling_edges, ghz, place
from noise_refresh.hardware import VERDICTS, primary_outcome, to_utc, utc_days
from noise_refresh.models import build_model
from noise_refresh.outcome import exact_distribution
from noise_refresh.series import (
    DOCUMENT_LAGS_HOURS,
    counted_runs,
    document_path,
    document_paths,
    fetch_documents,
    frequencies,
    ghz_distances,
    list_runs,
    load_series,
    model_distribution,
    product_distribution,
    read_run,
    readout_report,
    snapshot_from_properties,
)
from tests import synthetic

QUBITS = tuple(range(10))
SHOTS = 8192
CIRCUITS = [{"name": name, "operations": {}, "sha256": name * 8} for name in ("zeros", "ones", "ghz")]
FIRST_DAY = datetime(2027, 1, 10, tzinfo=UTC)
REPOSITORY = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------------------------
# An invented device and the folders a collector would have written for it.
# ---------------------------------------------------------------------------------------------


class Device:
    """A ten-qubit line whose readout is calibrated once a day at 03:00 UTC.

    ``values[j]`` are the readings of calibration ``j``, shaped ``[qubit, field]`` in the order
    read 0 after preparing 1, read 1 after preparing 0. The history starts nine days before
    the first day, so a reading 168 hours old exists for every run and one 720 hours old for
    none.
    """

    def __init__(self, seed: int = 0, days_before: int = 9, days: int = 18) -> None:
        rng = np.random.default_rng(seed)
        self.base = synthetic.document(len(QUBITS), seed)["properties"]
        self.calibrated = [FIRST_DAY + timedelta(days=d, hours=3) for d in range(-days_before, days)]
        low, high = np.array([0.01, 0.005]), np.array([0.06, 0.03])
        self.values = rng.uniform(low, high, size=(len(self.calibrated), len(QUBITS), 2))

    def index_before(self, moment: datetime) -> int | None:
        earlier = [j for j, when in enumerate(self.calibrated) if when < moment]
        return earlier[-1] if earlier else None

    def properties_at(self, moment: datetime) -> dict | None:
        """The properties as the service would serve them for ``moment``; None before the history."""
        j = self.index_before(moment)
        if j is None:
            return None
        properties = copy.deepcopy(self.base)
        for q in QUBITS:
            for entry in properties["qubits"][q]:
                if entry["name"] in ("prob_meas0_prep1", "prob_meas1_prep0", "readout_error"):
                    field = {"prob_meas0_prep1": 0, "prob_meas1_prep0": 1}.get(entry["name"])
                    entry["value"] = float(
                        self.values[j, q].mean() if field is None else self.values[j, q, field]
                    )
                    # The service's client hands dates over in the local zone; any offset must work.
                    entry["date"] = self.calibrated[j].astimezone(timezone_plus_three).isoformat(" ")
        return properties


timezone_plus_three = datetime.fromisoformat("2027-01-01T00:00:00+03:00").tzinfo


def readout_counts(
    truth: np.ndarray, rng: np.random.Generator, shots: int = SHOTS
) -> dict[str, dict[str, int]]:
    """Counts of the zeros and the ones circuit for a device whose assignment errors are ``truth``."""

    def strings(ones: np.ndarray) -> dict[str, int]:
        bits = rng.random((shots, len(ones))) < ones
        # Qubit i is classical bit i, and bit 0 is the rightmost character.
        return dict(Counter("".join("1" if b else "0" for b in row[::-1]) for row in bits))

    return {"zeros": strings(truth[:, 1]), "ones": strings(1.0 - truth[:, 0])}


def distribution_counts(
    distribution: np.ndarray, rng: np.random.Generator, shots: int = SHOTS
) -> dict[str, int]:
    width = int(np.log2(len(distribution)))
    drawn = rng.multinomial(shots, distribution / distribution.sum())
    return {format(i, f"0{width}b"): int(n) for i, n in enumerate(drawn) if n}


def write_run(
    root: Path,
    started: datetime | None,
    counts: object,
    properties: object,
    *,
    submitted: datetime | None = None,
    status: str = "DONE",
    kind: str = "run",
    shots: int = SHOTS,
    circuits: list[dict] | None = None,
) -> Path:
    """One run folder as ``scripts/hardware_collect.py`` writes it."""
    submitted = submitted or (started - timedelta(minutes=2))
    folder = root / f"run-{submitted:%Y%m%dT%H%M%S}Z"
    folder.mkdir(parents=True)
    executed = None
    if started is not None:
        executed = {"start": started, "stop": started + timedelta(seconds=7), "spans": []}
    record = {
        "job_id": "invented",
        "backend": "synthetic_line",
        "qubits": list(QUBITS),
        "shots": shots,
        "circuits": CIRCUITS if circuits is None else circuits,
        "kind": kind,
        "submitted": submitted,
        "executed": executed,
        "status": status,
        "valid": True,
    }
    (folder / "job.json").write_text(json.dumps(record, default=str), encoding="utf-8")
    if counts is not None:
        (folder / "counts.json").write_text(json.dumps(counts), encoding="utf-8")
    (folder / "properties.json").write_text(json.dumps(properties, default=str), encoding="utf-8")
    return folder


def write_series(root: Path, device: Device, truth, *, days: int = 16, seed: int = 1) -> list[datetime]:
    """Two runs a day at 06:00 and 18:00 UTC; ``truth(j_newest, j_old)`` is what the device does."""
    rng = np.random.default_rng(seed)
    started = [FIRST_DAY + timedelta(days=d, hours=h, seconds=5) for d in range(days) for h in (6, 18)]
    for moment in started:
        newest = device.index_before(moment)
        old = device.index_before(moment - timedelta(hours=168))
        counts = readout_counts(truth(newest, old), rng)
        write_run(root, moment, counts, device.properties_at(moment - timedelta(minutes=2)))
    fetch_documents(list_runs(root), device.properties_at, root)
    return started


# ---------------------------------------------------------------------------------------------
# Runs, from job.json alone.
# ---------------------------------------------------------------------------------------------


def test_a_run_without_an_execution_span_is_left_out_and_never_placed_by_its_submission(tmp_path):
    device = Device()
    moment = FIRST_DAY + timedelta(hours=6)
    write_run(tmp_path, None, {}, device.properties_at(moment), submitted=moment)
    (run,) = list_runs(tmp_path)
    assert run.started is None
    kept, reasons = counted_runs([run], SHOTS)
    assert kept == []
    assert reasons == {run.name: "the result carries no execution span"}


def test_the_execution_time_is_read_as_utc_whatever_offset_it_was_stored_with(tmp_path):
    folder = tmp_path / "run-x"
    folder.mkdir()
    record = {"status": "DONE", "shots": 1, "executed": {"start": "2027-01-10 09:00:00+03:00"}}
    (folder / "job.json").write_text(json.dumps(record), encoding="utf-8")
    assert read_run(folder).started == datetime(2027, 1, 10, 6, tzinfo=UTC)
    record["executed"]["start"] = "2027-01-10 09:00:00"
    (folder / "job.json").write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError, match="time zone"):
        read_run(folder)


def test_each_reason_a_run_does_not_count(tmp_path):
    device = Device()
    properties = device.properties_at(FIRST_DAY)
    at = [FIRST_DAY + timedelta(hours=h) for h in range(1, 7)]
    good = write_run(tmp_path, at[0], {}, properties)
    cancelled = write_run(tmp_path, at[1], {}, properties, status="CANCELLED")
    trial = write_run(tmp_path, at[2], {}, properties, kind="probe")
    small = write_run(tmp_path, at[3], {}, properties, shots=1024)
    other = write_run(tmp_path, at[4], {}, properties, circuits=CIRCUITS[:2])
    empty = tmp_path / "run-99999999T000000Z"
    empty.mkdir()
    kept, reasons = counted_runs(list_runs(tmp_path), SHOTS)
    assert [run.name for run in kept] == [good.name]
    assert reasons == {
        cancelled.name: "the job ended as CANCELLED",
        trial.name: "a probe job, not a run of the series",
        small.name: "1024 shots, not 8192",
        other.name: "other qubits or circuits than the first run that counts",
        empty.name: "no job record was written",
    }


def test_listing_opens_neither_counts_nor_stored_properties(tmp_path):
    """Both files hold text that is not JSON, so reading either would raise."""
    moment = FIRST_DAY + timedelta(hours=6)
    folder = write_run(tmp_path, moment, {}, {})
    (folder / "counts.json").write_text("sealed", encoding="utf-8")
    (folder / "properties.json").write_text("sealed", encoding="utf-8")
    kept, reasons = counted_runs(list_runs(tmp_path), SHOTS)
    assert len(kept) == 1 and not reasons
    done = subprocess.run(
        [sys.executable, str(REPOSITORY / "scripts" / "hardware_outcome.py"), "--runs", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "1 count by their job records" in done.stdout
    assert "were not opened" in done.stdout


# ---------------------------------------------------------------------------------------------
# Documents.
# ---------------------------------------------------------------------------------------------


def test_documents_are_asked_for_at_the_execution_and_at_each_lag_before_it_and_only_once(tmp_path):
    device = Device()
    moment = FIRST_DAY + timedelta(hours=6, seconds=5)
    write_run(tmp_path, moment, {}, {})
    write_run(tmp_path, None, {}, {}, submitted=moment + timedelta(hours=1))  # no execution time
    asked: list[datetime] = []

    def properties_at(when: datetime):
        asked.append(when)
        if when == moment - timedelta(hours=24):
            raise ConnectionError("the request failed")
        return device.properties_at(when)

    runs = list_runs(tmp_path)
    tally = fetch_documents(runs, properties_at, tmp_path, backend="synthetic_line")
    assert asked == [moment - timedelta(hours=lag) for lag in DOCUMENT_LAGS_HOURS]
    # 720 hours before the run the invented device has no history, so that one is not answered.
    assert tally == {"stored": 3, "present": 0, "not answered": 1, "failed": 1}
    stored = json.loads(document_path(tmp_path, runs[0], 168.0).read_text(encoding="utf-8"))
    assert stored["requested"] == (moment - timedelta(hours=168)).isoformat()
    assert stored["properties"]["qubits"]
    assert not list(tmp_path.rglob("*.part"))

    asked.clear()
    again = fetch_documents(runs, device.properties_at, tmp_path)
    assert again == {"stored": 1, "present": 3, "not answered": 1, "failed": 0}


def test_documents_are_pooled_in_one_fixed_order(tmp_path):
    device = Device()
    first = FIRST_DAY + timedelta(hours=6, seconds=5)
    second = FIRST_DAY + timedelta(hours=18, seconds=5)
    for moment in (second, first):
        write_run(tmp_path / "series", moment, {}, device.properties_at(moment))
    runs = list_runs(tmp_path / "series")
    fetch_documents(runs, device.properties_at, tmp_path / "series")
    extra = tmp_path / "extra"
    extra.mkdir()
    for name in ("b.json", "a.json"):
        (extra / name).write_text("{}", encoding="utf-8")
    paths = document_paths(tmp_path / "series", runs, [extra])
    relative = [str(p.relative_to(tmp_path)).replace("\\", "/") for p in paths]
    lags = ["lag-000h.json", "lag-006h.json", "lag-024h.json", "lag-168h.json"]
    expected = []
    for run in runs:  # by folder name, which is by submission
        expected.append(f"series/{run.name}/properties.json")
        expected += [f"series/documents/{run.name}/{lag}" for lag in lags]
    assert relative == [*expected, "extra/a.json", "extra/b.json"]
    assert runs[0].started == first


# ---------------------------------------------------------------------------------------------
# Bit order. All-zeros and all-ones read the same in both directions, so they prove nothing.
# ---------------------------------------------------------------------------------------------


def test_outcome_one_is_the_first_qubit_reading_one_as_in_the_simulator():
    assert frequencies({"00001": 3, "10000": 1}, 5).tolist()[1] == 0.75
    assert frequencies({"00001": 3, "10000": 1}, 5).tolist()[16] == 0.25
    # The first five bits of a ten-bit result, the rest summed over.
    assert frequencies({"1111100001": 1, "0000000001": 1}, 10, 5).tolist()[1] == 1.0
    assert product_distribution([1.0, 0.0, 0.0]).tolist()[1] == 1.0
    assert product_distribution([0.25, 0.5]).tolist() == [0.375, 0.125, 0.375, 0.125]
    # The simulator's probabilities over a chain put the chain's first qubit in the lowest bit.
    chain = [3, 2, 1, 0]
    circuit = QuantumCircuit(4)
    circuit.x(chain[0])
    assert exact_distribution(circuit, chain, None, None)[1] == pytest.approx(1.0)
    with pytest.raises(ValueError, match="5 bits"):
        frequencies({"0001": 1}, 5)


# ---------------------------------------------------------------------------------------------
# The readout test, through the files and directly.
# ---------------------------------------------------------------------------------------------


def test_a_device_at_the_newest_reading_scores_the_same_through_the_files_as_directly(tmp_path):
    device = Device()
    started = write_series(tmp_path, device, lambda newest, old: device.values[newest])
    series = load_series(tmp_path, SHOTS)
    report = readout_report(series, margin=0.25)

    # The same outcome from the arrays the invented device is made of, with no file read.
    moments = to_utc(started)
    newest = np.stack([device.values[device.index_before(m)] for m in started])
    old = np.stack([device.values[device.index_before(m - timedelta(hours=168))] for m in started])
    day, days = utc_days(moments)
    direct = primary_outcome(series.measured, newest, old, day, days, margin=0.25)

    primary = report["primary"]
    assert primary["share"]["estimate"] == pytest.approx(direct.share.estimate, abs=1e-12)
    assert (primary["share"]["low"], primary["share"]["high"]) == pytest.approx(
        (direct.share.low, direct.share.high)
    )
    assert primary["verdict"] == direct.verdict == VERDICTS[0]
    assert primary["share"]["days"] == 16 and report["runs"] == 32
    assert primary["share"]["estimate"] > 0.6
    assert primary["two_values_for_one_date"] == 0
    assert primary["left_out_entries"] == 0
    # No document reaches 720 hours back, so that lag has no entry and no share.
    assert report["lags"]["720"] == {
        "share": None,
        "entries": 0,
        "left_out_entries": 32 * 10 * 2,
        "two_values_for_one_date": 0,
    }
    assert report["lags"]["24"]["share"]["estimate"] > 0.6
    # Readout calibrated at 03:00 and runs at 06:00 and 18:00: every newest reading is 3 or 15 hours old.
    ages = report["by_age"]
    assert [ages[label]["entries"] for label in ages] == [320, 320, 0]
    # The single readout_error is the mean of the two probabilities, so it fits worse than they do.
    conventions = report["conventions"]
    assert conventions["assignment_probabilities"] < conventions["single_readout_error"]
    # The newest readings predict the five-qubit output down to the sampling floor; the old ones do not.
    for name in ("zeros", "ones"):
        five = report["five_qubits"][name]
        assert five["runs"] == 32
        assert five["newest"] < 2 * five["floor"]
        assert five["newest"] < five["old"]


def test_a_device_that_never_moves_is_not_called_better(tmp_path):
    device = Device()
    level = device.values.mean(axis=0)
    write_series(tmp_path, device, lambda newest, old: level)
    report = readout_report(load_series(tmp_path, SHOTS), margin=0.25)
    assert report["primary"]["verdict"] == VERDICTS[1]
    assert abs(report["primary"]["share"]["estimate"]) < 0.15


def test_fewer_than_fourteen_days_is_inconclusive_by_rule(tmp_path):
    device = Device()
    write_series(tmp_path, device, lambda newest, old: device.values[newest], days=10)
    report = readout_report(load_series(tmp_path, SHOTS), margin=0.25)
    assert report["primary"]["share"]["days"] == 10
    assert report["primary"]["share"]["low"] > 0.0
    assert report["primary"]["verdict"] == VERDICTS[2]


def test_short_or_missing_counts_leave_a_run_out_but_a_missing_ghz_result_does_not(tmp_path):
    device = Device()
    rng = np.random.default_rng(2)
    at = [FIRST_DAY + timedelta(hours=h, seconds=5) for h in (6, 8, 10, 12)]
    truth = device.values[device.index_before(at[0])]
    whole = write_run(tmp_path, at[0], readout_counts(truth, rng), device.properties_at(at[0]))
    short = readout_counts(truth, rng)
    short["ones"] = readout_counts(truth, rng, shots=SHOTS - 1)["ones"]
    cut = write_run(tmp_path, at[1], short, device.properties_at(at[1]))
    none = write_run(tmp_path, at[2], None, device.properties_at(at[2]))
    write_run(tmp_path, at[3], readout_counts(truth, rng), None)  # the service served no properties
    series = load_series(tmp_path, SHOTS)
    assert series.runs[0].name == whole.name and len(series.runs) == 2
    assert series.left_out == {
        cut.name: f"ones returned {SHOTS - 1} of {SHOTS} shots",
        none.name: "no counts were stored",
    }
    assert (series.documents, series.unreadable) == (3, 1)
    distances = ghz_distances(series)
    assert distances["runs"] == []
    assert set(distances["left_out_runs"].values()) == {"no GHZ counts of the requested shots"}
    with pytest.raises(ValueError, match="no run"):
        load_series(tmp_path, 4096)


# ---------------------------------------------------------------------------------------------
# The GHZ circuit against the study's model.
# ---------------------------------------------------------------------------------------------


def test_stored_properties_give_the_model_output_of_a_full_snapshot():
    """A stored run has no target and no configuration; the GHZ output must not depend on either."""
    snapshot = synthetic.snapshot(5, seed=3)
    chain = [0, 1, 2, 3, 4]
    placed = place(ghz(5), chain, coupling_edges(snapshot), 5)
    study = exact_distribution(placed, chain, build_model(snapshot, chain), snapshot)
    stored = json.loads(json.dumps(snapshot.properties, default=str))
    assert snapshot.configuration is not None
    assert snapshot_from_properties(stored, "x", FIRST_DAY).configuration is None
    assert np.array_equal(model_distribution(stored, chain, FIRST_DAY), study)


def test_ghz_distances_follow_the_documents_of_each_run(tmp_path):
    device = Device(seed=4)
    # A first qubit that misreads three times in ten: outcomes are far from symmetric under a
    # reversal of the bits, so a wrong bit order would show as a distance of about 0.3.
    device.values[:, 0, :] = 0.3
    rng = np.random.default_rng(5)
    chain = list(QUBITS[:5])
    at = [FIRST_DAY + timedelta(days=d, hours=6, seconds=5) for d in range(3)]
    for moment in at:
        truth = device.values[device.index_before(moment)]
        counts = readout_counts(truth, rng)
        counts["ghz"] = distribution_counts(
            model_distribution(device.properties_at(moment), chain, moment), rng
        )
        write_run(tmp_path, moment, counts, device.properties_at(moment))
    runs = list_runs(tmp_path)
    fetch_documents(runs, device.properties_at, tmp_path)
    document_path(tmp_path, runs[2], 168.0).unlink()

    distances = ghz_distances(load_series(tmp_path, SHOTS))
    assert distances["runs"] == [runs[0].name, runs[1].name]
    assert distances["left_out_runs"] == {runs[2].name: "no document 168 hours before the run"}
    assert distances["qubits"] == chain
    median = distances["median"]
    # The device is the newest model: the measured output sits at that model's sampling floor.
    assert median["measured_to_newest"] < 2 * median["floor_newest"] < 0.1
    # The old model differs in its readout, and the measurement sees the difference.
    assert median["newest_to_old"] > 0.0
    assert median["measured_to_old"] > median["measured_to_newest"]
    assert len(distances["per_run"]["newest_to_old"]) == 2


def test_the_script_scores_an_unsealed_series_and_writes_its_output(tmp_path):
    device = Device()
    write_series(tmp_path / "series", device, lambda newest, old: device.values[newest])
    out = tmp_path / "outcome.json"
    done = subprocess.run(
        [
            sys.executable,
            str(REPOSITORY / "scripts" / "hardware_outcome.py"),
            "--runs",
            str(tmp_path / "series"),
            "--unseal",
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert "PRIMARY OUTCOME, lag 168 hours, margin 0.25" in done.stdout
    assert f"verdict: {VERDICTS[0]}" in done.stdout
    written = json.loads(out.read_text(encoding="utf-8"))
    assert written["readout"]["primary"]["verdict"] == VERDICTS[0]
    assert len(written["counted_runs"]) == 32
    # The invented runs carry no GHZ counts, so every run is left out of that part, with a reason.
    assert written["ghz"]["runs"] == [] and len(written["ghz"]["left_out_runs"]) == 32
