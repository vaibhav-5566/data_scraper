"""
Celery configuration for price_scraper project.
Background task processing setup for scraping operations.
"""
import os
from celery import Celery
from django.conf import settings

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'price_scraper.settings')

# Create celery app
app = Celery('price_scraper')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()

# Celery configuration
app.conf.update(
    # Task routing
    # task_routes={
    #     'scraper.tasks.*': {'queue': 'scraping'},
    # },

    # Worker configuration
    worker_prefetch_multiplier=1,  # Process one task at a time
    task_acks_late=True,
    worker_disable_rate_limits=False,

    # Task execution
    task_always_eager=False,  # Set to True for synchronous testing
    task_eager_propagates=True,
    task_ignore_result=False,

    # Result backend settings
    result_expires=3600,  # 1 hour
    result_persistent=True,

    # Serialization
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',

    # Time settings
    timezone=settings.TIME_ZONE,
    enable_utc=True,

    # Error handling
    task_reject_on_worker_lost=True,
    task_soft_time_limit=300,  # 5 minutes
    task_time_limit=600,  # 10 minutes hard limit

    # Beat scheduler (for periodic tasks - future use)
    beat_schedule={
        # Add periodic tasks here if needed
        # 'cleanup-old-files': {
        #     'task': 'scraper.tasks.cleanup_old_files',
        #     'schedule': crontab(hour=2, minute=0),  # Run daily at 2 AM
        # },
    },
)


# Task debugging
@app.task(bind=True)
def debug_task(self):
    """Debug task for testing Celery setup"""
    print(f'Request: {self.request!r}')
    return 'Debug task completed successfully'


# Celery signal handlers
from celery.signals import task_prerun, task_postrun, task_failure
import logging

logger = logging.getLogger(__name__)


@task_prerun.connect
def task_prerun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, **kwds):
    """Task pre-run signal handler"""
    logger.info(f'Task {task.name} (ID: {task_id}) started')


@task_postrun.connect
def task_postrun_handler(sender=None, task_id=None, task=None, args=None, kwargs=None, retval=None, state=None, **kwds):
    """Task post-run signal handler"""
    logger.info(f'Task {task.name} (ID: {task_id}) completed with state: {state}')


@task_failure.connect
def task_failure_handler(sender=None, task_id=None, exception=None, traceback=None, einfo=None, **kwds):
    """Task failure signal handler"""
    logger.error(f'Task {sender.name} (ID: {task_id}) failed: {exception}')
    logger.error(f'Traceback: {traceback}')


# Health check task
@app.task
def health_check():
    """Simple health check task"""
    return {
        'status': 'healthy',
        'message': 'Celery worker is running properly',
        'worker_id': app.control.inspect().active_queues()
    }