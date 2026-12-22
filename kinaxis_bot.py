"""
Kinaxis report-export bot (Selenium + desktop app version)
----------------------------------------------------------
Your Kinaxis link does NOT open Kinaxis in the browser. It opens a page
that downloads a launcher file, and opening that file starts Kinaxis
(usually a .jnlp / .ica / .rdp style launcher). So the bot works in
two stages:

  Stage 1 (Selenium): open the link, download the launcher file,
                      then open that file so Kinaxis starts.
  Stage 2 (PyAutoGUI): once the Kinaxis app window is up, find the
                      search box on screen, type the keyword, click
                      Export. This stage needs two small template
                      images you crop from your screen (see README).

SETUP (one time):
    py -m pip install selenium pyautogui pillow

FIRST RUN (log in yourself; SSO/OTP stays yours):
    py kinaxis_bot.py --login
    -> Browser opens. Log in, then press Enter in the terminal.
       The session is saved in ./kinaxis-profile for later runs.

NORMAL RUN:
    py kinaxis_bot.py                 # uses KEYWORD below
    py kinaxis_bot.py "PART-12345"    # or pass a keyword

BEFORE FIRST REAL RUN, edit the CONFIG block below:
  - KINAXIS_LINK: the link/shortcut address you have
  - KEYWORD: the keyword to search
"""

import os
import sys
import time
import datetime
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

# ---------------- CONFIG: edit these ----------------
KINAXIS_LINK = "https://REPLACE-WITH-YOUR-KINAXIS-LINK"
KEYWORD = "REPLACE-WITH-KEYWORD"

DOWNLOAD_DIR = Path(__file__).parent / "downloads"
PROFILE_DIR = Path(__file__).parent / "kinaxis-profile"
TEMPLATE_DIR = Path(__file__).parent / "templates"

# How long to wait for the Kinaxis app window after opening the file
APP_START_WAIT_SECONDS = 60
# If the download does not start by itself, the bot clicks the first
# link/button containing one of these words:
LAUNCH_WORDS = ["Launch", "Open", "Download", "Kinaxis", "Start"]
# ----------------------------------------------------


def make_driver():
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    options = webdriver.ChromeOptions()
    options.add_argument(f"--user-data-dir={PROFILE_DIR}")
    options.add_argument("--start-maximized")
    # Make Chrome look less like a bot: removes the
    # "Chrome is controlled by automated software" banner and the
    # automation flag some sites check before allowing downloads
    options.add_argument("--disable-blink-features=AutomationControlled")
    # "Unverified download blocked" comes from download protection
    options.add_argument("--safebrowsing-disable-download-protection")
    options.add_argument("--disable-features=DownloadBubble,DownloadBubbleV2")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_experimental_option("prefs", {
        "download.default_directory": str(DOWNLOAD_DIR),
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        # Allow the launcher file types to download without asking
        "profile.default_content_setting_values.automatic_downloads": 1,
        # Launcher files (.jnlp/.ica/.rdp) are often blocked as
        # "dangerous" or insecure downloads - allow them in this
        # dedicated bot profile only
        "safebrowsing.enabled": False,
        "safebrowsing_for_trusted_sources_enabled": False,
        "profile.default_content_setting_values.insecure_content": 1,
        "profile.content_settings.exceptions.automatic_downloads.*.setting": 1,
    })
    driver = webdriver.Chrome(options=options)
    # Tell Chrome's download manager directly: allow all downloads
    # into our folder (bypasses several download-block checks)
    try:
        driver.execute_cdp_cmd("Browser.setDownloadBehavior", {
            "behavior": "allow",
            "downloadPath": str(DOWNLOAD_DIR),
            "eventsEnabled": True,
        })
    except Exception:
        pass
    return driver


def finished_downloads():
    return {p for p in DOWNLOAD_DIR.iterdir()
            if p.suffix.lower() not in (".crdownload", ".tmp", ".part")}


