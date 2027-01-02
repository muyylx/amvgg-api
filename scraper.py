#!/usr/bin/env python3
"""Собирает публичные значения AMVGG в values.json."""

import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

from crosswalk import attach_canonical_ids
from integrity import strict_loads, strict_decoder, validate_snapshot, anomalies, price_map, validate_times, rate_changed

from amvgg_rules import (
    CALCULATOR_ASSET,
    DECIMAL_ASSET,
    FORM_FIELDS,
    MULTIPLIERS,
    RULES_ASSET,
    CURRENCY_LITERALS,
    RULES_WITHOUT_RATES,
    calculator_value,
    demand_stars,
    form_demands,
    read_currency,
    ride_potion_calculation_value,
    ride_potion_value,
)

BASE_URL = "https://amvgg.com"
CALCULATOR_PATH = "/calculator"
CATEGORIES = {
    "pets": "pets",
    "food": "foods",
    "accessories": "petWear",
    "gifts": "gifts",
    "eggs": "eggs",
    "strollers": "strollers",
    "vehicles": "vehicles",
    "toys": "toys",
    "stickers": "stickers",
    "houses": "houses",
}
CATALOG_PATH_OVERRIDES = {"accessories": "petwear"}
DECODER = strict_decoder()
PUSH = re.compile(r"self\s*\.\s*__next_f\s*\.\s*push\s*\(\s*(?=\[)")
ROW_ID = re.compile(rb"[0-9a-f]+:")
SIZED_ROW = re.compile(rb"[TAOoUSsLlGgMmV]([0-9a-f]+),")


def fetch(path: str, *, javascript: bool = False) -> bytes:
    if javascript:
        media_types = (b"application/javascript", b"text/javascript")
        headers = ["--header", "Accept: application/javascript, text/javascript"]
        url = f"{BASE_URL}{path}"
    else:
        media_types = (b"text/html",)
        headers = ["--header", "Accept: text/html"]
        url = f"{BASE_URL}{path}"
    command = [
        "curl", "-q", "--silent", "--show-error",
        "--connect-timeout", "4", "--max-time", "7",
        "--max-filesize", str(16 * 1024 * 1024),
        *headers,
        "--header", "Cache-Control: no-cache",
        "--referer", f"{BASE_URL}/",
        "--write-out", "\n%{http_code}\t%{content_type}\t%header{cf-mitigated}\n",
        url,
    ]
    for attempt in range(1, 4):
        try:
            result = subprocess.run(command, capture_output=True, timeout=8, check=False)
        except subprocess.TimeoutExpired:
            reason = "истекло время запроса"
        else:
            body, _, metadata = result.stdout.rstrip(b"\n").rpartition(b"\n")
            status, _, headers = metadata.partition(b"\t")
            media, _, mitigation = headers.partition(b"\t")
            media = media.split(b";", 1)[0].strip().lower()
            if mitigation.strip().lower() == b"challenge":
                raise ValueError(f"{path} — HTTP {status.decode()}, сервер вернул челлендж")
            if status in (b"401", b"403", b"429"):
                raise ValueError(f"{path} — доступ ограничен, HTTP {status.decode()}")
            if result.returncode:
                reason = result.stderr.decode(errors="replace").strip() or f"curl {result.returncode}"
            elif status.startswith(b"5"):
                reason = f"HTTP {status.decode()}"
            elif status != b"200" or media not in media_types:
                raise ValueError(f"{path} — неожиданный статус HTTP или тип ответа, получено {metadata!r}")
            elif not body:
                reason = "пустой ответ"
            else:
                return body
        if attempt < 3:
            print(f"[WARN] {path} — {reason}, попытка {attempt}/3", flush=True)
            time.sleep(2 ** (attempt - 1))
    raise ValueError(f"{path} — {reason} после 3 попыток")


