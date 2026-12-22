"""Quick Selenium smoke test: opens Google and searches by itself.
Run:  py test_selenium.py
If Chrome opens, types and searches, Selenium is working.
Use webdriver.Edge() instead of webdriver.Chrome() if Kinaxis opens in Edge.
"""
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
import time

driver = webdriver.Chrome()
driver.get("https://www.google.com")
box = driver.find_element(By.NAME, "q")        # find the search bar
box.send_keys("Kinaxis automation")            # type the keyword
box.send_keys(Keys.ENTER)
time.sleep(3)
print("Page title:", driver.title)
driver.quit()
print("Selenium works.")
