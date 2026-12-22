import contextlib
import io
import sys
import unittest
from unittest.mock import patch, MagicMock

import test_publication_polling as polling

publisher = polling.publisher


def fake_response(payload, status_code=200):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    return response


def zernio_post_response():
    return {
        "post": {
            "_id": "mock-zernio-001",
            "status": "publishing",
            "platforms": [{
                "platform": "instagram",
                "accountId": "mock-account-id",
                "status": "processing"
            }]
        }
    }


def instagram_published_response():
    return {
        "post": {
            "_id": "mock-zernio-001",
            "status": "published",
            "publishedAt": "2026-12-20T12:00:00Z",
            "platforms": [{
                "platform": "instagram",
                "accountId": "mock-account-id",
                "status": "published",
                "platformPostId": "mock-instagram-001",
                "platformPostUrl": "https://example.com/mock-post"
            }]
        }
    }


def instagram_processing_response():
    return {
        "post": {
            "_id": "mock-zernio-001",
            "status": "publishing",
            "platforms": [{
                "platform": "instagram",
                "accountId": "mock-account-id",
                "status": "processing"
            }]
        }
    }


class PublisherLifecycleTests(unittest.TestCase):

    def setUp(self):
        self.urls = [
            f"https://example.com/slide-{i}.jpg"
            for i in range(1, 5)
        ]

        self.plate = {
            "id": "HER-TEST",
            "title": "Test Plate",
            "caption": "Test caption",
            "status": "ready",
            "publish_state": "idle",
            "zernio_post_id": None,
            **{
                f"slide_{i}_url": url
                for i, url in enumerate(self.urls, 1)
            }
        }

        self.environment = {
            "SUPABASE_URL": "https://mock.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "mock-supabase-key",
            "ZERNIO_API_KEY": "mock-zernio-key",
            "ZERNIO_ACCOUNT_ID": "mock-account-id"
        }

    def run_main_with_mocks(self, get_responses):
        lock_response = fake_response([{"id": "HER-TEST"}])
        gateway = MagicMock()
        gateway.create_post.return_value = zernio_post_response()
        gateway.get_post.side_effect = [response.json.return_value for response in get_responses]

        with (
            patch.object(publisher, "env",
                         side_effect=lambda name: self.environment[name]),
            patch.object(publisher, "get_plate",
                         return_value=self.plate),
            patch.object(publisher, "verify_account"),
            patch.object(publisher, "verify_images"),
            patch.object(publisher, "supabase_request",
                         return_value=lock_response) as lock,
            patch.object(publisher, "update_attempt") as update,
            patch.object(publisher, "ZernioGateway",
                         return_value=gateway),
            patch.object(publisher.httpx, "get") as get,
            patch.object(publisher.time, "sleep"),
            patch.object(
                publisher.time, "monotonic",
                side_effect=(
                    [0, 301] if len(get_responses) == 1 else None
                ),
                return_value=0
            ),
            patch.object(sys, "argv",
                         ["publish_her_plate.py", "HER-TEST", "--publish"]),
            contextlib.redirect_stdout(io.StringIO())
        ):
            publisher.main()

        return lock, update, gateway.create_post, gateway.get_post

    def test_complete_processing_to_published_lifecycle(self):
        lock, update, post, get = self.run_main_with_mocks([
            fake_response(instagram_processing_response()),
            fake_response(instagram_published_response())
        ])

        # Exactly one atomic lock request.
        self.assertEqual(lock.call_count, 1)

        # Exactly one external publishing request.
        self.assertEqual(post.call_count, 1)

        # The original four-image order is preserved.
        submitted = post.call_args.args[0]
        self.assertEqual(list(submitted.media_urls), self.urls)
        self.assertEqual(submitted.targets[0].platform, "instagram")
        self.assertEqual(submitted.targets[0].account_id, "mock-account-id")
        self.assertTrue(submitted.idempotency_key)

        # The same post is checked twice; no new post is created.
        self.assertEqual(get.call_count, 2)

        # First update saves the Zernio post ID.
        first_update = update.call_args_list[0].args[4]
        self.assertEqual(
            first_update["zernio_post_id"],
            "mock-zernio-001"
        )

        # Final update confirms publication.
        final_update = update.call_args_list[-1].args[4]
        self.assertEqual(final_update["status"], "published")
        self.assertEqual(final_update["publish_state"], "published")
        self.assertEqual(
            final_update["ig_post_id"],
            "mock-instagram-001"
        )

        print("PASS: one submit, two status checks, published state")
        print("PASS: post ID saved before polling")
        print("PASS: four slide URLs remain in original order")

    def test_timeout_retains_uncertain_state(self):
        lock, update, post, get = self.run_main_with_mocks([
            fake_response(instagram_processing_response())
        ])

        self.assertEqual(lock.call_count, 1)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(get.call_count, 1)

        final_update = update.call_args_list[-1].args[4]
        self.assertEqual(final_update["publish_state"], "uncertain")
        self.assertEqual(
            final_update["zernio_post_id"],
            "mock-zernio-001"
        )
        self.assertNotEqual(final_update.get("status"), "published")

        print("PASS: timeout retains uncertain state and post ID")
        print("PASS: timeout does not submit another publishing request")


if __name__ == "__main__":
    unittest.main(verbosity=2)
