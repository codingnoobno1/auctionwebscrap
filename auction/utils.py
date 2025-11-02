import os
import re
import json
import csv
from typing import List, Any
from config import SEEN_FILE


def setup_directories(out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    return out_dir


def extract_data_from_pdf(pdf_path: str) -> List[dict]:
    """
    Extracts detailed auction data from a given PDF file using regex patterns.
    This function is updated to extract lot numbers and conform to specific field requirements.
    """
    try:
        import pdfplumber
        # Added x_tolerance to handle slightly misaligned text
        with pdfplumber.open(pdf_path) as pdf:
            full_text = "\n".join(page.extract_text(x_tolerance=2, y_tolerance=1) or "" for page in pdf.pages)
    except Exception as e:
        import logging
        logging.error(f"Failed to read or parse PDF {pdf_path}: {e}")
        return []

    def search(pattern, text, group=1, default=""):
        match = re.search(pattern, text, re.DOTALL | re.IGNORECASE)
        return match.group(group).strip().replace('\n', ' ') if match else default

    # Use more specific regex and look for values that are consistent across lots
    auction_number = search(r"Auction Number\s*:\s*(\S+)", full_text)
    seller_name = search(r"Seller Name\s*\n(.*?)\n", full_text)
    closing_date = search(r"Scheduled Auction Close Date and Time\s*:\s*([\d\s:-]+)", full_text)

    # Split by a more reliable "Lot No" pattern
    lot_sections = re.split(r"Lot No\s*-\s*", full_text)
    if len(lot_sections) < 2:
        return []

    extracted_lots = []
    for i, lot_text in enumerate(lot_sections[1:]):
        lot_num_search = re.match(r"(\d+)", lot_text)
        if lot_num_search:
            lot_number = lot_num_search.group(1)
            lot_content = lot_text[lot_num_search.end():]
        else:
            lot_number = f"N/A-{i+1}" # Fallback
            lot_content = lot_text

        # Use the user-specified material types in the regex
        material_type = search(r"(PCB Group - RVSF|PCB Group - E-Waste-Rule 2022)", lot_content)
        location = search(r"Lot Location -?\s*(.*?)(?:State|District)", lot_content)
        base_price_str = search(r"Start Price in INR -?\s*([\d,.]+)", lot_content)
        base_price = float(base_price_str.replace(',', '')) if base_price_str else 0.0

        lot_data = {
            "auction_id": auction_number,
            "lot_number": lot_number,
            "closing_datetime": closing_date,
            "base_price": base_price,
            "material_type": material_type,
            "location": location,
            "seller_name": seller_name,
            "source_pdf": os.path.basename(pdf_path),
        }
        extracted_lots.append(lot_data)

    return extracted_lots


def export_to_excel(data_rows, filename: str):
    """
    Export data_rows to an Excel file. Prefer pandas if available; if not,
    fall back to a simple CSV writer (filename will be used as .csv).
    """
    try:
        import pandas as pd
    except Exception:
        # fallback to CSV using stdlib
        csv_fname = filename if filename.lower().endswith('.csv') else os.path.splitext(filename)[0] + '.csv'
        if not data_rows:
            # create empty file
            open(csv_fname, 'w', newline='', encoding='utf-8').close()
            return csv_fname
        keys = sorted({k for r in data_rows for k in r.keys()})
        with open(csv_fname, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for r in data_rows:
                writer.writerow({k: r.get(k, '') for k in keys})
        return csv_fname

    df = pd.DataFrame(data_rows)
    df.to_excel(filename, index=False)
    return filename


def _seen_path(out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, SEEN_FILE)


def load_seen(out_dir: str) -> List[Any]:
    """Load and return list of seen auction ids from the seen file in out_dir."""
    path = _seen_path(out_dir)
    if not os.path.exists(path):
        return []
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            return []
    except Exception:
        return []


def save_seen(out_dir: str, seen_list: List[Any]) -> None:
    """Save the seen auction ids to the seen file in out_dir."""
    path = _seen_path(out_dir)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(list(seen_list), f, indent=2)
    except Exception:
        # best-effort; don't raise to avoid breaking scraper runs
        return
