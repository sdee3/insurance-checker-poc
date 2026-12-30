"""Deterministic claims rules engine.

Port of frontend/src/engine.ts split into the Step Functions phases:
policy_checks (steps 1-5), weather_checks (step 6), compare_trigger (step 7).
"""

from __future__ import annotations

import math
import re
import unicodedata
from datetime import datetime, timezone

RULE_VERSION = "rules-v1"
PROMPT_VERSION = "extract-v1"
MODEL_ID = "stub/extract-v1"
CONFIDENCE_MIN = 0.85
HIGH_VALUE_AMOUNT = 50000

MONTHS = {
    "january": "01",
    "february": "02",
    "march": "03",
    "april": "04",
    "may": "05",
    "june": "06",
    "july": "07",
    "august": "08",
    "september": "09",
    "october": "10",
    "november": "11",
    "december": "12",
}

STOP_WORDS = {"in", "at", "the", "of", "on", "and", "de", "near"}


def tokens(text: str) -> list[str]:
    lowered = unicodedata.normalize("NFD", (text or "").lower())
    lowered = "".join(ch for ch in lowered if unicodedata.category(ch) != "Mn")
    lowered = re.sub(r"[^a-z0-9\s]", " ", lowered)
    return [w for w in lowered.split() if len(w) > 1 and w not in STOP_WORDS]


def sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text or "")
    return [part.strip() for part in parts if part.strip()]


def sentence_with(text: str, needle: str) -> str:
    lower = (needle or "").lower()
    for part in sentences(text):
        if lower in part.lower():
            return part
    return (text or "").strip()


def empty_fact() -> dict:
    return {"value": None, "confidence": 0, "evidenceQuote": ""}


def fact(value, evidence_quote: str) -> dict:
    return {"value": value, "confidence": 0.95, "evidenceQuote": evidence_quote}


def venue_candidates(policy: dict) -> list[str]:
    return [policy["venue"]["name"], *policy["venue"].get("aliases", [])]


def venue_matches(policy: dict, body: str) -> bool:
    words = set(tokens(body))
    for candidate in venue_candidates(policy):
        candidate_tokens = tokens(candidate)
        if candidate_tokens and all(word in words for word in candidate_tokens):
            return True
    return False


def extract_venue(body: str, policies: list[dict]) -> dict:
    best = None
    words = set(tokens(body))
    for policy in policies:
        for candidate in venue_candidates(policy):
            candidate_tokens = tokens(candidate)
            if candidate_tokens and all(word in words for word in candidate_tokens):
                if best is None or len(candidate_tokens) > best[1]:
                    best = (candidate, len(candidate_tokens))
    if not best:
        return empty_fact()
    label = best[0]
    return fact(label, sentence_with(body, tokens(label)[0]))


def extract_date(body: str) -> dict:
    named = re.search(
        r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})\b",
        body,
        re.IGNORECASE,
    )
    if named:
        day = named.group(1).zfill(2)
        month = MONTHS[named.group(2).lower()]
        value = f"{named.group(3)}-{month}-{day}"
        return fact(value, sentence_with(body, named.group(0)))
    iso = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", body)
    if iso:
        return fact(iso.group(1), sentence_with(body, iso.group(0)))
    return empty_fact()


def extract_amount(body: str) -> dict:
    match = re.search(r"€\s*(\d[\d,]*(?:\.\d+)?)", body)
    if not match:
        return empty_fact()
    try:
        value = float(match.group(1).replace(",", ""))
    except ValueError:
        return empty_fact()
    if value.is_integer():
        value = int(value)
    return fact(value, sentence_with(body, match.group(0)))


def extract_peril(body: str) -> dict:
    rain = re.search(r"\b(rain|rained|raining|rainfall)\b", body, re.IGNORECASE)
    wind = re.search(r"\b(wind|windy|gusts?)\b", body, re.IGNORECASE)
    candidates = [m for m in (rain, wind) if m is not None]
    if not candidates:
        return empty_fact()
    candidates.sort(key=lambda m: m.start())
    first = candidates[0]
    peril = "rain" if re.search(r"rain", first.group(0), re.IGNORECASE) else "wind_gust"
    return fact(peril, sentence_with(body, first.group(0)))


