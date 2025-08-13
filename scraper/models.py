"""
Database models for the price scraper application.
Defines the data structure for Excel uploads, products, and scraped offers.
"""
import uuid
from django.db import models
from django.utils import timezone
from django.core.validators import FileExtensionValidator


class UploadExcel(models.Model):
    """Model to track Excel file uploads and their processing status"""

    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    filename = models.CharField(max_length=255, help_text="Original filename with timestamp")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    processing_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')

    # File information
    file_path = models.FileField(
        upload_to='uploads/',
        validators=[FileExtensionValidator(allowed_extensions=['xlsx', 'xls'])],
        help_text="Path to the uploaded Excel file"
    )
    file_size = models.PositiveIntegerField(help_text="File size in bytes")

    # Processing statistics
    total_products = models.PositiveIntegerField(default=0, help_text="Total EAN codes in file")
    processed_products = models.PositiveIntegerField(default=0, help_text="Number of products processed")
    successful_offers = models.PositiveIntegerField(default=0, help_text="Number of successful offers scraped")
    failed_offers = models.PositiveIntegerField(default=0, help_text="Number of failed scraping attempts")
    successful_products = models.IntegerField(default=0)
    failed_products = models.IntegerField(default=0)
    average_computed_margin = models.FloatField(null=True, blank=True)

    # Error tracking
    error_message = models.TextField(blank=True, help_text="Error details if processing failed")

    class Meta:
        db_table = 'upload_excel'
        ordering = ['-uploaded_at']
        verbose_name = 'Excel Upload'
        verbose_name_plural = 'Excel Uploads'

    def __str__(self):
        return f"{self.filename} - {self.get_status_display()}"

    @property
    def progress_percentage(self):
        """Calculate processing progress as percentage"""
        if self.total_products == 0:
            return 0
        return round((self.processed_products / self.total_products) * 100, 2)

    @property
    def is_processing(self):
        """Check if upload is currently being processed"""
        return self.status == 'processing'

    @property
    def is_completed(self):
        """Check if upload processing is completed"""
        return self.status == 'completed'

    def mark_as_processing(self):
        """Mark upload as processing and set timestamp"""
        self.status = 'processing'
        self.processing_at = timezone.now()
        self.save(update_fields=['status', 'processing_at'])

    def mark_as_completed(self):
        """Mark upload as completed and set timestamp"""
        self.status = 'completed'
        self.completed_at = timezone.now()
        self.save(update_fields=['status', 'completed_at'])

    def mark_as_failed(self, error_message=""):
        """Mark upload as failed with optional error message"""
        self.status = 'failed'
        self.error_message = error_message
        self.save(update_fields=['status', 'error_message'])


class Product(models.Model):
    """Master table for product EAN codes"""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product_code = models.CharField(max_length=255, unique=True, db_index=True, help_text="EAN product code")
    created_at = models.DateTimeField(auto_now_add=True)

    # Additional product information (for future use)
    last_scraped_at = models.DateTimeField(null=True, blank=True)
    scrape_count = models.PositiveIntegerField(default=0, help_text="Number of times this product was scraped")

    class Meta:
        db_table = 'products'
        ordering = ['product_code']
        verbose_name = 'Product'
        verbose_name_plural = 'Products'

    def __str__(self):
        return self.product_code

    def update_scrape_stats(self):
        """Update scraping statistics for this product"""
        self.last_scraped_at = timezone.now()
        self.scrape_count += 1
        self.save(update_fields=['last_scraped_at', 'scrape_count'])


