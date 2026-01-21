from PyQt5.QtCore import QThread, pyqtSignal
from selenium.common.exceptions import WebDriverException
from .browser_manager import BrowserManager
import time
import random
import re

class ClickAdsWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str)

    def __init__(self, profile_id, data_list, device_type="PC", scroll_duration=10, proxy=None, cookie=None, window_args=None):
        super().__init__()
        self.profile_id = profile_id
        self.data_list = data_list # List of "keyword|domain"
        self.device_type = device_type
        self.scroll_duration = scroll_duration
        self.proxy = proxy
        self.cookie = cookie
        self.window_args = window_args
        
        self.is_running = True
        self.browser_manager = BrowserManager()
        
    def log(self, msg):
        self.log_signal.emit(f"[{self.profile_id}] {msg}")

    def update_action(self, action):
        self.action_signal.emit(action)
        
    def interruptible_sleep(self, seconds):
        start = time.time()
        while self.is_running and (time.time() - start) < seconds:
            time.sleep(0.5)

    def run(self):
        try:
            self.log(f"Starting Click Ads Worker ({self.device_type})")
            self.status_signal.emit("Starting...")
            
            # Setup Mobile Emulation in window_args if needed
            if self.device_type == "Mobile":
                if not self.window_args: self.window_args = {}
                self.window_args['is_mobile'] = True
            
            success, msg = self.browser_manager.start_browser(
                self.profile_id, 
                proxy=self.proxy, 
                cookie=self.cookie, 
                window_args=self.window_args
            )
            
            if not success:
                self.log(f"Failed to start browser: {msg}")
                self.status_signal.emit("Error")
                return

            self.status_signal.emit("Browser Open")
            self.status_signal.emit("Browser Open")
            driver = self.browser_manager.drivers.get(self.profile_id)
            
            # --- IP Check ---
            self.log("Checking IP on time.gologin.com...")
            self.update_action("Checking IP")
            try:
                driver.get("https://time.gologin.com/")
                self.interruptible_sleep(5) # Wait for user to see IP
            except Exception as e:
                self.log(f"IP Check failed: {e}")
            # ----------------
            
            # Parse Data

            targets = []
            for line in self.data_list.split('\n'):
                if '|' in line:
                    parts = line.split('|')
                    targets.append((parts[0].strip(), parts[1].strip()))
            
            if not targets:
                self.log("No valid targets (keyword|domain) found.")
                return

            while self.is_running:
                # Pick a random target
                keyword, target_domain = random.choice(targets)
                self.log(f"Processing: {keyword} -> {target_domain}")
                self.update_action(f"Search: {keyword}")
                
                # 1. Open Google
                try:
                    driver.get("https://www.google.com")
                    self.interruptible_sleep(random.uniform(2, 4))
                except:
                    break
                
                # 2. Search
                try:
                    from selenium.webdriver.common.by import By
                    from selenium.webdriver.common.keys import Keys
                    
                    search_box = None
                    # Try different selectors for Search Box
                    selectors = [
                        "//textarea[@aria-label='Google Search']",
                        "//input[@name='q']",
                        "//textarea[@name='q']"
                    ]
                    
                    for xpath in selectors:
                        try:
                            elems = driver.find_elements(By.XPATH, xpath)
                            if elems:
                                search_box = elems[0]
                                break
                        except:
                            pass
                            
                    if search_box:
                        search_box.clear()
                        search_box.send_keys(keyword)
                        self.interruptible_sleep(0.5)
                        search_box.send_keys(Keys.ENTER)
                        self.interruptible_sleep(random.uniform(3, 5))
                    else:
                        self.log("Could not find search box")
                        continue
                        
                except Exception as e:
                    self.log(f"Search error: {e}")
                    continue

                # 3. Analyze Ads
                self.status_signal.emit("Scanning Ads...")
                found_click = False
                
                try:
                    # Logic to find ads matching domain
                    # User Xpath: (//div[@aria-label="Ads"]//div[@class='uEierd']//a[contains(@class, "cz3goc")])[idnex]
                    # Also check data-pcu
                    
                    ad_elements = driver.find_elements(By.XPATH, "//div[@aria-label='Ads']//div[contains(@class, 'uEierd')]")
                    self.log(f"Found {len(ad_elements)} ads on page.")
                    
                    for ad in ad_elements:
                        if not self.is_running: break
                        try:
                            # Check for link with domain
                            links = ad.find_elements(By.TAG_NAME, "a")
                            valid_link = None
                            
                            for link in links:
                                href = link.get_attribute("href")
                                data_pcu = link.get_attribute("data-pcu")
                                displayed_url = link.text
                                
                                # Check if target domain is in href, data-pcu, or visible text
                                if target_domain in str(href) or target_domain in str(data_pcu) or target_domain in displayed_url:
                                    valid_link = link
                                    break
                            
                            if valid_link:
                                self.log(f"Found target ad for {target_domain}")
                                self.update_action("Clicking Ad")
                                
                                # Scroll to element before clicking
                                try:
                                    driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest', behavior: 'smooth'});", valid_link)
                                    self.interruptible_sleep(random.uniform(1, 2))
                                except:
                                    pass
                                
                                # Click
                                valid_link.click()
                                found_click = True
                                break
                                
                        except Exception as e:
                            print(f"Ad check error: {e}")
                            
                except Exception as e:
                    self.log(f"Ad scan error: {e}")
                
                if found_click:
                    self.status_signal.emit("Browsing Site...")
                    self.interruptible_sleep(random.uniform(5, 8))
                    
                    # Scroll & Interact
                    self.perform_random_scrolls_and_clicks(driver)
                    
                    self.log("Finished Site Interaction")
                else:
                    self.log("Target domain not found in ads.")
                
                self.interruptible_sleep(random.uniform(3, 6))

        except Exception as e:
            self.log(f"Worker Error: {e}")
            self.status_signal.emit("Error")
        finally:
            self.browser_manager.close_browser(self.profile_id)
            self.status_signal.emit("Stopped")
            self.action_signal.emit("Stopped")

    def perform_random_scrolls_and_clicks(self, driver):
        start_time = time.time()
        
        while self.is_running and (time.time() - start_time) < self.scroll_duration:
            # Scroll
            direction = random.choice(["up", "down", "down", "down"])
            if direction == "down":
                scroll_amount = random.randint(300, 700)
                driver.execute_script(f"window.scrollBy(0, {scroll_amount})")
            else:
                scroll_amount = random.randint(200, 500)
                driver.execute_script(f"window.scrollBy(0, -{scroll_amount})")
            
            self.interruptible_sleep(random.uniform(1, 3))
            
            # Random Click (occasionally)
            if random.random() < 0.3:
                try:
                    from selenium.webdriver.common.by import By
                    # Find random links on page that are internal
                    current_host = driver.execute_script("return window.location.hostname")
                    links = driver.find_elements(By.TAG_NAME, "a")
                    
                    clickable = []
                    for l in links:
                        try:
                            h = l.get_attribute("href")
                            if h and current_host in h and len(h) < 150:
                                clickable.append(l)
                        except:
                            pass
                    
                    if clickable:
                        target = random.choice(clickable)
                        self.log("Clicking internal link...")
                        # Open in new tab or same? Let's just click.
                        # Actually if we click we might leave the page. 
                        # If we leave the page, we should go back or continue browsing there.
                        # For simplicity, we just scroll mostly.
                        # If we click, let's try to ensure it opens in new tab or we handle navigation.
                        # Simplest: just scroll for now as per "scroll chuột lên xuống... click random vào web"
                        # If he says "click random vào web", it implies internal navigation.
                        
                        target.click()
                        self.interruptible_sleep(random.uniform(3, 5))
                except:
                    pass

    def stop(self):
        self.is_running = False
