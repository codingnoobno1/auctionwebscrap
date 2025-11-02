# ...existing code... scrapper.py..........
import io
import os
import time
import base64
import requests
import logging
from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from config import (
    SEARCH_URL,
    XPATHS,
    FILTERS,
    OUTPUT_DIR,
    API_KEY,
    RETAIN_PDFS,
    PDF_TMP_DIR,
    MAX_KEEP_DAYS,
    MAX_KEEP_FILES,
    REQUEST_TIMEOUT_SECONDS,
    DRIVER_PAGE_LOAD_TIMEOUT,
    EMAIL_ATTACH_PDF,
)
# Load the local `captcha_solver.py` explicitly by path to avoid name collisions
# with any installed package named `captcha_solver` that would shadow the local file.
import importlib.util
import sys

# Prefer loading a local solver module by path to avoid importing an installed package
# named `captcha_solver` that could shadow the project file. Check two possible local
# filenames (the project originally used `captcha_solver.py`, some edits renamed it to
# `solve_mstc_captcha.py`). Try both, then fall back to importing the installed package.
_dir = os.path.dirname(__file__)
candidates = [
    os.path.join(_dir, "solve_mstc_captcha.py"),
    os.path.join(_dir, "captcha_solver.py"),
]

_loaded = False
for _local_cs_path in candidates:
    if os.path.exists(_local_cs_path):
        try:
            spec = importlib.util.spec_from_file_location("local_captcha_solver", _local_cs_path)
            if spec is None or spec.loader is None:
                continue
            captcha_mod = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = captcha_mod
            spec.loader.exec_module(captcha_mod)
            solve_mstc_captcha = getattr(captcha_mod, "solve_mstc_captcha")
            _loaded = True
            break
        except Exception:
            # try next candidate
            continue

if not _loaded:
    # Fall back to package import which will raise the usual ImportError if not available
    try:
        from captcha_solver import solve_mstc_captcha
    except Exception:
        # last-resort: try the (possibly renamed) module name
        from solve_mstc_captcha import solve_mstc_captcha
from utils import extract_data_from_pdf, setup_directories, load_seen, save_seen
from notifications import send_email_alert


def _ensure_dirs():
    setup_directories(OUTPUT_DIR)
    if not os.path.exists(PDF_TMP_DIR):
        os.makedirs(PDF_TMP_DIR, exist_ok=True)


def _create_driver(headless=True, driver_path=None):
    """Create and return a Chrome webdriver instance."""
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--window-size=1920,1080")
    if driver_path:
        svc = Service(driver_path)
        driver = webdriver.Chrome(service=svc, options=options)
    else:
        driver = webdriver.Chrome(options=options)
    driver.set_page_load_timeout(DRIVER_PAGE_LOAD_TIMEOUT)
    return driver


def navigate_to_filter_page(driver, timeout=15):
    """Open the MSTC search page and wait for controls to appear."""
    driver.get(SEARCH_URL)
    WebDriverWait(driver, timeout).until(EC.presence_of_element_located((By.TAG_NAME, "body")))


def _get_image_bytes_from_element(driver, img_el):
    """Return raw bytes for an <img> element. Handles data: URIs and protected URLs via driver cookies."""
    src = img_el.get_attribute("src") or ""
    if src.startswith("data:"):
        b64 = src.split(",", 1)[1]
        return base64.b64decode(b64)

    sess = requests.Session()
    for c in driver.get_cookies():
        sess.cookies.set(c.get("name"), c.get("value"), domain=c.get("domain"))
    resp = sess.get(src, timeout=REQUEST_TIMEOUT_SECONDS)
    resp.raise_for_status()
    return resp.content


def _solve_image_captcha_and_fill(driver):
    """Find image captcha, solve via 2Captcha, and fill input."""
    try:
        img_el = WebDriverWait(driver, 3).until(EC.presence_of_element_located((By.XPATH, XPATHS["captcha_img"])))
    except TimeoutException:
        return False

    try:
        img_bytes = _get_image_bytes_from_element(driver, img_el)
        token = solve_mstc_captcha(API_KEY, image_bytes=img_bytes)
        input_el = driver.find_element(By.XPATH, XPATHS["captcha_input"])
        input_el.clear()
        input_el.send_keys(token)
        try:
            submit_btn = driver.find_element(By.XPATH, XPATHS["submit_search"])
            submit_btn.click()
        except Exception:
            pass
        return True
    except Exception:
        return False