def flight_models(payload: bytes):
    """Разбирает JSON-строки Flight, пропуская бинарные и текстовые записи по длине."""
    position = 0
    while position < len(payload):
        row = ROW_ID.match(payload, position)
        if row:
            start = row.end()
            sized = SIZED_ROW.match(payload, start)
            if sized:
                position = sized.end() + int(sized[1], 16)
                if position > len(payload):
                    raise ValueError("обрезанная запись Flight")
                continue
        else:
            start = position

        end = payload.find(b"\n", start)
        if end < 0:
            end = len(payload)
        line = payload[start:end].strip()
        position = end + 1
        if line.startswith((b"[", b"{")):
            yield strict_loads(line)


def flight_payload(payload: bytes) -> bytes:
    text = payload.decode("utf-8")
    chunks = []
    for match in PUSH.finditer(text):
        entry, end = DECODER.raw_decode(text, match.end())
        if (isinstance(entry, list) and len(entry) == 2 and entry[0] == 1
                and isinstance(entry[1], str) and text[end:].lstrip().startswith(")")):
            chunks.append(entry[1])
    if not chunks:
        raise ValueError("В HTML-странице AMVGG отсутствуют данные каталога")
    return "".join(chunks).encode("utf-8")


def models(payload: bytes):
    if b"self.__next_f.push" in payload:
        payload = flight_payload(payload)
    yield from flight_models(payload)

def first_number(*candidates: object) -> float | None:
    for candidate in candidates:
        if isinstance(candidate, bool) or not isinstance(candidate, (int, float, str)):
            continue
        try:
            number = float(candidate)
        except (ValueError, OverflowError):
            continue
        if math.isfinite(number):
            return number
    return None


def walk(payload: bytes):
    pending = list(reversed(list(models(payload))))
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            yield node
            pending.extend(reversed(list(node.values())))
        elif isinstance(node, list):
            pending.extend(reversed(node))


def source_time(row: dict) -> str | None:
    value = row.get("lastUpdatedAt")
    if isinstance(value, str) and value.startswith("$D"):
        return datetime.fromisoformat(value[2:]).isoformat()
    return None


def catalog_rows(category: str) -> dict:
    rows = {}
    price_field = "regularValue" if category == "pets" else "value"
    path = "/values/" + CATALOG_PATH_OVERRIDES.get(category, category)
    for row in walk(flight_payload(fetch(path))):
        if not isinstance(row.get("id"), str) or not isinstance(row.get("name"), str) or price_field not in row:
            continue
        item_id = row["id"]
        if item_id in rows and row != rows[item_id]:
            raise ValueError(f"{category} — противоречивые записи {item_id} в разделе цен")
        rows[item_id] = row
    return rows


class SourceMismatch(ValueError):
    """Different public pages reflect different source snapshots."""


def cross_check(category: str, rows: list, listed: dict) -> None:
    ids = {row["id"] for row in rows}
    if ids != listed.keys():
        raise SourceMismatch(f"{category} — состав калькулятора и раздела цен расходится")
    for row in rows:
        reference = listed[row["id"]]
        if row.get("name") != reference.get("name"):
            raise SourceMismatch(f"{category} — name mismatch for {row['id']}")
        # Compare metadata when both sources explicitly provide it. Do not
        # treat an omitted field as a conflicting value.
        metadata = {"rarity", "demand"} | {
            key for key in row.keys() & reference.keys() if key.casefold().endswith("demand")
        }
        for key in metadata:
            if row.get(key) is not None and reference.get(key) is not None and row[key] != reference[key]:
                raise SourceMismatch(f"{category} — {key} mismatch for {row['id']}")
        left_unit = row.get("price_unit") or row.get("unit")
        right_unit = reference.get("price_unit") or reference.get("unit")
        if left_unit is not None and right_unit is not None and left_unit != right_unit:
            raise SourceMismatch(f"{category} — currency mismatch for {row['id']}")
        field_names = ("value",)
        if category == "pets":
            field_names = ("category", "regularValue", "neonValue", "megaValue")
            if row["category"] == 13:
                field_names = ("category", *FORM_FIELDS.values())
        differences = {field: {"calculator": row.get(field), "value_list": reference.get(field)}
                       for field in field_names if row.get(field) != reference.get(field)}
        if differences:
            raise SourceMismatch(f"{category} — {row['name']} ID={row['id']} "
                                 f"source disagreement: {json.dumps(differences, ensure_ascii=False)}; "
                                 f"value-list timestamp={source_time(reference)}")


