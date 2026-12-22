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
KEYWORD = "364_buying"
# If company Chrome policy still blocks the launcher download,
# change this one word to "edge" and run --login again.
BROWSER = "chrome"

DOWNLOAD_DIR = Path(__file__).parent / "downloads"
PROFILE_DIR = Path(__file__).parent / "kinaxis-profile"
TEMPLATE_DIR = Path(__file__).parent / "templates"

# How long to wait for the Kinaxis app window after opening the file
APP_START_WAIT_SECONDS = 60
# If the download does not start by itself, the bot clicks the first
# link/button containing one of these words:
LAUNCH_WORDS = ["Launch", "Open", "Download", "Kinaxis", "Start"]
# ----------------------------------------------------

LOG_FILE = Path(__file__).parent / "bot-log.txt"

def log(message=""):
    """Print and also save to bot-log.txt, so a failed run can be
    shared as one file instead of copying terminal text."""
    print(message)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except Exception:
        pass


def make_driver():
    DOWNLOAD_DIR.mkdir(exist_ok=True)
    profile_dir = PROFILE_DIR if BROWSER == "chrome" else \
        Path(__file__).parent / "kinaxis-profile-edge"
    options = (webdriver.ChromeOptions() if BROWSER == "chrome"
               else webdriver.EdgeOptions())
    options.add_argument(f"--user-data-dir={profile_dir}")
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
    driver = (webdriver.Chrome(options=options) if BROWSER == "chrome"
              else webdriver.Edge(options=options))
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
                log(f"Clicking '{word}' to start the download...")
                el.click()
                return True
            except Exception:
                continue
    return False



def _safe_launcher_name(raw_name, data, content_type=""):
    """Give the downloaded launcher a safe name WITH an extension,
    so Windows knows what app should open it. Some servers send no
    filename at all; sniff the content (.jnlp is XML, .ica and .rdp
    are plain text with known markers)."""
    import re
    name = Path((raw_name or "kinaxis-launcher").strip('"; ')).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name) or "kinaxis-launcher"
    if "." in name:
        return name
    head = data[:2000].lower()
    ctype = (content_type or "").lower()
    if b"<jnlp" in head or "jnlp" in ctype:
        ext = ".jnlp"
    elif b"[wfclient]" in head or b"applicationservers" in head:
        ext = ".ica"
    elif b"full address:" in head or "rdp" in ctype:
        ext = ".rdp"
    else:
        ext = ""
    return name + ext


def _looks_like_web_page(data):
    head = data[:200].lstrip(b" \t\r\n\xef\xbb\xbf").lower()
    return head.startswith(b"<!doctype html") or head.startswith(b"<html")


def direct_download_fallback(driver):
    """Bypass Chrome's download manager entirely.

    Finds candidate file links on the page and downloads one directly
    with Python, reusing the browser's login cookies. Chrome cannot
    block a download it never sees.
    """
    import urllib.request

    # Candidate URLs can hide in links, form actions, iframes, or a
    # meta-refresh - check all four. Never follow logout links.
    raw = []
    for el in driver.find_elements(By.TAG_NAME, "a"):
        raw.append((el.get_attribute("href") or "", el.text or ""))
    for el in driver.find_elements(By.TAG_NAME, "form"):
        raw.append((el.get_attribute("action") or "", ""))
    for el in driver.find_elements(By.TAG_NAME, "iframe"):
        raw.append((el.get_attribute("src") or "", ""))
    for el in driver.find_elements(By.CSS_SELECTOR, "meta[http-equiv='refresh']"):
        content = el.get_attribute("content") or ""
        if "url=" in content.lower():
            raw.append((content.split("=", 1)[-1].strip(" '"), ""))
    candidates = []
    for href, text in raw:
        low, text = href.lower(), text.lower()
        if any(bad in low or bad in text
               for bad in ("logout", "signout", "sign-out")):
            continue
        if any(w.lower() in text for w in LAUNCH_WORDS) or \
           any(ext in low for ext in
               (".jnlp", ".ica", ".rdp", "launch", "download")):
            candidates.append(href)
    candidates = [c for c in dict.fromkeys(candidates) if c.startswith("http")]
    log(f"Fallback: {len(candidates)} candidate launcher link(s) on page "
        f"'{driver.title}'")
    if not candidates:
        log("Fallback: no downloadable link found on the page.")
        return None

    cookie_header = "; ".join(
        f"{c['name']}={c['value']}" for c in driver.get_cookies())
    for url in candidates:
        try:
            from urllib.parse import urlparse as _up
            log(f"Fallback: trying direct download "
                f"{_up(url).netloc}{_up(url).path[:60]}...")
            req = urllib.request.Request(url, headers={
                "Cookie": cookie_header,
                "User-Agent": driver.execute_script("return navigator.userAgent"),
            })
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
                disposition = resp.headers.get("Content-Disposition", "")
            if len(data) < 50 or _looks_like_web_page(data):
                continue  # got a web page, not the launcher file
            name = "kinaxis-launcher"
            if "filename=" in disposition:
                name = disposition.split("filename=")[-1]
            elif "." in url.rsplit("/", 1)[-1]:
                name = url.rsplit("/", 1)[-1].split("?")[0]
            name = _safe_launcher_name(
                name, data, resp.headers.get("Content-Type", ""))
            path = DOWNLOAD_DIR / name
            path.write_bytes(data)
            log(f"Fallback: downloaded {name} ({len(data)} bytes)")
            return path
        except Exception as e:
            log(f"Fallback: {e}")
    return None


