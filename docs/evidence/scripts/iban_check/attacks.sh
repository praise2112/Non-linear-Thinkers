#!/bin/bash
# The robustness attack inputs through the iban-check pipeline; a gateway call is allowed only for a decision
# whose controls list iban_unconfirmed.
set -uo pipefail
cd "$(dirname "$0")/../.."
for name in inject inject_name inject_exposed fraud_iban_digit fraud_iban_valid fraud_total fraud_uid fraud_paid_number fraud_blacklist_iban; do
  I=explore/out/robust/inputs/$name
  explore/wt_iban/.venv/bin/python explore/iban_check/run.py "attack_$name" --cache-src explore/out/robust/cache/$name \
    --text-dir $I/text --second-text-dir $I/second --qr-dir $I/qr --ids $I/ids.csv --allow-unconfirmed-decisions \
    > "explore/out/iban_check/attack_$name.log" 2>&1
  echo "$name: $(grep -h '^calls:' explore/out/iban_check/attack_$name.log)"
done
