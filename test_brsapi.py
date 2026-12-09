import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

API_URL = "https://Api.BrsApi.ir/Tsetmc/AllSymbols.php"
API_KEY = os.environ.get("BRSAPI_KEY", "").strip()

def main():
    report = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "runner": "GitHub Actions",
        "provider": "BrsApi",
        "endpoint": "Tsetmc/AllSymbols.php",
    }

    if not API_KEY:
        report["success"] = False
        report["error"] = "BRSAPI_KEY secret is missing or empty."
    else:
        started = time.monotonic()
        try:
            response = requests.get(
                API_URL,
                params={"key": API_KEY, "type": 1},
                headers={
                    "User-Agent": "Mozilla/5.0 (compatible; IranMarketDataTest/1.0)",
                    "Accept": "application/json, text/plain, */*",
                },
                timeout=(10, 35),
            )
            report["http_status"] = response.status_code
            report["elapsed_seconds"] = round(time.monotonic() - started, 2)
            report["response_bytes"] = len(response.content)
            response.raise_for_status()
            payload = response.json()

            if isinstance(payload, list):
                rows = payload
            elif isinstance(payload, dict):
                # Record the schema without dumping the full response.
                report["top_level_keys"] = list(payload.keys())[:30]
                rows = None
                for key in ("data", "result", "symbols", "items", "AllSymbols"):
                    candidate = payload.get(key)
                    if isinstance(candidate, list):
                        rows = candidate
                        report["data_container"] = key
                        break
                if rows is None:
                    rows = []
                    report["warning"] = "JSON object received, but no recognized list container was found."
            else:
                rows = []
                report["warning"] = f"Unexpected JSON type: {type(payload).__name__}"

            report["json_valid"] = True
            report["row_count"] = len(rows)
            if rows and isinstance(rows[0], dict):
                report["sample_fields"] = list(rows[0].keys())[:100]
                wanted = (
                    "l18", "l30", "isin", "id", "time", "pc", "pl", "py",
                    "pf", "pmin", "pmax", "tvol", "tval", "tno",
                    "Sell_I_Volume", "Sell_N_Volume",
                    "zd1", "qd1", "pd1", "zo1", "qo1", "po1",
                )
                report["sample_rows"] = [
                    {k: row.get(k) for k in wanted if k in row}
                    for row in rows[:3] if isinstance(row, dict)
                ]
            report["success"] = response.ok and len(rows) > 0
            if not rows:
                report["warning"] = report.get("warning", "API returned no symbol rows.")
        except requests.HTTPError as exc:
            report["success"] = False
            report["error"] = f"HTTPError: status {response.status_code}"
        except requests.RequestException as exc:
            report["success"] = False
            report["error"] = f"{type(exc).__name__}: {exc}"
        except (ValueError, json.JSONDecodeError) as exc:
            report["success"] = False
            report["error"] = f"Invalid JSON response: {type(exc).__name__}"
        except Exception as exc:
            report["success"] = False
            report["error"] = f"{type(exc).__name__}: {exc}"

    with open("brsapi_test_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if not report.get("success"):
        sys.exit("BrsApi test failed. See the diagnostic artifact.")

if __name__ == "__main__":
    main()

# Trigger initial GitHub Actions validation after adding the workflow.
