"""Read-only oracle candidate. Never publishes or modifies values.json."""
import json, sys
from datetime import datetime, timezone
from pathlib import Path
from scraper import (fetch, flight_payload, walk, currency_asset, normalize, CATEGORIES,
                     CALCULATOR_PATH, BASE_URL, CALCULATOR_ASSET, DECIMAL_ASSET, read_currency)

def main():
    directory = Path(sys.argv[1]).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    payload = flight_payload(fetch(CALCULATOR_PATH))
    rules = currency_asset(payload)
    bundle = fetch("/_next/" + rules, javascript=True)
    currency = read_currency(bundle, BASE_URL + "/_next/" + rules)
    catalog = [row for row in walk(payload) if all(isinstance(row.get(k), list) for k in CATEGORIES.values())]
    if len(catalog) != 1:
        raise ValueError("Expected exactly one original calculator catalogue")
    rows = {cat: [normalize(row, cat, {}, currency["units_per_baseless"]["Ride Potion"])
                  for row in catalog[0][key]] for cat, key in CATEGORIES.items()}
    counts = {cat: len(items) for cat, items in rows.items()}
    stamp = datetime.now(timezone.utc).isoformat()
    candidate = {"updated_at": stamp, "counts": {**counts, "total": sum(counts.values())},
                 **rows, "currency": currency}
    (directory / "calculator.rsc").write_bytes(payload)
    (directory / Path(rules).name).write_bytes(bundle)
    for asset in (CALCULATOR_ASSET, DECIMAL_ASSET):
        (directory / Path(asset).name).write_bytes(fetch("/_next/" + asset, javascript=True))
    (directory / "oracle-only.json").write_text(json.dumps(candidate, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print("Read-only calculator capture:", sum(counts.values()), "records; NOT approved for publication")
if __name__ == "__main__":
    main()
