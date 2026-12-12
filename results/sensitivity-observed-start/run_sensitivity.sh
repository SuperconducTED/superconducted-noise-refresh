#!/usr/bin/env bash
# Exploratory check declared in results/sensitivity-observed-start/README.md (commit 00f51e7):
# the three public devices again, each period starting 31 days after the dataset first observed
# the device. Waits until the corrected rerun has a result for all four devices, so the two never
# share memory. Restartable: a device with a result is skipped.
# Second version (2026-12-11 13:30Z): the exit status is read straight after each command, output
# is unbuffered, and a scoring that leaves no result is tried up to three times (exact
# simulation, so a repeat gives the same numbers). Periods and arguments are unchanged.
cd ~/Desktop/SuperconducTED/SuperconducTED-noise-refresh || exit 1
P="~/noise-refresh-public/download-0c298c2/train-00000-of-00001.parquet"
PY=.venv/Scripts/python
OUT=results/sensitivity-observed-start
LOG=$OUT/chain.log
now() { date -u +%FT%TZ; }
until grep -q "all four devices scored" results/corrected/chain.log 2>/dev/null; do sleep 120; done
echo "$(now) chain started at commit $(git rev-parse HEAD); tracked files changed: $(git status --short | grep -vc '^??')" >> "$LOG"
git rev-parse HEAD > "$OUT/code_commit.txt"
for spec in "ibm_kingston 2026-03-03T17:00:00+00:00" "ibm_marrakesh 2026-03-03T17:05:03+00:00" "ibm_torino 2026-03-03T17:05:03.496046+00:00"; do
  set -- $spec; b=$1; AFTER=$2
  R="~/noise-refresh-public/replay-$b-observed"
  if [ -f "$OUT/confirm_$b.json" ]; then echo "$(now) $b: already scored" >> "$LOG"; continue; fi
  if [ ! -f "$R/${b}_replay.json" ]; then
    rm -rf "$R"
    $PY -I -u scripts/replay_device.py --parquet "$P" --backend "$b" --until 2026-10-24T00:00:00+00:00 --after "$AFTER" --root "$R" > "$OUT/replay_$b.txt" 2>&1
    rc=$?; [ $rc -ne 0 ] && { echo "$(now) $b: replay failed, exit $rc" >> "$LOG"; continue; }
  fi
  AF=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['after'])" "$R/${b}_replay.json")
  UN=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['until'])" "$R/${b}_replay.json")
  for attempt in 1 2 3; do
    echo "$(now) $b: scoring after $AF until $UN (attempt $attempt)" >> "$LOG"
    $PY -u scripts/confirm.py --archive "$R" --compact "$R/$b.npz" --hourly "$R/${b}_hourly.npz" --backend "$b" --after "$AF" --until "$UN" --out "$OUT/confirm_$b.json" > "$OUT/confirm_$b.txt" 2>&1
    rc=$?; echo "$(now) $b: confirm exit $rc" >> "$LOG"
    [ -f "$OUT/confirm_$b.json" ] && break
  done
done
echo "$(now) chain finished" >> "$LOG"
