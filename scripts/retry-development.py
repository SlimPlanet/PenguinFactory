"""Retry the latest approved attempt through the same endpoint as the board."""
import argparse
import os

import httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("issue", type=int)
parser.add_argument("--gateway", default=os.environ.get("PENGUIN_GATEWAY", "http://127.0.0.1:8420"))
args = parser.parse_args()
with httpx.Client(base_url=args.gateway.rstrip("/") + "/function/api/api/", timeout=60) as client:
    cards = client.get("board").raise_for_status().json()
    card = next((entry for entry in cards if entry["content"]["number"] == args.issue), None)
    if not card:
        raise SystemExit("Issue not found on the configured board")
    run = card["runs"][0]["id"] if card["runs"] else None
    response = client.post(f"board/{card['id']}/retry", json={"run_id": run})
    if response.is_error:
        raise SystemExit(response.text)
    print(f"Issue #{args.issue} returned to Ready with its reviewed specification")
