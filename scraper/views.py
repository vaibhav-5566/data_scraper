"""
Views for the price scraper application.
Handles authentication, file uploads, dashboard display, and API endpoints.
"""
import os
import json
from datetime import datetime
from io import BytesIO

import logging
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
# from django.contrib.auth.forms import AuthenticationForm # Remove or comment this out
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.db.models import Q, Count, F
from django.http import JsonResponse, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import UploadExcel, Product, UploadProduct, ProductOffer
from .forms import ExcelUploadForm, LoginForm # Import your LoginForm here
from django.forms import ValidationError # Import ValidationError
from collections import defaultdict
from openpyxl.utils import get_column_letter
from openpyxl.styles import Border, Side, Font, PatternFill, Alignment
from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger
from django.http import FileResponse

logger = logging.getLogger(__name__)


def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = LoginForm(request.POST) # Use your custom LoginForm
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')

            # The authenticate function should be called here,
            # but your LoginForm's clean method is already doing a static check.
            # If you want to authenticate against Django's User model,
            # you'll need to adjust your LoginForm or authenticate here.
            # For now, let's assume your LoginForm's clean method handles the "authentication"
            # against STATIC_USERNAME and STATIC_PASSWORD.
            # If the form is valid, it means the static credentials matched.

            # We need to get a User object to pass to login()
            # If you are strictly using STATIC_USERNAME/PASSWORD and not Django's User model
            # for authentication, you might need a custom authentication backend.
            # However, for a simple static check, you can create a dummy user or ensure
            # a user with 'STATIC_USERNAME' exists in your Django User table.
            # For this example, let's assume there's a user in Django's User model
            # with the STATIC_USERNAME.

            user = authenticate(request, username=username, password=password) # Use Django's authenticate
            if user is not None:
                login(request, user)
                messages.success(request, f'Welcome back, {username}!')
                return redirect('dashboard')
            else:
                # If authenticate fails, it means the credentials were incorrect
                messages.error(request, 'Invalid username or password.')
        else:
            messages.error(request, 'Invalid username or password.')
            # Optionally, you can print form.errors for debugging:
            # print(form.errors)
    else:
        form = LoginForm()

    return render(request, 'login.html', {'form': form})


@login_required
def logout_view(request):
    """Logout user and redirect to login"""
    logout(request)
    messages.info(request, 'You have been successfully logged out.')
    return redirect('login')


@login_required
def download_sample_excel(request):
    """
    Download sample Excel file showing required format
    """
    try:
        # Path to sample file
        sample_file_path = os.path.join(settings.MEDIA_ROOT, 'samples', 'sample_excel_format.xlsx')

        # Check if file exists
        if not os.path.exists(sample_file_path):
            messages.error(request, 'Sample file not found. Please contact administrator.')
            return redirect('dashboard')

        # Return file as download
        response = FileResponse(
            open(sample_file_path, 'rb'),
            as_attachment=True,
            filename='sample_excel_format.xlsx'
        )
        return response

    except Exception as e:
        logger.error(f"Error downloading sample file: {str(e)}")
        messages.error(request, 'Error downloading sample file.')
        return redirect('dashboard')


@login_required
def dashboard_view(request):
    """
    Main dashboard view showing upload form and list of all uploads
    """
    # Get all uploads ordered by date (newest first)
    all_uploads = UploadExcel.objects.all().annotate(
        products_count=Count('upload_products'),
        offers_count=Count('product_offers')
    ).order_by('-uploaded_at')

    # Check if any upload is currently processing.
    # We use the original 'all_uploads' queryset here, not the paginated 'uploads' object.
    processing_upload = all_uploads.filter(status='processing').first()

    # --- START PAGINATION LOGIC ---
    items_per_page = 10
    paginator = Paginator(all_uploads, items_per_page)
    page = request.GET.get('page')

    try:
        uploads = paginator.page(page)
    except PageNotAnInteger:
        uploads = paginator.page(1)
    except EmptyPage:
        uploads = paginator.page(paginator.num_pages)
    # --- END PAGINATION LOGIC ---

    context = {
        'uploads': uploads,
        'form': ExcelUploadForm(),
        'processing_upload': processing_upload,
        'can_upload': True,
    }

    return render(request, 'dashboard.html', context)


