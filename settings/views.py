# settings/views.py

from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseBadRequest
from .models import CategorySetting, AppSettings, DeliveryMapping  # Correct - All models are imported
from .forms import CategorySettingForm, AppSettingsForm, DeliveryMappingForm  # Correct - All forms are imported


@login_required
def settings_page(request):
    """
    Main view for the settings page.
    Displays a list of CategorySettings and the global AppSettings delay.
    """
    categories = CategorySetting.objects.all()
    app_settings = AppSettings.load()
    deliveries = DeliveryMapping.objects.all()  # <<< THIS WAS MISSING

    # We need to pass forms to the template for adding/editing categories and the delay.
    category_form = CategorySettingForm()
    app_settings_form = AppSettingsForm(instance=app_settings)
    delivery_form = DeliveryMappingForm()  # <<< THIS WAS MISSING

    context = {
        'categories': categories,
        'app_settings_form': app_settings_form,
        'category_form': category_form,
        'deliveries': deliveries,  # <<< THIS WAS MISSING
        'delivery_form': delivery_form,  # <<< THIS WAS MISSING
    }
    return render(request, 'settings/settings_page.html', context)


@login_required
def create_category(request):
    """
    Handles the creation of a new CategorySetting.
    This view will be called via an AJAX POST request from the modal form.
    """
    if request.method == 'POST':
        form = CategorySettingForm(request.POST)
        if form.is_valid():
            form.save()
            # Redirect to the main settings page after successful creation
            return redirect(reverse('settings_page'))

    # If the request is not POST or form is invalid, we will return to the settings page
    # where the form validation errors will be handled by the modal.
    return redirect(reverse('settings_page'))


@login_required
def edit_category(request, pk):
    """
    Handles the editing of an existing CategorySetting.
    This view will be called via an AJAX POST request from the modal form.
    """
    category = get_object_or_404(CategorySetting, pk=pk)
    if request.method == 'POST':
        form = CategorySettingForm(request.POST, instance=category)
        if form.is_valid():
            form.save()
            return redirect(reverse('settings_page'))

    # This view is primarily for POST requests. For GET requests, we'll
    # load the form data via a separate mechanism in the template (Alpine.js).
    return redirect(reverse('settings_page'))


@login_required
def delete_category(request, pk):
    """
    Handles the deletion of a CategorySetting.
    """
    if request.method == 'POST':
        category = get_object_or_404(CategorySetting, pk=pk)
        category.delete()

    return redirect(reverse('settings_page'))


@login_required
def update_delay(request):
    """
    Handles the update of the global delay setting.
    """
    if request.method == 'POST':
        app_settings = AppSettings.load()
        form = AppSettingsForm(request.POST, instance=app_settings)
        if form.is_valid():
            form.save()

    return redirect(reverse('settings_page'))


# >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
# THESE VIEWS WERE MISSING
# >>>>>>>>>>>>>>>>>>>>>>>>>>>>>>>
@login_required
def create_delivery_mapping(request):
    """
    Handles the creation of a new DeliveryMapping.
    """
    if request.method == 'POST':
        form = DeliveryMappingForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect(reverse('settings_page'))
    return redirect(reverse('settings_page'))


@login_required
def edit_delivery_mapping(request, pk):
    """
    Handles the editing of an existing DeliveryMapping.
    """
    delivery = get_object_or_404(DeliveryMapping, pk=pk)
    if request.method == 'POST':
        form = DeliveryMappingForm(request.POST, instance=delivery)
        if form.is_valid():
            form.save()
            return redirect(reverse('settings_page'))
    return redirect(reverse('settings_page'))


@login_required
def delete_delivery_mapping(request, pk):
    """
    Handles the deletion of a DeliveryMapping.
    """
    if request.method == 'POST':
        delivery = get_object_or_404(DeliveryMapping, pk=pk)
        delivery.delete()
    return redirect(reverse('settings_page'))


@login_required
def toggle_delivery_mapping(request, pk):
    """
    Handles the AJAX request to toggle the 'exclude_from_scrapping' field.
    """
    if request.method == 'POST':
        try:
            delivery = get_object_or_404(DeliveryMapping, pk=pk)
            delivery.exclude_from_scrapping = not delivery.exclude_from_scrapping
            delivery.save()
            return JsonResponse({'status': 'success', 'new_state': delivery.exclude_from_scrapping})
        except Exception as e:
            return JsonResponse({'status': 'error', 'message': str(e)}, status=400)

    return HttpResponseBadRequest('Invalid request')