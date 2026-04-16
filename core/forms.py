from django import forms
from .models import Profile

class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ['skin_type', 'age', 'allergies', 'additional_info']
        widgets = {
            'additional_info': forms.Textarea(attrs={'rows': 4}),
            'allergies': forms.Textarea(attrs={'rows': 2}),
        }
