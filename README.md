# MSTC Auction Scraper and Dashboard

A Python-based web scraping project designed to extract auction data from the MSTC India website. It features a scraping server to periodically fetch auction details and PDF catalogues, a data processing pipeline to extract structured information from these PDFs, and a display server with a web dashboard to visualize the aggregated auction data. The project handles CAPTCHA solving using 2Captcha and provides email notifications for new auctions.

## Features:
*   **Automated Web Scraping:** Scrapes auction data from MSTC India.
*   **PDF Catalogue Download & Processing:** Downloads auction PDF catalogues and extracts key information.
*   **CAPTCHA Solving:** Integrates with 2Captcha for automated CAPTCHA resolution.
*   **Data Persistence:** Stores extracted auction data in CSV format.
*   **Web Dashboard:** A FastAPI-based display server with a web interface to view auction data and statistics.
*   **API Endpoints:** Provides API endpoints for triggering scraping and fetching auction data.
*   **Email Notifications:** Notifies users about new auctions (requires SMTP configuration).
*   **Configurable:** Easy-to-configure settings for URLs, XPaths, output directories, and scraping intervals.

## Technologies Used:
*   Python 3.x
*   FastAPI (for web servers)
*   Selenium (for web scraping)
*   2Captcha-Python (for CAPTCHA solving)
*   pdfplumber (for PDF data extraction)
*   Pandas (for data manipulation and storage)
*   Jinja2 (for templating the web dashboard)
*   Uvicorn (ASGI server)
*   NLTK (for text processing in PDF extraction)

## Setup and Installation:

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/your-username/mstc-auction-scraper.git
    cd mstc-auction-scraper
    ```
2.  **Create a virtual environment:**
    ```bash
    python -m venv venv
    ```
3.  **Activate the virtual environment:**
    *   On Windows:
        ```bash
        .\venv\Scripts\activate
        ```
    *   On macOS/Linux:
        ```bash
        source venv/bin/activate
        ```
4.  **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
5.  **Download NLTK data:**
    The project uses NLTK for sentence tokenization. You need to download the `punkt_tab` tokenizer.
    ```python
    import nltk
    nltk.download('punkt_tab')
    ```

## Configuration:
The `config.py` file contains various configurable parameters:
*   `API_KEY`: Your 2Captcha API key. It's recommended to set this via the `MSTC_2CAPTCHA_KEY` environment variable.
*   `OUTPUT_DIR`: Directory where scraped data and PDFs will be stored (default: `P`). Can be set via `MSTC_OUTPUT_DIR` environment variable.
*   `RETAIN_PDFS`: Whether to retain downloaded PDFs (default: `True`).
*   `MAX_KEEP_DAYS`, `MAX_KEEP_FILES`: Retention policy for PDFs if `RETAIN_PDFS` is `True`.
*   `SMTP` settings: For email notifications. Configure host, port, username, password (use environment variables for credentials), and recipient addresses.
*   `RUN_INTERVAL_MINUTES`: Interval for continuous scraping (default: 60 minutes).
*   `LOG_LEVEL`: Logging verbosity.

## How to Run:

The project consists of two main components: a scraping server and a display server.

1.  **Start the Scraping Server:**
    This server exposes an API endpoint to trigger the scraping process.
    ```bash
    uvicorn scraping_server:app --host 0.0.0.0 --port 8000
    ```
    *   **Trigger Scraping via API:**
        Once the scraping server is running, you can trigger a scraping run by sending a POST request to the `/scrape` endpoint:
        ```bash
        curl -X POST http://localhost:8000/scrape
        ```

2.  **Start the Display Server:**
    This server hosts the web dashboard and provides API access to the processed auction data.
    ```bash
    uvicorn display_server:app --host 0.0.0.0 --port 8001
    ```
    *   Access the dashboard in your browser at `http://localhost:8001`.
    *   **API Endpoints:**
        *   `GET /api/auctions`: Retrieves all processed auction data and statistics.
        *   `POST /api/refresh`: Manually triggers a data refresh (re-processes PDFs and updates the in-memory database).

3.  **Command-Line Scraper (Alternative/Manual Run):**
    You can also run the scraper directly from the command line for a single run or a continuous loop without the FastAPI server.
    ```bash
    python main.py --once
    # or for continuous scraping every 30 minutes
    python main.py --interval 30
    ```

## Project Structure:

```
.
├── api_scraper.py          # Core scraping logic using Selenium
├── config.py               # Project configuration and settings
├── display_server.py       # FastAPI server for the web dashboard and data display
├── main.py                 # Command-line interface for running the scraper
├── notifications.py        # Email notification logic
├── Readme.md               # This file
├── requirements.txt        # Python dependencies
├── scraping_server.py      # FastAPI server to trigger scraping via API
├── scrapper_new.py         # (Potentially newer/alternative scraper logic)
├── scrapper.py             # (Older/alternative scraper logic)
├── solve_mstc_captcha.py   # CAPTCHA solving implementation
├── utils.py                # Utility functions (PDF extraction, directory setup, etc.)
├── __pycache__/            # Python cache files
├── P/                      # Default output directory for CSVs and PDFs
│   ├── csv/                # Stores master_auctions.csv
│   └── pdfs_tmp/           # Temporarily stores downloaded PDFs
└── templates/
    └── index.html          # HTML template for the web dashboard
```