def extract_facts(body: str, policies: list[dict]) -> dict:
    policy_number = re.search(r"\bFW-\d{4}-\d{3}\b", body, re.IGNORECASE)
    return {
        "policyNumber": fact(policy_number.group(0).upper(), sentence_with(body, policy_number.group(0)))
        if policy_number
        else empty_fact(),
        "venue": extract_venue(body, policies),
        "eventDate": extract_date(body),
        "peril": extract_peril(body),
        "claimedAmount": extract_amount(body),
    }


def domain_of(email: str) -> str:
    parts = (email or "").split("@")
    return parts[1].lower() if len(parts) > 1 else ""


def policy_domains(policy: dict) -> list[str]:
    domains = set()
    holder = policy.get("policyholder") or {}
    if holder.get("emailDomain"):
        domains.add(holder["emailDomain"].lower())
    for contact in holder.get("authorizedContacts", []):
        if "@" in contact:
            domains.add(domain_of(contact))
    broker = policy.get("broker")
    if broker:
        if broker.get("emailDomain"):
            domains.add(broker["emailDomain"].lower())
        for contact in broker.get("authorizedContacts", []):
            if "@" in contact:
                domains.add(domain_of(contact))
    return list(domains)


def listed_contacts(policy: dict) -> list[str]:
    contacts = list((policy.get("policyholder") or {}).get("authorizedContacts", []))
    broker = policy.get("broker")
    if broker:
        contacts.extend(broker.get("authorizedContacts", []))
    return [contact.lower() for contact in contacts]


def resolve_policy(facts: dict, sender_email: str, policies: list[dict]) -> dict:
    stated = facts["policyNumber"]["value"]
    if stated:
        policy = next((p for p in policies if p["policyId"] == stated), None)
        if policy:
            venue_conflict = facts["venue"]["value"] is not None and not venue_matches(
                policy, facts["venue"]["evidenceQuote"]
            )
            date = facts["eventDate"]["value"]
            date_conflict = date is not None and (
                date < policy["event"]["startDate"] or date > policy["event"]["endDate"]
            )
            if venue_conflict or date_conflict:
                return {"kind": "conflict", "policy": policy}
            return {"kind": "policy", "policy": policy}

    email = (sender_email or "").lower()
    domain = domain_of(email)
    date = facts["eventDate"]["value"]
    candidates = []
    for policy in policies:
        if email in listed_contacts(policy):
            candidates.append(policy)
            continue
        signals = [
            domain in policy_domains(policy),
            venue_matches(policy, facts["venue"]["evidenceQuote"] or ""),
            date is not None and policy["event"]["startDate"] <= date <= policy["event"]["endDate"],
        ]
        if sum(1 for s in signals if s) >= 2:
            candidates.append(policy)

    if not candidates:
        return {"kind": "not_found"}
    if len(candidates) > 1:
        return {"kind": "ambiguous", "candidates": candidates}
    return {"kind": "policy", "policy": candidates[0]}


def pick_coverage(policy: dict, peril: str | None) -> dict | None:
    coverages = policy["coverages"]
    if len(coverages) == 1:
        return coverages[0]
    if peril:
        return next((c for c in coverages if c["peril"] == peril), None)
    return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    d_lat = math.radians(lat2 - lat1)
    d_lon = math.radians(lon2 - lon1)
    a = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lon / 2) ** 2
    )
    return 6371 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def meets_comparator(value: float, comparator: str, threshold: float) -> bool:
    if comparator == ">":
        return value > threshold
    if comparator == ">=":
        return value >= threshold
    if comparator == "<":
        return value < threshold
    return value <= threshold


def hourly_window(window: dict) -> tuple[str, list[int]]:
    start_hour = int(window["start"][11:13])
    end_hour = int(window["end"][11:13])
    date = window["start"][:10]
    return date, list(range(start_hour, end_hour))


def text_similarity(a: str, b: str) -> float:
    set_a = set(tokens(a))
    set_b = set(tokens(b))
    if not set_a or not set_b:
        return 0
    shared = len(set_a & set_b)
    return shared / (len(set_a) + len(set_b) - shared)


def missing_fields(policy: dict, facts: dict) -> list[str]:
    missing = []

    def check(name: str, value: dict) -> None:
        if value["value"] is None or value["confidence"] < CONFIDENCE_MIN:
            missing.append(name)

    check("claimedAmount", facts["claimedAmount"])
    if policy["event"]["startDate"] != policy["event"]["endDate"]:
        check("eventDate", facts["eventDate"])
    if len(policy["coverages"]) > 1:
        check("peril", facts["peril"])
    return missing


