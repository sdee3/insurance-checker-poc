provider "aws" {
  region                      = var.aws_region
  skip_credentials_validation = var.emulator_mode
  skip_requesting_account_id  = var.emulator_mode
  skip_metadata_api_check     = var.emulator_mode
  s3_use_path_style           = var.emulator_mode

  custom_ca_bundle = var.emulator_mode ? coalesce(var.emulator_ca_bundle, pathexpand("~/.aws/emulator/9297/ca.pem")) : null

  endpoints {
    apigateway     = var.emulator_endpoint
    apigatewayv2   = var.emulator_endpoint
    dynamodb       = var.emulator_endpoint
    iam            = var.emulator_endpoint
    lambda         = var.emulator_endpoint
    logs           = var.emulator_endpoint
    s3             = var.emulator_endpoint
    secretsmanager = var.emulator_endpoint
    ses            = var.emulator_endpoint
    sns            = var.emulator_endpoint
    sqs            = var.emulator_endpoint
    stepfunctions  = var.emulator_endpoint
    sts            = var.emulator_endpoint
  }
}

data "aws_caller_identity" "current" {}

locals {
  name = var.project_name

  common_tags = {
    Project     = local.name
    Environment = var.emulator_mode ? "local-emulator" : "poc"
    ManagedBy   = "terraform"
  }

  function_names = toset([
    "api",
    "email-parse",
    "agent",
    "policy-checks",
    "weather-fetch",
    "compare-trigger",
    "record-decision",
  ])

  workflow_tasks = {
    "policy-checks" = {
      timeout     = 30
      memory_size = 256
      env = {
        TASK = "policy_checks"
      }
    }
    "weather-fetch" = {
      timeout     = 60
      memory_size = 256
      env = {
        TASK                       = "weather_fetch"
        WEATHER_PROVIDER           = var.weather_provider
        WEATHER_API_BASE_URL       = var.weather_api_base_url
        WEATHER_API_KEY_SECRET_ARN = var.weather_api_key_secret_arn
        WEATHER_FIXTURE_KEY        = "fixtures/weather.json"
      }
    }
    "compare-trigger" = {
      timeout     = 30
      memory_size = 256
      env = {
        TASK = "compare_trigger"
      }
    }
    "record-decision" = {
      timeout     = 30
      memory_size = 512
      env = {
        TASK              = "record_decision"
        DRAFT_TEMPLATE_ID = "decision-email-v1"
      }
    }
  }
}

data "archive_file" "lambda" {
  type        = "zip"
  source_file = "${path.module}/placeholder/handler.py"
  output_path = "${path.module}/.build/handler.zip"
}

data "archive_file" "agent" {
  type        = "zip"
  source_file = "${path.module}/../agent/handler.py"
  output_path = "${path.module}/.build/agent.zip"
}
