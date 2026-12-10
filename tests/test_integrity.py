import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from amvgg_rules import FORM_FIELDS, ride_potion_value
from scraper import check_coverage, cross_check, main, normalize, publication_data, write_snapshot


class IntegrityTests(unittest.TestCase):
    def test_catalog_agrees_on_ids_and_prices(self):
        item = {"id": "food-1", "name": "Apple", "value": "0.002"}
        cross_check("food", [item], {item["id"]: item})
        for catalog in ({}, {"food-1": {**item, "value": "0.003"}}):
            with self.subTest(catalog=catalog), self.assertRaises(ValueError):
                cross_check("food", [item], catalog)

    def test_check_coverage_rejects_lost_id_or_price(self):
        pet = {
            "id": "pet-1", "name": "Cat", "forms": {"Normal": 1},
            "form_sources": {"Normal": {"status": "source"}},
        }
        with self.assertRaises(ValueError):
            check_coverage({"pets": [pet]}, {"pets": [{**pet, "id": "pet-2"}]})
        with self.assertRaises(ValueError):
            check_coverage({"pets": [pet]}, {"pets": [{**pet, "forms": {"Normal": None}}]})

    def test_invalid_price_and_unknown_pet_group(self):
        for value in ("-0.1", "NaN", True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize({"id": "food-1", "name": "Apple", "value": value}, "food", {}, 143)
        with self.assertRaises(ValueError):
            normalize({"id": "pet-1", "name": "Cat", "category": 999}, "pets", {}, 143)

    def test_preserve_unknown_forms(self):
        pet = normalize({
            "id": "pet-1", "name": "Cat", "category": 13,
            "regularValue": "1", "neonValue": None, "megaValue": None,
        }, "pets", {}, 143)
        self.assertEqual(pet["forms"].keys(), FORM_FIELDS.keys())
        self.assertEqual(pet["ride_potion_forms"].keys(), FORM_FIELDS.keys())
        self.assertIsNone(pet["forms"]["Normal"])
        self.assertIsNone(pet["ride_potion_forms"]["Normal"])
        self.assertEqual(pet["ride_potion_forms"]["FR"], 143)

    def test_timestamp_and_reference_changes_are_a_noop(self):
        snapshot = {
            "updated_at": "old", "source": {"rules": "old"},
            "currency": {"source": "old", "units_per_baseless": {"Ride Potion": 143}},
            "pets": [{"forms": {"Normal": 1}, "form_sources": {"Normal": {"updated_at": "old"}}}],
        }
        refreshed = deepcopy(snapshot)
        refreshed["updated_at"] = "new"
        refreshed["source"]["rules"] = "new"
        refreshed["currency"]["source"] = "new"
        refreshed["pets"][0]["form_sources"]["Normal"]["updated_at"] = "new"
        self.assertEqual(publication_data(snapshot), publication_data(refreshed))
        refreshed["currency"]["units_per_baseless"]["Ride Potion"] = 150
        self.assertNotEqual(publication_data(snapshot), publication_data(refreshed))
        refreshed["currency"]["units_per_baseless"]["Ride Potion"] = 143
        refreshed["pets"][0]["forms"]["Normal"] = 2
        self.assertNotEqual(publication_data(snapshot), publication_data(refreshed))

    def test_trade_uses_baseless_total_before_rounding(self):
        individual = ride_potion_value(0.001, 143)
        self.assertEqual(individual, 0.15)
        self.assertEqual(ride_potion_value(0.002, 143), 0.3)
        self.assertEqual(ride_potion_value(0.004, 143), 0.55)

    def test_fire_horse_apple_rounds_only_trade_total(self):
        from decimal import Decimal
        total = sum([Decimal("0.0002")] * 18)
        self.assertEqual(ride_potion_value(float(total), 143), 0.5)
        self.assertEqual(ride_potion_value(0.0002, 143), 0.05)

    def test_explicit_removal_only(self):
        from scraper import CATEGORIES
        previous = {key: [] for key in CATEGORIES}
        current = {key: [] for key in CATEGORIES}
        previous["food"] = [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}]
        current["food"] = [{"id": "b", "name": "B"}]
        check_coverage(previous, current, ["food:a"])
        with self.assertRaises(ValueError):
            check_coverage(previous, current, ["food:b"])

    def test_freshness_metadata_does_not_change_data(self):
        old = {"updated_at": "old", "checked_at": "old", "data_updated_at": "old"}
        new = {"updated_at": "new", "checked_at": "new", "data_updated_at": "old"}
        self.assertEqual(publication_data(old), publication_data(new))

    def test_failed_save_preserves_file_and_cleans_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "values.json"
            original = b'{"healthy": true}\n'
            output.write_bytes(original)
            with self.assertRaises(ValueError):
                write_snapshot(output, {"price": float("nan")})
            self.assertEqual(list(Path(directory).iterdir()), [output])
            self.assertEqual(output.read_bytes(), original)

    def test_failed_scan_preserves_file(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "values.json"
            original = json.dumps({"updated_at": "old"}).encode()
            output.write_bytes(original)
            with patch.object(sys, "argv", ["scraper.py", "--output", str(output)]):
                with patch("scraper.fetch", return_value=b"changed calculator"):
                    self.assertEqual(main(), 1)
            self.assertEqual(output.read_bytes(), original)

class StrictPublicationTests(unittest.TestCase):
    def test_duplicate_keys_and_constants(self):
        from integrity import strict_loads
        for raw in ('{"x":1,"x":1}', '{"x":{"y":1,"y":2}}', '{"x":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                strict_loads(raw)

    def test_metadata_crosscheck(self):
        row = {"id": "1", "name": "A", "value": 1, "demand": "Low"}
        for patch in ({"name": "B"}, {"demand": "High"}):
            with self.assertRaises(ValueError):
                cross_check("food", [row], {"1": {**row, **patch}})

    def test_anomaly_detection(self):
        from integrity import anomalies
        old = {"food": [{"id": "1", "base_value": 1}]}
        for value, expected in ((6, True), (2, False), (0, True)):
            new = {"food": [{"id": "1", "base_value": value}]}
            self.assertEqual(bool(anomalies(old, new, ["food"])), expected)

class CurrencyAndTimeTests(unittest.TestCase):
    def test_rate_only(self):
        from integrity import rate_changed
        self.assertTrue(rate_changed({"units_per_baseless": {"Ride Potion": 143}},
                                     {"units_per_baseless": {"Ride Potion": 144}}))
        self.assertFalse(rate_changed(None, {"units_per_baseless": {"Ride Potion": 144}}))

    def test_mass_shift(self):
        from integrity import anomalies
        old = {"food": [{"id": str(i), "base_value": 1} for i in range(30)]}
        new = {"food": [{"id": str(i), "base_value": 1.2} for i in range(30)]}
        self.assertEqual(len(anomalies(old, new, ["food"])), 30)

    def test_time_order_and_rollback(self):
        from integrity import validate_times
        stamp = "2026-01-02T00:00:00+00:00"
        data = {"updated_at": stamp, "checked_at": stamp, "data_updated_at": stamp}
        self.assertTrue(validate_times(data))
        with self.assertRaises(ValueError):
            validate_times({**data, "data_updated_at": "2026-01-03T00:00:00+00:00"})
        with self.assertRaises(ValueError):
            validate_times(data, {"updated_at": "2026-01-03T00:00:00+00:00"})
        with self.assertRaises(ValueError):
            validate_times({key: "2099-01-01T00:00:00+00:00" for key in data})

class CategoryAndClockTests(unittest.TestCase):
    def test_category_cluster(self):
        from integrity import anomalies
        old = {"food": [{"id": str(i), "base_value": 1} for i in range(10)],
               "pets": [{"id": "p"+str(i), "base_value": 1} for i in range(100)]}
        new = {**old, "food": [{"id": str(i), "base_value": 1.2 if i < 3 else 1} for i in range(10)]}
        self.assertEqual(len(anomalies(old, new, ["food", "pets"])), 3)

    def test_120_seconds_clock_skew(self):
        from datetime import datetime, timezone, timedelta
        from integrity import validate_times
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        stamp = (now + timedelta(seconds=121)).isoformat()
        with self.assertRaises(ValueError):
            validate_times({key: stamp for key in ("updated_at", "checked_at", "data_updated_at")}, now=now)
