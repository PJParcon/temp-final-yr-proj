from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Medication, MedicationSchedule


@transaction.atomic
def save_medication_schedule(form, user):
    """Save a validated form and recurring times together; never rewrite dose history."""
    medication = form.instance
    times = form.schedule_times
    if medication.pk:
        original = Medication.objects.select_for_update().get(pk=medication.pk, user=user)
        existing = list(original.schedules.all())
        changes_schedule = (
            set(times) != {schedule.scheduled_time for schedule in existing}
            or medication.start_date != original.start_date
            or medication.end_date != original.end_date
            or medication.frequency != original.frequency
        )
        if changes_schedule and original.schedules.filter(dose_logs__isnull=False).exists():
            raise ValidationError(
                'This medication has dose history. Its times, frequency and course dates cannot '
                'be changed until schedule versioning is supported. Other medication details can still be edited.'
            )
    else:
        existing = []
    medication.user = user
    medication.full_clean()
    medication.save()
    # Keep unchanged schedule IDs. Removing unused times never updates DoseLog snapshots.
    medication.schedules.exclude(scheduled_time__in=times).delete()
    existing_times = {schedule.scheduled_time for schedule in existing}
    for scheduled_time in times:
        if scheduled_time not in existing_times:
            schedule = MedicationSchedule(medication=medication, scheduled_time=scheduled_time)
            schedule.full_clean()
            schedule.save()
    return medication
