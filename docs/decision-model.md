# Decision model

This document defines how the system turns a claim, a policy, and weather observations into one outcome with reasons and evidence.

## Outcomes

| Outcome | Meaning | Next action |
| --- | --- | --- |
| `pay` | The policy covers the claim and the trigger is met. | Draft a payment email and put it in the analyst queue. Payment execution is out of scope. |
| `reject` | A policy rule answers the claim as not payable. | Draft a rejection email with the reason and put it in the analyst queue. |
| `request_information` | The claim lacks a material fact or the sender is not verified. | Draft a request for the listed facts or confirmation and put it in the analyst queue. |
| `refer_to_analyst` | The claim needs a human decision. | Put the claim and draft in the analyst queue with the referral reasons. |
| `duplicate` | The submission repeats an existing claim and adds no new fact. | Link it to the original claim and put a draft status reply in the analyst queue. |

A duplicate is a disposal outcome for a repeat submission. It is not a finding that the original claim is invalid.

Every outcome produces a draft decision email for Fairweather review. The analyst queue receives the draft. The claimant does not receive it before an analyst approves it.

## Inputs

The rules engine uses three inputs.

1. The structured claim facts from the agent task, with confidence and evidence quotes.
2. The policy record. The policy is the source of truth for terms, windows, amounts, and the weather station.
3. Weather observations for the policy station and the event window.

The engine never reads policy terms from claim text. Claim text can point to a policy or a term, but the policy record supplies the term.

## Rule order

The first rule that produces a final outcome stops the assessment. Supporting reasons are still collected and stored. A system error never produces a pay decision. It produces a referral with reason code `processing_error`.

The rule order maps to the Step Functions flow as follows:

- **Intake and agent:** Steps 1 and 2 below run after the agent returns structured facts.
- **Policy check phase:** Steps 1 through 5 run in the `policy-checks` task. A non-pass outcome ends the flow at the eligibility branch. No weather call runs.
- **Weather and trigger phase:** Steps 6 and 7 run after the weather call. A failed trigger rejects at the trigger branch because it needs weather data.

### Step 1: Idempotency and duplicate check

First check the claim key `(messageId, policyNumber)`. A claim with the same key is the same submission, so the system returns the existing claim and does not create a second assessment.

Then find an existing claim with the same sender email, policy, peril, event window, and claimed amount. If the text similarity is high and the submission adds no new fact, return `duplicate` with reason `duplicate_submission` and link the original claim.

A repeat submission that adds a new fact is not a duplicate. The system links it to the original claim and assesses it again. If the original claim is already paid, the new submission goes to an analyst.

### Step 2: Policy match

| Situation | Result |
| --- | --- |
| A policy number is present and exists | Use that policy. |
| The policy number points to a policy that contradicts the venue or event date | `refer_to_analyst` with `policy_conflict`. |
| The policy number is missing or unknown | Use fallback matching. |
| Fallback finds one policy | Use that policy. |
| Fallback finds more than one policy | `refer_to_analyst` with `ambiguous_policy_match`. |
| Fallback finds no policy | `request_information` with `policy_not_identified`. |
| The matched policy is cancelled or inactive | `reject` with `policy_inactive`. |

Fallback matching uses these signals:

- Sender email is a listed contact on the policy or on the broker record.
- Sender email domain equals the policyholder domain or broker domain.
- Venue text matches the policy venue name, address, or alias.
- Claim event date falls on a policy event date.

A candidate policy needs at least two matching signals. One strong identity signal is enough when a listed sender contact maps to exactly one policy. Do not use the claimed amount as a matching signal. The amount is one of the facts under check.

### Step 3: Referral triggers

Run these checks as soon as the policy is matched. They run before coverage rejection and before completeness checks. A claim that needs a human should reach an analyst early.

| Order | Condition | Reason code |
| --- | --- | --- |
| 1 | Two source documents or two extracted fields conflict on a material fact | `conflicting_evidence` |
| 2 | Sender domain is not the policyholder domain or a broker domain on the policy | `sender_unknown` |
| 3 | Stated venue clearly differs from the policy venue by name and is more than 25 km away | `venue_mismatch` |
| 4 | Claim received more than the policy notice deadline after the event end | `late_notification` |
| 5 | Claimed amount is above the policy limit | `amount_exceeds_limit` |
| 6 | Claimed amount differs from the coverage payout amount | `amount_mismatch` |
| 7 | Claimed amount is above €50,000 | `high_value_claim` |

Store every applicable trigger in the decision reasons. The first applicable trigger is the primary reason code.

A sender in the policyholder or broker domain who is not a listed contact is not an unknown sender. The system notes `sender_not_verified` and continues to Step 4.

