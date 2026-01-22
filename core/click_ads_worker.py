from PyQt5.QtCore import QThread, pyqtSignal, QTimer
# Playwright exceptions
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError
from .browser_manager import BrowserManager
from .capsolver_client import CapSolverClient
import time
import random
import re
from urllib.parse import urlparse

class ClickAdsWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str)
    click_tracked = pyqtSignal(str, str)  # Signal: (profile_id, domain)

    def __init__(self, profile_id, data_list, device_type="PC", scroll_duration=10, proxy=None, cookie=None, window_args=None, profile_name=None, capsolver_api_key="", proxy_service_config=None):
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
        
        # Proxy service config
        self.proxy_service_config = proxy_service_config
        self.proxy_manager = None
        self.rotate_timer = None
        
        # Debug log
        print(f"[DEBUG WORKER INIT] Key passed to worker: repr={repr(self.capsolver_api_key)}, type={type(self.capsolver_api_key)}")
        
        if self.capsolver_api_key:
            print(f"[DEBUG] Profile {profile_id}: CapSolver API key loaded: {self.capsolver_api_key[:10]}...")
        else:
            print(f"[DEBUG] Profile {profile_id}: CapSolver API key is EMPTY!")
        
        self.is_running = True
        self.browser_manager = BrowserManager()
        
        # Initialize proxy manager if service is configured
        if proxy_service_config and proxy_service_config.get("type") != "None":
            self._init_proxy_manager()
        
    def log(self, msg):
        self.log_signal.emit(f"[{self.profile_id}] {msg}")

    def update_action(self, action):
        self.action_signal.emit(action)
    
    def is_page_valid(self, page):
        """Check if page is still valid and not closed"""
        try:
            if page is None:
                return False
            # Try to access page properties to check if it's still valid
            _ = page.url
            return True
        except:
            return False
    
    def _init_proxy_manager(self):
        """Initialize proxy manager based on service type"""
        try:
            from core.proxy_manager import KiotProxyManager, WWProxyManager, TMProxyManager
            
            proxy_type = self.proxy_service_config.get("type")
            api_key = self.proxy_service_config.get("api_key", "")
            
            if proxy_type == "KiotProxy" and api_key:
                region = self.proxy_service_config.get("region", "random")
                self.proxy_manager = KiotProxyManager(api_key, region)
            
            elif proxy_type == "WWProxy" and api_key:
                province_id = self.proxy_service_config.get("province_id", -1)
                self.proxy_manager = WWProxyManager(api_key, province_id)
            
            elif proxy_type == "TMProxy" and api_key:
                location_id = self.proxy_service_config.get("location_id", 0)
                isp_id = self.proxy_service_config.get("isp_id", 0)
                self.proxy_manager = TMProxyManager(api_key, location_id, isp_id)
            
            # Setup auto rotate timer if enabled
            if self.proxy_manager and self.proxy_service_config.get("auto_rotate", False):
                interval_minutes = self.proxy_service_config.get("rotate_interval", 30)
                self.rotate_timer = QTimer()
                self.rotate_timer.timeout.connect(self._rotate_proxy)
                self.rotate_timer.start(interval_minutes * 60 * 1000)  # Convert to milliseconds
                self.log(f"Auto rotate IP enabled: every {interval_minutes} minutes")
        except Exception as e:
            self.log(f"Error initializing proxy manager: {e}")
    
    def _rotate_proxy(self):
        """Rotate to new proxy"""
        if not self.proxy_manager or not self.is_running:
            return
        
        try:
            self.log("🔄 Rotating to new IP...")
            proxy_data = self.proxy_manager.get_new_proxy()
            
            if proxy_data:
                from core.proxy_manager import KiotProxyManager, TMProxyManager
                if isinstance(self.proxy_manager, KiotProxyManager):
                    new_proxy = self.proxy_manager.format_proxy_string(proxy_data, "http")
                elif isinstance(self.proxy_manager, TMProxyManager):
                    new_proxy = self.proxy_manager.format_proxy_string(proxy_data, "https")
                else:
                    new_proxy = self.proxy_manager.format_proxy_string(proxy_data)
                
                if new_proxy:
                    self.proxy = new_proxy
                    self.log(f"✅ New IP: {new_proxy}")
                    # Note: Browser sẽ cần restart để áp dụng proxy mới
                    # Có thể thêm logic restart browser ở đây nếu cần
            else:
                self.log("❌ Failed to get new proxy")
        except Exception as e:
            self.log(f"Error rotating proxy: {e}")
        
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
            
            # Callback to handle proxy failure
            def on_proxy_failed(profile_id, old_proxy):
                """Callback when proxy fails - try to get new proxy from service"""
                if self.proxy_manager:
                    try:
                        self.log(f"🔄 Proxy failed, trying to get new proxy from service...")
                        proxy_data = self.proxy_manager.get_new_proxy()
                        if proxy_data:
                            from core.proxy_manager import KiotProxyManager
                            if isinstance(self.proxy_manager, KiotProxyManager):
                                new_proxy = self.proxy_manager.format_proxy_string(proxy_data, "http")
                            else:
                                new_proxy = self.proxy_manager.format_proxy_string(proxy_data)
                            if new_proxy:
                                self.proxy = new_proxy
                                self.log(f"✅ Got new proxy: {new_proxy[:50]}...")
                                return new_proxy
                    except Exception as e:
                        self.log(f"Error getting new proxy: {e}")
                return None
            
            success, msg = self.browser_manager.start_browser(
                self.profile_id, 
                proxy=self.proxy, 
                cookie=self.cookie, 
                window_args=self.window_args,
                profile_name=self.profile_name,
                proxy_service_config=self.proxy_service_config,
                on_proxy_failed=on_proxy_failed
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
                # Check if page is still valid
                if not self.is_page_valid(page):
                    self.log("Page has been closed. Stopping worker.")
                    break
                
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
                    if not self.is_page_valid(page):
                        break
                    page.goto("https://www.google.com")
                    self.interruptible_sleep(random.uniform(2, 4))
                except Exception as e:
                    self.log(f"Error opening Google: {e}")
                    break
                
                # 2. Search
                try:
                    if not self.is_page_valid(page):
                        break
                    
                    search_box = None
                    # Try different selectors for Search Box
                    # Find search box using Playwright
                    search_box = page.locator('textarea[name="q"]').first
                    if not search_box.is_visible():
                        search_box = page.locator('input[name="q"]').first
                    
                    if search_box.is_visible():
                        # Type keyword like a human - character by character
                        self._type_like_human(search_box, keyword)
                        self.interruptible_sleep(random.uniform(0.5, 1.5))
                        search_box.press('Enter')
                        self.interruptible_sleep(random.uniform(3, 5))
                    else:
                        self.log("Could not find search box")
                        continue
                        
                except Exception as e:
                    if "closed" in str(e).lower() or "target" in str(e).lower():
                        self.log("Browser/page closed during search. Stopping.")
                        break
                    self.log(f"Search error: {e}")
                    continue

                # Check if page is still valid before CAPTCHA check
                if not self.is_page_valid(page):
                    break
                
                # Check for CAPTCHA after search
                try:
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
                except Exception as e:
                    if "closed" in str(e).lower() or "target" in str(e).lower():
                        self.log("Browser/page closed during CAPTCHA check. Stopping.")
                        break
                    self.log(f"CAPTCHA check error: {e}")
                    continue

                # Check if page is still valid before ad scanning
                if not self.is_page_valid(page):
                    break
                
                # 3. Analyze Ads - Check ALL domains, not just one
                self.status_signal.emit("Scanning Ads...")
                clicks_made = 0
                max_clicks_per_search = random.randint(1, min(3, len(domains)))  # Click 1-3 different domains
                # 3. Scan for Ads with target domains
                try:
                    self.log("Scanning for ads...")
                    self.update_action("Scanning Ads")
                    self.interruptible_sleep(random.uniform(2, 4))
                    
                    # Check page validity again
                    if not self.is_page_valid(page):
                        break
                    
                    # Find ad elements using Playwright
                    ad_elements = page.locator('[data-text-ad], [data-ved], div[data-async-context*="ads"]').all()
                    
                    clicks_made = 0
                    max_clicks_per_search = len(domains)  # One click per domain
                    clicked_domains = []  # Track which domains we've clicked
                    
                    for ad in ad_elements:
                        if not self.is_running or clicks_made >= max_clicks_per_search: 
                            break
                        
                        # Check page validity in loop
                        if not self.is_page_valid(page):
                            break
                        
                        try:
                            # Extract links from ad element
                            links = ad.locator("a").all()
                            valid_link = None
                            matched_domain = None
                            
                            for link in links:
                                # Check page validity before accessing link
                                if not self.is_page_valid(page):
                                    break
                                
                                try:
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
                                except Exception as e:
                                    if "closed" in str(e).lower() or "target" in str(e).lower():
                                        raise
                                    continue
                            
                            if valid_link and matched_domain:
                                # Check page validity before clicking
                                if not self.is_page_valid(page):
                                    break
                                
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
                            error_msg = str(e).lower()
                            if "closed" in error_msg or "target" in error_msg:
                                self.log("Browser/page closed during ad check. Stopping.")
                                break
                            # Don't print every error, just continue
                            continue
                            
                except Exception as e:
                    error_msg = str(e).lower()
                    if "closed" in error_msg or "target" in error_msg:
                        self.log("Browser/page closed during ad scan. Stopping.")
                        break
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

    def _type_like_human(self, search_box, text):
        """
        Type text character by character like a human, with natural delays and possible typos.
        
        Args:
            search_box: Playwright locator for the search input
            text: Text to type
        """
        try:
            # Click on search box first to focus
            search_box.click()
            self.interruptible_sleep(random.uniform(0.2, 0.5))
            
            # Clear existing content
            search_box.fill("")
            self.interruptible_sleep(random.uniform(0.1, 0.3))
            
            # Type character by character
            typed_text = ""
            i = 0
            
            while i < len(text) and self.is_running:
                char = text[i]
                
                # 10-15% chance of making a typo (wrong character) - but not on first or last character
                if random.random() < 0.12 and len(typed_text) > 0 and i < len(text) - 1 and char != ' ':
                    # Make a typo: type a wrong character (adjacent key on keyboard)
                    # Common typos: adjacent keys
                    adjacent_keys = {
                        'a': 's', 's': 'a', 'd': 's', 'f': 'd', 'g': 'f',
                        'q': 'w', 'w': 'q', 'e': 'w', 'r': 'e', 't': 'r',
                        'z': 'x', 'x': 'z', 'c': 'x', 'v': 'c', 'b': 'v',
                        '1': '2', '2': '1', '3': '2', '4': '3', '5': '4'
                    }
                    
                    wrong_char = adjacent_keys.get(char.lower(), char)
                    if char.isupper():
                        wrong_char = wrong_char.upper()
                    
                    # Type wrong character with delay
                    search_box.type(wrong_char, delay=random.randint(50, 120))
                    typed_text += wrong_char
                    self.interruptible_sleep(random.uniform(0.1, 0.25))
                    
                    # Realize mistake and backspace
                    search_box.press('Backspace')
                    typed_text = typed_text[:-1]
                    self.interruptible_sleep(random.uniform(0.15, 0.35))
                    
                    # Continue with correct character
                    search_box.type(char, delay=random.randint(50, 120))
                    typed_text += char
                else:
                    # Type correct character with variable delay (50-150ms per character)
                    search_box.type(char, delay=random.randint(50, 150))
                    typed_text += char
                
                # Variable delay between keystrokes
                if char == ' ':
                    # Longer pause between words (200-500ms)
                    self.interruptible_sleep(random.uniform(0.2, 0.5))
                elif char in ',.!?':
                    # Pause after punctuation (150-300ms)
                    self.interruptible_sleep(random.uniform(0.15, 0.3))
                else:
                    # Small random pause between characters (0-50ms) - type() already has delay
                    self.interruptible_sleep(random.uniform(0.01, 0.05))
                
                i += 1
                
        except Exception as e:
            # Fallback to simple fill if typing fails
            try:
                search_box.fill(text)
                self.log(f"Fell back to fill() method due to: {e}")
            except:
                self.log(f"Error typing keyword: {e}")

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
            # Check if page is still valid
            if not self.is_page_valid(page):
                self.log("Page closed during browsing. Stopping scroll.")
                break
            
            # Calculate remaining time
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            scroll_count += 1
            
            # Smooth Scroll using Playwright page.evaluate
            # Tăng tỷ lệ scroll down để tự nhiên hơn
            try:
                direction = random.choice(["up", "down", "down", "down", "down"])
                if direction == "down":
                    scroll_amount = random.randint(400, 800)
                    # Giảm số steps để scroll nhanh hơn nhưng vẫn mượt
                    steps = random.randint(10, 20)
                    for i in range(steps):
                        if not self.is_running or not self.is_page_valid(page):
                            break
                        page.evaluate(f"window.scrollBy(0, {scroll_amount // steps})")
                        time.sleep(random.uniform(0.01, 0.03))  # Giảm sleep time
                else:
                    scroll_amount = random.randint(200, 500)
                    steps = random.randint(10, 20)
                    for i in range(steps):
                        if not self.is_running or not self.is_page_valid(page):
                            break
                        page.evaluate(f"window.scrollBy(0, -{scroll_amount // steps})")
                        time.sleep(random.uniform(0.01, 0.03))  # Giảm sleep time
            except Exception as e:
                error_msg = str(e).lower()
                if "closed" in error_msg or "target" in error_msg:
                    self.log("Browser/page closed during scroll. Stopping.")
                    break
                # Continue if other error
                pass
            
            # Check time again before sleep
            elapsed = time.time() - start_time
            remaining = self.scroll_duration - elapsed
            
            if remaining <= 0:
                break
            
            # Giảm sleep time giữa các scroll để scroll nhiều hơn (từ 1-3s xuống 0.2-0.8s)
            sleep_time = min(random.uniform(0.2, 0.8), remaining)
            self.interruptible_sleep(sleep_time)
            
            # Random Click on safe internal links only
            if random.random() < 0.5:
                try:
                    # Check page validity before clicking
                    if not self.is_page_valid(page):
                        break
                    
                    # Get current URL to check domain
                    try:
                        current_url = page.url
                        current_domain = urlparse(current_url).netloc
                    except:
                        current_domain = None
                    
                    # Find all visible links (thẻ a) on the page
                    links = page.locator("a").all()
                    
                    clickable = []
                    for link in links:
                        # Check page validity in loop
                        if not self.is_page_valid(page):
                            break
                        
                        try:
                            # Check if link is visible
                            if not link.is_visible():
                                continue
                            
                            href = link.get_attribute("href")
                            if not href or not href.strip():
                                continue
                            
                            href = href.strip()
                            href_lower = href.lower()
                            
                            # Skip unwanted link types
                            skip_patterns = [
                                "#",  # Anchor links
                                "javascript:",  # JavaScript links
                                "mailto:",  # Email links
                                "tel:",  # Phone links
                                "data:",  # Data URIs
                                "file://",  # File links
                                "chrome://",  # Chrome internal
                                "chrome-extension://",  # Extensions
                                "about:",  # About pages
                            ]
                            
                            if any(href_lower.startswith(pattern) for pattern in skip_patterns):
                                continue
                            
                            # Check for unwanted classes/ids (popup, modal, menu, etc.)
                            try:
                                class_attr = link.get_attribute("class") or ""
                                id_attr = link.get_attribute("id") or ""
                                combined = (class_attr + " " + id_attr).lower()
                                
                                unwanted_keywords = [
                                    "popup", "modal", "menu", "dropdown", "toggle",
                                    "close", "cancel", "dismiss", "backdrop",
                                    "overlay", "sidebar", "nav-toggle", "hamburger",
                                    "developer", "devtools", "console", "inspect",
                                    "debug", "f12", "right-click", "context-menu"
                                ]
                                
                                if any(keyword in combined for keyword in unwanted_keywords):
                                    continue
                            except:
                                pass
                            
                            # Only accept internal links (same domain) or relative paths
                            is_internal = False
                            if current_domain:
                                try:
                                    parsed_href = urlparse(href)
                                    href_domain = parsed_href.netloc
                                    # Internal link: same domain or relative path (no domain)
                                    if not href_domain or href_domain == current_domain:
                                        is_internal = True
                                except:
                                    # If parsing fails, check if it's a relative path
                                    if not href.startswith("http"):
                                        is_internal = True
                            else:
                                # If we can't get domain, only accept relative paths
                                if not href.startswith("http"):
                                    is_internal = True
                            
                            if is_internal:
                                # Additional check: make sure it's not too long (likely dynamic/weird URLs)
                                if len(href) < 200:
                                    clickable.append(link)
                        except:
                            pass
                    
                    if clickable and self.is_page_valid(page):
                        target = random.choice(clickable)
                        
                        # Scroll to link
                        try:
                            target.scroll_into_view_if_needed()
                            self.interruptible_sleep(random.uniform(0.5, 1.5))
                        except:
                            pass
                        
                        if not self.is_page_valid(page):
                            break
                        
                        href = target.get_attribute("href")
                        self.log(f"Clicking safe internal link: {href[:60] if href else 'unknown'}...")
                        
                        try:
                            # Use timeout to avoid hanging
                            target.click(timeout=5000)
                        except:
                            # Fallback to JS click using locator's evaluate method
                            try:
                                target.evaluate("el => { if (el && el.href) el.click(); }")
                            except:
                                pass
                        
                        # Wait after click for page to load
                        elapsed = time.time() - start_time
                        remaining = self.scroll_duration - elapsed
                        if remaining > 0:
                            sleep_time = min(random.uniform(2, 6), remaining)
                            self.interruptible_sleep(sleep_time)
                except Exception as e:
                    error_msg = str(e).lower()
                    if "closed" in error_msg or "target" in error_msg:
                        self.log("Browser/page closed during click. Stopping scroll.")
                        break
                    # Don't log every click error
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
    
    def extract_recaptcha_site_key(self, page):
        """
        Extract reCAPTCHA site key from the page
        
        Args:
            page: Playwright page object
            
        Returns:
            str: Site key if found, None otherwise
        """
        try:
            # Method 1: From iframe src
            iframe = page.locator('iframe[src*="google.com/recaptcha"]').first
            if iframe.count() > 0:
                src = iframe.get_attribute("src")
                if src and "k=" in src:
                    site_key = src.split("k=")[1].split("&")[0]
                    if len(site_key) > 20:  # Site keys are usually long
                        return site_key
            
            # Method 2: From data-sitekey attribute
            recaptcha_div = page.locator('[data-sitekey]').first
            if recaptcha_div.count() > 0:
                site_key = recaptcha_div.get_attribute("data-sitekey")
                if site_key and len(site_key) > 20:
                    return site_key
            
            # Method 3: From page source
            try:
                page_content = page.content()
                if 'data-sitekey="' in page_content:
                    start = page_content.find('data-sitekey="') + len('data-sitekey="')
                    end = page_content.find('"', start)
                    site_key = page_content[start:end]
                    if len(site_key) > 20:
                        return site_key
            except:
                pass
            
            # Method 4: From iframe src in page source
            try:
                page_content = page.content()
                if 'recaptcha' in page_content.lower() and 'k=' in page_content:
                    # Find all occurrences of k= in recaptcha URLs
                    import re
                    pattern = r'google\.com/recaptcha[^"]*k=([^"&]+)'
                    matches = re.findall(pattern, page_content)
                    if matches:
                        site_key = matches[0]
                        if len(site_key) > 20:
                            return site_key
            except:
                pass
            
            return None
        except Exception as e:
            self.log(f"Error extracting site key: {e}")
            return None
    
    def solve_recaptcha_with_capsolver(self, page, website_key=None):
        """
        Solve reCAPTCHA v2 using CapSolver API
        
        Args:
            page: Playwright page object
            website_key: reCAPTCHA site key (if None, will try to extract from page)
            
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
            
            # Extract site key if not provided
            if not website_key:
                self.log("🔑 Extracting reCAPTCHA site key from page...")
                website_key = self.extract_recaptcha_site_key(page)
                
                if not website_key:
                    self.log("⚠️ Could not extract site key, using default Google Search key")
                    website_key = "6LfwuyUTAAAAAOAmoS0fdqijC2PbbdH4kjq62Y1b"  # Default Google Search key
                else:
                    self.log(f"✅ Found site key: {website_key[:20]}...")
            
            # Initialize CapSolver client
            capsolver = CapSolverClient(self.capsolver_api_key)
            
            # Solve CAPTCHA
            self.log(f"⏳ Solving CAPTCHA (this may take 10-30 seconds)...")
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
        if self.rotate_timer:
            self.rotate_timer.stop()

