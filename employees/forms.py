from django import forms

from .models import Employee


class EmployeeDeskForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = ['workplace']
