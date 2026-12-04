from background_listing import InfraiClient, ListingAsset, review_listing


class RecordingClient(InfraiClient):
    def __init__(self) -> None:
        super().__init__("test-key")
        self.calls = []

    def remove_background(self, asset):
        self.calls.append(("remove", asset.listing_id))
        return {"ok": True, "data": {"image": "cutout"}}

    def presign_cutout(self, bucket, key):
        self.calls.append(("presign", bucket, key))
        return {"ok": True, "data": {"url": "https://upload.example"}}


def test_listing_becomes_ready_after_cutout_and_storage_reservation():
    client = RecordingClient()
    result = review_listing(client, ListingAsset("shield-7", "asset-ref"), "game-listings")

    assert result.state == "ready_for_moderation"
    assert result.cutout == {"image": "cutout"}
    assert client.calls == [("remove", "shield-7"), ("presign", "game-listings", "listings/shield-7.png")]
