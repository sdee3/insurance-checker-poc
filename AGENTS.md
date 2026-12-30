# Fairweather Insurance claims checker

## Reply style: STE, zero AI tells

Every reply uses ASD-STE100 Simplified Technical English (STE). This covers replies, code comments, review notes, commit messages, and PR bodies. Code, paths, commands, and error text stay exact. An exact quote or a legal text wins over this style.

## Repository contents

- `GLOSSARY.md` holds the canonical domain terms.
- `docs/` holds the product brief, decision model, architecture, AWS architecture, data model, evaluation, risks, cost estimates, ADR, and Mermaid diagrams.
- `fixtures/` holds synthetic policies, claims, weather data, and expected decisions.
- `weather/` holds the OpenWeather History client and the local mock server.
- `agent/` holds the agent handler, the host runner, and its tests.
- `service/` holds the Lambda handlers, the deterministic rules engine, the store, and the agent adapter.
- `infra/` holds the Terraform stack and the AWS Emulator Dockerfile.
- `frontend/` holds the React, Vite, and TypeScript dashboard.
- `tests/` holds the Python unit tests.
- `.agents/skills/` holds the `domain-modeling`, `unslop`, `file-pr`, and `pr` skills.

## Setup

1. Read `README.md`, `GLOSSARY.md`, and the documents in `docs/`. Read `docs/local-aws-emulator.md` before any Terraform or emulator work.
2. Use Python 3 for the backend, mock server, and tests. The tests use the standard library only. Run `python3 -m unittest discover -s tests -v` and `python3 agent/test_handler.py` from the repository root.
3. Run the OpenWeather mock with `python3 -m weather.mock_openweather --port 8787`. Set `WEATHER_PROVIDER=mock` and `WEATHER_API_BASE_URL=http://127.0.0.1:8787` for a local service run.
4. Start the AWS Emulator on `https://127.0.0.1:9297`. Export the emulator variables from `docs/local-aws-emulator.md` in each shell that uses AWS or Terraform. The emulator regenerates its credentials on each start.
5. Run Terraform from `infra/` with `terraform init`, `terraform validate`, and `terraform apply -var-file=terraform.tfvars.emulator.example`. The example uses `llm_provider = "stub"` and `weather_provider = "fixture"`.
6. Use `llm_provider = "openrouter"` only for a real host run with `python3 agent/run_local.py <claimId>`. The emulator Lambda sandbox has no outbound network.
7. Run the dashboard with `cd frontend && pnpm install && pnpm dev`. Start the emulator and apply Terraform first. Run `pnpm build` and `pnpm lint` after frontend changes.

## Rules for changes

- Do not commit secrets, API keys, Terraform state, or environment files. Pass API keys through secrets or the shell only.
- Keep the data in `fixtures/` synthetic. Do not add real policy or claim data.
- Do not count emulator results as IAM verification. Test IAM on a real AWS account.
- Update `GLOSSARY.md` when a domain term changes.
- Edit the `.mmd` files for diagram changes, then update `docs/diagrams/preview.html`.
- Use the `pr` skill for PR bodies, the `file-pr` skill for PR creation, the `unslop` skill for long prose, and the `domain-modeling` skill for domain model changes.
