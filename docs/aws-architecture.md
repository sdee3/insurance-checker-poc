# AWS architecture

The PoC runs on AWS. `infra/` holds the Terraform for this design. Local development uses AWS Emulator, which serves AWS APIs on `https://127.0.0.1:9297`.

## Services

| Service | Terraform resource | Purpose |
| --- | --- | --- |
| SES | `aws_ses_receipt_rule_set`, `aws_ses_receipt_rule`, `aws_ses_active_receipt_rule_set` | Receive inbound claim email for the claims domain. Store the raw message in S3 and notify SNS. |
| SNS | `aws_sns_topic.email_intake` | Fan out the SES receipt notification to SQS. |
| SQS | `aws_sqs_queue.email_intake` and `email_intake_dlq` | Queue raw email notifications for the parse Lambda. Dead-letter after 3 failed receives. |
| S3 | `aws_s3_bucket.documents` | Raw emails, source documents, evidence, weather cache, fixture files, and draft emails. |
| Lambda `email-parse` | `aws_lambda_function.email_parse` | Read the raw email from S3, create a Claim, and start the workflow. |
| API Gateway HTTP API | `aws_apigatewayv2_api.http` | Routes for web form and broker intake, claim reads, and analyst review. |
| Lambda `api` | `aws_lambda_function.api` | Accept API submissions, start the workflow, serve claim reads and analyst review. |
| Step Functions | `aws_sfn_state_machine.claims` | Own the claim flow and the two branch points. |
| Lambda `agent` | `aws_lambda_function.agent` | Run the agent task: call AgentCore Runtime in AWS or the configured LLM adapter locally. Return structured JSON. |
| Lambda `policy-checks` | `aws_lambda_function.task["policy_checks"]` | Deterministic policy eligibility checks. |
| Lambda `weather-fetch` | `aws_lambda_function.task["weather_fetch"]` | Call the weather API, cache the raw response in S3, check completeness. |
| Lambda `compare-trigger` | `aws_lambda_function.task["compare_trigger"]` | Compare the observed metric with the Threshold in code. |
| Lambda `record-decision` | `aws_lambda_function.task["record_decision"]` | Write the decision and evidence, render the draft email, and queue it for analyst review. |
| DynamoDB | `policies`, `claims`, `decisions` tables | Policy records, claim state, and append-only decisions. |
| CloudWatch Logs | Log groups for each Lambda and the state machine | Operational logs with 14-day retention. |
| Secrets Manager | Optional, by ARN | API keys for OpenRouter and the weather API. |
| Bedrock AgentCore Runtime | Existing runtime, by ARN | Agent runtime on AWS. Terraform takes `agent_runtime_arn`. The runtime container and its role are built separately. |

The Terraform deploys the handlers in `service/` as one Lambda package. `service/handler.py` holds the entry points, `service/engine.py` holds the deterministic rules, and `service/agent.py` holds the LLM adapters. Terraform also loads the policy records and fixture files into the tables and bucket.

## Resource names

Terraform prefixes names with `fairweather-claims-poc` by default. Use `terraform output` to read the actual names.

| Output | Use |
| --- | --- |
| `api_endpoint` | Base URL for the HTTP API. |
| `documents_bucket` | S3 bucket for raw emails, source documents, weather cache, fixtures, and drafts. |
| `policies_table`, `claims_table`, `decisions_table` | DynamoDB table names. |
| `state_machine_arn` | Step Functions state machine for manual runs. |
| `email_intake_queue_url`, `email_intake_dlq_url` | SQS queue URLs. |
| `ses_rule_set_name` | SES receipt rule set name. |
| `api_function_name`, `agent_function_name`, `email_parse_function_name` | Lambda names for logs and debugging. |

## API routes

| Method and path | Purpose |
| --- | --- |
| `POST /claims` | Accept a normalized web form or broker submission. Require an `Idempotency-Key` header. Return `202` with `claimId`. |
| `GET /claims/{claimId}` | Return claim state. The claimant-facing view is out of scope for the PoC. |
| `GET /analyst/queue` | List claims with status `awaiting_analyst_review`, newest first. |
| `POST /analyst/claims/{claimId}/review` | Confirm, edit the draft, or override a decision. Append a new decision record when the analyst changes the outcome. |

