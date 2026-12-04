# Changelog

All user-relevant changes are documented in this file.

## [2026.12.6] - 2026-12-04

### Added

- Added a daily vehicle cost sensor that combines recorded expenses over the last 12 months with estimated daily gasoline cost.

## [2026.12.5] - 2026-12-04

### Added

- Added estimated daily gasoline cost and 12-month cost-per-kilometer sensors, with calculation details and data coverage in their attributes.
- Expanded the vehicle expenses sensor with yearly totals and category-by-year data for dashboard visualizations.

### Changed

- Renamed the expense sensor to `Expenses` while preserving its entity identity.

## [2026.12.4] - 2026-12-03

### Added

- Added gasoline and ethanol price history, a service to record prices, and integration-wide latest-price sensors grouped under a Fuel Prices child device.

### Changed

- Raised the minimum supported runtime to Home Assistant 2026.9 and Python 3.14.2 for native child-device support.

## [2026.12.3] - 2026-12-03

### Added

- Added a maintenance history that records each completed reminder and supports manual entries with vehicle, name, date, description, and optional mileage.
- Existing reminders import their latest known completion into the new history during migration.

## [2026.12.2] - 2026-12-03

### Added

- Added an `Untagged` filter to expense history, compatible with year filtering.

## [2026.12.1] - 2026-12-03

### Changed

- Added an all-years option to expense history, including when filtering by tag.
- Replaced expense editing dialogs with an inline card form and aligned tag checkboxes with their labels.
- Expense date fields now use the explicit `YYYY-MM-DD` format.

## [2026.12.0] - 2026-12-02

### Added

- Added vehicle, mileage, maintenance, expense, and tag management with Home Assistant entities and an authenticated panel.
- Added optional city and highway fuel economy in km/L, with a backward-compatible SQLite migration.
- Refreshed the panel with English labels, responsive styling, theme-aware branding, and integration version.
- Added separate city/highway fuel economy entities and weekly, monthly, and daily mileage average sensors with analysis dates.
- Added estimated city fuel use per day, week, and month, annual mileage history, and expense totals by category.
- Simplified vehicle cards to edit/delete actions and replaced per-field edit dialogs with an inline form.
- Maintenance schedules now start from the creation date and current odometer, existing incomplete schedules are backfilled, and maintenance editing uses an inline card form.
- Maintenance interval errors are validated in the form, and stale success notices are cleared after failed saves.
- Backdated odometer readings are rejected using UTC timestamp ordering, and deleted vehicles' extended sensor IDs are cleaned from the HA registry.
- Mileage averages report inconsistent historical odometer sequences instead of publishing misleading values.
