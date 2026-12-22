"""Provider-neutral contracts for HER asset storage and publishing."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Protocol, Sequence


@dataclass(frozen=True)
class StoredAsset:
    key: str
    url: str
    content_type: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class PublishTarget:
    platform: str
    account_id: str

    def __post_init__(self) -> None:
        if not self.platform.strip() or not self.account_id.strip():
            raise ValueError("PublishTarget requires platform and account_id")


@dataclass(frozen=True)
class PublishRequest:
    content_id: str
    revision: int
    caption: str
    media_urls: Sequence[str]
    targets: Sequence[PublishTarget]
    idempotency_key: str
    publish_now: bool = True
    metadata: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.content_id or self.revision < 1:
            raise ValueError("A content ID and positive revision are required")
        if not self.caption.strip():
            raise ValueError("Caption must not be empty")
        if not self.media_urls or any(not url.startswith(("https://", "http://")) for url in self.media_urls):
            raise ValueError("At least one absolute HTTP(S) media URL is required")
        if not self.targets:
            raise ValueError("At least one publishing target is required")
        if not self.idempotency_key.strip():
            raise ValueError("An idempotency key is required")


class AssetStore(Protocol):
    def put_file(self, source: Path, key: str, content_type: str) -> StoredAsset:
        """Store one immutable asset and return its public reference."""


class PublishingGateway(Protocol):
    def create_post(self, request: PublishRequest) -> Mapping[str, object]:
        """Create a provider post using the supplied idempotency key."""

    def get_post(self, post_id: str) -> Mapping[str, object]:
        """Read provider state without creating or modifying a post."""
