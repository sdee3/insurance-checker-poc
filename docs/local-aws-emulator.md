# Local run guide with AWS Emulator

AWS Emulator serves AWS APIs locally over HTTPS at `https://127.0.0.1:9297`. Use it to check Terraform resource shape and local workflow behavior without an AWS account. It does not replace a real AWS test for IAM, model access, or security.

Official source: https://aws.amazon.com/blogs/aws/test-your-applications-against-aws-locally-with-aws-emulator

## Limits

- The emulator has no model inference. Use `llm_provider = "stub"` for deterministic tests or `llm_provider = "openrouter"` with the dedicated OpenRouter key for a real local LLM call.
- The emulator does not evaluate IAM. Terraform still creates real IAM roles and policies for AWS. Test IAM on AWS before production.
- Local intake tests use the API Gateway route. SES receipt-rule and Step Functions operations depend on emulator service coverage. If an operation returns HTTP 501, keep Terraform validation for that resource and test the workflow through the API route and adapters.
- The emulator credentials start with `EMULATOR`. It rejects requests signed with any other keys.
- Change the emulator port from 9297 only if you change `emulator_endpoint` and the environment paths.

## 1. Start the emulator

On Linux, install the package from the official instructions. On macOS, run the emulator in Docker with the Dockerfile from the official documentation. The emulator listens on `127.0.0.1:9297`.

When it starts, it writes these files:

- `~/.aws/emulator/9297/emulator_credentials`
- `~/.aws/emulator/9297/config`
- `~/.aws/emulator/9297/ca.pem`

Check readiness:

```bash
curl --cacert "$HOME/.aws/emulator/9297/ca.pem" https://127.0.0.1:9297/__admin/health
```

## 2. Point the shell at the emulator

```bash
export AWS_ENDPOINT_URL=https://127.0.0.1:9297
export AWS_SHARED_CREDENTIALS_FILE="$HOME/.aws/emulator/9297/emulator_credentials"
export AWS_CONFIG_FILE="$HOME/.aws/emulator/9297/config"
export AWS_EC2_METADATA_DISABLED=true
export AWS_DISABLE_HOST_PREFIX_INJECTION=true
export AWS_REGION=us-east-1
export AWS_DEFAULT_REGION=us-east-1
export AWS_CA_BUNDLE="$HOME/.aws/emulator/9297/ca.pem"
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE
```

Confirm the shell talks to the emulator:

```bash
aws sts get-caller-identity
```

The account is `000000000000`. The access key in the credentials file starts with `EMULATOR`. The emulator generates new keys each time it starts, so re-run the export block after a restart.

## 3. Configure Terraform

Terraform reads the same credential, config, and CA environment variables. Its provider also accepts the endpoint override and the emulator flags.

```bash
cd infra
export TF_VAR_emulator_mode=true
export TF_VAR_emulator_endpoint="$AWS_ENDPOINT_URL"
export TF_VAR_llm_provider=stub
```

The `emulator_ca_bundle` variable defaults to `~/.aws/emulator/9297/ca.pem` when `emulator_mode` is true. Set it if your file is elsewhere.

Run Terraform:

```bash
terraform init
terraform validate
terraform plan -out=local.tfplan
terraform apply local.tfplan
terraform output
```

Or use the example variable file:

```bash
terraform apply -var-file=terraform.tfvars.emulator.example
```

The example sets `llm_provider = "stub"`. That is the right setting for deterministic tests.

## 4. Use the real LLM adapter locally

The emulator cannot serve a Bedrock model. A local run can call OpenRouter through the same adapter. The key comes from the user's dedicated OpenRouter account.

The emulator runs Lambda code in a sandbox with no outbound network. An agent Lambda inside the emulator cannot reach OpenRouter. Keep `llm_provider = "stub"` for emulator Lambda calls. Run the OpenRouter adapter from the host with `agent/run_local.py` under the same emulator shell variables. The Lambda and the host runner share `agent/handler.py`.

