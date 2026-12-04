"""Vehicle odometer, fuel economy, and distance-rate sensors."""
from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfLength
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN

METRICS = {
    "mileage": ("Mileage", UnitOfLength.KILOMETERS, "mdi:counter"),
    "city_efficiency_km_l": ("City Fuel Economy", "km/L", "mdi:city-variant-outline"),
    "highway_efficiency_km_l": ("Highway Fuel Economy", "km/L", "mdi:highway"),
    "weekly_average": ("Average Distance per Week", "km/week", "mdi:calendar-week"),
    "monthly_average": ("Average Distance per Month", "km/month", "mdi:calendar-month"),
    "daily_average": ("Average Distance per Day", "km/day", "mdi:calendar-today"),
    "daily_city_fuel": ("Estimated City Fuel per Day", "L/day", "mdi:gas-station"),
    "weekly_city_fuel": ("Estimated City Fuel per Week", "L/week", "mdi:gas-station"),
    "monthly_city_fuel": ("Estimated City Fuel per Month", "L/month", "mdi:gas-station"),
    "annual_mileage": ("Annual Mileage", "km", "mdi:chart-bar"),
    "expenses_by_tag": ("Expenses", "BRL", "mdi:chart-donut-variant"),
    "estimated_daily_fuel_cost": ("Estimated Daily Fuel Cost", "BRL/day", "mdi:cash-clock"),
    "daily_vehicle_cost": ("Daily Vehicle Cost", "BRL/day", "mdi:cash-sync"),
    "cost_per_km_12m": ("Cost per Kilometer", "BRL/km", "mdi:cash-multiple"),
}


async def async_setup_entry(hass, entry, async_add_entities):
    state = hass.data[DOMAIN][entry.entry_id]
    known = set()
    async_add_entities([
        FuelPriceSensor(state["coordinator"], fuel_type, state["fuel_price_device_info"])
        for fuel_type in ("gasoline", "ethanol")
    ])

    def add_missing():
        entities = []
        for vehicle in state["coordinator"].data["vehicles"]:
            if vehicle["id"] not in known:
                known.add(vehicle["id"])
                entities.extend(
                    VehicleMetricSensor(state["coordinator"], vehicle["id"], metric)
                    for metric in METRICS
                )
        if entities:
            async_add_entities(entities)

    state.setdefault("entity_callbacks", []).append(add_missing)
    state["coordinator"].async_add_listener(add_missing)
    add_missing()


