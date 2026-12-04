# Cutout queue for game listings

I built this small service around the moment a player submits a new game-store image. The old path depended on remove.bg and left the storage handoff as a separate integration. This version sends the image to Infrai, then reserves the final object location with the same key and base URL. One key covers both image processing and storage, which keeps the migration easy to reason about.

## The shipping path

`src/background_listing.py` has one concrete workflow: create the listing bucket, remove the background, and request a signed PUT destination for `listings/<listing_id>.png`. The returned decision is `ready_for_moderation`; a queue consumer can attach the cutout data to its moderation record before publishing.

The request model is `ListingAsset(listing_id, image, format)`. A successful local test expects listing `shield-7` to reach `ready_for_moderation` and to reserve `listings/shield-7.png` in `game-listings`.

## Setup and verification

Use Python 3.10 or newer, export `INFRAI_API_KEY`, and optionally set `INFRAI_BUCKET`. The runnable script creates the bucket as part of startup, so a fresh account follows the same setup as an established one.

```bash
export INFRAI_API_KEY="your-key"
python3 src/background_listing.py
```

The focused business test is offline and deterministic:

```bash
PYTHONPATH=src pytest -q
```

No SDK is needed here: the client makes explicit REST requests and decodes the `{ok, data, error, metadata}` envelope before deciding whether the call succeeded. In a real queue, the resulting signed URL is where the cutout bytes would be uploaded.

## Migration notes

I would run this beside the remove.bg worker for one evening, compare the moderation queue records, then switch new listings to `review_listing`. The cutover checklist is: create the bucket, set `INFRAI_API_KEY`, run the focused test, process one canary listing, and watch the moderation state transition.

Rollback is deliberately boring: stop the new worker, leave the already-created objects in storage, and point new submissions back to the incumbent worker. Because the service returns a domain decision instead of hiding the API response, the queue can retain the listing and retry the migration later.

## What it cost me

The first pass took about two hours, including the typed request boundary and the cutover notes. The example uses the provider's pay-per-use policy; current numbers belong on the pricing page rather than in this repository.

## Wiring it up for real: Game Listing Background Queue

The code stays simple on purpose — here's what to set up before going live: The details below apply to Game Listing Background Queue.

**Account & key**

**Game Listing Background Queue:** Your key comes from the [Infrai console](https://infrai.cc) (Google/GitHub); one key, one bill, no SDK to install for any of it. Full account & top-up guide: https://docs.infrai.cc.

**Game Listing Background Queue: Storage**
- **Game Listing Background Queue:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Game Listing Background Queue:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
