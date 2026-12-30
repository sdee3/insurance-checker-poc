resource "aws_sns_topic" "email_intake" {
  name = "${local.name}-email-intake"
  tags = local.common_tags
}

resource "aws_sns_topic_policy" "email_intake" {
  arn = aws_sns_topic.email_intake.arn

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowSESPublish"
        Effect    = "Allow"
        Principal = { Service = "ses.amazonaws.com" }
        Action    = "sns:Publish"
        Resource  = aws_sns_topic.email_intake.arn
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
        }
      }
    ]
  })
}

resource "aws_sns_topic_subscription" "email_intake" {
  topic_arn            = aws_sns_topic.email_intake.arn
  protocol             = "sqs"
  endpoint             = aws_sqs_queue.email_intake.arn
  raw_message_delivery = true

  depends_on = [
    aws_sqs_queue_policy.email_intake,
    aws_sns_topic_policy.email_intake,
  ]
}

resource "aws_ses_receipt_rule_set" "claims" {
  rule_set_name = "${local.name}-inbound"
}

resource "aws_ses_receipt_rule" "claims_inbound" {
  name          = "store-raw-email-and-notify"
  rule_set_name = aws_ses_receipt_rule_set.claims.rule_set_name
  enabled       = true
  scan_enabled  = true
  recipients    = [var.ses_domain]

  s3_action {
    bucket_name       = aws_s3_bucket.documents.bucket
    object_key_prefix = "raw-emails/"
    position          = 1
  }

  sns_action {
    topic_arn = aws_sns_topic.email_intake.arn
    position  = 2
  }

  depends_on = [
    aws_s3_bucket_policy.ses_put,
    aws_sns_topic_policy.email_intake,
  ]
}

resource "aws_ses_active_receipt_rule_set" "claims" {
  rule_set_name = aws_ses_receipt_rule_set.claims.rule_set_name
}