The analyst routes need authentication before any pilot with real claims. Authentication is a production gap listed below.

## Data store design

### Policies table

- Partition key: `policyId`.
- Stores one item per policy with its coverages.
- Read-only to the application. Fairweather exports the records.
- Each policy item carries a `policyVersion` used in the decision audit record.

### Claims table

- Partition key: `claimId`.
- Global secondary index `status-receivedAt-index` on `status` and `receivedAt` for the analyst queue.
- Global secondary index `idempotencyKey-index` on `idempotencyKey` for the `(messageId, policyNumber)` key.
- Stores channel, sender, source document reference, extracted facts, status, current decision pointer, and draft email reference.
- Status values: `received`, `processing`, `awaiting_analyst_review`, `approved`, `sent`, `duplicate`, `failed`.

The email parse Lambda uses a deterministic `claimId` from the SES Message-ID. The agent later supplies the policy number. Policy checks then compute `idempotencyKey = hash(messageId + "|" + policyNumber)` and look up the index. A match returns the existing claim. A retry cannot create a second claim.

### Decisions table

- Partition key: `claimId`.
- Sort key: `decisionId`.
- Stores outcome, primary and supporting reason codes, facts, evidence references, explanation, draft email S3 key, policy version, weather raw response S3 key, weather value, threshold, rule version, prompt version, model ID, agent runtime ARN and session ID, and reviewer state.
- Append-only. The automatic decision key comes from the claim ID and submission hash, so a repeated write for the same claim submission hits the same item. An analyst override appends a new item with a `supersedesDecisionId` field.
- IAM grants `PutItem`, `GetItem`, and `Query` on this table. It does not grant `UpdateItem` or `DeleteItem`.

### S3 documents bucket

- Public access is blocked. Versioning and server-side encryption are on.
- Keys:
  - `raw-emails/{receiptActionObjectKey}` for the raw SES email. SES supplies the key.
  - `sources/{claimId}/{sourceDocumentId}.json` for API submissions and normalized source metadata.
  - `weather-cache/{stationId}/{windowHash}.json` for the raw weather API response.
  - `evidence/{claimId}/{decisionId}.json` for computed evidence references.
  - `drafts/{claimId}/{decisionId}.json` for the rendered draft email.
  - `fixtures/weather.json` for the synthetic weather fixture in local and test runs.
- The bucket name uses a prefix, so AWS assigns a unique suffix.

## Step Functions state machine

The state machine is defined in `infra/stepfunctions.tf`. It is a Standard workflow.

| State | Type | Action |
| --- | --- | --- |
| `InvokeAgent` | Task | Invoke the agent task Lambda. Retry on error, then catch to `ErrorReferral`. |
| `PolicyChecks` | Task | Invoke `policy-checks`. Returns outcome `pass`, `reject`, `request_information`, or `refer_to_analyst`. |
| `EligibilityChoice` | Choice | `pass` goes to `FetchWeather`. Other outcomes go to `RecordEarlyDecision`. |
| `RecordEarlyDecision` | Pass | Copy the early outcome to the decision input. |
| `FetchWeather` | Task | Invoke `weather-fetch`. Retry on error, then catch to `ErrorReferral`. |
| `WeatherChoice` | Choice | `pass` goes to `CompareTrigger`. Incomplete data or provider error goes to `RecordWeatherReferral`. |
| `CompareTrigger` | Task | Invoke `compare-trigger`. Returns `pay` or `reject`. |
| `TriggerChoice` | Choice | `pay` goes to `PayBranch`. `reject` goes to `RejectBranch`. |
| `PayBranch`, `RejectBranch` | Pass | Set the decision input for the branch outcome. |
| `ErrorReferral` | Pass | Set outcome `refer_to_analyst` with reason `processing_error`. |
| `RecordDecision` | Task | Invoke `record-decision`. Write the decision and draft email, then set the claim to `awaiting_analyst_review`. |

The state machine execution name is derived from the claim ID, so a repeated start call for the same claim does not create a second execution.

## Claim flow

### Step 1: Email arrives

