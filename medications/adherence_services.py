from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from .dose_services import daily_doses, scheduled_datetime
from .models import DoseLog


def _adherence_result(counts):
    taken = counts[DoseLog.Status.TAKEN]
    eligible = sum(counts.values())
    # Pending is absent: Taken / (Taken + Missed + Skipped), not a daily average.
    percentage = None
    if eligible:
        percentage = (Decimal(taken) * 100 / Decimal(eligible)).quantize(
            Decimal('0.1'), rounding=ROUND_HALF_UP
        )
    return {**counts, 'eligible': eligible, 'percentage': percentage}


def calculate_adherence(entries, now):
    counts = {status: 0 for status in (DoseLog.Status.TAKEN, DoseLog.Status.MISSED, DoseLog.Status.SKIPPED)}
    for entry in entries:
        dose = entry['dose']
        if (entry['status'] in counts
                and scheduled_datetime(dose.scheduled_date, dose.scheduled_time) <= now):
            counts[entry['status']] += 1
    return _adherence_result(counts)


def dashboard_adherence(user, today, now, today_entries):
    daily = calculate_adherence(today_entries, now)
    week_start = today - timedelta(days=today.weekday())
    counts = {status: daily[status] for status in (DoseLog.Status.TAKEN, DoseLog.Status.MISSED, DoseLog.Status.SKIPPED)}
    day = week_start
    while day < today:
        entries, _ = daily_doses(user, day, now)
        result = calculate_adherence(entries, now)
        for status in counts:
            counts[status] += result[status]
        day += timedelta(days=1)
    weekly = _adherence_result(counts)
    weekly.update({'start_date': week_start, 'end_date': today})
    return daily, weekly
