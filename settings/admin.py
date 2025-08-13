from django.contrib import admin
from .models import CategorySetting, AppSettings

@admin.register(CategorySetting)
class CategorySettingAdmin(admin.ModelAdmin):
    list_display = ('category', 'min_margin_level', 'x_percent_competitor_price', 'shipping_price')
    search_fields = ('category',)
    list_filter = ('category',)


@admin.register(AppSettings)
class AppSettingsAdmin(admin.ModelAdmin):
    # This class is crucial to ensure only one AppSettings object can be edited.
    # We'll use a class with a custom get_queryset and has_add_permission to prevent adding new objects.
    def has_add_permission(self, request):
        # We only want one AppSettings object to exist.
        return AppSettings.objects.count() == 0

    def get_queryset(self, request):
        # Always return only the single object.
        return AppSettings.objects.all()[:1]

    def changelist_view(self, request, extra_context=None):
        # Redirect to the change form directly if the object exists
        if AppSettings.objects.exists():
            return self.change_view(request, str(AppSettings.objects.first().pk))
        return super().changelist_view(request, extra_context=extra_context)