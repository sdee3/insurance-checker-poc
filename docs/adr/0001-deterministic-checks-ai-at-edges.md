# Deterministic checks, AI at the edges

A claims decision must be reproducible, auditable, and tied to exact policy terms and weather values. An LLM can read messy emails and draft wording, but it cannot own eligibility or arithmetic.

The system puts orchestration and branches in AWS Step Functions. Typed code performs policy eligibility checks and the trigger comparison. Step Functions invokes a Bedrock AgentCore Runtime agent for one task: extract structured claim facts, map them to Coverage and Trigger records, and return JSON. A fixed template renders the draft decision email. An LLM may improve the wording only behind a grounding check that rejects numbers or facts not in the decision record. One LLM adapter supports `bedrock` on AWS, `openrouter` for local and PoC calls, and `stub` for tests.

The alternatives were a full LLM agent that decides, and no AI at all. An LLM that decides can invent facts, cannot be unit tested against thresholds, and complicates the audit trail. A fully manual intake path gives up on the messy broker and claimant emails that cause the backlog. The chosen split gives repeatable decisions and keeps the LLM in the two places where it helps.

Consequences:

- The rules engine has no network or LLM call. It is a pure function of claim facts, policy record, and weather result.
- Each decision record stores the policy version, weather response, prompt version, rule version, and model ID.
- A low-confidence extraction, weather gap, or system error becomes an analyst referral, never a payout.
- Changing the prompt, model, or rule threshold creates a new version. The fixture regression set runs on every change.
- The OpenRouter provider needs Fairweather approval for claim text because it routes requests to third-party model providers.
