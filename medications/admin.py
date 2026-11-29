from django.contrib import admin
from django.db import transaction
from django.utils import timezone

from .models import DoseLog, Medication, MedicationSchedule
from .dose_services import generate_due_doses, remove_future_pending
from .services import delete_medication


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'strength', 'dosage', 'start_date', 'end_date')
    search_fields = ('name', 'user__username')
    list_filter = ('medication_form',)
    ordering = ('name', 'pk')

    def get_readonly_fields(self, request, obj=None):
        return ('user',) if obj else ()

    def save_model(self, request, obj, form, change):
        now = timezone.now()
        if change:
            original = Medication.objects.get(pk=obj.pk)
            generate_due_doses(original.user, now, medication=original)
            remove_future_pending(original, now)
        super().save_model(request, obj, form, change)
        obj.schedules.update(tracking_started_at=now)

    def delete_model(self, request, obj):
        delete_medication(obj, obj.user)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for medication in queryset:
            delete_medication(medication, medication.user)


@admin.register(MedicationSchedule)
class MedicationScheduleAdmin(admin.ModelAdmin):
    list_display = ('medication', 'scheduled_time', 'created_at')
    search_fields = ('medication__name', 'medication__user__username')
    ordering = ('scheduled_time', 'pk')
    list_select_related = ('medication',)

    def get_readonly_fields(self, request, obj=None):
        # Time changes use the medication edit workflow, which replaces schedule IDs safely.
        return ('medication', 'scheduled_time', 'tracking_started_at') if obj else ('tracking_started_at',)

    def delete_model(self, request, obj):
        generate_due_doses(obj.medication.user, medication=obj.medication)
        remove_future_pending(obj.medication, timezone.now())
        super().delete_model(request, obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for schedule in queryset:
            self.delete_model(request, schedule)


@admin.register(DoseLog)
class DoseLogAdmin(admin.ModelAdmin):
    list_display = ('medication_name', 'user', 'scheduled_date', 'scheduled_time', 'status', 'taken_at')
    search_fields = ('medication_name', 'medication_strength', 'medication_dosage', 'user__username')
    list_filter = ('status', 'scheduled_date')
    ordering = ('-scheduled_date', '-scheduled_time', '-pk')
    list_select_related = ('user',)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ('user', 'medication', 'schedule', 'scheduled_date', 'scheduled_time',
                    'medication_name', 'medication_strength', 'medication_dosage',
                    'medication_form', 'medication_instructions')
        return ()
