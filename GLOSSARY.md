# Glossary

Terms for the Fairweather claims checker. Use these terms in code, documents, and replies.

## Parties

**Policyholder**:
The person or organization that holds the policy with Fairweather.
_Avoid_: Customer, client, insured.

**Claimant**:
The person or organization that submits a claim. A claimant can be the policyholder, a broker, or an authorized representative.
_Avoid_: Customer, user.

**Broker**:
An intermediary that Fairweather authorizes to submit claims for a policyholder.
_Avoid_: Agent, partner.

**Analyst**:
A Fairweather claims analyst who reviews referrals and overrides decisions.
_Avoid_: Adjuster, reviewer.

## Policy and cover

**Policy**:
The contract record that Fairweather holds for one covered event. It names the policyholder, venue, event dates, notice deadline, limit, and coverages.
_Avoid_: Plan, contract.

**Coverage**:
The part of a policy that covers one peril. It holds the trigger, event window, payout amount, and weather station.
_Avoid_: Benefit, clause.

**Covered event**:
The named event at the named venue that the policy insures.
_Avoid_: Booking, occasion.

**Peril**:
The weather condition that can trigger a payout. The PoC supports rain and wind gust.
_Avoid_: Risk, cause.

**Trigger**:
The condition on a weather metric that makes a coverage payable. Example: rainfall above 15 mm during the event window.
_Avoid_: Rule, threshold.

**Threshold**:
The numeric value in a trigger. The comparator defines whether the threshold is strict.
_Avoid_: Limit.

**Event window**:
The local start and end time when the trigger is measured and cover applies. A coverage can have more than one event window.
_Avoid_: Period, duration.

**Limit**:
The maximum amount the policy can pay.
_Avoid_: Cap, coverage amount.

**Payout amount**:
The fixed amount that a coverage pays when its trigger is met. The PoC product uses a fixed payout for each trigger.
_Avoid_: Loss, settlement.

**Policy match**:
The link between a claim and one policy, by policy number or by fallback signals.
_Avoid_: Lookup, identification.

## Weather

**Weather observation**:
A measured hourly value for a metric at a weather station. Hourly values are labelled by the start of the hour in local time.
_Avoid_: Weather data point, reading.

**Weather station**:
The named source location for weather observations in a coverage.
_Avoid_: Source, provider.

**Weather source**:
The provider that supplies weather observations. The PoC uses a synthetic fixture source and plans a licensed provider adapter.
_Avoid_: Feed.

**Event time zone**:
The IANA time zone that applies to the venue and the event window.
_Avoid_: Local time.

## Claims and decisions

**Claim**:
A demand for payout that a claimant submits through one channel. A claim starts as a source document and becomes structured facts after extraction.
_Avoid_: Request, case, ticket.

**Source document**:
The original claim text and metadata as received from the web form, email, or broker.
_Avoid_: Raw data, message.

**Material field**:
A claim fact that the decision needs and that the policy record cannot supply. Examples are the claimed amount and the event day for a multi-day policy.
_Avoid_: Required field, mandatory field.

**Extraction**:
The structured facts taken from a source document, each with a confidence value and an evidence quote.
_Avoid_: Parsing, reading.

**Duplicate submission**:
A repeat claim from the same sender with the same policy, peril, event window, and amount, and no new facts.
_Avoid_: Resend, repeat claim.

**Decision**:
The outcome for a claim together with its reason codes, facts, evidence, and explanation. A decision is never edited. A new decision can supersede it.
_Avoid_: Verdict, result.

**Outcome**:
One of five values: pay, reject, request information, refer to analyst, or duplicate.
_Avoid_: Status, action.

**Reason code**:
A fixed machine-readable code that names the rule behind a decision.
_Avoid_: Error code, label.

**Referral**:
A decision that sends a claim to the analyst queue for a human decision.
_Avoid_: Escalation, handoff.

**Explanation**:
The plain-language text shown to a claimant or analyst. Every fact and number in it must exist in the decision record.
_Avoid_: Summary, rationale.

**Draft decision email**:
The template-rendered email for a decision. It waits in the analyst queue and does not go to the claimant before approval.
_Avoid_: Reply, response.

**Evidence**:
A link from a decision fact to the claim text, policy term, or weather observation that supports it.
_Avoid_: Proof, citation.

**Decision record**:
The stored decision, its inputs, versions, and reviewer state. Records are append-only.
_Avoid_: Audit log, history.