class VehicleMetricSensor(CoordinatorEntity, SensorEntity):
    """Expose one metric for a vehicle."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, vehicle_id, metric):
        super().__init__(coordinator)
        self.vehicle_id = vehicle_id
        self.metric = metric
        label, unit, icon = METRICS[metric]
        self.label = label
        self._attr_unique_id = f"vehicle_{vehicle_id}_{metric}"
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        if metric == "expenses_by_tag":
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_state_class = SensorStateClass.TOTAL
        elif metric in ("estimated_daily_fuel_cost", "daily_vehicle_cost", "cost_per_km_12m"):
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif metric not in ("mileage", "city_efficiency_km_l", "highway_efficiency_km_l"):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def _vehicle(self):
        return next(
            (v for v in self.coordinator.data["vehicles"] if v["id"] == self.vehicle_id),
            None,
        )

    @property
    def available(self):
        return self._vehicle is not None

    @property
    def native_value(self):
        vehicle = self._vehicle
        if not vehicle:
            return None
        if self.metric == "mileage":
            return vehicle["current_mileage"]
        if self.metric in ("city_efficiency_km_l", "highway_efficiency_km_l"):
            return vehicle.get(self.metric)
        if self.metric == "annual_mileage":
            current_year = date.today().year
            current = next(
                (item for item in vehicle.get("annual_mileage", []) if item["year"] == current_year),
                None,
            )
            return current["km"] if current else None
        if self.metric == "expenses_by_tag":
            return vehicle.get("expense_summary", {}).get("total", 0)
        if self.metric == "estimated_daily_fuel_cost":
            daily = vehicle.get("mileage_averages", {}).get("daily", {})
            efficiency = vehicle.get("city_efficiency_km_l")
            gasoline = self.coordinator.data.get("fuel_prices", {}).get("gasoline")
            if daily.get("value") is None or not efficiency or not gasoline:
                return None
            return round(daily["value"] / efficiency * gasoline["price"], 2)
        if self.metric == "daily_vehicle_cost":
            daily = vehicle.get("mileage_averages", {}).get("daily", {})
            efficiency = vehicle.get("city_efficiency_km_l")
            gasoline = self.coordinator.data.get("fuel_prices", {}).get("gasoline")
            expense = vehicle.get("expense_12m", {})
            days = expense.get("days", 0)
            if daily.get("value") is None or not efficiency or not gasoline or days <= 0:
                return None
            recorded_expense_per_day = expense.get("total", 0) / days
            estimated_gasoline_per_day = daily["value"] / efficiency * gasoline["price"]
            return round(recorded_expense_per_day + estimated_gasoline_per_day, 2)
        if self.metric == "cost_per_km_12m":
            monthly = vehicle.get("mileage_averages", {}).get("monthly", {})
            days = monthly.get("days_covered", 0)
            monthly_rate = monthly.get("value")
            expense_total = vehicle.get("expense_12m", {}).get("total", 0)
            distance = monthly_rate * days / 30.436875 if monthly_rate is not None else 0
            if distance <= 0:
                return None
            return round(expense_total / distance, 4)
        if self.metric.endswith("_city_fuel"):
            period = self.metric.removesuffix("_city_fuel")
            distance = vehicle.get("mileage_averages", {}).get(period)
            efficiency = vehicle.get("city_efficiency_km_l")
            if not distance or distance.get("value") is None or not efficiency:
                return None
            return round(distance["value"] / efficiency, 2)
        key = self.metric.removesuffix("_average")
        result = vehicle.get("mileage_averages", {}).get(key)
        return result["value"] if result and result["value"] is not None else None

    @property
    def name(self):
        return self.label

    @property
    def extra_state_attributes(self):
        vehicle = self._vehicle
        if not vehicle:
            return {}
        if self.metric == "mileage":
            fields = ("id", "brand", "model", "plate", "year", "last_recorded_at", "reading_count")
            attributes = {key: vehicle[key] for key in fields if key in vehicle and vehicle[key] is not None}
            if vehicle.get("fipe_code"):
                attributes["fipe_code"] = vehicle["fipe_code"]
            return attributes
        if self.metric in ("city_efficiency_km_l", "highway_efficiency_km_l"):
            return {}
        if self.metric == "annual_mileage":
            return {"mileage_by_year": vehicle.get("annual_mileage", [])}
        if self.metric == "expenses_by_tag":
            summary = vehicle.get("expense_summary", {})
            return {
                "categories": summary.get("categories", []),
                "years": summary.get("years", []),
                "expenses_by_year": summary.get("expenses_by_year", []),
                "categories_by_year": summary.get("categories_by_year", []),
                "tagged_total": summary.get("tagged_total", 0),
                "untagged_total": summary.get("untagged_total", 0),
                "untagged_by_year": summary.get("untagged_by_year", []),
                "percentage_basis": "sum_of_tag_totals",
            }
        if self.metric == "estimated_daily_fuel_cost":
            daily = vehicle.get("mileage_averages", {}).get("daily", {})
            gasoline = self.coordinator.data.get("fuel_prices", {}).get("gasoline")
            return {
                "calculation": "average daily distance / city fuel economy * latest gasoline price",
                "explanation": "Estimated daily fuel cost uses the vehicle's average kilometers per day, its registered city fuel economy in km/L, and the latest gasoline price.",
                "city_efficiency_km_l": vehicle.get("city_efficiency_km_l"),
                "average_km_per_day": daily.get("value"),
                "average_analysis_start_date": daily.get("analysis_start_date"),
                "average_analysis_end_date": daily.get("analysis_end_date"),
                "average_data_start_date": daily.get("data_start_date"),
                "average_data_end_date": daily.get("data_end_date"),
                "gasoline_price_brl_per_liter": gasoline.get("price") if gasoline else None,
                "gasoline_price_recorded_at": gasoline.get("recorded_at") if gasoline else None,
                "status": "available" if daily.get("value") is not None and vehicle.get("city_efficiency_km_l") and gasoline else "Missing daily mileage, city fuel economy, or gasoline price",
            }
        if self.metric == "daily_vehicle_cost":
            daily = vehicle.get("mileage_averages", {}).get("daily", {})
            gasoline = self.coordinator.data.get("fuel_prices", {}).get("gasoline")
            expense = vehicle.get("expense_12m", {})
            efficiency = vehicle.get("city_efficiency_km_l")
            days = expense.get("days", 0)
            gasoline_cost = (
                daily["value"] / efficiency * gasoline["price"]
                if daily.get("value") is not None and efficiency and gasoline else None
            )
            return {
                "calculation": "recorded expenses in the last 12 months / days in period + estimated daily gasoline cost",
                "explanation": "Daily vehicle cost combines the average daily cost of recorded expenses over the last 12 months with estimated gasoline cost. Gasoline is added separately because fuel purchases are not recorded as expenses.",
                "recorded_expenses_brl": expense.get("total", 0),
                "expense_period_days": days,
                "recorded_expenses_per_day_brl": round(expense.get("total", 0) / days, 2) if days > 0 else None,
                "estimated_gasoline_cost_per_day_brl": round(gasoline_cost, 2) if gasoline_cost is not None else None,
                "average_km_per_day": daily.get("value"),
                "city_efficiency_km_l": efficiency,
                "gasoline_price_brl_per_liter": gasoline.get("price") if gasoline else None,
                "gasoline_price_recorded_at": gasoline.get("recorded_at") if gasoline else None,
                "period_start_date": expense.get("start_date"),
                "period_end_date": expense.get("end_date"),
                "status": "available" if gasoline_cost is not None and days > 0 else "Missing daily mileage, city fuel economy, gasoline price, or expense period",
            }
        if self.metric == "cost_per_km_12m":
            monthly = vehicle.get("mileage_averages", {}).get("monthly", {})
            expense = vehicle.get("expense_12m", {})
            days = monthly.get("days_covered", 0)
            rate = monthly.get("value")
            return {
                "calculation": "actual expenses in the last 12 months / odometer distance covered in the same rolling window",
                "explanation": "Cost per kilometer is the vehicle's recorded expenses from the last 12 months divided by kilometers calculated from odometer readings over the rolling 12-month window.",
                "actual_expenses_brl": expense.get("total", 0),
                "distance_km": round(rate * days / 30.436875, 2) if rate is not None else None,
                "period_start_date": expense.get("start_date"),
                "period_end_date": expense.get("end_date"),
                "odometer_data_start_date": monthly.get("data_start_date"),
                "odometer_data_end_date": monthly.get("data_end_date"),
                "odometer_days_covered": days,
                "status": (
                    "available" if rate is not None and rate * days > 0
                    else "No odometer distance in the 12-month window" if rate is not None
                    else monthly.get("status", "Insufficient odometer history")
                ),
            }
        if self.metric.endswith("_city_fuel"):
            period = self.metric.removesuffix("_city_fuel")
            result = vehicle.get("mileage_averages", {}).get(period)
            attributes = {"city_efficiency_km_l": vehicle.get("city_efficiency_km_l")}
            if result:
                attributes.update({key: value for key, value in result.items() if key != "value"})
            else:
                attributes["status"] = "Insufficient odometer history"
            return attributes
        key = self.metric.removesuffix("_average")
        result = vehicle.get("mileage_averages", {}).get(key)
        if not result:
            return {"status": "Insufficient odometer history"}
        return {key: value for key, value in result.items() if key != "value"}

    @property
    def device_info(self):
        vehicle = self._vehicle
        return {
            "identifiers": {(DOMAIN, str(self.vehicle_id))},
            "name": f"{vehicle['brand']} {vehicle['model']}" if vehicle else f"Vehicle {self.vehicle_id}",
            "manufacturer": vehicle["brand"] if vehicle else None,
            "model": vehicle["model"] if vehicle else None,
        }


class FuelPriceSensor(CoordinatorEntity, SensorEntity):
    """Expose the latest integration-wide price for one fuel type."""

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = "BRL/L"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:gas-station"

    def __init__(self, coordinator, fuel_type, device_info):
        super().__init__(coordinator)
        self.fuel_type = fuel_type
        self._attr_device_info = device_info
        self._attr_unique_id = f"fuel_price_{fuel_type}"
        self._attr_name = "Gasoline Price" if fuel_type == "gasoline" else "Ethanol Price"

    @property
    def native_value(self):
        latest = self.coordinator.data["fuel_prices"].get(self.fuel_type)
        return latest["price"] if latest else None

    @property
    def extra_state_attributes(self):
        latest = self.coordinator.data["fuel_prices"].get(self.fuel_type)
        if not latest:
            return {}
        return {
            "recorded_at": latest["recorded_at"],
            "source": latest["source"],
        }
