"""
Command-line interface for the MSTC auction scraper.

This script provides a CLI to run the scraper either once or in a continuous loop
with a specified interval. It handles signal-based shutdowns gracefully.
"""
import argparse
import logging
import signal
import sys
import time
import os
from datetime import datetime

from config import OUTPUT_DIR
from utils import setup_directories, export_to_excel
from api_scraper import run_api_scraper

_stop_requested = False


def _signal_handler(signum, frame):
    global _stop_requested
    logging.info("Shutdown signal received (%s). Will stop after current run.", signum)
    _stop_requested = True


def run_once(out_dir: str):
    logging.info("Starting API scraping run (out_dir=%s)", out_dir)
    try:
        results = run_api_scraper(logging.getLogger(), out_dir=out_dir)
        logging.info("API scraping run finished successfully. Rows extracted: %d", len(results) if results is not None else 0)

        # Save results to an Excel (or CSV fallback) file in the output directory.
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            fname = os.path.join(out_dir, f"auctions_{timestamp}.xlsx")
            saved = export_to_excel(results or [], fname)
            logging.info("Exported results to %s", saved)
        except Exception:
            logging.exception("Failed to export results to Excel.")

    except Exception as exc:
        logging.exception("API scraping run failed: %s", exc)
        raise


def run_loop(out_dir: str, interval_minutes: int):
    interval = max(1, interval_minutes) * 60
    logging.info("Entering continuous run loop: interval=%s minutes", interval_minutes)
    while not _stop_requested:
        try:
            run_once(out_dir)
        except Exception:
            logging.exception("Run failed; will retry after interval.")
        
        # Sleep for the interval, but check for the stop request every second
        # to allow for a reasonably quick shutdown.
        for _ in range(int(interval)):
            if _stop_requested:
                break
            time.sleep(1)
    logging.info("Exiting continuous run loop.")


def parse_args():
    p = argparse.ArgumentParser(description="MSTC auction scraper — downloads catalogue PDFs and extracts data from the API.")
    p.add_argument("--once", action="store_true", help="Run a single scrape cycle and exit.")
    p.add_argument("--interval", type=int, default=60, help="Interval in minutes between runs when not --once (default: 60).")
    p.add_argument("--out-dir", type=str, default=OUTPUT_DIR, help=f"Output directory (default: {OUTPUT_DIR}).")
    p.add_argument("--log-level", type=str, default="INFO", help="Logging level (DEBUG/INFO/WARNING/ERROR).")
    return p.parse_args()


def main():
    """Parses command-line arguments and starts the scraper."""
    args = parse_args()
    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    setup_directories(args.out_dir)

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        if args.once:
            run_once(args.out_dir)
        else:
            run_loop(args.out_dir, args.interval)
    except Exception:
        logging.exception("Fatal error in main; exiting.")
        sys.exit(1)


if __name__ == "__main__":
    main()