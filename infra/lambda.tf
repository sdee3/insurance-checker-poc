resource "aws_cloudwatch_log_group" "lambda" {
  for_each = local.function_names

  name              = "/aws/lambda/${local.name}-${each.key}"
  retention_in_days = var.log_retention_days
  tags              = local.common_tags
}

locals {
  common_env = {
    POLICIES_TABLE   = aws_dynamodb_table.policies.name
    CLAIMS_TABLE     = aws_dynamodb_table.claims.name
    DECISIONS_TABLE  = aws_dynamodb_table.decisions.name
    DOCUMENTS_BUCKET = aws_s3_bucket.documents.bucket
  }
}

resource "aws_lambda_function" "api" {
  function_name    = "${local.name}-api"
  role             = aws_iam_role.api.arn
  runtime          = var.lambda_runtime
  handler          = "handler.api_handler"
  filename         = data.archive_file.service.output_path
  source_code_hash = data.archive_file.service.output_base64sha256
  timeout          = 29
  memory_size      = 512

  environment {
    variables = merge(local.common_env, {
      STATE_MACHINE_ARN = aws_sfn_state_machine.claims.arn
    })
  }

  tags = local.common_tags

  depends_on = [aws_cloudwatch_log_group.lambda["api"]]
}

resource "aws_lambda_function" "email_parse" {
  function_name    = "${local.name}-email-parse"
  role             = aws_iam_role.email_parse.arn
  runtime          = var.lambda_runtime
  handler          = "handler.email_parse_handler"
  filename         = data.archive_file.service.output_path
  source_code_hash = data.archive_file.service.output_base64sha256
  timeout          = 30
  memory_size      = 256

  environment {
    variables = merge(local.common_env, {
      RAW_EMAIL_PREFIX  = "raw-emails/"
      STATE_MACHINE_ARN = aws_sfn_state_machine.claims.arn
    })
  }

  tags = local.common_tags

  depends_on = [aws_cloudwatch_log_group.lambda["email-parse"]]
}

resource "aws_lambda_event_source_mapping" "email_parse" {
  event_source_arn = aws_sqs_queue.email_intake.arn
  function_name    = aws_lambda_function.email_parse.arn
  batch_size       = 1
}

resource "aws_lambda_function" "agent" {
  function_name    = "${local.name}-agent"
  role             = aws_iam_role.agent.arn
  runtime          = var.lambda_runtime
  handler          = "handler.agent_handler"
  filename         = data.archive_file.service.output_path
  source_code_hash = data.archive_file.service.output_base64sha256
  timeout          = 90
  memory_size      = 512

  environment {
    variables = merge(local.common_env, {
      AGENT_RUNTIME_ARN      = var.agent_runtime_arn
      LLM_PROVIDER           = var.llm_provider
      LLM_BASE_URL           = var.llm_base_url
      LLM_MODEL_ID           = var.llm_model_id
      LLM_API_KEY_SECRET_ARN = var.llm_api_key_secret_arn
      PROMPT_VERSION         = var.prompt_version
    })
  }

  tags = local.common_tags

  depends_on = [aws_cloudwatch_log_group.lambda["agent"]]
}

resource "aws_lambda_function" "task" {
  for_each = local.workflow_tasks

  function_name    = "${local.name}-${each.key}"
  role             = aws_iam_role.workflow.arn
  runtime          = var.lambda_runtime
  handler          = "handler.${replace(each.key, "-", "_")}_handler"
  filename         = data.archive_file.service.output_path
  source_code_hash = data.archive_file.service.output_base64sha256
  timeout          = each.value.timeout
  memory_size      = each.value.memory_size

  environment {
    variables = merge(local.common_env, each.value.env)
  }

  tags = local.common_tags

  depends_on = [aws_cloudwatch_log_group.lambda]
}
