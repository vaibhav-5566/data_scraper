"""
API URL patterns for the scraper app
"""
from django.urls import path
from . import views

urlpatterns = [
    # API endpoints
    path('upload-status/<uuid:upload_id>/', views.upload_status_api, name='upload_status_api'),
    path('view-results/<uuid:upload_id>/', views.view_results_api, name='view_results_api'),
    path('pending-uploads/', views.get_pending_uploads_api, name='pending_uploads_api'),
]