@login_required
@require_http_methods(["POST"])
@login_required
@require_http_methods(["POST"])
def upload_excel_view(request):
    """
    Handle Excel file upload and trigger background processing
    """
    # # Check if another file is being processed
    # if UploadExcel.objects.filter(status='processing').exists():
    #     messages.warning(request, 'Another file is currently being processed. Please wait.')
    #     return redirect('dashboard')

    form = ExcelUploadForm(request.POST, request.FILES)

    if form.is_valid():
        try:
            excel_file = request.FILES['file_path']

            # Generate unique filename with timestamp
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            original_name = os.path.splitext(excel_file.name)[0]
            extension = os.path.splitext(excel_file.name)[1]
            new_filename = f"{original_name}_{timestamp}{extension}"

            # Save file
            file_path = default_storage.save(
                os.path.join('uploads', new_filename),
                ContentFile(excel_file.read())
            )

            # Create upload record
            upload = UploadExcel.objects.create(
                filename=new_filename,
                file_path=file_path,
                file_size=excel_file.size,
                status='pending'
            )

            # Quick validation - count EANs
            excel_file.seek(0)
            wb = openpyxl.load_workbook(excel_file, read_only=True)
            ws = wb.active

            # Count non-empty cells in first column (assuming EANs are in column A)
            ean_count = 0
            for row in ws.iter_rows(min_row=2, max_col=1, values_only=True):
                if row[0] and str(row[0]).strip():
                    ean_count += 1

            upload.total_products = ean_count
            upload.save()

            # DEBUG: Print to console
            print(f"Upload created with ID: {upload.id}")
            print(f"Total products: {ean_count}")

            # Trigger background processing
            from .tasks import process_excel_file  # Make sure import is here
            result = process_excel_file.delay(str(upload.id))

            # DEBUG: Check if task was sent
            print(f"Task sent with ID: {result.id}")
            print(f"Task state: {result.state}")

            messages.success(request, f'Excel file uploaded successfully! {ean_count} products will be processed.')

        except Exception as e:
            logger.error(f"Error uploading file: {str(e)}")
            print(f"ERROR in upload: {str(e)}")  # Debug print
            import traceback
            traceback.print_exc()  # Print full traceback
            messages.error(request, f'Error uploading file: {str(e)}')
    else:
        messages.error(request, 'Invalid file format. Please upload an Excel file.')
        print(f"Form errors: {form.errors}")  # Debug print

    return redirect('dashboard')


@login_required
def upload_status_api(request, upload_id):
    """
    API endpoint to get current status of an upload
    Used for real-time updates via Alpine.js polling
    """
    try:
        upload = UploadExcel.objects.get(id=upload_id)

        avg_margin = float(upload.average_computed_margin) if upload.average_computed_margin is not None else None

        data = {
            'id': str(upload.id),
            'status': upload.status,
            'progress_percentage': upload.progress_percentage,
            'processed_products': upload.processed_products,
            'total_products': upload.total_products,
            'successful_offers': upload.successful_offers,
            'failed_offers': upload.failed_offers,
            'is_completed': upload.is_completed,
            'average_computed_margin': avg_margin,
            'error_message': upload.error_message
        }

        return JsonResponse(data)

    except UploadExcel.DoesNotExist:
        return JsonResponse({'error': 'Upload not found'}, status=404)


