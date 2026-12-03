"""Constants for Vehicle Manager."""
from pathlib import Path

DOMAIN = "vehicle_manager"
INTEGRATION_NAME = "Vehicle Manager"
INTEGRATION_VERSION = "2026.12.2"
PLATFORMS = ["sensor", "binary_sensor"]
PANEL_URL = "vehicle-manager"
PANEL_TITLE = "Vehicle Manager"
PANEL_ICON = "mdi:car-wrench"
DATA_DIR = "vehicle_manager"
DB_FILE = "vehicle.db"
FRONTEND_DIR = Path(__file__).parent / "frontend"
BRAND_DIR = Path(__file__).parent / "brand"