def build_explanation(outcome: str, reason_codes: list[str], policy: dict | None, details: dict) -> str:
    policy_id = policy["policyId"] if policy else "none"
    payout = details.get("payoutAmount") if isinstance(details.get("payoutAmount"), (int, float)) else None
    observed = details.get("observedValue") if isinstance(details.get("observedValue"), (int, float)) else None
    threshold = details.get("threshold") if isinstance(details.get("threshold"), (int, float)) else None
    unit = details.get("unit") if isinstance(details.get("unit"), str) else ""
    next_action = "Next action: an analyst must review the draft email in the queue."

    if outcome == "pay":
        return (
            f"Outcome: pay. Policy {policy_id} pays EUR {payout if payout is not None else 0}. "
            f"The observed value {observed} {unit} meets the trigger {details.get('comparator')} "
            f"{threshold} {unit}. {next_action}"
        )
    if outcome == "duplicate":
        return (
            f"Outcome: duplicate. This submission repeats claim {details.get('duplicateOf')} "
            f"with no new fact. {next_action}"
        )
    if outcome == "request_information":
        if reason_codes and reason_codes[0] == "sender_not_verified":
            return (
                f"Outcome: request information. The sender domain matches policy {policy_id}, "
                f"but the address is not a listed contact. Ask for contact confirmation. {next_action}"
            )
        if reason_codes and reason_codes[0] == "policy_not_identified":
            return (
                "Outcome: request information. No single policy matches the claim. "
                f"Ask for the policy number or more event details. {next_action}"
            )
        fields = ", ".join(details.get("missingFields", [])) if isinstance(details.get("missingFields"), list) else ""
        return (
            f"Outcome: request information. The claim is missing material fields: "
            f"{fields or 'none listed'}. {next_action}"
        )
    if outcome == "reject":
        if reason_codes and reason_codes[0] == "trigger_not_met":
            return (
                f"Outcome: reject. The observed value {observed} {unit} does not meet the trigger "
                f"{details.get('comparator')} {threshold} {unit} on policy {policy_id}. {next_action}"
            )
        if reason_codes and reason_codes[0] == "peril_not_covered":
            return (
                f"Outcome: reject. Policy {policy_id} does not cover the claimed peril. "
                f"Covered peril: {details.get('coveredPeril')}. {next_action}"
            )
        if reason_codes and reason_codes[0] == "event_not_covered":
            return (
                f"Outcome: reject. The claim date {details.get('eventDate')} is outside the policy "
                f"period or event dates for policy {policy_id}. {next_action}"
            )
        if reason_codes and reason_codes[0] == "outside_event_window":
            return (
                f"Outcome: reject. The claimed date {details.get('eventDate')} has no covered "
                f"event window on policy {policy_id}. {next_action}"
            )
        primary = reason_codes[0] if reason_codes else "unknown"
        return f"Outcome: reject. Reason: {primary}. {next_action}"

    checks = {
        "amount_exceeds_limit": f"The claimed amount EUR {details.get('claimedAmount')} is above the policy limit EUR {details.get('limit')}.",
        "high_value_claim": f"The claimed amount EUR {details.get('claimedAmount')} is above EUR {HIGH_VALUE_AMOUNT}.",
        "sender_not_verified": "The sender address is not a listed contact.",
        "ambiguous_policy_match": "More than one active policy matches the venue and date.",
        "policy_conflict": "The policy number conflicts with the venue or event date.",
        "sender_unknown": "The sender domain does not match the policy or broker.",
        "venue_mismatch": "The stated venue clearly differs from the policy venue.",
        "late_notification": "The claim arrived after the notice deadline.",
        "amount_mismatch": "The claimed amount differs from the coverage payout amount.",
        "conflicting_evidence": "Two sources conflict on a material fact.",
        "weather_data_incomplete": "The weather record has missing hourly values in the event window.",
        "weather_station_too_far": "The weather station is outside the policy maximum distance.",
        "conflicting_weather": "Weather sources conflict or units do not match.",
        "processing_error": "A system failure prevented a safe decision.",
    }
    reasons = " ".join(checks.get(code, f"Reason: {code}.") for code in reason_codes)
    return f"Outcome: refer to analyst. Policy {policy_id}. {reasons} {next_action}"


