from django.db import transaction
from django.utils import timezone

from .models import Medication, MedicationSchedule
from .dose_services import generate_due_doses, remove_future_pending


@transaction.atomic
def save_medication_schedule(form, user):
    """Save a validated form and recurring times together; never rewrite dose history."""
    medication = form.instance
    times = form.schedule_times
    now = timezone.now()
    if medication.pk:
        original = Medication.objects.select_for_update().get(pk=medication.pk, user=user)
        existing = list(original.schedules.all())
        generate_due_doses(user, now, medication=original)
        remove_future_pending(original, now)
    else:
        existing = []
    medication.user = user
    medication.full_clean()
    medication.save()
    # Keep unchanged schedule IDs. Removing unused times never updates DoseLog snapshots.
    medication.schedules.exclude(scheduled_time__in=times).delete()
    medication.schedules.update(tracking_started_at=now)
    existing_times = {schedule.scheduled_time for schedule in existing}
    for scheduled_time in times:
        if scheduled_time not in existing_times:
            schedule = MedicationSchedule(medication=medication, scheduled_time=scheduled_time, tracking_started_at=now)
            schedule.full_clean()
            schedule.save()
    return medication


@transaction.atomic
def delete_medication(medication, user):
    medication = Medication.objects.select_for_update().get(pk=medication.pk, user=user)
    now = timezone.now()
    generate_due_doses(user, now, medication=medication)
    remove_future_pending(medication, now)
    medication.delete()
