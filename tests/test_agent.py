"""The agent with a scripted model: checks our tools and guards, not how clever a model is."""

from pydantic_ai import ModelHTTPError
from pydantic_ai.messages import ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from dispute_triage.rules import NextStep
from dispute_triage.service import triage
from evals.run import NOW


class Script:
    """Plays the given (tool, arguments) calls in order and keeps what the agent sent back."""

    def __init__(self, *calls):
        self.calls = list(calls)
        self.seen = []
        self.model = FunctionModel(self.respond)

    def respond(self, messages, info):
        self.seen.append(messages[-1].parts)
        name, args = self.calls.pop(0)
        if name == "answer":
            name = info.output_tools[0].name
        return ModelResponse(parts=[ToolCallPart(name, args)])

    def parts(self, kind):
        return [p for parts in self.seen for p in parts if isinstance(p, kind)]


def answer(category, *ids):
    return "answer", {"category": category, "transaction_ids": list(ids), "summary": "A summary."}


async def test_looks_up_payments_and_opens_a_dispute(sessions):
    script = Script(
        ("find_payments", {"merchant": "green basket"}), answer("duplicate", "tx-101", "tx-102")
    )
    finding, decision = await triage(sessions, script.model, "anna", "Charged twice", NOW)
    [rows] = script.parts(ToolReturnPart)
    assert [r.id for r in rows.content] == ["tx-101", "tx-102", "tx-103"]
    assert finding.transaction_ids == ["tx-101", "tx-102"]
    assert decision.next_step == NextStep.OPEN_DISPUTE


async def test_tool_shows_only_this_customers_payments(sessions):
    script = Script(("find_payments", {"days_back": 400}), answer("unclear"))
    await triage(sessions, script.model, "ben", "Hello", NOW)
    [rows] = script.parts(ToolReturnPart)
    assert len(rows.content) == 8
    assert all(r.id.startswith("tx-2") for r in rows.content)


async def test_percent_sign_is_not_a_wildcard(sessions):
    script = Script(("find_payments", {"merchant": "%"}), answer("unclear"))
    await triage(sessions, script.model, "ben", "Hello", NOW)
    assert script.parts(ToolReturnPart)[0].content == []


async def test_another_customers_payment_is_sent_back(sessions):
    script = Script(answer("not_received", "tx-101"), answer("not_received", "tx-203"))
    finding, _ = await triage(sessions, script.model, "ben", "Never came", NOW)
    assert "tx-101" in script.parts(ToolReturnPart)[0].content
    assert finding.transaction_ids == ["tx-203"]


async def test_repeated_id_does_not_count_as_a_duplicate_charge(sessions):
    script = Script(answer("duplicate", "tx-101", "tx-101"))
    finding, decision = await triage(sessions, script.model, "anna", "Charged twice", NOW)
    assert finding.transaction_ids == ["tx-101"]
    assert decision.next_step == NextStep.HUMAN_REVIEW


async def test_person_takes_over_when_the_model_keeps_inventing(sessions):
    script = Script(*[answer("not_received", "tx-999")] * 6)
    _, decision = await triage(sessions, script.model, "ben", "Never came", NOW)
    assert (decision.next_step, decision.why) == (NextStep.HUMAN_REVIEW, "the model failed")


async def test_person_takes_over_when_the_model_never_answers(sessions):
    script = Script(*[("find_payments", {})] * 20)
    _, decision = await triage(sessions, script.model, "ben", "Never came", NOW)
    assert decision.why == "the model failed"
    assert len(script.seen) == 6


async def test_person_takes_over_when_the_provider_is_down(sessions):
    def down(messages, info):
        raise ModelHTTPError(503, "test")

    _, decision = await triage(sessions, FunctionModel(down), "ben", "Never came", NOW)
    assert decision.why == "the model failed"
