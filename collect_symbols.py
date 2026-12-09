import json
import sys
import time
from datetime import datetime, timezone

import requests

BASE = "https://cdn.tsetmc.com/api"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://www.tsetmc.com",
    "Referer": "https://www.tsetmc.com/",
}

def get_json(name, url, params=None):
    started = time.monotonic()
    response = requests.get(url, params=params, headers=HEADERS, timeout=35)
    elapsed = round(time.monotonic() - started, 2)
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise ValueError(f"{name}: expected JSON object, got {type(data).__name__}")
    return data, {
        "name": name,
        "url": response.url,
        "http_status": response.status_code,
        "elapsed_seconds": elapsed,
        "bytes": len(response.content),
        "top_level_keys": list(data.keys())[:20],
    }

def main():
    params = {
        "market": 0,
        "withBestLimits": "false",
        "hEven": 0,
        "RefID": 0,
    }
    for i in range(9):
        params[f"paperTypes[{i}]"] = i + 1

    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "tests": [],
    }

    try:
        market_data, meta = get_json(
            "market_watch_all",
            f"{BASE}/ClosingPrice/GetMarketWatch",
            params=params,
        )
        report["tests"].append({**meta, "success": True})
        # TSETMC normally wraps this endpoint in marketwatch.
        rows = market_data.get("marketwatch")
        if rows is None:
            # Keep original keys and fail loudly rather than writing a false empty list.
            raise ValueError(f"marketwatch key missing; received keys: {list(market_data.keys())}")
        if isinstance(rows, dict):
            rows = rows.get("marketwatch", rows.get("instrument", []))
        if not isinstance(rows, list):
            raise ValueError(f"marketwatch payload is not a list: {type(rows).__name__}")

        normalized = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                continue
            code = row.get("insCode") or row.get("instrumentCode") or row.get("instrumentID")
            if code is None:
                continue
            code = str(code)
            if code in seen:
                continue
            seen.add(code)
            normalized.append({
                "insCode": code,
                "symbol": row.get("lVal18AFC") or row.get("symbol") or row.get("lVal18"),
                "name": row.get("lVal30") or row.get("name"),
                "flow": row.get("flow"),
                "raw": row,
            })

        output = {
            "updated_at_utc": report["checked_at_utc"],
            "source": "TSETMC ClosingPrice/GetMarketWatch",
            "count": len(normalized),
            "symbols": normalized,
        }
        with open("symbols.json", "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

        report["symbol_count"] = len(normalized)
        report["sample_symbols"] = normalized[:5]
        report["symbols_file_written"] = True

    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        report["symbols_file_written"] = False
        with open("symbols_test_report.json", "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(1)

    with open("symbols_test_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
