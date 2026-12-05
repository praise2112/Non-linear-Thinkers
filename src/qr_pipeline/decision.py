"""Apply the payment policy to the completed control results."""

from dataclasses import dataclass

from utils.constants import Disposition

from .checks import RuleHit


@dataclass(frozen=True)
class Decision:
    decision: str
    reason: str


def decide(hits: list[RuleHit]) -> Decision:
    if hits:
        reason = "\n".join(f"{hit.rule}: {hit.evidence}" for hit in hits)
        return Decision(Disposition.NOT_PAY.value, reason)
    return Decision(Disposition.PAY.value, "All controls passed.")
