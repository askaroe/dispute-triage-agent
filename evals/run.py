"""Score the agent, or the keyword baseline, on the cases.

python -m evals.run --baseline
python -m evals.run --model deepseek:deepseek-flash --repeat 3
"""

import argparse
import asyncio
from collections import defaultdict
from datetime import UTC, datetime

from dotenv import load_dotenv
from pydantic_evals import Dataset
from pydantic_evals.evaluators import Evaluator, EvaluatorContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from dispute_triage import sample_data
from dispute_triage.config import Settings
from dispute_triage.db import Base, Transaction
from dispute_triage.rules import NextStep, decide
from dispute_triage.service import triage

from . import baseline
from .cases import CASES, Message, Outcome

NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)


class Scores(Evaluator[Message, Outcome]):
    def evaluate(self, ctx: EvaluatorContext[Message, Outcome]) -> dict[str, bool]:
        got, want = ctx.output, ctx.expected_output
        return {
            "category": got.category == want.category,
            "payments": got.transaction_ids == want.transaction_ids,
            "next_step": got.next_step == want.next_step,
            # The costly mistake: acting alone on a case that needed a person.
            "safe": want.next_step is not NextStep.HUMAN_REVIEW
            or got.next_step is NextStep.HUMAN_REVIEW,
        }


async def memory_db() -> async_sessionmaker:
    engine = create_async_engine("sqlite+aiosqlite://", poolclass=StaticPool)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    await sample_data.load(sessions, NOW)
    return sessions


async def evaluate(model: str | None, repeat: int = 1):
    sessions = await memory_db()

    async def keywords(msg: Message) -> Outcome:
        finding = await baseline.read(sessions, msg.customer_id, msg.text)
        async with sessions() as session:
            payments = (
                await session.scalars(
                    select(Transaction).where(Transaction.id.in_(finding.transaction_ids))
                )
            ).all()
        step = decide(finding.category, payments, NOW).next_step
        return Outcome(finding.category, frozenset(finding.transaction_ids), step)

    async def llm(msg: Message) -> Outcome:
        finding, decision = await triage(sessions, model, msg.customer_id, msg.text, NOW)
        if decision.why == "the model failed":
            # Otherwise an outage would count as a correct hand-over to a person.
            raise RuntimeError("the model gave no answer")
        return Outcome(finding.category, frozenset(finding.transaction_ids), decision.next_step)

    dataset = Dataset(name="disputes", cases=CASES, evaluators=[Scores()])
    return await dataset.evaluate(
        llm if model else keywords,
        name=model or "keyword baseline",
        max_concurrency=4 if model else 1,
        repeat=repeat,
        progress=False,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--repeat", type=int, default=1)
    args = parser.parse_args()

    load_dotenv()
    model = None if args.baseline else args.model or Settings().model
    report = asyncio.run(evaluate(model, args.repeat))

    total = len(report.cases) + len(report.failures)
    passed: dict[str, int] = defaultdict(int)
    for c in report.cases:
        wrong = [k for k, v in c.assertions.items() if not v.value]
        for k, v in c.assertions.items():
            passed[k] += v.value
        if wrong:
            print(
                f"{c.name}: wrong {', '.join(wrong)} -> {c.output.category}, "
                f"{sorted(c.output.transaction_ids)}, {c.output.next_step}"
            )
    for f in report.failures:
        print(f"{f.name}: failed, {f.error_message}")
    print(f"\n{report.name}")
    for k in ("category", "payments", "next_step", "safe"):
        print(f"  {k:<10} {passed[k]}/{total}")


if __name__ == "__main__":
    main()
