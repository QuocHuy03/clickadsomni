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
    proxy_updated = pyqtSignal(str, str)  # Signal: (profile_id, new_proxy)
    restart_needed = pyqtSignal(str)  # Signal: (profile_id) - Emit when restart is needed

    def __init__(self, profile_id, data_list, device_type="PC", scroll_duration=10, proxy=None, cookie=None, window_args=None, profile_name=None, capsolver_api_key="", proxy_service_config=None, max_captcha_before_restart=999, max_clicks_before_restart=999999, min_restart_interval=0, max_retry_on_error=3, auto_rotate_on_proxy_error=False, restart_mode="After list complete / Sau khi hết list", restart_interval_minutes=60, enable_form_fill=False, enable_zalo_click=False):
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
        
        # New Settings
        self.enable_form_fill = enable_form_fill
        self.enable_zalo_click = enable_zalo_click
        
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
        
        # Auto restart settings
        self.restart_mode = restart_mode  # "After list complete" or "By time"
        self.restart_interval_minutes = restart_interval_minutes
        self.start_time = time.time()  # Track when worker started
        
        # Track CAPTCHA frequency and clicks (disabled by default, kept for compatibility)
        self.captcha_count = 0
        self.max_captcha_before_restart = max_captcha_before_restart
        self.clicks_since_restart = 0
        self.max_clicks_before_restart = max_clicks_before_restart
        self.last_restart_time = time.time()
        self.min_restart_interval = min_restart_interval
        
        # Error handling settings
        self.max_retry_on_error = max_retry_on_error
        self.auto_rotate_on_proxy_error = auto_rotate_on_proxy_error
        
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
            
            # Auto rotate timer removed - IP is now automatically fetched each time browser opens
        except Exception as e:
            self.log(f"Error initializing proxy manager: {e}")
    
    def _restart_browser_with_new_ip(self):
        """Restart browser with new IP/proxy
        
        Returns:
            Page object if successful, None otherwise
        """
        if not self.is_running:
            return None
        
        try:
            self.log("🔄 Đang khởi động lại trình duyệt với IP mới...")
            self.status_signal.emit("Restarting...")
            
            # Close current browser
            try:
                self.browser_manager.close_browser(self.profile_id)
                time.sleep(2)
            except:
                pass
            
            # Lấy IP mới (có logic đợi nếu cần)
            new_proxy = self._get_valid_proxy()
            if new_proxy:
                self.proxy = new_proxy
            
            # Mở lại trình duyệt
            success, msg = self.browser_manager.start_browser(
                self.profile_id, 
                proxy=self.proxy, 
                cookie=self.cookie, 
                window_args=self.window_args,
                profile_name=self.profile_name,
                proxy_service_config=self.proxy_service_config
            )
            
            if success:
                page = self.browser_manager.pages.get(self.profile_id)
                if page:
                    self.captcha_count = 0
                    self.clicks_since_restart = 0
                    self.last_restart_time = time.time()
                    self.log("✅ Khởi động lại trình duyệt thành công.")
                    self.status_signal.emit("Browser Open")
                    return page
            
            self.log(f"❌ Không thể khởi động lại trình duyệt: {msg}")
            return None
            
        except Exception as e:
            self.log(f"❌ Lỗi khởi động lại: {e}")
            return None
        
    def interruptible_sleep(self, seconds):
        start = time.time()
        while self.is_running and (time.time() - start) < seconds:
            time.sleep(0.5)

    def _get_valid_proxy(self):
        """Hàm lấy IP mới từ TMProxy, luôn ưu tiên đổi IP mới và xử lý mã 5 (chờ)"""
        if not self.proxy_manager:
            return self.proxy

        from core.proxy_manager import TMProxyManager
        if not isinstance(self.proxy_manager, TMProxyManager):
            return self.proxy

        # BỎ BƯỚC KIỂM TRA IP HIỆN TẠI ĐỂ LUÔN LẤY IP MỚI
        
        self.log("Đang yêu cầu đổi IP mới từ TMProxy...")
        while self.is_running:
            res = self.proxy_manager.get_new_proxy()
            code = res.get("code")
            message = res.get("message", "")
            data = res.get("data", {})

            if code == 0: # Thành công
                proxy_str = self.proxy_manager.format_proxy_string(data)
                if proxy_str:
                    self.log(f"Đổi IP thành công: {proxy_str[:30]}...")
                    # Gửi tín hiệu cập nhật lại giao diện và lưu data
                    self.proxy_updated.emit(self.profile_id, proxy_str)
                    return proxy_str
            
            elif code == 5: # Cần đợi
                import re
                wait_match = re.search(r'(\d+)', message)
                wait_sec = int(wait_match.group(1)) if wait_match else data.get("next_request", 60)
                
                self.log(f"TMProxy: {message}. Đang đếm ngược...")
                for i in range(wait_sec, 0, -1):
                    if not self.is_running: return None
                    
                    # Cập nhật cột Status (giây nhảy liên tục)
                    self.status_signal.emit(f"Đợi Proxy ({i}s)")
                    
                    # Ghi vào Log UI (mỗi 10 giây hoặc khi còn dưới 5 giây)
                    if i % 10 == 0 or i <= 5:
                        self.log(f"Vui lòng đợi đổi IP: còn {i} giây...")
                        
                    time.sleep(1)
                self.log("Hết thời gian chờ, đang thử lấy lại IP...")
                continue
            
            else:
                # Lỗi nghiêm trọng - dừng worker ngay
                error_msg = f"Lỗi từ TMProxy (Code {code}): {message}"
                self.log(f"❌ {error_msg}")
                
                # Nếu là lỗi gói hết hạn hoặc lỗi nghiêm trọng, dừng worker
                if code == 6 or "hết hạn" in message.lower() or "expired" in message.lower():
                    self.log("❌ Gói proxy đã hết hạn. Dừng worker.")
                    self.status_signal.emit("Error: Proxy expired")
                    self.stop()
                    return None
                
                # Các lỗi khác - trả về proxy cũ nhưng log cảnh báo
                self.log(f"⚠️ Cảnh báo: {error_msg}. Tiếp tục với proxy hiện tại.")
                return self.proxy 
        
        return None

    def run(self):
        try:
            self.log(f"Starting Click Ads Worker ({self.device_type})")
            self.status_signal.emit("Starting...")
            
            # Setup Mobile Emulation
            if self.device_type == "Mobile":
                if not self.window_args: self.window_args = {}
                self.window_args['is_mobile'] = True
            
            # --- LOGIC LẤY PROXY VÀ ĐỢI ---
            if self.proxy_manager:
                self.status_signal.emit("Lấy Proxy...")
                new_proxy = self._get_valid_proxy()
                if new_proxy:
                    self.proxy = new_proxy
                elif new_proxy is None:
                    # None có nghĩa là đã dừng worker (lỗi nghiêm trọng)
                    self.log("❌ Không thể lấy proxy. Worker đã dừng.")
                    return
                else:
                    self.log("⚠️ Không lấy được proxy, sẽ chạy với IP hiện có hoặc không proxy.")

            # Sau khi đã có proxy (hoặc đã đợi xong), mới mở trình duyệt
            success, msg = self.browser_manager.start_browser(
                self.profile_id, 
                proxy=self.proxy, 
                cookie=self.cookie, 
                window_args=self.window_args,
                profile_name=self.profile_name,
                proxy_service_config=self.proxy_service_config,
                on_proxy_failed=None # Bỏ callback cũ để tránh loop phức tạp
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
                if self._handle_proxy_error(e, "khi check IP"):
                    return  # Đã dừng worker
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

            # Track processed keywords for "After list complete" mode
            processed_keywords = set()
            
            while self.is_running:
                # Check if page is still valid
                if not self.is_page_valid(page):
                    self.log("Page has been closed. Stopping worker.")
                    break
                
                # Check auto restart by time
                if "time" in self.restart_mode.lower() or "thời gian" in self.restart_mode.lower():
                    elapsed_minutes = (time.time() - self.start_time) / 60
                    if elapsed_minutes >= self.restart_interval_minutes:
                        self.log(f"⏰ Restart interval reached ({elapsed_minutes:.1f} minutes). Closing browser and restarting...")
                        # Close browser and stop worker - mainwindow will restart it
                        try:
                            self.browser_manager.close_browser(self.profile_id)
                        except:
                            pass
                        self.log("🔄 Worker stopped. Will be restarted automatically...")
                        self.restart_needed.emit(self.profile_id)
                        self.stop()  # Stop worker cleanly
                        break
                
                # Check if all keywords processed (for "After list complete" mode)
                if "complete" in self.restart_mode.lower() or "hết" in self.restart_mode.lower():
                    if len(processed_keywords) >= len(keywords):
                        self.log("✅ All keywords processed. Closing browser and restarting...")
                        # Close browser and stop worker - mainwindow will restart it
                        try:
                            self.browser_manager.close_browser(self.profile_id)
                        except:
                            pass
                        self.log("🔄 Worker stopped. Will be restarted automatically...")
                        self.restart_needed.emit(self.profile_id)
                        self.stop()  # Stop worker cleanly
                        break
                
                # Pick a random keyword (can match multiple domains)
                # For "After list complete" mode, prefer unprocessed keywords
                if "complete" in self.restart_mode.lower() or "hết" in self.restart_mode.lower():
                    unprocessed = [k for k in keywords if k not in processed_keywords]
                    if unprocessed:
                        keyword = random.choice(unprocessed)
                    else:
                        keyword = random.choice(keywords)
                else:
                    keyword = random.choice(keywords)
                
                self.log(f"Processing keyword: {keyword} (will match domains: {', '.join(domains)})")
                self.update_action(f"Search: {keyword}")
                
                # Clear browsing data (using CDP via Playwright)
                try:
                    if not self.is_page_valid(page):
                        break
                    self.log("Clearing browsing data before search...")
                    context = self.browser_manager.contexts.get(self.profile_id)
                    if context:
                        # Clear cookies
                        context.clear_cookies()
                    self.log("Browsing data cleared.")
                except Exception as e:
                    error_msg = str(e).lower()
                    # Don't log error if browser is already closed
                    if "closed" not in error_msg and "target" not in error_msg:
                        self.log(f"Could not clear data: {e}")
                    # If browser closed, break out of loop
                    if not self.is_page_valid(page):
                        break
                
                # 1. Open Google (retry 1 lần nếu lỗi proxy, sau đó dừng)
                google_opened = False
                retry_count = 0
                max_retry = 1  # Chỉ retry 1 lần cho lỗi proxy
                
                while retry_count <= max_retry and not google_opened and self.is_running:
                    try:
                        if not self.is_page_valid(page):
                            break
                        page.goto("https://www.google.com", timeout=30000)
                        self.interruptible_sleep(random.uniform(2, 4))
                        google_opened = True
                    except Exception as e:
                        error_msg = str(e).lower()
                        retry_count += 1
                        
                        # Check if it's a proxy-related error
                        is_proxy_error = ("err_invalid_auth_credentials" in error_msg or 
                                        "authentication" in error_msg or 
                                        "proxy" in error_msg or 
                                        "net::err" in error_msg)
                        
                        if is_proxy_error:
                            if retry_count <= max_retry:
                                self.log(f"⚠️ Lỗi proxy (lần thử {retry_count}/{max_retry + 1}): {e}")
                                self.log("⏳ Retry 1 lần...")
                                self.interruptible_sleep(2)
                                continue
                            else:
                                # Đã retry 1 lần rồi, dừng ngay và tắt Chrome
                                self._handle_proxy_error(e, f"sau {max_retry + 1} lần thử")
                                return
                        else:
                            # Check if browser is closed
                            if "closed" in error_msg or "target" in error_msg:
                                if not self.is_page_valid(page):
                                    self.log("Browser was closed. Stopping worker.")
                                    return
                            # Other errors - log and break (không retry)
                            self.log(f"Error opening Google: {e}")
                            break
                
                if not google_opened:
                    self.log("❌ Failed to open Google. Moving to next search.")
                    continue
                
                # 2. Search
                try:
                    if not self.is_page_valid(page):
                        break
                    
                    search_box = None
                    # Different selectors based on device type
                    if self.device_type == "PC":
                        # PC mode: Use xpath as specified
                        try:
                            search_box = page.locator('xpath=//textarea[@name="q"]').first
                            if not search_box.is_visible():
                                # Fallback to input if textarea not found
                                search_box = page.locator('xpath=//input[@name="q"]').first
                        except:
                            # Fallback to CSS selector if xpath fails
                            search_box = page.locator('textarea[name="q"]').first
                            if not search_box.is_visible():
                                search_box = page.locator('input[name="q"]').first
                    else:
                        # Mobile mode: Use CSS selectors with :visible to ensure we get the interacting element
                        # Mobile Google often has a hidden input and a visible one (overlay)
                        search_box = page.locator('textarea[name="q"]:visible').first
                        if not search_box.is_visible():
                            search_box = page.locator('input[name="q"]:visible').first
                        
                        # Fallback if specific visible check fails (e.g. animation timing)
                        if not search_box.is_visible():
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
                    if self._handle_proxy_error(e, "khi search"):
                        return  # Đã dừng worker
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
                        self.captcha_count += 1
                        self.log(f"⚠️ Google CAPTCHA detected after search! (Count: {self.captcha_count}/{self.max_captcha_before_restart})")
                        
                        # If too many CAPTCHAs, restart with new IP
                        if self.captcha_count >= self.max_captcha_before_restart:
                            self.log(f"🔄 Too many CAPTCHAs ({self.captcha_count}). Restarting with new IP...")
                            if self.proxy_manager:
                                new_page = self._restart_browser_with_new_ip()
                                if new_page:
                                    page = new_page
                                    continue
                                else:
                                    self.log("❌ Failed to restart browser. Stopping.")
                                    break
                            else:
                                self.log("⚠️ No proxy manager configured. Cannot rotate IP.")
                        
                        solved = self.solve_recaptcha_with_capsolver(page)
                        if solved:
                            self.log("✅ CAPTCHA bypassed successfully!")
                            # Reset CAPTCHA count on success
                            self.captcha_count = 0
                            # Wait longer for results to load after bypass
                            self.interruptible_sleep(random.uniform(8, 12))
                        else:
                            self.log("❌ Failed to bypass CAPTCHA. Skipping this search...")
                            continue
                    else:
                        # Reset CAPTCHA count if no CAPTCHA detected
                        if self.captcha_count > 0:
                            self.captcha_count = 0
                except Exception as e:
                    if self._handle_proxy_error(e, "khi check CAPTCHA"):
                        return  # Đã dừng worker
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
                # 3. Scan for Ads with target domains
                try:
                    self.log("Scanning for ads...")
                    self.update_action("Scanning Ads")
                    self.interruptible_sleep(random.uniform(2, 4))
                    
                    # Check page validity again
                    if not self.is_page_valid(page):
                        break
                    
                    clicks_made = 0
                    max_clicks_per_search = len(domains)  # One click per domain
                    clicked_domains = []  # Track which domains we've clicked
                    
                    # Different ad finding logic based on device type - completely separate
                    if self.device_type == "PC":
                        # PC mode: Use xpath as specified - NO fallback to mobile
                        # Find ads using: //div[@role="region" and contains(@id, "ads")]//a[@data-pcu]
                        ad_links = page.locator('xpath=//div[@role="region" and contains(@id, "ads")]//a[@data-pcu]').all()
                        self.log(f"Found {len(ad_links)} ad links using PC xpath")
                        
                        for link in ad_links:
                            if not self.is_running or clicks_made >= max_clicks_per_search:
                                break
                            
                            # Check page validity in loop
                            if not self.is_page_valid(page):
                                break
                            
                            try:
                                href = link.get_attribute("href") or ""
                                data_pcu = link.get_attribute("data-pcu") or ""
                                displayed_url = link.inner_text() or ""
                                
                                # Check if ANY domain matches
                                valid_link = None
                                matched_domain = None
                                for domain in domains:
                                    if domain in clicked_domains:
                                        continue
                                    if domain in href or domain in data_pcu or domain in displayed_url:
                                        valid_link = link
                                        matched_domain = domain
                                        break
                                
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
                                    
                                    # Human-like click
                                    if self._human_like_click(page, valid_link, "ad_link"):
                                        clicks_made += 1
                                    else:
                                        # Fallback to simple click
                                        try:
                                            valid_link.click(timeout=5000)
                                            clicks_made += 1
                                        except:
                                            pass
                                    clicked_domains.append(matched_domain)
                                    self.clicks_since_restart += 1
                                    self.log(f"Clicked ad for {matched_domain} ({clicks_made}/{max_clicks_per_search}) [Total clicks: {self.clicks_since_restart}]")
                                    
                                    # Track ad click for history
                                    self.click_tracked.emit(self.profile_id, matched_domain)
                                    
                                    # Check if we should restart after many clicks
                                    if self.clicks_since_restart >= self.max_clicks_before_restart:
                                        time_since_restart = time.time() - self.last_restart_time
                                        if time_since_restart >= self.min_restart_interval:
                                            self.log(f"🔄 Reached {self.clicks_since_restart} clicks. Restarting with new IP for better performance...")
                                            if self.proxy_manager:
                                                new_page = self._restart_browser_with_new_ip()
                                                if new_page:
                                                    page = new_page
                                                    # Break out of ad loop and continue to next search
                                                    clicks_made = max_clicks_per_search  # Force exit loop
                                                    break
                                                else:
                                                    self.log("❌ Failed to restart browser. Stopping.")
                                                    clicks_made = max_clicks_per_search
                                                    break
                                    
                                    self.interruptible_sleep(random.uniform(2, 4))
                                    
                            except Exception as e:
                                if self._handle_proxy_error(e, "khi check ads"):
                                    return  # Đã dừng worker
                                error_msg = str(e).lower()
                                if "closed" in error_msg or "target" in error_msg:
                                    self.log("Browser/page closed during ad check. Stopping.")
                                    break
                                continue
                    
                    else:
                        # Mobile mode: Use original CSS selectors - keep as is
                        # Find ad elements using Playwright
                        ad_elements = page.locator('[data-text-ad], [data-ved], div[data-async-context*="ads"]').all()
                        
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
                                    
                                    # Human-like click
                                    if self._human_like_click(page, valid_link, "ad_link"):
                                        clicks_made += 1
                                    else:
                                        # Fallback to simple click
                                        try:
                                            valid_link.click(timeout=5000)
                                            clicks_made += 1
                                        except:
                                            pass
                                    clicked_domains.append(matched_domain)
                                    self.clicks_since_restart += 1
                                    self.log(f"Clicked ad for {matched_domain} ({clicks_made}/{max_clicks_per_search}) [Total clicks: {self.clicks_since_restart}]")
                                    
                                    # Track ad click for history
                                    self.click_tracked.emit(self.profile_id, matched_domain)
                                    
                                    # Check if we should restart after many clicks
                                    if self.clicks_since_restart >= self.max_clicks_before_restart:
                                        time_since_restart = time.time() - self.last_restart_time
                                        if time_since_restart >= self.min_restart_interval:
                                            self.log(f"🔄 Reached {self.clicks_since_restart} clicks. Restarting with new IP for better performance...")
                                            if self.proxy_manager:
                                                new_page = self._restart_browser_with_new_ip()
                                                if new_page:
                                                    page = new_page
                                                    # Break out of ad loop and continue to next search
                                                    clicks_made = max_clicks_per_search  # Force exit loop
                                                    break
                                                else:
                                                    self.log("❌ Failed to restart browser. Stopping.")
                                                    clicks_made = max_clicks_per_search
                                                    break
                                    
                                    self.interruptible_sleep(random.uniform(2, 4))
                                    
                            except Exception as e:
                                if self._handle_proxy_error(e, "khi check ads (mobile)"):
                                    return  # Đã dừng worker
                                error_msg = str(e).lower()
                                if "closed" in error_msg or "target" in error_msg:
                                    self.log("Browser/page closed during ad check. Stopping.")
                                    break
                                # Don't print every error, just continue
                                continue
                            
                except Exception as e:
                    if self._handle_proxy_error(e, "khi scan ads"):
                        return  # Đã dừng worker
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
                    
                    # Mark keyword as processed after successful click and browse
                    processed_keywords.add(keyword)
                    
                    # Check if we should restart after browsing
                    if self.clicks_since_restart >= self.max_clicks_before_restart:
                        time_since_restart = time.time() - self.last_restart_time
                        if time_since_restart >= self.min_restart_interval:
                            self.log(f"🔄 Reached {self.clicks_since_restart} clicks. Restarting with new IP...")
                            if self.proxy_manager:
                                new_page = self._restart_browser_with_new_ip()
                                if new_page:
                                    page = new_page
                                else:
                                    self.log("❌ Failed to restart browser. Stopping.")
                                    break
                else:
                    self.log("No matching ads found for this keyword, moving to next search.")
                    # Mark keyword as processed even if no ads found
                    processed_keywords.add(keyword)
                    self.interruptible_sleep(random.uniform(3, 5))

        except Exception as e:
            # Kiểm tra nếu là lỗi proxy
            if not self._handle_proxy_error(e, "trong worker"):
                # Không phải lỗi proxy, log bình thường
                self.log(f"Worker Error: {e}")
                self.status_signal.emit("Error")
        finally:
            # Luôn đảm bảo tắt Chrome khi dừng
            try:
                self.browser_manager.close_browser(self.profile_id)
            except:
                pass
            self.status_signal.emit("Stopped")
            self.action_signal.emit("Stopped")

    def _type_like_human(self, search_box, text):
        """
        Type text character by character like a human, with natural delays and possible typos.
        
        Args:
            search_box: Playwright locator for the search input
            text: Text to type
        """
        # Set longer timeout for typing operations (60 seconds to handle long text)
        typing_timeout = 60000
        
        try:
            # Click on search box first to focus
            search_box.click(timeout=typing_timeout)
            self.interruptible_sleep(random.uniform(0.2, 0.5))
            
            # Clear existing content
            search_box.fill("", timeout=typing_timeout)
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
                    search_box.type(wrong_char, delay=random.randint(50, 120), timeout=typing_timeout)
                    typed_text += wrong_char
                    self.interruptible_sleep(random.uniform(0.1, 0.25))
                    
                    # Realize mistake and backspace
                    search_box.press('Backspace', timeout=typing_timeout)
                    typed_text = typed_text[:-1]
                    self.interruptible_sleep(random.uniform(0.15, 0.35))
                    
                    # Continue with correct character
                    search_box.type(char, delay=random.randint(50, 120), timeout=typing_timeout)
                    typed_text += char
                else:
                    # Type correct character with variable delay (50-150ms per character)
                    search_box.type(char, delay=random.randint(50, 150), timeout=typing_timeout)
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
                
        except PlaywrightTimeoutError as e:
            # Fallback to simple fill if typing times out
            try:
                self.log(f"Typing timeout, using fill() method instead...")
                search_box.fill(text, timeout=typing_timeout)
                # Dispatch events to ensure UI reacts
                try:
                    search_box.dispatch_event("input")
                    search_box.dispatch_event("change")
                    # Try pressing end to move cursor, might help trigger logic
                    search_box.press("End") 
                except: pass
                self.log(f"Successfully filled keyword using fill() method")
            except Exception as fill_error:
                self.log(f"Error filling keyword: {fill_error}")
        except Exception as e:
            # Fallback to simple fill if typing fails for other reasons
            try:
                search_box.fill(text, timeout=typing_timeout)
                try:
                    search_box.dispatch_event("input")
                    search_box.dispatch_event("change")
                except: pass
                self.log(f"Fell back to fill() method due to: {e}")
            except Exception as fill_error:
                self.log(f"Error typing/filling keyword: {e}, fill error: {fill_error}")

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
            
            # --- FORM & ZALO CHECK ---
            try:
                # Check periodically (e.g. every loop is fine as checks are fast return)
                if getattr(self, 'enable_form_fill', False):
                    if self._fill_wpcf7_form(page):
                        self.log("✨ Form filled and submitted successfully!")
                        # Optionally break or continue? Continue browsing is fine.
                
                if getattr(self, 'enable_zalo_click', False):
                    if self._click_zalo_button(page):
                        self.log("✨ Zalo button clicked successfully!")
            except: 
                pass
            # -------------------------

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
                        # Check time during scroll
                        elapsed = time.time() - start_time
                        if elapsed >= self.scroll_duration:
                            break
                        page.evaluate(f"window.scrollBy(0, {scroll_amount // steps})")
                        time.sleep(random.uniform(0.01, 0.03))
                else:
                    scroll_amount = random.randint(200, 500)
                    steps = random.randint(10, 20)
                    for i in range(steps):
                        if not self.is_running or not self.is_page_valid(page):
                            break
                        # Check time during scroll
                        elapsed = time.time() - start_time
                        if elapsed >= self.scroll_duration:
                            break
                        page.evaluate(f"window.scrollBy(0, -{scroll_amount // steps})")
                        time.sleep(random.uniform(0.01, 0.03))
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
            
            # Sleep giữa các scroll - đảm bảo không vượt quá thời gian còn lại
            # Giảm sleep time để scroll nhiều hơn nhưng vẫn đảm bảo scroll đủ thời gian
            sleep_time = min(random.uniform(0.3, 1.0), remaining)
            if sleep_time > 0:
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
                        
                        # Get current URL before clicking
                        current_url_before = page.url
                        navigation_happened = False
                        
                        try:
                            # Method 1: Try Playwright's click() with navigation wait (most reliable)
                            try:
                                with page.expect_navigation(timeout=8000, wait_until="domcontentloaded"):
                                    target.click(timeout=5000)
                                navigation_happened = True
                                self.log(f"✅ Navigation successful to: {page.url[:80]}...")
                            except PlaywrightTimeoutError:
                                # Navigation timeout - try other methods
                                pass
                            
                            # Method 2: If navigation didn't happen, try clicking with force
                            if not navigation_happened:
                                try:
                                    # Force click (bypass actionability checks)
                                    with page.expect_navigation(timeout=8000, wait_until="domcontentloaded"):
                                        target.click(timeout=5000, force=True)
                                    navigation_happened = True
                                    self.log(f"✅ Navigation successful (force click) to: {page.url[:80]}...")
                                except:
                                    pass
                            
                            # Method 3: Try JavaScript click on the actual <a> element
                            if not navigation_happened:
                                try:
                                    # Get the actual href value first
                                    actual_href = target.evaluate("el => el.href")
                                    
                                    # Click using JavaScript - this bypasses some event handlers
                                    with page.expect_navigation(timeout=8000, wait_until="domcontentloaded"):
                                        target.evaluate("""
                                            (el) => {
                                                // Remove target="_blank" temporarily to open in same tab
                                                var oldTarget = el.target;
                                                if (el.target === '_blank') {
                                                    el.target = '_self';
                                                }
                                                
                                                // Create and dispatch click event
                                                var clickEvent = new MouseEvent('click', {
                                                    bubbles: true,
                                                    cancelable: true,
                                                    view: window,
                                                    button: 0
                                                });
                                                
                                                // Try multiple methods
                                                if (el.onclick) {
                                                    el.onclick(clickEvent);
                                                }
                                                
                                                el.dispatchEvent(clickEvent);
                                                
                                                // Also try native click
                                                el.click();
                                                
                                                // Restore target if needed
                                                if (oldTarget === '_blank') {
                                                    el.target = oldTarget;
                                                }
                                            }
                                        """)
                                    navigation_happened = True
                                    self.log(f"✅ Navigation successful (JS click) to: {page.url[:80]}...")
                                except:
                                    pass
                            
                            # Method 4: Last resort - navigate directly using href
                            if not navigation_happened and href:
                                try:
                                    # Get full URL
                                    actual_href = target.evaluate("el => el.href") if not href.startswith('http') else href
                                    
                                    # Resolve relative URLs
                                    if actual_href.startswith('/'):
                                        parsed = urlparse(current_url_before)
                                        full_url = f"{parsed.scheme}://{parsed.netloc}{actual_href}"
                                    elif not actual_href.startswith('http'):
                                        parsed = urlparse(current_url_before)
                                        # Get current path and resolve relative
                                        current_path = parsed.path.rstrip('/')
                                        if current_path:
                                            full_url = f"{parsed.scheme}://{parsed.netloc}{current_path}/{actual_href}"
                                        else:
                                            full_url = f"{parsed.scheme}://{parsed.netloc}/{actual_href}"
                                    else:
                                        full_url = actual_href
                                    
                                    # Navigate directly
                                    page.goto(full_url, wait_until="domcontentloaded", timeout=10000)
                                    navigation_happened = True
                                    self.log(f"✅ Navigated directly to: {page.url[:80]}...")
                                except Exception as nav_error:
                                    if self._handle_proxy_error(nav_error, "khi navigate"):
                                        return  # Đã dừng worker
                                    self.log(f"⚠️ Direct navigation failed: {nav_error}")
                                    
                        except Exception as e:
                            if self._handle_proxy_error(e, "khi click"):
                                return  # Đã dừng worker
                            error_msg = str(e).lower()
                            if "closed" in error_msg or "target" in error_msg:
                                raise
                            self.log(f"⚠️ Click error: {e}")
                        
                        # Wait briefly after click for page to load, then continue scrolling immediately
                        # Check remaining time before sleep
                        elapsed = time.time() - start_time
                        remaining = self.scroll_duration - elapsed
                        
                        if remaining <= 0:
                            break  # Time's up, stop scrolling
                        
                        if navigation_happened:
                            # Only wait for page to load (very short), then continue scrolling
                            # Don't sleep longer than remaining time
                            sleep_time = min(random.uniform(0.5, 1.5), remaining)
                            if sleep_time > 0:
                                self.interruptible_sleep(sleep_time)
                            # Continue scrolling immediately - don't waste time sleeping
                        else:
                            # If no navigation happened, log warning and wait shorter time
                            self.log(f"⚠️ Click executed but page didn't navigate. Link: {href[:60]}...")
                            sleep_time = min(random.uniform(0.3, 0.8), remaining)
                            if sleep_time > 0:
                                self.interruptible_sleep(sleep_time)
                        
                        # Check time again after click - if time's up, break
                        elapsed = time.time() - start_time
                        if elapsed >= self.scroll_duration:
                            break
                except Exception as e:
                    if self._handle_proxy_error(e, "khi scroll/click"):
                        return  # Đã dừng worker
                    error_msg = str(e).lower()
                    if "closed" in error_msg or "target" in error_msg:
                        self.log("Browser/page closed during click. Stopping scroll.")
                        break
                    # Don't log every click error
                    pass
        
        total_time = time.time() - start_time
        self.log(f"Browsing completed: {scroll_count} scrolls in {total_time:.1f}s")


    def _human_like_click(self, page, element, element_type="link"):
        """
        Perform a human-like mouse click on an element.
        Includes mouse movement, hover, and natural click timing.
        
        Args:
            page: Playwright page object
            element: Playwright locator for the element to click
            element_type: Type of element (for logging)
            
        Returns:
            bool: True if click was successful
        """
        try:
            # Check if element is visible
            if not element.is_visible():
                return False
            
            # Get bounding box of element
            box = element.bounding_box()
            if not box:
                # Fallback to simple click if bounding box not available
                element.click(timeout=5000)
                return True
            
            # Calculate center point of element
            center_x = box['x'] + box['width'] / 2
            center_y = box['y'] + box['height'] / 2
            
            # Add small random offset to center (humans don't click exactly center)
            # Offset range: -5 to +5 pixels
            offset_x = random.uniform(-5, 5)
            offset_y = random.uniform(-5, 5)
            target_x = center_x + offset_x
            target_y = center_y + offset_y
            
            # Get current mouse position (or use a random starting point)
            # Start from a random position near the element or from current viewport
            viewport = page.viewport_size
            if viewport:
                start_x = random.uniform(0, viewport['width'] * 0.3)  # Start from left side
                start_y = random.uniform(0, viewport['height'] * 0.3)  # Start from top
            else:
                start_x = target_x - random.uniform(50, 150)
                start_y = target_y - random.uniform(50, 150)
            
            # Move mouse in a curved path (more human-like than straight line)
            # Use Bezier curve approximation with intermediate points
            steps = random.randint(3, 6)  # Number of intermediate points
            
            for i in range(steps + 1):
                if not self.is_running:
                    return False
                
                # Calculate position along curve (ease-in-out)
                t = i / steps
                # Ease-in-out cubic function
                eased_t = t * t * (3 - 2 * t)
                
                # Add some randomness to the curve
                curve_offset_x = random.uniform(-10, 10) * (1 - abs(t - 0.5) * 2)
                curve_offset_y = random.uniform(-10, 10) * (1 - abs(t - 0.5) * 2)
                
                # Calculate intermediate position
                current_x = start_x + (target_x - start_x) * eased_t + curve_offset_x
                current_y = start_y + (target_y - start_y) * eased_t + curve_offset_y
                
                # Move mouse to intermediate position
                page.mouse.move(current_x, current_y)
                
                # Small delay between movements (10-30ms)
                time.sleep(random.uniform(0.01, 0.03))
            
            # Final adjustment to exact target (small random movement)
            final_offset_x = random.uniform(-2, 2)
            final_offset_y = random.uniform(-2, 2)
            page.mouse.move(target_x + final_offset_x, target_y + final_offset_y)
            
            # Hover for a moment (humans pause before clicking)
            hover_time = random.uniform(0.1, 0.3)
            time.sleep(hover_time)
            
            # Small random movement while hovering (micro-movements)
            if random.random() < 0.3:  # 30% chance
                micro_x = target_x + random.uniform(-2, 2)
                micro_y = target_y + random.uniform(-2, 2)
                page.mouse.move(micro_x, micro_y)
                time.sleep(random.uniform(0.05, 0.15))
            
            # Click with natural timing
            # Use mouse.click() instead of element.click() for more control
            page.mouse.click(target_x, target_y, delay=random.randint(50, 150))
            
            return True
            
        except Exception as e:
            # Fallback to simple click if human-like click fails
            try:
                element.click(timeout=5000)
                return True
            except:
                # Last resort: try JS click
                try:
                    element.evaluate("el => { if (el) el.click(); }")
                    return True
                except:
                    return False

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

    def _handle_proxy_error(self, error, context=""):
        """
        Xử lý lỗi proxy: kiểm tra nếu là lỗi proxy thì dừng worker và tắt Chrome ngay
        Returns: True nếu là lỗi proxy (đã dừng), False nếu không phải lỗi proxy
        """
        error_msg = str(error).lower()
        is_proxy_error = ("err_invalid_auth_credentials" in error_msg or 
                         "authentication" in error_msg or 
                         "proxy" in error_msg or 
                         "net::err" in error_msg or
                         "proxy" in error_msg)
        
        if is_proxy_error:
            self.log(f"❌ Lỗi proxy {context}: {error}")
            self.log("❌ Dừng worker và tắt Chrome do lỗi proxy.")
            self.status_signal.emit("Error: Proxy failed")
            
            # Tắt Chrome ngay
            try:
                self.browser_manager.close_browser(self.profile_id)
            except:
                pass
            
            # Dừng worker
            self.stop()
            return True
        return False
    
    def stop(self):
        self.is_running = False
        if self.rotate_timer:
            self.rotate_timer.stop()

    # ================== FORM AUTOMATION & ZALO ==================
    def _generate_random_vn_name(self):
        """Generate a random Vietnamese name"""
        last_names = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Huỳnh", "Phan", "Vũ", "Võ", "Đặng", "Bùi", "Đỗ", "Hồ", "Ngô", "Dương", "Lý"]
        middle_names = ["Văn", "Thị", "Hữu", "Đức", "Thành", "Công", "Minh", "Mỹ", "Ngọc", "Thanh", "Quang", "Đình"]
        first_names = ["Hùng", "Dũng", "Tuấn", "Minh", "Hiếu", "Thắng", "Nam", "Trung", "Kiên", "Cường", "Anh", "Bình", "Châu", "Dương", "Hà", "Hải", "Hương", "Khanh", "Lan", "Linh"]
        return f"{random.choice(last_names)} {random.choice(middle_names)} {random.choice(first_names)}"

    def _generate_random_vn_phone(self):
        """Generate a random Vietnamese phone number"""
        prefixes = ["09", "03", "08", "07", "05"]
        prefix = random.choice(prefixes)
        suffix = "".join([str(random.randint(0, 9)) for _ in range(8)])
        return f"{prefix}{suffix}"

    def _fill_wpcf7_form(self, page):
        """Detect and fill Contact Form 7 (usually in popup)"""
        try:
            # Check for form logic...
             # Selector for the specific popup structure
            form_selector = '//div[@id="simple-custom-popup"]//form'
            # Fallback to generic CF7 form
            if not page.locator(form_selector).is_visible():
                form_selector = 'form.wpcf7-form'
            
            if not page.locator(form_selector).is_visible():
                return False
            
            # Form is visible!
            # self.log(f"Detected Contact Form 7!")
            
            # 1. Radio Button
            radios = page.locator(f'{form_selector} //input[@type="radio"]').all()
            if radios:
                target_radio = random.choice(radios)
                if not target_radio.is_checked():
                     try:
                        target_radio.click()
                        self.interruptible_sleep(0.5)
                     except: pass
            
            # 2. Text Inputs
            inputs = page.locator(f'{form_selector} //input[@type="text" or @type="tel" or @type="email"]').all()
            for inp in inputs:
                try:
                    name_attr = inp.get_attribute("name") or ""
                    placeholder = inp.get_attribute("placeholder") or ""
                    value = inp.input_value()
                    
                    if value and len(value) > 2: continue
                        
                    text_to_fill = ""
                    lower_name = name_attr.lower()
                    lower_placeholder = placeholder.lower()
                    
                    if "name" in lower_name or "tên" in lower_placeholder or "họ" in lower_placeholder:
                        text_to_fill = self._generate_random_vn_name()
                    elif "tel" in lower_name or "phone" in lower_name or "sđt" in lower_placeholder or "thoại" in lower_placeholder:
                        text_to_fill = self._generate_random_vn_phone()
                    elif "email" in lower_name or "mail" in lower_placeholder:
                        name_part = self._generate_random_vn_name().replace(" ", "").lower()
                        text_to_fill = f"{name_part}{random.randint(100,999)}@gmail.com"
                    
                    if text_to_fill:
                        inp.click()
                        self.interruptible_sleep(0.2)
                        inp.fill(text_to_fill)
                        self.interruptible_sleep(0.5)
                except: pass
            
            # 3. Select Dropdowns
            selects = page.locator(f'{form_selector} //select').all()
            for sel in selects:
                try:
                    options = sel.locator('option').all_text_contents()
                    valid_options = [opt for opt in options if len(opt) > 3 and "chọn" not in opt.lower()]
                    
                    if valid_options:
                        choice = random.choice(valid_options)
                        sel.select_option(label=choice)
                        self.interruptible_sleep(0.5)
                except: pass
            
            # 4. Submit
            submit_btn = page.locator(f'{form_selector} //input[@type="submit" or @type="button"]').first
            if submit_btn.is_visible():
                self.log("Submitting form...")
                submit_btn.click()
                self.action_signal.emit("Form Submitted")
                self.interruptible_sleep(3)
                return True
                
        except Exception as e:
            pass
        return False

    def _click_zalo_button(self, page):
        """Click Zalo button if present (Improved to handle new tabs)"""
        try:
            zalo_links = page.locator('a[href*="zalo.me"]').all()
            
            if not zalo_links: return False
                
            visible_zalo = [link for link in zalo_links if link.is_visible()]
            
            if visible_zalo:
                target = random.choice(visible_zalo)
                href = target.get_attribute("href") or "zalo.me"
                self.log(f"Found Zalo button ({href})! Clicking...")
                
                try:
                    target.scroll_into_view_if_needed()
                    self.interruptible_sleep(1)
                except: pass
                
                # Check for target="_blank"
                is_new_tab = False
                try:
                     tgt = target.get_attribute("target")
                     if tgt and "_blank" in tgt:
                         is_new_tab = True
                except: pass

                try:
                    if is_new_tab:
                         # Capture new page if it opens
                         try:
                             with page.context.expect_page(timeout=5000) as new_page_info:
                                 target.click()
                             new_page = new_page_info.value
                             # self.log(f"Zalo opened in new tab. Closing it...")
                             self.interruptible_sleep(2) # Let it load slightly
                             new_page.close()
                         except:
                             # If expect_page times out, maybe it didn't open or was blocked
                             self.log("Click performed (no new tab detected/caught).")
                    else:
                        if random.random() < 0.7:
                            target.click()
                        else:
                            target.evaluate("el => el.click()")
                    
                    self.action_signal.emit("Clicked Zalo")
                    self.interruptible_sleep(2)
                    return True
                except Exception as e:
                    self.log(f"Error clicking Zalo: {e}")
                    pass
        except: pass
        return False

