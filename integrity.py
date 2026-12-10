"""Strict JSON and publication safeguards; no alteration of source prices."""
import json
import math
from datetime import datetime, timezone, timedelta
from decimal import Decimal

def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key!r}")
        result[key] = value
    return result

def reject_constant(value):
    raise ValueError(f"Invalid JSON constant: {value}")

def strict_loads(data):
    return json.loads(data, object_pairs_hook=unique_pairs, parse_constant=reject_constant)

def strict_decoder():
    return json.JSONDecoder(object_pairs_hook=unique_pairs, parse_constant=reject_constant)

def price(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0

def require(ok, message):
    if not ok:
        raise ValueError(message)

def validate_snapshot(data, categories, forms, ride_potion_value):
    require(isinstance(data, dict), "Invalid snapshot root")
    counts = data["counts"]
    require(set(counts) == set(categories) | {"total"}, "Category count keys")
    require(all(type(n) is int and n > 0 for n in counts.values()), "Invalid counts")
    require(counts["total"] == sum(counts[k] for k in categories), "Total mismatch")
    validate_times(data)
    currency = data["currency"]
    rates = currency["units_per_baseless"]
    require(currency["base"] == "Baseless" and rates["Baseless"] == 1, "Invalid base currency")
    require(all(price(rates[k]) and rates[k] > 0 for k in ("Ride Potion", "Frost")), "Invalid rates")
    anchor = currency["frost_in_baseless"]
    require(price(anchor) and anchor > 0 and math.isclose(anchor * rates["Frost"], 1, rel_tol=1e-8, abs_tol=0), "Inconsistent Frost currency")
    rate = rates["Ride Potion"]
    seen = set()
    for cat in categories:
        rows = data[cat]
        require(isinstance(rows, list) and len(rows) == counts[cat], f"Invalid {cat} count")
        for x in rows:
            require(isinstance(x["id"], str) and x["id"].strip() and x["id"] not in seen, "Invalid or duplicate ID")
            seen.add(x["id"])
            require(isinstance(x["name"], str) and x["name"].strip(), "Invalid name")
            require(x["price_unit"] == "Value", "Invalid price unit")
            require(x.get("demand") is None or isinstance(x["demand"], str), "Invalid demand")
            require(x.get("rarity") is None or isinstance(x["rarity"], str), "Invalid rarity")
            require(price(x["base_value"]) and price(x["ride_potion_value"]), "Missing/invalid price incompatible with current API")
            require(x["ride_potion_value"] == ride_potion_value(x["base_value"], rate), "Ride display mismatch")
            if cat == "pets":
                require(set(x["forms"]) == set(forms) == set(x["ride_potion_forms"]), "Invalid forms")
                require(x["forms"]["Normal"] == x["base_value"] and x["ride_potion_forms"]["Normal"] == x["ride_potion_value"], "Normal mismatch")
                for form in forms:
                    v, display = x["forms"][form], x["ride_potion_forms"][form]
                    require(price(v) and price(display), "Missing/invalid form incompatible with current API")
                    require(display == ride_potion_value(v, rate), "Form display mismatch")
    return True

def price_map(categories):
    out = {}
    for cat, rows in categories.items():
        for x in rows:
            for form, v in x.get("forms", {"base": x["base_value"]}).items():
                out[(cat, x["id"], form)] = v
    return out

def rate_changed(old, new):
    if not old:
        return False
    return any(old.get(k) != new.get(k) for k in ("units_per_baseless", "frost_in_baseless"))

def validate_times(data, previous=None, now=None):
    now = now or datetime.now(timezone.utc)
    def parse(value):
        dt = datetime.fromisoformat(value)
        require(dt.tzinfo is not None, "Timestamp lacks timezone")
        require(dt <= now + timedelta(seconds=120), "Future timestamp")
        return dt
    checked = parse(data["checked_at"])
    require(parse(data["updated_at"]) == checked, "updated_at / checked_at mismatch")
    updated = parse(data["data_updated_at"])
    require(updated <= checked, "Data timestamp after verification")
    if previous and previous.get("updated_at"):
        last = parse(previous.get("checked_at", previous["updated_at"]))
        last_data = parse(previous.get("data_updated_at", previous["updated_at"]))
        require(last_data <= last, "Previous timestamps inconsistent")
        require(checked >= last and updated >= last_data, "Timestamp rollback")
    return True

def anomalies(old, new, categories):
    a, b = price_map({k: old.get(k, []) for k in categories}), price_map({k: new.get(k, []) for k in categories})
    flagged = {}
    comparable = [k for k in b if k in a and price(a[k]) and price(b[k])]
    up, down = [], []
    for k in comparable:
        x, y = a[k], b[k]
        if x == y:
            continue
        if min(x, y) == 0 or max(x, y) >= 5 * min(x, y):
            flagged[k] = y
        if x > 0 and y >= 1.1 * x:
            up.append(k)
        elif x > 0 and y <= 0.9 * x:
            down.append(k)
    # Detect systematic moves across distinct items, not twelve forms of one pet.
    item_count = len({k[:2] for k in comparable})
    threshold = max(20, math.ceil(item_count * 0.10))
    for group in (up, down):
        if len({k[:2] for k in group}) >= threshold:
            flagged.update({k: b[k] for k in group})
    # Detect a localized cluster as well as a catalogue-wide one.
    for cat in categories:
        count = len({k[:2] for k in comparable if k[0] == cat})
        threshold = max(3, math.ceil(count * 0.20))
        for group in (up, down):
            subset = [k for k in group if k[0] == cat]
            if len({k[:2] for k in subset}) >= threshold:
                flagged.update({k: b[k] for k in subset})
    return flagged
