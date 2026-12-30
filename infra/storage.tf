resource "aws_s3_bucket" "documents" {
  bucket_prefix = "${local.name}-docs-"
  tags          = local.common_tags
}

resource "aws_s3_bucket_public_access_block" "documents" {
  bucket                  = aws_s3_bucket.documents.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_versioning" "documents" {
  bucket = aws_s3_bucket.documents.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "documents" {
  bucket = aws_s3_bucket.documents.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_policy" "ses_put" {
  bucket = aws_s3_bucket.documents.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowSESPutRawEmail"
        Effect    = "Allow"
        Principal = { Service = "ses.amazonaws.com" }
        Action    = ["s3:PutObject", "s3:PutObjectAcl"]
        Resource  = "${aws_s3_bucket.documents.arn}/raw-emails/*"
        Condition = {
          StringEquals = {
            "aws:SourceAccount" = data.aws_caller_identity.current.account_id
          }
        }
      }
    ]
  })

  depends_on = [aws_s3_bucket_public_access_block.documents]
}

resource "aws_dynamodb_table" "policies" {
  name         = "${local.name}-policies"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "policyId"

  attribute {
    name = "policyId"
    type = "S"
  }

  tags = local.common_tags
}

resource "aws_dynamodb_table" "claims" {
  name         = "${local.name}-claims"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "claimId"

  attribute {
    name = "claimId"
    type = "S"
  }

  attribute {
    name = "status"
    type = "S"
  }

  attribute {
    name = "receivedAt"
    type = "S"
  }

  attribute {
    name = "idempotencyKey"
    type = "S"
  }

  global_secondary_index {
    name            = "status-receivedAt-index"
    hash_key        = "status"
    range_key       = "receivedAt"
    projection_type = "ALL"
  }

  global_secondary_index {
    name            = "idempotencyKey-index"
    hash_key        = "idempotencyKey"
    projection_type = "ALL"
  }

  tags = local.common_tags
}

resource "aws_dynamodb_table" "decisions" {
  name         = "${local.name}-decisions"
  billing_mode = "PAY_PER_REQUEST"
  hash_key     = "claimId"
  range_key    = "decisionId"

  attribute {
    name = "claimId"
    type = "S"
  }

  attribute {
    name = "decisionId"
    type = "S"
  }

  tags = local.common_tags
}