def normalize(row: dict, category: str, dates: dict, ride_rate: float) -> dict:
    item_id, name = row.get("id"), row.get("name")
    if not isinstance(item_id, str) or not item_id or not isinstance(name, str) or not name.strip():
        raise ValueError(f"{category} — запись без идентификатора или названия")

    item = {
        "name": name,
        "rarity": row.get("rarity"),
        "demand": row.get("demand") or row.get("npRegularDemand") or row.get("regularDemand"),
        "price_unit": row.get("price_unit") or row.get("unit") or "Value",
        "base_value": first_number(row.get("value")),
        "id": item_id,
    }
    item["demand_stars"] = demand_stars(item["demand"])
    if category != "pets":
        if item["base_value"] is None or item["base_value"] < 0:
            raise ValueError(f"{category} — отсутствует цена у {name}")
        item["ride_potion_value"] = ride_potion_value(item["base_value"], ride_rate)
        item["ride_potion_calculation_value"] = ride_potion_calculation_value(item["base_value"], ride_rate)
        return item

    group = row.get("category")
    if (type(group) is not int or (group != 13 and group not in MULTIPLIERS)
            or not {"regularValue", "neonValue", "megaValue"} <= row.keys()):
        raise ValueError(f"Изменилась схема цен калькулятора для {name}")
    history = dates.get(item_id, {})
    forms, sources, exact_forms = {}, {}, {}
    for form in FORM_FIELDS:
        value, status, field = calculator_value(row, form)
        if value is not None and (not value.is_finite() or value < 0):
            raise ValueError(f"Недопустимая цена для {name}, {form}")
        number = float(value) if value is not None else None
        if number is not None and (not math.isfinite(number) or (number == 0 and value != 0)):
            raise ValueError(f"Цена {name}, {form} выходит за допустимый диапазон")
        forms[form] = number
        exact_forms[form] = str(value) if value is not None else None
        if value is not None and Decimal(str(number)) != value:
            print(f"[WARN] Decimal precision loss for {item_id} {form}", flush=True)
        timestamp = None
        if value is not None and row.get(field) is not None and history.get(field) == row[field]:
            timestamp = source_time(history)
        sources[form] = {
            "status": status,
            "field": field,
            "updated_at": timestamp,
        }
    item["base_value"] = forms["Normal"]
    item["forms"] = forms
    item["exact_forms_decimal"] = exact_forms
    item["ride_potion_forms"] = {form: ride_potion_value(value, ride_rate) for form, value in forms.items()}
    item["ride_potion_value"] = item["ride_potion_forms"]["Normal"]
    item["ride_potion_calculation_forms"] = {
        form: ride_potion_calculation_value(value, ride_rate) for form, value in forms.items()
    }
    item["ride_potion_calculation_value"] = item["ride_potion_calculation_forms"]["Normal"]
    item["demand_forms"] = form_demands(row)
    item["demand_stars_forms"] = {
        form: demand_stars(label) for form, label in item["demand_forms"].items()
    }
    # Preserve the original demand fields alongside the calculator's selection.
    item["demand_fields"] = {
        key: val for key, val in row.items()
        if key.casefold().endswith("demand") and isinstance(val, str) and val.strip()
    }
    item["estimated_forms"] = []
    item["form_sources"] = sources
    return item


