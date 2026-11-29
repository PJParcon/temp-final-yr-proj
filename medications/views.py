from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .forms import MedicationEntryForm, ScheduleDateForm
from .models import DoseLog, Medication, MedicationSchedule
from .services import delete_medication, save_medication_schedule
from .dose_services import daily_doses, generate_due_doses, record_dose_action, schedule_applies, scheduled_datetime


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
        delete_medication(medication, request.user)
        messages.success(request, 'Medication deleted successfully.')
        return redirect('medications:list')
    return render(request, 'medications/medication_confirm_delete.html', {
        'medication': medication,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET'])
def medication_schedule(request):
    now = timezone.now()
    today = timezone.localdate(now, timezone.get_default_timezone())
    date_form = ScheduleDateForm(request.GET if 'date' in request.GET else None, initial={'date': today})
    selected_date = today
    invalid_date = False
    if date_form.is_bound:
        if date_form.is_valid():
            selected_date = date_form.cleaned_data['date']
        else:
            invalid_date = True
    historical = selected_date < today
    entries, summary = daily_doses(request.user, selected_date, now) if not invalid_date else ([], {})
    return render(request, 'accounts/schedule.html', {
        'active_page': 'schedule',
        'date_form': date_form,
        'selected_date': selected_date,
        'today': today,
        'previous_date': selected_date - timedelta(days=1) if selected_date > date.min else None,
        'next_date': selected_date + timedelta(days=1) if selected_date < date.max else None,
        'historical': historical,
        'invalid_date': invalid_date,
        'entries': entries,
        'summary': summary,
    })


def schedule_redirect(day):
    return redirect(f"{reverse('medications:schedule')}?date={day.isoformat()}")


@login_required
@require_http_methods(['POST'])
def prepare_doses(request):
    form = ScheduleDateForm(request.POST)
    if not form.is_valid():
        messages.error(request, 'Enter a valid schedule date.')
        return redirect('medications:schedule')
    created = generate_due_doses(request.user)
    messages.success(request, f'Due doses recorded: {created}. Existing entries were preserved.')
    return schedule_redirect(form.cleaned_data['date'])


@login_required
@require_http_methods(['POST'])
@transaction.atomic
def dose_action(request, dose_pk=None, schedule_pk=None):
    now = timezone.now()
    today = timezone.localdate(now, timezone.get_default_timezone())
    form = ScheduleDateForm(request.POST)
    action = request.POST.get('action')
    # Look up ownership first, even for a forged date or action.
    if dose_pk is not None:
        dose = get_object_or_404(DoseLog, pk=dose_pk, user=request.user)
    else:
        schedule = get_object_or_404(MedicationSchedule, pk=schedule_pk, medication__user=request.user)
        dose = None
    if not form.is_valid() or form.cleaned_data['date'] != today:
        messages.error(request, 'Dose entries can only be changed for today.')
        return schedule_redirect(today)
    if action not in ('taken', 'skipped', 'undo'):
        messages.error(request, 'Invalid dose action.')
        return schedule_redirect(today)
    if dose is None:
        if (not schedule_applies(schedule, today)
                or scheduled_datetime(today, schedule.scheduled_time) > now):
            messages.error(request, 'This dose is not yet eligible to record.')
            return schedule_redirect(today)
    elif dose.scheduled_date != today or scheduled_datetime(today, dose.scheduled_time) > now:
        messages.error(request, 'Only doses already due today can be changed.')
        return schedule_redirect(today)
    generate_due_doses(request.user, now)
    if dose is None:
        dose = get_object_or_404(DoseLog, medication=schedule.medication, user=request.user,
                                 scheduled_date=today, scheduled_time=schedule.scheduled_time)
    try:
        record_dose_action(dose, request.user, action, now)
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
    else:
        messages.success(request, {
            'taken': 'Dose recorded as Taken (self-reported).',
            'skipped': 'Dose recorded as Skipped.',
            'undo': 'Entry undone. The dose status has been recalculated.',
        }[action])
    return schedule_redirect(today)
