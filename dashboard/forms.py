from django import forms
from django.core.files.uploadedfile import UploadedFile
from django.forms import inlineformset_factory

from shop.models import Category, Order, Product, ProductIngredient, ProductVariant

MAX_PHOTO_MB = 5
# Listing exact types (not image/*) makes iPhones convert HEIC photos to JPEG on upload.
PHOTO_ACCEPT = "image/jpeg,image/png,image/webp"


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = [
            "name", "category", "skin_type", "size", "price", "old_price", "image",
            "short_description", "description", "how_to_use",
            "in_stock", "is_bestseller", "is_featured", "is_new",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "how_to_use": forms.Textarea(attrs={"rows": 3}),
            "price": forms.NumberInput(attrs={"step": "1", "min": "0", "placeholder": "e.g. 15000"}),
            "old_price": forms.NumberInput(attrs={"step": "1", "min": "0"}),
            "image": forms.ClearableFileInput(attrs={"accept": PHOTO_ACCEPT, "data-preview": "imagePreview"}),
        }
        help_texts = {"image": f"JPG, PNG or WebP, up to {MAX_PHOTO_MB} MB. Portrait photos on a plain background look best."}

    def clean_image(self):
        image = self.cleaned_data.get("image")
        if isinstance(image, UploadedFile) and image.size > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(
                f"This photo is {image.size / (1024 * 1024):.1f} MB. Please use one under {MAX_PHOTO_MB} MB."
            )
        return image

    def clean(self):
        data = super().clean()
        price, old = data.get("price"), data.get("old_price")
        if old is not None and (price is None or old <= price):
            self.add_error("old_price", "The old price must be higher than the current price (or leave it empty).")
        return data


class ProductIngredientForm(forms.ModelForm):
    class Meta:
        model = ProductIngredient
        fields = ["name", "notes", "order"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 2})}


class ProductVariantForm(forms.ModelForm):
    class Meta:
        model = ProductVariant
        fields = ["name", "price", "old_price", "in_stock", "order"]
        widgets = {
            "price": forms.NumberInput(attrs={"step": "1", "min": "0"}),
            "old_price": forms.NumberInput(attrs={"step": "1", "min": "0"}),
        }

    def clean(self):
        data = super().clean()
        price, old = data.get("price"), data.get("old_price")
        if old is not None and (price is None or old <= price):
            self.add_error("old_price", "The old price must be higher than the current price (or leave it empty).")
        return data


ProductIngredientFormSet = inlineformset_factory(
    Product, ProductIngredient, form=ProductIngredientForm, extra=2, can_delete=True, max_num=50, validate_max=True
)
ProductVariantFormSet = inlineformset_factory(
    Product, ProductVariant, form=ProductVariantForm, extra=2, can_delete=True, max_num=50, validate_max=True
)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "description", "icon", "order"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class OrderStatusForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ["status"]
