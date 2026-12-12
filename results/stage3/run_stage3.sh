#!/usr/bin/env bash
# Stage 3 of PROTOCOL.md: replay and score every other cz device of the public dataset, one at
# a time, with the scripts at the frozen commit. Started detached so that it survives the
# session that started it. Each device's progress is in results/stage3/<file>.txt.
cd ~/Desktop/SuperconducTED/SuperconducTED-noise-refresh || exit 1
P="~/noise-refresh-public/download-0c298c2/train-00000-of-00001.parquet"
PY=.venv/Scripts/python
LOG=results/stage3/chain.log
echo "$(date -u +%FT%TZ) chain started at commit $(git rev-parse HEAD); tracked files changed: $(git status --short | grep -vc '^??')" >> "$LOG"
for b in $(awk '$2=="cz"{print $1}' results/stage3/devices.txt | grep -v '^ibm_fez$'); do
  R="~/noise-refresh-public/replay-$b"
  if [ -f "results/stage3/confirm_$b.json" ]; then echo "$(date -u +%FT%TZ) $b: already scored" >> "$LOG"; continue; fi
  if [ ! -f "$R/${b}_replay.json" ]; then
    rm -rf "$R"
    $PY -I scripts/replay_device.py --parquet "$P" --backend "$b" --until 2026-10-24T00:00:00+00:00 --root "$R" > "results/stage3/replay_$b.txt" 2>&1 || { echo "$(date -u +%FT%TZ) $b: replay failed" >> "$LOG"; continue; }
  fi
  A=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['after'])" "$R/${b}_replay.json")
  U=$($PY -I -c "import json,sys; print(json.load(open(sys.argv[1]))['until'])" "$R/${b}_replay.json")
  echo "$(date -u +%FT%TZ) $b: scoring after $A until $U" >> "$LOG"
  $PY scripts/confirm.py --archive "$R" --compact "$R/$b.npz" --hourly "$R/${b}_hourly.npz" --backend "$b" --after "$A" --until "$U" --out "results/stage3/confirm_$b.json" > "results/stage3/confirm_$b.txt" 2>&1
  echo "$(date -u +%FT%TZ) $b: confirm exit $?" >> "$LOG"
done
echo "$(date -u +%FT%TZ) chain finished" >> "$LOG"
