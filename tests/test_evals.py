from dispute_triage.sample_data import ROWS
from evals.cases import CASES
from evals.run import evaluate


def test_cases_name_real_payments_of_that_customer():
    owner = {row[0]: row[1] for row in ROWS}
    for c in CASES:
        assert all(owner[i] == c.inputs.customer_id for i in c.expected_output.transaction_ids)


async def test_baseline_runs_on_every_case():
    report = await evaluate(model=None)
    assert len(report.cases) == len(CASES)
    assert not report.failures
