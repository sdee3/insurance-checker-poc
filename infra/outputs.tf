output "api_endpoint" {
  description = "Base URL of the HTTP API."
  value       = aws_apigatewayv2_stage.default.invoke_url
}

output "documents_bucket" {
  description = "Bucket for raw emails, source documents, weather cache, evidence, fixtures, and drafts."
  value       = aws_s3_bucket.documents.bucket
}

output "policies_table" {
  value = aws_dynamodb_table.policies.name
}

output "claims_table" {
  value = aws_dynamodb_table.claims.name
}

output "decisions_table" {
  value = aws_dynamodb_table.decisions.name
}

output "claims_queue_url" {
  description = "SQS queue for SES email intake notifications."
  value       = aws_sqs_queue.email_intake.url
}

output "email_intake_queue_url" {
  value = aws_sqs_queue.email_intake.url
}

output "email_intake_dlq_url" {
  value = aws_sqs_queue.email_intake_dlq.url
}

output "state_machine_arn" {
  value = aws_sfn_state_machine.claims.arn
}

output "ses_rule_set_name" {
  value = aws_ses_receipt_rule_set.claims.rule_set_name
}

output "api_function_name" {
  value = aws_lambda_function.api.function_name
}

output "email_parse_function_name" {
  value = aws_lambda_function.email_parse.function_name
}

output "agent_function_name" {
  value = aws_lambda_function.agent.function_name
}
