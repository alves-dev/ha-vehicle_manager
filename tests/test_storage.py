from datetime import date, timedelta
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest

INTEGRATION_DIR = Path(__file__).parents[1] / "custom_components/vehicle_manager"
PACKAGE_NAME = "vehicle_manager_storage_test"
package = types.ModuleType(PACKAGE_NAME)
package.__path__ = [str(INTEGRATION_DIR)]
sys.modules[PACKAGE_NAME] = package

for module_name in ("models", "storage"):
    spec = importlib.util.spec_from_file_location(
        f"{PACKAGE_NAME}.{module_name}", INTEGRATION_DIR / f"{module_name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

Repository = sys.modules[f"{PACKAGE_NAME}.storage"].Repository


class MaintenanceStorageTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Repository(Path(self.temp_dir.name) / "vehicle.db")
        self.vehicle_id = self.repo.add_vehicle(
            {"brand": "Test", "model": "Car", "plate": "TST123", "year": date.today().year}
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def save_maintenance(self, **fields):
        self.repo.save_maintenance(
            {"vehicle_id": self.vehicle_id, "type": "Oil change", **fields}
        )
        return self.repo.maintenance()[0]

    def test_new_maintenance_uses_creation_date_and_current_mileage_as_baseline(self):
        self.repo.add_mileage(self.vehicle_id, 90000)
        item = self.save_maintenance(interval_days="180", interval_mileage="10000")

        self.assertEqual(item["next_due_at"], (date.today() + timedelta(days=180)).isoformat())
        self.assertEqual(item["next_due_mileage"], 100000)
        self.assertEqual(item["percentage"], 0)
        self.assertIsNone(item["last_completed_at"])
        self.assertIsNone(item["last_completed_mileage"])

    def test_first_odometer_reading_sets_missing_mileage_baseline(self):
        item = self.save_maintenance(interval_mileage="5000")
        self.assertIsNone(item["next_due_mileage"])

        self.repo.add_mileage(self.vehicle_id, 42000)
        item = self.repo.maintenance()[0]
        self.assertEqual(item["next_due_mileage"], 47000)
        self.assertEqual(item["percentage"], 0)

    def test_edit_recalculates_due_targets_from_existing_baseline(self):
        self.repo.add_mileage(self.vehicle_id, 90000)
        item = self.save_maintenance(interval_days="180", interval_mileage="10000")
        created_date = date.fromisoformat(item["created_at"][:10])

        self.repo.save_maintenance(
            {
                "id": item["id"],
                "vehicle_id": self.vehicle_id,
                "type": "Oil change",
                "interval_days": "90",
                "interval_mileage": "5000",
            }
        )
        updated = self.repo.maintenance()[0]
        self.assertEqual(updated["next_due_at"], (created_date + timedelta(days=90)).isoformat())
        self.assertEqual(updated["next_due_mileage"], 95000)

    def test_marking_complete_starts_the_next_cycle_from_current_values(self):
        self.repo.add_mileage(self.vehicle_id, 90000)
        item = self.save_maintenance(interval_days="180", interval_mileage="10000")
        self.repo.add_mileage(self.vehicle_id, 92000)
        self.repo.complete_maintenance(item["id"])

        completed = self.repo.maintenance()[0]
        self.assertEqual(completed["next_due_at"], (date.today() + timedelta(days=180)).isoformat())
        self.assertEqual(completed["next_due_mileage"], 102000)
        self.assertEqual(completed["last_completed_mileage"], 92000)
        self.assertFalse(completed["required"])

    def test_migration_backfills_baselines_for_existing_uncompleted_maintenance(self):
        self.repo.add_mileage(self.vehicle_id, 90000)
        created = date.today() - timedelta(days=20)
        created_at = f"{created.isoformat()}T12:00:00+00:00"
        with self.repo.connect() as db:
            maintenance_id = db.execute(
                """INSERT INTO maintenance(
                    vehicle_id,type,interval_days,interval_mileage,created_at,updated_at
                ) VALUES(?,?,?,?,?,?)""",
                (self.vehicle_id, "Legacy service", 10, 1000, created_at, created_at),
            ).lastrowid
            db.execute("DELETE FROM schema_version WHERE version=3")

        Repository(Path(self.repo.path))
        migrated = next(item for item in self.repo.maintenance() if item["id"] == maintenance_id)
        self.assertEqual(migrated["next_due_at"], (created + timedelta(days=10)).isoformat())
        self.assertEqual(migrated["next_due_mileage"], 91000)
        self.assertEqual(migrated["percentage"], 100)
        self.assertTrue(migrated["required"])


if __name__ == "__main__":
    unittest.main()