def discover_assets(payload: bytes) -> dict:
    """Find current calculator and currency bundles by content, not webpack IDs."""
    from hashlib import sha256
    assets = sorted({
        match.decode("utf-8")
        for match in re.findall(rb"static/chunks/[A-Za-z0-9_./-]+\.js", payload)
        if b".." not in match
    })
    pages = [asset for asset in assets if re.fullmatch(
        r"static/chunks/app/calculator/page-[0-9a-f]+\.js", asset
    )]
    if len(pages) != 1:
        raise ValueError(f"Expected one calculator page bundle; found {len(pages)}")
    currency_candidates, decimal_candidates = [], []
    bundles = {}
    for asset in assets:
        content = fetch("/_next/" + asset, javascript=True)
        bundles[asset] = content
        if asset == pages[0]:
            continue
        digest = sha256(content).hexdigest()
        if digest == "19d1546d5761c7d5c79117755f3e8ef4d8604b577b7436a476c94b3bff92d609":
            decimal_candidates.append((asset, content))
        if all(re.search(pattern, content) for pattern in CURRENCY_LITERALS):
            currency_candidates.append((asset, content))
    if len(currency_candidates) != 1:
        # Keep the publication gate closed, but expose the changed public
        # currency code in the Actions log so the parser can be updated.
        # Minification can rename variables or move the module to a new chunk.
        for asset, content in bundles.items():
            hits = list(re.finditer(rb'(?i)baseless|ridePotion|frostDragon', content))
            if not hits:
                continue
            print(f"[DIAGNOSTIC] {asset}: sha256={sha256(content).hexdigest()} hits={len(hits)}", flush=True)
            for hit in hits[:12]:
                start, end = max(0, hit.start() - 300), min(len(content), hit.end() + 450)
                snippet = content[start:end].decode("utf-8", errors="replace")
                print(f"[DIAGNOSTIC] offset={hit.start()} {snippet}", flush=True)
        raise ValueError(
            "Could not uniquely identify AMVGG currency module by content; "
            f"matches={len(currency_candidates)}, referenced JS assets={len(assets)}"
        )
    if len(decimal_candidates) != 1:
        raise ValueError(
            "Could not uniquely identify the verified AMVGG decimal module; "
            f"matches={len(decimal_candidates)}. Publication stopped."
        )
    rules_asset, rules_bundle = currency_candidates[0]
    decimal_asset, decimal_bundle = decimal_candidates[0]
    return {
        "page": pages[0], "rules": rules_asset, "decimal": decimal_asset,
        "rules_bundle": rules_bundle, "decimal_bundle": decimal_bundle,
        "discovered": assets, "bundles": bundles,
    }


def currency_asset(payload: bytes) -> str:
    """Compatibility helper: resolve currency bundle by content."""
    return discover_assets(payload)["rules"]


def collect(payload: bytes, ride_rate: float) -> dict:
    catalogs = [
        row for row in walk(payload)
        if all(isinstance(row.get(key), list) for key in CATEGORIES.values())
    ]
    if len(catalogs) != 1:
        raise ValueError("Изменилась структура каталогов калькулятора AMVGG")
    categories = {}
    for category, key in CATEGORIES.items():
        source_rows = catalogs[0][key]
        listed = catalog_rows(category)
        items = [
            normalize(row, category, listed, ride_rate)
            for row in source_rows
            if isinstance(row, dict)
        ]
        if len(items) != len(source_rows):
            raise ValueError(f"{category} — повреждённая запись каталога")
        cross_check(category, source_rows, listed)
        if not items or len({item["id"] for item in items}) != len(items):
            raise ValueError(f"{category} — пустой каталог или повторяются идентификаторы")
        categories[category] = sorted(items, key=lambda item: (item["name"].casefold(), item["id"]))
    return categories


