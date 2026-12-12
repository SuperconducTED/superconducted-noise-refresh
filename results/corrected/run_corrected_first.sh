#!/usr/bin/env bash
# PROTOCOL.md section 8: after the correction of the compact's gate set, score every device
# again with the corrected code, beside the frozen output. Same periods, same arguments as
# stage 2 (ibm_fez) and stage 3 (the replayed devices); new arrays and replays go to new
# folders, so the frozen ones stay as they were. Restartable: a device with a result is skipped.
cd ~/Desktop/SuperconducTED/SuperconducTED-noise-refresh || exit 1
P="~/noise-refresh-public/download-0c298c2/train-00000-of-00001.parquet"
A="~/noise-refresh-archive-5b227ec"
PY=.venv/Scripts/python
OUT=results/corrected
LOG=$OUT/chain.log
mkdir -p "$OUT"
echo "$(date -u +%FT%TZ) chain started at commit $(git rev-parse HEAD); tracked files changed: $(git status --short | grep -vc '^??')" >> "$LOG"
git rev-parse HEAD > "$OUT/code_commit.txt"

if [ -f "$OUT/confirm_ibm_fez.json" ]; then
  echo "$(date -u +%FT%TZ) ibm_fez: already scored" >> "$LOG"
else
  $PY scripts/compact_archive.py --archive "$A" --backend ibm_fez --out "$A/ibm_fez_corrected.npz" > "$OUT/compact_ibm_fez.txt" 2>&1 \
    || { echo "$(date -u +%FT%TZ) ibm_fez: compacting failed" >> "$LOG"; }
  if [ -f "$A/ibm_fez_corrected.npz" ]; then
    echo "$(date -u +%FT%TZ) ibm_fez: scoring after 2026-11-13T11:07:46+00:00" >> "$LOG"
    $PY scripts/confirm.py --archive "$A" --compact "$A/ibm_fez_corrected.npz" --backend ibm_fez \
      --after 2026-11-13T11:07:46+00:00 --out "$OUT/confirm_ibm_fez.json" > "$OUT/confirm_ibm_fez.txt" 2>&1
    echo "$(date -u +%FT%TZ) ibm_fez: confirm exit $?" >> "$LOG"
  fi
fi

for b in ibm_kingston ibm_marrakesh ibm_torino; do
  R="~/noise-refresh-public/replay-$b-corrected"
  if [ -f "$OUT/confirm_$b.json" ]; then echo "$(date -u +%FT%TZ) $b: already scored" >> "$LOG"; continue; fi
  if [ ! -f "$R/${b}_replay.json" ]; then
    rm -rf "$R"
    $PY -I scripts/replay_device.py --parquet "$P" --backend "$b" --until 2026-10-24T00:00:00+00:00 --root "$R" > "$OUT/replay_$b.txt" 2>&1 \
      || { echo "$(date -u +%FT%TZ) $b: replay failed" >> "$LOG"; continue; }
  fi
  AF=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['after'])" "$R/${b}_replay.json")
  UN=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['until'])" "$R/${b}_replay.json")
  echo "$(date -u +%FT%TZ) $b: scoring after $AF until $UN" >> "$LOG"
  $PY scripts/confirm.py --archive "$R" --compact "$R/$b.npz" --hourly "$R/${b}_hourly.npz" --backend "$b" --after "$AF" --until "$UN" --out "$OUT/confirm_$b.json" > "$OUT/confirm_$b.txt" 2>&1
  echo "$(date -u +%FT%TZ) $b: confirm exit $?" >> "$LOG"
done
echo "$(date -u +%FT%TZ) chain finished" >> "$LOG"
