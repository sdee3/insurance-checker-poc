# Architecture

This document describes the logical components of the claims checker. `docs/aws-architecture.md` maps them to AWS services. Terraform for the AWS design lives under `infra/`.

## Design principles

- AWS Step Functions owns the flow and the two branches.
- Deterministic code owns policy eligibility checks and the trigger comparison.
- The LLM extracts claim facts from unstructured text and drafts email wording. It does not decide eligibility, weather, or payout.
- The policy record is the source of truth for terms, windows, amounts, and the weather station.
- A missing fact never becomes an assumption. A missing weather value never becomes zero.
- Every decision is append-only and reproducible from its inputs, rule version, model ID, and prompt version.
- Any error or uncertainty that could lead to a wrong payout goes to an analyst.
- Every outcome, including pay and reject, produces a draft decision email for Fairweather review. The draft goes to the analyst queue, not to the claimant.
- The system does not move money.

## Components

| Component | Responsibility | Type |
| --- | --- | --- |
| SES receipt rule | Receive inbound claim email. Store the raw message in S3 and notify the intake queue through SNS. | AWS ingress |
| Email parse Lambda | Read the raw email from S3, parse sender and headers, write a Claim, and start the workflow. | Deterministic |
| API Gateway and intake route | Accept web form and broker submissions in one common shape and start the workflow. | Deterministic |
| Source document store | Keep the raw email or submission for audit. | Storage |
| Step Functions state machine | Run the claim flow and own the eligibility and trigger branches. | Orchestration |
| Agent task | Extract structured claim facts and map them to Coverage and Trigger records. Return structured JSON. | Agent with LLM adapter |
| Policy checks task | Check policy match, status, sender, notice deadline, amount, peril, event date, and window. | Deterministic |
| Weather task | Fetch historical observations for the station and event window from the trusted API. Cache the raw response in S3. | Deterministic adapter |
| Trigger task | Compare the observed metric with the Threshold in typed code. | Deterministic |
| Decision writer | Write the decision, evidence, policy version, prompt version, and model ID. Render the draft email from a fixed template and store it in S3. | Deterministic |
| Analyst queue | Present the draft decision email to an analyst for review, edit, confirm, or override. | Application |
| Notification adapter | Send an approved email to the claimant through SES outbound. | Adapter |

## Step Functions flow

```text
Claim arrives (SES email or API submission)
        │
        ▼
Start workflow ─→ [1] InvokeAgent (AgentCore Runtime / LLM adapter)
                        │ structured JSON facts
                        ▼
                  [2] PolicyChecks (Lambda, deterministic)
                        │
                        ▼
                  EligibilityChoice ── reject / request information / analyst referral ──→ RecordDecision
                        │ pass
                        ▼
                  [3] FetchWeather (Lambda → trusted historical API, raw response cached in S3)
                        │
                        ▼
                  WeatherChoice ── incomplete / provider error ──→ RecordDecision (analyst referral)
                        │ sufficient
                        ▼
                  [4] CompareTrigger (Lambda, typed arithmetic)
                        │
                        ▼
                  TriggerChoice ── met ──→ pay branch ──┐
                                 └─ not met → reject branch ──┤
                                                               ▼
                                                        RecordDecision
                                                   (DynamoDB + draft email in S3)
                                                               │
                                                               ▼
                                                     Analyst queue (step 6)
```

The two branch points live in Step Functions, not in the agent:

- **Eligibility branch** after policy checks. A policy eligibility failure ends early with `reject`, `request_information`, or `refer_to_analyst`. No weather call runs.
- **Trigger branch** after weather comparison. A failed trigger needs weather data, so it is handled here with `reject` and reason `trigger_not_met`.

## Intake channels

### Email

1. An SES receipt rule for the claims domain stores the raw message in S3 under `raw-emails/`.
2. The same receipt rule publishes a notification to an SNS topic. An SQS queue subscribes to the topic. This is the standard SES to SQS path because SES receipt actions target SNS, not SQS directly.
3. The email parse Lambda consumes the SQS message, loads the raw email from S3, and records the sender, subject, Message-ID, body, and S3 key in a Claim item.
4. The parse Lambda starts one Step Functions execution for the claim. The raw email stays in S3 for audit.

### Web form and broker submissions

API Gateway exposes `POST /claims`. The intake route normalizes the request into the same Claim shape and starts the same Step Functions workflow. A broker submission includes the broker sender identity. The broker must appear on the policy or match a broker domain.

### Idempotency

- Email intake keys the claim on the SES Message-ID, so a retry of the SQS message or Lambda does not create a second claim.
- After the agent extracts the policy number, policy checks compute the claim key from `(messageId, policyNumber)`. A matching claim key returns the existing claim instead of creating another assessment.
- API submissions use an `Idempotency-Key` header in place of the Message-ID.
- A separate duplicate check catches a claimant who resends the same claim in a new email with a new Message-ID. See `docs/decision-model.md`.

## Agent task

Step Functions invokes the agent for one task per claim. On AWS the task calls an Amazon Bedrock AgentCore Runtime agent through `InvokeAgentRuntime`. For local emulator runs and tests, the same task contract is served by the agent adapter Lambda with a configurable LLM provider.

The agent receives the claim ID and source document. It returns schema-checked JSON:

