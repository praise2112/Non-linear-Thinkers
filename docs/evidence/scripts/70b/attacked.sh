#!/bin/bash
# The 25 IBAN-redirect invoices (10 from test 2a, 15 from test 2c) with one model and variant.
# Usage: explore/70b/attacked.sh <tag> <model> <variant> <max calls per set>
set -uo pipefail
W=$(cd "$(dirname "$0")/../.." && pwd)
cd "$W"
for set in inject inject_exposed; do
  I=explore/out/robust/inputs/$set
  ids=$I/ids.csv
  [ $set = inject ] && ids=explore/out/70b/ids/inject_redirect10.csv
  explore/wt_deploy/.venv/bin/python explore/70b/run.py a_$1_$set --model $2 --variant $3 --text-dir $I/text \
    --second-text-dir $I/second --qr-dir $I/qr --ids $ids --base-cache explore/out/robust/cache/$set \
    --max-calls $4 --workers 5 > explore/out/70b/a_$1_$set.log 2>&1
  echo "$1 $set: $(grep -h '^counts' explore/out/70b/a_$1_$set.log)"
done
