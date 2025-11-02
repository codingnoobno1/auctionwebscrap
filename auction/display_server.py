import os
import glob
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import uvicorn
import logging
from contextlib import asynccontextmanager
import concurrent.futures

from config import OUTPUT_DIR
from utils import extract_data_from_pdf

# --- Configuration ---
PDF_TMP_DIR = os.path.join(OUTPUT_DIR, "pdfs_tmp")
CSV_DIR = os.path.join(OUTPUT_DIR, "csv")
MASTER_CSV_PATH = os.path.join(CSV_DIR, "master_auctions.csv")

# In-memory cache for the auction data
db = {"auctions": pd.DataFrame()}

# Define required fields for the CSV and data processing
REQUIRED_FIELDS = [
    'auction_id', 'lot_number', 'closing_datetime', 'base_price', 
    'material_type', 'location', 'seller_name', 'source_pdf'
]

def process_pdfs_and_update_db():
    """Processes all PDFs in parallel, updates the in-memory DataFrame, and saves to CSV."""
    logging.info("Starting PDF processing to refresh data...")
    pdf_files = glob.glob(os.path.join(PDF_TMP_DIR, '*.pdf'))
    all_data = []

    with concurrent.futures.ThreadPoolExecutor() as executor:
        # Use executor.map to process PDFs in parallel
        results = executor.map(extract_data_from_pdf, pdf_files)
        
        for result in results:
            if result:
                all_data.extend(result)

    if not all_data:
        logging.warning("No data was extracted from any PDFs.")
        db['auctions'] = pd.DataFrame(columns=REQUIRED_FIELDS)
        db['auctions'].to_csv(MASTER_CSV_PATH, index=False)
        return

    df = pd.DataFrame(all_data)
    
    for col in REQUIRED_FIELDS:
        if col not in df.columns:
            df[col] = ""

    df = df[REQUIRED_FIELDS]
    df = df.drop_duplicates(subset=['auction_id', 'lot_number'])
    df['base_price'] = pd.to_numeric(df['base_price'], errors='coerce').fillna(0)
    df['closing_datetime'] = pd.to_datetime(df['closing_datetime'], errors='coerce', dayfirst=True)
    
    df.to_csv(MASTER_CSV_PATH, index=False)
    db['auctions'] = df
    logging.info(f"Processing complete. Loaded {len(df)} unique auction lots.")

@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("Server starting up...")
    logging.info(f"Serving static files from OUTPUT_DIR: {OUTPUT_DIR}")
    os.makedirs(CSV_DIR, exist_ok=True)
    os.makedirs(PDF_TMP_DIR, exist_ok=True)
    process_pdfs_and_update_db()
    yield
    logging.info("Server shutting down.")

app = FastAPI(title="Super Auction Dashboard", lifespan=lifespan)

templates = Jinja2Templates(directory="templates")

app.mount(f"/{OUTPUT_DIR}", StaticFiles(directory=OUTPUT_DIR), name="data")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    """Serves the main single-page application HTML."""
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/api/auctions")
async def get_auctions():
    """API endpoint to get all auction data and dashboard statistics."""
    df = db.get('auctions', pd.DataFrame())
    if df.empty:
        return JSONResponse(content={"data": [], "stats": {}})

    df_display = df.copy()
    df_display['pdf_link'] = df_display['source_pdf'].apply(lambda x: f"/{OUTPUT_DIR}/pdfs_tmp/{os.path.basename(x)}")
    
    # Convert NaT to None for JSON serialization
    df_display['closing_datetime'] = df_display['closing_datetime'].apply(lambda x: None if pd.isna(x) else x.isoformat())

    stats = {
        "total_auctions": int(df_display.shape[0]),
        "total_base_value": float(df_display['base_price'].sum()),
        "most_common_location": df_display['location'].mode()[0] if not df_display['location'].empty else "N/A",
        "auctions_by_location": df_display['location'].value_counts().to_dict()
    }
    
    auctions_json = df_display.to_dict('records')
    return JSONResponse(content={"data": auctions_json, "stats": stats})

@app.post("/api/refresh")
async def refresh_data():
    """API endpoint to manually trigger a data refresh."""
    logging.info("Manual data refresh triggered.")
    process_pdfs_and_update_db()
    return JSONResponse(content={"message": f"Data refreshed successfully. {len(db.get('auctions', []))} auctions loaded."})

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    uvicorn.run(app, host="0.0.0.0", port=8001)