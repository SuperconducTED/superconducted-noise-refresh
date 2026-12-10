r"""What does the registered readout score report when the device's readout is renewed rarely?

python scripts/hardware_sparse_rounds.py --out results/x/sparse_rounds.json

No device and no archive are used: every number is drawn from a random generator. The sizing in
scripts/hardware_sizing.py replays archived readings, which were renewed about four times a
day. The archive's last weeks show about one round a day and then none, and the test will meet
whatever the device does when it runs. This script asks how few rounds the design tolerates,
and how that depends on how much the device really moves.

The device. Each assignment probability is level * exp(x), where x wanders in time around 0
and forgets its past over about a week (a stationary Gaussian process with correlation
exp(-|dt| / 7 days) and standard deviation --drift). The wander does not depend on how often
the device is calibrated. With a drift of 0 the device never moves.

The readings. All readings of the chain are renewed together at random moments, so many rounds
a day on average (whole-family batches, as the archive shows them). A reading is a binomial
estimate, from --reading-shots shots, of the probability at the moment of its round. Between
rounds the reading stands still while the device keeps moving.

The design is the one proposed in docs/hardware-preregistration.md: ten qubits, two runs a day
at 06:00 and 18:00 UTC, 21 days, 16,384 shots, an old reading 168 hours old, margin 0.25, and
noise_refresh.hardware.primary_outcome as the score. Where the device moves, the intended
verdict is "better"; where it does not, "no advantage above the margin".

Beside each verdict the table prints the median and the mean absolute difference between the
newest and the old reading, over the entries where they differ. In the archive those are
0.0034 and 0.0089 for the chain at 168 hours (results/hardware-sizing), with about four rounds
a day. A row far from those figures is not a picture of that device.
"""

import argparse
import time
from pathlib import Path

import numpy as np
from _common import provenance, write

from noise_refresh.hardware import VERDICTS, primary_outcome

parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
parser.add_argument("--replicates", type=int, default=300, help="simulated series per row")
parser.add_argument("--resamples", type=int, default=500, help="bootstrap resamples per interval")
parser.add_argument("--margin", type=float, default=0.25)
parser.add_argument("--seed", type=int, default=11)
parser.add_argument("--out", type=Path, required=True)
args = parser.parse_args()
started = time.perf_counter()

DRIFTS = (0.0, 0.1, 0.2, 0.4)  # standard deviation of the logarithm of a probability
ROUNDS_A_DAY = (4.3, 1.1, 0.5, 0.3, 0.1)
READING_SHOTS = (4096, 1024)
QUBITS, DAYS, SHOTS, LAG_HOURS = 10, 21, 16384, 168.0
MEMORY_HOURS = 168.0  # the device forgets its past over about this long
LEAD_HOURS = 8 * 24.0  # readings exist for eight days before the first run, one more than the lag
LEVELS = (0.013, 0.006)  # about the chain's medians: read 0 after 1, read 1 after 0


