# Product brief

## Client and context

Fairweather Insurance is a small insurer. It sells parametric weather cover for outdoor events across Europe. The products cover weddings, festivals, corporate offsites, and sports days. A policy pays a fixed amount when the weather at the venue crosses a threshold agreed in the policy. Examples are more than 10 mm of rain during the event hours or gusts above 60 km/h.

Claims arrive through a web form, by email, and from brokers. Two analysts check every claim by hand against the policy and weather records. The process takes days. Customers chase claims by sending them again. Mistakes happen in both directions: valid claims get delayed, and invalid claims get paid.

Fairweather wants a PoC on this season's claims. If the PoC works, it can extend to every product line.

## Problem

| Problem | Effect |
| --- | --- |
| Manual policy lookup and weather checks | Each claim takes days. |
| Claims arrive in free text through three channels | Facts are missing or stated in different words. |
| Repeat submissions are not linked | Analysts spend time on duplicates. |
| Checks are inconsistent between analysts | Customers get different answers for similar claims. |
| Reasons are not recorded in a standard form | Mistakes are hard to find and hard to explain. |

## Users

- The **claimant** submits a claim and needs a fast, clear answer with the reason.
- The **analyst** reviews referrals, asks for missing facts, and overrides decisions.
- The **claims lead** sets referral rules and monitors quality and turnaround.
- **Compliance and legal** need an audit trail and a human owner for each decision.

## Goal

Given a claim submission, the system must:

1. Extract the claim facts from the web form, email, or broker message.
2. Match the claim to one policy, even when the policy number is missing.
3. Check the peril, event date, event window, amount, and sender against the policy.
4. Check the actual weather value against the policy trigger.
5. Return one outcome: pay, reject, request information, refer to analyst, or duplicate.
6. Explain the outcome with the facts and the rule behind it.
7. Store an append-only decision record with the evidence and version of the rules.

## Scope for the PoC

### In scope

- One product family: event weather cover for weddings, festivals, corporate offsites, and sports days.
- Two perils: rain and wind gust.
- Three intake channels: web form, email, and broker email. SES inbound handles email. API Gateway handles web form and broker submissions.
- Policy matching, coverage checks, amount checks, sender checks, and duplicate checks.
- Weather lookup through one provider interface with a synthetic fixture source and a trusted historical API adapter.
- The five outcomes and their reason codes.
- A plain-language explanation and draft decision email for each outcome.
- An analyst queue for referrals, draft review, and overrides.
- AWS Step Functions orchestration with branches for policy eligibility and weather trigger checks.
- AWS deployment with Terraform and local simulation with AWS Emulator.
- An LLM adapter with Bedrock and OpenRouter providers, plus a test stub. OpenRouter is used for local and PoC LLM checks with a dedicated key. Bedrock is used on AWS.

### Out of scope

- Payment execution or bank transfers. A pay decision authorizes a payout and stops there.
- Policy administration, quoting, or underwriting.
- Pricing or risk selection.
- Fraud investigation beyond sender and duplicate checks.
- Other product lines and other perils.
- A customer self-service portal.
- Multi-language output beyond English.
- Broker mailbox connectors beyond the shared SES inbound address and the API submission route.
- Attachments and PDF parsing.
- Automated claimant sending before analyst approval.

## Product assumptions

These assumptions keep the PoC small. Confirm each one with Fairweather. The default is used in the fixtures and rules.

| Assumption | Default for the PoC |
| --- | --- |
| Payout model | Fixed payout per trigger. The claimed amount must equal the coverage payout amount and stay within the policy limit. |
| Policy terms | Fairweather supplies structured policy records from its admin system. |
| Weather source | A licensed station-based weather source supplies hourly historical observations. The PoC uses synthetic fixtures with the same shape. The raw response is kept as evidence. |
| Station distance | The weather station must be within the policy maximum distance, default 30 km from the venue. |
| Weather completeness | Every hourly value in the event window must be present. A gap refers the claim to an analyst. |
| Threshold comparison | The comparator is explicit in the policy. The fixtures use strict `>`. A value equal to the threshold does not trigger a payout. |
| High-value referral | Claims above €50,000 go to an analyst even when all checks pass. |
| Notice deadline | The policy sets the notice deadline in days. The default is 60 days. A late claim goes to an analyst. |
| Extraction confidence | A material field with confidence below 0.85 counts as missing. |
| Currency | EUR only. |
| Language | English only for the PoC. |
| Decision authority | The system drafts each decision and email. The analyst reviews and owns the final decision during the pilot. |
| Cloud platform | AWS. Step Functions owns the flow. SES receives email. API Gateway receives web and broker submissions. Local development uses AWS Emulator. |
| LLM providers | One adapter with two real providers. AWS uses Bedrock. Local and PoC checks use OpenRouter with a dedicated API key. Tests use the stub. |

## Pilot and success

The pilot runs in two stages.

1. **Shadow mode.** The system processes this season's claims. An analyst reviews every decision before Fairweather sends it. The team compares the system decision with the analyst decision and records overrides.
2. **Controlled straight-through.** After the acceptance gate in `docs/evaluation.md`, selected low-risk claims can pass without prior analyst review. Fairweather sets the value limit and the eligible cases.

Proposed success measures:

- Decision agreement with the senior analyst gold decision of at least 95%.
- No unjustified payout in the gold set.
- Material field extraction accuracy of at least 98%.
- Full evidence traceability for numbers in explanations.
- At least 60% less analyst time per claim.
- Median decision time under 5 minutes for straight-through cases.

`docs/evaluation.md` defines each measure and how to compute it.

## Delivery outline

1. Documentation, fixtures, and Terraform skeleton. This repository state.
2. Fixture-backed service on AWS with Step Functions, the stub LLM adapter, and the rules engine.
3. AgentCore Runtime agent, Bedrock provider, OpenRouter provider, and the evaluation harness.
4. Shadow mode with the 2026 season claims and full analyst review of drafts.
5. Acceptance review and a controlled straight-through send decision.

Each step needs Fairweather input on the open questions in `docs/risks-and-open-questions.md`.