def _decision(
    outcome: str,
    reason_codes: list[str],
    policy: dict | None,
    coverage: dict | None,
    details: dict,
    evidence_refs: list[dict],
    weather_raw_key: str | None = None,
) -> dict:
    reason_codes = list(dict.fromkeys(reason_codes))
    explanation = build_explanation(outcome, reason_codes, policy, details)
    return {
        "outcome": outcome,
        "primaryReasonCode": reason_codes[0] if reason_codes else "processing_error",
        "reasonCodes": reason_codes,
        "policyId": policy["policyId"] if policy else None,
        "coverageId": coverage["coverageId"] if coverage else None,
        "policyVersion": policy["policyVersion"] if policy else None,
        "facts": details,
        "evidenceRefs": evidence_refs,
        "explanation": explanation,
        "weatherRawResponseKey": weather_raw_key if isinstance(weather_raw_key, str) else None,
    }


def _parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def policy_checks(
    claim: dict,
    agent_result: dict,
    policies: list[dict],
    existing_claims: list[dict],
    existing_decisions: list[dict],
) -> dict:
    facts = agent_result.get("facts") if isinstance(agent_result, dict) else extract_facts(claim.get("body", ""), policies)
    facts = facts or extract_facts(claim.get("body", ""), policies)
    resolution = resolve_policy(facts, claim.get("sender", {}).get("email", ""), policies)

    policy = resolution.get("policy") if "policy" in resolution else None
    reason_codes: list[str] = []
    outcome = None
    coverage = None
    details = {
        "claimedAmount": facts["claimedAmount"]["value"],
        "eventDate": facts["eventDate"]["value"],
        "peril": facts["peril"]["value"],
    }
    evidence_refs: list[dict] = []

    def add_fact_evidence(name: str, value: dict) -> None:
        if value["value"] is not None:
            evidence_refs.append(
                {
                    "label": f"claim.{name}",
                    "detail": f"{value['value']} — \"{value['evidenceQuote']}\" (confidence {value['confidence']})",
                }
            )

    add_fact_evidence("claimedAmount", facts["claimedAmount"])
    add_fact_evidence("eventDate", facts["eventDate"])
    add_fact_evidence("peril", facts["peril"])
    add_fact_evidence("venue", facts["venue"])
    add_fact_evidence("policyNumber", facts["policyNumber"])

    if resolution["kind"] == "not_found":
        return _decision("request_information", ["policy_not_identified"], None, None, details, evidence_refs)
    if resolution["kind"] == "ambiguous":
        details["candidatePolicyIds"] = [p["policyId"] for p in resolution["candidates"]]
        details["limit"] = None
        return _decision("refer_to_analyst", ["ambiguous_policy_match"], None, None, details, evidence_refs)
    if resolution["kind"] == "conflict":
        return _decision("refer_to_analyst", ["policy_conflict"], policy, None, details, evidence_refs)

    matched_policy = resolution["policy"]
    details["policyId"] = matched_policy["policyId"]
    details["limit"] = matched_policy["limit"]

    if matched_policy["status"] != "active":
        return _decision("reject", ["policy_inactive"], matched_policy, None, details, evidence_refs)

    coverage = pick_coverage(matched_policy, facts["peril"]["value"])
    if coverage:
        details["coverageId"] = coverage["coverageId"]
        details["payoutAmount"] = coverage["payoutAmount"]
        details["threshold"] = coverage["threshold"]
        details["comparator"] = coverage["comparator"]
        details["unit"] = coverage["unit"]

    sender_email = claim.get("sender", {}).get("email", "").lower()
    listed = sender_email in listed_contacts(matched_policy)
    known_domain = domain_of(sender_email) in policy_domains(matched_policy)

    decisions_by_id = {d["decisionId"]: d for d in existing_decisions if "decisionId" in d}
    duplicate_of = None
    for existing in existing_claims:
        if existing.get("claimId") == claim.get("claimId") or existing.get("duplicateOf"):
            continue
        existing_decision = decisions_by_id.get(existing.get("decisionId"))
        if not existing_decision or existing_decision.get("outcome") == "duplicate":
            continue
        if existing_decision.get("policyId") != matched_policy["policyId"]:
            continue
        if existing.get("sender", {}).get("email", "").lower() != sender_email:
            continue
        existing_facts = existing_decision.get("facts", {})
        same_facts = (
            existing_facts.get("claimedAmount") == facts["claimedAmount"]["value"]
            and existing_facts.get("eventDate") == facts["eventDate"]["value"]
            and existing_facts.get("peril") == facts["peril"]["value"]
        )
        if same_facts and text_similarity(existing.get("body", ""), claim.get("body", "")) >= 0.5:
            duplicate_of = existing
            break

    if duplicate_of:
        details["duplicateOf"] = duplicate_of["claimId"]
        original_decision = decisions_by_id.get(duplicate_of.get("decisionId"))
        details["originalOutcome"] = original_decision.get("outcome") if original_decision else None
        return _decision("duplicate", ["duplicate_submission"], matched_policy, coverage, details, evidence_refs)

    if not known_domain:
        reason_codes.append("sender_unknown")
    if facts["venue"]["value"] is not None and not venue_matches(matched_policy, claim.get("body", "")):
        reason_codes.append("venue_mismatch")
    event_end = _parse_iso(f"{matched_policy['event']['endDate']}T23:59:59Z")
    received = _parse_iso(claim.get("receivedAt") or datetime.now(timezone.utc).isoformat())
    deadline_days = (received - event_end).total_seconds() / 86400
    if deadline_days > matched_policy["noticeDeadlineDays"]:
        reason_codes.append("late_notification")
    claimed_amount = facts["claimedAmount"]["value"]
    if claimed_amount is not None:
        if claimed_amount > matched_policy["limit"]:
            reason_codes.append("amount_exceeds_limit")
        elif coverage and claimed_amount != coverage["payoutAmount"]:
            reason_codes.append("amount_mismatch")
        if claimed_amount > HIGH_VALUE_AMOUNT:
            reason_codes.append("high_value_claim")
    sender_not_verified = known_domain and not listed
    if sender_not_verified:
        reason_codes.append("sender_not_verified")
    if reason_codes:
        return _decision("refer_to_analyst", reason_codes, matched_policy, coverage, details, evidence_refs)

    missing = missing_fields(matched_policy, facts)
    if missing:
        details["missingFields"] = missing
        return _decision("request_information", ["missing_material_field"], matched_policy, coverage, details, evidence_refs)

    if not coverage or (facts["peril"]["value"] is not None and coverage["peril"] != facts["peril"]["value"]):
        details["coveredPeril"] = ", ".join(c["peril"] for c in matched_policy["coverages"])
        return _decision("reject", ["peril_not_covered"], matched_policy, coverage, details, evidence_refs)

    event_date = facts["eventDate"]["value"] or matched_policy["event"]["startDate"]
    details["eventDate"] = event_date
    if event_date < matched_policy["event"]["startDate"] or event_date > matched_policy["event"]["endDate"]:
        return _decision("reject", ["event_not_covered"], matched_policy, coverage, details, evidence_refs)

    window = next((w for w in coverage["windows"] if w["start"][:10] == event_date), None)
    if not window:
        return _decision("reject", ["outside_event_window"], matched_policy, coverage, details, evidence_refs)

    details["window"] = f"{window['start'][11:16]}–{window['end'][11:16]} on {event_date}"
    details["timezone"] = matched_policy["event"]["timezone"]
    weather_key = f"weather-cache/{matched_policy['policyId']}/{event_date}.json"
    details["weatherRawResponseKey"] = weather_key

    return {
        "outcome": "pass",
        "policyId": matched_policy["policyId"],
        "coverageId": coverage["coverageId"],
        "policyVersion": matched_policy["policyVersion"],
        "facts": details,
        "evidenceRefs": evidence_refs,
        "eventDate": event_date,
        "window": window,
        "timezone": matched_policy["event"]["timezone"],
        "stationId": coverage["weather"]["stationId"],
        "maxDistanceKm": coverage["weather"]["maxDistanceKm"],
        "metric": coverage["metric"],
        "aggregation": coverage["aggregation"],
        "comparator": coverage["comparator"],
        "threshold": coverage["threshold"],
        "unit": coverage["unit"],
        "payoutAmount": coverage["payoutAmount"],
        "venue": {
            "name": matched_policy["venue"]["name"],
            "latitude": matched_policy["venue"]["latitude"],
            "longitude": matched_policy["venue"]["longitude"],
        },
        "policy": matched_policy,
    }


