"""Lambda entry points for the claims checker PoC."""

from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import datetime, timezone
from email import message_from_bytes
from email.utils import parseaddr

import boto3
from botocore.exceptions import ClientError

try:
    from . import agent as agent_module
    from . import engine, store
    from .openweather import OpenWeatherHistoryClient, OpenWeatherError
except ImportError:
    import agent as agent_module  # type: ignore
    import engine  # type: ignore
    import store  # type: ignore
    from openweather import OpenWeatherHistoryClient, OpenWeatherError  # type: ignore


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_response(status: int, body) -> dict:
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "access-control-allow-origin": "*"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def _parse_body(event: dict):
    raw = event.get("body")
    if not raw:
        return {}
    if event.get("isBase64Encoded"):
        import base64

        raw = base64.b64decode(raw).decode("utf-8")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _headers(event: dict) -> dict:
    return {key.lower(): value for key, value in (event.get("headers") or {}).items()}


def _start_execution(claim: dict) -> None:
    client = boto3.client("stepfunctions")
    try:
        client.start_execution(
            stateMachineArn=os.environ["STATE_MACHINE_ARN"],
            name=claim["claimId"],
            input=json.dumps(claim, ensure_ascii=False),
        )
    except ClientError as error:
        if "AlreadyExists" in str(error) or "already exists" in str(error).lower():
            return
        raise


def _state_machine_arn() -> str:
    return os.environ.get("STATE_MACHINE_ARN", "")


def _claim_payload(claim_id: str) -> dict | None:
    claim = store.get_claim(claim_id)
    if not claim:
        return None
    decisions = store.query_decisions(claim_id)
    latest = next(
        (d for d in decisions if d["decisionId"] == claim.get("decisionId")),
        decisions[-1] if decisions else None,
    )
    drafts = []
    for decision in decisions:
        key = decision.get("draftEmailKey")
        if key:
            draft = store.get_json(key)
            if draft:
                drafts.append(draft)
    return {"claim": claim, "decision": latest, "decisions": decisions, "drafts": drafts}


def _secret_value(secret_arn: str) -> str:
    response = boto3.client("secretsmanager").get_secret_value(SecretId=secret_arn)
    value = response["SecretString"]
    if value.startswith("{"):
        data = json.loads(value)
        for key in ("apiKey", "api_key", "key"):
            if key in data:
                return data[key]
    return value


# ---------------------------------------------------------------------------
# API Gateway HTTP API handler
# ---------------------------------------------------------------------------


def api_handler(event, context):
    method = (
        event.get("requestContext", {}).get("http", {}).get("method")
        or event.get("httpMethod")
        or ""
    )
    path = event.get("rawPath") or event.get("requestContext", {}).get("http", {}).get("path") or ""
    route = event.get("routeKey") or ""
    params = event.get("pathParameters") or {}
    claim_id = params.get("claimId")

    if method == "POST" and (route == "POST /claims" or path.rstrip("/") == "/claims"):
        return _post_claim(event)

    if method == "GET" and (route == "GET /analyst/queue" or path.rstrip("/") == "/analyst/queue"):
        return _get_analyst_queue()

    review_match = re.fullmatch(r"/analyst/claims/([^/]+)/review", path)
    if method == "POST" and (route == "POST /analyst/claims/{claimId}/review" or review_match):
        if not claim_id and review_match:
            claim_id = review_match.group(1)
        return _post_review(claim_id, event)

    claim_match = re.fullmatch(r"/claims/([^/]+)", path)
    if method == "GET" and (route == "GET /claims/{claimId}" or claim_match):
        if not claim_id and claim_match:
            claim_id = claim_match.group(1)
        payload = _claim_payload(claim_id)
        if not payload:
            return _json_response(404, {"error": "claim not found"})
        return _json_response(200, payload)

    return _json_response(404, {"error": "route not found"})


