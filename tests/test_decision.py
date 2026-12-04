from invoice_pipeline.checks import RuleHit
from invoice_pipeline.decision import decide


def test_all_controls_pass():
    assert decide([]).decision == "pay"


def test_any_failure_holds_payment_and_preserves_evidence():
    hits = [RuleHit("iban_mismatch", "Different bank account"),
            RuleHit("already_paid", "Previously paid invoice")]
    for failures in ([hits[0]], hits):
        decision = decide(failures)
        assert decision.decision == "not_pay"
        for hit in failures:
            assert hit.rule in decision.reason
            assert hit.evidence in decision.reason
