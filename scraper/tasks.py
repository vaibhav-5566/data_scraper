import logging
import time
from celery import shared_task, current_task
from django.utils import timezone
from django.db import transaction
import openpyxl
from decimal import Decimal
from django.db.models import Avg, Count  # NEW: Import Avg and Count
from .models import UploadExcel, Product, UploadProduct, ProductOffer, ScrapingSession
from .scraping_utils import ToppreiseScraper

from settings.models import CategorySetting, AppSettings, DeliveryMapping

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3)
def process_excel_file(self, upload_id):
    """
    Main task to process an uploaded Excel file
    Reads new columns, fetches settings, and triggers scraping for each product
    """
    print("### CONFIRMING CORRECT TASKS.PY FILE IS RUNNING ###")
    logger.info(f"Starting to process upload: {upload_id}")

    try:
        upload = UploadExcel.objects.get(id=upload_id)

        if upload.status == 'completed' or upload.status == 'failed' or ProductOffer.objects.filter(
                upload_excel=upload).exists():
            logger.warning(f"Upload {upload_id} has already been processed or is in an invalid state. Skipping.")
            return {'status': 'skipped', 'upload_id': str(upload_id)}

        upload.mark_as_processing()
        session = ScrapingSession.objects.create(
            upload_excel=upload,
            worker_id=self.request.id or 'unknown'
        )
        app_settings = AppSettings.load()
        delay_seconds = app_settings.delay_between_eans
        delivery_mapping_lookup = {
            mapping.delivery_text_on_website: {
                'exclude': mapping.exclude_from_scrapping,
                'days': mapping.delivery_days
            }
            for mapping in DeliveryMapping.objects.all()
        }

        wb = openpyxl.load_workbook(upload.file_path.path, read_only=True)
        ws = wb.active
        headers = [cell.value for cell in ws[1]]
        try:
            header_map = {header.strip().lower(): i for i, header in enumerate(headers) if header}
            ean_col = header_map.get('ean')
            mpn_col = header_map.get('mpn')
            brand_col = header_map.get('brand')
            category_col = header_map.get('category')
            supplier_price_col = header_map.get('supplier price per unit')
            if any(idx is None for idx in [ean_col, mpn_col, brand_col, category_col, supplier_price_col]):
                raise ValueError(
                    "One or more required columns (EAN, MPN, Brand, Category, Supplier Price per Unit) not found.")
        except ValueError as e:
            error_msg = f"Missing required column in Excel file: {e}"
            upload.mark_as_failed(error_msg)
            session.end_session()
            logger.error(error_msg)
            return {'status': 'failed', 'error': error_msg}

        product_data = []
        for row in ws.iter_rows(min_row=2, values_only=True):
            if row[ean_col] and str(row[ean_col]).strip():
                ean = str(row[ean_col]).strip()
                if ean.isdigit() and 8 <= len(ean) <= 20:
                    product_data.append({
                        'ean': ean,
                        'mpn': str(row[mpn_col]).strip() if row[mpn_col] else '',
                        'brand': str(row[brand_col]).strip() if row[brand_col] else '',
                        'category': str(row[category_col]).strip() if row[category_col] else '',
                        'supplier_price': Decimal(str(row[supplier_price_col])) if row[supplier_price_col] else None,
                    })

        upload.total_products = len(product_data)
        upload.save(update_fields=['total_products'])
        scraper = ToppreiseScraper()

        for index, data in enumerate(product_data):
            current_product_ean = data['ean']

            product, _ = Product.objects.get_or_create(product_code=data['ean'])

            upload_product, _ = UploadProduct.objects.get_or_create(
                upload_excel=upload,
                product=product
            )

            try:
                current_task.update_state(state='PROGRESS', meta={'current': index, 'total': len(product_data)})
                uploaded_category = data['category'].strip() if data['category'] else 'blank'
                category_settings = CategorySetting.objects.filter(
                    category__iexact=uploaded_category
                ).first()
                if not category_settings:
                    logger.warning(
                        f"Category '{uploaded_category}' not found in settings. Falling back to default category.")
                    category_settings = CategorySetting.objects.filter(category__iexact='blank').first()
                if not category_settings:
                    logger.warning(
                        f"No category settings found for EAN {current_product_ean}, including a default. Skipping settings application.")

                with transaction.atomic():
                    upload_product.mpn = data['mpn']
                    upload_product.brand = data['brand']
                    upload_product.uploaded_category_name = data['category']
                    upload_product.supplier_price_per_unit = data['supplier_price']
                    if category_settings:
                        upload_product.min_margin_level = category_settings.min_margin_level
                        upload_product.x_percent_competitor_price = category_settings.x_percent_competitor_price
                        upload_product.shipping_price = category_settings.shipping_price
                    upload_product.save()

                logger.info(f"Scraping offers for EAN {data['ean']} ({index + 1}/{len(product_data)})")
                offers = scraper.scrape_product(data['ean'])
                filtered_offers = []
                for offer in offers:
                    delivery_status = offer.get('delivery_status')
                    mapping = delivery_mapping_lookup.get(delivery_status, {'exclude': False, 'days': ''})
                    if not mapping['exclude']:
                        offer['delivery_days_at_scrape_time'] = mapping['days']
                        filtered_offers.append(offer)
                    else:
                        logger.debug(
                            f"Excluding offer with delivery status '{delivery_status}' for EAN {current_product_ean}")
                offers = filtered_offers

                min_price_with_shipping = None
                max_price_with_shipping = None
                min_price_without_shipping = None
                max_price_without_shipping = None
                name_of_competitor_min_price_with_shipping = None
                name_of_competitor_min_price_without_shipping = None
                name_of_competitor_max_price_with_shipping = None
                name_of_competitor_max_price_without_shipping = None
                proposed_price_without_shipping = None
                proposed_price_with_shipping = None
                computed_margin = None
                applied_rule = None
                red_flag_below_buying_price = False

                successful_offers_list = [o for o in offers if o.get('status') == 'success']
                if successful_offers_list:
                    for offer in successful_offers_list:
                        offer['total_price'] = Decimal(str(offer.get('total_price', '0.00')))
                        offer['price'] = Decimal(str(offer.get('price', '0.00')))
                    sorted_offers_total_price = sorted(successful_offers_list, key=lambda x: x['total_price'])
                    sorted_offers_price_only = sorted(successful_offers_list, key=lambda x: x['price'])
                    min_offer_with_shipping = sorted_offers_total_price[0]
                    max_offer_with_shipping = sorted_offers_total_price[-1]
                    min_price_with_shipping = min_offer_with_shipping['total_price']
                    max_price_with_shipping = max_offer_with_shipping['total_price']
                    name_of_competitor_min_price_with_shipping = min_offer_with_shipping.get('website')
                    name_of_competitor_max_price_with_shipping = max_offer_with_shipping.get('website')
                    min_offer_without_shipping = sorted_offers_price_only[0]
                    max_offer_without_shipping = sorted_offers_price_only[-1]
                    min_price_without_shipping = min_offer_without_shipping['price']
                    max_price_without_shipping = max_offer_without_shipping['price']
                    name_of_competitor_min_price_without_shipping = min_offer_without_shipping.get('website')
                    name_of_competitor_max_price_without_shipping = max_offer_without_shipping.get('website')

                upload_product.min_price_with_shipping = min_price_with_shipping
                upload_product.min_price_without_shipping = min_price_without_shipping
                upload_product.name_of_competitor_min_price_with_shipping = name_of_competitor_min_price_with_shipping
                upload_product.name_of_competitor_min_price_without_shipping = name_of_competitor_min_price_without_shipping
                upload_product.max_price_with_shipping = max_price_with_shipping
                upload_product.max_price_without_shipping = max_price_without_shipping
                upload_product.name_of_competitor_max_price_with_shipping = name_of_competitor_max_price_with_shipping
                upload_product.name_of_competitor_max_price_without_shipping = name_of_competitor_max_price_without_shipping

                supplier_price = upload_product.supplier_price_per_unit
                min_margin_level = upload_product.min_margin_level
                x_percent_comp_price = upload_product.x_percent_competitor_price
                shipping_cost_rule = upload_product.shipping_price
                # if (supplier_price is not None and supplier_price > 0 and
                #         min_margin_level is not None and
                #         min_price_without_shipping is not None and
                #         x_percent_comp_price is not None):
                #     price_from_x_percent_comp = min_price_without_shipping * (x_percent_comp_price / Decimal('100'))
                #     price_from_margin = supplier_price * (Decimal('1') + min_margin_level / Decimal('100'))
                #     if supplier_price > 0:
                #         x_percent_price_margin_calculated = ((
                #                                                          price_from_x_percent_comp - supplier_price) / supplier_price) * Decimal(
                #             '100')
                #     else:
                #         x_percent_price_margin_calculated = Decimal('-999999')
                #     if x_percent_price_margin_calculated > min_margin_level:
                #         proposed_price_without_shipping = max(price_from_x_percent_comp, price_from_margin)
                #         applied_rule = 1
                #     else:
                #         if min_price_without_shipping is not None and min_price_without_shipping > supplier_price:
                #             proposed_price_without_shipping = min_price_without_shipping
                #             applied_rule = 2
                #         else:
                #             proposed_price_without_shipping = None
                #             applied_rule = 2
                #             logger.warning(
                #                 f"Rule 2 'fail' for EAN {current_product_ean}: Cannot match competitor price without loss.")
                # else:
                #     logger.warning(
                #         f"Missing data for pricing rules for EAN {current_product_ean}. Skipping proposed price calculation.")
                # if proposed_price_without_shipping is not None:
                #     proposed_price_with_shipping = proposed_price_without_shipping + (
                #         shipping_cost_rule if shipping_cost_rule is not None else Decimal('0.00'))
                #     if supplier_price is not None and supplier_price > 0:
                #         computed_margin = ((proposed_price_without_shipping / supplier_price) - Decimal('1')) * Decimal(
                #             '100')
                #     else:
                #         computed_margin = None
                # else:
                #     proposed_price_with_shipping = None
                #     computed_margin = None

                # Check if we have all required data for pricing calculations
                if (supplier_price is not None and supplier_price > 0 and
                        min_margin_level is not None and
                        min_price_with_shipping is not None and
                        x_percent_comp_price is not None and
                        shipping_cost_rule is not None):

                    logger.info(f"Starting pricing calculation for EAN {current_product_ean}")

                    # Step 1: Calculate our minimum required price with shipping
                    our_min_price_with_margin = supplier_price * (Decimal('1') + min_margin_level / Decimal('100'))
                    our_min_price_with_shipping = our_min_price_with_margin + shipping_cost_rule

                    # Step 2: Calculate 95% of competitor's total price (with shipping)
                    competitor_95_percent_price = min_price_with_shipping * (x_percent_comp_price / Decimal('100'))

                    # Step 3: Check for edge case - would we sell below buying price?
                    competitor_95_price_without_shipping = competitor_95_percent_price - shipping_cost_rule

                    if competitor_95_price_without_shipping < supplier_price:
                        # Edge case: Even at 95% of competitor price, we'd sell at a loss
                        red_flag_below_buying_price = True
                        proposed_price_without_shipping = None
                        proposed_price_with_shipping = None
                        computed_margin = None
                        applied_rule = None

                        logger.warning(
                            f"RED FLAG for EAN {current_product_ean}: 95% competitor price ({competitor_95_price_without_shipping}) below buying price ({supplier_price})")

                    else:
                        # Step 4: Apply pricing rules
                        if our_min_price_with_shipping <= competitor_95_percent_price:
                            # Rule 1: We can achieve our margin and stay competitive
                            # Use 95% of competitor price to maximize margin
                            proposed_price_with_shipping = competitor_95_percent_price
                            applied_rule = 1

                            logger.info(
                                f"Applied Rule 1 for EAN {current_product_ean}: Using 95% competitor price ({competitor_95_percent_price})")

                        else:
                            # Rule 2: Our margin price exceeds 95% of competitor price
                            if our_min_price_with_shipping >= min_price_with_shipping:
                                # Rule 2a: Our price >= lowest competitor price
                                # Match the lowest competitor price
                                proposed_price_with_shipping = min_price_with_shipping
                                applied_rule = 2

                                logger.info(
                                    f"Applied Rule 2a for EAN {current_product_ean}: Matching competitor price ({min_price_with_shipping})")

                            else:
                                # Rule 2b: Our price < lowest competitor price
                                # Use our margin price
                                proposed_price_with_shipping = our_min_price_with_shipping
                                applied_rule = 2

                                logger.info(
                                    f"Applied Rule 2b for EAN {current_product_ean}: Using our margin price ({our_min_price_with_shipping})")

                        # Step 5: Calculate final values
                        if proposed_price_with_shipping is not None:
                            proposed_price_without_shipping = proposed_price_with_shipping - shipping_cost_rule

                            # Calculate actual margin percentage
                            if supplier_price > 0:
                                computed_margin = ((
                                                               proposed_price_without_shipping - supplier_price) / supplier_price) * Decimal(
                                    '100')
                            else:
                                computed_margin = None

                            logger.info(f"Final pricing for EAN {current_product_ean}: "
                                        f"Price without shipping: {proposed_price_without_shipping}, "
                                        f"Price with shipping: {proposed_price_with_shipping}, "
                                        f"Margin: {computed_margin}%, Rule: {applied_rule}")

                else:
                    logger.warning(f"Missing required data for pricing calculation for EAN {current_product_ean}. "
                                   f"Supplier price: {supplier_price}, Min margin: {min_margin_level}, "
                                   f"Min competitor price: {min_price_with_shipping}, X percent: {x_percent_comp_price}, "
                                   f"Shipping cost: {shipping_cost_rule}")
                upload_product.proposed_price_without_shipping = proposed_price_without_shipping
                upload_product.proposed_price_with_shipping = proposed_price_with_shipping
                upload_product.computed_margin = computed_margin
                upload_product.applied_rule = applied_rule
                upload_product.red_flag_below_buying_price = red_flag_below_buying_price
                upload_product.save()
                upload_product.mark_as_processed()

                offers_created = 0
                offers_failed = 0
                if offers:
                    for offer_data in offers:
                        try:
                            with transaction.atomic():
                                ProductOffer.objects.create(
                                    upload_excel=upload,
                                    product=product,
                                    website=offer_data.get('website', 'Unknown'),
                                    rating=offer_data.get('rating', 0),
                                    delivery_status=offer_data.get('delivery_status', ''),
                                    delivery_days_at_scrape_time=offer_data.get('delivery_days_at_scrape_time', ''),
                                    price=offer_data.get('price'),
                                    shipping=offer_data.get('shipping', Decimal('0.00')),
                                    total_price=offer_data.get('total_price'),
                                    status=offer_data.get('status', 'success'),
                                    error_message=offer_data.get('error_message', '')
                                )
                                if offer_data.get('status') == 'success':
                                    offers_created += 1
                                else:
                                    offers_failed += 1
                        except Exception as e:
                            logger.error(f"Error saving offer for {data['ean']}: {str(e)}")
                            offers_failed += 1

                session.products_processed = index + 1
                session.offers_found += offers_created
                session.errors_encountered += offers_failed
                session.save(update_fields=['products_processed', 'offers_found', 'errors_encountered'])

                if index < len(product_data) - 1:
                    time.sleep(float(delay_seconds))

            except Exception as e:
                logger.error(f"Error processing EAN {data['ean']}: {str(e)}")
                upload_product.error_message = str(e)
                upload_product.save(update_fields=['error_message'])

                session.products_processed = index + 1
                session.errors_encountered += 1
                session.save(update_fields=['products_processed', 'errors_encountered'])

                continue

        # FINAL CALCULATIONS AND SAVE
        upload.successful_products = UploadProduct.objects.filter(upload_excel=upload,
                                                                  error_message__isnull=True).count()
        upload.failed_products = UploadProduct.objects.filter(upload_excel=upload, error_message__isnull=False).count()
        upload.successful_offers = ProductOffer.objects.filter(upload_excel=upload, status='success').count()
        upload.failed_offers = ProductOffer.objects.filter(upload_excel=upload, status='failed').count()

        avg_margin_result = UploadProduct.objects.filter(
            upload_excel=upload,
            computed_margin__isnull=False
        ).aggregate(
            avg_margin=Avg('computed_margin')
        )
        upload.average_computed_margin = avg_margin_result['avg_margin']
        upload.save(update_fields=['successful_products', 'failed_products', 'successful_offers', 'failed_offers', 'average_computed_margin'])

        upload.mark_as_completed()

        session.end_session()
        logger.info(f"Completed processing upload: {upload_id}")
        process_next_pending_upload.delay()
        return {
            'upload_id': str(upload_id),
            'total_products': upload.total_products,
            'successful_products': upload.successful_products,
            'failed_products': upload.failed_products,
            'successful_offers': upload.successful_offers,
            'failed_offers': upload.failed_offers
        }

    except UploadExcel.DoesNotExist:
        logger.error(f"Upload {upload_id} not found")
        raise
    except Exception as e:
        logger.error(f"Error processing upload {upload_id}: {str(e)}")
        try:
            upload = UploadExcel.objects.get(id=upload_id)
            upload.mark_as_failed(str(e))
            if 'session' in locals():
                session.end_session()
        except Exception:
            pass
        raise self.retry(exc=e, countdown=60)