def _post_claim(event):
    body = _parse_body(event)
    if not isinstance(body, dict):
        return _json_response(400, {"error": "invalid JSON body"})
    headers = _headers(event)
    idem_key = headers.get("idempotency-key") or body.get("messageId")
    if not idem_key:
        return _json_response(400, {"error": "Idempotency-Key header is required"})

    existing = store.find_claim_by_idempotency(idem_key)
    if existing:
        return _json_response(
            200,
            {
                "claimId": existing["claimId"],
                "status": existing.get("status"),
                "idempotentReplay": True,
            },
        )

    requested_id = body.get("claimId")
    if requested_id:
        existing = store.get_claim(requested_id)
        if existing:
            return _json_response(
                200,
                {
                    "claimId": existing["claimId"],
                    "status": existing.get("status"),
                    "idempotentReplay": True,
                },
            )

    claim_id = requested_id or f"CLM-{datetime.now(timezone.utc).year}-{uuid.uuid4().hex[:6].upper()}"
    received_at = body.get("receivedAt") or _now_iso()
    message_id = body.get("messageId") or idem_key
    bucket = os.environ["DOCUMENTS_BUCKET"]
    source_key = f"sources/{claim_id}/submission.json"
    claim = {
        "claimId": claim_id,
        "channel": body.get("channel") or "web_form",
        "messageId": message_id,
        "idempotencyKey": idem_key,
        "receivedAt": received_at,
        "sender": body.get("sender") or {"name": "", "email": ""},
        "subject": body.get("subject"),
        "body": body.get("body", ""),
        "sourceDocument": {"bucket": bucket, "key": source_key},
        "attachments": [],
        "facts": None,
        "policyId": None,
        "coverageId": None,
        "status": "processing",
        "decisionId": None,
        "duplicateOf": None,
        "draftEmailKey": None,
        "processingError": None,
    }
    store.put_claim(claim)
    store.put_json(source_key, claim)
    _start_execution(claim)
    return _json_response(202, {"claimId": claim_id, "status": "processing"})


def _get_analyst_queue():
    claims = store.query_claims_by_status("awaiting_analyst_review")
    items = []
    for claim in claims:
        payload = _claim_payload(claim["claimId"])
        if payload:
            items.append(payload)
    return _json_response(200, {"items": items})


def _post_review(claim_id, event):
    body = _parse_body(event)
    if not isinstance(body, dict):
        return _json_response(400, {"error": "invalid JSON body"})
    action = body.get("action")
    if action not in ("approve", "override"):
        return _json_response(400, {"error": "action must be approve or override"})
    note = body.get("note") or ""
    if action == "override" and not note.strip():
        return _json_response(400, {"error": "an override needs a note"})

    claim = store.get_claim(claim_id)
    if not claim:
        return _json_response(404, {"error": "claim not found"})
    decisions = store.query_decisions(claim_id)
    original = next(
        (d for d in decisions if d["decisionId"] == claim.get("decisionId")),
        decisions[-1] if decisions else None,
    )
    if not original:
        return _json_response(404, {"error": "decision not found"})

    result = engine.apply_analyst_override(
        original, action, note, body.get("outcome"), claim, decisions
    )
    store.put_decision(result["updatedOriginal"])

    draft_body = body.get("draftBody")
    if original.get("draftEmailKey"):
        original_draft = store.get_json(original["draftEmailKey"])
        if original_draft:
            if draft_body is not None:
                original_draft["body"] = draft_body
            if action == "approve":
                original_draft["status"] = "approved"
            elif action == "override":
                original_draft["status"] = "superseded"
            store.put_json(original["draftEmailKey"], original_draft)

    if action == "override":
        new_decision = result["decision"]
        new_draft = result["draft"]
        store.put_decision(new_decision)
        store.put_json(new_draft["s3Key"], new_draft)
        claim["decisionId"] = new_decision["decisionId"]
        claim["draftEmailKey"] = new_decision["draftEmailKey"]
    else:
        claim["decisionId"] = result["updatedOriginal"]["decisionId"]
    claim["status"] = "approved"
    store.put_claim(claim)

    payload = _claim_payload(claim_id)
    return _json_response(200, payload)


