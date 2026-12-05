from datetime import timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import BookInstance


def validate_renewal_date(value):
    today = timezone.localdate()
    if value < today:
        raise ValidationError(_('Invalid date - renewal in past'))
    if value > today + timedelta(weeks=4):
        raise ValidationError(_('Invalid date - renewal more than 4 weeks ahead'))
    return value


class RenewBookForm(forms.Form):
    renewal_date = forms.DateField(
        label=_('Renewal date'),
        help_text=_('Enter a date between today and 4 weeks from now (default 3 weeks).'),
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    def clean_renewal_date(self):
        return validate_renewal_date(self.cleaned_data['renewal_date'])


class RenewBookModelForm(forms.ModelForm):
    """Альтернативный вариант из урока; основное представление использует Form."""
    class Meta:
        model = BookInstance
        fields = ['due_back']
        labels = {'due_back': _('Renewal date')}
        help_texts = {'due_back': _('Enter a date between today and 4 weeks from now.')}
        widgets = {'due_back': forms.DateInput(attrs={'type': 'date'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_back'].required = True

    def clean_due_back(self):
        return validate_renewal_date(self.cleaned_data['due_back'])