def series(rng: np.random.Generator, rounds_a_day: float, drift: float, reading_shots: int):
    """One simulated test: ``(measured, newest, old, day)`` for ``primary_outcome``."""
    horizon = LEAD_HOURS + 24.0 * (DAYS + 1)
    runs = np.sort(np.concatenate([LEAD_HOURS + 24.0 * np.arange(DAYS) + hour for hour in (6.0, 18.0)]))
    day = ((runs - LEAD_HOURS) // 24.0).astype(int)
    rounds = np.sort(rng.uniform(0.0, horizon, rng.poisson(rounds_a_day * horizon / 24.0)))
    rounds = np.concatenate([[-1.0], rounds])  # a reading exists from the start

    # The device at every moment something happens, each step drawn exactly from the process.
    moments = np.concatenate([rounds, runs])
    order = np.argsort(moments, kind="stable")
    x = np.empty((len(moments), QUBITS, 2))
    x[0] = rng.normal(0.0, 1.0, (QUBITS, 2))
    keep = np.exp(-np.diff(moments[order]) / MEMORY_HOURS)
    for i, k in enumerate(keep, start=1):
        x[i] = k * x[i - 1] + np.sqrt(1.0 - k * k) * rng.normal(0.0, 1.0, (QUBITS, 2))
    truth = np.empty_like(x)
    truth[order] = np.clip(np.array(LEVELS) * np.exp(drift * x), 0.0, 0.45)
    at_round, at_run = truth[: len(rounds)], truth[len(rounds) :]

    reading = rng.binomial(reading_shots, at_round) / reading_shots
    newest = reading[np.searchsorted(rounds, runs, side="left") - 1]
    old = reading[np.searchsorted(rounds, runs - LAG_HOURS, side="right") - 1]
    measured = rng.binomial(SHOTS, at_run) / SHOTS
    return measured, newest, old, day


print(
    f"{args.replicates} synthetic series per row: {QUBITS} qubits, 2 runs a day, {DAYS} days, {SHOTS} shots, "
    f"old reading {LAG_HOURS:g} h old, margin {args.margin:g}\n"
    "every number is simulated and none comes from a device\n"
)
print(
    f"{'drift':>5s} {'rounds a day':>12s} {'reading shots':>13s} {'median |n-o|':>12s} {'mean |n-o|':>10s} "
    f"{'median share':>12s} {'days with a share':>17s}   better / no advantage / inconclusive, percent"
)
rows = []
for drift in DRIFTS:
    for rounds_a_day in ROUNDS_A_DAY:
        for reading_shots in READING_SHOTS:
            rng = np.random.default_rng(args.seed)
            estimates, days_with_share, verdicts, changes = [], [], [], []
            for _ in range(args.replicates):
                measured, newest, old, day = series(rng, rounds_a_day, drift, reading_shots)
                outcome = primary_outcome(
                    measured, newest, old, day, DAYS, margin=args.margin, resamples=args.resamples
                )
                verdicts.append(outcome.verdict)
                days_with_share.append(0 if outcome.share is None else outcome.share.days)
                if outcome.share is not None:
                    estimates.append(outcome.share.estimate)
                changes.append(np.abs(newest - old)[newest != old])
            changes = np.concatenate(changes)
            rates = [verdicts.count(v) / len(verdicts) for v in VERDICTS]
            row = {
                "drift": drift,
                "rounds_a_day": rounds_a_day,
                "reading_shots": reading_shots,
                "median_abs_change": float(np.median(changes)) if len(changes) else None,
                "mean_abs_change": float(np.mean(changes)) if len(changes) else None,
                "median_share": float(np.median(estimates)) if estimates else None,
                "median_days_with_a_share": float(np.median(days_with_share)),
                **dict(zip(("better", "no_advantage", "inconclusive"), rates, strict=True)),
            }
            rows.append(row)

            def shown(key: str, digits: int, row=row) -> str:
                return "none" if row[key] is None else f"{row[key]:.{digits}f}"

            print(
                f"{drift:5.1f} {rounds_a_day:12.1f} {reading_shots:13d} {shown('median_abs_change', 4):>12s} "
                f"{shown('mean_abs_change', 4):>10s} {shown('median_share', 2):>12s} "
                f"{row['median_days_with_a_share']:17.0f}   "
                f"{100 * rates[0]:3.0f} /{100 * rates[1]:3.0f} /{100 * rates[2]:3.0f}"
            )

elapsed = time.perf_counter() - started
print(f"\nrun time {elapsed / 60:.1f} minutes")
write(
    args.out,
    {
        "provenance": provenance(None),
        "arguments": {
            "replicates": args.replicates,
            "resamples": args.resamples,
            "margin": args.margin,
            "seed": args.seed,
        },
        "design": {
            "qubits": QUBITS,
            "days": DAYS,
            "runs_a_day": 2,
            "shots": SHOTS,
            "lag_hours": LAG_HOURS,
            "levels": list(LEVELS),
            "memory_hours": MEMORY_HOURS,
        },
        "run_minutes": elapsed / 60.0,
        "rows": rows,
    },
)
