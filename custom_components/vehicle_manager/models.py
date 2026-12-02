"""Domain calculations and validation helpers."""
from __future__ import annotations
import calendar
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from urllib.parse import urlparse


def clean_text(value, field, required=True):
    value = (value or "").strip()
    if required and not value:
        raise ValueError(f"{field} is required.")
    return value or None


def vehicle_id_from_unique_id(unique_id):
    """Extract the stable vehicle id from any per-vehicle entity unique id."""
    prefix = "vehicle_"
    if not isinstance(unique_id, str) or not unique_id.startswith(prefix):
        return None
    vehicle_id, separator, _suffix = unique_id[len(prefix):].partition("_")
    if not separator or not vehicle_id.isdecimal():
        return None
    return int(vehicle_id)


def validate_year(value):
    try: year = int(value)
    except (TypeError, ValueError) as err: raise ValueError("Enter a valid vehicle year.") from err
    if year < 1886 or year > date.today().year + 2: raise ValueError("Vehicle year is outside the supported range.")
    return year


def validate_efficiency(value, field):
    """Validate optional fuel economy in kilometers per liter."""
    if value in (None, ""):
        return None
    try:
        efficiency = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as err:
        raise ValueError(f"{field} must be a number greater than zero (km/L).") from err
    if not efficiency.is_finite() or efficiency <= 0:
        raise ValueError(f"{field} must be greater than zero (km/L).")
    return float(efficiency.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _subtract_months(value, months):
    month_index = value.year * 12 + value.month - 1 - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def mileage_average(readings, months, multiplier, as_of=None):
    """Estimate distance rate from odometer readings in a rolling calendar window."""
    as_of = as_of or datetime.now(timezone.utc)
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    as_of = as_of.astimezone(timezone.utc)
    window_start = _subtract_months(as_of, months)
    result = {
        "value": None,
        "analysis_start_date": window_start.date().isoformat(),
        "analysis_end_date": as_of.date().isoformat(),
        "analysis_date": as_of.isoformat(),
        "data_start_date": None,
        "data_end_date": None,
        "days_covered": 0,
        "window_months": months,
        "status": "Insufficient odometer history",
    }
    points = []
    for item in readings:
        try:
            recorded = datetime.fromisoformat(item["recorded_at"])
        except (KeyError, TypeError, ValueError):
            continue
        if recorded.tzinfo is None:
            recorded = recorded.replace(tzinfo=timezone.utc)
        recorded = recorded.astimezone(timezone.utc)
        if recorded <= as_of:
            points.append((recorded, int(item["mileage"])))
    points.sort(key=lambda point: point[0])
    if len(points) < 2:
        if points:
            result["data_start_date"] = points[0][0].date().isoformat()
            result["data_end_date"] = points[-1][0].date().isoformat()
        return result

    before = next((point for point in reversed(points) if point[0] <= window_start), None)
    after = next((point for point in points if point[0] >= window_start), None)
    end_time, end_mileage = points[-1]
    window_points = ([before] if before else []) + [point for point in points if point[0] > window_start]
    if any(later[1] < earlier[1] for earlier, later in zip(window_points, window_points[1:])):
        if window_points:
            result["data_start_date"] = window_points[0][0].date().isoformat()
            result["data_end_date"] = window_points[-1][0].date().isoformat()
            result["days_covered"] = round(
                (window_points[-1][0] - window_points[0][0]).total_seconds() / 86400, 2
            )
        result["status"] = "Inconsistent odometer history"
        return result
    if before and after and after[0] > before[0]:
        fraction = (window_start - before[0]).total_seconds() / (after[0] - before[0]).total_seconds()
        start_mileage = before[1] + (after[1] - before[1]) * fraction
        start_time = window_start
    elif after:
        start_time, start_mileage = after
    else:
        result["data_start_date"] = points[0][0].date().isoformat()
        result["data_end_date"] = end_time.date().isoformat()
        return result
    elapsed_days = (end_time - start_time).total_seconds() / 86400
    if elapsed_days <= 0 or end_time <= start_time:
        result["data_start_date"] = start_time.date().isoformat()
        result["data_end_date"] = end_time.date().isoformat()
        return result
    distance = end_mileage - start_mileage
    if distance < 0:
        result["data_start_date"] = start_time.date().isoformat()
        result["data_end_date"] = end_time.date().isoformat()
        return result
    result.update(
        value=round(distance / elapsed_days * multiplier, 2),
        data_start_date=start_time.date().isoformat(),
        data_end_date=end_time.date().isoformat(),
        days_covered=round(elapsed_days, 2),
        status="available",
    )
    return result


def mileage_averages(readings, as_of=None):
    """Return weekly/6-month, monthly/12-month, and daily/3-month averages."""
    return {
        "weekly": mileage_average(readings, 6, 7, as_of),
        "monthly": mileage_average(readings, 12, 30.436875, as_of),
        "daily": mileage_average(readings, 3, 1, as_of),
    }


def annual_mileage(readings, as_of=None):
    """Estimate distance driven in each calendar year from odometer readings."""
    as_of = as_of or datetime.now(timezone.utc)
    if as_of.tzinfo is None:
        as_of = as_of.replace(tzinfo=timezone.utc)
    as_of = as_of.astimezone(timezone.utc)
    points = []
    for item in readings:
        try:
            recorded = datetime.fromisoformat(item["recorded_at"])
            mileage = float(item["mileage"])
        except (KeyError, TypeError, ValueError):
            continue
        if recorded.tzinfo is None:
            recorded = recorded.replace(tzinfo=timezone.utc)
        recorded = recorded.astimezone(timezone.utc)
        if recorded <= as_of:
            points.append((recorded, mileage))
    points.sort(key=lambda point: point[0])
    if len(points) < 2 or any(b[1] < a[1] for a, b in zip(points, points[1:])):
        return []

    first_time, last_time = points[0][0], points[-1][0]

    def at(instant):
        before = next((point for point in reversed(points) if point[0] <= instant), None)
        after = next((point for point in points if point[0] >= instant), None)
        if before and after:
            if before[0] == after[0]:
                return before[1]
            fraction = (instant - before[0]).total_seconds() / (after[0] - before[0]).total_seconds()
            return before[1] + (after[1] - before[1]) * fraction
        return before[1] if before else after[1] if after else None

    result = []
    for year in range(first_time.year, as_of.year + 1):
        year_start = datetime(year, 1, 1, tzinfo=timezone.utc)
        year_end = min(datetime(year + 1, 1, 1, tzinfo=timezone.utc), as_of)
        covered_start = max(year_start, first_time)
        covered_end = min(year_end, last_time)
        if covered_end <= covered_start:
            continue
        start_mileage = at(covered_start)
        end_mileage = at(covered_end)
        if start_mileage is None or end_mileage is None or end_mileage < start_mileage:
            continue
        full_year = covered_start == year_start and covered_end == year_end and year_end > year_start
        result.append({
            "year": year,
            "km": round(end_mileage - start_mileage),
            "coverage": "full" if full_year else "partial",
        })
    return result


def parse_datetime(value):
    if isinstance(value, datetime): return value
    if not isinstance(value, str): raise ValueError("Enter a valid date and time in ISO 8601 format.")
    try: return datetime.fromisoformat(value)
    except ValueError as err: raise ValueError("Enter a valid date and time in ISO 8601 format.") from err


def maintenance_progress(item, current_mileage, today=None):
    today = today or date.today()
    percentages = []
    due_date = item.get("next_due_at")
    due_mileage = item.get("next_due_mileage")
    if item.get("interval_days"):
        if item.get("last_completed_at"):
            start = date.fromisoformat(item["last_completed_at"][:10])
            elapsed = max((today - start).days, 0)
            percentages.append(min(100.0, elapsed / item["interval_days"] * 100))
        elif due_date:
            due = date.fromisoformat(due_date[:10])
            total = item["interval_days"]
            percentages.append(min(100.0, max(0.0, (total - (due - today).days) / total * 100)))
    if item.get("interval_mileage") and current_mileage is not None:
        start = item.get("last_completed_mileage")
        if start is None and due_mileage is not None: start = due_mileage - item["interval_mileage"]
        if start is not None:
            percentages.append(min(100.0, max(0.0, (current_mileage - start) / item["interval_mileage"] * 100)))
    percentage = max(percentages) if percentages else None
    date_due = bool(due_date and date.fromisoformat(due_date[:10]) <= today)
    mileage_due = bool(due_mileage is not None and current_mileage is not None and current_mileage >= due_mileage)
    required = date_due or mileage_due or percentage is not None and percentage >= 100
    return percentage, required


def validate_expense(amount, expense_date, description, reference_url):
    try: value = Decimal(str(amount))
    except (InvalidOperation, TypeError) as err: raise ValueError("Enter a valid expense amount.") from err
    if not value.is_finite() or value <= 0: raise ValueError("Expense amount must be greater than zero.")
    try: parsed = date.fromisoformat(str(expense_date))
    except ValueError as err: raise ValueError("Enter a valid expense date.") from err
    if parsed > date.today(): raise ValueError("Expense date cannot be in the future.")
    description = clean_text(description, "Description")
    reference_url = clean_text(reference_url, "Reference URL", False)
    if reference_url:
        parsed_url = urlparse(reference_url)
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc: raise ValueError("Enter a valid HTTP or HTTPS reference URL.")
    return value.quantize(Decimal("0.01")), parsed.isoformat(), description, reference_url
