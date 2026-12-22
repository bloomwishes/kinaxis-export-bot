# Kinaxis Export Bot (Selenium)

Opens Kinaxis in Chrome, types a keyword into the search box,
clicks Export/Download, and saves the report with today's date.

## Setup (Windows)

1. Check Python: `py --version`
   (`python --version` may not work if Python isn't on PATH — `py` is fine.)
2. Install Selenium:
   ```
   py -m pip install selenium
   ```
   Modern Selenium downloads the matching Chrome driver automatically.
3. Check the version:
   ```
   py -c "import selenium; print(selenium.__version__)"
   ```
4. Smoke test (Chrome should open and search Google by itself):
   ```
   py test_selenium.py
   ```
   Run this from Command Prompt (`C:\...>` prompt), not inside Python (`>>>`).
   If you see `>>>`, type `exit()` first.

## Configure

Edit the CONFIG block at the top of `kinaxis_bot.py`:

- `KINAXIS_URL` — the address your Kinaxis shortcut opens
  (open the shortcut, copy the URL from the browser bar)
- `KEYWORD` — the default keyword to search
- `SEARCH_XPATHS` / `EXPORT_XPATHS` — only if the defaults don't match
  your Kinaxis screen

## Run

First time only — log in yourself (SSO/OTP stays yours, the bot
never types your password; the session is saved in `kinaxis-profile/`):

```
py kinaxis_bot.py --login
```

Normal runs:

```
py kinaxis_bot.py
py kinaxis_bot.py "PART-12345"
```

The report is saved to `downloads/` renamed with the keyword and date.
If a step fails, the bot saves `failure.png` showing what the screen
looked like — use it to fix the selectors.

## Notes

- If Kinaxis opens in Edge, change `webdriver.Chrome()` to
  `webdriver.Edge()` (and `ChromeOptions` to `EdgeOptions`).
- Company laptop blocking installs? Ask IT to allow PyPI, or use a
  proxy: `py -m pip install selenium --proxy http://your-proxy:port`
- Chrome opens then closes with a driver error? Update Chrome, delete
  `C:\Users\<you>\.cache\selenium`, and run again.