### Step 4: Completeness and sender check

Material fields depend on the policy.

- Claimed amount and currency are always material.
- Event date or window is material when the policy has more than one event day or window. Otherwise the policy event date and window apply unless the claim states a different date.
- Peril is material when the policy has more than one coverage. Otherwise the policy coverage peril applies.
- Sender authorization is material.

If a material field is missing, or its extraction confidence is below 0.85, return `request_information` with `missing_material_field` and list each missing field.

If the sender has the policyholder or broker domain but is not a listed contact, return `request_information` with `sender_not_verified` and list the contact confirmation needed.

### Step 5: Coverage checks

Run these checks in order.

| Condition | Result |
| --- | --- |
| Claimed peril is not in the policy coverages | `reject` with `peril_not_covered`. |
| Claimed event date is outside the policy period or outside the policy event dates | `reject` with `event_not_covered`. |
| Claimed window is not one of the coverage windows | `reject` with `outside_event_window`. |

For a multi-day event, the claim can name one day. The engine selects only the matching event window. It does not measure weather across the whole festival when the claim is for one day.

### Step 6: Weather verification

This step runs only after the policy checks pass. Use the station and maximum distance from the matched coverage.

| Check | Failure result |
| --- | --- |
| Station distance from the venue is within the policy maximum | `refer_to_analyst` with `weather_station_too_far`. |
| Every hourly value in the event window is present and not null | `refer_to_analyst` with `weather_data_incomplete`. |
| Observation unit matches the coverage unit | `refer_to_analyst` with `conflicting_weather`. |
| Multiple sources agree when more than one source applies | `refer_to_analyst` with `conflicting_weather`. |

Weather measurement rules:

- Use the event time zone from the policy. Convert observation timestamps to that zone when needed.
- Hourly observations are labelled at the start of the hour. The window is half-open: `[start, end)`.
- For a 14:00–23:00 window, include the hourly values at 14:00 through 22:00. There are 9 hourly values.
- Rain uses the sum of hourly rainfall in the window.
- Wind gust uses the maximum hourly gust in the window.
- Compare the aggregate with the policy comparator and threshold. The comparator is explicit. For a strict `>` trigger, a value equal to the threshold is not met.
- Never treat a missing weather value as zero. A gap goes to an analyst.

### Step 7: Trigger comparison

| Condition | Result |
| --- | --- |
| Aggregate meets the comparator and threshold | `pay` with `trigger_met` and the coverage payout amount. |
| Aggregate does not meet the comparator and threshold | `reject` with `trigger_not_met`. |

## Reason codes

| Outcome | Reason code | Meaning |
| --- | --- | --- |
| `pay` | `trigger_met` | The observed weather value meets the trigger. |
| `reject` | `trigger_not_met` | The observed value does not meet the trigger. |
| `reject` | `peril_not_covered` | The claim names a peril the policy does not cover. |
| `reject` | `event_not_covered` | The claim date is outside the policy. |
| `reject` | `outside_event_window` | The claimed time is outside the covered window. |
| `reject` | `policy_inactive` | The policy was cancelled or inactive on the event date. |
| `request_information` | `policy_not_identified` | No candidate policy matched, so the system asks for the policy number or event details. |
| `request_information` | `missing_material_field` | A material field is missing or has low confidence. |
| `request_information` | `sender_not_verified` | The sender is in a known domain but is not a listed contact. |
| `duplicate` | `duplicate_submission` | The submission repeats an existing claim with no new fact. |
| `refer_to_analyst` | `ambiguous_policy_match` | Fallback matching found more than one policy. |
| `refer_to_analyst` | `policy_conflict` | The policy number and other signals point to different policies. |
| `refer_to_analyst` | `sender_unknown` | The sender domain does not match the policy or broker. |
| `refer_to_analyst` | `venue_mismatch` | The stated venue clearly differs from the policy venue. |
| `refer_to_analyst` | `late_notification` | The claim arrived after the notice deadline. |
| `refer_to_analyst` | `amount_exceeds_limit` | The claimed amount is above the policy limit. |
| `refer_to_analyst` | `amount_mismatch` | The claimed amount differs from the fixed payout amount. |
| `refer_to_analyst` | `high_value_claim` | The claimed amount is above €50,000. |
| `refer_to_analyst` | `conflicting_evidence` | Two sources conflict on a material fact. |
| `refer_to_analyst` | `weather_data_incomplete` | One or more hourly weather values in the window are missing. |
| `refer_to_analyst` | `weather_station_too_far` | The station is outside the policy maximum distance. |
| `refer_to_analyst` | `conflicting_weather` | Weather sources conflict or units do not match. |
| `refer_to_analyst` | `processing_error` | A system failure prevented a safe decision. |

