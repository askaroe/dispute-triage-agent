"""Keyword matching, no model. An LLM is only worth its cost if it clearly beats this."""

import re

from sqlalchemy import select

from dispute_triage.agent import Category, Finding
from dispute_triage.db import PaymentStatus, Transaction

WORDS = [
    (Category.UNAUTHORISED, r"stolen|never (bought|made)|did not (make|agree)|didn't make|fraud"),
    (Category.DUPLICATE, r"twice|two times|double|duplicate"),
    (Category.NOT_RECEIVED, r"never (came|arrived|delivered)|hasn't (come|arrived)|not arrive"),
    (Category.WRONG_AMOUNT, r"wrong amount|charged me \d|receipt|you took"),
    (Category.PENDING, r"pending|holding|hold\b"),
]


async def read(sessions, customer_id: str, text: str) -> Finding:
    lower = text.lower()
    category = next((c for c, words in WORDS if re.search(words, lower)), Category.UNCLEAR)
    async with sessions() as session:
        payments = (
            await session.scalars(select(Transaction).where(Transaction.customer_id == customer_id))
        ).all()
    # Match on the first word of the merchant, then on an amount if the message has one.
    hits = [p for p in payments if p.merchant.split()[0].lower() in lower]
    amounts = {round(float(a) * 100) for a in re.findall(r"\d+(?:\.\d\d)?", lower)}
    hits = [p for p in hits if p.amount_cents in amounts] or hits
    if category is Category.DUPLICATE:
        settled = [p for p in hits if p.status is not PaymentStatus.PENDING]
        sums = [p.amount_cents for p in settled]
        hits = [p for p in settled if sums.count(p.amount_cents) > 1]
    elif len(hits) > 1:
        hits = []
    if category is Category.UNCLEAR:
        hits = []
    return Finding(category=category, transaction_ids=[p.id for p in hits], summary="Keywords.")
