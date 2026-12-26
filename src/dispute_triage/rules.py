"""What happens next. Plain code, so it can be read, tested and changed without a model."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from .agent import Category
from .db import PaymentStatus, Transaction

# Invented limits for the demo.
DISPUTE_WINDOW = timedelta(days=120)
AUTO_LIMIT_CENTS = 200_00


class NextStep(StrEnum):
    OPEN_DISPUTE = "open_dispute"
    EXPLAIN_PENDING = "explain_pending"
    ASK_CUSTOMER = "ask_customer"
    HUMAN_REVIEW = "human_review"


@dataclass(frozen=True)
class Decision:
    next_step: NextStep
    why: str


def _person(why: str) -> Decision:
    return Decision(NextStep.HUMAN_REVIEW, why)


def decide(category: Category, payments: Sequence[Transaction], now: datetime) -> Decision:
    # Possible fraud goes to a person first, even if we don't know which payment it is.
    if category is Category.UNAUTHORISED:
        return _person("possible fraud")
    if category is Category.UNCLEAR:
        return _person("the message is unclear")
    if not payments:
        return Decision(NextStep.ASK_CUSTOMER, "no single payment matches")

    statuses = {p.status for p in payments}
    if category is Category.PENDING:
        if statuses == {PaymentStatus.PENDING}:
            return Decision(NextStep.EXPLAIN_PENDING, "the payment has not settled")
        return _person("described as pending, but the payment is not")

    if statuses != {PaymentStatus.SETTLED}:
        return _person("a payment has not settled")
    if any(now - p.made_at > DISPUTE_WINDOW for p in payments):
        return _person("older than the dispute window")
    if sum(p.amount_cents for p in payments) > AUTO_LIMIT_CENTS:
        return _person("above the automatic limit")
    if category is Category.DUPLICATE and (
        len(payments) < 2 or len({(p.merchant, p.amount_cents) for p in payments}) != 1
    ):
        return _person("the charges are not identical")
    return Decision(NextStep.OPEN_DISPUTE, "all checks passed")


# The customer only ever sees these texts, so the model can't promise anything.
REPLIES = {
    NextStep.OPEN_DISPUTE: "We have opened a dispute for this payment and will write to you "
    "when there is news.",
    NextStep.EXPLAIN_PENDING: "This payment is still pending. The amount can change or disappear "
    "until the merchant completes it.",
    NextStep.ASK_CUSTOMER: "We could not tell which payment you mean. Please send us the "
    "merchant, the date and the amount.",
    NextStep.HUMAN_REVIEW: "We have passed your message to a colleague, who will contact you.",
}
