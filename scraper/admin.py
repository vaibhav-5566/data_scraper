"""
Django admin configuration for the scraper models.
Provides admin interface for managing uploads, products, and offers.
"""
from django.contrib import admin
from django.utils.html import format_html
from django.urls import reverse
from django.utils.safestring import mark_safe
from .models import UploadExcel, Product, UploadProduct, ProductOffer, ScrapingSession


@admin.register(UploadExcel)
class UploadExcelAdmin(admin.ModelAdmin):
    """Admin interface for Excel uploads"""

    list_display = [
        'filename', 'status', 'total_products', 'processed_products',
        'progress_percentage', 'uploaded_at', 'processing_time'
    ]
    list_filter = ['status', 'uploaded_at', 'processing_at', 'completed_at']
    search_fields = ['filename']
    readonly_fields = [
        'id', 'uploaded_at', 'processing_at', 'completed_at',
        'progress_percentage', 'file_size'
    ]
    ordering = ['-uploaded_at']

    fieldsets = (
        ('File Information', {
            'fields': ('id', 'filename', 'file_path', 'file_size', 'uploaded_at')
        }),
        ('Processing Status', {
            'fields': ('status', 'processing_at', 'completed_at')
        }),
        ('Statistics', {
            'fields': (
                'total_products', 'processed_products', 'progress_percentage',
                'successful_offers', 'failed_offers'
            )
        }),
        ('Error Information', {
            'fields': ('error_message',),
            'classes': ('collapse',)
        }),
    )

    def progress_percentage(self, obj):
        """Display progress as colored percentage"""
        percentage = obj.progress_percentage
        if percentage == 100:
            color = 'green'
        elif percentage > 0:
            color = 'orange'
        else:
            color = 'red'
        return format_html(
            '<span style="color: {};">{:.1f}%</span>',
            color, percentage
        )

    progress_percentage.short_description = 'Progress'

    def processing_time(self, obj):
        """Calculate and display processing time"""
        if obj.processing_at and obj.completed_at:
            duration = obj.completed_at - obj.processing_at
            return str(duration).split('.')[0]  # Remove microseconds
        elif obj.processing_at:
            return "Processing..."
        return "Not started"

    processing_time.short_description = 'Processing Time'


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    """Admin interface for products"""

    list_display = ['product_code', 'scrape_count', 'last_scraped_at', 'created_at']
    search_fields = ['product_code']
    readonly_fields = ['id', 'created_at', 'last_scraped_at', 'scrape_count']
    ordering = ['product_code']

    def get_queryset(self, request):
        """Optimize queryset with related data"""
        return super().get_queryset(request).prefetch_related('product_offers')


@admin.register(UploadProduct)
class UploadProductAdmin(admin.ModelAdmin):
    """Admin interface for upload-product relationships"""

    list_display = ['upload_excel', 'product', 'is_processed', 'processed_at', 'created_at']
    list_filter = ['is_processed', 'created_at', 'processed_at']
    search_fields = ['product__product_code', 'upload_excel__filename']
    readonly_fields = ['id', 'created_at', 'processed_at']

    def get_queryset(self, request):
        """Optimize queryset"""
        return super().get_queryset(request).select_related('upload_excel', 'product')


@admin.register(ProductOffer)
class ProductOfferAdmin(admin.ModelAdmin):
    """Admin interface for product offers"""

    list_display = [
        'product_code', 'website', 'price', 'shipping', 'total_price',
        'status', 'scraped_at'
    ]
    list_filter = ['status', 'website', 'scraped_at']
    search_fields = ['product__product_code', 'website']
    readonly_fields = ['id', 'scraped_at', 'total_price']
    ordering = ['-scraped_at']

    fieldsets = (
        ('Product Information', {
            'fields': ('upload_excel', 'product')
        }),
        ('Offer Details', {
            'fields': ('website', 'price', 'shipping', 'total_price')
        }),
        ('Additional Information', {
            'fields': ('rating', 'availability'),
            'classes': ('collapse',)
        }),
        ('Processing Status', {
            'fields': ('status', 'scraped_at', 'error_message')
        }),
    )

    def product_code(self, obj):
        """Display product code with link to product admin"""
        url = reverse('admin:scraper_product_change', args=[obj.product.id])
        return format_html('<a href="{}">{}</a>', url, obj.product.product_code)

    product_code.short_description = 'Product Code'
    product_code.admin_order_field = 'product__product_code'

    def get_queryset(self, request):
        """Optimize queryset"""
        return super().get_queryset(request).select_related('upload_excel', 'product')


@admin.register(ScrapingSession)
class ScrapingSessionAdmin(admin.ModelAdmin):
    """Admin interface for scraping sessions"""

    list_display = [
        'upload_excel', 'started_at', 'ended_at', 'duration_display',
        'products_processed', 'offers_found', 'errors_encountered'
    ]
    list_filter = ['started_at', 'ended_at']
    search_fields = ['upload_excel__filename', 'worker_id']
    readonly_fields = ['id', 'started_at', 'ended_at', 'duration_display']
    ordering = ['-started_at']

    fieldsets = (
        ('Session Information', {
            'fields': ('upload_excel', 'worker_id', 'started_at', 'ended_at', 'duration_display')
        }),
        ('Statistics', {
            'fields': ('products_processed', 'offers_found', 'errors_encountered')
        }),
        ('Session Data', {
            'fields': ('session_data',),
            'classes': ('collapse',)
        }),
    )

    def duration_display(self, obj):
        """Display session duration"""
        duration = obj.duration
        if duration:
            return str(duration).split('.')[0]  # Remove microseconds
        elif obj.started_at and not obj.ended_at:
            return "Running..."
        return "Not available"

    duration_display.short_description = 'Duration'

    def get_queryset(self, request):
        """Optimize queryset"""
        return super().get_queryset(request).select_related('upload_excel')


# Customize admin site headers
admin.site.site_header = "Price Scraper Administration"
admin.site.site_title = "Price Scraper Admin"
admin.site.index_title = "Welcome to Price Scraper Administration"