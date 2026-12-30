resource "aws_sqs_queue" "email_intake_dlq" {
  name                      = "${local.name}-email-intake-dlq"
  message_retention_seconds = 1209600
  tags                      = local.common_tags
}

resource "aws_sqs_queue" "email_intake" {
  name                       = "${local.name}-email-intake"
  visibility_timeout_seconds = 180
  message_retention_seconds  = 345600
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.email_intake_dlq.arn
    maxReceiveCount     = 3
  })
  tags = local.common_tags
}

resource "aws_sqs_queue_policy" "email_intake" {
  queue_url = aws_sqs_queue.email_intake.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowSNSDeliver"
        Effect    = "Allow"
        Principal = { Service = "sns.amazonaws.com" }
        Action    = "sqs:SendMessage"
        Resource  = aws_sqs_queue.email_intake.arn
        Condition = {
          ArnEquals = {
            "aws:SourceArn" = aws_sns_topic.email_intake.arn
          }
        }
      }
    ]
  })
}
