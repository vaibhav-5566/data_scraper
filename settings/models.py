from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal


# Model to store category-specific pricing and margin rules.
class CategorySetting(models.Model):
    category = models.CharField(
        max_length=100,
        unique=True,
        verbose_name="Category Name"
    )
    min_margin_level = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        verbose_name="Min Margin Level (%)"
    )
    x_percent_competitor_price = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
        verbose_name="x% of Competitor Price (%)"
    )
    shipping_price = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        verbose_name="Shipping Price"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.category


# Model to store global application settings, like the processing delay.
class AppSettings(models.Model):
    delay_between_eans = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        validators=[MinValueValidator(Decimal('0.1')), MaxValueValidator(Decimal('60.0'))],
        default=Decimal('1.0'),
        verbose_name="Delay between processing 2 EAN numbers (seconds)"
    )
    # New field to track when the settings were last updated
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "App Setting"
        verbose_name_plural = "App Settings"

    def save(self, *args, **kwargs):
        # Enforce that there is only ever one instance of this model
        if self._state.adding and AppSettings.objects.exists():
            return
        super(AppSettings, self).save(*args, **kwargs)

    @classmethod
    def load(cls):
        # Utility method to get or create the single instance
        obj, created = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return "Application Settings"


# New model to handle delivery mapping
class DeliveryMapping(models.Model):
    delivery_text_on_website = models.CharField(
        max_length=255,
        unique=True,
        verbose_name="Delivery Text on website"
    )
    delivery_days = models.CharField(
        max_length=50,
        verbose_name="Delivery Days"
    )
    exclude_from_scrapping = models.BooleanField(
        default=False,
        verbose_name="Exclude from scrapping"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.delivery_text_on_website
