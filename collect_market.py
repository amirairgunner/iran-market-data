import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

API_URL = "https://Api.BrsApi.ir/Tsetmc/AllSymbols.php"
API_KEY = os.environ.get("BRSAPI_KEY", "").strip()
OUTPUT = "latest_market.json"
PREVIOUS_URL = "https://raw.githubusercontent.com/amirairgunner/iran-market-data/market-data/latest_market.json"


def extract_rows(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict):
        for key in ("data", "result", "symbols", "items", "AllSymbols"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
    raise ValueError("Unexpected API response structure; no symbol list found.")


def symbol_key(row):
    if not isinstance(row, dict):
        return ""
    return str(row.get("l18") or row.get("symbol") or row.get("نماد") or "").strip()


def load_previous_snapshot(session):
    try:
        response = session.get(PREVIOUS_URL, timeout=(8, 20),
                               headers={"Cache-Control": "no-cache"})
        if response.status_code == 200:
            previous = response.json()
            if isinstance(previous, dict) and isinstance(previous.get("data"), list):
                return previous
        print("No prior snapshot found; starting the symbol cache from this run.")
    except Exception as exc:
        # First run or transient raw-GitHub issue: do not fail today's live collection.
        print(f"Prior snapshot unavailable ({type(exc).__name__}); continuing with live data only.")
    return {"data": [], "updated_at_utc": None}


def main():
    if not API_KEY:
        raise RuntimeError("BRSAPI_KEY secret is missing.")

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; IranMarketDataCollector/1.0)",
        "Accept": "application/json, text/plain, */*",
    })

    started = time.monotonic()
    response = session.get(
        API_URL,
        params={"key": API_KEY, "type": 1},
        timeout=(10, 45),
    )
    elapsed = round(time.monotonic() - started, 2)
    response.raise_for_status()
    rows = extract_rows(response.json())

    if len(rows) < 100:
        raise ValueError(f"Unexpectedly low symbol count: {len(rows)}. Refusing to publish.")

    # Keep a rolling cache: instruments missing from today's market-watch response
    # retain their last known quote instead of disappearing from the watchlist.
    previous = load_previous_snapshot(session)
    now_utc = datetime.now(timezone.utc).isoformat()
    merged = {}
    previous_rows = previous.get("data", [])

    for row in previous_rows:
        key = symbol_key(row)
        if key:
            cached = dict(row)
            cached.setdefault("last_available_snapshot_utc",
                              previous.get("updated_at_utc") or "")
            cached["data_status"] = "بدون داده در فهرست امروز؛ آخرین اطلاعات ذخیره‌شده"
            merged[key] = cached

    live_keys = set()
    for row in rows:
        key = symbol_key(row)
        if not key:
            continue
        live_keys.add(key)
        current = dict(row)
        current["data_status"] = "دریافت‌شده از فهرست جاری بازار"
        current["last_available_snapshot_utc"] = now_utc
        merged[key] = current

    # Preserve source order first, then append cached inactive instruments.
    ordered = []
    emitted = set()
    for row in rows:
        key = symbol_key(row)
        if key and key in merged and key not in emitted:
            ordered.append(merged[key])
            emitted.add(key)
    for row in previous_rows:
        key = symbol_key(row)
        if key and key in merged and key not in emitted:
            ordered.append(merged[key])
            emitted.add(key)

    if len(ordered) < len(rows):
        raise ValueError("Merged output unexpectedly lost live symbols.")

    output = {
        "updated_at_utc": now_utc,
        "source": "BrsApi Tsetmc/AllSymbols.php + cached last available quotes",
        "count": len(ordered),
        "live_count": len(live_keys),
        "cached_inactive_count": sum(1 for row in ordered
                                     if row.get("data_status", "").startswith("بدون داده")),
        "fetch_seconds": elapsed,
        "data": ordered,
    }

    with open(OUTPUT, "w", encoding="utf-8") as file:
        json.dump(output, file, ensure_ascii=False, separators=(",", ":"))

    print(json.dumps({
        "success": True,
        "updated_at_utc": now_utc,
        "live_count": output["live_count"],
        "cached_inactive_count": output["cached_inactive_count"],
        "total_count": output["count"],
        "fetch_seconds": elapsed,
        "file": OUTPUT,
        "file_bytes": os.path.getsize(OUTPUT),
        "sample_symbols": [symbol_key(row) for row in ordered[:8]],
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
        print(json.dumps({
            "success": False,
            "error": f"{type(exc).__name__}: {exc}",
        }, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