def _solve_recaptcha_and_inject(driver, page_url=None):
    """Find reCAPTCHA sitekey and inject solved token into page."""
    try:
        el = driver.find_element(By.CSS_SELECTOR, "[data-sitekey]")
        site_key = el.get_attribute("data-sitekey")
    except NoSuchElementException:
        site_key = None
        for f in driver.find_elements(By.TAG_NAME, "iframe"):
            src = f.get_attribute("src") or ""
            if "recaptcha" in src:
                qs = parse_qs(urlparse(src).query)
                if "k" in qs:
                    site_key = qs["k"][0]
                    break
    if not site_key:
        return False
    try:
        token = solve_mstc_captcha(API_KEY, site_key=site_key, page_url=page_url or driver.current_url)
        script = """
        (function(token){
            var el = document.getElementById('g-recaptcha-response');
            if(!el){
                el = document.createElement('textarea');
                el.id = 'g-recaptcha-response';
                el.name = 'g-recaptcha-response';
                el.style.display = 'none';
                document.body.appendChild(el);
            }
            el.value = token;
            var ev = document.createEvent('HTMLEvents');
            ev.initEvent('change', true, true);
            el.dispatchEvent(ev);
        })(arguments[0]);
        """
        driver.execute_script(script, token)
        return True
    except Exception:
        return False


def apply_filters(driver, auction_type, categories, submit=True):
    """
    Apply auction_type (radio) and tick category checkboxes.
    Attempts captcha solves if modal/popup appears.
    """
    try:
        radios = driver.find_elements(By.XPATH, "//input[@type='radio']")
        for r in radios:
            try:
                val = (r.get_attribute("value") or "").lower()
                label = ""
                try:
                    label = r.find_element(By.XPATH, "following-sibling::label[1]").text.lower()
                except Exception:
                    pass
                if auction_type.split()[0].lower() in (val + " " + label):
                    if not r.is_selected():
                        r.click()
                    break
            except Exception:
                continue
    except Exception:
        pass

    for cat in categories:
        try:
            xpath_label = f"//label[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), '{cat.lower()}')]"
            labels = driver.find_elements(By.XPATH, xpath_label)
            clicked = False
            for lab in labels:
                try:
                    fid = lab.get_attribute("for")
                    if fid:
                        inp = driver.find_element(By.ID, fid)
                    else:
                        inp = lab.find_element(By.XPATH, ".//preceding::input[1]")
                    if inp and not inp.is_selected():
                        inp.click()
                    clicked = True
                    break
                except Exception:
                    continue
            if clicked:
                continue
            boxes = driver.find_elements(By.XPATH, f"//input[@type='checkbox' and contains(translate(@value,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'), '{cat.lower()}')]")
            for b in boxes:
                try:
                    if not b.is_selected():
                        b.click()
                    break
                except Exception:
                    continue
        except Exception:
            continue

    _solve_image_captcha_and_fill(driver)
    _solve_recaptcha_and_inject(driver)

    if submit:
        try:
            btn = driver.find_element(By.XPATH, XPATHS["submit_search"])
            btn.click()
        except Exception:
            try:
                driver.execute_script("document.querySelector('button[type=submit]')?.click();")
            except Exception:
                pass

        time.sleep(1)
        _solve_image_captcha_and_fill(driver)
        _solve_recaptcha_and_inject(driver, page_url=driver.current_url)


def get_auction_links(driver, timeout=10):
    """Scrape result rows and return list of catalogue PDF URLs (absolute)."""
    time.sleep(1)
    links = []
    try:
        rows = driver.find_elements(By.XPATH, XPATHS["auction_rows"])
        for r in rows:
            try:
                a = r.find_element(By.XPATH, XPATHS["catalogue_link"])
                href = a.get_attribute("href")
                if href:
                    links.append(href)
            except Exception:
                continue
    except Exception:
        pass
    normalized = []
    seen = set()
    for u in links:
        absu = u
        if not urlparse(u).netloc:
            absu = requests.compat.urljoin(SEARCH_URL, u)
        if absu not in seen:
            seen.add(absu)
            normalized.append(absu)
    return normalized


def _download_bytes_with_driver_cookies(driver, url, timeout=REQUEST_TIMEOUT_SECONDS):
    """Return bytes downloaded from url using driver's cookies (for protected PDFs)."""
    sess = requests.Session()
    for c in driver.get_cookies():
        sess.cookies.set(c.get("name"), c.get("value"), domain=c.get("domain"))
    resp = sess.get(url, timeout=timeout, stream=True)
    resp.raise_for_status()
    return resp.content


def download_catalogue_pdf_bytes(url, driver=None):
    """Download catalogue and return bytes. Use driver for cookies when provided."""
    try:
        if driver:
            return _download_bytes_with_driver_cookies(driver, url)
        resp = requests.get(url, timeout=REQUEST_TIMEOUT_SECONDS)
        resp.raise_for_status()
        return resp.content
    except Exception:
        if driver:
            try:
                driver.get(url)
                time.sleep(1)
                final = driver.current_url
                return _download_bytes_with_driver_cookies(driver, final)
            except Exception:
                pass
        raise


