from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .forms import MedicationEntryForm, ScheduleDateForm
from .models import Medication, MedicationSchedule
from .services import save_medication_schedule


@login_required
@require_http_methods(['GET'])
def medication_list(request):
    medications = request.user.medications.prefetch_related('schedules').order_by('-created_at', '-pk')
    return render(request, 'medications/medication_list.html', {
        'medications': medications,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def medication_add(request):
    form = MedicationEntryForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        try:
            save_medication_schedule(form, request.user)
        except ValidationError as error:
            form.add_error(None, ValidationError(error.messages))
        except IntegrityError:
            form.add_error(None, 'The medication could not be saved. Review the times and try again.')
        else:
            messages.success(request, 'Medication saved successfully.')
            return redirect('medications:list')
    return render(request, 'medications/medication_form.html', {
        'form': form,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def medication_edit(request, pk):
    medication = get_object_or_404(Medication, pk=pk, user=request.user)
    form = MedicationEntryForm(
        request.POST if request.method == 'POST' else None, instance=medication
    )
    if request.method == 'POST' and form.is_valid():
        try:
            save_medication_schedule(form, request.user)
        except ValidationError as error:
            form.add_error(None, ValidationError(error.messages))
        except IntegrityError:
            form.add_error(None, 'The medication could not be saved. Review the times and try again.')
        else:
            messages.success(request, 'Medication updated successfully.')
            return redirect('medications:list')
    return render(request, 'medications/medication_form.html', {
        'form': form,
        'medication': medication,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def medication_delete(request, pk):
    medication = get_object_or_404(Medication, pk=pk, user=request.user)
    if request.method == 'POST':
        medication.delete()
        messages.success(request, 'Medication deleted successfully.')
        return redirect('medications:list')
    return render(request, 'medications/medication_confirm_delete.html', {
        'medication': medication,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET'])
def medication_schedule(request):
    today = timezone.localdate()
    date_form = ScheduleDateForm(request.GET if 'date' in request.GET else None, initial={'date': today})
    selected_date = today
    invalid_date = False
    if date_form.is_bound:
        if date_form.is_valid():
            selected_date = date_form.cleaned_data['date']
        else:
            invalid_date = True
    historical = selected_date < today
    schedules = MedicationSchedule.objects.none()
    if not historical and not invalid_date:
        schedules = MedicationSchedule.objects.filter(
            medication__user=request.user,
            medication__start_date__lte=selected_date,
        ).filter(
            Q(medication__end_date__isnull=True) | Q(medication__end_date__gte=selected_date)
        ).select_related('medication').order_by('scheduled_time', 'medication__name', 'pk')
    return render(request, 'accounts/schedule.html', {
        'active_page': 'schedule',
        'date_form': date_form,
        'selected_date': selected_date,
        'today': today,
        'previous_date': selected_date - timedelta(days=1) if selected_date > date.min else None,
        'next_date': selected_date + timedelta(days=1) if selected_date < date.max else None,
        'historical': historical,
        'invalid_date': invalid_date,
        'schedules': schedules,
    })
