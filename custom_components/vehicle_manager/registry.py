"""Keep Home Assistant entity/device registry aligned with SQLite vehicles."""
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from .const import DOMAIN

async def async_cleanup_orphan_registry_entries(hass, repo, config_entry_id: str) -> None:
    """Remove per-vehicle entities and devices whose vehicle was physically deleted."""
    active_ids = {
        str(vehicle["id"])
        for vehicle in await hass.async_add_executor_job(repo.vehicles)
    }
    entity_registry = er.async_get(hass)
    orphan_entity_ids = []
    for entity in er.async_entries_for_config_entry(entity_registry, config_entry_id):
        if entity.platform != DOMAIN:
            continue
        unique_id = entity.unique_id
        if not unique_id.startswith("vehicle_"):
            continue
        parts = unique_id.split("_")
        if len(parts) == 3 and parts[1].isdigit() and parts[1] not in active_ids:
            orphan_entity_ids.append(entity.entity_id)
    for entity_id in orphan_entity_ids:
        entity_registry.async_remove(entity_id)

    device_registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(device_registry, config_entry_id):
        stale_vehicle = any(
            identifier_domain == DOMAIN
            and identifier.isdigit()
            and identifier not in active_ids
            for identifier_domain, identifier in device.identifiers
        )
        if stale_vehicle:
            device_registry.async_remove_device(device.id)