# ---------------------------------------------------------------------------
# SES -> SNS -> SQS raw email intake
# ---------------------------------------------------------------------------


def _body_text(message) -> str:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in (
                part.get("Content-Disposition") or ""
            ):
                payload = part.get_payload(decode=True) or b""
                return payload.decode(part.get_content_charset() or "utf-8", errors="replace")
        for part in message.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True) or b""
                html = payload.decode(part.get_content_charset() or "utf-8", errors="replace")
                text = re.sub(r"<[^>]+>", " ", html)
                return re.sub(r"\s+", " ", text).strip()
        return ""
    payload = message.get_payload(decode=True)
    if payload is None:
        return str(message.get_payload() or "")
    return payload.decode(message.get_content_charset() or "utf-8", errors="replace")


def _unwrap_json(value, depth: int = 3):
    for _ in range(depth):
        if not isinstance(value, str):
            return value
        try:
            value = json.loads(value)
        except (TypeError, json.JSONDecodeError):
            return None
    return value


def _ses_notification(record: dict) -> dict:
    parsed = _unwrap_json(record.get("body") or "")
    if isinstance(parsed, dict) and "Message" in parsed:
        parsed = _unwrap_json(parsed["Message"])
    return parsed if isinstance(parsed, dict) else {}


def email_parse_handler(event, context):
    processed = 0
    bucket = os.environ["DOCUMENTS_BUCKET"]
    for record in event.get("Records", []):
        notification = _ses_notification(record)
        receipt = notification.get("receipt") or {}
        action = receipt.get("action") or {}
        object_key = action.get("objectKey")
        mail = notification.get("mail") or {}
        if not object_key and record.get("s3", {}).get("object"):
            object_key = record["s3"]["object"].get("key")
        if not object_key:
            continue

        try:
            raw = store._s3().get_object(Bucket=bucket, Key=object_key)["Body"].read()
        except ClientError:
            continue
        message = message_from_bytes(raw)
        message_id = message.get("Message-ID") or mail.get("messageId") or object_key
        claim_id = "CLM-EMAIL-" + hashlib.sha256(message_id.encode("utf-8")).hexdigest()[:6].upper()
        if store.get_claim(claim_id):
            continue
        sender_name, sender_email = parseaddr(message.get("From") or "")
        body = _body_text(message)
        claim = {
            "claimId": claim_id,
            "channel": "email",
            "messageId": message_id,
            "idempotencyKey": message_id,
            "receivedAt": _now_iso(),
            "sender": {"name": sender_name or sender_email, "email": sender_email},
            "subject": message.get("Subject"),
            "body": body,
            "sourceDocument": {"bucket": bucket, "key": object_key, "rawEmailKey": object_key},
            "attachments": [],
            "facts": None,
            "policyId": None,
            "coverageId": None,
            "status": "processing",
            "decisionId": None,
            "duplicateOf": None,
            "draftEmailKey": None,
            "processingError": None,
        }
        store.put_claim(claim)
        store.put_json(f"sources/{claim_id}/submission.json", claim)
        _start_execution(claim)
        processed += 1
    return {"processed": processed}


# ---------------------------------------------------------------------------
# Step Functions task handlers
# ---------------------------------------------------------------------------


def agent_handler(event, context):
    return agent_module.handler(event, context)


def _claim_from_event(event: dict) -> dict:
    claim_id = event.get("claimId")
    stored = store.get_claim(claim_id) if claim_id else None
    if stored:
        return stored
    return {
        "claimId": claim_id,
        "channel": event.get("channel"),
        "messageId": event.get("messageId"),
        "receivedAt": event.get("receivedAt"),
        "sender": event.get("sender") or {},
        "subject": event.get("subject"),
        "body": event.get("body", ""),
    }


def policy_checks_handler(event, context):
    claim = _claim_from_event(event)
    agent_result = event.get("agent") or {}
    return engine.policy_checks(
        claim,
        agent_result,
        store.load_policies(),
        store.list_claims(),
        store.list_decisions(),
    )


