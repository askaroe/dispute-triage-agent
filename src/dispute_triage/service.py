import logging
from datetime import datetime

from pydantic_ai import AgentRunError, UsageLimits
from pydantic_ai.models import Model
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from .agent import Category, Deps, Finding, agent
from .db import DisputeRecord, Transaction
from .rules import Decision, NextStep, decide

log = logging.getLogger(__name__)

LIMITS = UsageLimits(request_limit=6)


async def triage(
    sessions: async_sessionmaker[AsyncSession],
    model: Model | str,
    customer_id: str,
    message: str,
    now: datetime,
) -> tuple[Finding, Decision]:
    """Read the message with the model, then decide with the rules. Saves nothing."""
    try:
        result = await agent.run(
            message, model=model, deps=Deps(sessions, customer_id, now), usage_limits=LIMITS
        )
    except AgentRunError:
        # Provider down, too many steps or no valid answer: a person takes the case.
        log.exception("the model gave no usable answer")
        finding = Finding(
            category=Category.UNCLEAR, transaction_ids=[], summary="The model gave no answer."
        )
        return finding, Decision(NextStep.HUMAN_REVIEW, "the model failed")

    finding = result.output
    async with sessions() as session:
        payments = (
            await session.scalars(
                select(Transaction).where(
                    Transaction.id.in_(finding.transaction_ids),
                    Transaction.customer_id == customer_id,
                )
            )
        ).all()
    return finding, decide(finding.category, payments, now)


async def save(
    sessions: async_sessionmaker[AsyncSession],
    customer_id: str,
    message: str,
    finding: Finding,
    decision: Decision,
    now: datetime,
) -> DisputeRecord:
    record = DisputeRecord(
        customer_id=customer_id,
        message=message,
        category=finding.category,
        next_step=decision.next_step,
        why=decision.why,
        summary=finding.summary,
        transaction_ids=finding.transaction_ids,
        created_at=now,
    )
    async with sessions() as session:
        session.add(record)
        await session.commit()
        await session.refresh(record)
    return record
