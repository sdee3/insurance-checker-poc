import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

import handler

CLAIM = {
    "claimId": "CLM-TEST",
    "body": "A storm hit our Lake Como wedding on 14 June 2026. We claim €18,000.",
}

EXTRACTION = {
    "claimId": "CLM-TEST",
    "facts": {
        "policyNumber": {"value": None, "confidence": 0.0, "evidenceQuote": ""},
        "venue": {"value": "Lake Como", "confidence": 0.9, "evidenceQuote": "Lake Como"},
        "eventDate": {"value": "2026-06-14", "confidence": 0.8, "evidenceQuote": "14 June 2026"},
        "peril": {"value": "rain", "confidence": 0.7, "evidenceQuote": "storm"},
        "claimedAmount": {"value": 18000, "confidence": 0.99, "evidenceQuote": "€18,000"},
    },
    "coverageMapping": {"peril": "rain", "trigger": {}},
    "promptVersion": "extract-v1",
    "modelId": "test/model",
}


class _Server(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers["Content-Length"])
        self.server.last_request = {
            "path": self.path,
            "authorization": self.headers["Authorization"],
            "body": json.loads(self.rfile.read(length)),
        }
        body = {"choices": [{"message": {"content": json.dumps(EXTRACTION)}}]}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class HandlerTest(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), _Server)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/api/v1"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_openrouter_request_and_validation(self):
        result = handler.call_openrouter(
            self.base_url, "test/model", "test-key", CLAIM, "extract-v1"
        )
        handler.validate_result(result, CLAIM, "extract-v1")
        request = self.server.last_request
        self.assertEqual(request["path"], "/api/v1/chat/completions")
        self.assertEqual(request["authorization"], "Bearer test-key")
        self.assertEqual(request["body"]["model"], "test/model")

    def test_rejects_quote_not_in_claim(self):
        bad = json.loads(json.dumps(EXTRACTION))
        bad["facts"]["venue"]["evidenceQuote"] = "not in claim"
        with self.assertRaises(ValueError):
            handler.validate_result(bad, CLAIM, "extract-v1")


if __name__ == "__main__":
    unittest.main()