def _referral(reason: str, eligibility: dict | None, details: dict | None = None) -> dict:
    eligibility = eligibility or {}
    details = dict(details or eligibility.get("facts") or {})
    policy = eligibility.get("policy")
    return engine._decision(
        "refer_to_analyst",
        [reason],
        policy,
        {"coverageId": eligibility.get("coverageId")} if eligibility.get("coverageId") else None,
        details,
        list(eligibility.get("evidenceRefs") or []),
        details.get("weatherRawResponseKey"),
    )


def weather_fetch_handler(event, context):
    eligibility = event.get("eligibility") or {}
    if eligibility.get("outcome") != "pass":
        return _referral("processing_error", eligibility)
    provider = os.environ.get("WEATHER_PROVIDER", "fixture")
    weather_key = (eligibility.get("facts") or {}).get("weatherRawResponseKey")
    station = None
    try:
        if provider == "fixture":
            fixture = store.get_json(os.environ.get("WEATHER_FIXTURE_KEY", "fixtures/weather.json")) or {}
            station = next(
                (s for s in fixture.get("stations", []) if s["stationId"] == eligibility["stationId"]),
                None,
            )
            if weather_key and station:
                store.put_json(weather_key, {"provider": "fixture", "station": station})
        else:
            secret_arn = os.environ.get("WEATHER_API_KEY_SECRET_ARN", "")
            if not secret_arn:
                return _referral("processing_error", eligibility)
            base_url = os.environ.get("WEATHER_API_BASE_URL") or "https://history.openweathermap.org"
            client = OpenWeatherHistoryClient(_secret_value(secret_arn), base_url=base_url)
            raw, observation = client.fetch_window(
                latitude=eligibility["venue"]["latitude"],
                longitude=eligibility["venue"]["longitude"],
                timezone=eligibility["timezone"],
                start=eligibility["window"]["start"],
                end=eligibility["window"]["end"],
                station_id=eligibility["stationId"],
                metric=eligibility["metric"],
            )
            if weather_key:
                store.put_json(weather_key, raw)
            station = observation
    except (OpenWeatherError, ClientError, ValueError) as error:
        details = dict(eligibility.get("facts") or {})
        details["processingError"] = str(error)[:200]
        return _referral("processing_error", eligibility, details)

    return engine.weather_checks(eligibility, station)


def compare_trigger_handler(event, context):
    weather = event.get("weather") or {}
    if weather.get("outcome") != "pass":
        return _referral("processing_error", weather)
    return engine.compare_trigger(weather)


def record_decision_handler(event, context):
    claim = _claim_from_event(event)
    decision_input = event.get("decision") or {}
    agent_result = event.get("agent") or {}
    if decision_input.get("outcome") not in (
        "pay",
        "reject",
        "request_information",
        "refer_to_analyst",
        "duplicate",
    ):
        decision_input = _referral("processing_error", event.get("eligibility"))

    decision, draft = engine.finalize_decision(claim, decision_input, agent_result)
    store.put_decision(decision)
    store.put_json(draft["s3Key"], draft)
    store.put_json(
        f"evidence/{claim['claimId']}/{decision['decisionId']}.json",
        {
            "claimId": claim["claimId"],
            "decisionId": decision["decisionId"],
            "facts": decision["facts"],
            "evidenceRefs": decision["evidenceRefs"],
        },
    )
    claim.update(
        {
            "facts": agent_result.get("facts"),
            "policyId": decision.get("policyId"),
            "coverageId": decision.get("coverageId"),
            "decisionId": decision["decisionId"],
            "duplicateOf": (decision.get("facts") or {}).get("duplicateOf"),
            "draftEmailKey": decision["draftEmailKey"],
            "status": "duplicate" if decision["outcome"] == "duplicate" else "awaiting_analyst_review",
            "processingError": None,
        }
    )
    store.put_claim(claim)
    return {
        "recorded": True,
        "claimId": claim["claimId"],
        "decisionId": decision["decisionId"],
        "outcome": decision["outcome"],
    }
