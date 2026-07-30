from PyQt5.QtCore import QThread, pyqtSignal
# Playwright exceptions
from playwright.sync_api import Error as PlaywrightError, TimeoutError as PlaywrightTimeoutError
from bs4 import BeautifulSoup
from .browser_manager import BrowserManager
import time
import random
import re
from urllib.parse import urlparse

# Finds a real Google Ads link by comparing its hostname against the target
# domain (not substring text match), scoped to the actual ad container
# (div.uEierd > div.v5yQqb > a). Returns the ad's data-rw token (or its href
# if data-rw is absent) so the click step can re-locate the exact same link.
FIND_AD_LINK_BY_DOMAIN_JS = """
(domainRaw) => {
    const xpath = "//div[contains(@class,'uEierd')]//div[contains(@class,'v5yQqb')]//a";
    let domain = String(domainRaw || "")
        .replace(/^https?:\\/\\//, '')
        .replace(/^www\\./, '')
        .replace(/\\/$/, '')
        .trim();
    if (!domain) return null;

    const result = document.evaluate(
        xpath, document, null, XPathResult.ORDERED_NODE_SNAPSHOT_TYPE, null
    );

    for (let i = 0; i < result.snapshotLength; i++) {
        const el = result.snapshotItem(i);
        const href = el.href || "";
        try {
            const url = new URL(href);
            const linkDomain = url.hostname.replace(/^www\\./, '');
            if (linkDomain === domain || linkDomain.endsWith("." + domain)) {
                return el.getAttribute("data-rw") || href;
            }
        } catch (e) {}
    }
    return null;
}
"""

# Human-like smooth scroll: eased steps of variable size/speed, occasional
# short scroll-back, pausing "as if reading" between steps, until near the
# bottom of the page. Playwright awaits the returned promise automatically.
HUMAN_SCROLL_JS = """
(async () => {
    function sleep(ms) {
        return new Promise(resolve => setTimeout(resolve, ms));
    }

    function easeInOutQuad(t) {
        return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    }

    function smoothScrollStep(distance, duration) {
        const start = window.scrollY;
        const startTime = performance.now();
        return new Promise(resolve => {
            function animate(currentTime) {
                const elapsed = currentTime - startTime;
                const progress = Math.min(elapsed / duration, 1);
                const eased = easeInOutQuad(progress);
                window.scrollTo(0, start + distance * eased);
                if (progress < 1) {
                    requestAnimationFrame(animate);
                } else {
                    resolve();
                }
            }
            requestAnimationFrame(animate);
        });
    }

    while (true) {
        const current = window.scrollY;
        const total = document.body.scrollHeight;
        const viewport = window.innerHeight;

        if (current + viewport >= total - 50) break;

        const distance = Math.floor(Math.random() * 300) + 150; // 150 -> 450px
        const duration = Math.floor(Math.random() * 1200) + 800; // 800 -> 2000ms
        await smoothScrollStep(distance, duration);

        await sleep(Math.floor(Math.random() * 2000) + 800);

        if (Math.random() < 0.18) {
            const backDistance = -(Math.floor(Math.random() * 120) + 40);
            const backDuration = Math.floor(Math.random() * 700) + 500;
            await smoothScrollStep(backDistance, backDuration);
            await sleep(Math.floor(Math.random() * 1200) + 400);
        }
    }
})()
"""

class ClickAdsWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str)
    click_tracked = pyqtSignal(str, str)  # Signal: (profile_id, domain)
    restart_needed = pyqtSignal(str)  # Signal: (profile_id) - Emit when restart is needed

    def __init__(self, profile_id, data_list, device_type="PC", scroll_duration_min=20, scroll_duration_max=45, window_args=None, profile_name=None, max_clicks_before_restart=999999, min_restart_interval=0, max_retry_on_error=3, restart_mode="After list complete / Sau khi hết list", restart_interval_minutes=60, api_base_url=""):
        super().__init__()
        self.profile_id = profile_id
        self.data_list = data_list
        self.device_type = device_type
        # Mỗi lần browse landing page sẽ random 1 thời lượng mới trong khoảng này
        self.scroll_duration_min = min(scroll_duration_min, scroll_duration_max)
        self.scroll_duration_max = max(scroll_duration_min, scroll_duration_max)
        self.scroll_duration = self.scroll_duration_min
        self.window_args = window_args
        self.profile_name = profile_name

        self.is_running = True

        self.browser_manager = BrowserManager()
        
        # Auto restart settings
        self.restart_mode = restart_mode  # "After list complete" or "By time"
        self.restart_interval_minutes = restart_interval_minutes
        self.start_time = time.time()  # Track when worker started
        
        # API-based browser mode
        self.api_base_url = api_base_url.strip() if api_base_url else ""

        self.clicks_since_restart = 0
        self.max_clicks_before_restart = max_clicks_before_restart
        self.last_restart_time = time.time()

        self.min_restart_interval = min_restart_interval
        
        # Error handling settings
        self.max_retry_on_error = max_retry_on_error

    def log(self, msg):
        self.log_signal.emit(f"[{self.profile_id}] {msg}")

    def update_action(self, action):
        self.action_signal.emit(action)

    def _dismiss_google_consent(self, page):
        """Bấm nút đồng ý trên màn hình consent của Google nếu có, không block lâu nếu không có."""
        selectors = [
            'button:has-text("I agree")',
            'button:has-text("Tôi đồng ý")',
            'button:has-text("Accept all")',
            'button:has-text("Chấp nhận tất cả")',
            '#L2AGLb',
        ]
        for selector in selectors:
            try:
                btn = page.locator(selector).first
                if btn.count() > 0 and btn.is_visible(timeout=1000):
                    btn.click(timeout=2000)
                    self.interruptible_sleep(0.5)
                    return True
            except Exception:
                continue
        return False

    @staticmethod
    def _xpath_literal(value):
        """Escape 1 chuỗi thành XPath string literal an toàn, kể cả khi chứa dấu nháy kép."""
        value = value or ""
        if '"' not in value:
            return f'"{value}"'
        if "'" not in value:
            return f"'{value}'"
        parts = value.split('"')
        return "concat(" + ', \'"\', '.join(f'"{p}"' for p in parts) + ")"

    def _resolve_ad_link_by_data_rw(self, page, data_link):
        """
        Tìm lại <a> quảng cáo (trong div.uEierd > div.v5yQqb) vừa xác định được
        qua FIND_AD_LINK_BY_DOMAIN_JS, theo data-rw trước, rồi theo href nếu
        ad đó không có thuộc tính data-rw.
        """
        base = '//div[contains(@class,"uEierd")]//div[contains(@class,"v5yQqb")]//a'
        literal = self._xpath_literal(data_link)
        try:
            locator = page.locator(f'xpath={base}[@data-rw={literal}]').first
            if locator.count() > 0:
                return locator
            locator = page.locator(f'xpath={base}[@href={literal}]').first
            if locator.count() > 0:
                return locator
        except Exception:
            pass
        return None

    def _resolve_live_link(self, page, tag):
        """
        Từ 1 <a> tag đã tìm thấy trong HTML snapshot (BeautifulSoup), tìm lại
        element sống tương ứng trên trang để click. Thử theo thứ tự: href chính
        xác -> aria-label chính xác -> text hiển thị chính xác.
        """
        def _by_attr(name, value):
            value = (value or "").strip()
            if not value:
                return None
            try:
                escaped = value.replace('\\', '\\\\').replace('"', '\\"')
                locator = page.locator(f'a[{name}="{escaped}"]').first
                if locator.count() > 0:
                    return locator
            except Exception:
                pass
            return None

        link = _by_attr("href", tag.get("href"))
        if link:
            return link

        link = _by_attr("aria-label", tag.get("aria-label"))
        if link:
            return link

        text = tag.get_text(" ", strip=True)
        if text and len(text) > 2:
            try:
                locator = page.get_by_text(text, exact=True).first
                if locator.count() > 0:
                    return locator
            except Exception:
                pass

        return None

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
    
    def interruptible_sleep(self, seconds):
        start = time.time()
        while self.is_running and (time.time() - start) < seconds:
            time.sleep(0.5)

    def _open_browser_with_retry(self, scale=None):
        """
        Mở browser qua API. Nếu OmniLogin trả lỗi kiểu rate-limit
        ("[TM Proxy] retry after N second(s)"), tự chờ đúng N giây rồi mở lại
        thay vì fail luôn, cho tới khi thành công hoặc worker bị dừng.
        """
        while self.is_running:
            success, msg = self.browser_manager.start_browser_via_api(
                self.profile_id,
                api_base_url=self.api_base_url,
                scale=scale
            )
            if success:
                return True, msg

            wait_match = re.search(r'retry after (\d+)\s*second', msg, re.IGNORECASE)
            if not wait_match:
                return False, msg

            wait_seconds = int(wait_match.group(1))
            self.log(f"Rate limited opening browser: {msg}. Waiting {wait_seconds}s then retrying...")
            self.status_signal.emit(f"Waiting {wait_seconds}s...")
            self.interruptible_sleep(wait_seconds)

        return False, "Stopped while waiting to retry"

    def _restart_browser_with_new_ip(self):
        """Đóng browser hiện tại rồi mở lại (proxy do OmniLogin quản lý sẵn trên profile). Trả về page mới hoặc None."""
        try:
            self.browser_manager.close_browser(self.profile_id)
        except Exception:
            pass
        self.interruptible_sleep(2)

        scale = self.window_args.get('scale', None) if self.window_args else None
        success, msg = self._open_browser_with_retry(scale=scale)
        if not success:
            self.log(f"Restart with new IP failed: {msg}")
            return None

        self.last_restart_time = time.time()
        self.clicks_since_restart = 0

        new_page = self.browser_manager.pages.get(self.profile_id)
        if new_page:
            try:
                new_page.on("dialog", lambda dialog: dialog.dismiss())
            except:
                pass
        return new_page

    def run(self):
        try:
            self.log(f"Starting Click Ads Worker ({self.device_type})")
            self.status_signal.emit("Starting...")
            
            # Setup Mobile Emulation
            if self.device_type == "Mobile":
                if not self.window_args: self.window_args = {}
                self.window_args['is_mobile'] = True
            
            # --- API MODE: gọi GET /open, connect qua CDP (proxy do OmniLogin quản lý sẵn trên profile) ---
            self.log(f"Using API mode: {self.api_base_url}")
            scale = self.window_args.get('scale', None) if self.window_args else None
            success, msg = self._open_browser_with_retry(scale=scale)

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
            
            try:
                page.on("dialog", lambda dialog: dialog.dismiss())
            except:
                pass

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
                        self.log(f"Restart interval reached ({elapsed_minutes:.1f} minutes). Closing browser and restarting...")
                        # Close browser and stop worker - mainwindow will restart it
                        try:
                            self.browser_manager.close_browser(self.profile_id)
                        except:
                            pass
                        self.log("Worker stopped. Will be restarted automatically...")
                        self.restart_needed.emit(self.profile_id)
                        self.stop()  # Stop worker cleanly
                        break
                
                # Check if all keywords processed (for "After list complete" mode)
                if "complete" in self.restart_mode.lower() or "hết" in self.restart_mode.lower():
                    if len(processed_keywords) >= len(keywords):
                        elapsed_since_restart_minutes = (time.time() - self.last_restart_time) / 60
                        if elapsed_since_restart_minutes < self.restart_interval_minutes:
                            # List đã hết nhưng chưa đủ thời gian tối thiểu giữa 2 lần restart -
                            # tiếp tục duyệt lại list thay vì tắt/mở liên tục.
                            self.log(f"Keyword list complete but only {elapsed_since_restart_minutes:.1f}m since last restart (min {self.restart_interval_minutes}m). Continuing...")
                            processed_keywords.clear()
                        else:
                            self.log("All keywords processed. Closing browser and restarting...")
                            # Close browser and stop worker - mainwindow will restart it
                            try:
                                self.browser_manager.close_browser(self.profile_id)
                            except:
                                pass
                            self.log("Worker stopped. Will be restarted automatically...")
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
                                self.log(f"Lỗi proxy (lần thử {retry_count}/{max_retry + 1}): {e}")
                                self.log("Retry 1 lần...")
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
                    self.log("Failed to open Google. Moving to next search.")
                    continue

                # Cookies were just cleared, so Google's consent screen ("Before you
                # continue...") reappears on every search and overlays the search box,
                # which makes click()/fill() hang until their actionability timeout.
                # Dismiss it immediately so the next steps don't stall.
                self._dismiss_google_consent(page)

                # 2. Search
                try:
                    if not self.is_page_valid(page):
                        break

                    self.log("Waiting for search box...")
                    try:
                        # Wait explicitly for the element to be visible and stable
                        search_box_handle = page.wait_for_selector('textarea[name="q"], input[name="q"]', state="visible", timeout=15000)

                        if search_box_handle:
                            self.log(f"Typing keyword: {keyword}")
                            # fill() focuses and sets the value in one step; skip the
                            # separate click() which can hang if a consent/overlay
                            # dialog is still covering the box.
                            try:
                                search_box_handle.fill(keyword, timeout=5000)
                            except Exception:
                                # Overlay still blocking fill() - dismiss consent again and retry once
                                self._dismiss_google_consent(page)
                                search_box_handle.fill(keyword, timeout=5000)

                            self.interruptible_sleep(random.uniform(0.5, 1.0))
                            search_box_handle.press('Enter')
                            self.interruptible_sleep(random.uniform(3, 5))
                            self.log("Search submitted.")
                        else:
                            self.log("Could not find search box (handle is None)")
                            continue
                            
                    except Exception as e:
                        if "timeout" in str(e).lower():
                            self.log("Timed out waiting for search box.")
                        else:
                            self.log(f"Error finding search box: {e}")
                        continue
                        
                except Exception as e:
                    if self._handle_proxy_error(e, "khi search"):
                        return  # Đã dừng worker
                    if "closed" in str(e).lower() or "target" in str(e).lower():
                        self.log("Browser/page closed during search. Stopping.")
                        break
                    self.log(f"Search error: {e}")
                    continue

                # Check if page is still valid before ad scanning
                if not self.is_page_valid(page):
                    break
                
                # 3. Analyze Ads - Check ALL targets (domains, xpaths, regex)
                self.status_signal.emit("Scanning Ads...")
                try:
                    self.log("Scanning for ads...")
                    self.update_action("Scanning Ads")
                    self.interruptible_sleep(random.uniform(2, 4))
                    
                    # Check page validity again
                    if not self.is_page_valid(page):
                        break
                    
                    clicks_made = 0
                    max_clicks_per_search = len(domains)  # One click per target
                    clicked_targets = []  # Track which targets we've clicked

                    found_something = False

                    # Take ONE static HTML snapshot for this scan and parse it with
                    # BeautifulSoup. Matching against the snapshot (instead of calling
                    # is_visible()/get_attribute()/inner_text() on live locators for
                    # every candidate) avoids flakiness from stale/shifting DOM nodes
                    # while Google lazy-loads ads. Only the final matched element is
                    # resolved back to a live locator, right before clicking it.
                    ad_soup = None
                    try:
                        ad_soup = BeautifulSoup(page.content(), "html.parser")
                    except Exception as e:
                        self.log(f"Could not snapshot page HTML: {e}")

                    for target in domains:
                        if not self.is_running or clicks_made >= max_clicks_per_search:
                            break
                        if target in clicked_targets:
                            continue

                        valid_link = None
                        match_type = "standard"
                        
                        # --- 1. XPATH MATCHING ---
                        if target.startswith("//") or target.lower().startswith("xpath="):
                            xpath_selector = target
                            if target.lower().startswith("xpath="):
                                xpath_selector = target[6:] # Strip 'xpath='
                            
                            try:
                                self.log(f"Searching by XPath: {xpath_selector}")
                                element = page.locator(f"xpath={xpath_selector}").first
                                if element.is_visible():
                                    valid_link = element
                                    match_type = "xpath"
                            except Exception as e:
                                self.log(f"XPath search error for '{target}': {e}")
                        
                        # --- REGEX / PHONE / DOMAIN MATCHING ---
                        else:
                            # Use regex if specified, otherwise string contains
                            use_regex = target.lower().startswith("regex:")
                            pattern = target[6:] if use_regex else None

                            # Normalization for phone matching
                            # Remove non-digits to compare numbers regardless of format (e.g. 090 123 vs 090123)
                            target_normalized = re.sub(r'\D', '', target)
                            is_phone_target = len(target_normalized) > 6 and not use_regex

                            # --- 2. DOMAIN MATCHING on the real Google Ads container
                            # (div.uEierd > div.v5yQqb > a): compares the ad link's
                            # hostname against the target domain instead of doing a
                            # substring text match, so it doesn't false-positive on
                            # the domain merely appearing somewhere in the ad copy.
                            if not use_regex and not is_phone_target:
                                try:
                                    data_link = page.evaluate(FIND_AD_LINK_BY_DOMAIN_JS, target)
                                except Exception as e:
                                    data_link = None
                                    self.log(f"Ad domain-match script error: {e}")

                                if data_link:
                                    valid_link = self._resolve_ad_link_by_data_rw(page, data_link)
                                    if valid_link is not None:
                                        match_type = "domain"

                        # --- 3. FALLBACK: REGEX/PHONE/TEXT MATCHING on HTML snapshot ---
                        # (also the primary path for regex:/phone targets, and a
                        # safety net if the domain match above found nothing)
                        if valid_link is None and not target.startswith("//") and not target.lower().startswith("xpath=") and ad_soup is not None:
                            use_regex = target.lower().startswith("regex:")
                            pattern = target[6:] if use_regex else None
                            target_normalized = re.sub(r'\D', '', target)
                            is_phone_target = len(target_normalized) > 6 and not use_regex

                            # Gather ad link tags from the static HTML snapshot
                            ad_tags = []
                            if self.device_type == "PC":
                                for region in ad_soup.select('div[role="region"]'):
                                    if "ads" in (region.get("id") or ""):
                                        ad_tags.extend(region.find_all("a"))
                            else:
                                # Mobile - BROADER FALLBACK, Google's DOM structure changes often.
                                # Grab all links in the main content area and let text matching filter them.
                                ad_tags = ad_soup.select(
                                    'div#main a, div[role="main"] a, div[class*="ad"] a'
                                )
                            if is_phone_target:
                                ad_tags = ad_tags + ad_soup.select('a[href^="tel:"]')

                            matched_tag = None
                            for tag in ad_tags:
                                href = tag.get("href") or ""
                                data_pcu = tag.get("data-pcu") or ""
                                inner_text = tag.get_text(" ", strip=True) or ""
                                aria_label = tag.get("aria-label") or ""

                                # Combine all text for searching
                                full_text_to_check = f"{href} {data_pcu} {inner_text} {aria_label}"

                                if use_regex:
                                    if re.search(pattern, full_text_to_check, re.IGNORECASE):
                                        matched_tag = tag
                                        match_type = "regex"
                                        break
                                elif is_phone_target:
                                    # Phone Matching Logic
                                    # 1. Check if it's a direct tel: link matching the number
                                    if href.startswith("tel:"):
                                        href_digits = re.sub(r'\D', '', href)
                                        if target_normalized in href_digits:
                                            matched_tag = tag
                                            match_type = "phone_protocol"
                                            break

                                    # 2. Check if the text content contains the digits sequence
                                    full_text_digits = re.sub(r'\D', '', full_text_to_check)
                                    if target_normalized in full_text_digits:
                                        matched_tag = tag
                                        match_type = "phone_text"
                                        break

                                else:
                                    # Simple text match (case insensitive)
                                    if target.lower() in full_text_to_check.lower():
                                        matched_tag = tag
                                        match_type = "text"
                                        break

                            if matched_tag is not None:
                                valid_link = self._resolve_live_link(page, matched_tag)
                                if valid_link is None:
                                    self.log(f"Matched '{target}' in HTML but could not locate it live on the page (page may have changed). Skipping.")
                        
                        # --- EXECUTE CLICK ---
                        if valid_link:
                            # Check page validity before clicking
                            if not self.is_page_valid(page):
                                break
                            
                            self.log(f"Found target match ({match_type}): {target}")
                            self.update_action(f"Clicking: {target}")
                            
                            # Scroll to element
                            try:
                                valid_link.scroll_into_view_if_needed()
                                self.interruptible_sleep(random.uniform(0.5, 1.5))
                            except:
                                pass
                            
                            # Human-like click
                            clicked_success = False
                            if self._human_like_click(page, valid_link, "ad_link"):
                                clicks_made += 1
                                clicked_targets.append(target)
                                found_something = True
                                clicked_success = True
                                
                                # Track click only if it's a domain-like target (for history)
                                if hasattr(self, 'click_tracked'):
                                    self.click_tracked.emit(self.profile_id, target)
                            else:
                                # Fallback
                                try:
                                    valid_link.click(timeout=5000)
                                    clicks_made += 1
                                    clicked_targets.append(target)
                                    found_something = True
                                    clicked_success = True
                                    if hasattr(self, 'click_tracked'):
                                        self.click_tracked.emit(self.profile_id, target)
                                except:
                                    pass
                            
                            # IMMEDIATE DISMISSAL of "Open App" dialogs
                            # Press Escape multiple times immediately after click to close native dialogs
                            if clicked_success:
                                for _ in range(4):
                                    try:
                                        page.keyboard.press("Escape")
                                        self.interruptible_sleep(0.2)
                                    except:
                                        pass
                            
                            # Wait after click
                            self.interruptible_sleep(random.uniform(2, 4))
                            
                            # If we clicked, we might have navigated away or opened a popup
                            # For Phone numbers (tel:), it might just open a dialog.
                            # We should check if we are still on the same page or if we need to return
                    
                    if not found_something:
                         self.log("No matching ads found for scanned targets.")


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
                    self.log(f"Clicked {clicks_made} different domain(s): {', '.join(clicked_targets)}")
                    self.status_signal.emit("Browsing Site...")
                    self.perform_random_scrolls_and_clicks(page)
                    
                    # Mark keyword as processed after successful click and browse
                    processed_keywords.add(keyword)
                    
                    # Check if we should restart after browsing
                    if self.clicks_since_restart >= self.max_clicks_before_restart:
                        time_since_restart = time.time() - self.last_restart_time
                        if time_since_restart >= self.min_restart_interval:
                            self.log(f"Reached {self.clicks_since_restart} clicks. Restarting browser...")
                            new_page = self._restart_browser_with_new_ip()
                            if new_page:
                                page = new_page
                            else:
                                self.log("Failed to restart browser. Stopping.")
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
            
            # Type text using Playwright's native type with delay
            # This is much smoother and faster than python-side looping
            # Random delay between key presses (50ms - 150ms)
            delay_ms = random.randint(50, 150)
            search_box.type(text, delay=delay_ms, timeout=typing_timeout)
            
            # Add a small random pause at the end
            self.interruptible_sleep(random.uniform(0.1, 0.3))
                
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

    def perform_random_scrolls_and_clicks(self, page):
        """Perform random scrolls and clicks using Playwright page."""
        start_time = time.time()
        scroll_count = 0

        # Random hóa thời lượng browse mỗi lần, trong khoảng cấu hình ở Settings
        self.scroll_duration = random.randint(int(self.scroll_duration_min), int(self.scroll_duration_max))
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
            
            # Human-like smooth scroll (eased steps, occasional back-scroll,
            # pauses "as if reading") run in-page until near the bottom.
            try:
                page.evaluate(HUMAN_SCROLL_JS)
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
                                self.log(f"Navigation successful to: {page.url[:80]}...")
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
                                    self.log(f"Navigation successful (force click) to: {page.url[:80]}...")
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
                                    self.log(f"Navigation successful (JS click) to: {page.url[:80]}...")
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
                                    self.log(f"Navigated directly to: {page.url[:80]}...")
                                except Exception as nav_error:
                                    if self._handle_proxy_error(nav_error, "khi navigate"):
                                        return  # Đã dừng worker
                                    self.log(f"Direct navigation failed: {nav_error}")
                                    
                        except Exception as e:
                            if self._handle_proxy_error(e, "khi click"):
                                return  # Đã dừng worker
                            error_msg = str(e).lower()
                            if "closed" in error_msg or "target" in error_msg:
                                raise
                            self.log(f"Click error: {e}")
                        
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
                            self.log(f"Click executed but page didn't navigate. Link: {href[:60]}...")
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
            
            # Check if Mobile device - use Touchscreen if so
            if self.device_type == "Mobile":
                # For mobile, we just tap roughly in the center (with small offset)
                # No mouse movement trace as mobile doesn't have a cursor
                
                # Small random offset
                offset_x = random.uniform(-10, 10)
                offset_y = random.uniform(-10, 10)
                target_x = center_x + offset_x
                target_y = center_y + offset_y
                
                # Tap
                page.touchscreen.tap(target_x, target_y)
                return True
            
            # For PC: Move mouse in a curved path (more human-like)
            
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
            self.log(f"Lỗi proxy {context}: {error}")
            self.log("Dừng worker và tắt Chrome do lỗi proxy.")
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



