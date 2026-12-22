import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch, call


SCRIPT = Path("scripts/publish_her_plate.py")

spec = importlib.util.spec_from_file_location(
    "her_publisher", SCRIPT
)
publisher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publisher)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def post_response(z_status, ig_status):
    return {
        "post": {
            "_id": "mock-post-123",
            "status": z_status,
            "platforms": [{
                "platform": "instagram",
                "accountId": "mock-account-id",
                "status": ig_status,
                "platformPostId": "mock-instagram-456",
                "platformPostUrl": "https://example.com/mock"
            }]
        }
    }


class PublicationPollingTests(unittest.TestCase):

    @patch.object(publisher.time, "sleep")
    @patch.object(publisher.time, "monotonic", return_value=0)
    @patch.object(publisher.httpx, "get")
    def test_processing_then_published(
        self, mock_get, mock_clock, mock_sleep
    ):
        mock_get.side_effect = [
            FakeResponse(post_response("publishing", "processing")),
            FakeResponse(post_response("published", "published"))
        ]

        post, instagram, outcome = (
            publisher.wait_for_zernio_publication(
                "mock-key",
                "mock-post-123",
                timeout_seconds=300,
                interval_seconds=10,
                account_id="mock-account-id"
            )
        )

        self.assertEqual(outcome, "published")
        self.assertEqual(post["_id"], "mock-post-123")
        self.assertEqual(instagram["status"], "published")
        self.assertEqual(mock_get.call_count, 2)
        mock_sleep.assert_called_once_with(10)

        for request in mock_get.call_args_list:
            self.assertEqual(
                request.args[0],
                f"{publisher.ZERNIO_BASE}/posts/mock-post-123"
            )

        print("PASS: processing -> published")

    @patch.object(publisher.httpx, "get")
    def test_failed_post_requires_manual_review(self, mock_get):
        mock_get.return_value = FakeResponse(
            post_response("failed", "failed")
        )

        post, instagram, outcome = (
            publisher.wait_for_zernio_publication(
                "mock-key",
                "mock-post-123",
                account_id="mock-account-id"
            )
        )

        self.assertEqual(outcome, "manual_review")
        print("PASS: failed post -> manual review")

    @patch.object(publisher.time, "monotonic", side_effect=[0, 301])
    @patch.object(publisher.httpx, "get")
    def test_timeout_does_not_retry_post(
        self, mock_get, mock_clock
    ):
        mock_get.return_value = FakeResponse(
            post_response("publishing", "processing")
        )

        post, instagram, outcome = (
            publisher.wait_for_zernio_publication(
                "mock-key",
                "mock-post-123",
                timeout_seconds=300,
                interval_seconds=10,
                account_id="mock-account-id"
            )
        )

        self.assertEqual(outcome, "timeout")
        self.assertEqual(mock_get.call_count, 1)
        print("PASS: timeout -> no retry, manual reconciliation")

    def test_published_requires_both_statuses(self):
        mock_get = patch.object(
            publisher.httpx,
            "get",
            return_value=FakeResponse(
                post_response("published", "processing")
            )
        )

        with mock_get as request:
            with patch.object(
                publisher.time, "monotonic", side_effect=[0, 301]
            ):
                post, instagram, outcome = (
                    publisher.wait_for_zernio_publication(
                        "mock-key",
                        "mock-post-123",
                        timeout_seconds=300,
                        account_id="mock-account-id"
                    )
                )

        self.assertEqual(outcome, "timeout")
        print("PASS: Zernio published alone is not sufficient")


if __name__ == "__main__":
    unittest.main(verbosity=2)