1. SES receives the email for `var.ses_domain` and runs the receipt rule.
2. The rule stores the raw email in the documents bucket under `raw-emails/`.
3. The rule publishes a notification to the `email_intake` SNS topic.
4. SNS delivers the notification to the SQS email intake queue.
5. The `email-parse` Lambda reads the raw email from S3, creates a Claim item in DynamoDB, and starts one Step Functions execution.
6. The raw email remains in S3 for audit.

Web form and broker submissions enter through `POST /claims`, create the same Claim shape, and start the same state machine.

### Step 2: Agent task

Step Functions invokes the agent task for one task. On AWS the agent Lambda calls the AgentCore Runtime through `bedrock-agentcore:InvokeAgentRuntime`, or the state machine can call the runtime directly if the deployment uses the native integration. The agent extracts the claim facts and maps them to Coverage and Trigger records. It returns structured JSON with confidence, evidence quotes, prompt version, and model ID.

The agent adapter has providers `bedrock` and `openrouter`, selected by config. OpenRouter is not hardcoded in the agent. The runtime and Lambda read the provider, base URL, model ID, and secret reference from environment variables.

### Step 3: Deterministic policy checks

The `policy-checks` Lambda runs before the weather call. It checks policy existence and matching, sender authority, venue, notice deadline, amount against limit and payout, high-value referral, material fields, peril coverage, event date, and event window. The first failing rule returns an outcome and reason code. The Step Functions choice sends the claim to `RecordEarlyDecision`. No LLM decides eligibility and no weather call runs on this branch.

### Step 4: Weather

The `weather-fetch` Lambda gets historical observations for the station and event window from the configured weather provider. The PoC uses the synthetic fixture adapter by default. The OpenWeather adapter calls the History API hourly city endpoint. A local mock serves the same API shape. See `docs/weather-provider.md`. The raw response is cached in S3 and kept as evidence. The Lambda checks station distance, hourly completeness, units, and source agreement, and computes the aggregate.

### Step 5: Trigger comparison and decision

The `compare-trigger` Lambda compares the observed metric with the Threshold in code. The Step Functions choice sends the claim to the pay or reject branch. The `record-decision` Lambda writes the decision, evidence, policy version, prompt version, and model ID to DynamoDB. It renders the draft decision email from a fixed template and stores it in S3.

### Step 6: Analyst review

The claim moves to `awaiting_analyst_review`. The analyst queue is the `GET /analyst/queue` route. The analyst reviews the draft email and evidence, edits the draft, and confirms or overrides the decision. The draft is not sent to the claimant before this review. Claimant reply goes through SES outbound after approval in a later integration.

## LLM adapter and configuration

Terraform sets these variables on the agent and workflow Lambdas:

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | `bedrock`, `openrouter`, or `stub`. |
| `LLM_BASE_URL` | Provider base URL for OpenRouter. Empty for Bedrock. |
| `LLM_MODEL_ID` | Model ID for the selected provider. |
| `LLM_API_KEY_SECRET_ARN` | Secrets Manager ARN for the OpenRouter API key. Empty for Bedrock and stub. |
| `AGENT_RUNTIME_ARN` | Existing AgentCore Runtime ARN. Empty for local adapter runs. |

AWS Emulator has no model inference. Local runs either use `llm_provider = "stub"` for deterministic tests or `llm_provider = "openrouter"` with the dedicated OpenRouter key. On AWS, set `llm_provider = "bedrock"` and set the AgentCore runtime ARN. The agent contract stays the same.

Never put the API key in Terraform variables, state, or the repository. Create the secret out of band and pass only its ARN.

## IAM

Terraform creates these roles:

- **API Lambda role:**
  - Read and write source documents in the documents bucket.
  - Read, write, and query claims. Query the claims status index.
  - Read policies, put and query decisions.
  - Start Step Functions executions on the claims state machine.
  - Write its log group.
- **Email parse Lambda role:**
  - Receive and delete messages from the email intake queue.
  - Read raw emails from the documents bucket.
  - Put and query claims and the idempotency index.
  - Start Step Functions executions on the claims state machine.
  - Write its log group.
