"""How many of the 200 unlabelled test rows each rule changes (no truth used: only whether the row differs).

Usage: uv run python explore/rules_evidence/test_changes.py [rule ...]
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import ablate  # noqa: E402

TEST_TEXTS = ablate.ROOT / "explore/out/ocr_lighton/test4"
TEST_SECOND = ablate.BAKE / "paddle_v6_test"


def test_jobs():
    return [(path.stem, TEST_TEXTS, TEST_SECOND) for path in sorted(TEST_TEXTS.glob("*.txt"))]


def main():
    ablate.jobs = test_jobs
    on = ablate.replay(None)
    print("baseline misses", sum(result[0] is None for result in on.values()))
    for rule in sys.argv[1:] or list(ablate.RULES):
        off = ablate.replay(rule)
        misses = sum(result[0] is None for result in off.values())
        changed = [invoice_id for invoice_id, result in off.items() if result[0] is not None
                   and (result[0].model_dump() != on[invoice_id][0].model_dump() or result[1] != on[invoice_id][1])]
        decisions = sum(off[invoice_id][1] != on[invoice_id][1] for invoice_id in changed)
        print(f"{rule:24s} test rows changed {len(changed):3d}  decisions changed {decisions}  misses {misses}", flush=True)


if __name__ == "__main__":
    main()
