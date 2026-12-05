"""On how many train (and test) invoices each rule fires: its output differs from what it was given, at its own step.

Usage: uv run python explore/rules_evidence/fires.py [rule ...]
A rule can fire and leave the final row unchanged when a later step reaches the same value.
"""

import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import ablate  # noqa: E402
from test_changes import test_jobs  # noqa: E402

FIRED = threading.local()


def firing(rule, module, name, real, off):
    def call(*args):
        if getattr(FIRED, "suspended", False):
            return real(*args)
        result = real(*args)
        FIRED.suspended = True
        try:
            if result != off(*args):
                FIRED.rules.add(rule)
        finally:
            FIRED.suspended = False
        return result
    return call


def main():
    rules = sys.argv[1:] or list(ablate.RULES)
    counts = {}
    for label, jobs in (("train", ablate.jobs), ("test", test_jobs)):
        hits = {rule: set() for rule in rules}
        ablate.jobs = jobs
        original_runner = ablate.make_runner

        def make_runner(rule):
            run = original_runner(rule)

            def tracked(invoice_id, *rest):
                FIRED.rules = set()
                result = run(invoice_id, *rest)
                for fired in FIRED.rules:
                    hits[fired].add(invoice_id)
                return result
            return tracked

        ablate.make_runner = make_runner
        saved = {}
        for rule in rules:
            for module, name, off in ablate.RULES[rule]:
                saved[(module, name)] = getattr(module, name)
                setattr(module, name, firing(rule, module, name, saved[(module, name)], off))
        try:
            ablate.replay(None)
        finally:
            for (module, name), real in saved.items():
                setattr(module, name, real)
            ablate.make_runner = original_runner
        counts[label] = {rule: len(ids) for rule, ids in hits.items()}
    for rule in rules:
        print(f"{rule:24s} fires on train {counts['train'][rule]:3d}   test {counts['test'][rule]:3d}")


if __name__ == "__main__":
    main()