def check_coverage(previous: dict, categories: dict, approved_removals=()) -> None:
    approved = set(approved_removals)
    for key, items in categories.items():
        old = previous.get(key, [])
        new_ids = {item["id"] for item in items}
        new_names = {item["name"] for item in items}
        missing = [
            item for item in old
            if (item["id"] not in new_ids if "id" in item else item["name"] not in new_names)
            and f'{key}:{item.get("id", "")}' not in approved
        ]
        if missing:
            raise ValueError(f"{key} — пропали ID: {[item.get('id', item['name']) for item in missing]}")
    previous_pets = {pet.get("id"): pet for pet in previous.get("pets", []) if pet.get("id")}
    for pet in categories["pets"]:
        old_sources = previous_pets.get(pet["id"], {}).get("form_sources", {})
        if any(
            old_sources.get(form, {}).get("status") in ("source", "calculated") and value is None
            for form, value in pet["forms"].items()
        ):
            raise ValueError(f"Пропала подтверждённая цена для {pet['name']}")


def publication_data(snapshot: dict) -> dict:
    """Исключает изменения времени и ссылок, не влияющие на данные API."""
    data = {key: value for key, value in snapshot.items() if key not in ("updated_at", "checked_at", "data_updated_at", "source", "currency", "pets")}
    data["currency"] = {key: value for key, value in snapshot.get("currency", {}).items() if key != "source"}
    data["pets"] = [
        {
            **pet,
            "form_sources": {
                code: {key: value for key, value in fields.items() if key != "updated_at"}
                for code, fields in pet.get("form_sources", {}).items()
            },
        }
        for pet in snapshot.get("pets", [])
    ]
    return data