@login_required
def view_results_api(request, upload_id):
    """
    API endpoint to get scraped results for a specific upload as JSON.
    This will be used to populate the modal on the dashboard page.
    The data structure is optimized for the dynamic table on the front end.
    """
    try:
        upload = get_object_or_404(UploadExcel, id=upload_id)

        # 1. Fetch all UploadProduct entries and prefetch related offers efficiently
        upload_products_qs = UploadProduct.objects.filter(
            upload_excel=upload
        ).select_related(
            'product'
        ).prefetch_related(
            'product__product_offers'
        ).order_by(F('product__product_code').asc(nulls_last=True))

        # 2. Get a unique, sorted list of all websites across ALL offers for this upload
        all_websites = ProductOffer.objects.filter(
            upload_excel=upload,
            status='success'
        ).values_list('website', flat=True).distinct().order_by('website')

        websites = list(all_websites)

        # 3. Serialize the data into a JSON-friendly format
        products_data = []
        for up in upload_products_qs:
            # Create a dictionary to hold offers, grouped by website
            offers_by_website = defaultdict(list)

            # Use the prefetched data
            for offer in up.product.product_offers.all():
                if offer.upload_excel_id == upload.id:
                    offers_by_website[offer.website].append({
                        'website': offer.website,
                        'price': float(offer.price) if offer.price is not None else None,
                        'shipping': float(offer.shipping) if offer.shipping is not None else None,
                        'total_price': float(offer.total_price) if offer.total_price is not None else None,
                        'rating': offer.rating,
                        # --- MODIFIED LINE BELOW ---
                        'delivery_status': offer.delivery_days_at_scrape_time,
                        # --- MODIFIED LINE ABOVE ---
                    })

            # --- START: NEW LOGIC FOR CONDITIONAL DISPLAY TEXT ---
            if up.red_flag_below_buying_price:
                proposed_price_with_shipping_display = 'Below buying price'
                proposed_price_without_shipping_display = ''
                computed_margin_display = ''
                applied_rule_display = ''
            else:
                proposed_price_with_shipping_display = f"CHF {up.proposed_price_with_shipping:.2f}" if up.proposed_price_with_shipping is not None else ''
                proposed_price_without_shipping_display = f"CHF {up.proposed_price_without_shipping:.2f}" if up.proposed_price_without_shipping is not None else ''
                computed_margin_display = f"{up.computed_margin:.2f}%" if up.computed_margin is not None else ''
                applied_rule_display = up.applied_rule
            # --- END: NEW LOGIC FOR CONDITIONAL DISPLAY TEXT ---

            # Create the product's main entry
            product_entry = {
                'id': str(up.id),
                'ean': up.product.product_code,
                'mpn': up.mpn,
                'brand': up.brand,
                'category': up.uploaded_category_name,
                'supplier_price_per_unit': float(
                    up.supplier_price_per_unit) if up.supplier_price_per_unit is not None else None,
                'min_price_with_shipping': float(
                    up.min_price_with_shipping) if up.min_price_with_shipping is not None else None,
                'min_price_without_shipping': float(
                    up.min_price_without_shipping) if up.min_price_without_shipping is not None else None,
                'name_of_competitor_min_price_with_shipping': up.name_of_competitor_min_price_with_shipping,
                'name_of_competitor_min_price_without_shipping': up.name_of_competitor_min_price_without_shipping,
                'max_price_with_shipping': float(
                    up.max_price_with_shipping) if up.max_price_with_shipping is not None else None,
                'max_price_without_shipping': float(
                    up.max_price_without_shipping) if up.max_price_without_shipping is not None else None,
                'name_of_competitor_max_price_with_shipping': up.name_of_competitor_max_price_with_shipping,
                'name_of_competitor_max_price_without_shipping': up.name_of_competitor_max_price_without_shipping,
                # These fields are now for display only, not raw numbers
                'proposed_price_with_shipping_display': proposed_price_with_shipping_display,
                'proposed_price_without_shipping_display': proposed_price_without_shipping_display,
                'computed_margin_display': computed_margin_display,
                'applied_rule': applied_rule_display,
                # We still need to send the flag for coloring the text
                'red_flag_below_buying_price': up.red_flag_below_buying_price,
                'offers_by_website': offers_by_website,
            }
            products_data.append(product_entry)

        response_data = {
            'success': True,
            'upload_info': {
                'filename': upload.filename,
                'total_products': upload.total_products,
                'successful_products': upload.successful_products,
                'failed_products': upload.failed_products
            },
            'websites': websites,
            'products': products_data
        }

        return JsonResponse(response_data)

    except UploadExcel.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Upload not found'}, status=404)
    except Exception as e:
        logger.error(f"Error fetching results for upload_id {upload_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return JsonResponse({'success': False, 'error': 'An internal error occurred'}, status=500)


@login_required
def download_results_view(request, upload_id):
    """
    Download scraped results as an Excel file with the same structure as the dashboard table.
    """
    try:
        upload = get_object_or_404(UploadExcel, id=upload_id)

        # 1. Fetch all UploadProduct entries and prefetch related offers
        upload_products = UploadProduct.objects.filter(
            upload_excel=upload
        ).select_related(
            'product'
        ).prefetch_related(
            'product__product_offers'
        ).order_by('product__product_code')

        # 2. Get a unique, sorted list of all websites to build dynamic columns
        all_websites = set()
        for up in upload_products:
            for offer in up.product.product_offers.filter(upload_excel=upload):
                all_websites.add(offer.website)
        websites = sorted(list(all_websites))

        # 3. Create new workbook and worksheet
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Scraped Results"

        # Define styles
        header_font_bold = Font(bold=True)
        header_fill_blue = PatternFill(start_color="B3C6E4", end_color="B3C6E4", fill_type="solid")  # Input Section
        header_fill_orange = PatternFill(start_color="FDE9D9", end_color="FDE9D9", fill_type="solid")  # Output 1
        header_fill_yellow = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")  # Output 2
        header_fill_green = PatternFill(start_color="EAF1DD", end_color="EAF1DD", fill_type="solid")  # Output 3
        center_alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        left_alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)

        # Define border style
        thin_border = Border(left=Side(style='thin'),
                             right=Side(style='thin'),
                             top=Side(style='thin'),
                             bottom=Side(style='thin'))

        # 4. Write multi-level headers
        row_num = 1

        # Row 1: Top-level sections
        ws.cell(row=row_num, column=1, value="Input Section").alignment = left_alignment
        ws.cell(row=row_num, column=1).font = header_font_bold
        ws.cell(row=row_num, column=1).fill = header_fill_blue
        ws.merge_cells(start_row=row_num, start_column=1, end_row=row_num, end_column=5)

        ws.cell(row=row_num, column=6, value="Output section 1: Min/Max Price of Comp").alignment = left_alignment
        ws.cell(row=row_num, column=6).font = header_font_bold
        ws.cell(row=row_num, column=6).fill = header_fill_orange
        ws.merge_cells(start_row=row_num, start_column=6, end_row=row_num, end_column=13)

        ws.cell(row=row_num, column=14, value="Output section 2: Proposed price").alignment = left_alignment
        ws.cell(row=row_num, column=14).font = header_font_bold
        ws.cell(row=row_num, column=14).fill = header_fill_yellow
        ws.merge_cells(start_row=row_num, start_column=14, end_row=row_num, end_column=17)

        if websites:
            ws.cell(row=row_num, column=18,
                    value="Output section 3: ALL Competitor Prices").alignment = center_alignment
            ws.cell(row=row_num, column=18).font = header_font_bold
            ws.cell(row=row_num, column=18).fill = header_fill_green
            ws.merge_cells(start_row=row_num, start_column=18, end_row=row_num, end_column=17 + len(websites) * 4)

        # Row 2: Website names for Output Section 3
        row_num += 1

        # Apply borders and fills to the full range before merging
        for col in range(1, 18):
            ws.cell(row=row_num, column=col,
                    value='').fill = header_fill_blue if col <= 5 else header_fill_orange if col <= 13 else header_fill_yellow
            ws.cell(row=row_num, column=col).border = thin_border

        col_offset = 18
        for website in websites:
            for col in range(col_offset, col_offset + 4):
                ws.cell(row=row_num, column=col).border = thin_border
                ws.cell(row=row_num, column=col).fill = header_fill_green
            ws.cell(row=row_num, column=col_offset, value=website).alignment = center_alignment
            ws.cell(row=row_num, column=col_offset).font = header_font_bold
            ws.merge_cells(start_row=row_num, start_column=col_offset, end_row=row_num, end_column=col_offset + 3)
            col_offset += 4

        # Row 3: Final headers
        row_num += 1
        headers = [
            'EAN', 'MPN', 'Brand', 'Category', 'Supplier Price per Unit',
            'Min Price with Shipping', 'Name of Competitor with Shipping (Min Price)',
            'Min Price without Shipping', 'Name of Competitor without Shipping (Min Price)',
            'Max Price with Shipping', 'Name of Competitor with Shipping (Max Price)',
            'Max Price without Shipping', 'Name of Competitor without Shipping (Max Price)',
            'Proposed Price with Shipping', 'Proposed Price without Shipping',
            'Computed (Margin)', 'Applied rule (1 or 2)',
        ]

        for website in websites:
            headers.extend(
                ['Price without Shipping', 'Price with Shipping', 'Customer Satisfaction', 'Delivery Status'])

        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=row_num, column=col, value=header)
            cell.font = header_font_bold
            cell.alignment = center_alignment
            cell.border = thin_border
            if col <= 5:
                cell.fill = header_fill_blue
            elif col <= 13:
                cell.fill = header_fill_orange
            elif col <= 17:
                cell.fill = header_fill_yellow
            else:
                cell.fill = header_fill_green

        # 5. Write data rows
        data_row_num = row_num + 1
        for up in upload_products:
            # Input Section
            ws.cell(row=data_row_num, column=1, value=up.product.product_code)
            ws.cell(row=data_row_num, column=2, value=up.mpn)
            ws.cell(row=data_row_num, column=3, value=up.brand)
            ws.cell(row=data_row_num, column=4, value=up.uploaded_category_name)
            ws.cell(row=data_row_num, column=5, value=up.supplier_price_per_unit)

            # Output Section 1
            ws.cell(row=data_row_num, column=6, value=up.min_price_with_shipping)
            ws.cell(row=data_row_num, column=7, value=up.name_of_competitor_min_price_with_shipping)
            ws.cell(row=data_row_num, column=8, value=up.min_price_without_shipping)
            ws.cell(row=data_row_num, column=9, value=up.name_of_competitor_min_price_without_shipping)
            ws.cell(row=data_row_num, column=10, value=up.max_price_with_shipping)
            ws.cell(row=data_row_num, column=11, value=up.name_of_competitor_max_price_with_shipping)
            ws.cell(row=data_row_num, column=12, value=up.max_price_without_shipping)
            ws.cell(row=data_row_num, column=13, value=up.name_of_competitor_max_price_without_shipping)

            # --- UPDATED LOGIC FOR PROPOSED PRICE DISPLAY ---
            if up.red_flag_below_buying_price:
                # Set the 'Proposed Price with Shipping' to the descriptive string
                ws.cell(row=data_row_num, column=14, value='Below buying price').alignment = center_alignment
                # Set the 'Proposed Price without Shipping' to be blank
                ws.cell(row=data_row_num, column=15, value='').alignment = center_alignment
                ws.cell(row=data_row_num, column=16, value='N/A').alignment = center_alignment
            else:
                # Use the numeric values from the database
                ws.cell(row=data_row_num, column=14, value=up.proposed_price_with_shipping).alignment = center_alignment
                ws.cell(row=data_row_num, column=15,
                        value=up.proposed_price_without_shipping).alignment = center_alignment
                ws.cell(row=data_row_num, column=16, value=up.computed_margin).alignment = center_alignment

            # The applied rule column is unaffected by the flag
            ws.cell(row=data_row_num, column=17, value=up.applied_rule).alignment = center_alignment
            # --- END OF UPDATED LOGIC ---

            # Dynamic data columns (Output Section 3)
            col_offset = 18
            offers_by_website = defaultdict(list)
            for offer in up.product.product_offers.filter(upload_excel=upload):
                offers_by_website[offer.website].append(offer)

            for website in websites:
                offers = offers_by_website[website]
                if offers:
                    price_without_shipping = '\n'.join(
                        [f"CHF {offer.price:.2f}" for offer in offers if offer.price is not None])
                    price_with_shipping = '\n'.join(
                        [f"CHF {offer.total_price:.2f}" for offer in offers if offer.total_price is not None])
                    customer_satisfaction = '\n'.join([str(offer.rating) for offer in offers])
                    delivery_status = '\n'.join([str(offer.delivery_days_at_scrape_time) for offer in offers])

                    ws.cell(row=data_row_num, column=col_offset,
                            value=price_without_shipping).alignment = center_alignment
                    ws.cell(row=data_row_num, column=col_offset + 1,
                            value=price_with_shipping).alignment = center_alignment
                    ws.cell(row=data_row_num, column=col_offset + 2,
                            value=customer_satisfaction).alignment = center_alignment
                    ws.cell(row=data_row_num, column=col_offset + 3, value=delivery_status).alignment = center_alignment

                col_offset += 4

            # Apply borders to the entire data row
            for col in range(1, ws.max_column + 1):
                ws.cell(row=data_row_num, column=col).border = thin_border

            data_row_num += 1

        # 6. Auto-adjust column widths
        for col_idx in range(1, ws.max_column + 1):
            column_letter = get_column_letter(col_idx)
            max_length = 0
            for row in range(1, ws.max_row + 1):
                cell = ws.cell(row=row, column=col_idx)
                if cell and hasattr(cell, 'value') and cell.value:
                    cell_value = str(cell.value)
                    lines = cell_value.split('\n')
                    current_length = max(len(line) for line in lines) if lines else 0
                    if current_length > max_length:
                        max_length = current_length

            adjusted_width = min(max_length + 2, 50)
            ws.column_dimensions[column_letter].width = adjusted_width

        # 7. Save to BytesIO and create response
        excel_file = BytesIO()
        wb.save(excel_file)
        excel_file.seek(0)

        response = HttpResponse(
            excel_file.read(),
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        filename = f"results_{upload.filename.replace('.xlsx', '')}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'

        return response

    except Exception as e:
        logger.error(f"Error downloading results for upload_id {upload_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        messages.error(request, f'Error generating Excel file: {str(e)}')
        return redirect('dashboard')

@login_required
def get_pending_uploads_api(request):
    """
    API endpoint to check for pending uploads
    Used to automatically start processing next file
    """
    pending_count = UploadExcel.objects.filter(status='pending').count()
    processing_exists = UploadExcel.objects.filter(status='processing').exists()

    return JsonResponse({
        'pending_count': pending_count,
        'processing_exists': processing_exists,
        'can_process': pending_count > 0 and not processing_exists
    })

