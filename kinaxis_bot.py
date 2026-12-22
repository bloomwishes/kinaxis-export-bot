"""
Kinaxis report-export bot (Selenium version)
--------------------------------------------
Opens Kinaxis in Chrome, types a keyword into the search box,
clicks Export/Download, and saves the report with today's date.

SETUP (one time, on the laptop where Kinaxis runs):
    py -m pip install selenium

FIRST RUN (log in yourself; SSO/OTP stays yours):
    py kinaxis_bot.py --login
    -> Chrome opens with a dedicated bot profile. Log in to Kinaxis,
       then press Enter in the terminal. Later runs reuse this login.

NORMAL RUN:
    py kinaxis_bot.py                 # uses KEYWORD below
    py kinaxis_bot.py "PART-12345"    # or pass a keyword

BEFORE FIRST REAL RUN, edit the CONFIG block below:
  - KINAXIS_URL: the address your shortcut opens (copy from browser bar)
  - SEARCH_XPATH / EXPORT_XPATH: match what your Kinaxis screen shows
  If a step fails, the bot saves failure.png next to this file.
"""

import sys
import time
import datetime
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ---------------- CONFIG: edit these ----------------
KINAXIS_URL = "https://REPLACE-WITH-YOUR-KINAXIS-URL"
KEYWORD = "REPLACE-WITH-KEYWORD"
DOWNLOAD_DIR = Path(__file__).parent / "downloads"
PROFILE_DIR = Path(__file__).parent / "kinaxis-profile"
# Search box: tries these in order until one matches
SEARCH_XPATHS = [
    "//input[contains(translate(@placeholder,'SEARCH','search'),'search')]",
    "//input[@type='search']",
    "//input[contains(@aria-label,'Search')]",
]
# Export/Download button: tries these in order
EXPORT_XPATHS = [
    "//button[contains(.,'Export')]",
    "//button[contains(.,'Download')]",
    "//a[contains(.,'Export')]",
    "//*[contains(@title,'Export')]",
]
# ----------------------------------------------------


def make_driver():
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    options = webdriver.ChromeOptions()
    options.add_argument(f"--user-data-dir={PROFILE_DIR}")
    options.add_argument("--start-maximized")
    options.add_experimental_option("prefs", {
        "download.default_directory": str(DOWNLOAD_DIR),
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
    })
    return webdriver.Chrome(options=options)


def find_first(driver, xpaths, timeout=30):
    wait = WebDriverWait(driver, timeout)
    last_error = None
    for xpath in xpaths:
        try:
            return wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
        except Exception as e:  # try next selector
            last_error = e
    raise last_error


def wait_for_download(before, timeout=120):
    """Wait until a new finished file appears in DOWNLOAD_DIR."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        now = {p for p in DOWNLOAD_DIR.iterdir()
               if p.suffix not in (".crdownload", ".tmp")}
        new = now - before
        if new:
            return max(new, key=lambda p: p.stat().st_mtime)
        time.sleep(1)
    raise TimeoutError("Export clicked but no download appeared. "
                       "Check if Kinaxis shows a format/options dialog first.")


def main():
    keyword = sys.argv[1] if len(sys.argv) > 1 else KEYWORD
    driver = make_driver()
    try:
        driver.get(KINAXIS_URL)

        if "--login" in sys.argv:
            input("Log in to Kinaxis in the browser, then press Enter here...")
            print("Login saved in profile. Run again without --login.")
            return

        # 1. Find the search box and type the keyword
        search = find_first(driver, SEARCH_XPATHS)
        search.click()
        search.clear()
        search.send_keys(keyword)
        time.sleep(1)
        search.send_keys(Keys.ENTER)
        print(f"Searched for: {keyword}")

        # 2. Wait for results, then click Export/Download
        time.sleep(5)  # TODO: replace with a wait for your results grid
        before = set(DOWNLOAD_DIR.iterdir())
        export_btn = find_first(driver, EXPORT_XPATHS)
        export_btn.click()
        print("Export clicked, waiting for download...")

        # 3. Rename the downloaded report with today's date
        report = wait_for_download(before)
        stamp = datetime.date.today().isoformat()
        renamed = DOWNLOAD_DIR / f"kinaxis-report-{keyword}-{stamp}{report.suffix}"
        report.rename(renamed)
        print(f"Saved: {renamed}")
    except Exception:
        driver.save_screenshot(str(Path(__file__).parent / "failure.png"))
        print("Step failed. Saved failure.png - check what the screen shows.")
        raise
    finally:
        driver.quit()


if __name__ == "__main__":
    main()
