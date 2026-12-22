# Kinaxis Export Bot (Selenium + desktop app)

Your Kinaxis link opens a page that **downloads a launcher file**;
opening that file starts the Kinaxis app. So the bot has two stages:

1. **Selenium** — opens the link, downloads the launcher file
   (clicking Launch/Open/Download if the page needs a click),
   then opens the file so Kinaxis starts.
2. **PyAutoGUI** — inside the Kinaxis app window, finds the search
   box on screen, types the keyword, clicks Export.

## Setup (Windows)

1. Check Python: `py --version`
   (`python --version` may not work if Python isn't on PATH — `py` is fine.)
2. Install packages:
   ```
   py -m pip install selenium pyautogui pillow
   ```
   Modern Selenium downloads the matching Chrome driver automatically.
3. Smoke test (Chrome should open and search Google by itself):
   ```
   py test_selenium.py
   ```
   Run from Command Prompt (`C:\...>`), not inside Python (`>>>`).
   If you see `>>>`, type `exit()` first.

## Configure

Edit the CONFIG block at the top of `kinaxis_bot.py`:

- `KINAXIS_LINK` — the link/shortcut address you have
- `KEYWORD` — the keyword to search
- `APP_START_WAIT_SECONDS` — how long Kinaxis takes to open

## Run

First time only — log in yourself (SSO/OTP stays yours; the session
is saved in `kinaxis-profile/`):

```
py kinaxis_bot.py --login
```

Normal runs:

```
py kinaxis_bot.py
py kinaxis_bot.py "PART-12345"
```

## Stage 2 templates (one-time)

The first normal run opens Kinaxis and saves `kinaxis-screen.png`.
From that screenshot, crop two small images and save them as:

```
templates/search_box.png     <- tight crop of the search bar/tab
templates/export_button.png  <- tight crop of the Export button
```

Crop tightly around just the element, at the same screen resolution
and zoom you normally use. After that, runs will search and export
automatically. If Kinaxis shows a save dialog after Export, that
step needs one more template/screenshot to automate.

## Troubleshooting

- **No file downloads:** the bot saves `failure.png`. Check whether
  the page wanted a login or a differently-named button, and add
  that word to `LAUNCH_WORDS` in the CONFIG.
- **"Chrome is controlled by automated software" + download blocked:**
  the banner itself is harmless. The block is usually Chrome
  treating the launcher file as dangerous/insecure. The bot now
  disables Safe Browsing in its own profile and hides the automation
  flag. If it still blocks:
  1. Delete the `kinaxis-profile` folder and run `--login` again
     (old profile settings can keep the block).
  2. Check the exact message: "Insecure download blocked" ->
     in that Chrome window open `chrome://settings/content/insecureContent`
     and add your Kinaxis site under "Allowed".
     "This file may be dangerous" -> click **Keep** once in the
     downloads bar; Chrome usually remembers for that site.
  3. If your company manages Chrome by policy, downloads of
     `.jnlp`/`.ica` may be blocked for automation only - try Edge
     (`webdriver.Edge()`), which often has different policy.
- **Windows asks "How do you want to open this file?"** — the
  launcher type (`.jnlp`, `.ica`, `.rdp`...) isn't associated yet.
  Open it once manually, tick "Always use this app", and the bot
  will work after that.
- **Kinaxis opens in Edge:** change `webdriver.Chrome()` to
  `webdriver.Edge()` and `ChromeOptions` to `EdgeOptions`.
- **Installs blocked on company laptop:** ask IT to allow PyPI, or
  use a proxy: `py -m pip install selenium --proxy http://your-proxy:port`

## After Kinaxis opens (Pic/1.png -> 2.png -> 3.png)

The bot now continues inside Kinaxis Maestro:

1. Clicks the vertical **Explorer** tab on the left edge.
2. Types **364_buying** in the Explorer search and clicks the
   **364_Buying** result.
3. In the **Data Settings** popup it verifies each field against
   Pic/3.png (Worksheet: PO Reschedule Messages, Scenario: Running
   Plan, Filter: 363_HP IMO Toners Items, Site: 364, Part/Model/Pool:
   = All =, RschOUT 01st Wndw: 50, 02nd Wndw: 5,000.01). Any field
   that has changed is retyped back, then it clicks **OK**.
4. Saves `data-settings-before-ok.png` and `after-ok.png` so the
   next step (export) can be built from what the workbook shows.

Templates are cropped automatically from the `Pic/` screenshots at
runtime, so keep that folder next to `kinaxis_bot.py`. Keep Kinaxis
maximised at the same resolution/zoom as the screenshots. To abort
mid-run, slam the mouse into a screen corner (PyAutoGUI failsafe).
