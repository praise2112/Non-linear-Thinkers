#!/bin/bash
# Part C: earlier fresh LightOn test texts, Apertus answers seeded from the sub-v23 cache (misses go to the gateway).
cd ${WORKSPACE:?}
r() { uv run python explore/variance/run.py "$1" --text-dir "$2" --second-text-dir "$3" --qr-dir explore/out/submissions/upload_sub-v23/qr_test --cache-dir "$4"; }
( r ocr1_lighton repo/.cache/ocr/test explore/out/submissions/upload_sub-v23/second_ocr_test explore/out/variance/ocr_cache1
  r ocr1_full repo/.cache/ocr/test explore/out/variance/inputs/second_fresh1 explore/out/variance/ocr_cache1 ) &
( r ocr2_lighton repo/.cache/ocr/test_fastjob explore/out/submissions/upload_sub-v23/second_ocr_test explore/out/variance/ocr_cache2
  r ocr2_full repo/.cache/ocr/test_fastjob explore/out/variance/inputs/second_fresh2 explore/out/variance/ocr_cache2 ) &
wait
