import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

API_URL = "https://Api.BrsApi.ir/Tsetmc/AllSymbols.php"
API_KEY = os.environ.get("BRSAPI_KEY", "").strip()
OUTPUT = "latest_market.json"

def extract_rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "result", "symbols", "items", "AllSymbols"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise ValueError("Unexpected API response structure; no symbol list found.")

def main():
    if not API_KEY:
        raise RuntimeError("BRSAPI_KEY secret is missing.")

    started = time.monotonic()
    response = requests.get(
        API_URL,
        params={"key": API_KEY, "type": 1},
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; IranMarketDataCollector/1.0)",
            "Accept": "application/json, text/plain, */*",
        },
        timeout=(10, 45),
    )
    elapsed = round(time.monotonic() - started, 2)
    response.raise_for_status()
    payload = response.json()
    rows = extract_rows(payload)

    if len(rows) < 100:
        raise ValueError(f"Unexpectedly low symbol count: {len(rows)}. Refusing to publish.")

    # Keep every field returned by BrsApi; do not discard order-book or investor-flow data.
    output = {
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "BrsApi Tsetmc/AllSymbols.php",
        "count": len(rows),
        "fetch_seconds": elapsed,
        "data": rows,
    }

    with open(OUTPUT, "w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, separators=(",", ":"))

    print(json.dumps({
        "success": True,
        "updated_at_utc": output["updated_at_utc"],
        "count": len(rows),
        "fetch_seconds": elapsed,
        "file": OUTPUT,
        "file_bytes": os.path.getsize(OUTPUT),
        "sample_symbols": [
            row.get("l18") for row in rows[:8] if isinstance(row, dict)
        ],
        "has_five_level_book": bool(
            rows and isinstance(rows[0], dict)
            and all(f"{side}{level}" in rows[0]
                    for level in range(1, 6)
                    for side in ("pd", "qd", "zd", "po", "qo", "zo"))
        ),
    }, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Never print the request URL or API key.
        print(json.dumps({
            "success": False,
            "error": f"{type(exc).__name__}: {exc}",
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
