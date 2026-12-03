"""Authenticated HTTP API used by the custom panel."""
from __future__ import annotations

import sqlite3

from homeassistant.components.http import HomeAssistantView

from .registry import async_cleanup_orphan_registry_entries


class VehicleManagerAPI(HomeAssistantView):
    url = "/api/vehicle_manager/{resource}"
    name = "api:vehicle_manager"
    requires_auth = True

    async def get(self, request, resource):
        repo=request.app["hass"].data["vehicle_manager_repo"]
        query=request.query
        if resource == "vehicles": return self.json({'items': await request.app['hass'].async_add_executor_job(repo.vehicles)})
        if resource == "maintenance": return self.json({'items': await request.app['hass'].async_add_executor_job(repo.maintenance)})
        if resource == "maintenance_history": return self.json({'items': await request.app['hass'].async_add_executor_job(repo.maintenance_history)})
        if resource == "tags": return self.json({'items': await request.app['hass'].async_add_executor_job(repo.tags)})
        if resource == "mileage":
            try:
                vehicle_id = int(query.get('vehicle_id', 0))
                if not vehicle_id:
                    raise ValueError("Select a vehicle to view mileage history.")
                items = await request.app['hass'].async_add_executor_job(repo.mileage_readings, vehicle_id)
                return self.json({'items': items})
            except (ValueError, TypeError) as err:
                return self.json_message(str(err), status_code=400)
        if resource == "expenses":
            tag_filter = query.get('tag_id')
            if tag_filter and tag_filter != 'untagged':
                tag_filter = int(tag_filter)
            return self.json(await request.app['hass'].async_add_executor_job(repo.expenses, query.get('year'), query.get('page',1), int(query['vehicle_id']) if query.get('vehicle_id') else None, tag_filter))
        if resource == "years":
            rows=await request.app['hass'].async_add_executor_job(repo.all,"SELECT DISTINCT substr(expense_date,1,4) year FROM expenses ORDER BY year DESC")
            return self.json({'items':[int(x['year']) for x in rows]})
        return self.json_message("Resource not found.", status_code=404)

    async def post(self, request, resource):
        hass=request.app['hass']; repo=hass.data['vehicle_manager_repo']
        try:
            data=await request.json()
            operation=data.pop('operation', 'save')
            vid=int(data.get('id') or data.get('vehicle_id') or 0)
            if resource=='vehicles':
                if operation=='delete':
                    await hass.async_add_executor_job(repo.delete_vehicle,vid,data.get('confirm',''))

                elif data.get('id'): await hass.async_add_executor_job(repo.update_vehicle,vid,data)
                else: await hass.async_add_executor_job(repo.add_vehicle,data)
            elif resource=='mileage':
                if operation == 'delete_latest':
                    await hass.async_add_executor_job(repo.delete_latest_mileage, int(data.get('vehicle_id') or vid))
                else:
                    await hass.async_add_executor_job(repo.add_mileage,vid,data.get('mileage'))
            elif resource=='maintenance':
                if operation=='complete': await hass.async_add_executor_job(repo.complete_maintenance,vid)
                else: await hass.async_add_executor_job(repo.save_maintenance,data)
            elif resource=='maintenance_history':
                await hass.async_add_executor_job(repo.save_maintenance_history,data)
            elif resource=='tags':
                if operation=='delete': await hass.async_add_executor_job(repo.delete_tag,vid)
                else: await hass.async_add_executor_job(repo.save_tag,data)
            elif resource=='expenses':
                if operation=='delete': await hass.async_add_executor_job(repo.delete_expense,vid)
                else: await hass.async_add_executor_job(repo.save_expense,data)
            else: return self.json_message("Resource not found.",status_code=404)
            await hass.data['vehicle_manager_coordinator'].async_refresh()
            if resource == 'vehicles' and operation == 'delete':
                await async_cleanup_orphan_registry_entries(
                    hass, repo, next(iter(hass.data["vehicle_manager"]))
                )
            return self.json({'success':True})
        except (ValueError, KeyError, TypeError, sqlite3.IntegrityError) as err:
            message = "A tag with this name already exists." if isinstance(err, sqlite3.IntegrityError) else str(err)
            return self.json_message(message, status_code=400)
