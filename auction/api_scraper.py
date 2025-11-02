import logging
import os
import re
import requests
from typing import List, Dict, Any
from urllib.parse import urljoin

from config import OUTPUT_DIR, RETAIN_PDFS, EMAIL_ATTACH_PDF
from utils import extract_data_from_pdf, save_seen, load_seen
from notifications import send_email_alert

logger = logging.getLogger(__name__)

# Constants derived from user-provided information
BASE_API_URL = "https://www.mstcindia.co.in/mstcwebservice/Service.svc/getScrollMsg/"
PDF_URL = "https://www.mstcecommerce.com/auctionhome/mstc/auction_detailed_report_pdf.jsp"
PDF_URL_TEMPLATE = "https://www.mstcecommerce.com/auctionhome/AuctionDisplay.aspx?Auction_ID={}"

# List of regions to scrape, from user's network log
REGIONS = [
    "HO", "BBR", "BPL", "BLR", "CDG", "ERO", "GHY", "HYD", "JPR", "LKO",
    "NRO", "RNC", "RPR", "SRO", "TVC", "VAD", "BZA", "VZG", "WRO", "PTN"
]

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0',
    'Referer': 'https://www.mstcindia.co.in/contenthindi/Forthcoming_e_Auctions_For_All_regionshindi.aspx',
}

def fetch_auctions_from_api() -> List[Dict[str, Any]]:
    """Fetches all auction data from the newly discovered API endpoints."""
    all_auctions = []
    for region in REGIONS:
        try:
            api_url = f"{BASE_API_URL}{region}"
            response = requests.get(api_url, headers=HEADERS, timeout=30)
            response.raise_for_status()
            regional_data = response.json()
            
            if regional_data and isinstance(regional_data, list) and 'auction' in regional_data[0]:
                for auction_item in regional_data[0]['auction']:
                    all_auctions.append(auction_item)
        except requests.RequestException as e:
            logger.error(f"Failed to fetch data for region {region}: {e}")
        except (KeyError, IndexError) as e:
            logger.error(f"Unexpected JSON structure for region {region}: {e}")
    return all_auctions

def download_pdf_and_extract_data(logger, auction_id: str) -> Dict[str, Any]:
    """Downloads the PDF for a given auction ID by submitting a form."""
    try:
        form_data = {"auc": auction_id}
        pdf_response = requests.post(PDF_URL, headers=HEADERS, data=form_data, timeout=60)
        pdf_response.raise_for_status()
        pdf_bytes = pdf_response.content

        # Save PDF temporarily to be processed by the existing utility function
        temp_dir = os.path.join(OUTPUT_DIR, "pdfs_tmp")
        os.makedirs(temp_dir, exist_ok=True)
        temp_path = os.path.join(temp_dir, f"auction_catalogue_{auction_id}.pdf")
        
        with open(temp_path, 'wb') as f:
            f.write(pdf_bytes)

        # Use the enhanced PDF extraction logic
        extracted_data = extract_data_from_pdf(temp_path)

        if not RETAIN_PDFS:
            try:
                os.remove(temp_path)
            except OSError as e:
                logger.warning(f"Could not remove temp PDF {temp_path}: {e}")
        
        # Return the first lot's data, assuming one PDF = one main auction
        return extracted_data[0] if extracted_data else {}

    except requests.RequestException as e:
        logger.error(f"Failed to download or process PDF for auction ID {auction_id}: {e}")
    except Exception as e:
        logger.error(f"An unexpected error occurred while processing auction ID {auction_id}: {e}")
    return {}

def run_api_scraper(logger, out_dir: str = OUTPUT_DIR):
    """
    Main orchestrator for the API-based scraper.
    Fetches auction lists, filters them, downloads relevant PDFs, extracts data,
    and sends notifications.
    """
    logger.info("Starting API-based scraper run.")
    seen_auctions = load_seen(out_dir)
    all_api_auctions = fetch_auctions_from_api()
    final_results = []

    logger.info(f"Found {len(all_api_auctions)} total auctions from API.")

    for auction in all_api_auctions:
        auction_id = auction.get("id")
        auction_number_text = auction.get("text", "")

        if not auction_id:
            continue

        pdf_data = download_pdf_and_extract_data(logger, auction_id)
        
        combined_data = {
            "auction_number": auction_number_text,
            "office_region": auction.get("OFF_NAME"),
            "seller_name": auction_number_text.split('/')[2] if '/' in auction_number_text else "",
            "location": auction_number_text.split('/')[4] if len(auction_number_text.split('/')) > 4 else "",
            "opening_date_time": auction.get("opening", "").replace("::", " "),
            "closing_date_time": auction.get("Closing", "").replace("::", " "),
            "base_price": pdf_data.get("base_price", 0.0),
            "emd": pdf_data.get("emd", 0.0),
            "material_scrap_type": pdf_data.get("material_scrap_type", ""),
            "pdf_url": PDF_URL_TEMPLATE.format(auction_id),
            "source_pdf": f"auction_catalogue_{auction_id}.pdf"
        }
        final_results.append(combined_data)

        if auction_id not in seen_auctions:
            logger.info(f"New auction found: {auction_number_text}")
            seen_auctions.append(auction_id)
            subject = f"New MSTC Auction: {auction_number_text}"
            body = f"A new auction has been found.\n\nAuction: {auction_number_text}\nOffice: {combined_data['office_region']}\nClosing: {combined_data['closing_date_time']}\nPDF Link: {combined_data['pdf_url']}"
            
            # Determine attachment path
            attachment_path = None
            if EMAIL_ATTACH_PDF:
                temp_dir = os.path.join(OUTPUT_DIR, "pdfs_tmp")
                attachment_path = os.path.join(temp_dir, f"auction_catalogue_{auction_id}.pdf")
                if not os.path.exists(attachment_path):
                    attachment_path = None # Don't attach if file doesn't exist

            send_email_alert(subject, body, attachments=[attachment_path] if attachment_path else None)

    save_seen(out_dir, seen_auctions)
    logger.info(f"API scraper run finished. Processed {len(final_results)} matching auctions.")
    return final_results