from django.urls import path
from . import views

urlpatterns = [
    path('', views.settings_page, name='settings_page'),
    path('categories/create/', views.create_category, name='create_category'),
    path('categories/edit/<int:pk>/', views.edit_category, name='edit_category'),
    path('categories/delete/<int:pk>/', views.delete_category, name='delete_category'),
    path('delay/', views.update_delay, name='update_delay'),

    path('delivery/create/', views.create_delivery_mapping, name='create_delivery_mapping'),
    path('delivery/edit/<int:pk>/', views.edit_delivery_mapping, name='edit_delivery_mapping'),
    path('delivery/delete/<int:pk>/', views.delete_delivery_mapping, name='delete_delivery_mapping'),
    path('delivery/toggle/<int:pk>/', views.toggle_delivery_mapping, name='toggle_delivery_mapping'),
]