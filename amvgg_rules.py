"""Правила публичного калькулятора AMVGG, проверенные по его клиентскому JS."""

import math
import re
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256

CALCULATOR_ASSET = "static/chunks/app/calculator/page-db4bbc369e72cdeb.js"
DECIMAL_ASSET = "static/chunks/7919-b73c5343db844c93.js"
RULES_ASSET = re.compile(rb"static/chunks/8385-[0-9a-f]+\.js")
FORM_FIELDS = {
    "Normal": "npRegularValue", "R": "rValue", "F": "fValue", "FR": "regularValue",
    "N": "npNeonValue", "NR": "nrValue", "NF": "nfValue", "NFR": "neonValue",
    "M": "npMegaValue", "MR": "mrValue", "MF": "mfValue", "MFR": "megaValue",
}
DERIVED = {
    "Normal": ("FR", "NP"), "R": ("FR", "R"), "F": ("FR", "F"),
    "N": ("NFR", "NNP"), "NR": ("NFR", "NR"), "NF": ("NFR", "NF"),
    "M": ("MFR", "MNP"), "MR": ("MFR", "MR"), "MF": ("MFR", "MF"),
}
MULTIPLIERS = {
    1: ('0.08', '0.5', '0.575', '0.21', '0.575', '0.625', '0.425', '0.6', '0.7'),
    2: ('0.1', '0.525', '0.6', '0.3', '0.6', '0.675', '0.48', '0.625', '0.775'),
    3: ('0.125', '0.575', '0.625', '0.375', '0.65', '0.725', '0.575', '0.675', '0.81'),
    4: ('0.166', '0.625', '0.675', '0.475', '0.725', '0.8', '0.65', '0.75', '0.825'),
    5: ('0.2', '0.675', '0.725', '0.6', '0.8', '0.825', '0.725', '0.8', '0.875'),
    6: ('0.3', '0.7', '0.75', '0.7', '0.825', '0.85', '0.79', '0.85', '0.9'),
    7: ('0.45', '0.725', '0.75', '0.75', '0.875', '0.9', '0.825', '0.875', '0.925'),
    8: ('0.55', '0.75', '0.8', '0.775', '0.9', '0.92', '0.86', '0.91', '0.95'),
    9: ('0.67', '0.81', '0.85', '0.825', '0.92', '0.94', '0.925', '0.95', '0.975'),
    10: ('0.8', '0.9', '0.92', '0.925', '0.96', '0.97', '1.05', '0.98', '0.99'),
    11: ('0.9', '0.95', '0.975', '1', '0.98', '0.985', '1.05', '1', '1'),
    12: ('0.9', '0.95', '0.975', '1.03', '0.98', '0.985', '1.1', '1', '1'),
    19: ('0.79', '0.875', '0.9', '0.92', '0.95', '0.975', '0.975', '0.985', '0.992'),
    20: ('0.79', '0.875', '0.9', '0.92', '0.95', '0.975', '1', '0.985', '0.992'),
    21: ('0.76', '0.86', '0.875', '0.9', '0.93', '0.95', '1', '0.98', '0.99'),
    22: ('0.76', '0.86', '0.875', '0.9', '0.93', '0.95', '0.97', '0.98', '0.99'),
    23: ('0.71', '0.8', '0.85', '0.86', '0.9', '0.93', '0.95', '0.965', '0.985'),
    33: ('0.15', '0.6', '0.65', '0.35', '0.75', '0.8', '0.5', '0.7', '0.8'),
    44: ('0.97', '0.98', '0.985', '1', '1', '1', '1.025', '1', '1'),
    45: ('0.97', '0.98', '0.985', '1', '1', '1', '1', '1', '1'),
    46: ('0.98', '0.985', '0.99', '1', '1', '1', '1', '1', '1'),
    47: ('0.98', '0.985', '0.99', '1', '1', '1', '1.05', '1', '1'),
    48: ('0.985', '0.99', '0.995', '1', '1', '1', '1', '1', '1'),
    49: ('0.985', '0.99', '0.995', '1', '1', '1', '1.05', '1', '1'),
    50: ('0.985', '0.99', '0.995', '1', '1', '1', '1.025', '1', '1'),
    55: ('0.9', '0.95', '0.975', '1', '0.98', '0.985', '1.075', '1', '1'),
    66: ('0.9', '0.95', '0.975', '1', '0.98', '0.985', '1.125', '1', '1'),
    67: ('0.9', '0.95', '0.975', '0.96', '0.98', '0.985', '1.05', '1', '1'),
    68: ('0.9', '0.95', '0.975', '0.96', '0.98', '0.985', '1.025', '1', '1'),
    69: ('0.9', '0.95', '0.975', '0.96', '0.98', '0.985', '1', '1', '1'),
    70: ('0.94', '0.96', '0.98', '0.97', '0.98', '0.99', '1', '1', '1'),
    71: ('0.94', '0.96', '0.98', '0.97', '0.98', '0.99', '1.025', '1', '1'),
    72: ('0.94', '0.96', '0.98', '0.97', '0.98', '0.99', '1.05', '1', '1'),
    73: ('0.94', '0.96', '0.98', '1', '1', '1', '1.05', '1', '1'),
    74: ('0.94', '0.96', '0.98', '1', '1', '1', '1.025', '1', '1'),
    75: ('0.94', '0.96', '0.98', '1', '1', '1', '1', '1', '1'),
    79: ('0.97', '0.98', '0.985', '1', '1', '1', '1.05', '1', '1'),
    81: ('0.98', '0.985', '0.99', '1', '1', '1', '1.025', '1', '1'),
    92: ('0.84', '0.9', '0.92', '0.94', '0.96', '0.975', '0.9825', '0.9875', '0.9925'),
    93: ('0.84', '0.9', '0.92', '0.94', '0.96', '0.975', '1', '0.9875', '0.9925'),
    94: ('0.84', '0.9', '0.92', '0.94', '0.96', '0.975', '1.025', '0.9875', '0.9925'),
    95: ('0.84', '0.9', '0.92', '0.94', '0.96', '0.975', '1.05', '0.9875', '0.9925'),
    96: ('0.84', '0.9', '0.92', '0.95', '0.965', '0.98', '0.987', '0.99', '0.994'),
    97: ('0.84', '0.9', '0.92', '0.95', '0.965', '0.98', '1', '0.99', '0.994'),
    98: ('0.84', '0.9', '0.92', '0.95', '0.965', '0.98', '1.025', '0.99', '0.994'),
    99: ('0.84', '0.9', '0.92', '0.95', '0.965', '0.98', '1.05', '0.99', '0.994'),
    100: ('0.9', '0.95', '0.975', '0.95', '0.965', '0.98', '1', '0.99', '0.994'),
    101: ('0.9', '0.95', '0.975', '0.95', '0.97', '0.98', '0.9825', '0.9875', '0.9925'),
    102: ('0.9', '0.95', '0.975', '0.94', '0.96', '0.975', '1.05', '0.9875', '0.9925'),
    111: ('0.04', '0.5', '0.6', '0.125', '0.6', '0.75', '0.33', '0.65', '0.75'),
    222: ('0.02', '0.45', '0.55', '0.07', '0.5', '0.65', '0.275', '0.55', '0.65'),
    333: ('0.03', '0.5', '0.6', '0.1', '0.55', '0.7', '0.3', '0.6', '0.7'),
}

