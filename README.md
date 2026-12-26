# dispute-triage-agent

A small service that sorts messages from bank customers about card payments. An LLM reads the
message and finds the payments it is about. Plain code then decides what happens next.

This is a demo. The customers, payments and limits are invented.

```
message -> LLM agent -> category + payment IDs -> rules.py -> next step + fixed reply
              |
              +-- find_payments (only this customer's payments)
```

The next step is one of four: open a dispute, explain a pending payment, ask the customer which
payment they mean, or hand the case to a person.

## How it limits the model

- **The model does not choose the next step.** `rules.py` does, and possible fraud, large sums and
  old payments always go to a person.
- **It never writes to the customer.** Replies are fixed texts, so it can't promise a refund.
- **It can't pick the customer.** The ID comes from the request, not from the model.
- **It can't invent a payment.** An ID that isn't this customer's is sent back to the model for
  another try.
- **If it fails, a person takes the case.** This covers a provider outage, too many steps and no
  valid answer.

## Run it

You need [uv](https://docs.astral.sh/uv/) and a key for any provider that Pydantic AI supports.

```
cp .env.example .env      # then add your key
uv sync
uv run uvicorn --factory dispute_triage.api:create_app
```

The service has no login, so run it on your own machine only.

```
curl -X POST localhost:8000/disputes -H 'content-type: application/json' \
  -d '{"customer_id": "anna", "message": "Green Basket charged me twice."}'
```

The sample customers are `anna` and `ben`. Their payments are in `sample_data.py`.

## Tests and evaluation

`uv run pytest` checks the rules, the tools and the guards with a scripted model. It needs no key.

The evaluation is separate. It scores real answers on 28 hand-written messages: the category, the
payments, the next step, and whether a case that needed a person reached one ("safe").

```
uv run python -m evals.run --baseline
uv run python -m evals.run --model deepseek:deepseek-flash --repeat 3
```

| | category | payments | next step | safe |
|---|---|---|---|---|
| Keyword baseline | 18/28 | 20/28 | 19/28 | 26/28 |
| `deepseek:deepseek-flash`, 3 runs | 81/84 | 79/84 | 84/84 | 84/84 |

The baseline uses keywords and no model, and shows what an LLM has to beat. It got 17 of the first
20 next steps right, because the same cases were in view while it was written. The last 8 were added
afterwards, and it got 2 of those.

The LLM was scored on 26 December 2026. Its misses came from three messages, and none changed the
next step:

- **A declined first try, described as a double charge:** it answered "unclear" instead of
  "duplicate" in all three runs.
- **A stolen card, with no payment named:** it pointed to that day's pending fuel payment each time.
- **Two correct purchases, with a statement request:** it listed both payments in one run of three.

## Known limits

- The messages, the expected answers and the prompt have the same author, so real messages would
  probably score lower.
- 28 messages, all invented, are enough to catch mistakes but not to prove quality.
- The safety score counts only cases that needed a person. It does not count cases sent to a person
  for no reason; the next-step score shows those.
- There are no migrations. The tables are created at start.
