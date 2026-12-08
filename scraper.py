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
from pathlib import Path
from tempfile import NamedTemporaryFile

BASE_URL = "https://amvgg.com"
CATEGORIES = {
    "pets": "/values/pets",
    "food": "/values/food",
    "accessories": "/values/petwear",
    "gifts": "/values/gifts",
}
TIERS = (("", "", 1), ("N", "neon", 3), ("M", "mega", 9))
PERKS = (("", "", 1), ("R", "ride", 1.05), ("F", "fly", 1.15), ("FR", "flyride", 1.15 * 1.05))
PERK_FACTORS = {code: factor for code, _, factor in PERKS}
PERK_MASKS = {"": 0, "R": 1, "F": 2, "FR": 3}
FORM_CODES = {tier + perk or "Normal" for tier, _, _ in TIERS for perk, _, _ in PERKS}
DECODER = json.JSONDecoder()
PUSH = re.compile(r"self\s*\.\s*__next_f\s*\.\s*push\s*\(\s*(?=\[)")
ROW_ID = re.compile(rb"[0-9a-f]+:")
SIZED_ROW = re.compile(rb"[TAOoUSsLlGgMmV]([0-9a-f]+),")


def fetch(path: str) -> bytes:
    command = [
        "curl", "-q", "--silent", "--show-error",
        "--connect-timeout", "4", "--max-time", "7",
        "--max-filesize", str(16 * 1024 * 1024),
        "--header", "RSC: 1", "--header", "Accept: text/x-component",
        "--referer", f"{BASE_URL}/",
        "--write-out", "\n%{http_code}\t%{content_type}\t%header{cf-mitigated}\n",
        f"{BASE_URL}{path}?_rsc=values",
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
            if mitigation.strip().lower() == b"challenge" or media == b"text/html":
                raise ValueError(f"{path} — HTTP {status.decode()}, получена HTML-страница или челлендж")
            if status in (b"401", b"403", b"429"):
                raise ValueError(f"{path} — доступ ограничен, HTTP {status.decode()}")
            if result.returncode:
                reason = result.stderr.decode(errors="replace").strip() or f"curl {result.returncode}"
            elif status.startswith(b"5"):
                reason = f"HTTP {status.decode()}"
            elif status != b"200" or media != b"text/x-component":
                raise ValueError(f"{path} — ожидался HTTP 200 text/x-component, получено {metadata!r}")
            elif not body:
                reason = "пустой RSC-ответ"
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
            yield json.loads(line)


def models(payload: bytes):
    if b"self.__next_f.push" in payload:
        text = payload.decode("utf-8")
        chunks = []
        for match in PUSH.finditer(text):
            entry, end = DECODER.raw_decode(text, match.end())
            if text[end:].lstrip().startswith(")") and len(entry) == 2:
                if entry[0] == 1 and isinstance(entry[1], str):
                    chunks.append(entry[1])
        if chunks:
            yield from flight_models("".join(chunks).encode("utf-8"))
            return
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


def field_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def aliases(long_name: str, short_name: str) -> tuple[str, ...]:
    return (
        long_name + "value", "value" + long_name,
        short_name + "value", "value" + short_name,
    )


def form_value(fields: dict, nested: dict, code: str, candidates: tuple[str, ...]):
    return first_number(nested.get(code), *(fields.get(name) for name in candidates))


def pet_forms(fields: dict, nested: dict, base: float | None, amvgg_schema: bool):
    forms = {}
    estimates = []
    for tier, tier_name, tier_factor in TIERS:
        known = {}
        for perk, perk_name, _ in PERKS:
            code = tier + perk or "Normal"
            short = (tier + perk).lower()
            candidates = aliases(tier_name + perk_name, short)
            if perk == "FR":
                candidates += aliases(tier_name + "ridefly", short)
                if amvgg_schema:
                    candidates += (f"{tier_name or 'regular'}value",)
            if amvgg_schema and tier and not perk:
                candidates = (f"np{tier_name}value",)
            known[perk] = base if code == "Normal" else form_value(fields, nested, code, candidates)

        anchors = [code for code in ("", "F", "R", "FR") if known[code] is not None]
        for perk, _, multiplier in PERKS:
            code = tier + perk or "Normal"
            value = known[perk]
            if value is None:
                if anchors:
                    nearest = min(
                        anchors, key=lambda source: (PERK_MASKS[source] ^ PERK_MASKS[perk]).bit_count()
                    )
                    estimate = known[nearest] * (multiplier / PERK_FACTORS[nearest])
                elif tier and forms[perk or "Normal"] is not None:
                    estimate = forms[perk or "Normal"] * tier_factor
                else:
                    estimate = None
                value = first_number(estimate)
                if value is not None:
                    estimates.append(code)
            forms[code] = value
    return {code: round(value, 6) if value is not None else None for code, value in forms.items()}, estimates


def first_text(*values: object) -> str | None:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def normalize(row: dict, category: str) -> dict | None:
    name = first_text(row.get("name"))
    if name is None:
        return None
    fields = {field_key(key): value for key, value in row.items()}
    nested = row.get("forms")
    nested = nested if isinstance(nested, dict) else {}
    # В схеме AMVGG `np` означает No Potion. Без этого префикса
    # regularValue, neonValue и megaValue обозначают варианты Fly + Ride.
    amvgg_schema = category == "pets" and any(
        key in fields for key in ("npregularvalue", "npneonvalue", "npmegavalue")
    )
    regular = None if amvgg_schema else first_number(fields.get("regularvalue"), fields.get("valueregular"))
    base = first_number(
        nested.get("Normal"), fields.get("npregularvalue"), fields.get("value"),
        fields.get("basevalue"), fields.get("normalvalue"), fields.get("valuenormal"), regular,
    )
    item = {
        "name": name,
        "rarity": first_text(fields.get("rarity")),
        "demand": first_text(fields.get("demand"), fields.get("npregulardemand"), fields.get("regulardemand")),
        "price_unit": first_text(fields.get("priceunit"), fields.get("unit")) or "Value",
        "base_value": base,
    }
    if category == "pets":
        forms, estimates = pet_forms(fields, nested, base, amvgg_schema)
        if not any(value is not None for value in forms.values()):
            return None
        item["forms"] = forms
        item["estimated_forms"] = estimates
    elif base is None:
        return None
    return item


def collect(payload: bytes, category: str) -> list[dict]:
    items = {}
    pending = list(reversed(list(models(payload))))
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            for row in node:
                if not isinstance(row, dict) or "name" not in row:
                    continue
                item = normalize(row, category)
                if item is None:
                    continue
                name = item["name"]
                if name in items and items[name] != item:
                    raise ValueError(f"{category} — противоречивые данные для {name!r}")
                items[name] = item
            pending.extend(reversed(node))
        elif isinstance(node, dict):
            pending.extend(reversed(list(node.values())))
    if not items:
        raise ValueError(f"{category} — не найдено предметов с числовыми значениями")
    return list(items.values())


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


def unchanged(output: Path, snapshot: dict) -> bool:
    try:
        previous = json.loads(output.read_bytes())
    except (FileNotFoundError, ValueError):
        return False
    if not isinstance(previous, dict) or not isinstance(previous.get("updated_at"), str):
        return False
    return all(previous.get(key) == value for key, value in snapshot.items() if key != "updated_at")


class ArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        self.print_usage(sys.stdout)
        self.exit(1, f"[ERROR] {message}\n")


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("values.json"))
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    try:
        raw_paths = {}
        if args.raw_dir is not None:
            raw_paths = {category: args.raw_dir / f"{category}.rsc" for category in CATEGORIES}
            if any(path.resolve() == args.output.resolve() for path in raw_paths.values()):
                raise ValueError("--output совпадает с файлом из --raw-dir")
            args.raw_dir.mkdir(parents=True, exist_ok=True)

        categories = {}
        for category, path in CATEGORIES.items():
            print(f"[INFO] Загрузка {category}", flush=True)
            payload = fetch(path)
            if args.debug:
                print(f"[INFO] {category} — первые 2000 символов:\n{payload.decode(errors='replace')[:2000]}",
                      file=sys.stderr)
            if category in raw_paths:
                raw_paths[category].write_bytes(payload)
            categories[category] = collect(payload, category)
            print(f"[INFO] {category} — {len(categories[category])} предметов", flush=True)

        counts = {category: len(items) for category, items in categories.items()}
        total = sum(counts.values())
        if not total or any(not count for count in counts.values()):
            raise ValueError("как минимум одна категория пуста")
        if any(pet["forms"].keys() != FORM_CODES for pet in categories["pets"]):
            raise ValueError("у питомца отсутствуют ключи форм")
        snapshot = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "counts": {**counts, "total": total},
            **categories,
        }
        if unchanged(args.output, snapshot):
            print(f"[INFO] Данные не изменились — {args.output}")
        else:
            write_snapshot(args.output, snapshot)
            print(f"[INFO] Сохранён {args.output} — {total} предметов")
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"[ERROR] {exc}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
