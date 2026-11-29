from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods
from django.utils import timezone
from medications.dose_services import daily_doses, scheduled_datetime
from medications.adherence_services import dashboard_adherence
from medications.models import DoseLog
from .forms import AccountDeletionForm, RegistrationForm, UsernameUpdateForm


def home(request):
    return render(request, 'accounts/home.html')


@require_http_methods(['GET', 'POST'])
def register(request):
    form = RegistrationForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect('accounts:dashboard')
    return render(request, 'accounts/register.html', {'form': form})


def registration_complete(request):
    return render(request, 'accounts/registration_complete.html')


@login_required
def profile(request):
    return render(request, 'accounts/profile.html')


@login_required
def dashboard(request):
    now = timezone.now()
    today = timezone.localdate(now, timezone.get_default_timezone())
    entries, summary = daily_doses(request.user, today, now)
    daily_adherence, weekly_adherence = dashboard_adherence(request.user, today, now, entries)
    medication_count = request.user.medications.count()
    has_configured_schedules = medication_count > 0 and request.user.medications.filter(
        start_date__isnull=False, schedules__isnull=False,
    ).exists()
    # daily_doses already returns entries in chronological order.
    next_dose = next((entry['dose'] for entry in entries
                      if entry['status'] == DoseLog.Status.PENDING
                      and scheduled_datetime(today, entry['dose'].scheduled_time) > now), None)
    return render(request, 'accounts/dashboard.html', {
        'active_page': 'dashboard',
        'medication_count': medication_count,
        'has_configured_schedules': has_configured_schedules,
        'entries': entries,
        'summary': summary,
        'next_dose': next_dose,
        'today': today,
        'daily_adherence': daily_adherence,
        'weekly_adherence': weekly_adherence,
    })


@login_required
def medications_placeholder(request):
    return redirect('medications:list')


@login_required
def schedule_placeholder(request):
    return redirect('medications:schedule')


@login_required
@require_http_methods(['GET', 'POST'])
def profile_update(request):
    form = UsernameUpdateForm(
        request.POST if request.method == 'POST' else None, instance=request.user
    )
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your username has been updated.')
        return redirect('accounts:profile')
    return render(request, 'accounts/profile_update.html', {'form': form})


@login_required
@require_http_methods(['GET', 'POST'])
def account_delete(request):
    form = AccountDeletionForm(
        request.user, request.POST if request.method == 'POST' else None
    )
    if request.method == 'POST' and form.is_valid():
        request.user.delete()
        logout(request)
        messages.success(request, 'Your account has been deleted.')
        return redirect('home')
    return render(request, 'accounts/account_delete.html', {'form': form})
