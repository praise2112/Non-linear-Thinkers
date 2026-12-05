#!/bin/bash
# Live latency, one invoice at a time, fresh cache per invoice: each config runs the same invoice back to back.
# Usage: explore/70b/live.sh <ids csv> <tag:model:variant> ...
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
I=explore/out/compare_pipelines/inputs
ids=$1; shift
for id in $(tail -n +2 "$ids" | cut -d, -f1); do
  mkdir -p explore/out/70b/live_ids && printf 'id\n%s\n' "$id" > explore/out/70b/live_ids/$id.csv
  for config in "$@"; do
    IFS=: read -r tag model variant <<< "$config"
    NO_SCORE=1 explore/wt_deploy/.venv/bin/python explore/70b/run.py live_$tag/$id --model $model --variant $variant \
      --text-dir $I/text --second-text-dir $I/second --qr-dir $I/qr --ids explore/out/70b/live_ids/$id.csv \
      --max-calls 12 --workers 1 > explore/out/70b/live_$tag.$id.log 2>&1
    echo "$id $tag $(cat explore/out/70b/live_$tag/$id/invoices.jsonl)"
  done
done