# Only these four numeric literals may change without reviewing the bundle.
CURRENCY_LITERALS = (
    rb'let r=(\d+(?:\.\d+)?),o=(\.?\d+(?:\.\d+)?),N=\["baseless","frostDragon","ridePotion"\]',
    rb'"ridePotion"===e\?(\d+(?:\.\d+)?):"frostDragon"===e\?o:1',
    rb'R=e=>\{let t=(\d+(?:\.\d+)?)\*e,a=Math\.abs\(t\)',
)
RULES_WITHOUT_RATES = "aba86aca00b48bdd73c3723a95fbbc005e59312403d22e57a3e6cb0881e02b03"


def read_currency(bundle: bytes, source: str) -> dict:
    # Locate the currency module by its semantic anchor. The enclosing webpack
    # chunk may contain unrelated UI modules and can be renamed/repacked freely.
    anchors = list(re.finditer(CURRENCY_LITERALS[0], bundle))
    if len(anchors) != 1:
        raise ValueError("Не удалось однозначно найти модуль валют AMVGG")
    anchor = anchors[0]
    module_end = re.search(rb"\}\},[0-9]+:", bundle[anchor.end():])
    if module_end is None:
        raise ValueError("Не удалось определить границы валютного модуля AMVGG")
    module = bundle[anchor.start():anchor.end() + module_end.start() + 1]

    literals = []
    spans = []
    for pattern in CURRENCY_LITERALS:
        matches = list(re.finditer(pattern, module))
        if len(matches) != 1:
            raise ValueError("Изменилась структура валютного модуля AMVGG")
        match = matches[0]
        literals.extend(float(value) for value in match.groups())
        spans.extend(match.span(group) for group in range(1, match.re.groups + 1))
    for start, end in sorted(spans, reverse=True):
        module = module[:start] + b"<currency-number>" + module[end:]
    if sha256(module).hexdigest() != RULES_WITHOUT_RATES:
        raise ValueError("Изменились формулы валют AMVGG. Нужна повторная сверка.")

    frost_anchor, frost_rate, ride_rate, ride_display_rate = literals
    if ride_rate != ride_display_rate or not all(math.isfinite(rate) and rate > 0 for rate in literals):
        raise ValueError("Валютные коэффициенты AMVGG недопустимы или расходятся")
    return {
        "base": "Baseless",
        "units_per_baseless": {"Baseless": 1, "Ride Potion": ride_rate, "Frost": frost_rate},
        "frost_in_baseless": frost_anchor,
        "source": source,
    }


