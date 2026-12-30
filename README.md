# Fairweather Insurance claims checker

PoC for an AI-assisted claims checker for Fairweather Insurance. The system reads a weather insurance claim, checks it against the policy and the weather record, and returns one decision with reasons and evidence.

Status: documentation, synthetic fixtures, the OpenWeather weather adapter and mock server, an AWS infrastructure stack, the Lambda service handlers, and a React dashboard connected to the local AWS Emulator.

All policy, claim, and weather data in `fixtures/` is synthetic. The weather values are not real records.

## The problem

Fairweather sells parametric weather cover for outdoor events across Europe. Claims arrive through a web form, by email, and from brokers. Two analysts check each claim by hand against policy terms and weather records. Claims take days to decide. Customers resend claims to chase them. Mistakes happen in both directions.

## The approach

- SES receives claim email and stores the raw message in S3. API Gateway receives web form and broker submissions.
- AWS Step Functions runs one workflow per claim and owns two branches. The first branch ends early on a policy eligibility failure. The second branch compares weather against the trigger.
- An agent task on Amazon Bedrock AgentCore Runtime reads the claim text and returns structured facts with evidence quotes. The agent also maps facts to Coverage and Trigger records.
- Deterministic Lambdas check policy terms, fetch historical weather from the trusted API, compare the observed value with the Threshold in code, and write the decision.
- Every decision is an append-only record with reason codes, evidence, policy version, prompt version, and model ID.
- Every decision produces a draft email for the analyst queue. The claimant does not receive a draft before an analyst approves it.
- Duplicate submissions close as duplicates and link to the original claim. Intake is idempotent on the Message-ID and policy number.
- Missing facts produce a request for information. Uncertain, conflicting, or high-value claims go to an analyst with the reasons listed.
- The LLM sits behind one adapter with two real providers: Bedrock on AWS and OpenRouter for local and PoC checks with a dedicated key. Tests use a stub. The emulator has no model inference.

The AI boundary is a deliberate design choice. See `docs/adr/0001-deterministic-checks-ai-at-edges.md`.

## The three sample claims

| Sample claim | Expected outcome | Reason |
| --- | --- | --- |
| Garden wedding near Lake Como, 14 June 2026, €18,000 | Pay €18,000 | Rainfall of 18.6 mm in the 14:00–23:00 window is above the 15 mm trigger. |
| Broker email, two-day festival outside Lyon, €45,000 wind cover, day 2 only, no policy number | Pay €45,000 | Broker, venue, and date identify one policy. Maximum gust of 67 km/h is above the 60 km/h trigger. |
| €120,000 corporate beach offsite near Valencia, sent by the finance team | Refer to analyst | Claimed amount is above the €80,000 limit. Sender is in the policyholder domain but is not a listed contact. |

These outcomes use the synthetic fixture data in `fixtures/`. The rest of the fixture claims cover reject, request-information, duplicate, and analyst-referral paths.

## Documents

| Path | Purpose |
| --- | --- |
| `GLOSSARY.md` | Canonical terms for the domain. |
| `docs/product-brief.md` | Client context, problem, users, scope, assumptions, pilot shape. |
| `docs/decision-model.md` | Outcomes, rule order, reason codes, matching, weather checks, explanation rules. |
| `docs/architecture.md` | Logical components, Step Functions flow, AI boundary, audit, security. |
| `docs/aws-architecture.md` | AWS services, Step Functions states, data mapping, IAM, emulator constraints. |
| `docs/data-model.md` | Entities, fields, enums, fixture format. |
| `docs/evaluation.md` | Regression cases, metrics, acceptance gates, test levels. |
| `docs/risks-and-open-questions.md` | Risks and questions for Fairweather. |
| `docs/local-aws-emulator.md` | Local run guide for AWS Emulator and Terraform. |
| `docs/weather-provider.md` | OpenWeather History API adapter, response mapping, and mock server. |
| `docs/cost-estimates.md` | Monthly AWS and OpenWeather cost estimates for 20, 50, 100, and 1,000 claims. |
| `docs/adr/0001-deterministic-checks-ai-at-edges.md` | Why the rules engine decides and the LLM extracts. |
| `docs/diagrams/` | Mermaid diagrams for the system landscape, logical flow, and C4 context and containers. Open `docs/diagrams/preview.html`. |
| `fixtures/` | Synthetic policies, claims, weather observations, OpenWeather response sample, expected decisions. |
| `weather/` | OpenWeather History API client and local mock server. |
| `tests/` | Stdlib unit tests for the weather adapter and mock. |
| `infra/` | Terraform for the AWS PoC, with a local emulator endpoint override. |
| `frontend/` | React, Vite, and TypeScript demo dashboard with a mock API and rules engine. |

## Frontend dashboard

The dashboard in `frontend/` sends requests to the local AWS Emulator API Gateway. Vite proxies `/api` to the emulator with the API host header. Step Functions runs the agent, policy, weather, trigger, and decision Tasks against the emulator resources.

Start the emulator first and apply Terraform as in `docs/local-aws-emulator.md`. Terraform loads the policy records and fixtures into the emulator.

```bash
cd frontend
pnpm install
pnpm dev
```

Open the local URL that Vite prints. Use **Process all 10 sample claims** to run the fixture regression set, then open **Claims & decisions** and **Analyst queue**. All 10 outcomes match `fixtures/expected-decisions.json`.

- `POST /claims` writes the claim, stores the source document, and starts one Step Functions execution.
- `GET /claims/{claimId}` returns the claim, decisions, and drafts.
- `GET /analyst/queue` lists claims with status `awaiting_analyst_review`.
- `POST /analyst/claims/{claimId}/review` approves a draft or appends an analyst override decision.
- The request log shows each API Gateway request and response body.
- The dashboard keeps the claim list in browser memory. A page reload clears the page, not the emulator data. Restart the Vite dev server after a change to `vite.config.ts`.

## Start here

1. Read `docs/product-brief.md` for scope and assumptions.
2. Read `docs/decision-model.md` for the decision behavior.
3. Read `docs/risks-and-open-questions.md` for the decisions Fairweather must make before the pilot.
4. Run `terraform validate` under `infra/` and read `docs/local-aws-emulator.md` for local simulation.
5. Read `docs/weather-provider.md` and run `python3 -m unittest discover -s tests -v`.

## Next steps

1. Confirm the open questions, mainly the weather source, payout model, and analyst referral limits.
2. Run the fixture-backed service against the local AWS Emulator.
3. Add the real LLM adapter and run the fixture regression cases with the stub adapter.
4. Run shadow mode on the 2026 season claims with full analyst review.
5. Review the evaluation gate before any straight-through decision.
