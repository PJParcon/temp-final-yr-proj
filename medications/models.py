from django.db import models
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone


class Medication(models.Model):
    class MedicationForm(models.TextChoices):
        TABLET = 'tablet', 'Tablet'
        LIQUID = 'liquid', 'Liquid'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='medications')
    name = models.CharField('Medication name', max_length=200)
    strength = models.CharField(max_length=100)
    dosage = models.CharField(max_length=100)
    medication_form = models.CharField(max_length=10, choices=MedicationForm.choices, default=MedicationForm.TABLET)
    frequency = models.CharField(max_length=200)
    instructions = models.TextField('Additional instructions', blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(start_date__isnull=True) | models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F('start_date')),
                name='medication_valid_date_range',
            ),
        ]

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({'end_date': 'End date cannot be earlier than start date.'})

    def __str__(self):
        return self.name


class MedicationSchedule(models.Model):

    medication = models.ForeignKey(Medication, on_delete=models.CASCADE, related_name='schedules')
    scheduled_time = models.TimeField()
    tracking_started_at = models.DateTimeField(default=timezone.now, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_time', 'pk']
        constraints = [
            models.UniqueConstraint(
                fields=['medication', 'scheduled_time'], name='unique_medication_schedule_time'
            ),
        ]

    def __str__(self):
        return f'{self.medication.name} at {self.scheduled_time:%H:%M}'


class DoseLog(models.Model):

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        TAKEN = 'taken', 'Taken'
        MISSED = 'missed', 'Missed'
        SKIPPED = 'skipped', 'Skipped'

    schedule = models.ForeignKey(
        MedicationSchedule, on_delete=models.SET_NULL, null=True, blank=True, related_name='dose_logs'
    )
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='dose_logs')
    medication = models.ForeignKey(
        Medication, on_delete=models.SET_NULL, null=True, blank=True, related_name='dose_logs'
    )
    scheduled_date = models.DateField()
    scheduled_time = models.TimeField(help_text='Original scheduled time; retain for historical records.')
    medication_name = models.CharField(max_length=200, help_text='Medication name at the time of this dose.')
    medication_strength = models.CharField(max_length=100, help_text='Medication strength at the time of this dose.')
    medication_dosage = models.CharField(max_length=100, help_text='Medication dosage at the time of this dose.')
    medication_form = models.CharField(max_length=10, blank=True)
    medication_instructions = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    taken_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-scheduled_date', '-scheduled_time', '-pk']
        constraints = [
            models.UniqueConstraint(fields=['schedule', 'scheduled_date'], name='unique_schedule_dose_date'),
            models.UniqueConstraint(
                fields=['medication', 'scheduled_date', 'scheduled_time'], name='unique_medication_dose_occurrence'
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=['pending', 'taken', 'missed', 'skipped']),
                name='dose_log_valid_status',
            ),
            models.CheckConstraint(
                condition=(models.Q(status='taken', taken_at__isnull=False)
                           | (~models.Q(status='taken') & models.Q(taken_at__isnull=True))),
                name='dose_log_taken_at_matches_status',
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.medication_id and self.user_id and self.medication.user_id != self.user_id:
            errors['medication'] = 'The dose user must own the medication.'
        if self.schedule_id and self.user_id:
            schedule = MedicationSchedule.objects.filter(pk=self.schedule_id).values(
                'medication__user_id'
            ).first()
            if schedule and schedule['medication__user_id'] != self.user_id:
                errors['user'] = 'The dose user must own the scheduled medication.'
            if self.medication_id and self.schedule.medication_id != self.medication_id:
                errors['medication'] = 'The schedule must belong to the dose medication.'
        if self.status == self.Status.TAKEN and not self.taken_at:
            errors['taken_at'] = 'A Taken dose must have a taken timestamp.'
        elif self.status != self.Status.TAKEN and self.taken_at:
            errors['taken_at'] = 'Only a Taken dose can have a taken timestamp.'
        if self.taken_at and timezone.is_naive(self.taken_at):
            errors['taken_at'] = 'Use a timezone-aware taken timestamp.'
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f'{self.medication_name} on {self.scheduled_date} at {self.scheduled_time:%H:%M} ({self.get_status_display()})'
