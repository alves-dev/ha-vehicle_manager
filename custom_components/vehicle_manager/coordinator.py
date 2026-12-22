"""Loads the domain state for entities and panel refreshes."""
import logging
from datetime import UTC, date, datetime

from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN


async def async_setup_coordinator(hass, repo):
    async def update():
        vehicles=await hass.async_add_executor_job(repo.vehicles)
        mileage_history=await hass.async_add_executor_job(repo.mileage_history)
        expense_summaries=await hass.async_add_executor_job(repo.expense_summary_by_vehicle)
        from .models import _subtract_months, annual_mileage, mileage_averages
        analysis_time = datetime.now(UTC)
        expense_start = _subtract_months(analysis_time, 12).date().isoformat()
        expense_totals_12m = await hass.async_add_executor_job(
            repo.expense_totals_since_by_vehicle, expense_start
        )
        for vehicle in vehicles:
            readings = mileage_history.get(vehicle['id'], [])
            vehicle['mileage_averages']=mileage_averages(readings, analysis_time)
            vehicle['annual_mileage']=annual_mileage(readings)
            vehicle['expense_12m'] = {
                'total': expense_totals_12m.get(vehicle['id'], 0),
                'start_date': expense_start,
                'end_date': analysis_time.date().isoformat(),
                'days': (analysis_time.date() - date.fromisoformat(expense_start)).days + 1,
            }
            vehicle['expense_summary']=expense_summaries.get(vehicle['id'], {
                'total': 0, 'tagged_total': 0, 'untagged_total': 0, 'categories': []
            })
        maintenance=await hass.async_add_executor_job(repo.maintenance)
        fuel_prices=await hass.async_add_executor_job(repo.latest_fuel_prices)
        for item in maintenance:
            from .models import maintenance_progress
            vehicle=next((v for v in vehicles if v['id']==item['vehicle_id']),None)
            item['percentage'],item['required']=maintenance_progress(item, vehicle['current_mileage'] if vehicle else None)
        return {'vehicles':vehicles,'maintenance':maintenance,'fuel_prices':fuel_prices}
    coordinator=DataUpdateCoordinator(hass, logging.getLogger(__name__), name=DOMAIN, update_method=update)
    await coordinator.async_config_entry_first_refresh()
    return coordinator
