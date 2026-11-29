const medicationForm = document.getElementById('medication-entry-form');

if (medicationForm) {
    const frequency = medicationForm.querySelector('[name="frequency"]');
    const startDate = medicationForm.querySelector('[name="start_date"]');
    const timeFields = medicationForm.querySelectorAll('[data-medication-time]');
    const frequencies = {
        'Once daily': 1,
        'Twice daily': 2,
        'Three times daily': 3,
        'Four times daily': 4,
    };

    function updateTimeFields(keepErrors = false) {
        const count = frequencies[frequency.value] || 0;
        startDate.required = count > 0;
        timeFields.forEach((container) => {
            const input = container.querySelector('input');
            const selected = Number(container.dataset.medicationTime) <= count;
            const showError = keepErrors && container.querySelector('.errorlist');
            container.hidden = !selected && !showError;
            input.disabled = !selected && !showError;
            input.required = selected;
        });
    }

    frequency.addEventListener('change', () => updateTimeFields());
    updateTimeFields(true);
}
