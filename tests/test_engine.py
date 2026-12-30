import json
import unittest
from pathlib import Path

from service import engine

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / name).read_text(encoding="utf-8"))


class FixtureRegressionTest(unittest.TestCase):
    def test_all_fixture_decisions_match_expected(self):
        policies = _load("policies.json")["policies"]
        claims = _load("claims.json")["claims"]
        stations = _load("weather.json")["stations"]
        expected = {item["claimId"]: item for item in _load("expected-decisions.json")["expected"]}

        existing_claims: list[dict] = []
        existing_decisions: list[dict] = []
        for claim in claims:
            agent_result = {"facts": engine.extract_facts(claim["body"], policies)}
            result = engine.policy_checks(claim, agent_result, policies, existing_claims, existing_decisions)
            if result["outcome"] == "pass":
                station = next(
                    (s for s in stations if s["stationId"] == result["stationId"]), None
                )
                weather = engine.weather_checks(result, station)
                result = engine.compare_trigger(weather) if weather["outcome"] == "pass" else weather

            want = expected[claim["claimId"]]
            self.assertEqual(result["outcome"], want["outcome"], claim["claimId"])
            self.assertEqual(result["primaryReasonCode"], want["primaryReason"], claim["claimId"])

            decision, _ = engine.finalize_decision(claim, result, agent_result)
            existing_claims.append(
                {
                    **claim,
                    "decisionId": decision["decisionId"],
                    "duplicateOf": (decision["facts"] or {}).get("duplicateOf"),
                }
            )
            existing_decisions.append(decision)


if __name__ == "__main__":
    unittest.main()
