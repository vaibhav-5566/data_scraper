"""
URL patterns for the scraper app - regular views
"""
from django.urls import path
from . import views

urlpatterns = [
    # Authentication
    path('', views.login_view, name='login'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),

    # Dashboard
    path('dashboard/', views.dashboard_view, name='dashboard'),

    # Upload handling
    path('upload/', views.upload_excel_view, name='upload_excel'),

    # Download
    path('download-results/<uuid:upload_id>/', views.download_results_view, name='download_results'),

    path('download-sample/', views.download_sample_excel, name='download_sample_excel'),

]