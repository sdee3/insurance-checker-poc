locals {
  fixture_dir  = "${path.module}/../fixtures"
  policies     = jsondecode(file("${local.fixture_dir}/policies.json")).policies
  policy_items = { for policy in local.policies : policy.policyId => policy }
  fixture_keys = fileset(local.fixture_dir, "*.json")
}

resource "aws_dynamodb_table_item" "policies" {
  for_each = local.policy_items

  table_name = aws_dynamodb_table.policies.name
  hash_key   = aws_dynamodb_table.policies.hash_key
  item       = jsonencode({ policyId = { S = each.key }, data = { S = jsonencode(each.value) } })
}

resource "aws_s3_object" "fixtures" {
  for_each = local.fixture_keys

  bucket = aws_s3_bucket.documents.id
  key    = "fixtures/${each.key}"
  source = "${local.fixture_dir}/${each.key}"
  etag   = filemd5("${local.fixture_dir}/${each.key}")
}
