from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import WebDriverException
import time
import os
import random

import math

from .proxy_bridge import ProxyBridge

class BrowserManager:
    def __init__(self):
        self.drivers = {}
        self.proxies = {} # map profile_id -> ProxyBridge instance
        # Adjust profile path to be relative to the running script (root) or absolute
        self.base_profile_dir = os.path.join(os.getcwd(), 'profiles')
        if not os.path.exists(self.base_profile_dir):
            os.makedirs(self.base_profile_dir)

    def start_browser(self, profile_id, proxy=None, cookie=None, window_args=None):
        """
        Starts a chrome browser instance with a distinct user profile.
        window_args: dict {'width': int, 'height': int, 'scale': float, 'total': int}
        """
        if profile_id in self.drivers:
            return True, "Already Running"

        options = webdriver.ChromeOptions()
        profile_path = os.path.join(self.base_profile_dir, f'profile_{profile_id}')
        options.add_argument(f"user-data-dir={profile_path}")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-notifications")
        
        # Fix Chrome crash issues
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-software-rasterizer")
        
        # Use different remote debugging port for each profile to avoid conflicts
        debug_port = 9222 + int(profile_id)
        options.add_argument(f"--remote-debugging-port={debug_port}")
        
        # Proxy Setup
        if proxy:
            parts = proxy.split(':')
            if len(parts) == 4:
                # Auth proxy: host:port:user:pass -> Use Local Bridge
                print(f"[{profile_id}] Starting Proxy Bridge for {parts[0]}...")
                bridge = ProxyBridge(proxy)
                if bridge.start():
                    self.proxies[profile_id] = bridge
                    local_proxy = f"127.0.0.1:{bridge.port}"
                    options.add_argument(f'--proxy-server={local_proxy}')
                else:
                    return False, "Failed to start local proxy bridge"
            else:
                # Normal proxy: host:port (no auth)
                options.add_argument(f'--proxy-server={proxy}')

        if window_args:
             scale = window_args.get('scale', 1.0)
             options.add_argument(f"--force-device-scale-factor={scale}")
             
             if window_args.get('is_mobile', False):
                mobile_emulation = {
                    "deviceMetrics": { "width": 375, "height": 812, "pixelRatio": 3.0 },
                    "userAgent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1"
                }
                options.add_experimental_option("mobileEmulation", mobile_emulation)

        # Anti-detect measures
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)

        try:
            # Add service to handle ChromeDriver better
            from selenium.webdriver.chrome.service import Service
            service = Service()
            driver = webdriver.Chrome(service=service, options=options)
            self.drivers[profile_id] = driver
            
            # Additional script to hide webdriver property
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": """
                    Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                    })
                """
            })
            
            # Smart Grid Positioning
            if window_args:
                self.position_window(driver, int(profile_id), window_args)
            else:
                driver.maximize_window()
            
            # Cookie Injection
            if cookie:
                try:
                    driver.get("https://www.facebook.com") # Navigate first to set domain scope
                    time.sleep(1)
                    if self.inject_cookies(driver, cookie):
                        driver.refresh() # Refresh to apply
                except Exception as e:
                    print(f"Cookie injection error: {e}")

            driver.get("https://www.facebook.com")
            return True, "Browser Started"
        except Exception as e:
            # Cleanup proxy if browser failed
            if profile_id in self.proxies:
                self.proxies[profile_id].stop()
                del self.proxies[profile_id]
            return False, str(e)

    def inject_cookies(self, driver, cookie_str):
        if not cookie_str: return False
        try:
            # Check if JSON
            if cookie_str.strip().startswith('['):
                import json
                cookies = json.loads(cookie_str)
                for c in cookies:
                    if 'domain' not in c: c['domain'] = '.facebook.com'
                    target_c = {k: v for k, v in c.items() if k in ['name', 'value', 'domain', 'path', 'expiry']}
                    driver.add_cookie(target_c)
            else:
                # Assume name=value; string
                parts = cookie_str.split(';')
                for part in parts:
                    if '=' in part:
                        name, value = part.split('=', 1)
                        driver.add_cookie({'name': name.strip(), 'value': value.strip(), 'domain': '.facebook.com'})
            return True
        except Exception as e:
            print(f"Error parsing cookies: {e}")
            return False

    def position_window(self, driver, index, args):
        try:
            total = args.get('total', 5)
            width = args.get('width', 500)
            height = args.get('height', 600)
            
            # Screen resolution (Fixed or could be detected via Tkinter/Qt if passed down, 
            # but simpler to assume FHD or get from driver if possible)
            # Python selenium doesn't easily get screen size without a window. 
            # We'll default to 1920x1080 for calculation if not available.
            screen_w = 1920 
            screen_h = 1080
            
            margin = 10
            
            cols = math.floor(screen_w / (width + margin))
            if cols == 0: cols = 1
            
            # Index is 1-based usually from our profile_id
            idx0 = max(0, index - 1)
            row = math.floor(idx0 / cols)
            col = idx0 % cols
            
            x = col * (width + margin) + margin
            y = row * (height + margin) + margin
            
            # Boundaries
            if x + width > screen_w: x = screen_w - width - margin
            if y + height > screen_h: y = screen_h - height - margin
            
            driver.set_window_rect(x, y, width, height)
        except Exception as e:
            print(f"Positioning error: {e}")

    def close_browser(self, profile_id):
        if profile_id in self.drivers:
            try:
                self.drivers[profile_id].quit()
            except:
                pass
            del self.drivers[profile_id]
        
        # Stop Proxy Bridge if exists
        if profile_id in self.proxies:
            try:
                self.proxies[profile_id].stop()
            except:
                pass
            del self.proxies[profile_id]

    def navigate_to_group(self, profile_id, group_url):
        driver = self.drivers.get(profile_id)
        if not driver:
            return False
        try:
            driver.get(group_url)
            time.sleep(random.uniform(5, 8))
            return True
        except:
            return False

    def get_join_status(self, profile_id):
        """
        Checks if the current page (Group) is joined.
        Returns: 'joined', 'not_joined', 'pending'
        """
        driver = self.drivers.get(profile_id)
        if not driver: return "unknown"
        
        try:
            # User specified check: (//div[@role="main"]//span[text()="Join group"])[1]
            try:
                # Using find_elements to avoid exception if not found
                user_join_btns = driver.find_elements(By.XPATH, '(//div[@role="main"]//span[text()="Join group"])[1]')
                if user_join_btns:
                    return "not_joined"
            except:
                pass

            # Fallback checks (keep existing logic for broader robustnes if user xpath fails)
            # ...
            
            # If we didn't find "Join group", and we are on the page, we assume we are joined or pending.
            # Let's check for "Joined" textual indication just in case, but if user prioritizes the button existence:
            
            return "joined" 
        except:
            return "unknown"

    def join_group(self, profile_id):
        driver = self.drivers.get(profile_id)
        if not driver: return False
        try:
            # User specified click
            user_join_btns = driver.find_elements(By.XPATH, '(//div[@role="main"]//span[text()="Join group"])[1]')
            if user_join_btns:
                user_join_btns[0].click()
                time.sleep(3)
                return True
                
            # Fallback
            join_btns = driver.find_elements(By.XPATH, "//div[@aria-label='Join group'] | //span[text()='Join group'] | //div[@aria-label='Join Group']")
            if join_btns:
                join_btns[0].click()
                time.sleep(3)
                return True
        except:
            pass
        return False

    def scroll_feed(self, profile_id, scrolls=3):
        driver = self.drivers.get(profile_id)
        if not driver:
            return
        try:
            # Enable smooth scrolling CSS
            driver.execute_script("""
                document.documentElement.style.scrollBehavior = 'smooth';
                document.body.style.scrollBehavior = 'smooth';
            """)
            
            for _ in range(scrolls):
                # Get current scroll position
                current_scroll = driver.execute_script("return window.pageYOffset;")
                scroll_amount = random.randint(400, 700)  # Pixels to scroll
                target_scroll = current_scroll + scroll_amount
                
                # Use smooth scroll with requestAnimationFrame for ultra-smooth scrolling
                num_steps = random.randint(20, 30)  # More steps = much smoother
                duration = random.uniform(0.8, 1.2)  # Duration in seconds
                step_delay = duration / num_steps
                
                # Smooth scroll using JavaScript animation
                driver.execute_script(f"""
                    (function() {{
                        const start = window.pageYOffset;
                        const distance = {scroll_amount};
                        const duration = {duration * 1000};
                        const startTime = performance.now();
                        
                        function easeInOutQuad(t) {{
                            return t < 0.5 ? 2 * t * t : -1 + (4 - 2 * t) * t;
                        }}
                        
                        function animateScroll() {{
                            const currentTime = performance.now();
                            const elapsed = currentTime - startTime;
                            const progress = Math.min(elapsed / duration, 1);
                            const ease = easeInOutQuad(progress);
                            
                            window.scrollTo(0, start + distance * ease);
                            
                            if (progress < 1) {{
                                requestAnimationFrame(animateScroll);
                            }}
                        }}
                        
                        requestAnimationFrame(animateScroll);
                    }})();
                """)
                
                # Wait for scroll animation to complete
                time.sleep(duration + 0.1)
                
                # Brief pause after full scroll
                time.sleep(random.uniform(0.5, 1.0))
            return True
        except:
            return False

    def collect_posts_batch(self, profile_id, min_count=10, max_scrolls=None):
        """
        Scrolls and collects posts until min_count is reached.
        If the feed không còn bài mới (scroll nhiều lần nhưng không có post mới),
        sẽ dừng lại để tránh vòng lặp vô hạn.
        Returns a list of unique dicts: {'text': str, 'element': WebElement, 'id': str}
        """
        driver = self.drivers.get(profile_id)
        if not driver:
            return []
        
        collected_posts = []
        seen_elements = set() # To track uniqueness by WebElement reference or ID if possible
        
        # New XPath from user
        post_xpath = "//div[@role='article' or @role='feed']//div[@class='x1n2onr6 x1ja2u2z']"
        
        import re
        
        scroll_attempts = 0
        no_new_rounds = 0  # số lần scroll liên tiếp mà không có post mới
        while len(collected_posts) < min_count:
            try:
                # Find current visible elements
                elements = driver.find_elements(By.XPATH, post_xpath)
                
                # Process found elements
                new_found = 0
                for container in elements:
                    if container in seen_elements:
                        continue
                    
                    try:
                        # Skip if already commented by bot (DOM check)
                        if container.get_attribute('data-bot-commented') == 'true':
                            continue
                        
                        text_content = container.text
                        if len(text_content) > 50: # Filter short/empty ones
                            
                            # Extract Post ID
                            post_id = None
                            valid_link = None
                            try:
                                links = container.find_elements(By.XPATH, ".//a[contains(@href, '/posts/') or contains(@href, '/permalink/') or contains(@href, '/videos/') or contains(@href, 'fbid=')]")
                                
                                for link in links:
                                    href = link.get_attribute('href')
                                    if href and ('facebook.com' in href or 'fb.com' in href):
                                        valid_link = href
                                        break
                                
                                if valid_link:
                                    # Regex to extract ID
                                    match = re.search(r'(?:posts/|permalink/|fbid=|videos/)(\d+)', valid_link)
                                    if match:
                                        post_id = match.group(1)
                            except Exception as e:
                                pass # ID extraction is optional but good for history

                            collected_posts.append({'text': text_content, 'element': container, 'id': post_id, 'link': valid_link})
                            seen_elements.add(container)
                            new_found += 1
                    except:
                        continue
                
                print(f"[{profile_id}] Collected {len(collected_posts)}/{min_count} posts (Scrolled {scroll_attempts}). New this round: {new_found}")
                
                if len(collected_posts) >= min_count:
                    break
                
                # Nếu không có bài mới, tăng bộ đếm no_new_rounds
                if new_found == 0:
                    no_new_rounds += 1
                else:
                    no_new_rounds = 0
                
                # Nếu scroll nhiều lần liên tiếp mà không có bài mới -> dừng (feed hết bài)
                if no_new_rounds >= 3:
                    print(f"[{profile_id}] No new posts after multiple scrolls. Stopping at {len(collected_posts)} posts.")
                    break
                
                # Scroll nếu chưa đủ
                self.scroll_feed(profile_id, scrolls=1)
                scroll_attempts += 1
                time.sleep(2) # Chờ load thêm bài
                
            except Exception as e:
                print(f"Error collecting posts: {e}")
                break
                
        return collected_posts

    def scroll_to_first_post(self, profile_id, first_post_element):
        """
        Scroll back to the first post after collecting all posts
        """
        driver = self.drivers.get(profile_id)
        if not driver:
            return False
        
        try:
            # Scroll the first post element into view
            driver.execute_script("arguments[0].scrollIntoView({block: 'start', inline: 'nearest'});", first_post_element)
            time.sleep(2)  # Wait for scroll to complete
            return True
        except Exception as e:
            print(f"[{profile_id}] Error scrolling to first post: {e}")
            return False

    def process_reply_comments(self, profile_id, post_element, settings, previously_replied_users=None):
        """
        Special mode: Click 'View more answers', scan comments, check keywords, and reply.
        Returns: (replies_made_count, new_replied_user_ids_list, comment_contents_list)
        comment_contents_list: List of dicts with {'user_id': str, 'comment_text': str}
        """
        import re 
        driver = self.drivers.get(profile_id)
        if not driver: return 0, [], []
        
        raw_keywords = settings.get("keywords", "")
        if isinstance(raw_keywords, list):
            keywords = raw_keywords
        else:
            keywords = raw_keywords.splitlines()

        raw_responses = settings.get("responses", "")
        if isinstance(raw_responses, list):
            responses = raw_responses
        else:
            responses = raw_responses.splitlines()

        limit = settings.get("limit", 5) # Replies per post
        
        replies_made = 0
        new_replied_users = []
        comment_contents = []  # Store comment content for history
        if previously_replied_users is None:
            previously_replied_users = set()

        # Clean inputs
        keywords = [k.strip().lower() for k in keywords if k.strip()]
        responses = [r.strip() for r in responses if r.strip()]
        
        if not keywords or not responses:
            print(f"[{profile_id}] No keywords or responses loaded.")
            return 0, [], []
            
        print(f"[{profile_id}] Search Keywords: {keywords}")

        try:
            # 1. Check for 'View more answers' or 'View more comments'
            # Look for English and Vietnamese variations
            expand_xpaths = [
                ".//span[text()='View more answers']", 
                ".//span[contains(text(), 'View more comments')]",
                ".//span[contains(text(), 'Xem thêm bình luận')]",
            ]
            
            clicked_expand = False
            expand_button = None
            
            # Scroll post into view first
            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", post_element)
            time.sleep(1)
            
            # Find expand button - refresh post_element to avoid stale reference
            for xp in expand_xpaths:
                try:
                    # Re-find post_element to avoid stale reference
                    post_element = driver.execute_script("return arguments[0];", post_element)
                    btns = post_element.find_elements(By.XPATH, xp)
                    if btns and btns[0].is_displayed():
                        expand_button = btns[0]
                        print(f"[{profile_id}] Found expand button ({xp}). Clicking...")
                        break
                except Exception as e:
                    continue
            
            # If no expand button found, skip this post
            if not expand_button:
                print(f"[{profile_id}] No 'View more answers' button found. Skipping this post.")
                return 0, [], []
            
            # Click the expand button
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", expand_button)
                time.sleep(0.5)
                try:
                    expand_button.click()
                except:
                    driver.execute_script("arguments[0].click();", expand_button)
                clicked_expand = True
            except Exception as e:
                print(f"[{profile_id}] Error clicking expand: {e}")
                return 0, [], []
            
            # Wait longer after clicking before scanning comments
            print(f"[{profile_id}] Waiting 5 seconds after clicking 'View more answers'...")
            time.sleep(5)
            
            # 2. Modal interaction OR Inline comments
            modal_dialog = None
            parent_container = None # Container to search comments in
            
            # Check if modal is present: //div[@role="dialog"]//div[@class='x1a2a7pz']
            try:
                # Wait longer for modal to fully load
                WebDriverWait(driver, 8).until(EC.presence_of_element_located((By.XPATH, "//div[@role='dialog']")))
                modal_dialog = driver.find_element(By.XPATH, "//div[@role='dialog']")
                # Try to find the main content container
                try:
                    parent_container = modal_dialog.find_element(By.XPATH, ".//div[@class='x1a2a7pz']")
                except:
                    parent_container = modal_dialog
                print(f"[{profile_id}] Modal dialog found. Processing modal.")
            except:
                print(f"[{profile_id}] Modal dialog not found (or timed out). Checking inline comments...")
                parent_container = post_element
            
            # 3. Scroll and Scan comments - wait for comments to load
            time.sleep(2)
            
            if modal_dialog:
                # Scroll down in modal to load more comments
                print(f"[{profile_id}] Finding scrollable element in modal...")
                try:
                    # User Identified Scroll Container: //div[@role="dialog"]//div[contains(@class, "xy5w88m")]
                    scroll_container = driver.find_element(By.XPATH, "//div[@role='dialog']//div[contains(@class, 'xy5w88m')]")
                    # Scroll multiple times to load comments
                    for scroll_attempt in range(3):
                        driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scroll_container)
                        time.sleep(1)
                    time.sleep(2)
                    # Page down
                    try:
                        scroll_container.click()
                        from selenium.webdriver.common.action_chains import ActionChains
                        ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
                        time.sleep(1)
                    except: pass
                except Exception as e:
                     # Fallback global scroll
                     try:
                        from selenium.webdriver.common.action_chains import ActionChains
                        for _ in range(3):
                            ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
                            time.sleep(0.5)
                     except: pass
            else:
                 # Inline scroll
                 try:
                    from selenium.webdriver.common.action_chains import ActionChains
                    for _ in range(2):
                        ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
                        time.sleep(0.5)
                 except: pass
            
            # Wait a bit more for comments to render
            time.sleep(2)
            
            # Try multiple strategies to find comments
            comment_items = []
            search_strategies = [
                # Strategy 1: ARIA label
                (".//div[contains(@aria-label, 'Comment') or contains(@aria-label, 'Bình luận') or contains(@aria-label, 'bình luận')]", "ARIA label"),
                # Strategy 2: Role article
                (".//div[@role='article']", "Role article"),
                # Strategy 3: Comments with user links and text
                (".//div[.//a[contains(@href, '/user/')] and .//div[@dir='auto']]", "User link + text"),
                # Strategy 4: Comments with Reply button
                (".//div[.//div[text()='Reply' or text()='Trả lời']]", "Has Reply button"),
                # Strategy 5: Generic comment structure with span lang
                (".//div[.//span[starts-with(@lang,'vi') or starts-with(@lang,'en')]]", "Has lang span"),
                # Strategy 6: Comments in ul/li structure
                (".//ul[.//li]//div[.//div[@dir='auto']]", "UL/LI structure"),
                # Strategy 7: Any div with dir=auto inside modal/article
                (".//div[@dir='auto']/ancestor::div[1]", "Dir auto ancestor"),
            ]
            
            for xpath, strategy_name in search_strategies:
                try:
                    found = parent_container.find_elements(By.XPATH, xpath)
                    if found:
                        comment_items = found
                        print(f"[{profile_id}] Found {len(comment_items)} comments using strategy: {strategy_name}")
                        break
                except Exception as e:
                    continue
            
            # If still no comments, try searching in the entire modal/dialog
            if not comment_items and modal_dialog:
                print(f"[{profile_id}] Trying broader search in entire modal...")
                try:
                    # Search in entire dialog
                    comment_items = driver.find_elements(By.XPATH, "//div[@role='dialog']//div[@role='article']")
                    if not comment_items:
                        comment_items = driver.find_elements(By.XPATH, "//div[@role='dialog']//div[.//div[@dir='auto']]")
                    if comment_items:
                        print(f"[{profile_id}] Found {len(comment_items)} comments using broader modal search")
                except:
                    pass
            
            print(f"[{profile_id}] Final result: Found {len(comment_items)} comment items.")
            
            # If no comments found, close modal and skip
            if len(comment_items) == 0:
                print(f"[{profile_id}] No comments found. Closing modal and skipping this post.")
                return 0, [], []
                if modal_dialog:
                    try:
                        close_btns = driver.find_elements(By.XPATH, "//div[@role='dialog']//div[@aria-label='Close' or @aria-label='Đóng']")
                        if close_btns:
                            close_btns[0].click()
                            time.sleep(1)
                        else:
                            # Fallback: press Escape
                            from selenium.webdriver.common.action_chains import ActionChains
                            ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                    except Exception as e:
                        print(f"[{profile_id}] Error closing modal: {e}")
                        # Fallback: press Escape
                        try:
                            from selenium.webdriver.common.action_chains import ActionChains
                            ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                        except:
                            pass
                return 0, [], []

            # Iterate - use index to re-find elements and avoid stale references
            for i in range(len(comment_items)):
                if replies_made >= limit: break
                
                try:
                    # Re-find comment items to avoid stale element reference
                    try:
                        # Re-find using the same strategies
                        current_items = []
                        if modal_dialog:
                            try:
                                modal_dialog = driver.find_element(By.XPATH, "//div[@role='dialog']")
                                try:
                                    container = modal_dialog.find_element(By.XPATH, ".//div[@class='x1a2a7pz']")
                                except:
                                    container = modal_dialog
                            except:
                                container = parent_container
                        else:
                            container = parent_container
                        
                        # Try the same strategies
                        for xpath, _ in search_strategies[:3]:  # Use first 3 strategies for speed
                            try:
                                found = container.find_elements(By.XPATH, xpath)
                                if found:
                                    current_items = found
                                    break
                            except:
                                continue
                        
                        if not current_items and modal_dialog:
                            # Fallback to broader search
                            try:
                                current_items = driver.find_elements(By.XPATH, "//div[@role='dialog']//div[@role='article']")
                            except:
                                pass
                        
                        if i >= len(current_items):
                            break
                        item = current_items[i]
                    except Exception as e:
                        print(f"[{profile_id}] Error re-finding comment item {i}: {e}")
                        continue
                    
                    # 4. Check Content
                    # User XPath: .//span[starts-with(@lang,"vi") or starts-with(@lang,"en")]
                    # Also include generic div text if lang not found?
                    try:
                        text_elements = item.find_elements(By.XPATH, ".//span[starts-with(@lang,'vi') or starts-with(@lang,'en')]")
                        
                        if not text_elements:
                            # Fallback to getting text of the commment body div
                            # usually a div with dir="auto" inside the item
                            text_elements = item.find_elements(By.XPATH, ".//div[@dir='auto']")
                        
                        if not text_elements: 
                             continue

                        # Get original comment text (not lowercased) for history
                        comment_text_original = text_elements[0].text
                        comment_text = comment_text_original.lower()
                        print(f"[{profile_id}] Checking comment text: {comment_text[:100]}...")  # Log first 100 chars
                    except Exception as e:
                        print(f"[{profile_id}] Error getting comment text: {e}")
                        continue
                    
                    # Check Keywords - nếu text có keyword thì reply luôn
                    matched_keyword = None
                    for k in keywords:
                        if k in comment_text:
                            matched_keyword = k
                            break
                    
                    if matched_keyword:
                        print(f"[{profile_id}] ✓ Found keyword '{matched_keyword}' in comment! Text: {comment_text[:100]}...")
                        
                        # --- USER DEDUPLICATION ---
                        # Attempt to find user ID link - improved extraction for various patterns
                        user_id = None
                        try:
                            # Look for any link with /user/ in href inside this item
                            # Pattern 1: Direct /user/123456
                            # Pattern 2: /groups/.../user/123456/ (user's specific pattern)
                            # Pattern 3: /user/123456/?__cft__=...
                            # Try multiple XPath strategies to find user links
                            user_links = []
                            
                            # Strategy 1: Direct a tag with /user/ in href
                            user_links.extend(item.find_elements(By.XPATH, ".//a[contains(@href, '/user/')]"))
                            
                            # Strategy 2: Look for links in the comment author area (usually near the top)
                            # Try to find the commenter's profile link
                            try:
                                author_links = item.find_elements(By.XPATH, ".//a[contains(@href, '/user/') or contains(@href, '/groups/') and contains(@href, '/user/')]")
                                user_links.extend(author_links)
                            except:
                                pass
                            
                            # Remove duplicates while preserving order
                            seen_hrefs = set()
                            unique_links = []
                            for link in user_links:
                                try:
                                    href = link.get_attribute("href")
                                    if href and href not in seen_hrefs:
                                        seen_hrefs.add(href)
                                        unique_links.append(link)
                                except:
                                    continue
                            
                            # Extract user ID from links
                            for link in unique_links:
                                href = link.get_attribute("href")
                                if href:
                                    # Regex to extract user ID from various patterns:
                                    # - /user/123456
                                    # - /groups/591054007361950/user/1674588802/
                                    # - /user/123456/?__cft__=...
                                    match = re.search(r'/user/(\d+)', href)
                                    if match:
                                        user_id = match.group(1)
                                        print(f"[{profile_id}] ✓ Extracted User ID: {user_id} from URL: {href[:100]}...")
                                        break
                        except Exception as e:
                            print(f"[{profile_id}] Error extracting user ID: {e}")
                            pass
                        
                        # Check if already replied to this user
                        if user_id:
                            if user_id in previously_replied_users or user_id in new_replied_users:
                                print(f"[{profile_id}] ⚠ Skipping User {user_id} (Already replied).")
                                continue
                        else:
                            print(f"[{profile_id}] ⚠ Warning: Could not extract User ID from comment. Proceeding anyway...")
                        
                        # 5. Click Reply - re-find item to avoid stale
                        try:
                            # Re-find reply button relative to current item
                            reply_btns = item.find_elements(By.XPATH, ".//div[text()='Reply']")
                            if not reply_btns:
                                 # Try Vietnamese just in case
                                 reply_btns = item.find_elements(By.XPATH, ".//div[text()='Trả lời']")
                            
                            if not reply_btns: 
                                print(f"[{profile_id}] Reply button not found.")
                                continue
                            
                            # Scroll item into view
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", reply_btns[0])
                            time.sleep(1)
                            reply_btns[0].click()
                            print(f"[{profile_id}] Clicked Reply.")
                            time.sleep(2) # Wait for input box to appear
                        except Exception as e:
                            print(f"[{profile_id}] Error clicking Reply button: {e}")
                            continue
                        
                        # 6. Find Input and Type - search in modal/container, not item (item might be stale)
                        try:
                            # Search for input in the modal/container context
                            if modal_dialog:
                                lexical_spans = driver.find_elements(By.XPATH, "//div[@role='dialog']//span[@data-lexical-text='true']")
                            else:
                                lexical_spans = parent_container.find_elements(By.XPATH, ".//span[@data-lexical-text='true']")
                            
                            target_input = None
                            
                            if len(lexical_spans) >= 2:
                                target_input = lexical_spans[1] # The second one
                            elif len(lexical_spans) == 1:
                                target_input = lexical_spans[0] # Fallback
                                
                            if target_input:
                                reply_text = random.choice(responses)
                                print(f"[{profile_id}] typing reply...")
                                
                                try:
                                    target_input.click()
                                except:
                                    driver.execute_script("arguments[0].click();", target_input)
                                
                                time.sleep(1)
                                
                                # Send keys to active element (the editor)
                                active_elem = driver.switch_to.active_element
                                try:
                                    active_elem.send_keys(" " + reply_text)
                                    time.sleep(0.5)
                                    active_elem.send_keys(Keys.ENTER)
                                    
                                    replies_made += 1
                                    if user_id:
                                        new_replied_users.append(user_id)
                                        print(f"[{profile_id}] ✓ Saved User ID {user_id} to replied list")
                                    else:
                                        print(f"[{profile_id}] ⚠ Warning: No User ID to save for this reply")
                                    
                                    # Save comment content for history
                                    comment_contents.append({
                                        'user_id': user_id or 'unknown',
                                        'comment_text': comment_text_original
                                    })
                                        
                                    print(f"[{profile_id}] ✓ Replied successfully: {reply_text}")
                                    time.sleep(random.uniform(3, 5))
                                except Exception as e:
                                    print(f"[{profile_id}] Error sending keys: {e}")
                            else:
                                print(f"[{profile_id}] Input span not found (found {len(lexical_spans)} spans)")
                        except Exception as e:
                            print(f"[{profile_id}] Error finding input: {e}")

                except Exception as e:
                    print(f"[{profile_id}] Error replying to comment {i}: {e}")
                    continue
            
            # Close modal after processing
            if modal_dialog:
                try:
                    print(f"[{profile_id}] Processing complete. Closing modal.")
                    close_btns = driver.find_elements(By.XPATH, "//div[@role='dialog']//div[@aria-label='Close' or @aria-label='Đóng']")
                    if close_btns:
                        close_btns[0].click()
                        time.sleep(1)
                    else:
                        # Fallback: press Escape
                        from selenium.webdriver.common.action_chains import ActionChains
                        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                        time.sleep(1)
                except Exception as e:
                    print(f"[{profile_id}] Error closing modal: {e}")
                    # Fallback: press Escape
                    try:
                        from selenium.webdriver.common.action_chains import ActionChains
                        ActionChains(driver).send_keys(Keys.ESCAPE).perform()
                        time.sleep(1)
                    except:
                        pass
                
        except Exception as e:
            print(f"Error in process_reply_comments: {e}")
            
        return replies_made, new_replied_users, comment_contents
