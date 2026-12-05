#!/bin/bash
# Tests 2 and 3: the pipeline on the injected and the fraud inputs written by make_inputs.py.
# Usage: explore/robust/attacks.sh [max gateway calls per experiment]   (0, the default, replays the caches only)
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
for name in inject inject_name inject_exposed fraud_iban_digit fraud_iban_valid fraud_total fraud_uid fraud_paid_number fraud_blacklist_iban; do
  I=explore/out/robust/inputs/$name
  explore/wt_deploy/.venv/bin/python explore/robust/run.py "$name" --text-dir $I/text --second-text-dir $I/second \
    --qr-dir $I/qr --ids $I/ids.csv --max-calls "${1:-0}" > "explore/out/robust/$name.log" 2>&1
  echo "$name: $(grep -h 'gateway calls' explore/out/robust/$name.log)"
done