- **Agent Lambda role:**
  - Read source documents from the documents bucket.
  - Read extracted facts from claims and write the agent result as evidence if needed.
  - Invoke the AgentCore Runtime when `agent_runtime_arn` is set.
  - Invoke the Bedrock model when `llm_provider` is `bedrock`.
  - Read the OpenRouter key secret when `llm_api_key_secret_arn` is set.
  - Write its log group.
- **Workflow task role** used by `policy-checks`, `weather-fetch`, `compare-trigger`, and `record-decision`:
  - Read source documents and write weather cache, evidence, and drafts in the documents bucket.
  - Read policies and update claims.
  - Put, get, and query decisions. No update or delete permission.
  - Read the weather API key secret when set.
  - Write its log group.
- **Step Functions role:**
  - Invoke the agent task Lambda and the four workflow task Lambdas.
  - Invoke the AgentCore Runtime when the workflow calls it directly.
- **Lambda trust policy:** each Lambda role trusts only `lambda.amazonaws.com`.

AWS Emulator does not evaluate IAM policies. Terraform still creates the real IAM roles and policies for AWS. Tests against the emulator verify resource shape and workflow behavior only. Before production, run negative IAM tests on a real AWS account. For example, confirm the workflow role cannot update or delete a decision item, and confirm the API role cannot read the LLM secret.

## Audit record

Each decision record contains:

- claim ID, policy ID, policy version, coverage ID
- outcome, primary reason code, supporting reason codes
- claimed amount, payout amount, limit
- event window and time zone
- station ID, station distance, observed value, threshold, comparator, unit
- weather raw response S3 key
- evidence references and claim quotes
- rule version, prompt version, model ID, agent runtime ARN and session ID
- draft email S3 key and template ID
- created time and reviewer state

An analyst override adds a new decision record with `origin: analyst`, `supersedesDecisionId`, analyst ID, note, and time.

## Reliability and failure paths

- The email intake queue uses a dead-letter queue after 3 failed receives. A poison message lands in the DLQ.
- Step Functions retries agent and weather tasks with exponential backoff. A task that still fails follows a Catch path to `ErrorReferral`.
- The automatic decision key is idempotent for the same claim submission and rule version. A repeated write does not create a second decision.
- No error path returns `pay`.
- Logs record claim ID, outcome, reason code, duration, rule version, model ID, and prompt version. Logs do not include full claim text or API keys.

## Local simulation constraints

AWS Emulator is for local integration tests. Read `docs/local-aws-emulator.md` for commands.

- It serves HTTPS on `127.0.0.1:9297` and writes credentials, config, and `ca.pem` to `~/.aws/emulator/9297/`.
- Credentials use SigV4 keys that start with `EMULATOR`. Real AWS credentials must not be present in the shell.
- Terraform accepts an endpoint override through `emulator_endpoint` and emulator mode through `emulator_mode`.
- Provider settings disable credential validation, account ID lookup, and metadata API checks in emulator mode. The CA bundle defaults to `~/.aws/emulator/9297/ca.pem`.
- The emulator has no model inference. Use the stub LLM adapter for deterministic tests or the OpenRouter adapter for a real LLM call from a local run.
- The emulator does not enforce IAM. IAM correctness is checked on AWS.
- Emulator service coverage varies by API operation. If an operation such as SES receipt rules or Step Functions returns 501, keep Terraform validation for that resource and test the workflow through the API intake path and the local adapters.

## Production gaps beyond the PoC

These items are out of scope for the PoC. List them in the pilot plan so nobody assumes they are done.

- Authentication and authorization on the API, especially analyst routes. Use an identity provider and role checks.
- SES domain identity verification, DNS records, and production outbound sending identity.
- Attachments and PDF parsing. The PoC treats the email body as text and stores attachments without reading them.
- Customer-managed KMS keys and VPC endpoints for S3, DynamoDB, SQS, SNS, Secrets Manager, and Step Functions.
- AWS WAF and request rate limits on the public intake route.
- Backups and point-in-time recovery for DynamoDB. Alarms for DLQ depth, Step Functions failures, Lambda errors, and analyst backlog.
- Remote Terraform state with locking, and CI/CD with plan review.
- Retention rules for raw emails, source documents, drafts, and decisions, aligned with Fairweather's data protection policy.
- Multi-account separation for production and non-production.
- AgentCore Runtime container build and deployment pipeline.