@shared_task
def process_next_pending_upload():
    """
    Task to find and process the next pending Excel upload.
    This is called automatically after an upload is completed or failed.
    """
    try:
        pending_upload = UploadExcel.objects.filter(status='pending').order_by('uploaded_at').first()
        if pending_upload:
            process_excel_file.delay(pending_upload.id)
            logger.info(f"Triggered processing for next pending upload: {pending_upload.id}")
        else:
            logger.info("No pending uploads found")
    except Exception as e:
        logger.error(f"Error in process_next_pending_upload: {str(e)}")


@shared_task
def cleanup_old_sessions():
    """
    Cleans up old scraping sessions that were never properly closed.
    """
    older_than = timezone.now() - timezone.timedelta(hours=24)
    sessions_to_cleanup = ScrapingSession.objects.filter(
        status='running', started_at__lt=older_than
    )
    if sessions_to_cleanup.exists():
        logger.warning(f"Found {sessions_to_cleanup.count()} old sessions to clean up.")
        for session in sessions_to_cleanup:
            session.end_session()
            session.upload_excel.mark_as_failed("Session timed out after 24 hours.")


@shared_task
def test_celery():
    """Simple test task to verify Celery is working"""
    logger.info("Celery test task received!")
    return "Celery is working!"


@shared_task
def generate_summary_report(upload_id):
    """
    Task to generate a summary report for a completed upload.
    This is a placeholder and will be implemented later.
    """
    logger.info(f"Generating summary report for upload: {upload_id}")
    # Implementation will go here
    return f"Report for upload {upload_id} is ready."