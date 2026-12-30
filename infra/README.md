# Infrastructure

Terraform for the Fairweather claims checker PoC. It defines the AWS resources described in `docs/aws-architecture.md`.

## Layout

| File | Contents |
| --- | --- |
| `versions.tf` | Terraform and AWS provider versions. |
| `variables.tf` | Region, emulator settings, LLM adapter config, weather source, SES domain, retention. |
| `main.tf` | Provider configuration with the emulator endpoint override and CA bundle. |
| `storage.tf` | S3 documents bucket, DynamoDB tables. |
| `ingress.tf` | SES receipt rule set and rule, SNS topic, SQS email intake queue, bucket and topic policies. |
| `queue.tf` | Email intake queue and dead-letter queue. |
| `iam.tf` | Roles and policies for API, email parse, agent, workflow tasks, and Step Functions. |
| `lambda.tf` | Lambda functions and the SQS event source mapping. |
| `api.tf` | API Gateway HTTP API, routes, integration, Lambda permission. |
| `stepfunctions.tf` | Step Functions state machine with the eligibility and trigger branches. |
| `outputs.tf` | Resource names and URLs. |
| `placeholder/handler.py` | Placeholder Lambda handler for the API, email parse, and workflow tasks. |
| `emulator/Dockerfile` | Builds the local AWS Emulator container for macOS and Windows. |
| `terraform.tfvars.emulator.example` | Local emulator values. |

## Status

The agent Lambda deploys `../agent/handler.py`. The other Lambda functions deploy the placeholder handler. The IAM roles, data stores, queues, API routes, email ingress, and Step Functions definition are in place.

## Local emulator

See `docs/local-aws-emulator.md`.

```bash
terraform init
terraform validate
terraform plan -var-file=terraform.tfvars.emulator.example
terraform apply -var-file=terraform.tfvars.emulator.example
```

## AWS deployment

Do not commit state, real API keys, or production variable files. Set `llm_provider = "bedrock"` and `agent_runtime_arn` to an existing AgentCore Runtime ARN. Create the optional secrets out of band and pass only their ARNs.

Terraform creates IAM roles and policies with the real AWS provider. AWS Emulator does not evaluate them. Run IAM negative tests on AWS before production.
