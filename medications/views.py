from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from .forms import MedicationEntryForm
from .models import Medication


@login_required
@require_http_methods(['GET'])
def medication_list(request):
    medications = request.user.medications.order_by('-created_at', '-pk')
    return render(request, 'medications/medication_list.html', {
        'medications': medications,
        'active_page': 'medications',
    })


@login_required
@require_http_methods(['GET', 'POST'])
def medication_add(request):
    form = MedicationEntryForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        medication = form.save(commit=False)
        medication.user = request.user
        medication.save()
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
        form.save()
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
