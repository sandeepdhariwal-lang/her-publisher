import tempfile
import unittest
from pathlib import Path

import httpx

from her_platform.contracts import PublishRequest, PublishTarget
from her_platform.publishing import ZernioGateway
from her_platform.storage import LocalFilesystemAssetStore


class PlatformAdapterTests(unittest.TestCase):
    def test_local_asset_store_returns_checksum_and_is_immutable(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            source = base / "slide.png"
            source.write_bytes(b"image-bytes")
            store = LocalFilesystemAssetStore(base / "objects", "https://cdn.example")
            asset = store.put_file(source, "HER-08/r1/slide-1.png", "image/png")
            self.assertEqual(asset.size_bytes, 11)
            self.assertEqual(len(asset.sha256), 64)
            self.assertEqual(asset.url, "https://cdn.example/HER-08/r1/slide-1.png")
            source.write_bytes(b"changed")
            with self.assertRaises(FileExistsError):
                store.put_file(source, "HER-08/r1/slide-1.png", "image/png")

    def test_storage_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "slide.png"
            source.write_bytes(b"x")
            store = LocalFilesystemAssetStore(Path(temp) / "objects")
            with self.assertRaises(ValueError):
                store.put_file(source, "../outside.png", "image/png")

    def test_zernio_adapter_maps_multiple_targets_and_idempotency(self):
        calls = []
        def handler(request):
            calls.append(request)
            return httpx.Response(201, json={"post": {"_id": "post-123"}})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        gateway = ZernioGateway("test-key", client=client)
        request = PublishRequest(
            content_id="HER-08", revision=2, caption="Test caption",
            media_urls=["https://cdn.example/1.jpg", "https://cdn.example/2.jpg"],
            targets=[
                PublishTarget("instagram", "ig-account"),
                PublishTarget("linkedin", "li-account"),
            ],
            idempotency_key="HER-08-r2-instagram-linkedin",
        )
        result = gateway.create_post(request)
        self.assertEqual(result["post"]["_id"], "post-123")
        self.assertEqual(calls[0].headers["Idempotency-Key"], "HER-08-r2-instagram-linkedin")
        import json
        payload = json.loads(calls[0].content)
        self.assertEqual(len(payload["platforms"]), 2)
        self.assertEqual([x["platform"] for x in payload["platforms"]], ["instagram", "linkedin"])
        client.close()

    def test_zernio_get_post_is_read_only_get(self):
        seen = []
        def handler(request):
            seen.append((request.method, request.url.path))
            return httpx.Response(200, json={"post": {"_id": "p1"}})
        client = httpx.Client(transport=httpx.MockTransport(handler))
        gateway = ZernioGateway("test-key", client=client)
        gateway.get_post("p1")
        self.assertEqual(seen, [("GET", "/api/v1/posts/p1")])
        client.close()

    def test_publish_request_requires_idempotency_and_targets(self):
        with self.assertRaises(ValueError):
            PublishRequest(
                content_id="HER-08", revision=1, caption="x",
                media_urls=["https://cdn.example/1.jpg"], targets=[],
                idempotency_key="key",
            )


    def test_r2_adapter_uses_injected_client_and_checksum_metadata(self):
        class FakeS3:
            def __init__(self):
                self.calls = []
                self.objects = {}
            def head_object(self, Bucket, Key):
                if Key not in self.objects:
                    from botocore.exceptions import ClientError
                    raise ClientError({"Error":{"Code":"404"},"ResponseMetadata":{"HTTPStatusCode":404}}, "HeadObject")
                return {"Metadata":self.objects[Key]}
            def upload_file(self, filename, bucket, key, ExtraArgs):
                self.calls.append((filename, bucket, key, ExtraArgs))
                self.objects[key] = ExtraArgs["Metadata"]

        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "asset.jpg"
            source.write_bytes(b"r2-asset")
            client = FakeS3()
            from her_platform.storage import R2AssetStore
            store = R2AssetStore(client, "her-plates", "https://cdn.example")
            asset = store.put_file(source, "HER-08/r1/slide-1.jpg", "image/jpeg")
            self.assertEqual(asset.url, "https://cdn.example/HER-08/r1/slide-1.jpg")
            self.assertEqual(client.calls[0][1:3], ("her-plates", "HER-08/r1/slide-1.jpg"))
            self.assertEqual(client.calls[0][3]["ContentType"], "image/jpeg")
            self.assertEqual(
                client.calls[0][3]["CacheControl"],
                "public, max-age=31536000, immutable",
            )
            self.assertEqual(client.calls[0][3]["Metadata"]["sha256"], asset.sha256)
            store.put_file(source, "HER-08/r1/slide-1.jpg", "image/jpeg")
            self.assertEqual(len(client.calls), 1)
            source.write_bytes(b"different")
            with self.assertRaises(FileExistsError): store.put_file(source, "HER-08/r1/slide-1.jpg", "image/jpeg")

    def test_revisioned_manifest_keys(self):
        from her_platform.asset_manifest import revision_prefix, slide_key, build_manifest
        self.assertEqual("plates/HER-08/revisions/0002", revision_prefix("HER-08", 2))
        self.assertEqual("plates/HER-08/revisions/0002/slides/slide-001.jpg", slide_key("HER-08", 2, 1))
        m=build_manifest("HER-08", 2, [{"slide_number":1,"object_key":"k","url":"https://cdn/1","sha256":"abc","size_bytes":12}])
        self.assertEqual(2,m["revision"])


if __name__ == "__main__":
    unittest.main()