def ride_potion_value(baseless: float | None, rate: float) -> float | None:
    """Числовой результат функции отображения Ride Pot в AMVGG."""
    if baseless is None:
        return None
    value = rate * baseless
    if 0 < abs(value) < 0.025:
        places = min(6, max(2, math.ceil(-math.log10(abs(value))) + 1))
    else:
        steps = value * 20
        lower = math.floor(steps)
        value = (lower + (steps - lower >= 0.5)) / 20
        places = 2
    # Как JS toFixed: округляется фактическое двоичное число, а не его repr.
    return float(Decimal.from_float(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def ride_potion_calculation_value(baseless: float | None, rate: float) -> float | None:
    """Переводит цену в Ride Pot до округления интерфейса."""
    if baseless is None:
        return None
    return float(Decimal(str(baseless)) * Decimal(str(rate)))


def form_demands(row: dict) -> dict[str, str | None]:
    if row["category"] == 13:
        return {form: row.get(field.replace("Value", "Demand")) for form, field in FORM_FIELDS.items()}
    return {
        form: row.get("neonDemand" if form.startswith("N") and form != "Normal"
                      else "megaDemand" if form.startswith("M") else "regularDemand")
        for form in FORM_FIELDS
    }


def demand_stars(label: str | None) -> int | None:
    if not label:
        return None
    lower = label.lower()
    if "low" in lower:
        return 1
    if "medium" in lower or "decent" in lower:
        return 2
    if "high" in lower or "amazing" in lower:
        return 3
    return 2


def calculator_value(row: dict, form: str) -> tuple[Decimal | None, str, str]:
    """Возвращает значение до форматирования интерфейса и поле-источник."""
    category = row["category"]
    field = FORM_FIELDS[form]
    if category == 13 or form not in DERIVED:
        raw = row.get(field)
        return (Decimal(str(raw)), "source", field) if raw is not None else (None, "unknown", field)

    anchor, coefficient = DERIVED[form]
    field = FORM_FIELDS[anchor]
    raw = row.get(field)
    if raw is None or category not in MULTIPLIERS:
        return None, "unknown", field
    base = Decimal(str(raw))
    coefficients = dict(zip(("NP", "R", "F", "NNP", "NR", "NF", "MNP", "MR", "MF"), MULTIPLIERS[category]))
    factor = Decimal(coefficients[coefficient])
    if category == 11:
        if anchor == "FR" and base > Decimal("0.08"):
            factor = Decimal("0.95" if form == "Normal" else "0.975")
        elif (form in ("NR", "NF") and base > Decimal("0.2")) or (
            form in ("MR", "MF") and base > Decimal("0.9")
        ):
            return base, "calculated", field

    result = base * factor
    places = 3 if anchor == "FR" and base >= Decimal("0.0175") else 5
    limit = 5 if 0 < abs(result) < Decimal("0.001") else 4
    return result.quantize(Decimal(1).scaleb(-min(places, limit)), rounding=ROUND_HALF_UP), "calculated", field
