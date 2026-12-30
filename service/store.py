"""DynamoDB and S3 helpers shared by the Lambda handlers.

Each table item stores the record as a JSON string in a `data` attribute.
Key attributes and GSI attributes stay top-level strings for queries.
"""

from __future__ import annotations

import json
import os

def _client(service: str):
    import boto3

    return boto3.client(service)


def _ddb():
    return _client("dynamodb")


def _s3():
    return _client("s3")


def _missing_key(error) -> bool:
    return error.response.get("Error", {}).get("Code") in ("NoSuchKey", "404")


def _table(env_name: str) -> str:
    return os.environ[env_name]


def _bucket() -> str:
    return os.environ["DOCUMENTS_BUCKET"]


def get_json(key: str) -> dict | None:
    try:
        response = _s3().get_object(Bucket=_bucket(), Key=key)
    except Exception as error:
        if _missing_key(error):
            return None
        raise
    return json.loads(response["Body"].read().decode("utf-8"))


def put_json(key: str, value) -> None:
    _s3().put_object(
        Bucket=_bucket(),
        Key=key,
        Body=json.dumps(value, ensure_ascii=False).encode("utf-8"),
        ContentType="application/json",
    )


def put_claim(claim: dict) -> None:
    item = {
        "claimId": {"S": claim["claimId"]},
        "status": {"S": claim.get("status") or "received"},
        "receivedAt": {"S": claim.get("receivedAt") or ""},
        "idempotencyKey": {"S": claim.get("idempotencyKey") or claim.get("messageId") or ""},
        "data": {"S": json.dumps(claim, ensure_ascii=False)},
    }
    _ddb().put_item(TableName=_table("CLAIMS_TABLE"), Item=item)


def get_claim(claim_id: str) -> dict | None:
    response = _ddb().get_item(
        TableName=_table("CLAIMS_TABLE"),
        Key={"claimId": {"S": claim_id}},
    )
    item = response.get("Item")
    return json.loads(item["data"]["S"]) if item else None


def find_claim_by_idempotency(key: str) -> dict | None:
    response = _ddb().query(
        TableName=_table("CLAIMS_TABLE"),
        IndexName="idempotencyKey-index",
        KeyConditionExpression="idempotencyKey = :k",
        ExpressionAttributeValues={":k": {"S": key}},
        Limit=1,
    )
    items = response.get("Items", [])
    return json.loads(items[0]["data"]["S"]) if items else None


def list_claims() -> list[dict]:
    items = []
    kwargs = {"TableName": _table("CLAIMS_TABLE")}
    while True:
        response = _ddb().scan(**kwargs)
        items.extend(response.get("Items", []))
        if "LastEvaluatedKey" not in response:
            break
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
    return [json.loads(item["data"]["S"]) for item in items]


def query_claims_by_status(status: str) -> list[dict]:
    response = _ddb().query(
        TableName=_table("CLAIMS_TABLE"),
        IndexName="status-receivedAt-index",
        KeyConditionExpression="#s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": {"S": status}},
        ScanIndexForward=False,
    )
    return [json.loads(item["data"]["S"]) for item in response.get("Items", [])]


def put_decision(decision: dict) -> None:
    item = {
        "claimId": {"S": decision["claimId"]},
        "decisionId": {"S": decision["decisionId"]},
        "data": {"S": json.dumps(decision, ensure_ascii=False)},
    }
    _ddb().put_item(TableName=_table("DECISIONS_TABLE"), Item=item)


def query_decisions(claim_id: str) -> list[dict]:
    response = _ddb().query(
        TableName=_table("DECISIONS_TABLE"),
        KeyConditionExpression="claimId = :c",
        ExpressionAttributeValues={":c": {"S": claim_id}},
    )
    decisions = [json.loads(item["data"]["S"]) for item in response.get("Items", [])]
    decisions.sort(key=lambda item: item.get("createdAt", ""))
    return decisions


def list_decisions() -> list[dict]:
    items = []
    kwargs = {"TableName": _table("DECISIONS_TABLE")}
    while True:
        response = _ddb().scan(**kwargs)
        items.extend(response.get("Items", []))
        if "LastEvaluatedKey" not in response:
            break
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
    return [json.loads(item["data"]["S"]) for item in items]


def load_policies() -> list[dict]:
    items = []
    kwargs = {"TableName": _table("POLICIES_TABLE")}
    while True:
        response = _ddb().scan(**kwargs)
        items.extend(response.get("Items", []))
        if "LastEvaluatedKey" not in response:
            break
        kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
    return sorted(
        (json.loads(item["data"]["S"]) for item in items),
        key=lambda policy: policy["policyId"],
    )