def write_snapshot(output: Path, snapshot: dict) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(snapshot, stream, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stdout)
        self.exit(1, f"[ERROR] {message}\n")


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(".verification/source-values.json"))
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--allow-removal", action="append", default=[], metavar="CATEGORY:ID",
                        help="Allow only explicitly reviewed missing IDs for this run")
    args = parser.parse_args()
    try:
        try:
            previous = strict_loads(args.output.read_bytes())
        except FileNotFoundError:
            previous = {}
        if not isinstance(previous, dict):
            raise ValueError("Прежний файл должен содержать объект JSON")

        def collect_current():
            for attempt in range(3):
                html = fetch(CALCULATOR_PATH)
                try:
                    payload = flight_payload(html)
                except ValueError as exc:
                    if args.raw_dir is not None:
                        args.raw_dir.mkdir(parents=True, exist_ok=True)
                        (args.raw_dir / "calculator-response.html").write_bytes(html)
                    if attempt == 2:
                        raise ValueError(
                            "AMVGG did not return a parseable Next.js catalogue after 3 attempts: "
                            + str(exc)
                        ) from exc
                    print(f"[WARN] Calculator page has no usable Flight data; retry {attempt + 1}/3", flush=True)
                    time.sleep((2, 5)[attempt])
                    continue
                assets = discover_assets(payload)
                rules_path = "/_next/" + assets["rules"]
                bundle = assets["rules_bundle"]
                # Save all current JS chunks before formula validation, so an
                # upstream change can be audited without repeating the scrape.
                if args.raw_dir is not None:
                    all_js = args.raw_dir / "all-js"
                    all_js.mkdir(parents=True, exist_ok=True)
                    for asset_name, content in assets["bundles"].items():
                        target = all_js / asset_name
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(content)
                    (args.raw_dir / "assets.json").write_text(json.dumps({
                        "page": assets["page"], "rules": assets["rules"],
                        "decimal": assets["decimal"], "discovered": assets["discovered"],
                    }, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                    for asset_name in ("page", "rules", "decimal"):
                        (args.raw_dir / Path(assets[asset_name]).name).write_bytes(
                            assets["bundles"][assets[asset_name]]
                        )
                currency = read_currency(bundle, BASE_URL + rules_path)
                try:
                    categories = collect(payload, currency["units_per_baseless"]["Ride Potion"])
                    return payload, rules_path, bundle, currency, categories, assets
                except SourceMismatch:
                    if attempt == 2:
                        raise
                    print("[WARN] Source pages disagree; retrying complete snapshot", flush=True)
                    time.sleep((2, 5)[attempt])

        print("[INFO] Загрузка публичного калькулятора AMVGG", flush=True)
        payload, rules_path, bundle, currency, categories, assets = collect_current()
        flagged = anomalies(previous, categories, CATEGORIES)
        changed_rate = rate_changed(previous.get("currency"), currency)
        if flagged or changed_rate:
            print(f"[WARN] {len(flagged)} unusual changes; confirming fresh snapshot", flush=True)
            latest = collect_current()
            _, _, _, again_currency, confirmed, _ = latest
            confirmed_flags = anomalies(previous, confirmed, CATEGORIES)
            values = price_map(categories)
            # The final snapshot is itself fully cross-checked. Confirm all
            # anomalies in that final snapshot, not every ordinary moving price.
            if again_currency != currency or any(values.get(key) != value for key, value in confirmed_flags.items()):
                raise ValueError("Unconfirmed anomalous prices or currency; retry next run")
            payload, rules_path, bundle, currency, categories, assets = latest

        if args.debug:
            print(payload.decode(errors="replace")[:2000], file=sys.stderr)
        if args.raw_dir is not None:
            raw_files = {
                args.raw_dir / "calculator.rsc": payload,
                args.raw_dir / Path(rules_path).name: bundle,
                args.raw_dir / Path(assets["page"]).name: fetch("/_next/" + assets["page"], javascript=True),
                args.raw_dir / Path(assets["decimal"]).name: assets["decimal_bundle"],
                args.raw_dir / "assets.json": json.dumps({
                    "page": assets["page"], "rules": assets["rules"],
                    "decimal": assets["decimal"], "discovered": assets["discovered"],
                }, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            }
            if any(file.resolve() == args.output.resolve() for file in raw_files):
                raise ValueError("--output совпадает с файлом из --raw-dir")
            args.raw_dir.mkdir(parents=True, exist_ok=True)
            for file, content in raw_files.items():
                file.write_bytes(content)
        if any(not any(token.startswith(key + ":") and token[len(key)+1:] for key in CATEGORIES)
               for token in args.allow_removal):
            raise ValueError("Invalid --allow-removal CATEGORY:ID")
        check_coverage(previous, categories, args.allow_removal)
        attach_canonical_ids(categories, "amvgg")
        counts = {category: len(items) for category, items in categories.items()}
        total = sum(counts.values())
        checked_at = datetime.now(timezone.utc).isoformat()
        snapshot = {
            "schema_version": "2.1",
            "formula_version": "amvgg-" + RULES_WITHOUT_RATES,
            "updated_at": checked_at,
            "checked_at": checked_at,
            "data_updated_at": checked_at,
            "calculation": {
                "base_unit": "Baseless",
                "item_value": "base_value",
                "pet_form_value": "forms",
                "display_only_fields": ["ride_potion_value", "ride_potion_forms"],
                "ride_potion_total": "sum_baseless_then_convert_and_round",
                "unrounded_ride_potion_fields": ["ride_potion_calculation_value", "ride_potion_calculation_forms"],
                "unknown_price": "incomplete_trade_not_zero",
                "item_date_meaning": "source_record_timestamp_not_last_verified",
            },
            "counts": {**counts, "total": total},
            **categories,
            "source": {
                "catalog": BASE_URL + CALCULATOR_PATH,
                "calculator": BASE_URL + "/_next/" + assets["page"],
                "rules": currency["source"],
                "item_timestamps": BASE_URL + "/values/pets",
            },
            "currency": currency,
        }
        if previous and publication_data(previous) == publication_data(snapshot):
            snapshot["data_updated_at"] = previous.get("data_updated_at", previous.get("updated_at", checked_at))
            print(f"[INFO] Цены не изменились; проверка подтверждена — {args.output}")
        validate_times(snapshot, previous)
        validate_snapshot(snapshot, CATEGORIES, FORM_FIELDS, ride_potion_value)
        write_snapshot(args.output, snapshot)
        print(f"[INFO] Сохранён {args.output} — {total} предметов")
    except (OSError, ValueError, RuntimeError, InvalidOperation) as exc:
        print(f"[ERROR] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
