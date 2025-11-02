
import logging
from fastapi import FastAPI, BackgroundTasks
from api_scraper import run_api_scraper
from config import OUTPUT_DIR
import uvicorn

app = FastAPI(title="MSTC Auction Scraping Server")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# In-memory flag to prevent multiple concurrent scraping tasks
is_scraping = False

def scraping_task():
    """The actual scraping function to be run in the background."""
    global is_scraping
    logger.info("Scraping task started.")
    is_scraping = True
    try:
        run_api_scraper(logger, out_dir=OUTPUT_DIR)
        logger.info("Scraping task finished successfully.")
    except Exception as e:
        logger.exception("Scraping task failed: %s", e)
    finally:
        is_scraping = False

@app.post("/scrape", summary="Trigger MSTC Auction Scraping")
async def trigger_scrape(background_tasks: BackgroundTasks):
    """
    Triggers a new web scraping run in the background to find and download
    auction catalogues from the MSTC website.

    A new run will not be started if one is already in progress.
    The results are saved to the output directory configured in the project.
    """
    global is_scraping
    if is_scraping:
        return {"message": "Scraping is already in progress. Please wait for it to complete."}
    
    background_tasks.add_task(scraping_task)
    return {"message": "Scraping process started in the background."}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
