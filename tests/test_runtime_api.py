import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app import app


VALID = {
    "schema_version": "1.0",
    "content_id": "HER-TEST",
    "revision": 1,
    "pillar": "heritage",
    "editorial": {
        "title": "Test",
        "central_thesis": "A test thesis",
        "summary": "A test summary",
    },
    "sources": [{"source_id": "S1", "title": "Source", "url": "https://example.com"}],
    "claims": [{"claim_id": "C1", "text": "A sourced claim", "source_ids": ["S1"], "status": "supported"}],
    "slides": [{"slide_number": 1, "headline": "Headline", "body": "Body", "claim_ids": ["C1"]}],
}


class RuntimeApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.env = patch.dict(os.environ, {"HER_RUNTIME_API_TOKEN": "test-token"})
        self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_validation_requires_bearer_token(self):
        response = self.client.post("/v1/validate-content", json={"content": VALID})
        self.assertEqual(response.status_code, 401)

    def test_valid_content_is_accepted_without_side_effects(self):
        response = self.client.post(
            "/v1/validate-content",
            headers={"Authorization": "Bearer test-token"},
            json={"content": VALID},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "valid")
        self.assertEqual(response.json()["slide_count"], 1)

    def test_invalid_content_returns_findings(self):
        invalid = {**VALID, "pillar": "unapproved-pillar"}
        response = self.client.post(
            "/v1/validate-content",
            headers={"Authorization": "Bearer test-token"},
            json={"content": invalid},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "invalid")
        self.assertTrue(response.json()["errors"])

    def test_missing_runtime_token_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            response = self.client.post(
                "/v1/validate-content",
                headers={"Authorization": "Bearer test-token"},
                json={"content": VALID},
            )
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
