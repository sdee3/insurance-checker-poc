# Data model

This document describes the records used by the claims checker and the synthetic fixtures in `fixtures/`. Field names match the JSON fixtures. Storage keys for DynamoDB and S3 are in `docs/aws-architecture.md`.

## Conventions

- Timestamps use ISO 8601. Claim `receivedAt` includes an offset. Policy event windows use local wall-clock time and pair with the policy event time zone.
- Money is in EUR. The PoC supports one currency.
- Hourly weather values are labelled by the start of the hour. A day array has 24 slots for local hours 00:00 to 23:00. A null value marks a gap.
- An event window is half-open: `[start, end)`. A 14:00–23:00 window includes hourly values starting at 14:00 through 22:00.
- All fixtures are synthetic.

## Enums

| Name | Values |
| --- | --- |
| `channel` | `web_form`, `email`, `broker_email` |
| `outcome` | `pay`, `reject`, `request_information`, `refer_to_analyst`, `duplicate` |
| `peril` | `rain`, `wind_gust` |
| `metric` | `rainfall_mm`, `max_wind_gust_kmh` |
| `aggregation` | `sum`, `max` |
| `comparator` | `>`, `>=`, `<`, `<=` |
| `policyStatus` | `active`, `cancelled` |
| `claimStatus` | `received`, `processing`, `awaiting_analyst_review`, `approved`, `sent`, `duplicate`, `failed` |
| `decisionOrigin` | `auto`, `analyst` |
| `llmProvider` | `bedrock`, `openrouter`, `stub` |

Reason codes are listed in `docs/decision-model.md`.

## Policy

| Field | Type | Notes |
| --- | --- | --- |
| `policyId` | string | Unique policy ID. |
| `policyVersion` | string | Version of the policy record. Stored in each decision audit record. |
| `status` | enum | `active` or `cancelled`. |
| `policyholder` | object | `name`, optional `emailDomain`, `authorizedContacts[]` email addresses. |
| `broker` | object or null | `name`, `emailDomain`, `authorizedContacts[]`. |
| `venue` | object | `name`, `address`, `latitude`, `longitude`, `aliases[]`. |
| `event` | object | `name`, `startDate`, `endDate`, `timezone`. IANA time zone. |
| `policyPeriod` | object | `startDate`, `endDate`. |
| `noticeDeadlineDays` | number | Claim must arrive within this many days after the event ends. |
| `currency` | string | `EUR`. |
| `limit` | number | Maximum payout for the policy. |
| `coverages` | array | One or more Coverage records. |

## Coverage and Trigger

A Coverage belongs to one policy. It defines the Peril, the Trigger, the event windows, and the payout.

| Field | Type | Notes |
| --- | --- | --- |
| `coverageId` | string | Unique within the policy. |
| `peril` | enum | `rain` or `wind_gust`. |
| `metric` | enum | `rainfall_mm` or `max_wind_gust_kmh`. |
| `aggregation` | enum | `sum` for rain, `max` for wind gust. |
| `comparator` | enum | Trigger comparator. Fixtures use `>`. |
| `threshold` | number | Trigger value in `unit`. |
| `unit` | string | `mm` or `km/h`. |
| `payoutAmount` | number | Fixed amount paid when the trigger is met. |
| `windows` | array | Event windows as local start and end timestamps without offset. |
| `weather` | object | `stationId`, `maxDistanceKm`. |

## Claim

A Claim starts from a source document. Intake sets the identity fields. The agent fills the extracted facts. Policy checks resolve the policy and set the final status.

| Field | Type | Notes |
| --- | --- | --- |
| `claimId` | string | Unique claim ID. For email, derived from the SES Message-ID so a retry is idempotent. |
| `channel` | enum | `web_form`, `email`, or `broker_email`. |
| `messageId` | string | SES Message-ID for email. `Idempotency-Key` header value for API submissions. |
| `idempotencyKey` | string | Hash of `messageId` and resolved policy number. Used by the claims idempotency index. |
| `receivedAt` | timestamp | Time the system received the submission. |
| `sender` | object | `name`, `email`. |
| `subject` | string or null | Email subject or API subject. |
| `body` | string | Claim text. |
| `sourceDocument` | object | `bucket`, `key`, and optional `rawEmailKey`. The original record kept for audit. |
| `attachments` | array | Stored file references. The PoC does not read attachments. |
| `facts` | object | Extracted fields. See Extraction. |
| `policyId` | string or null | Resolved policy. |
| `coverageId` | string or null | Resolved coverage. |
| `status` | enum | `claimStatus`. |
| `decisionId` | string or null | Latest decision record. |
| `duplicateOf` | string or null | Original claim for a duplicate submission. |
| `draftEmailKey` | string or null | S3 key of the draft decision email. |
| `processingError` | string or null | Error summary for operations, with no claim text. |

### Extraction

Each extracted field is optional:

| Field | Value | Confidence | Evidence |
| --- | --- | --- | --- |
| `policyNumber` | string | 0 to 1 | Verbatim quote from the source document. |
| `venue` | string | 0 to 1 | Verbatim quote. |
| `eventDate` | date or window | 0 to 1 | Verbatim quote. |
| `peril` | enum | 0 to 1 | Verbatim quote. |
| `claimedAmount` | number | 0 to 1 | Verbatim quote. |
| `sender` | object | 0 to 1 | From email headers or API body. |

The agent also returns:

