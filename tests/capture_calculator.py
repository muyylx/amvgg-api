"""Read-only oracle candidate. Never publishes or modifies values.json."""
import json, sys
from datetime import datetime, timezone
from pathlib import Path
from scraper import (fetch, flight_payload, walk, discover_assets, normalize, CATEGORIES,
                     CALCULATOR_PATH, BASE_URL, read_currency)

def main():
    directory = Path(sys.argv[1]).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    payload = flight_payload(fetch(CALCULATOR_PATH))
    assets = discover_assets(payload)
    rules = assets["rules"]
    bundle = assets["rules_bundle"]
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
    (directory / Path(assets["page"]).name).write_bytes(fetch("/_next/" + assets["page"], javascript=True))
    (directory / Path(assets["decimal"]).name).write_bytes(assets["decimal_bundle"])
    (directory / "assets.json").write_text(json.dumps({
        "page": assets["page"], "rules": assets["rules"],
        "decimal": assets["decimal"], "discovered": assets["discovered"],
    }, ensure_ascii=False), encoding="utf-8")
    (directory / "oracle-only.json").write_text(json.dumps(candidate, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    print("Read-only calculator capture:", sum(counts.values()), "records; NOT approved for publication")
if __name__ == "__main__":
    main()
