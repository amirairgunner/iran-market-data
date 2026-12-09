import json
import sys
import time
from datetime import datetime, timezone
from urllib.parse import quote

import requests

BASE = "https://cdn.tsetmc.com"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; IranMarketDataTest/1.0)",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.tsetmc.com",
    "Referer": "https://www.tsetmc.com/",
}

def fetch(label, url, timeout=18):
    started = time.monotonic()
    try:
        response = requests.get(url, headers=HEADERS, timeout=timeout)
        elapsed = round(time.monotonic() - started, 2)
        result = {
            "label": label,
            "url": url,
            "http_status": response.status_code,
            "elapsed_seconds": elapsed,
            "content_type": response.headers.get("content-type", ""),
            "response_bytes": len(response.content),
        }
        response.raise_for_status()
        try:
            payload = response.json()
            result["json_valid"] = True
            result["top_level_type"] = type(payload).__name__
            if isinstance(payload, dict):
                result["top_level_keys"] = list(payload.keys())[:30]
                result["sample"] = payload
            elif isinstance(payload, list):
                result["item_count"] = len(payload)
                result["sample"] = payload[:1]
            else:
                result["sample"] = str(payload)[:500]
            result["success"] = True
        except ValueError:
            result["json_valid"] = False
            result["body_preview"] = response.text[:500]
            result["success"] = False
        return result
    except Exception as exc:
        return {
            "label": label,
            "url": url,
            "success": False,
            "elapsed_seconds": round(time.monotonic() - started, 2),
            "error": f"{type(exc).__name__}: {exc}",
        }

def main():
    encoded_symbol = quote("فولاد", safe="")
    tests = [
        ("instrument_search", f"{BASE}/api/Instrument/GetInstrumentSearch/{encoded_symbol}"),
        ("market_watch", f"{BASE}/api/MarketData/GetMarketWatch"),
    ]

    results = []
    for label, url in tests:
        # Two short attempts: we are measuring reachability, not masking outages.
        attempt_results = []
        for attempt in range(1, 3):
            item = fetch(label, url)
            item["attempt"] = attempt
            attempt_results.append(item)
            if item.get("success"):
                break
            if attempt == 1:
                time.sleep(2)
        results.extend(attempt_results)

    # If instrument search succeeded, try the closing-price endpoint for فولاد.
    search_result = next((x for x in results if x["label"] == "instrument_search" and x.get("success")), None)
    if search_result:
        payload = search_result.get("sample")
        # Find a plausible instrument code without assuming one fixed response schema.
        def find_code(obj):
            if isinstance(obj, dict):
                for key, value in obj.items():
                    if key.lower() in {"inscode", "instrumentcode", "instrument_code"} and value:
                        return str(value)
                for value in obj.values():
                    found = find_code(value)
                    if found:
                        return found
            elif isinstance(obj, list):
                for value in obj:
                    found = find_code(value)
                    if found:
                        return found
            return None

        ins_code = find_code(payload)
        if ins_code:
            results.append(fetch("closing_price_foolad", f"{BASE}/api/ClosingPrice/GetClosingPriceInfo/{quote(ins_code, safe='')}"))
        else:
            results.append({
                "label": "closing_price_foolad",
                "success": False,
                "skipped": True,
                "reason": "Instrument code field was not recognized in the search response.",
            })
    else:
        results.append({
            "label": "closing_price_foolad",
            "success": False,
            "skipped": True,
            "reason": "Instrument search did not succeed.",
        })

    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "runner": "GitHub Actions",
        "results": results,
        "any_success": any(x.get("success") for x in results),
        "all_core_tests_success": all(
            any(x.get("success") for x in results if x["label"] == name)
            for name in ("instrument_search", "market_watch")
        ),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    with open("tsetmc_test_result.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    if not report["any_success"]:
        sys.exit("All TSETMC connectivity tests failed.")
    
if __name__ == "__main__":
    main()
