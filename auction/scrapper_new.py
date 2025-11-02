import os
import time
import requests
import json
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from urllib.parse import urljoin

def wait_for_download_complete(download_dir, timeout=60):
    """
    Waits for a download to complete in the given directory.
    Returns the path to the downloaded file.
    """
    seconds = 0
    while seconds < timeout:
        # Check for a .crdownload file, which indicates a download is in progress
        in_progress_files = [f for f in os.listdir(download_dir) if f.endswith('.crdownload')]
        if not in_progress_files:
            # If no .crdownload files, check for a new file that is not a .crdownload file
            files = sorted([os.path.join(download_dir, f) for f in os.listdir(download_dir)], key=os.path.getmtime)
            if files:
                latest_file = files[-1]
                # Check if the file was modified recently
                if time.time() - os.path.getmtime(latest_file) < 5:
                    return latest_file
        time.sleep(1)
        seconds += 1
    return None

from config import FORTHCOMING_AUCTIONS_URL, OUTPUT_DIR, PDF_TMP_DIR, RETAIN_PDFS
from utils import extract_data_from_pdf, setup_directories, load_seen, save_seen
from notifications import send_email_alert

API_URL = "https://www.mstcindia.co.in/mstcwebservice/Service.svc/getScrollMsg/BPL"

HEADERS = {
    'Accept': 'application/json, text/plain, */*',
    'Accept-Encoding': 'gzip, deflate, br, zstd',
    'Accept-Language': 'en-US,en;q=0.9',
    'Connection': 'keep-alive',
    'Cookie': 'ASP.NET_SessionId=lwlsnpm5fsxhuexnp25yjffp',
    'Host': 'www.mstcindia.co.in',
    'Referer': 'https://www.mstcindia.co.in/contenthindi/Forthcoming_e_Auctions_For_All_regionshindi.aspx',
    'Sec-Ch-Ua': '"Chromium";v="142", "Microsoft Edge";v="142", "Not_A Brand";v="99"',
    'Sec-Ch-Ua-Mobile': '?0',
    'Sec-Ch-Ua-Platform': '"Windows"',
    'Sec-Fetch-Dest': 'empty',
    'Sec-Fetch-Mode': 'cors',
    'Sec-Fetch-Site': 'same-origin',
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0'
}

def _create_driver(headless=True, driver_path=None, download_dir=None):
    """Create and return a Chrome webdriver instance."""
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")

    if download_dir:
        prefs = {
            "download.default_directory": download_dir,
            "download.prompt_for_download": False,
            "download.directory_upgrade": True,
            "plugins.always_open_pdf_externally": True  # It will not show PDF directly in chrome
        }
        options.add_experimental_option("prefs", prefs)

    if driver_path:
        svc = Service(driver_path)
        driver = webdriver.Chrome(service=svc, options=options)
    else:
        driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(120)
    return driver

def get_auction_data():
    """
    Fetches auction data from the API.
    """
    print("Fetching auction data from API...")
    try:
        response = requests.get(API_URL, headers=HEADERS)
        response.raise_for_status()
        data = response.json()
        if isinstance(data, list) and len(data) > 0:
            first_item = data[0]
            if isinstance(first_item, dict) and 'auction' in first_item:
                return first_item['auction']
        print("Could not find 'auction' key in the expected structure.")
        return []
    except requests.exceptions.RequestException as e:
        print(f"Error fetching auction data: {e}")
        return []
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON: {e}")
        return []


def scrape_new_auctions(headless=True, driver_path=None, out_dir=None):
    """
    Orchestrator for the new scraper.
    """
    out_dir = out_dir or OUTPUT_DIR
    pdf_dir = os.path.join(out_dir, "pdfs_tmp")
    setup_directories(out_dir)
    setup_directories(pdf_dir)

    auctions = get_auction_data()
    if not auctions:
        print("No auctions found.")
        return []

    seen_auctions = load_seen(out_dir)
    new_auctions = []

    driver = _create_driver(headless=headless, driver_path=driver_path, download_dir=pdf_dir)
    try:
        for auction in auctions:
            auction_id = auction.get('id')
            if not auction_id or auction_id in seen_auctions:
                continue

            print(f"Processing new auction: {auction_id}")

            try:
                # Navigate to the page on the old website that contains the download form
                # This URL may need to be adjusted
                driver.get(f"https://www.mstcecommerce.com/auctionhome/Auction_Display.aspx?Auction_ID={auction_id}")

                # Find the form and submit it
                # The user provided this XPath: //*[@id="pdffrm"]
                form = driver.find_element(By.XPATH, "//*[@id='pdffrm']")
                form.submit()

                downloaded_file_path = wait_for_download_complete(pdf_dir)
                if downloaded_file_path:
                    print(f"Successfully downloaded PDF for auction {auction_id} to {downloaded_file_path}")
                    new_file_path = os.path.join(pdf_dir, f"auction_{auction_id}.pdf")
                    os.rename(downloaded_file_path, new_file_path)
                    
                    new_auctions.append(auction_id)
                    seen_auctions.append(auction_id)
                else:
                    print(f"Download failed for auction {auction_id}")

            except Exception as e:
                print(f"Could not download PDF for auction {auction_id}: {e}")
                continue

        save_seen(out_dir, seen_auctions)
        return new_auctions

    finally:
        driver.quit()

if __name__ == '__main__':
    scrape_new_auctions()
