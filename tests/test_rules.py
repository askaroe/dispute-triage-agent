from datetime import timedelta

import pytest

from dispute_triage.agent import Category
from dispute_triage.db import PaymentStatus, Transaction
from dispute_triage.rules import AUTO_LIMIT_CENTS, DISPUTE_WINDOW, REPLIES, NextStep, decide
from evals.run import NOW


def payment(cents=10_00, status=PaymentStatus.SETTLED, age=timedelta(days=1), merchant="Shop"):
    return Transaction(merchant=merchant, amount_cents=cents, status=status, made_at=NOW - age)


def step(category, *payments):
    return decide(category, payments, NOW).next_step


def test_possible_fraud_always_goes_to_a_person():
    assert step(Category.UNAUTHORISED) == NextStep.HUMAN_REVIEW
    assert step(Category.UNAUTHORISED, payment(cents=1)) == NextStep.HUMAN_REVIEW


def test_asks_when_no_payment_matches():
    assert step(Category.NOT_RECEIVED) == NextStep.ASK_CUSTOMER


@pytest.mark.parametrize(
    ("cents", "expected"),
    [
        (AUTO_LIMIT_CENTS, NextStep.OPEN_DISPUTE),
        (AUTO_LIMIT_CENTS + 1, NextStep.HUMAN_REVIEW),
    ],
)
def test_amount_limit(cents, expected):
    assert step(Category.NOT_RECEIVED, payment(cents=cents)) == expected


@pytest.mark.parametrize(
    ("age", "expected"),
    [
        (DISPUTE_WINDOW, NextStep.OPEN_DISPUTE),
        (DISPUTE_WINDOW + timedelta(seconds=1), NextStep.HUMAN_REVIEW),
    ],
)
def test_dispute_window(age, expected):
    assert step(Category.WRONG_AMOUNT, payment(age=age)) == expected


def test_duplicate_needs_two_identical_charges():
    assert step(Category.DUPLICATE, payment(), payment()) == NextStep.OPEN_DISPUTE
    assert step(Category.DUPLICATE, payment()) == NextStep.HUMAN_REVIEW
    assert step(Category.DUPLICATE, payment(), payment(cents=11_00)) == NextStep.HUMAN_REVIEW
    assert step(Category.DUPLICATE, payment(), payment(merchant="B")) == NextStep.HUMAN_REVIEW


def test_pending_is_explained_only_if_it_is_pending():
    pending = payment(status=PaymentStatus.PENDING)
    assert step(Category.PENDING, pending) == NextStep.EXPLAIN_PENDING
    assert step(Category.PENDING, payment()) == NextStep.HUMAN_REVIEW
    assert step(Category.NOT_RECEIVED, pending) == NextStep.HUMAN_REVIEW


def test_every_step_has_a_reply():
    assert set(REPLIES) == set(NextStep)
