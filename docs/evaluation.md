# Evaluation

The evaluation checks two things: decision correctness and operational fit. Fixtures prove the rules. A gold set of real season claims proves the system against Fairweather's actual book.

## Fixture regression set

`fixtures/expected-decisions.json` holds the expected result for each synthetic claim. Every change to rules, prompts, policy records, or adapters runs this set.

| Claim | Expected outcome | Primary reason | What it tests |
| --- | --- | --- | --- |
| `CLM-2026-001` | `pay` | `trigger_met` | Como wedding, rain above threshold. |
| `CLM-2026-002` | `pay` | `trigger_met` | Missing policy number matched. Day 2 window selected. Wind trigger met. |
| `CLM-2026-003` | `refer_to_analyst` | `amount_exceeds_limit` | Over-limit amount, finance sender not listed. Early eligibility branch. No weather call. |
| `CLM-2026-004` | `reject` | `peril_not_covered` | Wind claim on a rain-only policy. Early reject. No weather call. |
| `CLM-2026-005` | `reject` | `trigger_not_met` | Rain of 15.0 mm against strict `> 15`. Trigger branch reject. |
| `CLM-2026-006` | `refer_to_analyst` | `weather_data_incomplete` | Four missing weather hours. Must not treat the gap as zero. |
| `CLM-2026-007` | `pay` | `trigger_met` | Amsterdam rain above threshold. |
| `CLM-2026-008` | `duplicate` | `duplicate_submission` | Resend with a new Message-ID and no new fact. Links claim 007. |
| `CLM-2026-009` | `refer_to_analyst` | `ambiguous_policy_match` | Barcelona venue and date match two active policies. |
| `CLM-2026-010` | `request_information` | `missing_material_field` | Cologne claim with no claimed amount. Early request branch. |

Also assert:

- The Como decision carries a payout of €18,000 and a weather evidence link.
- The Lyon decision carries day 2 only, not the two-day maximum.
- The Edinburgh decision records observed value 15.0 and comparator `>`.
- The Valencia claim has no weather evidence item because it stopped at the eligibility branch.
- The duplicate claim does not create a second decision record.
- Every number in the draft email exists in the decision record.

## Gold set

The fixture set is not enough to prove accuracy. Build a gold set from the 2026 season claims.

1. Fairweather exports 50 to 100 real claims with policies, weather records, and the final analyst decision.
2. A senior analyst labels each claim with the outcome, primary reason, claimed amount, event window, and missing fields. A second analyst labels a sample. The claims lead resolves disagreements.
3. Run the system against the gold set with the stub adapter and the real LLM adapter.
4. Review every mismatch by hand. Add new edge cases to the fixture set after each review.

Until the gold set exists, report fixture accuracy only. Do not present fixture results as production accuracy. The fixture weather is synthetic.

## Metrics

These targets are proposals for Fairweather to approve.

| Metric | Definition | Target |
| --- | --- | --- |
| Decision agreement | Share of claims where system outcome and primary reason match the gold decision. | At least 95%. |
| False pay | Share of gold non-payable claims that receive `pay`. | 0 on the gold set. |
| False reject | Share of gold payable claims that receive `reject`. | At most 2%. |
| Material extraction accuracy | Share of material fields extracted with the correct value. | At least 98% per field. |
| Missing-policy match accuracy | Share of claims without a policy number resolved to one correct policy. | At least 95%. |
| Duplicate precision | Share of duplicate decisions that are true repeats. | At least 98%. |
| Duplicate recall | Share of true repeats detected as duplicate. | At least 95%. |
| Explanation grounding | Share of numeric facts in explanations and drafts traceable to the decision record. | 100%. |
| Referral rate | Share of claims sent to an analyst. Track by reason, not as a target to push down. | Monitor and review. |
| Analyst time per claim | Median analyst minutes from queue entry to review. Compare with the manual baseline. | At least 60% reduction. |
| Decision latency | Median time from claim intake to draft in the analyst queue. | Under 5 minutes for straight-through cases. |
| Reviewer override rate | Share of decisions changed by an analyst. | Under 5% after tuning. |

## Test levels

### 1. Rules engine unit tests

- Use claim facts, policy records, and weather fixtures. No AWS and no LLM.
- Cover each reason code, strict comparator boundaries, time-zone conversion, hourly window selection, gaps, station distance, duplicate check, and idempotency key.

### 2. LLM adapter contract tests

- One test suite runs against `stub`, `openrouter`, and `bedrock`.
- The suite checks the response schema, evidence quote validation, confidence values, timeout behavior, and failure path to a referral.
- Use synthetic claim text only. OpenRouter tests use the dedicated key and a low number of calls.
- Bedrock tests run in the AWS test account with the selected model.

### 3. Step Functions orchestration tests

- Policy eligibility failure reaches the early branch and makes no weather call.
- A failed trigger reaches the reject branch after a weather call.
- An incomplete policy check returns request information or analyst referral without weather.
- A weather provider error catches to the analyst referral path.
- An agent or weather Lambda error catches to `processing_error` and never pays.
- An analyst override appends a new decision and leaves the original record.
- A repeated SES Message-ID or API idempotency key starts no second claim or execution.

### 4. AWS Emulator integration tests

- Run Terraform against the emulator and exercise DynamoDB, S3, SQS, and Lambda shape.
- Use the stub LLM adapter because the emulator has no model inference.
- Use OpenRouter only for a separate local LLM run with the provided key.
- The emulator does not enforce IAM. Treat IAM checks as untested there.

### 5. Real AWS checks

- Deploy to a non-production AWS account.
- Run negative IAM tests. Confirm the workflow role cannot update or delete a decision item. Confirm the API role cannot read the LLM secret.
- Verify strong IAM evaluation on the decision writer.
- Verify the AgentCore Runtime invocation and Bedrock provider.
- Verify the SES receipt rule stores a raw test email and delivers the SQS notification.

## Acceptance gate

The PoC stays in shadow mode until all of these are true.

1. The fixture regression set passes in full with the stub adapter.
2. The gold set meets decision agreement, false pay, false reject, and extraction targets.
3. Every explanation and draft in the audited sample passes grounding.
4. No error path produced a pay decision in tests or shadow mode.
5. Fairweather signs off on referral thresholds, notice deadline, and the fixed payout assumption.
6. Legal and data protection review approves the LLM providers, retention, and human review flow.
7. A named analyst owns the queue and confirms overrides.

After the gate, Fairweather can allow straight-through sending for selected low-risk cases. The pilot starts with 100% analyst review of every draft, including pay and reject.
