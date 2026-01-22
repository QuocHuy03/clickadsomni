from PyQt5.QtCore import QThread, pyqtSignal
# Playwright exceptions
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError
from .browser_manager import BrowserManager
from .capsolver_client import CapSolverClient
import time
import random
import re

class ClickAdsWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str)
    click_tracked = pyqtSignal(str, str)  # Signal: (profile_id, domain)

    def __init__(self, profile_id, data_list, device_type="PC", scroll_duration=10, proxy=None, cookie=None, window_args=None, profile_name=None, capsolver_api_key=""):
        super().__init__()
        self.profile_id = profile_id
        self.data_list = data_list # List of "keyword|domain"
        self.device_type = device_type
        self.scroll_duration = scroll_duration
        self.proxy = proxy
        self.cookie = cookie
        self.window_args = window_args
        self.profile_name = profile_name  # Custom profile name
        self.capsolver_api_key = capsolver_api_key  # CapSolver API key
        
        # Debug log
        # Debug log
        print(f"[DEBUG WORKER INIT] Key passed to worker: repr={repr(self.capsolver_api_key)}, type={type(self.capsolver_api_key)}")
        
        if self.capsolver_api_key:
            print(f"[DEBUG] Profile {profile_id}: CapSolver API key loaded: {self.capsolver_api_key[:10]}...")
        else:
            print(f"[DEBUG] Profile {profile_id}: CapSolver API key is EMPTY!")
        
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
                window_args=self.window_args,
                profile_name=self.profile_name
            )
            
            if not success:
                self.log(f"Failed to start browser: {msg}")
                self.status_signal.emit("Error")
                return

            self.status_signal.emit("Browser Open")
            page = self.browser_manager.pages.get(self.profile_id)
            
            if not page:
                self.log("Failed to get page reference")
                self.status_signal.emit("Error")
                return
            
            # --- IP Check ---
            self.log("Checking IP on time.gologin.com...")
            self.update_action("Checking IP")
            try:
                page.goto("https://time.gologin.com/")
                self.interruptible_sleep(5) # Wait for user to see IP
            except Exception as e:
                self.log(f"IP Check failed: {e}")
            # ----------------
            
            # Parse Data - Extract keywords and domains separately
            keywords = []
            domains = []
            
            for line in self.data_list.split('\n'):
                if '|' in line:
                    parts = line.split('|')
                    keyword = parts[0].strip()
                    domain = parts[1].strip()
                    if keyword not in keywords:
                        keywords.append(keyword)
                    if domain not in domains:
                        domains.append(domain)
            
            if not keywords or not domains:
                self.log("No valid keywords or domains found.")
                return

            while self.is_running:
                # Pick a random keyword (can match multiple domains)
                keyword = random.choice(keywords)
                self.log(f"Processing keyword: {keyword} (will match domains: {', '.join(domains)})")
                self.update_action(f"Search: {keyword}")
                
                # Clear browsing data (using CDP via Playwright)
                try:
                    self.log("Clearing browsing data before search...")
                    context = self.browser_manager.contexts.get(self.profile_id)
                    if context:
                        # Clear cookies
                        context.clear_cookies()
                    self.log("Browsing data cleared.")
                except Exception as e:
                    self.log(f"Could not clear data: {e}")
                
                # 1. Open Google
                try:
                    page.goto("https://www.google.com")
                    self.interruptible_sleep(random.uniform(2, 4))
                except:
                    break
                
                # 2. Search
                try:
                    search_box = None
                    # Try different selectors for Search Box
                    # Find search box using Playwright
                    search_box = page.locator('textarea[name="q"]').first
                    if not search_box.is_visible():
                        search_box = page.locator('input[name="q"]').first
                    
                    if search_box.is_visible():
                        search_box.fill(keyword)
                        self.interruptible_sleep(random.uniform(0.5, 1.5))
                        search_box.press('Enter')
                        self.interruptible_sleep(random.uniform(3, 5))
                    else:
                        self.log("Could not find search box")
                        continue
                        
                except Exception as e:
                    self.log(f"Search error: {e}")
                    continue

                # Check for CAPTCHA after search
                if self.detect_recaptcha(page):
                    self.log("⚠️ Google CAPTCHA detected after search!")
                    solved = self.solve_recaptcha_with_capsolver(page)
                    if solved:
                        self.log("✅ CAPTCHA bypassed successfully!")
                        # Wait longer for results to load after bypass
                        self.interruptible_sleep(random.uniform(8, 12))
                    else:
                        self.log("❌ Failed to bypass CAPTCHA. Skipping this search...")
                        continue

                # 3. Analyze Ads - Check ALL domains, not just one
                self.status_signal.emit("Scanning Ads...")
                clicks_made = 0
                max_clicks_per_search = random.randint(1, min(3, len(domains)))  # Click 1-3 different domains
                # 3. Scan for Ads with target domains
                try:
                    self.log("Scanning for ads...")
                    self.update_action("Scanning Ads")
                    self.interruptible_sleep(random.uniform(2, 4))
                    
                    # Find ad elements using Playwright
                    ad_elements = page.locator('[data-text-ad], [data-ved], div[data-async-context*="ads"]').all()
                    
                    clicks_made = 0
                    max_clicks_per_search = len(domains)  # One click per domain
                    clicked_domains = []  # Track which domains we've clicked
                    
                    for ad in ad_elements:
                        if not self.is_running or clicks_made >= max_clicks_per_search: 
                            break
                        try:
                            # Extract links from ad element
                            links = ad.locator("a").all()
                            valid_link = None
                            matched_domain = None
                            
                            for link in links:
                                href = link.get_attribute("href") or ""
                                data_pcu = link.get_attribute("data-pcu") or ""
                                displayed_url = link.inner_text() or ""
                                
                                # Check if ANY domain matches
                                for domain in domains:
                                    if domain in clicked_domains:
                                        continue
                                    if domain in href or domain in data_pcu or domain in displayed_url:
                                        valid_link = link
                                        matched_domain = domain
                                        break
                                
                                if valid_link:
                                    break
                            
                            if valid_link and matched_domain:
                                self.log(f"Found target ad for {matched_domain}")
                                self.update_action(f"Clicking Ad: {matched_domain}")
                                
                                # Scroll to element and click using Playwright
                                try:
                                    valid_link.scroll_into_view_if_needed()
                                    self.interruptible_sleep(random.uniform(0.5, 1.5))
                                except:
                                    pass
                                
                                valid_link.click()
                                clicks_made += 1
                                clicked_domains.append(matched_domain)
                                self.log(f"Clicked ad for {matched_domain} ({clicks_made}/{max_clicks_per_search})")
                                
                                # Track ad click for history
                                self.click_tracked.emit(self.profile_id, matched_domain)
                                
                                self.interruptible_sleep(random.uniform(2, 4))
                                
                        except Exception as e:
                            print(f"Ad check error: {e}")
                            
                except Exception as e:
                    self.log(f"Ad scan error: {e}")
                
                # 4. Browse (scroll + random click)
                if clicks_made > 0:
                    self.log(f"Clicked {clicks_made} different domain(s): {', '.join(clicked_domains)}")
                    self.status_signal.emit("Browsing Site...")
                    self.perform_random_scrolls_and_clicks(page)
                else:
                    self.log("No matching ads found for this keyword, moving to next search.")
                    self.interruptible_sleep(random.uniform(3, 5))

        except Exception as e:
            self.log(f"Worker Error: {e}")
            self.status_signal.emit("Error")
        finally:
            self.browser_manager.close_browser(self.profile_id)
            self.status_signal.emit("Stopped")
            self.action_signal.emit("Stopped")

    def perform_random_scrolls_and_clicks(self, driver):
        start_time = time.time()
        scroll_count = 0
        
        self.log(f"Starting browsing for {self.scroll_duration} seconds...")
        
        while self.is_running and (time.time() - start_time) < self.scroll_duration:
            # Calculate remaining time
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            scroll_count += 1
            
            # Smooth Scroll
            direction = random.choice(["up", "down", "down", "down"])
            if direction == "down":
                scroll_amount = random.randint(300, 700)
                # Smooth scroll by breaking into smaller increments
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    driver.execute_script(f"window.scrollBy(0, {scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            else:
                scroll_amount = random.randint(200, 500)
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    driver.execute_script(f"window.scrollBy(0, -{scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            
            # Check time again before sleep
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            # Sleep between scrolls, but not longer than remaining time
            sleep_time = min(random.uniform(1, 3), remaining)
            self.interruptible_sleep(sleep_time)
            
            # Random Click (higher probability for more natural behavior)
            # 50% chance to click on internal link
            if random.random() < 0.5:
                try:
                    from selenium.webdriver.common.by import By
                    # Find random links on page that are internal
                    current_host = driver.execute_script("return window.location.hostname")
                    links = driver.find_elements(By.TAG_NAME, "a")
                    
                    clickable = []
                    for l in links:
                        try:
                            h = l.get_attribute("href")
                            # Only click internal links (same domain) and not too long URLs
                            if h and current_host in h and len(h) < 150:
                                # Check if link is visible and enabled
                                if l.is_displayed() and l.is_enabled():
                                    clickable.append(l)
                        except:
                            pass
                    
                    if clickable:
                        # Pick random link
                        target = random.choice(clickable)
                        
                        # Scroll to link first (more natural)
                        try:
                            driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", target)
                            self.interruptible_sleep(random.uniform(0.5, 1.5))
                        except:
                            pass
                        
                        self.log(f"Clicking internal link: {target.get_attribute('href')[:50]}...")
                        
                        try:
                            target.click()
                        except:
                            # Fallback to JS click if normal click fails
                            driver.execute_script("arguments[0].click();", target)
                        
                        # Check remaining time before sleep after click
                        elapsed = time.time() - start_time
                        remaining = self.scroll_duration - elapsed
                        if remaining > 0:
                            # Wait longer after clicking (2-6 seconds)
                            sleep_time = min(random.uniform(2, 6), remaining)
                            self.interruptible_sleep(sleep_time)
                except Exception as e:
                    self.log(f"Click attempt failed: {e}")
                    pass
        
        total_time = time.time() - start_time
        self.log(f"Browsing completed: {scroll_count} scrolls in {total_time:.1f}s")

    def perform_random_scrolls_and_clicks(self, page):
        """Perform random scrolls and clicks using Playwright page."""
        start_time = time.time()
        scroll_count = 0
        
        self.log(f"Starting browsing for {self.scroll_duration} seconds...")
        
        while self.is_running and (time.time() - start_time) < self.scroll_duration:
            # Calculate remaining time
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            scroll_count += 1
            
            # Smooth Scroll using Playwright page.evaluate
            direction = random.choice(["up", "down", "down", "down"])
            if direction == "down":
                scroll_amount = random.randint(300, 700)
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    page.evaluate(f"window.scrollBy(0, {scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            else:
                scroll_amount = random.randint(200, 500)
                steps = random.randint(15, 30)
                for i in range(steps):
                    if not self.is_running:
                        break
                    page.evaluate(f"window.scrollBy(0, -{scroll_amount // steps})")
                    time.sleep(random.uniform(0.02, 0.05))
            
            # Check time again before sleep
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            # Sleep between scrolls
            sleep_time = min(random.uniform(1, 3), remaining)
            self.interruptible_sleep(sleep_time)
            
            # Random Click on internal links
            if random.random() < 0.5:
                try:
                    # Get current hostname
                    current_host = page.evaluate("window.location.hostname")
                    
                    # Find all links
                    links = page.locator("a").all()
                    
                    clickable = []
                    for link in links:
                        try:
                            href = link.get_attribute("href")
                            if href and current_host in href and len(href) < 150:
                                if link.is_visible():
                                    clickable.append(link)
                        except:
                            pass
                    
                    if clickable:
                        target = random.choice(clickable)
                        
                        # Scroll to link
                        try:
                            target.scroll_into_view_if_needed()
                            self.interruptible_sleep(random.uniform(0.5, 1.5))
                        except:
                            pass
                        
                        href = target.get_attribute("href")
                        self.log(f"Clicking internal link: {href[:50] if href else 'unknown'}...")
                        
                        try:
                            target.click()
                        except:
                            # Fallback to JS click
                            page.evaluate("(element) => element.click()", target)
                        
                        # Wait after click
                        elapsed = time.time() - start_time
                        remaining = self.scroll_duration - elapsed
                        if remaining > 0:
                            sleep_time = min(random.uniform(2, 6), remaining)
                            self.interruptible_sleep(sleep_time)
                except Exception as e:
                    self.log(f"Click attempt failed: {e}")
                    pass
        
        total_time = time.time() - start_time
        self.log(f"Browsing completed: {scroll_count} scrolls in {total_time:.1f}s")


    def detect_recaptcha(self, page):
        """
        Detect if reCAPTCHA v2 is present on the page
        
        Args:
            page: Playwright page object
            
        Returns:
            bool: True if reCAPTCHA is detected
        """
        try:
            # Check for reCAPTCHA iframe
            recaptcha_iframe = page.locator('iframe[src*="google.com/recaptcha"]').first
            if recaptcha_iframe.count() > 0:
                return True
            
            # Check for reCAPTCHA checkbox
            recaptcha_checkbox = page.locator('.g-recaptcha').first
            if recaptcha_checkbox.count() > 0:
                return True
                
            return False
        except Exception as e:
            self.log(f"Error detecting reCAPTCHA: {e}")
            return False
    
    def solve_recaptcha_with_capsolver(self, page, website_key="6LfwuyUTAAAAAOAmoS0fdqijC2PbbdH4kjq62Y1b"):
        """
        Solve reCAPTCHA v2 using CapSolver API
        
        Args:
            page: Playwright page object
            website_key: reCAPTCHA site key (default is Google Search key)
            
        Returns:
            bool: True if CAPTCHA was solved successfully
        """
        if not self.capsolver_api_key:
            self.log("⚠️ CapSolver API key not set. Cannot solve CAPTCHA.")
            return False
        
        try:
            self.log("🔍 reCAPTCHA detected! Attempting to solve with CapSolver...")
            self.update_action("Solving CAPTCHA...")
            
            # Get current URL
            current_url = page.url
            
            # Initialize CapSolver client
            capsolver = CapSolverClient(self.capsolver_api_key)
            
            # Solve CAPTCHA
            result = capsolver.solve_recaptcha_v2(current_url, website_key)
            
            if result.get("success"):
                solution = result.get("solution")
                self.log(f"✅ CAPTCHA solved! Injecting solution...")
                
                # Inject solution token into page with improved script
                inject_script = f"""
                (function() {{
                    var token = '{solution}';
                    var foundCallback = false;
                    
                    // 1. Set textarea value
                    var el = document.getElementById('g-recaptcha-response');
                    if (el) {{ el.value = token; }}
                    else {{
                        el = document.createElement('textarea');
                        el.id = 'g-recaptcha-response';
                        el.name = 'g-recaptcha-response';
                        el.value = token;
                        el.style.display = 'none';
                        document.body.appendChild(el);
                    }}
                    
                    // 2. Try to find and call the callback function
                    if (typeof ___grecaptcha_cfg !== 'undefined' && ___grecaptcha_cfg.clients) {{
                        for (var i in ___grecaptcha_cfg.clients) {{
                            var client = ___grecaptcha_cfg.clients[i];
                            
                            // Check explicit callback
                            if (client.callback) {{
                                if (typeof client.callback === 'function') {{
                                    client.callback(token);
                                    foundCallback = true;
                                    console.log('Called client.callback');
                                }} else if (typeof client.callback === 'string' && window[client.callback]) {{
                                    window[client.callback](token);
                                    foundCallback = true;
                                    console.log('Called window[client.callback]');
                                }}
                            }}
                            
                            // Check promise-callback
                            if (client.promise_callback) {{
                                if (typeof client.promise_callback === 'function') {{
                                    client.promise_callback(token);
                                    foundCallback = true;
                                    console.log('Called client.promise_callback');
                                }}
                            }}
                        }}
                    }}
                    
                    return foundCallback;
                }})();
                """
                
                callback_triggered = page.evaluate(inject_script)
                self.log(f"✅ Solution injected! Callback triggered: {callback_triggered}")
                
                # Wait for page to process
                self.interruptible_sleep(2)
                
                # Wait for page to process
                self.interruptible_sleep(2)
                
                # Try to submit the form
                submitted = False
                try:
                    # Method 1: Click submit button if visible
                    submit_button = page.locator('button[type="submit"], input[type="submit"], #captcha-form #submit').first
                    if submit_button.is_visible():
                        submit_button.click()
                        self.log("✅ Form submit button clicked!")
                        submitted = True
                    
                    if not submitted:
                        self.log("⚠️ Submit button not found/visible, trying to submit ALL forms...")
                        page.evaluate("""
                            var forms = document.forms;
                            if (forms.length > 0) {
                                for (var i = 0; i < forms.length; i++) {
                                    try { forms[i].submit(); } catch(e) {}
                                }
                            } else {
                                // Fallback for some google pages where form is implicit?
                                // Try finding button with text 'Submit'
                                var xpath = "//button[contains(text(), 'Submit')] | //input[@value='Submit']";
                                var result = document.evaluate(xpath, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null);
                                if (result.singleNodeValue) {
                                    result.singleNodeValue.click();
                                }
                            }
                        """)
                        self.log("✅ Bruteforce submit triggered!")
                        submitted = True
                        
                    if submitted:
                        # Wait for navigation/reload
                        self.interruptible_sleep(5)
                        try:
                            page.wait_for_load_state('load', timeout=15000)
                        except:
                            pass
                        return True
                        
                except Exception as e:
                    self.log(f"⚠️ Error submitting form: {e}")
                    pass
                
                return True # Return true anyway as callback might have autod it
            else:
                error = result.get("error", "Unknown error")
                self.log(f"❌ CapSolver failed: {error}")
                return False
                
        except Exception as e:
            self.log(f"❌ Error solving CAPTCHA: {e}")
            return False

    def stop(self):
        self.is_running = False

