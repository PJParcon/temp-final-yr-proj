from django import forms
from django.utils import timezone

from .models import Medication


class MedicationEntryForm(forms.ModelForm):
    FREQUENCIES = {
        'Once daily': 1,
        'Twice daily': 2,
        'Three times daily': 3,
        'Four times daily': 4,
    }

    frequency = forms.ChoiceField(choices=[('', 'Select frequency')] + [(value, value) for value in FREQUENCIES])
    start_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))
    end_date = forms.DateField(required=False, widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'))

    class Meta:
        model = Medication
        fields = ('name', 'strength', 'dosage', 'medication_form', 'instructions', 'frequency', 'start_date', 'end_date')
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'e.g. Paracetamol'}),
            'strength': forms.TextInput(attrs={'placeholder': 'e.g. 500 mg'}),
            'dosage': forms.TextInput(attrs={'placeholder': 'e.g. 1 tablet'}),
            'instructions': forms.Textarea(attrs={'placeholder': 'Optional notes from prescription', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        times = list(self.instance.schedules.values_list('scheduled_time', flat=True)) if self.instance.pk else []
        if not self.instance.pk:
            self.initial['start_date'] = timezone.localdate()
        for index in range(1, 5):
            self.fields[f'time_{index}'] = forms.TimeField(
                label=f'Medication time {index}', required=False,
                widget=forms.TimeInput(attrs={'type': 'time', 'step': '1'}, format='%H:%M:%S'),
            )
            if index <= len(times):
                self.initial[f'time_{index}'] = times[index - 1]

    @property
    def medication_fields(self):
        return [self[name] for name in self.Meta.fields]

    @property
    def time_fields(self):
        return [self[f'time_{index}'] for index in range(1, 5)]

    def clean(self):
        cleaned = super().clean()
        frequency = cleaned.get('frequency')
        if frequency not in self.FREQUENCIES:
            return cleaned
        count = self.FREQUENCIES[frequency]
        times = []
        for index in range(1, 5):
            name = f'time_{index}'
            value = cleaned.get(name)
            if index <= count:
                if not value and name not in self.errors:
                    self.add_error(name, 'Enter a medication time for the selected frequency.')
                if value:
                    times.append(value)
            elif value:
                self.add_error(name, 'Too many times for the selected frequency.')
        if len(times) != len(set(times)):
            self.add_error(None, 'Medication times must be different from one another.')
        self.schedule_times = times
        return cleaned


class ScheduleDateForm(forms.Form):
    date = forms.DateField(
        label='View date', input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
    )
