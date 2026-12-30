# Monthly cost estimates

This document estimates the monthly infrastructure cost of the PoC. It uses public list prices for AWS in `us-east-1` and OpenWeather. Prices were checked on 30 December 2026. The document is an estimate, not a quote.

## Summary

Fixed costs are one Secrets Manager secret for the weather API key. All other costs scale with claim volume.

| Claims per month | Fixed AWS cost | AWS usage cost | OpenWeather | Total | Dominant cost |
| ---: | ---: | ---: | ---: | ---: | --- |
| 20 | $0.40 | $0.02 | $0.00 | $0.42 | Secrets Manager (95%) |
| 50 | $0.40 | $0.05 | $0.00 | $0.45 | Secrets Manager (88%) |
| 100 | $0.40 | $0.11 | $0.00 | $0.51 | Secrets Manager (79%) |
| 1,000 | $0.40 | $1.22 | $0.00 | $1.62 | AgentCore Runtime (33%) |

At 1,000 claims per month, the total is under $2 per month. The fixed secret cost dominates up to 100 claims per month. AgentCore Runtime is the largest line item at 1,000 claims per month.

## Cost by service

Amounts are in USD. Line items are rounded to $0.001. Totals use unrounded values.

| Service | 20 claims | 50 claims | 100 claims | 1,000 claims |
| --- | ---: | ---: | ---: | ---: |
| Secrets Manager (fixed) | $0.400 | $0.400 | $0.400 | $0.400 |
| API Gateway | $0.000 | $0.000 | $0.000 | $0.003 |
| Lambda | $0.000 | $0.000 | $0.000 | $0.000 |
| Step Functions | $0.000 | $0.000 | $0.000 | $0.150 |
| DynamoDB | $0.000 | $0.000 | $0.001 | $0.008 |
| S3 | $0.001 | $0.003 | $0.006 | $0.059 |
| SQS | $0.000 | $0.000 | $0.000 | $0.000 |
| SNS | $0.000 | $0.000 | $0.000 | $0.000 |
| SES | $0.004 | $0.010 | $0.020 | $0.200 |
| CloudWatch Logs | $0.001 | $0.001 | $0.003 | $0.026 |
| Secrets Manager API | $0.000 | $0.001 | $0.001 | $0.010 |
| Bedrock Nova Lite | $0.005 | $0.012 | $0.024 | $0.240 |
| AgentCore Runtime | $0.011 | $0.026 | $0.053 | $0.529 |
| OpenWeather | $0.000 | $0.000 | $0.000 | $0.000 |
| **Total** | **$0.42** | **$0.45** | **$0.51** | **$1.62** |

## Workload assumptions

The PoC has no production traffic data. These assumptions are the basis for the estimates.

| Item | Assumption |
| --- | --- |
| Claim path | Full happy path. No retries or failures. |
| Lambda | 6 invocations and 8.2 GB-seconds per claim. |
| Step Functions | 10 state transitions per claim. |
| API Gateway | 3 HTTP API requests per claim. |
| S3 | 6 PUT requests and 6 GET requests per claim. 100 KB stored per claim for 12 months. |
| DynamoDB | 10 write units and 10 read units per claim. 5 KB stored per claim for 12 months. |
| SQS | 3 requests per claim. |
| SNS | 1 publish per claim. |
| SES | 1 inbound email and 1 outbound email per claim. |
| CloudWatch Logs | 50 KB per claim and 14-day retention. |
| Secrets Manager | 1 stored secret and 2 API calls per claim. |
| Bedrock | Nova Lite with 2,000 input tokens and 500 output tokens per claim. |
| AgentCore Runtime | 10-second session with 1 vCPU and 2 GB memory on x86. |
| OpenWeather | 1 history API call per claim. |

The estimates apply always-free allowances for Lambda, Step Functions, SNS, SQS, and DynamoDB storage. They do not apply 12-month free tiers, new-account credits, or savings plans.

## Unit prices

All AWS prices are on-demand list prices for `us-east-1`. OpenWeather has no fixed monthly fee for this plan.