def weather_checks(eligibility: dict, station: dict) -> dict:
    """Step 6: verify the station record and compute the observed aggregate."""
    policy = eligibility.get("policy")
    details = dict(eligibility.get("facts") or {})
    evidence_refs = list(eligibility.get("evidenceRefs") or [])
    weather_key = eligibility["facts"].get("weatherRawResponseKey")
    coverage_id = eligibility.get("coverageId")
    policy_id = eligibility.get("policyId")

    if not station:
        details["stationId"] = eligibility.get("stationId")
        return _decision(
            "refer_to_analyst",
            ["weather_data_incomplete"],
            policy,
            {"coverageId": coverage_id},
            details,
            evidence_refs,
            weather_key,
        )

    details["stationId"] = station["stationId"]
    venue = eligibility["venue"]
    distance_km = haversine_km(
        venue["latitude"], venue["longitude"], station["latitude"], station["longitude"]
    )
    details["distanceKm"] = round(distance_km, 1)
    if distance_km > eligibility["maxDistanceKm"]:
        return _decision(
            "refer_to_analyst",
            ["weather_station_too_far"],
            policy,
            {"coverageId": coverage_id},
            details,
            evidence_refs,
            weather_key,
        )
    if station.get("metric") != eligibility["metric"] or station.get("unit") != eligibility["unit"]:
        return _decision(
            "refer_to_analyst",
            ["conflicting_weather"],
            policy,
            {"coverageId": coverage_id},
            details,
            evidence_refs,
            weather_key,
        )

    date, hours = hourly_window(eligibility["window"])
    day_values = (station.get("days") or {}).get(date)
    if not day_values:
        return _decision(
            "refer_to_analyst",
            ["weather_data_incomplete"],
            policy,
            {"coverageId": coverage_id},
            details,
            evidence_refs,
            weather_key,
        )
    hourly = [day_values[hour] if hour < len(day_values) else None for hour in hours]
    details["hourlyValues"] = hourly
    if any(value is None for value in hourly):
        return _decision(
            "refer_to_analyst",
            ["weather_data_incomplete"],
            policy,
            {"coverageId": coverage_id},
            details,
            evidence_refs,
            weather_key,
        )

    numbers = [float(value) for value in hourly]
    if eligibility["aggregation"] == "sum":
        observed = sum(numbers)
    else:
        observed = max(numbers)
    details["observedValue"] = round(observed, 2)
    evidence_refs.append(
        {
            "label": "weather.observations",
            "detail": f"{station['stationId']} hours {hours[0]}:00–{hours[-1]}:00: {', '.join(str(n) for n in numbers)}",
        }
    )
    evidence_refs.append(
        {
            "label": "weather.aggregate",
            "detail": f"{eligibility['aggregation']} = {details['observedValue']} {eligibility['unit']}",
        }
    )

    return {
        "outcome": "pass",
        "policyId": policy_id,
        "coverageId": coverage_id,
        "policyVersion": eligibility.get("policyVersion"),
        "facts": details,
        "evidenceRefs": evidence_refs,
        "observedValue": details["observedValue"],
        "hourlyValues": hourly,
        "aggregation": eligibility["aggregation"],
        "comparator": eligibility["comparator"],
        "threshold": eligibility["threshold"],
        "unit": eligibility["unit"],
        "payoutAmount": eligibility["payoutAmount"],
        "stationId": station["stationId"],
        "weatherRawResponseKey": weather_key,
        "policy": policy,
    }


