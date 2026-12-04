"""Vehicle Manager integration setup."""
from __future__ import annotations

import logging
from pathlib import Path

import homeassistant.helpers.config_validation as cv
from homeassistant.components import frontend
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .api import VehicleManagerAPI
from .const import (
    BRAND_DIR,
    DATA_DIR,
    DB_FILE,
    DOMAIN,
    FRONTEND_DIR,
    INTEGRATION_VERSION,
    PANEL_URL,
    PLATFORMS,
)
from .coordinator import async_setup_coordinator
from .panel import async_register_panel
from .registry import async_cleanup_orphan_registry_entries
from .storage import Repository

_LOGGER=logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    hass.http.register_view(VehicleManagerAPI)
    await hass.http.async_register_static_paths([
        StaticPathConfig("/vehicle_manager/vehicle-manager-panel.js", str(FRONTEND_DIR / "vehicle-manager-panel.js"), False),
        StaticPathConfig("/vehicle_manager/logo.png", str(BRAND_DIR / "logo.png"), True),
        StaticPathConfig("/vehicle_manager/dark_logo.png", str(BRAND_DIR / "dark_logo.png"), True),
    ])
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    db_path=Path(hass.config.path(DATA_DIR,DB_FILE))
    repo=await hass.async_add_executor_job(Repository,db_path)
    await async_cleanup_orphan_registry_entries(hass,repo,entry.entry_id)
    device_registry = dr.async_get(hass)
    parent_identifier = (DOMAIN, "integration")
    parent_options = {
        "config_entry_id": entry.entry_id,
        "identifiers": {parent_identifier},
        "name": "Vehicle Manager",
        "manufacturer": "Vehicle Manager",
        "model": "Local vehicle data",
        "sw_version": INTEGRATION_VERSION,
    }
    service_entry_type = getattr(getattr(dr, "DeviceEntryType", None), "SERVICE", None)
    if service_entry_type is not None:
        parent_options["entry_type"] = service_entry_type
    parent_device = device_registry.async_get_or_create(**parent_options)
    child_identifier = (DOMAIN, "fuel_prices")
    fuel_price_device_info = dr.ChildDeviceInfo(
        identifiers={child_identifier},
        name="Fuel Prices",
        parent_device_id=parent_device.id,
    )
    coordinator=await async_setup_coordinator(hass,repo)
    hass.data.setdefault(DOMAIN,{})[entry.entry_id]={'repo':repo,'coordinator':coordinator,'entity_callbacks':[],'fuel_price_device_info':fuel_price_device_info}
    hass.data['vehicle_manager_repo']=repo
    hass.data['vehicle_manager_coordinator']=coordinator
    async def update_mileage(call):
        try:
            await hass.async_add_executor_job(repo.add_mileage, call.data['vehicle_id'], call.data['mileage'])
        except ValueError as err:
            from homeassistant.exceptions import HomeAssistantError
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_refresh()
    hass.services.async_register(DOMAIN, 'update_mileage', update_mileage)
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, 'update_mileage'))
    async def record_fuel_price(call):
        try:
            await hass.async_add_executor_job(repo.add_fuel_price, call.data)
        except ValueError as err:
            from homeassistant.exceptions import HomeAssistantError
            raise HomeAssistantError(str(err)) from err
        await coordinator.async_refresh()
    hass.services.async_register(DOMAIN, 'record_fuel_price', record_fuel_price)
    entry.async_on_unload(lambda: hass.services.async_remove(DOMAIN, 'record_fuel_price'))
    await hass.config_entries.async_forward_entry_setups(entry,PLATFORMS)
    await async_register_panel(hass)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload=await hass.config_entries.async_unload_platforms(entry,PLATFORMS)
    if unload:
        hass.data[DOMAIN].pop(entry.entry_id,None)
        hass.data.pop('vehicle_manager_repo',None); hass.data.pop('vehicle_manager_coordinator',None)
        frontend.async_remove_panel(hass, PANEL_URL, warn_if_unknown=False)
    return unload

async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
