import requests
from bs4 import BeautifulSoup
import time
import logging
from typing import List, Dict, Optional, Tuple
from decimal import Decimal, InvalidOperation
from django.conf import settings
import re

logger = logging.getLogger(__name__)


class ToppreiseScraper:
    """
    Web scraper for Toppreise.ch price comparison website.
    Extracts product offers including price, shipping, website information,
    and delivery status by mimicking a specific POST request for availability.
    """

    def __init__(self):
        self.base_url = "https://www.toppreise.ch/chercher"
        self.session = requests.Session()
        self.setup_headers()

        # Configuration from settings
        self.delay = getattr(settings, 'SCRAPING_DELAY', 2)
        self.timeout = getattr(settings, 'REQUEST_TIMEOUT', 30)
        self.max_retries = getattr(settings, 'MAX_RETRIES', 3)

    def setup_headers(self):
        """Setup HTTP headers to mimic a real browser"""
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        })

    def scrape_product(self, ean_code: str) -> List[Dict]:
        """
        Scrape all offers for a given EAN code from Toppreise.ch

        Args:
            ean_code (str): Product EAN code to search for

        Returns:
            List[Dict]: List of offer dictionaries with price, shipping, website info, and delivery status.
        """
        logger.info(f"Starting scrape for EAN: {ean_code}")

        try:
            # Get the HTML content
            html_content = self._fetch_page(ean_code)
            if not html_content:
                logger.error(f"Failed to fetch page for EAN: {ean_code}")
                return []

            # Parse offers from HTML
            offers = self._parse_offers(html_content, ean_code)
            logger.info(f"Found {len(offers)} offers for EAN: {ean_code}")

            # Add delay between requests
            time.sleep(self.delay)

            return offers

        except Exception as e:
            logger.error(f"Error scraping EAN {ean_code}: {str(e)}")
            return []

    def _fetch_page(self, ean_code: str) -> Optional[str]:
        """
        Fetch the HTML page for a given EAN code

        Args:
            ean_code (str): EAN code to search for

        Returns:
            Optional[str]: HTML content or None if failed
        """
        url = f"{self.base_url}?q={ean_code}&cid="

        for attempt in range(self.max_retries):
            try:
                logger.debug(f"Fetching URL: {url} (attempt {attempt + 1})")

                response = self.session.get(
                    url,
                    timeout=self.timeout,
                    allow_redirects=True
                )

                if response.status_code == 200:
                    logger.debug(f"Successfully fetched page for EAN: {ean_code}")
                    return response.text
                else:
                    logger.warning(f"HTTP {response.status_code} for EAN: {ean_code}")

            except requests.exceptions.RequestException as e:
                logger.warning(f"Request failed for EAN {ean_code} (attempt {attempt + 1}): {str(e)}")

                if attempt < self.max_retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff

        logger.error(f"Failed to fetch page for EAN: {ean_code} after {self.max_retries} attempts")
        return None

    def _parse_offers(self, html_content: str, ean_code: str) -> List[Dict]:
        """
        Parse offer blocks from HTML content

        Args:
            html_content (str): HTML content to parse
            ean_code (str): EAN code being processed (for logging)

        Returns:
            List[Dict]: List of parsed offers
        """
        try:
            soup = BeautifulSoup(html_content, 'html.parser')

            # Find all offer content divs (based on VBA macro logic)
            offer_divs = soup.find_all('div', class_='offercontent')

            if not offer_divs:
                logger.warning(f"No offer divs found for EAN: {ean_code}")
                return []

            offers = []
            for i, offer_div in enumerate(offer_divs):
                try:
                    offer_data = self._parse_single_offer(offer_div, ean_code, i)
                    if offer_data:
                        offers.append(offer_data)
                except Exception as e:
                    logger.error(f"Error parsing offer {i} for EAN {ean_code}: {str(e)}")
                    continue

            return offers

        except Exception as e:
            logger.error(f"Error parsing HTML for EAN {ean_code}: {str(e)}")
            return []

    def _parse_single_offer(self, offer_div, ean_code: str, offer_index: int) -> Optional[Dict]:
        """
        Parse a single offer div to extract price, shipping, website, rating, and delivery status info.
        """
        try:
            offer_data = {
                'website': '',
                'price': Decimal('0.00'),
                'shipping': Decimal('0.00'),
                'total_price': Decimal('0.00'),
                'rating': None,
                'delivery_status': 'Unknown',
                'status': 'success'
            }

            # Extract website name
            website = self._extract_website(offer_div)
            offer_data['website'] = website if website else 'Unknown'

            # Extract total price (price + shipping as displayed)
            total_price_incl_shipping = self._extract_price(offer_div)
            if total_price_incl_shipping is None:
                logger.warning(f"No price found for offer {offer_index} of EAN {ean_code}")
                return None

            # Extract shipping cost
            shipping = self._extract_shipping(offer_div)

            offer_data['total_price'] = total_price_incl_shipping
            offer_data['shipping'] = shipping

            # Adjust price to exclude shipping
            offer_data['price'] = total_price_incl_shipping - shipping

            # Extract rating
            rating = self._extract_rating(offer_div)
            offer_data['rating'] = rating

            # Extract delivery status using the VBA macro's POST request logic
            offer_data['delivery_status'] = self._extract_delivery_status(offer_div, ean_code)

            logger.debug(f"Parsed offer {offer_index} for EAN {ean_code}: {offer_data}")
            return offer_data

        except Exception as e:
            logger.error(f"Error parsing offer {offer_index} for EAN {ean_code}: {str(e)}")
            return {
                'website': 'Unknown',
                'price': Decimal('0.00'),
                'shipping': Decimal('0.00'),
                'total_price': Decimal('0.00'),
                'rating': None,
                'delivery_status': 'Error fetching status',  # Indicate failure in status fetch
                'status': 'failed',
                'error_message': str(e)
            }

    def _extract_website(self, offer_div) -> Optional[str]:
        """
        Extracts the website name from the Plugin_ShopLogo img title/alt attribute.
        """
        try:
            # Try to get from Plugin_ShopLogo's img title attribute first (most specific)
            shop_logo_div = offer_div.find('div', class_='Plugin_ShopLogo')
            if shop_logo_div:
                img_tag = shop_logo_div.find('img')
                if img_tag and img_tag.get('title'):
                    website = img_tag['title'].strip()
                    if website:
                        website = re.sub(r'\s+', ' ', website)  # Remove extra whitespace
                        return website

            # Fallback to Plugin_Image alt attribute if title is not found
            plugin_images = offer_div.find_all(class_='Plugin_Image')
            if plugin_images:
                last_image = plugin_images[-1]
                img_tag = last_image.find('img')
                if img_tag and img_tag.get('alt'):
                    website = img_tag['alt'].strip()
                    website = re.sub(r'\s+', ' ', website)
                    return website

            # Further fallback: try to find website name in other generic elements
            website_elements = offer_div.find_all(['a', 'span', 'div'],
                                                  class_=re.compile(r'(shop|website|store)', re.I))
            for element in website_elements:
                text = element.get_text(strip=True)
                if text and len(text) < 100:  # Limit length to avoid capturing large blocks of text
                    return text

            return None

        except Exception as e:
            logger.error(f"Error extracting website name: {str(e)}")
            return None

    def _extract_rating(self, offer_div) -> Optional[float]:
        """
        Extracts rating information from the offer_div.
        """
        try:
            # Original logic from _extract_website, adapted to parse numeric rating if present
            plugin_images = offer_div.find_all(class_='Plugin_Image')
            if plugin_images:
                last_image = plugin_images[-1]
                img_tag = last_image.find('img')
                if img_tag and img_tag.get('alt'):
                    text_value = img_tag['alt'].strip()
                    try:
                        rating_match = re.search(r'(\d+(\.\d+)?)', text_value)
                        if rating_match:
                            return float(rating_match.group(1))
                    except (AttributeError, ValueError):
                        pass

            # Look for elements with 'aria-label' containing rating text
            aria_label_elements = offer_div.find_all(
                attrs={'aria-label': re.compile(r'rated (\d+(\.\d+)?) out of 5 stars', re.I)})
            for element in aria_label_elements:
                match = re.search(r'rated (\d+(\.\d+)?) out of 5 stars', element['aria-label'], re.I)
                if match:
                    return float(match.group(1))

            # Find a div with a class indicating star rating width
            star_rating_div = offer_div.find('div', class_='Plugin_StarRating')
            if star_rating_div:
                inner_star_element = star_rating_div.find('span', style=re.compile(r'width:'))
                if inner_star_element and inner_star_element.get('style'):
                    width_style = inner_star_element['style']
                    match = re.search(r'width:\s*(\d+(\.\d+)?)%', width_style)
                    if match:
                        percentage = float(match.group(1))
                        # Assuming a 5-star rating system, convert percentage to a 0-5 scale
                        rating = (percentage / 100) * 5
                        return round(rating, 2)

            # Look for direct text within common rating classes
            rating_elements = offer_div.find_all(['span', 'div'],
                                                 class_=re.compile(r'(rating|star-rating|score)', re.I))
            for element in rating_elements:
                text = element.get_text(strip=True)
                match = re.search(r'(\d+(\.\d+)?)(/\d+)?', text)
                if match:
                    if '/' in match.group(0):
                        parts = match.group(0).split('/')
                        if len(parts) == 2 and parts[1].isdigit() and float(parts[1]) > 0:
                            return round(float(parts[0]) / float(parts[1]) * 5, 2)
                        else:
                            return float(parts[0])
                    else:
                        return float(match.group(1))

            return None

        except Exception as e:
            logger.error(f"Error extracting rating: {str(e)}")
            return None

    def _extract_price(self, offer_div) -> Optional[Decimal]:
        """
        Extract price from shippingPrice Plugin_Price element
        """
        try:
            shipping_price_divs = offer_div.find_all(class_='shippingPrice')
            for shipping_price_div in shipping_price_divs:
                plugin_price_elements = shipping_price_div.find_all(class_='Plugin_Price')
                if plugin_price_elements:
                    price_text = plugin_price_elements[0].get_text(strip=True)
                    return self._parse_currency(price_text)

            # Fallback: look for other price indicators
            price_elements = offer_div.find_all(['span', 'div'], class_=re.compile(r'price', re.I))
            for element in price_elements:
                price_text = element.get_text(strip=True)
                parsed_price = self._parse_currency(price_text)
                if parsed_price is not None and parsed_price > 0:
                    return parsed_price

            return None

        except Exception as e:
            logger.error(f"Error extracting price: {str(e)}")
            return None

    def _extract_shipping(self, offer_div) -> Decimal:
        """
        Extract shipping cost from shippingText element
        """
        try:
            shipping_price_divs = offer_div.find_all(class_='shippingPrice')
            for shipping_price_div in shipping_price_divs:
                shipping_text_elements = shipping_price_div.find_all(class_='shippingText')
                if shipping_text_elements:
                    shipping_text = shipping_text_elements[0].get_text(strip=True)

                    # Remove common shipping text prefixes
                    shipping_text = re.sub(r'inclus expédition:', '', shipping_text, flags=re.I)
                    shipping_text = re.sub(r'shipping:', '', shipping_text, flags=re.I)
                    shipping_text = re.sub(r'livraison:', '', shipping_text, flags=re.I)

                    parsed_shipping = self._parse_currency(shipping_text)
                    return parsed_shipping if parsed_shipping is not None else Decimal('0.00')

            return Decimal('0.00')

        except Exception as e:
            logger.error(f"Error extracting shipping: {str(e)}")
            return Decimal('0.00')

    def _extract_delivery_status(self, offer_div, ean_code: str) -> str:
        """
        Extracts delivery status by making a POST request as per the VBA macro.
        """
        try:
            # Get o_ait_ch from the parent element's ID
            parent_id = offer_div.parent.get('id')
            o_ait_ch = None
            if parent_id and '_' in parent_id:
                o_ait_ch = parent_id.split('_')[-1]

            # Get o_ait_oid from the outerHTML of the parent element
            # This is a bit brittle as it relies on outerhtml regex, but directly mimics VBA
            o_ait_oid = None
            parent_outerhtml = str(offer_div.parent)  # Convert Tag object to string for regex
            oid_match = re.search(r'oid=([^&"\s]+)', parent_outerhtml)
            if oid_match:
                o_ait_oid = oid_match.group(1)

            if not o_ait_ch or not o_ait_oid:
                logger.warning(
                    f"Could not extract o_ait_ch or o_ait_oid for EAN {ean_code}. Skipping delivery status fetch.")
                return "Status Not Available (Internal ID Missing)"

            # Mimic the SendPostRequest VBA function
            url = "https://www.toppreise.ch/plugins/offer/AvailabilityInformationTooltip"
            post_data = {
                'o_ait_ch': o_ait_ch,
                'o_ait_oid': o_ait_oid,
                'lang': 'en'
            }

            # Set headers as seen in VBA, crucial for API requests
            headers = {
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'Accept': 'text/html, */*; q=0.01',
                'Accept-Encoding': 'gzip, deflate, br, zstd',
                'Accept-Language': 'en-US,en;q=0.9',
                'Origin': 'https://www.toppreise.ch',
                'Referer': f"https://www.toppreise.ch/chercher?q={ean_code}&cid=",
                'User-Agent': self.session.headers['User-Agent'],  # Use the same user agent
                'X-Requested-With': 'XMLHttpRequest'
            }

            logger.debug(f"Fetching delivery status for EAN {ean_code} with o_ait_ch={o_ait_ch}, o_ait_oid={o_ait_oid}")
            response = self.session.post(url, data=post_data, headers=headers, timeout=self.timeout)

            if response.status_code == 200:
                response_text = response.text
                # Parse the response text as per VBA macro
                status_match = re.search(r'col bold[^>]*>(.*?)</div>', response_text)
                if status_match:
                    return status_match.group(1).strip()
                else:
                    logger.warning(
                        f"Delivery status text not found in POST response for EAN {ean_code}. Response: {response_text[:200]}...")
                    return "Status Not Parsed (Response Format Changed)"
            else:
                logger.warning(
                    f"Failed to fetch delivery status via POST for EAN {ean_code}. HTTP Status: {response.status_code}")
                return f"Status Fetch Failed (HTTP {response.status_code})"

        except requests.exceptions.RequestException as e:
            logger.error(f"POST request for delivery status failed for EAN {ean_code}: {str(e)}")
            return "Status Fetch Failed (Network Error)"
        except Exception as e:
            logger.error(f"Error in _extract_delivery_status for EAN {ean_code}: {str(e)}")
            return "Status Extraction Error"

    def _parse_currency(self, currency_text: str) -> Optional[Decimal]:
        """
        Parse currency text to extract decimal value
        Handles various formats like "CHF 123.45", "123,45", "123.45", etc.
        """
        if not currency_text:
            return None

        try:
            # Remove currency symbols and common text
            clean_text = re.sub(r'[^\d.,\-]', '', currency_text)

            if not clean_text:
                return None

            # Handle different decimal separators
            if ',' in clean_text and '.' in clean_text:
                # Format like "1,234.56" or "1.234,56"
                if clean_text.rfind(',') > clean_text.rfind('.'):
                    # European format: "1.234,56"
                    clean_text = clean_text.replace('.', '').replace(',', '.')
                else:
                    # US format: "1,234.56"
                    clean_text = clean_text.replace(',', '')
            elif ',' in clean_text:
                # Could be thousand separator or decimal separator
                if len(clean_text.split(',')[-1]) == 3 and clean_text.count(',') > 1:
                    clean_text = clean_text.replace(',', '')
                else:
                    clean_text = clean_text.replace(',', '.')

            # Convert to Decimal
            value = Decimal(clean_text)
            return value if value >= 0 else None

        except (InvalidOperation, ValueError) as e:
            logger.debug(f"Could not parse currency '{currency_text}': {str(e)}")
            return None

    def test_single_ean(self, ean_code: str) -> Dict:
        """
        Test scraping for a single EAN code (for development/debugging)

        Args:
            ean_code (str): EAN code to test

        Returns:
            Dict: Test results including offers and any errors
        """
        logger.info(f"Testing scrape for EAN: {ean_code}")

        start_time = time.time()
        offers = self.scrape_product(ean_code)
        end_time = time.time()

        return {
            'ean_code': ean_code,
            'offers': offers,
            'offers_count': len(offers),
            'processing_time': round(end_time - start_time, 2),
            'success': len(offers) > 0
        }


# Convenience function for easy import
def scrape_toppreise_product(ean_code: str) -> List[Dict]:
    """
    Convenience function to scrape a single product

    Args:
        ean_code (str): EAN code to scrape

    Returns:
        List[Dict]: List of offers found
    """
    scraper = ToppreiseScraper()
    return scraper.scrape_product(ean_code)


# Function for testing scraper functionality
def test_scraper_with_sample_eans(ean):
    """Test the scraper with the provided sample EAN codes"""

    ean = ean.strip()
    scraper = ToppreiseScraper()
    results = []

    result = scraper.test_single_ean(ean)


    return result

# test_scraper_with_sample_eans('3282770030068')

