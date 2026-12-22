"""Zernio adapter implementing HER's provider-neutral publishing contract."""
from __future__ import annotations

from typing import Mapping
import httpx

from .contracts import PublishRequest


class ZernioGateway:
    def __init__(self, api_key: str, base_url: str = "https://zernio.com/api/v1",
                 client: httpx.Client | None = None, timeout: float = 60.0):
        if not api_key:
            raise ValueError("Zernio API key is required")
        self.base_url = base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=timeout)
        self._owns_client = client is None
        self.headers = {"Authorization": f"Bearer {api_key}"}

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def create_post(self, request: PublishRequest) -> Mapping[str, object]:
        payload = {
            "content": request.caption,
            "mediaItems": [{"type": "image", "url": url} for url in request.media_urls],
            "platforms": [
                {"platform": target.platform, "accountId": target.account_id}
                for target in request.targets
            ],
            "publishNow": request.publish_now,
        }
        if request.metadata:
            payload["metadata"] = dict(request.metadata)
        response = self.client.post(
            f"{self.base_url}/posts",
            headers={**self.headers, "Idempotency-Key": request.idempotency_key},
            json=payload,
        )
        response.raise_for_status()
        return response.json()

    def get_post(self, post_id: str) -> Mapping[str, object]:
        if not post_id or "/" in post_id:
            raise ValueError("Invalid provider post ID")
        response = self.client.get(
            f"{self.base_url}/posts/{post_id}",
            headers=self.headers,
        )
        response.raise_for_status()
        return response.json()
