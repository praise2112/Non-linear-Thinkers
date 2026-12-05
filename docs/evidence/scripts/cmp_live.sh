#!/bin/bash
# Usage: explore/cmp_live.sh <max gateway requests>
# Runs the three pipelines live on the comparison invoices, one invoice at a time, round-robin
# (the order of v22 and v23 alternates per invoice), each pipeline with its own fresh Apertus cache.
set -uo pipefail
R=${WORKSPACE:?}
O=$R/explore/out/compare_pipelines
IN=$O/inputs
MAX=$1
cd "$R"
run() {  # pipeline name, invoice id
    local name=$1 id=$2 extra=()
    case $name in
        v22) extra=(--second-text-dir "$IN/second") ;;
        v23) extra=(--second-text-dir "$IN/second" --qr-dir "$IN/qr") ;;
        aditya) extra=(--pdf-evidence --second-text-dir "$IN/aditya_second") ;;
    esac
    mkdir -p "$O/live_$name/ids"
    printf 'id\n%s\n' "$id" > "$O/live_$name/ids/$id.csv"
    uv run python explore/cmp_instrument.py "$R/explore/wt_cmp_$name" "$O/live_$name.calls.jsonl" "$O/budget_live.txt" "$MAX" \
        -m invoice_pipeline --text-dir "$IN/text" "${extra[@]}" --ids "$O/live_$name/ids/$id.csv" \
        --out "$O/live_$name/$id.csv" --cache-dir "$O/live_$name/cache" --workers 1 >> "$O/live_$name.log" 2>&1
    echo "$(date +%T) $name $id exit=$? spent=$(cat "$O/budget_live.txt")"
}
index=0
for id in $(tail -n +2 "$O/ids20.csv"); do
    if (( index % 2 == 0 )); then order=(v22 v23 aditya); else order=(v23 v22 aditya); fi
    for name in "${order[@]}"; do run "$name" "$id"; done
    index=$((index + 1))
done
