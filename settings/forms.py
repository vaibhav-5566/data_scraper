from django import forms
from .models import CategorySetting, AppSettings, DeliveryMapping

class CategorySettingForm(forms.ModelForm):
    class Meta:
        model = CategorySetting
        fields = ['category', 'min_margin_level', 'x_percent_competitor_price', 'shipping_price']

        widgets = {
            'category': forms.TextInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500'}),
            'min_margin_level': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500', 'step': '0.01'}),
            'x_percent_competitor_price': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500', 'step': '0.01'}),
            'shipping_price': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500', 'step': '0.01'}),
        }


class AppSettingsForm(forms.ModelForm):
    class Meta:
        model = AppSettings
        fields = ['delay_between_eans']

        widgets = {
            'delay_between_eans': forms.NumberInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500', 'step': '0.1', 'min': '0.1', 'max': '60.0'}),
        }

class DeliveryMappingForm(forms.ModelForm):
    class Meta:
        model = DeliveryMapping
        # The 'exclude_from_scrapping' field is a boolean and will be handled by the toggle directly in the UI.
        # We don't need it in the form for adding/editing.
        fields = ['delivery_text_on_website', 'delivery_days']

        widgets = {
            'delivery_text_on_website': forms.TextInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500'}),
            'delivery_days': forms.TextInput(attrs={'class': 'w-full px-3 py-2 border rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500'}),
        }