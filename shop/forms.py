from django import forms

from .models import Order


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ["full_name", "phone", "email", "address", "city", "state", "note"]
        widgets = {
            "full_name": forms.TextInput(attrs={"autocomplete": "name", "placeholder": "e.g. Adaeze Okafor"}),
            "phone": forms.TextInput(attrs={"autocomplete": "tel", "inputmode": "tel", "placeholder": "e.g. 0803 000 0000"}),
            "email": forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "Optional"}),
            "address": forms.Textarea(attrs={"rows": 3, "autocomplete": "street-address", "placeholder": "House number, street, landmark"}),
            "city": forms.TextInput(attrs={"placeholder": "e.g. Ikeja"}),
            "note": forms.Textarea(attrs={"rows": 2, "placeholder": "Anything we should know? (optional)"}),
        }

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 10:
            raise forms.ValidationError("Please enter a valid phone number.")
        return phone
