# ...existing code... Config.py

import os

# 2Captcha API key (prefer to set via environment variable)
# Set to your paid 2Captcha key. You can also override with the MSTC_2CAPTCHA_KEY env var.
API_KEY = os.getenv("MSTC_2CAPTCHA_KEY", "0d1766670075135c8fca758e3033bd12")

# URLs
BASE_URL = "https://www.mstcindia.co.in/index_h.aspx"
SEARCH_URL = "https://www.mstcecommerce.com/auctionhome/aucsearch/search.jsp"
FORTHCOMING_AUCTIONS_URL = "https://www.mstcindia.co.in/contenthindi/Forthcoming_e_Auctions_For_All_regionshindi.aspx"

# What to select on the site UI (tweak visible labels if needed)
FILTERS = {
    "auction_types": ["Live Auctions", "Upcoming Auctions"],   # radio/button labels on site
    "categories": ["Electrical items", "Electronic items", "Metal", "Transport Vehicles"],
}

# XPaths / CSS selectors used by the scraper. Adjust if site DOM differs.
XPATHS = {
    # entry/search controls
    "search_button": "//a[contains(text(),'Search Auction') or contains(text(),'Search')]",
    "auction_type_select": "//input[@type='radio' and (contains(@value,'Live') or contains(@value,'Upcoming'))] | //label[contains(.,'Live') or contains(.,'Upcoming')]/preceding::input[1]",
    "category_multi": "//div[contains(@class,'checkboxlist') or contains(@class,'select-item-type')]//input[@type='checkbox'] | //select[@id='category']",
    # captcha controls (image captcha shown in modal)
    "captcha_img": "//img[contains(@src,'captcha') or contains(@id,'captcha') or contains(@class,'captcha')]",
    "captcha_input": "//input[@id='captchaText' or @name='captchaText' or contains(@placeholder,'Verification') or contains(@placeholder,'Enter')]",
    "submit_search": "//button[contains(.,'Search') or contains(@class,'search')] | //input[@type='submit' and @value='Search']",
    # results / download links
    "auction_rows": "//table//tbody//tr | //div[contains(@class,'search-result')]//tr",
    "catalogue_link": ".//a[contains(@href,'.pdf') or contains(text(),'Download PDF') or contains(.,'Download PDF')]",
}

# Local storage / output
# Default output directory renamed to 'P' per user request.
OUTPUT_DIR = os.getenv("MSTC_OUTPUT_DIR", "P")
SEEN_FILE = os.getenv("MSTC_SEEN_FILE", "seen_auctions.json")

# Persistence and retention policy for downloaded PDFs
# If RETAIN_PDFS = False the scraper should parse PDFs from memory/stream and delete file bytes after extraction.
# If you want to keep PDFs, set True and use MAX_KEEP_DAYS to automatically prune older files.
RETAIN_PDFS = os.getenv("MSTC_RETAIN_PDFS", "True").lower() in ("1", "true", "yes")
PDF_TMP_DIR = os.path.join(OUTPUT_DIR, "pdfs_tmp")
MAX_KEEP_DAYS = int(os.getenv("MSTC_MAX_KEEP_DAYS", "30"))  # used only if RETAIN_PDFS is True
MAX_KEEP_FILES = int(os.getenv("MSTC_MAX_KEEP_FILES", "1000"))

# Email (SMTP) settings - prefer environment variables for credentials
SMTP = {
    "host": os.getenv("MSTC_SMTP_HOST", "smtp.gmail.com"),
    "port": int(os.getenv("MSTC_SMTP_PORT", "465")),
    "username": os.getenv("MSTC_SMTP_USER", "officialthapardisposal01@gmail.com"),
    "password": os.getenv("MSTC_SMTP_PASS", "YOUR_SMTP_APP_PASSWORD"),
    "use_ssl": True if os.getenv("MSTC_SMTP_USE_SSL", "True").lower() in ("1", "true", "yes") else False,
    "from_addr": os.getenv("MSTC_SMTP_FROM", os.getenv("MSTC_SMTP_USER", "officialthapardisposal01@gmail.com")),
    "to_addrs": [ addr.strip() for addr in os.getenv("MSTC_NOTIFICATION_TO", "officialthapardisposal01@gmail.com").split(",") ],
}

# Run / scheduling defaults
RUN_INTERVAL_MINUTES = int(os.getenv("MSTC_RUN_INTERVAL_MINUTES", "60"))
LOG_LEVEL = os.getenv("MSTC_LOG_LEVEL", "INFO").upper()

# Small safety settings
REQUEST_TIMEOUT_SECONDS = int(os.getenv("MSTC_REQUEST_TIMEOUT", "60"))
DRIVER_PAGE_LOAD_TIMEOUT = int(os.getenv("MSTC_DRIVER_PAGE_LOAD_TIMEOUT", "120"))

# Helpful constant for the rest of the code to check whether to attach PDFs to emails
EMAIL_ATTACH_PDF = os.getenv("MSTC_EMAIL_ATTACH_PDF", "True").lower() in ("1", "true", "yes")
# ...existing code...