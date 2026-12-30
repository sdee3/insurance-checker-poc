"""Run the agent task on the host against OpenRouter.

AWS Emulator runs Lambda code in a sandbox with no outbound network, so an
emulator Lambda cannot call OpenRouter. Run this script on the host with the
emulator shell variables set. It reads the key from the emulator secret.

Usage: python3 agent/run_local.py [claimId]
"""

import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import handler  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _secret_from_emulator(secret_arn):
    value = subprocess.check_output(
        [
            "aws", "secretsmanager", "get-secret-value",
            "--secret-id", secret_arn,
            "--query", "SecretString",
            "--output", "text",
        ]
    )
    return value.decode("utf-8").strip()


def main():
    claim_id = sys.argv[1] if len(sys.argv) > 1 else "CLM-2026-001"
    claims = json.loads((ROOT / "fixtures/claims.json").read_text())["claims"]
    claim = next(item for item in claims if item["claimId"] == claim_id)

    secret_arn = os.environ.get("LLM_API_KEY_SECRET_ARN", "")
    if not secret_arn:
        raise SystemExit("Set LLM_API_KEY_SECRET_ARN to the emulator secret ARN.")
    handler._impl._secret_value = _secret_from_emulator

    os.environ.setdefault("LLM_PROVIDER", "openrouter")
    os.environ.setdefault("LLM_BASE_URL", "https://openrouter.ai/api/v1")
    os.environ.setdefault("LLM_MODEL_ID", "moonshotai/kimi-k3.2-flash")
    result = handler.handler(claim, None)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
