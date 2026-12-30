# Fairweather Insurance claims checker

PoC for an AI-assisted claims checker for Fairweather Insurance. The system reads a weather insurance claim, checks it against the policy and the weather record, and returns one decision with reasons and evidence.

All data in `fixtures/` is synthetic. The weather values are not real records.

## Starting points

- `docs/product-brief.md` gives the scope and assumptions.
- `docs/decision-model.md` gives the decision behavior.
- `docs/architecture.md` and `docs/aws-architecture.md` give the system design.
- `docs/risks-and-open-questions.md` lists the decisions Fairweather must make before the pilot.
- `GLOSSARY.md` lists the domain terms.

Run the tests without AWS:

```bash
python3 -m unittest discover -s tests -v
python3 agent/test_handler.py
```

## Run locally

Local runs use the AWS Emulator at `https://127.0.0.1:9297`. See `docs/local-aws-emulator.md` for emulator start and setup.

1. Point the shell at the emulator. Use the export block in `docs/local-aws-emulator.md`.
2. Apply Terraform. Terraform loads the policy records and fixtures into the emulator.

```bash
cd infra
terraform init
terraform validate
terraform apply -var-file=terraform.tfvars.emulator.example
```

3. Start the dashboard.

```bash
cd frontend
pnpm install
pnpm dev
```

Open the local URL that Vite prints. Use **Process all 10 sample claims** to run the fixture regression set.

The emulator Lambda has no outbound network. The example file sets `llm_provider = "stub"` and `weather_provider = "fixture"`. Run the OpenRouter adapter on the host with `python3 agent/run_local.py <claimId>`. See `docs/local-aws-emulator.md` for the real LLM path.

Start the mock OpenWeather server from the repository root:

```bash
python3 -m weather.mock_openweather --port 8787
```

Set `WEATHER_PROVIDER=mock` and `WEATHER_API_BASE_URL=http://127.0.0.1:8787` for a local service run.

Clean up:

```bash
cd infra
terraform destroy
```

## Deploy to AWS

1. Set `emulator_mode = false`.
2. Set `llm_provider = "bedrock"` and `agent_runtime_arn` to an existing AgentCore Runtime ARN.
3. Create secrets out of band and pass only their ARNs.
4. Apply Terraform with a local, uncommitted variable file.

```bash
cd infra
terraform init
terraform apply -var-file=<local-file>.tfvars
```

Do not commit state, real API keys, or production variable files. Test IAM on a real AWS account. The emulator does not evaluate IAM.