## Explanation and draft email rules

The explanation and the draft decision email must state the outcome, the policy, the key numbers, and the next action. They must use plain language.

Rules:

- Every number in the explanation must exist in the decision facts. Examples are the claimed amount, payout amount, limit, observed value, threshold, and window.
- Every fact must link to evidence: a claim quote, a policy term path, or a weather observation and its computation.
- For `request_information`, list each missing item and why the decision needs it.
- For `refer_to_analyst`, list each referral reason and what the analyst must check.
- For `duplicate`, give the original claim ID and its current status.
- Never add a fact that is not in the decision record. Never soften a rejection or promise a payout.
- The decision writer renders the draft email from a fixed template and stores it in S3. An LLM may draft the wording only behind a check that rejects any number or fact not present in the decision record.
- The draft goes to the analyst queue. No draft reaches the claimant before an analyst approves it.

## Analyst review

- Every decision in the PoC enters the analyst queue with its draft email, primary reason, supporting reasons, and evidence.
- An analyst confirms the decision, edits the draft, or overrides the outcome. An override requires a note.
- A review appends a new decision record with `origin: analyst` and `supersedesDecisionId`. The original decision stays unchanged.
- Overrides go into the evaluation set. A recurring override becomes a rule, threshold, or prompt change with a new rule version.
- After the acceptance gate, Fairweather can allow straight-through sending for selected low-risk cases. The pilot starts with full analyst review.

## Worked examples

### Sample 1: Lake Como wedding

- The policy check phase passes. The claim goes to the weather step.
- Claim `CLM-2026-001` comes from a listed policyholder contact. It states the Lake Como venue, 14 June 2026, and €18,000.
- Fallback matching resolves policy `FW-2026-001`. The sender contact, venue alias, and date agree.
- The policy has one coverage: rain, sum over 14:00–23:00, strict `> 15 mm`, payout €18,000.
- The claimed amount equals the payout and is below €50,000.
- Station `IT-COMO-01` is 23.8 km from the venue. It is within the 30 km maximum.
- All 9 hourly values from 14:00 to 22:59 are present. The sum is 18.6 mm.
- 18.6 > 15, so the trigger is met.
- Outcome: `pay` €18,000, reason `trigger_met`.

### Sample 2: Lyon festival, day 2 only

- The policy check phase passes. The claim goes to the weather step.
- Claim `CLM-2026-002` is a broker email. It has no policy number. It names a two-day music festival outside Lyon on 13–14 June 2026, wind cover, day 2 only, and €45,000.
- Fallback matching uses the broker contact, venue, and date. It resolves one policy, `FW-2026-002`.
- The policy has two wind windows. The claim selects 14 June 2026, 10:00–23:00, Europe/Paris.
- The claimed amount equals the €45,000 payout and is below €50,000.
- Station `FR-LYON-01` is 18.1 km from the venue.
- All 13 hourly values from 10:00 to 22:59 are present. The maximum gust is 67 km/h.
- 67 > 60, so the trigger is met.
- Outcome: `pay` €45,000, reason `trigger_met`.

### Sample 3: Valencia beach offsite

- The policy check phase ends the flow at the eligibility branch. No weather call runs.
- Claim `CLM-2026-003` is an email from `finance@solstice.example`. It asks for €120,000 for a corporate beach offsite near Valencia. It does not state a policy number, date, or peril.
- Fallback matching uses the sender domain and venue alias. It resolves one policy, `FW-2026-003`.
- The policy has one event date, 20 June 2026, and one coverage: wind gust, payout and limit €80,000.
- The claimed €120,000 is above the €80,000 limit. The amount is also above €50,000.
- The sender domain matches the policyholder, but the address is not a listed contact.
- The policy check phase produces `refer_to_analyst` before weather verification. Primary reason `amount_exceeds_limit`. Supporting reasons `high_value_claim` and `sender_not_verified`.
- The analyst confirms the amount and the sender authority. The policy supplies the event date and peril. The weather check runs after the analyst resolves the amount and authority.
- Outcome: `refer_to_analyst`, reason `amount_exceeds_limit`.

## Configurable thresholds

| Setting | PoC default | Scope |
| --- | --- | --- |
| Extraction confidence for material fields | 0.85 | Global |
| High-value referral amount | €50,000 | Global |
| Venue mismatch distance | 25 km | Global |
| Maximum station distance | 30 km | Policy coverage |
| Notice deadline | 60 days | Policy |
| Minimum text similarity for duplicate | 0.90 | Global |

The thresholds are configuration values with a rule version. A change needs a new rule version and a fixture or gold-set run.
