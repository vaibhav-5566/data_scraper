"""
Django app configuration for the scraper application.
"""
from django.apps import AppConfig


class ScraperConfig(AppConfig):
    """Configuration for the scraper app"""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'scraper'
    verbose_name = 'Price Scraper'

    def ready(self):
        """Import signals and perform any app initialization"""
        try:
            import scraper.signals  # noqa F401
        except ImportError:
            pass