| Service | Meter | Price | Free allowance |
| --- | --- | --- | --- |
| AWS Lambda | Requests | $0.20 per 1M requests | 1M requests per month |
| AWS Lambda | Duration (x86) | $0.0000166667 per GB-second | 400,000 GB-seconds per month |
| API Gateway | HTTP API requests | $1.00 per 1M requests | 1M per month for 12 months |
| Step Functions | Standard state transitions | $0.000025 per transition | 4,000 per month |
| DynamoDB | On-demand writes | $0.625 per 1M write units | None |
| DynamoDB | On-demand reads | $0.125 per 1M read units | None |
| DynamoDB | Storage | $0.25 per GB-month | First 25 GB |
| S3 | Standard storage | $0.023 per GB-month | None |
| S3 | PUT, COPY, POST, LIST | $0.005 per 1,000 requests | None |
| S3 | GET and other requests | $0.0004 per 1,000 requests | None |
| SQS | Standard requests | $0.40 per 1M requests | 1M per month |
| SNS | API requests | $0.50 per 1M requests | 1M per month |
| SES | Inbound email | $0.10 per 1,000 emails | None |
| SES | Outbound email | $0.10 per 1,000 recipients | None |
| CloudWatch Logs | Ingestion | $0.50 per GB | None |
| CloudWatch Logs | Storage | $0.03 per GB-month | None |
| Secrets Manager | Secret storage | $0.40 per secret per month | None |
| Secrets Manager | API requests | $0.05 per 10,000 requests | None |
| Bedrock Nova Lite | Input tokens | $0.06 per 1M tokens | None |
| Bedrock Nova Lite | Output tokens | $0.24 per 1M tokens | None |
| AgentCore Runtime | x86 CPU | $0.1505 per vCPU-hour | None |
| AgentCore Runtime | Memory | $0.0199 per GB-hour | None |
| OpenWeather | API calls | $0.0015 per additional call | 1,000 calls per day |

The AgentCore Runtime estimate uses x86 consumption rates. Arm rates are lower at $0.1276 per vCPU-hour and $0.0169 per GB-hour.

## OpenWeather calls

At 1,000 claims per month, the average is about 33 calls per day. The free allowance is 1,000 calls per day. Set the daily call limit to 1,000 in the OpenWeather account to avoid charges.

Each call above the daily allowance costs $0.0015. For example, 1,100 calls in one day cost $0.15. Retries and repeat claims add calls.

## Limits

- The estimate excludes tax, the AWS Support plan, domain and DNS fees, data transfer, WAF, VPC endpoints, KMS keys, backups, remote Terraform state, CI/CD, and ECR storage. These items are production gaps in `docs/aws-architecture.md`.
- The PoC uses placeholder Lambda handlers. Real duration, token use, and log volume can change the estimate.
- The OpenWeather estimate uses the public One Call pay-as-you-go terms. Confirm that the History API endpoint is covered by these terms before the pilot.
- Free allowances apply to the whole AWS account, not to this project alone.
- The estimate is not a quote. Prices and usage can change.

## Sources

AWS prices come from the AWS Price List API and the public pricing pages for `us-east-1`, checked on 30 December 2026.

- AWS Price List API: https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json
- AWS Lambda pricing: https://aws.amazon.com/lambda/pricing/
- Amazon API Gateway pricing: https://aws.amazon.com/api-gateway/pricing/
- AWS Step Functions pricing: https://aws.amazon.com/step-functions/pricing/
- Amazon DynamoDB pricing: https://aws.amazon.com/dynamodb/pricing/on-demand/
- Amazon S3 pricing: https://aws.amazon.com/s3/pricing/
- Amazon SQS pricing: https://aws.amazon.com/sqs/pricing/
- Amazon SNS pricing: https://aws.amazon.com/sns/pricing/
- Amazon SES pricing: https://aws.amazon.com/ses/pricing/
- Amazon CloudWatch pricing: https://aws.amazon.com/cloudwatch/pricing/
- AWS Secrets Manager pricing: https://aws.amazon.com/secrets-manager/pricing/
- Amazon Bedrock pricing: https://aws.amazon.com/bedrock/pricing/
- Amazon Bedrock AgentCore pricing: https://aws.amazon.com/bedrock/agentcore/pricing/
- OpenWeather pricing: https://openweathermap.org/price