def _save_temp_pdf(bytes_data: bytes, filename_hint: str = None):
    """Save bytes to a temp pdf file and return path. filename_hint used to create readable name."""
    _ensure_dirs()
    ts = int(time.time() * 1000)
    safe = (filename_hint or f"catalogue_{ts}").replace("/", "_").replace(" ", "_")
    fname = f"{safe}.pdf" if not safe.lower().endswith(".pdf") else safe
    path = os.path.join(PDF_TMP_DIR, fname)
    with open(path, "wb") as f:
        f.write(bytes_data)
    return path


def _prune_old_pdfs():
    """Prune old files in PDF_TMP_DIR when retaining PDFs is enabled."""
    try:
        files = [os.path.join(PDF_TMP_DIR, p) for p in os.listdir(PDF_TMP_DIR) if p.lower().endswith(".pdf")]
    except Exception:
        return
    if not files:
        return
    files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    if len(files) > MAX_KEEP_FILES:
        for p in files[MAX_KEEP_FILES:]:
            try:
                os.remove(p)
            except Exception:
                pass
    cutoff = datetime.now() - timedelta(days=MAX_KEEP_DAYS)
    for p in files:
        try:
            if datetime.fromtimestamp(os.path.getmtime(p)) < cutoff:
                os.remove(p)
        except Exception:
            pass


def scrape_all_auctions(headless=True, driver_path=None, out_dir=None):
    """
    Orchestrator: apply filters, collect PDF links, download PDF bytes, extract data, optionally email alert for new auctions.
    Returns list of extracted rows.
    """
    out_dir = out_dir or OUTPUT_DIR
    _ensure_dirs()
    seen = load_seen(out_dir)

    driver = _create_driver(headless=headless, driver_path=driver_path)
    results = []
    try:
        navigate_to_filter_page(driver)
        for auction_type in FILTERS.get("auction_types", []):
            apply_filters(driver, auction_type, FILTERS.get("categories", []), submit=True)
            time.sleep(2)
            links = get_auction_links(driver)
            for link in links:
                try:
                    pdf_bytes = download_catalogue_pdf_bytes(link, driver=driver)
                except Exception:
                    continue

                temp_path = None
                try:
                    filename_hint = os.path.basename(urlparse(link).path) or None
                    if RETAIN_PDFS or EMAIL_ATTACH_PDF:
                        temp_path = _save_temp_pdf(pdf_bytes, filename_hint=filename_hint)
                    else:
                        temp_path = _save_temp_pdf(pdf_bytes, filename_hint=f"tmp_{int(time.time())}")
                    rows = extract_data_from_pdf(temp_path)
                except Exception:
                    rows = []
                finally:
                    if temp_path and not RETAIN_PDFS:
                        try:
                            os.remove(temp_path)
                        except Exception:
                            pass

                # Define the allowed material types for filtering
                allowed_materials = {"PCB Group - RVSF", "PCB Group - E-Waste-Rule 2022"}

                for r in rows:
                    r["pdf_url"] = link
                    r["auction_type"] = auction_type
                    r.setdefault("source_pdf", filename_hint or os.path.basename(link))
                    
                    # Add a boolean flag to mark if the lot matches the filter criteria
                    r['is_match'] = r.get("material_scrap_type") in allowed_materials
                    
                    results.append(r)

                    auction_id = (r.get("auction_number") or r.get("source_pdf") or link)
                    
                    # Only send notifications for new auctions that match the criteria
                    if r['is_match'] and auction_id and auction_id not in seen:
                        seen.append(auction_id)
                        subject = f"New MSTC Auction: {auction_id}"
                        body_lines = [
                            f"A new MSTC auction was detected.",
                            f"Auction ID: {auction_id}",
                            f"Office: {r.get('office')}",
                            f"Material(s): {r.get('material_types')}",
                            f"Location: {r.get('location')}",
                            f"Opening: {r.get('opening')}",
                            f"Closing: {r.get('closing')}",
                            f"Base Price: {r.get('base_price')}",
                            f"EMD: {r.get('emd')}",
                            f"PDF URL: {link}",
                        ]
                        body = "\n".join(body_lines)
                        try:
                            attachments = [temp_path] if (EMAIL_ATTACH_PDF and temp_path and os.path.exists(temp_path)) else None
                            send_email_alert(subject, body, attachments=attachments)
                        except Exception:
                            pass

        save_seen(out_dir, seen)
        if RETAIN_PDFS:
            _prune_old_pdfs()
    finally:
        try:
            driver.quit()
        except Exception:
            pass

    return results
# ...existing code...