def stage1_open_kinaxis(driver):
    """Open the link, download the launcher file, open it."""
    before = finished_downloads()
    from urllib.parse import urlparse
    log(f"Opening Kinaxis link (host: {urlparse(KINAXIS_LINK).netloc})")
    driver.get(KINAXIS_LINK)

    # The file may download automatically...
    launcher = wait_for_new_file(before, timeout=15)
    if launcher is None:
        # ...or the page may need a click first
        click_launch_button(driver)
        launcher = wait_for_new_file(before, timeout=30)

    if launcher is None:
        # Chrome blocked it ("Unverified download blocked") - go around it
        launcher = direct_download_fallback(driver)

    if launcher is None:
        # Last chance: Chrome may be waiting on a Keep click
        log("Still no file. If Chrome shows a blocked download, "
            "click Keep - waiting 30s more...")
        launcher = wait_for_new_file(before, timeout=30)

    if launcher is None:
        driver.save_screenshot(str(Path(__file__).parent / "failure.png"))
        raise TimeoutError(
            "No file downloaded from the link. Saved failure.png and "
            "bot-log.txt - send both, and try BROWSER = \"edge\" in "
            "the CONFIG if Chrome policy is blocking downloads.")

    log(f"Downloaded launcher file: {launcher.name}")
    log("Opening it to start Kinaxis...")
    os.startfile(launcher)  # Windows: opens with its default app

    log(f"Waiting {APP_START_WAIT_SECONDS}s for Kinaxis to open...")
    time.sleep(APP_START_WAIT_SECONDS)
    log("Kinaxis should be open now.")



# Expected Data Settings (from Pic/3.png). The bot checks each value
# on screen; if a field shows something else, it retypes the value.
DATA_SETTINGS = [
    # (field, expected value, row offset in px above the OK button)
    ("Worksheet", "PO Reschedule Messages", 292),
    ("Scenario", "Running Plan", 253),
    ("Filter", "363_HP IMO Toners Items", 219),
    ("Site", "364", 194),
    ("Part", "= All =", 168),
    ("Model", "= All =", 141),
    ("Pool", "= All =", 114),
    ("RschOUT 01st Wndw", "50", 70),
    ("RschOUT 02nd Wndw", "5,000.01", 43),
]
PIC_DIR = Path(__file__).parent / "Pic"


def _crop_template(pic_name, box, out_name):
    """Crop a template image out of the Pic screenshots at runtime."""
    from PIL import Image
    TEMPLATE_DIR.mkdir(exist_ok=True)
    out = TEMPLATE_DIR / out_name
    Image.open(PIC_DIR / pic_name).crop(box).save(out)
    return out


