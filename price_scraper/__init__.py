"""
Django project initialization.
This ensures that Celery app is loaded when Django starts.
"""

# Import celery app to ensure it's always imported when Django starts
from .celery import app as celery_app

__all__ = ('celery_app',)