Create the secret in the emulator. Do not put the key in a Terraform variable or a committed file:

```bash
read -rsp "OpenRouter API key: " OPENROUTER_API_KEY
echo
aws secretsmanager create-secret \
  --name fairweather/openrouter \
  --secret-string "$OPENROUTER_API_KEY" \
  --query ARN --output text
unset OPENROUTER_API_KEY
```

Set the secret ARN and model ID, then run the host adapter:

```bash
export LLM_API_KEY_SECRET_ARN=<secret-arn-from-previous-step>
export LLM_PROVIDER=openrouter
export LLM_BASE_URL=https://openrouter.ai/api/v1
export LLM_MODEL_ID=moonshotai/kimi-k3.2-flash
python3 ../agent/run_local.py CLM-2026-001
```

Pass the same values to Terraform when you want them in the agent Lambda environment:

```bash
export TF_VAR_llm_provider=openrouter
export TF_VAR_llm_base_url=https://openrouter.ai/api/v1
export TF_VAR_llm_model_id=moonshotai/kimi-k3.2-flash
export TF_VAR_llm_api_key_secret_arn=<secret-arn-from-previous-step>
terraform apply -var-file=terraform.tfvars.emulator.example
```

Terraform `-var-file` values override `TF_VAR_` variables. Pass `-var` flags or edit a local uncommitted variable file when the example file sets a different value. These values only set the Lambda environment in the emulator. The emulator Lambda still has no outbound network.

Run real-LLM tests with synthetic claim text only. The fixture set is synthetic and safe to use.

## 4a. Wire the frontend dashboard

Terraform loads the policy records into the policies table and uploads `fixtures/*.json` to the documents bucket under `fixtures/`.

Start the dashboard. Vite reads `api_endpoint` from `infra/terraform.tfstate` and proxies `/api` to `https://127.0.0.1:9297` with the API host header:

```bash
cd frontend
pnpm install
pnpm dev
```

Restart the dev server after a change to `vite.config.ts`. Set `EMULATOR_API_HOST` only when the state file is not available.

## 4b. Use the mock OpenWeather API

Set `WEATHER_PROVIDER=mock` and `WEATHER_API_BASE_URL=http://127.0.0.1:8787` for a local service run. Start the mock server from the repository root:

```bash
python3 -m weather.mock_openweather --port 8787
```

See `docs/weather-provider.md` for the endpoint, response shape, and tests.

## 5. Check the resources

```bash
terraform output
aws s3 ls
aws dynamodb list-tables
aws sqs list-queues
aws stepfunctions list-state-machines
```

Terraform already loads the policies table and the `fixtures/*.json` objects in the documents bucket.

The emulator control endpoint rejects unsigned requests. The HTTP API data plane accepts requests on `https://127.0.0.1:9297` when the `Host` header matches the API hostname from `api_endpoint`. The Vite proxy does this for the dashboard.

Test the email path locally with SNS or SQS. Put a raw email in `raw-emails/`, then publish an SES-style notification to the `email_intake` topic or send it to the `email_intake` queue. The queue event source mapping invokes `email-parse`. The emulator does not receive real SES email, so the SES receipt rule itself is not part of local tests.

The emulator container was created with a 2 GB memory limit in earlier runs. Recreate it without `--memory` when many Lambda tasks run together.

## 6. Run tests

- Rules engine tests use fixtures only. No AWS.
- LLM adapter tests use the stub provider by default. Run OpenRouter contract tests with the dedicated key and a low call budget.
- Emulator tests use the stub provider and synthetic data.
- IAM negative tests run on a real AWS account. Do not count emulator results as IAM verification.

## 7. Clean up

```bash
terraform destroy
```

Stop the emulator container or process. Emulator state stays on your machine unless you remove the emulator data. Re-running Terraform against a fresh emulator starts from empty tables.