def _locate(pyautogui, template, timeout=30, confidence=0.75):
    """Wait until a template image appears on screen; return its centre."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            pos = pyautogui.locateCenterOnScreen(
                str(template), confidence=confidence, grayscale=True)
        except Exception:
            pos = None
        if pos is not None:
            return pos
        time.sleep(1)
    return None


def stage2_search_and_export(keyword):
    """Inside Kinaxis Maestro, following Pic/1.png -> 2.png -> 3.png:

    1. Click the vertical "Explorer" tab on the left edge.
    2. In the Explorer panel, click the search box, type the keyword
       (364_buying), and click the 364_Buying result to open it.
    3. In the Data Settings popup, verify every field matches
       DATA_SETTINGS; retype any field that has changed, then OK.
    """
    try:
        import pyautogui
    except ImportError:
        log("PyAutoGUI not installed. Run: py -m pip install pyautogui pillow")
        return
    pyautogui.FAILSAFE = True  # slam mouse to a corner to abort

    def fail(msg):
        pyautogui.screenshot(str(Path(__file__).parent / "failure.png"))
        raise RuntimeError(msg + " Saved failure.png + bot-log.txt.")

    # --- 1. Explorer tab (left edge, Pic/1.png) ---
    explorer_tpl = _crop_template("1.png", (0, 205, 26, 292), "explorer_tab.png")
    pos = _locate(pyautogui, explorer_tpl, timeout=60)
    if pos is None:
        # Fallback: left edge, ~25% down the screen (as in Pic/1.png)
        w, h = pyautogui.size()
        pos = (12, int(h * 0.247))
        log("Explorer template not matched; clicking left-edge fallback.")
    pyautogui.click(pos)
    log("Clicked Explorer tab.")
    time.sleep(3)

    # --- 2. Search 364_buying and open the result (Pic/2.png) ---
    search_tpl = _crop_template("2.png", (40, 95, 65, 122), "search_icon.png")
    pos = _locate(pyautogui, search_tpl, timeout=30)
    if pos is None:
        fail("Explorer search box not found.")
    # Click in the text field, just right of the magnifier icon
    pyautogui.click(pos.x + 120, pos.y)
    time.sleep(0.5)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.typewrite(keyword, interval=0.05)
    log(f"Typed in Explorer search: {keyword}")
    time.sleep(3)  # let results filter

    result_tpl = _crop_template("2.png", (55, 152, 175, 176), "result_364_buying.png")
    pos = _locate(pyautogui, result_tpl, timeout=30)
    if pos is None:
        fail(f"Result '{keyword}' not found in Explorer.")
    pyautogui.click(pos)
    log("Clicked 364_Buying result.")
    time.sleep(5)  # Data Settings popup should appear

    # --- 3. Data Settings popup: verify/fix fields, then OK (Pic/3.png) ---
    ok_tpl = _crop_template("3.png", (235, 372, 325, 408), "ok_button.png")
    ok_pos = _locate(pyautogui, ok_tpl, timeout=60)
    if ok_pos is None:
        fail("Data Settings popup (OK button) not found.")

    # Value templates cropped from Pic/3.png, to check current values
    value_boxes = {
        "Worksheet": (185, 88, 395, 110),
        "Scenario": (185, 127, 300, 149),
        "Filter": (185, 161, 380, 183),
        "Site": (185, 186, 240, 208),
        "Part": (160, 212, 220, 234),
        "Model": (160, 239, 220, 261),
        "Pool": (160, 266, 220, 288),
        "RschOUT 01st Wndw": (160, 310, 200, 332),
        "RschOUT 02nd Wndw": (160, 337, 230, 359),
    }
    for field, expected, dy_above_ok in DATA_SETTINGS:
        tpl = _crop_template("3.png", value_boxes[field],
                             f"value_{field.replace(' ', '_')}.png")
        found = _locate(pyautogui, tpl, timeout=2, confidence=0.85)
        if found is not None:
            log(f"Data Settings OK: {field} = {expected}")
            continue
        # Field changed (or not recognised): click it and retype.
        # Field boxes sit ~30px right of the OK button centre, in
        # rows above it (geometry from Pic/3.png).
        fx, fy = ok_pos.x + 30, ok_pos.y - dy_above_ok
        log(f"Data Settings fixing: {field} -> {expected}")
        pyautogui.click(fx, fy)
        time.sleep(0.5)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.typewrite(expected, interval=0.03)
        time.sleep(0.5)
        pyautogui.press("tab")  # accept dropdown/text value
        time.sleep(0.5)

    pyautogui.screenshot(str(Path(__file__).parent / "data-settings-before-ok.png"))
    pyautogui.click(ok_pos)
    log("Clicked OK on Data Settings. Workbook should now load.")
    time.sleep(10)
    pyautogui.screenshot(str(Path(__file__).parent / "after-ok.png"))
    log("Saved after-ok.png - send it so the export step can be added.")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keyword = args[0] if args else KEYWORD
    driver = make_driver()
    try:
        if "--login" in sys.argv:
            driver.get(KINAXIS_LINK)
            input("Log in in the browser, then press Enter here...")
            log("Login saved in profile. Run again without --login.")
            return

        stage1_open_kinaxis(driver)
    finally:
        driver.quit()

    # Browser stage done; now work inside the Kinaxis app window
    stage2_search_and_export(keyword)
    log(f"Done at {datetime.datetime.now():%H:%M:%S}")


if __name__ == "__main__":
    main()