def wait_for_new_file(before, timeout):
    """Wait until a new finished file appears in DOWNLOAD_DIR."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        new = finished_downloads() - before
        if new:
            return max(new, key=lambda p: p.stat().st_mtime)
        time.sleep(1)
    return None


def click_launch_button(driver):
    """If the page needs a click to start the download, click it."""
    for word in LAUNCH_WORDS:
        for xpath in (f"//a[contains(.,'{word}')]",
                      f"//button[contains(.,'{word}')]"):
            try:
                el = WebDriverWait(driver, 3).until(
                    EC.element_to_be_clickable((By.XPATH, xpath)))
                print(f"Clicking '{word}' to start the download...")
                el.click()
                return True
            except Exception:
                continue
    return False


def direct_download_fallback(driver):
    """Bypass Chrome's download manager entirely.

    Finds candidate file links on the page and downloads one directly
    with Python, reusing the browser's login cookies. Chrome cannot
    block a download it never sees.
    """
    import urllib.request

    candidates = []
    for el in driver.find_elements(By.TAG_NAME, "a"):
        href = el.get_attribute("href") or ""
        text = (el.text or "").lower()
        if any(w.lower() in text for w in LAUNCH_WORDS) or \
           any(ext in href.lower() for ext in
               (".jnlp", ".ica", ".rdp", "launch", "download")):
            candidates.append(href)
    candidates = [c for c in dict.fromkeys(candidates) if c.startswith("http")]
    if not candidates:
        print("Fallback: no downloadable link found on the page.")
        return None

    cookie_header = "; ".join(
        f"{c['name']}={c['value']}" for c in driver.get_cookies())
    for url in candidates:
        try:
            print(f"Fallback: trying direct download {url[:80]}...")
            req = urllib.request.Request(url, headers={
                "Cookie": cookie_header,
                "User-Agent": driver.execute_script("return navigator.userAgent"),
            })
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
                disposition = resp.headers.get("Content-Disposition", "")
            if len(data) < 100 or data[:15].lower().startswith(b"<!doctype html"):
                continue  # got a web page, not the launcher file
            name = "kinaxis-launcher"
            if "filename=" in disposition:
                name = disposition.split("filename=")[-1].strip('"; ')
            elif "." in url.rsplit("/", 1)[-1]:
                name = url.rsplit("/", 1)[-1].split("?")[0]
            path = DOWNLOAD_DIR / name
            path.write_bytes(data)
            print(f"Fallback: downloaded {name} ({len(data)} bytes)")
            return path
        except Exception as e:
            print(f"Fallback: {e}")
    return None


def stage1_open_kinaxis(driver):
    """Open the link, download the launcher file, open it."""
    before = finished_downloads()
    print(f"Opening link: {KINAXIS_LINK}")
    driver.get(KINAXIS_LINK)

    # The file may download automatically...
    launcher = wait_for_new_file(before, timeout=15)
    if launcher is None:
        # ...or the page may need a click first
        click_launch_button(driver)
        launcher = wait_for_new_file(before, timeout=60)

    if launcher is None:
        # Chrome blocked it ("Unverified download blocked") - go around it
        launcher = direct_download_fallback(driver)

    if launcher is None:
        driver.save_screenshot(str(Path(__file__).parent / "failure.png"))
        raise TimeoutError(
            "No file downloaded from the link. Saved failure.png - "
            "check if the page shows a login or a button we missed.")

    print(f"Downloaded launcher file: {launcher.name}")
    print("Opening it to start Kinaxis...")
    os.startfile(launcher)  # Windows: opens with its default app

    print(f"Waiting {APP_START_WAIT_SECONDS}s for Kinaxis to open...")
    time.sleep(APP_START_WAIT_SECONDS)
    print("Kinaxis should be open now.")


def stage2_search_and_export(keyword):
    """Inside the Kinaxis app: find search box, type keyword, export.

    Needs template images in ./templates/ :
      search_box.png    - a tight crop of the search bar/tab
      export_button.png - a tight crop of the Export button
    Until those exist, this stage just takes a screenshot so the
    templates can be cropped from it.
    """
    try:
        import pyautogui
    except ImportError:
        print("PyAutoGUI not installed. Run: py -m pip install pyautogui pillow")
        return

    search_template = TEMPLATE_DIR / "search_box.png"
    export_template = TEMPLATE_DIR / "export_button.png"

    if not search_template.exists():
        shot = Path(__file__).parent / "kinaxis-screen.png"
        pyautogui.screenshot(str(shot))
        print(f"No templates yet. Saved {shot.name} - crop the search box "
              f"and Export button from it into templates/ (see README).")
        return

    # Find and click the search box on screen
    pos = pyautogui.locateCenterOnScreen(str(search_template), confidence=0.8)
    if pos is None:
        pyautogui.screenshot(str(Path(__file__).parent / "failure.png"))
        raise RuntimeError("Search box not found on screen. "
                           "Saved failure.png to check what Kinaxis shows.")
    pyautogui.click(pos)
    time.sleep(0.5)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.typewrite(keyword, interval=0.05)
    pyautogui.press("enter")
    print(f"Searched for: {keyword}")
    time.sleep(10)  # wait for results; adjust to your Kinaxis speed

    if export_template.exists():
        pos = pyautogui.locateCenterOnScreen(str(export_template), confidence=0.8)
        if pos is None:
            pyautogui.screenshot(str(Path(__file__).parent / "failure.png"))
            raise RuntimeError("Export button not found. Saved failure.png.")
        pyautogui.click(pos)
        print("Export clicked. If a save dialog appears, it still needs "
              "handling - send a screenshot of it.")
    else:
        print("Search done. Add templates/export_button.png to automate export.")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keyword = args[0] if args else KEYWORD
    driver = make_driver()
    try:
        if "--login" in sys.argv:
            driver.get(KINAXIS_LINK)
            input("Log in in the browser, then press Enter here...")
            print("Login saved in profile. Run again without --login.")
            return

        stage1_open_kinaxis(driver)
    finally:
        driver.quit()

    # Browser stage done; now work inside the Kinaxis app window
    stage2_search_and_export(keyword)
    print(f"Done at {datetime.datetime.now():%H:%M:%S}")


if __name__ == "__main__":
    main()