def compare_trigger(weather: dict) -> dict:
    """Step 7: compare the aggregate with the policy threshold."""
    details = dict(weather.get("facts") or {})
    policy = weather.get("policy")
    coverage = {"coverageId": weather.get("coverageId")} if weather.get("coverageId") else None
    observed = weather["observedValue"]
    if meets_comparator(observed, weather["comparator"], weather["threshold"]):
        outcome = "pay"
        reason_codes = ["trigger_met"]
        details["payoutAmount"] = weather["payoutAmount"]
    else:
        outcome = "reject"
        reason_codes = ["trigger_not_met"]
        details["payoutAmount"] = 0
    return _decision(
        outcome,
        reason_codes,
        policy,
        coverage,
        details,
        list(weather.get("evidenceRefs") or []),
        weather.get("weatherRawResponseKey"),
    )


def render_draft(claim: dict, decision_id: str, outcome: str, explanation: str) -> dict:
    subject_prefix = {
        "pay": "Claim accepted for payment review",
        "reject": "Claim decision",
        "request_information": "More information needed for your claim",
        "refer_to_analyst": "Claim under review",
        "duplicate": "Claim already received",
    }
    raw_subject = claim.get("subject") or "Your claim"
    base_subject = re.sub(r"^(re:\s*)", "", raw_subject, flags=re.IGNORECASE)
    subject = f"{subject_prefix.get(outcome, 'Claim decision')}: {base_subject}"
    sender_name = (claim.get("sender") or {}).get("name") or "Claimant"
    body = "\n".join(
        [
            f"Dear {sender_name},",
            "",
            f"We refer to your claim ({claim['claimId']}).",
            "",
            explanation,
            "",
            "Fairweather Insurance claims team",
        ]
    )
    return {
        "draftId": f"DRF-{claim['claimId']}-{decision_id}",
        "claimId": claim["claimId"],
        "decisionId": decision_id,
        "templateId": "decision-email-v1",
        "to": (claim.get("sender") or {}).get("email", ""),
        "subject": subject,
        "body": body,
        "s3Key": f"drafts/{claim['claimId']}/{decision_id}.json",
        "status": "draft",
        "renderedBy": "template",
    }


