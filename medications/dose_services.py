from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from .models import DoseLog, MedicationSchedule


def scheduled_datetime(day, scheduled_time):
    return timezone.make_aware(datetime.combine(day, scheduled_time), timezone.get_default_timezone())


def dose_status(dose, now):
    if dose.status in (DoseLog.Status.TAKEN, DoseLog.Status.SKIPPED):
        return dose.status
    deadline = scheduled_datetime(dose.scheduled_date, dose.scheduled_time).astimezone(UTC) + timedelta(
        minutes=settings.DOSE_GRACE_PERIOD_MINUTES
    )
    return DoseLog.Status.MISSED if now >= deadline else DoseLog.Status.PENDING


def schedule_applies(schedule, day):
    medication = schedule.medication
    return bool(
        medication.start_date and medication.start_date <= day
        and (not medication.end_date or day <= medication.end_date)
        and scheduled_datetime(day, schedule.scheduled_time) >= schedule.tracking_started_at
    )


def preview_dose(schedule, day):
    medication = schedule.medication
    return DoseLog(
        schedule=schedule, medication=medication, user_id=medication.user_id,
        scheduled_date=day, scheduled_time=schedule.scheduled_time,
        medication_name=medication.name, medication_strength=medication.strength,
        medication_dosage=medication.dosage, medication_form=medication.medication_form,
        medication_instructions=medication.instructions,
    )


@transaction.atomic
def generate_due_doses(user, now=None, medication=None):
    """Called only from POST workflows. Backfill reliable due occurrences, not future doses.

    Every app schedule edit/delete captures its old due occurrences first, then
    resets tracking_started_at. Never infer dates before that reliable boundary.
    A later POST catches up missed visits; no background worker is required.
    """
    now = now or timezone.now()
    today = timezone.localdate(now, timezone.get_default_timezone())
    schedules = MedicationSchedule.objects.filter(medication__user=user).select_related('medication')
    if medication:
        schedules = schedules.filter(medication=medication)
    created = 0
    for schedule in schedules:
        med = schedule.medication
        if not med.start_date:
            continue
        day = max(med.start_date, timezone.localdate(schedule.tracking_started_at, timezone.get_default_timezone()))
        last = min(today, med.end_date) if med.end_date else today
        while day <= last:
            if schedule_applies(schedule, day) and scheduled_datetime(day, schedule.scheduled_time) <= now:
                dose = preview_dose(schedule, day)
                dose.full_clean(validate_unique=False, validate_constraints=False)
                _, added = DoseLog.objects.get_or_create(
                    medication=med, scheduled_date=day, scheduled_time=schedule.scheduled_time,
                    defaults={
                        'schedule': schedule, 'user': user,
                        'medication_name': dose.medication_name,
                        'medication_strength': dose.medication_strength,
                        'medication_dosage': dose.medication_dosage,
                        'medication_form': dose.medication_form,
                        'medication_instructions': dose.medication_instructions,
                    },
                )
                created += int(added)
            if day == last:
                break
            day += timedelta(days=1)
    return created


def remove_future_pending(medication, now):
    """Only obsolete unreported future rows may be removed; keep all due/activity rows."""
    ids = [dose.pk for dose in medication.dose_logs.filter(status=DoseLog.Status.PENDING)
           if scheduled_datetime(dose.scheduled_date, dose.scheduled_time) > now]
    medication.dose_logs.filter(pk__in=ids).delete()


def daily_doses(user, day, now):
    """Read-only merge of saved snapshots and reliable previews, counted once."""
    doses = list(DoseLog.objects.filter(user=user, scheduled_date=day).select_related('schedule'))
    keys = {(dose.medication_id, dose.scheduled_time) for dose in doses if dose.medication_id}
    schedules = MedicationSchedule.objects.filter(
        medication__user=user, medication__start_date__lte=day,
    ).filter(Q(medication__end_date__isnull=True) | Q(medication__end_date__gte=day)).select_related('medication')
    for schedule in schedules:
        key = (schedule.medication_id, schedule.scheduled_time)
        if key not in keys and schedule_applies(schedule, day):
            doses.append(preview_dose(schedule, day))
            keys.add(key)
    summary = {value: 0 for value in DoseLog.Status.values}
    today = timezone.localdate(now, timezone.get_default_timezone())
    entries = []
    for dose in sorted(doses, key=lambda item: (item.scheduled_time, item.medication_name, item.pk or 0)):
        status = dose_status(dose, now)
        summary[status] += 1
        due_today = day == today and scheduled_datetime(day, dose.scheduled_time) <= now
        entries.append({
            'dose': dose, 'status': status, 'status_label': DoseLog.Status(status).label,
            'can_record': due_today and status in (DoseLog.Status.PENDING, DoseLog.Status.MISSED),
            'can_undo': due_today and status in (DoseLog.Status.TAKEN, DoseLog.Status.SKIPPED),
        })
    summary['total'] = len(entries)
    return entries, summary


@transaction.atomic
def record_dose_action(dose, user, action, now):
    dose = DoseLog.objects.select_for_update().get(pk=dose.pk, user=user)
    today = timezone.localdate(now, timezone.get_default_timezone())
    if dose.scheduled_date != today or scheduled_datetime(today, dose.scheduled_time) > now:
        raise ValidationError('Only doses already due today can be changed.')
    if action == 'undo':
        if dose.status not in (DoseLog.Status.TAKEN, DoseLog.Status.SKIPPED):
            raise ValidationError('Only Taken or Skipped entries can be undone.')
        dose.status = DoseLog.Status.PENDING
        dose.taken_at = None
    elif action in ('taken', 'skipped'):
        if dose.status == action:
            return dose  # Repeated submission must not replace taken_at.
        if dose.status not in (DoseLog.Status.PENDING, DoseLog.Status.MISSED):
            raise ValidationError('Undo the existing entry before recording a different action.')
        dose.status = action
        dose.taken_at = now if action == 'taken' else None
    else:
        raise ValidationError('Invalid dose action.')
    dose.full_clean()
    dose.save(update_fields=['status', 'taken_at', 'updated_at'])
    return dose