class UploadProduct(models.Model):
    """
    Junction table linking uploads to products and storing file-specific data.
    This model will now store a snapshot of the category settings and the final scraped results.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    upload_excel = models.ForeignKey(UploadExcel, on_delete=models.CASCADE, related_name='upload_products')

    # We will still link to the `Product` table for the EAN code.
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='upload_products')

    # NEW COLUMNS from the input file
    mpn = models.CharField(max_length=255, blank=True, null=True, help_text="MPN from the uploaded file")
    brand = models.CharField(max_length=255, blank=True, null=True, help_text="Brand from the uploaded file")
    uploaded_category_name = models.CharField(max_length=255, blank=True, null=True,
                                              help_text="Category name from the uploaded file")
    supplier_price_per_unit = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True,
                                                  help_text="Supplier price from the uploaded file")

    # NEW COLUMNS for the SNAPSHOT of the Category Settings
    min_margin_level = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                           help_text="Min margin level from category settings at time of processing")
    x_percent_competitor_price = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True,
                                                     help_text="X% of competitor price from category settings at time of processing")
    shipping_price = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True,
                                         help_text="Shipping price from category settings at time of processing")

    # NEW COLUMNS for the SCRAPING RESULTS (as per image_76aa1e.png)
    min_price_with_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    min_price_without_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    name_of_competitor_min_price_with_shipping = models.CharField(max_length=255, blank=True, null=True)
    name_of_competitor_min_price_without_shipping = models.CharField(max_length=255, blank=True, null=True)
    max_price_with_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    max_price_without_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    name_of_competitor_max_price_with_shipping = models.CharField(max_length=255, blank=True, null=True)
    name_of_competitor_max_price_without_shipping = models.CharField(max_length=255, blank=True, null=True)
    proposed_price_without_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    proposed_price_with_shipping = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    computed_margin = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    applied_rule = models.IntegerField(null=True, blank=True)
    red_flag_below_buying_price = models.BooleanField(null=True, default=False,
                                                      help_text="Flag indicating if pricing would result in selling below buying price")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Processing status for this specific product in this upload
    is_processed = models.BooleanField(default=False)
    processed_at = models.DateTimeField(null=True, blank=True)

    error_message = models.TextField(blank=True, null=True, help_text="Error details if product processing failed")


    class Meta:
        db_table = 'upload_products'
        unique_together = ['upload_excel', 'product']
        ordering = ['created_at']
        verbose_name = 'Upload Product'
        verbose_name_plural = 'Upload Products'

    def __str__(self):
        return f"{self.upload_excel.filename} - {self.product.product_code}"

    def mark_as_processed(self):
        """Mark this product as processed for this upload"""
        self.is_processed = True
        self.processed_at = timezone.now()
        self.save(update_fields=['is_processed', 'processed_at'])


class ProductOffer(models.Model):
    """Individual scraped offers for products"""

    STATUS_CHOICES = [
        ('success', 'Success'),
        ('failed', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    upload_excel = models.ForeignKey(UploadExcel, on_delete=models.CASCADE, related_name='product_offers')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='product_offers')

    # Scraped data
    website = models.CharField(max_length=255, help_text="Website name extracted from alt attribute")
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Product price")
    shipping = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, help_text="Shipping cost")
    total_price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Total price (price + shipping)")

    # Additional fields for future use
    rating = models.CharField(max_length=50, blank=True, help_text="Product rating if available")
    delivery_status = models.CharField(max_length=100, blank=True, help_text="Stock availability status")
    delivery_days_at_scrape_time = models.CharField(max_length=255, blank=True, null=True)

    # Processing information
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='success')
    scraped_at = models.DateTimeField(auto_now_add=True)

    # Error tracking
    error_message = models.TextField(blank=True, help_text="Error details if scraping failed")

    class Meta:
        db_table = 'product_offer'
        ordering = ['-scraped_at']
        indexes = [
            models.Index(fields=['upload_excel', 'product']),
            models.Index(fields=['website']),
            models.Index(fields=['status']),
            models.Index(fields=['scraped_at']),
        ]
        verbose_name = 'Product Offer'
        verbose_name_plural = 'Product Offers'

    def __str__(self):
        return f"{self.product.product_code} - {self.website} - ${self.total_price}"

    def save(self, *args, **kwargs):
        """Override save to automatically calculate total_price"""
        if self.price and self.shipping:
            self.total_price = self.price + self.shipping
        elif self.price:
            self.total_price = self.price
        super().save(*args, **kwargs)

    @classmethod
    def get_offers_for_upload(cls, upload_excel_id):
        """Get all offers for a specific upload"""
        return cls.objects.filter(upload_excel_id=upload_excel_id).select_related('product')

    @classmethod
    def get_successful_offers_for_upload(cls, upload_excel_id):
        """Get only successful offers for a specific upload"""
        return cls.objects.filter(
            upload_excel_id=upload_excel_id,
            status='success'
        ).select_related('product')

    @classmethod
    def get_websites_for_upload(cls, upload_excel_id):
        """Get unique list of websites for a specific upload"""
        return cls.objects.filter(
            upload_excel_id=upload_excel_id,
            status='success'
        ).values_list('website', flat=True).distinct().order_by('website')


# Model for tracking scraping sessions
class ScrapingSession(models.Model):
    """Track individual scraping sessions for monitoring and debugging"""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    upload_excel = models.ForeignKey(UploadExcel, on_delete=models.CASCADE, related_name='scraping_sessions')

    # Session details
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)

    # Statistics
    products_processed = models.PositiveIntegerField(default=0)
    offers_found = models.PositiveIntegerField(default=0)
    errors_encountered = models.PositiveIntegerField(default=0)

    # Session metadata
    worker_id = models.CharField(max_length=100, blank=True, help_text="Celery worker ID")
    session_data = models.JSONField(default=dict, help_text="Additional session metadata")

    class Meta:
        db_table = 'scraping_sessions'
        ordering = ['-started_at']
        verbose_name = 'Scraping Session'
        verbose_name_plural = 'Scraping Sessions'

    def __str__(self):
        return f"Session for {self.upload_excel.filename} - {self.started_at}"

    def end_session(self):
        """Mark session as ended"""
        self.ended_at = timezone.now()
        self.save(update_fields=['ended_at'])

    @property
    def duration(self):
        """Calculate session duration"""
        if self.ended_at and self.started_at:
            return self.ended_at - self.started_at
        return None