def finalize_decision(claim: dict, decision_input: dict, agent_result: dict) -> tuple[dict, dict]:
    decision_id = f"DEC-{claim['claimId']}-auto"
    outcome = decision_input["outcome"]
    explanation = decision_input.get("explanation") or build_explanation(
        outcome, decision_input.get("reasonCodes", []), None, decision_input.get("facts", {})
    )
    draft = render_draft(claim, decision_id, outcome, explanation)
    decision = {
        "decisionId": decision_id,
        "claimId": claim["claimId"],
        "origin": "auto",
        "supersedesDecisionId": None,
        "outcome": outcome,
        "primaryReasonCode": decision_input.get("primaryReasonCode") or decision_input.get("reasonCodes", ["processing_error"])[0],
        "reasonCodes": decision_input.get("reasonCodes", []),
        "policyId": decision_input.get("policyId"),
        "coverageId": decision_input.get("coverageId"),
        "policyVersion": decision_input.get("policyVersion"),
        "facts": decision_input.get("facts", {}),
        "evidenceRefs": decision_input.get("evidenceRefs", []),
        "explanation": explanation,
        "weatherRawResponseKey": decision_input.get("weatherRawResponseKey"),
        "draftEmailKey": draft["s3Key"],
        "ruleVersion": RULE_VERSION,
        "promptVersion": (agent_result or {}).get("promptVersion") or PROMPT_VERSION,
        "modelId": (agent_result or {}).get("modelId") or MODEL_ID,
        "createdAt": datetime.now(timezone.utc).isoformat(),
        "review": None,
    }
    return decision, draft


def apply_analyst_override(
    original: dict,
    action: str,
    note: str,
    override_outcome: str | None,
    claim: dict,
    existing_decisions: list[dict],
) -> dict:
    now = datetime.now(timezone.utc).isoformat()
    if action == "approve":
        updated = dict(original)
        updated["review"] = {
            "status": "approved",
            "analystId": "analyst-1",
            "note": note,
            "decidedAt": now,
        }
        return {"decision": updated, "draft": None, "updatedOriginal": updated}

    outcome = override_outcome or original["outcome"]
    next_number = sum(1 for item in existing_decisions if item.get("origin") == "analyst") + 1
    decision_id = f"DEC-{claim['claimId']}-analyst-{next_number}"
    explanation = (
        f"Outcome: {outcome}. Analyst override of {original['decisionId']}. "
        f"Note: {note or 'No note given.'}"
    )
    draft = render_draft(claim, decision_id, outcome, explanation)
    decision = dict(original)
    decision.update(
        {
            "decisionId": decision_id,
            "origin": "analyst",
            "supersedesDecisionId": original["decisionId"],
            "outcome": outcome,
            "primaryReasonCode": "analyst_override",
            "reasonCodes": ["analyst_override", *original.get("reasonCodes", [])],
            "explanation": explanation,
            "draftEmailKey": draft["s3Key"],
            "createdAt": now,
            "review": {
                "status": "overridden",
                "analystId": "analyst-1",
                "note": note,
                "decidedAt": now,
            },
        }
    )
    updated_original = dict(original)
    updated_original["review"] = {
        "status": "overridden",
        "analystId": "analyst-1",
        "note": note,
        "decidedAt": now,
    }
    return {"decision": decision, "draft": draft, "updatedOriginal": updated_original}
