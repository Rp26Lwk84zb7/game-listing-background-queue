"""Background removal workflow for player-created game listing art."""

from dataclasses import dataclass
import json
import os
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


BACKGROUND_REMOVE_CAPABILITY = "image.background_remove"


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class ListingAsset:
    listing_id: str
    image: Any
    format: str = "png"


@dataclass(frozen=True)
class ModerationDecision:
    listing_id: str
    state: str
    cutout: Any


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        for attempt in range(3):
            request = Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                with urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read().decode("utf-8")
            except HTTPError as error:
                status = error.code
                raw = error.read().decode("utf-8")
            except URLError as error:
                raise InfraiError("transport_error", str(error.reason), 0) from error

            try:
                envelope = json.loads(raw)
            except json.JSONDecodeError as error:
                raise InfraiError("invalid_response", raw, status) from error
            if status == 429 and attempt < 2:
                retry_after = envelope.get("metadata", {}).get("retry_after", 2)
                time.sleep(float(retry_after) if str(retry_after).isdigit() else 2 ** attempt)
                continue
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "request_rejected"}
                raise InfraiError(error.get("code", "request_rejected"), error, status)
            return envelope
        raise InfraiError("retry_exhausted", "request did not complete", 429)

    def ensure_bucket(self, bucket: str) -> dict[str, Any]:
        return self._request("POST", "/v1/storage/bucket/create", {"name": bucket})

    def remove_background(self, asset: ListingAsset) -> dict[str, Any]:
        return self._request("POST", "/v1/image/background_remove", {"image": asset.image, "format": asset.format})

    def presign_cutout(self, bucket: str, key: str) -> dict[str, Any]:
        return self._request("POST", f"/v1/storage/object/presign/{bucket}/{key}", {
            "op": "put", "content_type": "image/png", "expires_seconds": 900,
            "idempotency_key": f"listing-cutout-{key}",
        })


def review_listing(client: InfraiClient, asset: ListingAsset, bucket: str) -> ModerationDecision:
    """Cut out an approved listing image and return the publishable state."""
    cutout = client.remove_background(asset)
    client.presign_cutout(bucket, f"listings/{asset.listing_id}.png")
    return ModerationDecision(asset.listing_id, "ready_for_moderation", cutout.get("data"))


def main() -> None:
    api_key = os.environ["INFRAI_API_KEY"]
    bucket = os.environ.get("INFRAI_BUCKET", "game-listings")
    asset = ListingAsset(
        "sword-042",
        {"base64": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="},
    )
    client = InfraiClient(api_key)
    client.ensure_bucket(bucket)
    decision = review_listing(client, asset, bucket)
    print(json.dumps({"listing_id": decision.listing_id, "state": decision.state}, indent=2))


if __name__ == "__main__":
    main()
