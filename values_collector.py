#!/usr/bin/env python3
"""Собирает values.json из локальных выгрузок или разрешённого JSON API."""

import argparse
import json
import math
import os
import sys
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


CATEGORIES = ("pets", "food", "accessories", "gifts")
TIERS = (
    ("", "", 1.0),
    ("N", "neon_", 3.0),
    ("M", "mega_", 9.0),
)
PERKS = (
    ("", "", 1.0),
    ("R", "ride_", 1.05),
    ("F", "fly_", 1.15),
    ("FR", "fly_ride_", 1.15 * 1.05),
)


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


def pet_forms(
    row: dict, base: float | None
) -> tuple[dict[str, float | None], list[str]]:
    nested = row.get("forms")
    supplied = nested if isinstance(nested, dict) else {}
    forms = {}
    estimates = []
    for tier, tier_prefix, tier_factor in TIERS:
        tier_base = base if not tier else first_number(
            supplied.get(tier), row.get(f"{tier_prefix}value"), row.get(f"{tier.lower()}_value")
        )
        anchor = tier_base
        if anchor is None and base is not None:
            anchor = first_number(base * tier_factor)

        for perk, perk_prefix, perk_factor in PERKS:
            code = tier + perk or "Normal"
            value = tier_base
            if perk:
                value = first_number(
                    supplied.get(code),
                    row.get(f"{tier_prefix}{perk_prefix}value"),
                    row.get(f"{code.lower()}_value"),
                )
            if value is None and anchor is not None:
                value = first_number(anchor * perk_factor)
                if value is not None:
                    estimates.append(code)
            forms[code] = round(value, 6) if value is not None else None
    return forms, estimates


def normalize(row: dict, category: str) -> dict | None:
    name = row.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("у записи отсутствует название")

    nested = row.get("forms")
    normal = nested.get("Normal") if isinstance(nested, dict) else None
    base = first_number(row.get("value"), row.get("regular_value"), row.get("base_value"), normal)
    item = {
        "name": name.strip(),
        "rarity": row.get("rarity"),
        "demand": row.get("demand"),
        "price_unit": row.get("price_unit") or row.get("unit") or "Value",
        "base_value": base,
    }
    if category == "pets":
        forms, estimates = pet_forms(row, base)
        if all(value is None for value in forms.values()):
            return None
        item["forms"] = forms
        # Выгрузки предыдущего запуска могут уже содержать оценки.
        previous = row.get("estimated_forms")
        if isinstance(previous, list):
            estimates = [
                code for code, value in forms.items()
                if value is not None and (code in estimates or code in previous)
            ]
        item["estimated_forms"] = estimates
    elif base is None:
        return None
    return item


def collect(payload: object, category: str) -> list[dict]:
    rows = payload.get("items") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError(f"{category} — нужен массив записей или объект с массивом items")

    items = {}
    for index, row in enumerate(rows, start=1):
        try:
            if not isinstance(row, dict):
                raise ValueError("запись должна быть JSON-объектом")
            item = normalize(row, category)
            if item is None:
                continue
            name = item["name"]
            if name in items and items[name] != item:
                raise ValueError(f"противоречивые записи для {name!r}")
            items[name] = item
        except ValueError as exc:
            raise ValueError(f"{category}, запись {index} — {exc}") from exc
    if not items:
        raise ValueError(f"{category} — нет записей с числовыми значениями")
    return list(items.values())


def read_directory(directory: Path, output: Path) -> dict:
    payloads = {}
    for category in CATEGORIES:
        path = directory / f"{category}.json"
        if path.resolve() == output.resolve():
            raise ValueError(f"выходной файл совпадает с исходником {path}")
        try:
            with path.open(encoding="utf-8-sig") as stream:
                payloads[category] = json.load(stream)
        except (OSError, ValueError) as exc:
            raise ValueError(f"{path} — {exc}") from exc
    return payloads


def read_api(url: str) -> dict:
    address = urlsplit(url)
    if address.scheme not in ("http", "https") or not address.hostname:
        raise ValueError("для API нужен полный HTTP(S) URL")
    request = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=20) as response:
            content_type = response.headers.get_content_type()
            if content_type != "application/json" and not content_type.endswith("+json"):
                raise ValueError(f"API вернул {content_type}, ожидался JSON")
            payload = json.load(response)
    except HTTPError as exc:
        raise ValueError(f"API вернул HTTP {exc.code}") from exc
    except URLError as exc:
        raise ValueError(f"не удалось подключиться к API — {exc.reason}") from exc
    except HTTPException as exc:
        raise ValueError(f"не удалось прочитать ответ API — {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("API должен вернуть JSON-объект с четырьмя категориями")
    return payload


def write_snapshot(output: Path, snapshot: dict) -> None:
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, delete=False
        ) as stream:
            temporary = Path(stream.name)
            json.dump(snapshot, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input-dir", type=Path, help="папка с JSON-файлами категорий")
    source.add_argument("--api-url", help="URL разрешённого JSON API с четырьмя категориями")
    parser.add_argument("--output", type=Path, default=Path("values.json"), help="путь к результату")
    args = parser.parse_args()

    try:
        payloads = (
            read_directory(args.input_dir, args.output)
            if args.input_dir is not None
            else read_api(args.api_url)
        )
        categories = {name: collect(payloads.get(name), name) for name in CATEGORIES}
        counts = {name: len(items) for name, items in categories.items()}
        snapshot = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {**counts, "total": sum(counts.values())},
            **categories,
        }
        write_snapshot(args.output, snapshot)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        return 1

    print(f"Сохранён {args.output}. Всего предметов: {snapshot['counts']['total']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