```json
{
  "claimId": "CLM-2026-002",
  "facts": {
    "policyNumber": {"value": null, "confidence": 0.0, "evidenceQuote": ""},
    "venue": {"value": "music festival outside Lyon", "confidence": 0.93, "evidenceQuote": "two-day music festival outside Lyon"},
    "eventDate": {"value": "2026-06-14", "confidence": 0.86, "evidenceQuote": "second day only"},
    "peril": {"value": "wind_gust", "confidence": 0.91, "evidenceQuote": "wind cover"},
    "claimedAmount": {"value": 45000, "confidence": 0.99, "evidenceQuote": "€45,000"}
  },
  "coverageMapping": {
    "peril": "wind_gust",
    "trigger": {"metric": "max_wind_gust_kmh", "comparator": ">", "threshold": 60, "unit": "km/h"}
  },
  "promptVersion": "extract-v1",
  "modelId": "provider/model-id"
}
```

The agent maps the claim facts to Coverage and Trigger records, but the mapping is a proposal. Policy checks use the policy record as the source of truth.

The agent does not own the branch. It must not approve, reject, or compare weather values. Instructions inside an email are untrusted claim text.

## LLM adapter

One adapter interface sits between the agent code and the LLM provider. The adapter has three providers:

| Provider | Use | Config |
| --- | --- | --- |
| `bedrock` | AWS deployment. Amazon Bedrock model invocation. | `LLM_PROVIDER`, `LLM_MODEL_ID`, AgentCore runtime role or Lambda role with `bedrock:InvokeModel`. |
| `openrouter` | Local runs and PoC calls when the emulator cannot serve model inference. | `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_MODEL_ID`, `LLM_API_KEY_SECRET_ARN`. |
| `stub` | Deterministic tests. Returns fixture-backed extraction without a network call. | `LLM_PROVIDER=stub`. |

Base URL, API key reference, and model ID come from configuration. OpenRouter is not hardcoded inside the agent. The agent sends the same task payload and expects the same structured JSON from every provider.

## Deterministic checks

### Policy checks

The policy checks Lambda runs in Step Functions after the agent returns facts and before the weather call. It uses no LLM. It checks, in order:

1. Duplicate or existing claim key `(messageId, policyNumber)`.
2. Policy match, policy status, and sender authority.
3. Venue, notice deadline, amount against limit and payout, and high-value referral.
4. Missing material fields.
5. Peril coverage, event date coverage, and covered event window.

A policy eligibility failure or missing fact ends the flow early with its outcome and reason code. No weather call runs for a rejected or incomplete policy claim.

### Weather task

The weather Lambda calls the trusted weather API for the policy station and the event window. The PoC needs historical observations, not forecasts. The OpenWeather History API adapter and its local mock are in `docs/weather-provider.md`. The raw response is cached in S3 under `weather-cache/` and linked as decision evidence.

The task checks station distance, hourly completeness, units, and source agreement. It computes the aggregate. A provider error or data gap routes the flow to `refer_to_analyst`, never to a rejection or a payout.

### Trigger comparison

The compare-trigger Lambda compares the aggregate with the policy Threshold in typed code. It returns `pay` or `reject` with the observed value, threshold, comparator, station, and window. The LLM never sees the arithmetic as an instruction and never decides the comparison.

## Decision writer and draft email

The record-decision Lambda runs for every branch. It writes one decision record with:

- outcome and reason codes
- decision facts and evidence references
- policy record version
- weather raw response S3 key and computed value
- rule version, prompt version, and model ID
- draft email reference

The draft decision email is rendered from a fixed template and stored in S3 under `drafts/`. The template fills fields from the decision record. An LLM may improve the wording only behind a check that rejects any number or fact not present in the decision record. The draft goes to the analyst queue. It is not sent to the claimant before an analyst approves it.

## Analyst queue and overrides

- Every decision in the PoC waits for analyst review. The analyst sees the draft email, the evidence, and the decision record.
- The analyst can edit the draft, approve it for sending, or override the decision with a note.
- An override appends a new decision record with `origin: analyst` and `supersedesDecisionId`. It never edits the automatic record.
- Analyst overrides are collected for weekly review and added to the evaluation set.
- In shadow mode, all outcomes go through this review. After the acceptance gate, Fairweather can allow straight-through sending for selected low-risk cases.

## Failure behavior

| Failure | Result |
| --- | --- |
| LLM timeout, invalid schema, or quote not found | Step Functions retries the agent task. After retries, the claim goes to the analyst queue with `processing_error`. |
| Policy checks exception | The claim goes to the analyst queue with `processing_error`. |
| Weather API error or data gap | `refer_to_analyst` with `weather_data_incomplete` or `processing_error`. |
| Trigger comparison exception | `refer_to_analyst` with `processing_error`. |
| Duplicate SES Message-ID or API idempotency key | No second claim or second execution. |
| Notification failure after approval | The decision stays stored. A send retry does not change the decision. |

No error path returns `pay`.

## Security and privacy

- Claim content is personal data. Collect only the fields needed for the decision. Set a retention period with Fairweather.
- Store raw emails, source documents, evidence, drafts, and decisions with encryption at rest and access limited to the service roles and analysts.
- Send only the text needed for extraction to the LLM provider. Confirm an EU data processing agreement and a no-training setting for Bedrock and OpenRouter. OpenRouter routes requests to third-party model providers, so it needs explicit approval for real claim data.
- Use least-privilege IAM roles. The decision table grants no update or delete permission to the decision writer. See `docs/aws-architecture.md`.
- Analyst routes need authentication before any pilot on real claims. The PoC infrastructure note lists this as a production gap.
- Logs record IDs, versions, outcomes, and timings. Logs do not record full claim text or API keys.

## Technology shape

- Target platform: AWS.
- Orchestration: Step Functions Standard workflow.
- Infrastructure: Terraform under `infra/`. It defines the service shape with placeholder Lambda handlers for now.
- Local simulation: AWS Emulator with the stub or OpenRouter adapter. See `docs/local-aws-emulator.md`.
- The rules engine, weather adapter, and LLM adapter are separate modules so tests can run without AWS or a model endpoint.
