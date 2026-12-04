"""Per-vehicle maintenance status binary sensors."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    state=hass.data[DOMAIN][entry.entry_id]; known=set()
    def add_missing():
        items=[]
        for vehicle in state['coordinator'].data['vehicles']:
            if vehicle['id'] not in known:
                known.add(vehicle['id']); items.append(VehicleMaintenanceSensor(state['coordinator'],vehicle['id']))
        if items: async_add_entities(items)
    state.setdefault('entity_callbacks',[]).append(add_missing)
    state['coordinator'].async_add_listener(add_missing); add_missing()

class VehicleMaintenanceSensor(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name=True; _attr_icon='mdi:car-wrench'
    def __init__(self, coordinator, vehicle_id): super().__init__(coordinator); self.vehicle_id=vehicle_id; self._attr_unique_id=f"vehicle_{vehicle_id}_maintenance"
    @property
    def _vehicle(self): return next((v for v in self.coordinator.data['vehicles'] if v['id']==self.vehicle_id),None)
    @property
    def available(self): return self._vehicle is not None
    @property
    def is_on(self): return any(m['vehicle_id']==self.vehicle_id and m['required'] for m in self.coordinator.data['maintenance'])
    @property
    def name(self):
        v=self._vehicle; return f"{v['brand']} {v['model']} Maintenance" if v else "Maintenance"
    @property
    def extra_state_attributes(self):
        entries=[m for m in self.coordinator.data['maintenance'] if m['vehicle_id']==self.vehicle_id]
        return {'maintenance':[{'id':m['id'],'type':m['type'],'percentage':m['percentage'],'required':bool(m['required']),'next_due_at':m['next_due_at'],'next_due_mileage':m['next_due_mileage']} for m in entries], 'required_count':sum(bool(m['required']) for m in entries)}
    @property
    def device_info(self):
        v=self._vehicle; return {'identifiers':{(DOMAIN,str(self.vehicle_id))},'name':f"{v['brand']} {v['model']}" if v else f"Vehicle {self.vehicle_id}"}
