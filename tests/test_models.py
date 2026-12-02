import importlib.util
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "vehicle_manager_models",
    Path(__file__).parents[1] / "custom_components/vehicle_manager/models.py",
)
MODELS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODELS)


class DomainTests(unittest.TestCase):
    def test_vehicle_id_parser_supports_metric_unique_id_suffixes(self):
        self.assertEqual(MODELS.vehicle_id_from_unique_id("vehicle_42_city_efficiency_km_l"), 42)
        self.assertEqual(MODELS.vehicle_id_from_unique_id("vehicle_7_maintenance"), 7)
        self.assertIsNone(MODELS.vehicle_id_from_unique_id("maintenance_7"))
        self.assertIsNone(MODELS.vehicle_id_from_unique_id("vehicle_x_mileage"))

    def test_mileage_only_maintenance_progress(self):
        item = {"interval_mileage": 10000, "last_completed_mileage": 5000}
        self.assertEqual(MODELS.maintenance_progress(item, 7500), (25.0, False))
        self.assertEqual(MODELS.maintenance_progress(item, 15000), (100.0, True))

    def test_date_maintenance_due(self):
        start = (date.today() - timedelta(days=100)).isoformat()
        item = {
            "interval_days": 90,
            "last_completed_at": start,
            "next_due_at": (date.today() - timedelta(days=10)).isoformat(),
        }
        percentage, required = MODELS.maintenance_progress(item, None)
        self.assertEqual(percentage, 100)
        self.assertTrue(required)

    def test_expense_rejects_future_date_and_nonpositive_amount(self):
        with self.assertRaises(ValueError):
            MODELS.validate_expense(
                "10", (date.today() + timedelta(days=1)).isoformat(), "IPVA", None
            )
        with self.assertRaises(ValueError):
            MODELS.validate_expense("0", date.today().isoformat(), "IPVA", None)

    def test_expense_validates_url_and_rounds_brl(self):
        value, _, description, url = MODELS.validate_expense(
            "10.128", date.today().isoformat(), " Revisão ", "https://example.com/x"
        )
        self.assertEqual(str(value), "10.13")
        self.assertEqual(description, "Revisão")
        self.assertEqual(url, "https://example.com/x")

    def test_optional_city_and_highway_efficiency(self):
        self.assertIsNone(MODELS.validate_efficiency(None, "City fuel economy"))
        self.assertEqual(MODELS.validate_efficiency("12.345", "City fuel economy"), 12.35)
        for invalid in ("0", "-1", "not-a-number"):
            with self.assertRaises(ValueError):
                MODELS.validate_efficiency(invalid, "Highway fuel economy")

    def test_mileage_averages_use_their_requested_windows_and_dates(self):
        as_of = datetime.fromisoformat("2025-07-15T00:00:00+00:00")
        readings = [
            {"recorded_at": "2024-07-15T00:00:00+00:00", "mileage": 10000},
            {"recorded_at": "2025-01-15T00:00:00+00:00", "mileage": 13000},
            {"recorded_at": "2025-04-15T00:00:00+00:00", "mileage": 14500},
            {"recorded_at": "2025-07-15T00:00:00+00:00", "mileage": 16000},
        ]
        result = MODELS.mileage_averages(readings, as_of)
        self.assertAlmostEqual(result["weekly"]["value"], 3000 / 181 * 7, places=2)
        self.assertAlmostEqual(result["monthly"]["value"], 6000 / 365 * 30.436875, places=2)
        self.assertAlmostEqual(result["daily"]["value"], 1500 / 91, places=2)
        self.assertEqual(result["weekly"]["analysis_start_date"], "2025-01-15")
        self.assertEqual(result["weekly"]["analysis_end_date"], "2025-07-15")

    def test_mileage_average_without_history_still_reports_analysis_dates(self):
        as_of = datetime.fromisoformat("2025-07-15T00:00:00+00:00")
        result = MODELS.mileage_averages([], as_of)["weekly"]
        self.assertIsNone(result["value"])
        self.assertEqual(result["analysis_date"], "2025-07-15T00:00:00+00:00")
        self.assertEqual(result["analysis_start_date"], "2025-01-15")
        self.assertEqual(result["status"], "Insufficient odometer history")

    def test_mileage_average_flags_a_regression_inside_the_analysis_window(self):
        as_of = datetime.fromisoformat("2025-07-15T00:00:00+00:00")
        readings = [
            {"recorded_at": "2025-06-20T00:00:00+00:00", "mileage": 109},
            {"recorded_at": "2025-07-01T00:00:00+00:00", "mileage": 100},
            {"recorded_at": "2025-07-15T00:00:00+00:00", "mileage": 111},
        ]
        result = MODELS.mileage_averages(readings, as_of)["daily"]
        self.assertIsNone(result["value"])
        self.assertEqual(result["status"], "Inconsistent odometer history")