- `coverageMapping`: proposed peril, metric, comparator, threshold, and unit. Policy records are authoritative.
- `promptVersion`: version of the extraction prompt.
- `modelId`: model used for the extraction.
- `provider`: `bedrock`, `openrouter`, or `stub`.
- `runtimeSessionId`: AgentCore Runtime session ID when available.

## Weather observation and evidence

| Field | Type | Notes |
| --- | --- | --- |
| `stationId` | string | Matches the coverage weather station. |
| `stationName` | string | Display name. |
| `latitude`, `longitude` | number | Station coordinates for distance calculation. |
| `timezone` | string | IANA time zone of the observation timestamps. |
| `metric` | enum | Observation metric. |
| `unit` | string | Must match the coverage unit. |
| `days` | map | Date to an array of 24 numbers or null values. |

For each weather-verified decision, the decision evidence keeps:

- station ID and distance from the venue
- event window and time zone
- hourly values in the window
- aggregate value
- threshold, comparator, and result
- S3 key and hash of the raw provider response
- provider name and fetch time

## Decision

A Decision record is append-only.

| Field | Type | Notes |
| --- | --- | --- |
| `decisionId` | string | Unique. The automatic key is derived from `claimId` and the submission hash. |
| `claimId` | string | Claim this decision belongs to. |
| `origin` | enum | `auto` or `analyst`. |
| `supersedesDecisionId` | string or null | Set when an analyst review replaces a prior outcome. |
| `outcome` | enum | One of the five outcomes. |
| `primaryReasonCode` | string | First applicable reason from `docs/decision-model.md`. |
| `reasonCodes` | array | Primary plus supporting reasons. |
| `policyId`, `coverageId` | string or null | Matched records. |
| `policyVersion` | string or null | Version of the policy record at decision time. |
| `facts` | object | Claimed amount, payout amount, limit, event window, observed value, threshold, comparator, unit, station, distance, missing fields, candidate policies. |
| `evidenceRefs` | array | Links to claim quotes, policy term paths, weather observations, and computed values. |
| `weatherRawResponseKey` | string or null | S3 key of the raw historical weather response. |
| `draftEmailKey` | string or null | S3 key of the rendered draft email. |
| `explanation` | string | Plain-language text built from facts. |
| `ruleVersion` | string | Version of the rules and thresholds. |
| `promptVersion` | string | Extraction prompt version. |
| `modelId` | string | LLM model ID. |
| `agentRuntimeArn` | string or null | AgentCore Runtime ARN when used. |
| `runtimeSessionId` | string or null | AgentCore session ID when available. |
| `createdAt` | timestamp | Decision creation time. |
| `review` | object or null | `status`, `analystId`, `note`, `decidedAt`, `approvedDraftEmailKey`. |

## Draft email

The decision writer renders one draft email per decision from a fixed template.

| Field | Type | Notes |
| --- | --- | --- |
| `draftId` | string | Unique draft ID. |
| `claimId`, `decisionId` | string | Links to the decision. |
| `templateId` | string | Template version used. |
| `to` | string | Claimant or broker reply address. |
| `subject` | string | Subject line. |
| `body` | string | Rendered text with decision facts. |
| `s3Key` | string | Stored at `drafts/{claimId}/{decisionId}.json`. |
| `status` | enum | `draft`, `approved`, `sent`, `superseded`. |
| `renderedBy` | string | `template` or `llm-with-grounding-check`. |

The draft enters the analyst queue. The PoC does not send it to the claimant. An analyst approves, edits, or overrides the decision.

## Fixtures

| File | Contents |
| --- | --- |
| `fixtures/policies.json` | Synthetic policies with coverage terms, venues, contacts, and weather stations. |
| `fixtures/claims.json` | Raw claim submissions for the three samples and seven edge cases. |
| `fixtures/weather.json` | Synthetic hourly observations for stations that the fixture claims reach. |
| `fixtures/openweather-history-city.json` | Synthetic OpenWeather History API response sample for contract tests. |
| `fixtures/expected-decisions.json` | Expected outcome and primary reason for each fixture claim, used as regression cases. |

The fixture claim set reaches weather verification for five stations. Stations referenced by policies whose fixture claims fail earlier checks are not in `weather.json`. That is expected. A live provider returns data for every station.

### Fixture claim map

| Claim | Channel | Policy | Path | Expected outcome |
| --- | --- | --- | --- | --- |
| `CLM-2026-001` | Web form | `FW-2026-001` | Policy checks pass, rain trigger met | `pay` |
| `CLM-2026-002` | Broker email | `FW-2026-002` | Missing policy number matched, day 2 wind trigger met | `pay` |
| `CLM-2026-003` | Email | `FW-2026-003` | Amount above limit, sender not listed | `refer_to_analyst` |
| `CLM-2026-004` | Web form | `FW-2026-004` | Wind claim on a rain-only policy | `reject` |
| `CLM-2026-005` | Web form | `FW-2026-005` | Rain of exactly 15.0 mm against strict `> 15` | `reject` |
| `CLM-2026-006` | Email | `FW-2026-006` | Weather data has 4 missing hours | `refer_to_analyst` |
| `CLM-2026-007` | Web form | `FW-2026-007` | Rain trigger met | `pay` |
| `CLM-2026-008` | Email | `FW-2026-007` | Repeat of claim 007 with no new fact | `duplicate` |
| `CLM-2026-009` | Broker email | Two candidates | Venue and date match two active policies | `refer_to_analyst` |
| `CLM-2026-010` | Web form | `FW-2026-010` | Claimed amount missing | `request_information` |
