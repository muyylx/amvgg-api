"""Strict JSON and publication safeguards; no alteration of source prices."""
import json
import math
from datetime import datetime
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
    for key in ("updated_at", "checked_at", "data_updated_at"):
        require(datetime.fromisoformat(data[key]).tzinfo is not None, f"Invalid {key}")
    currency = data["currency"]
    rates = currency["units_per_baseless"]
    require(currency["base"] == "Baseless" and rates["Baseless"] == 1, "Invalid base currency")
    require(all(price(rates[k]) and rates[k] > 0 for k in ("Ride Potion", "Frost")), "Invalid rates")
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

def anomalies(old, new, categories):
    a, b = price_map({k: old.get(k, []) for k in categories}), price_map({k: new.get(k, []) for k in categories})
    return {k: v for k, v in b.items() if k in a and price(a[k]) and price(v)
            and a[k] != v and (min(a[k], v) == 0 or max(a[k], v) >= 5 * min(a[k], v))}
