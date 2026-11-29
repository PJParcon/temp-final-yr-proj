from django.contrib import admin

from .models import DoseLog, Medication, MedicationSchedule


@admin.register(Medication)
class MedicationAdmin(admin.ModelAdmin):
    list_display = ('name', 'user', 'strength', 'dosage', 'start_date', 'end_date')
    search_fields = ('name', 'user__username')
    list_filter = ('medication_form',)
    ordering = ('name', 'pk')


@admin.register(MedicationSchedule)
class MedicationScheduleAdmin(admin.ModelAdmin):
    list_display = ('medication', 'scheduled_time', 'created_at')
    search_fields = ('medication__name', 'medication__user__username')
    ordering = ('scheduled_time', 'pk')
    list_select_related = ('medication',)


@admin.register(DoseLog)
class DoseLogAdmin(admin.ModelAdmin):
    list_display = ('medication_name', 'user', 'scheduled_date', 'scheduled_time', 'status', 'taken_at')
    search_fields = ('medication_name', 'medication_strength', 'medication_dosage', 'user__username')
    list_filter = ('status', 'scheduled_date')
    ordering = ('-scheduled_date', '-scheduled_time', '-pk')
    list_select_related = ('user',)

    def get_readonly_fields(self, request, obj=None):
        if obj:
            return ('user', 'schedule', 'scheduled_date', 'scheduled_time',
                    'medication_name', 'medication_strength', 'medication_dosage')
        return ()
