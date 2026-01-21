from selenium import webdriver
import requests
import json
import shutil
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import os
import random

import math

from .proxy_bridge import ProxyBridge

class BrowserManager:
    MOBILE_USER_AGENTS = [
        # iOS
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 15_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.5 Mobile/15E148 Safari/604.1",
        # Android
        "Mozilla/5.0 (Linux; Android 13; SM-S908B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 13; SM-A536B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Mobile Safari/537.36",
        # New from User
        "Mozilla/5.0 (Windows Phone 10.0; Android 4.2.1; Microsoft; Lumia 640 XL LTE) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/42.0.2311.135 Mobile Safari/537.36 Edge/12.10166",
        "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Mobile Safari/537.36"
    ]

    def __init__(self):
        self.drivers = {}
        self.proxies = {} # map profile_id -> ProxyBridge instance
        # Adjust profile path to be relative to the running script (root) or absolute
        self.base_profile_dir = os.path.join(os.getcwd(), 'profiles')
        self.go_browser_dir = os.path.join(os.getcwd(), 'go-browser')
        self.profiles_individual_dir = os.path.join(os.getcwd(), 'profiles_individual')
        self.zero_profile_path = os.path.join(self.go_browser_dir, 'zero_profile')
        self.chrome_exe_path = os.path.join(self.go_browser_dir, 'chrome.exe')
        
        if not os.path.exists(self.base_profile_dir):
            os.makedirs(self.base_profile_dir)

    def fetch_ip_info(self, proxy=None):
        """Fetch IP info (timezone, geo) using specific proxy."""
        try:
            proxies = {}
            if proxy:
                proxies = {'http': f'http://{proxy}', 'https': f'http://{proxy}'}
            
            # Using http://ip-api.com/json (non-SSL often easier with proxies, or use ipapi.co)
            # ip-api.com returns 'timezone', 'lat', 'lon'
            resp = requests.get("http://ip-api.com/json", proxies=proxies, timeout=10)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"Error fetching IP info: {e}")
        return None

    def get_fingerprint(self, profile_id):
        """Load consistent fingerprint from profiles_individual."""
        try:
            if not os.path.exists(self.profiles_individual_dir):
                return None
            
            files = [f for f in os.listdir(self.profiles_individual_dir) if f.endswith('.json')]
            if not files:
                return None
                
            files.sort() # Ensure deterministic order
            
            # Select file based on profile_id (numeric part)
            # Ensure profile_id is int-convertible, else hash it
            try:
                idx = int(profile_id)
            except:
                idx = hash(str(profile_id))
            
            selected_file = files[abs(idx) % len(files)]
            path = os.path.join(self.profiles_individual_dir, selected_file)
            
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                
            # Parse JSON
            data = json.loads(content)
            
            # If JSON doesn't have 'gologin' key at root, wrap the entire data in it
            if 'gologin' not in data:
                print(f"[{profile_id}] Fingerprint loaded from {selected_file}, wrapping in gologin structure")
                return {'gologin': data}
            else:
                return data
        except Exception as e:
            print(f"[{profile_id}] Error loading fingerprint: {e}")
            return None

    def prepare_profile(self, profile_id, proxy=None, user_agent=None, timezone_id=None, lat=None, lon=None, fingerprint_data=None):
        """Copy zero_profile and inject preferences."""
        profile_path = os.path.join(self.base_profile_dir, f'profile_{profile_id}')
        
        # 1. Copy zero_profile if not exists (or could overwrite if we want fresh every time)
        # For this refactor, let's ensure it exists. If specific cleanup needed, can do later.
        if not os.path.exists(profile_path):
            if os.path.exists(self.zero_profile_path):
                print(f"[{profile_id}] Copying zero_profile...")
                shutil.copytree(self.zero_profile_path, profile_path)
            else:
                print(f"[{profile_id}] Error: zero_profile not found at {self.zero_profile_path}")
                os.makedirs(profile_path) # Fallback

        # 2. Modify Preferences
        prefs_file = os.path.join(profile_path, 'Default', 'Preferences')
        if not os.path.exists(prefs_file):
            # Try just 'Preferences' if Default doesn't exist yet (rare for zero_profile)
            pass
        
        try:
            if os.path.exists(prefs_file):
                with open(prefs_file, 'r', encoding='utf-8') as f:
                    prefs = json.load(f)
            else:
                prefs = {}
            
            # Ensure keys
            if 'gologin' not in prefs: prefs['gologin'] = {}
            
            # --- INJECT FULL FINGERPRINT DATA ---
            if fingerprint_data and 'gologin' in fingerprint_data:
                # Merge logic: We want to overwrite prefs['gologin'] with fingerprint_data['gologin']
                # But we should be careful not to lose anything critical if it exists and isn't in fingerprint (unlikely for gologin)
                # For now, let's update.
                prefs['gologin'].update(fingerprint_data['gologin'])
            
            # Inject Proxy
            if proxy:
                # Go-Browser format often accepts "server": "http://user:pass@host:port" for gologin.proxy
                # Our proxy input is "host:port" or "host:port:user:pass"
                # Need to parse and format
                parts = proxy.split(':')
                formatted_proxy = ""
                if len(parts) == 2:
                    formatted_proxy = f"http://{proxy}"
                elif len(parts) == 4:
                    formatted_proxy = f"http://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}"
                
                if formatted_proxy:
                    prefs['gologin']['proxy'] = {
                        "mode": "fixed_servers",
                        "server": formatted_proxy
                    }
                    # Also set standard proxy (optional, but Go-Browser uses gologin.proxy)
                    # prefs['proxy'] = {"mode": "fixed_servers", "server": formatted_proxy} # Careful with auth here
            
            # Inject Timezone
            if timezone_id:
                prefs['gologin']['timezone'] = {"id": timezone_id, "fill_on_start": True}
                
            # Inject Geo
            if lat is not None and lon is not None:
                prefs['gologin']['geoLocation'] = {
                     "latitude": lat, "longitude": lon, "accuracy": 100, "mode": "manual"
                }

            # Inject UA (Override if provided specifically, otherwise let fingerprint stand)
            if user_agent:
                 prefs['gologin']['userAgent'] = user_agent
            
            # Save
            with open(prefs_file, 'w', encoding='utf-8') as f:
                json.dump(prefs, f, indent=2)
                
            return True
        except Exception as e:
            print(f"[{profile_id}] Error preparing profile prefs: {e}")
            return False

    def start_browser(self, profile_id, proxy=None, cookie=None, window_args=None):
        """
        Starts a chrome browser instance with a distinct user profile.
        window_args: dict {'width': int, 'height': int, 'scale': float, 'total': int}
        """
        if profile_id in self.drivers:
            return True, "Already Running"

        # 1. Fetch IP Info (for Timezone/Geo injection)
        print(f"[{profile_id}] Fetching IP Info...")
        ip_info = self.fetch_ip_info(proxy)
        timezone = ip_info.get('timezone') if ip_info else None
        lat = ip_info.get('lat') if ip_info else None
        lon = ip_info.get('lon') if ip_info else None
        
        # 2. Key Step: Load Individual Fingerprint
        selected_ua = None
        is_mobile = False
        scale = 1.0
        
        if window_args:
             scale = window_args.get('scale', 1.0)
             is_mobile = window_args.get('is_mobile', False)
        
        # Load Fingerprint from file and use its UA
        fingerprint = self.get_fingerprint(profile_id)
        if fingerprint and 'gologin' in fingerprint:
            # Always use the UA from the fingerprint JSON file
            selected_ua = fingerprint['gologin'].get('userAgent')
            if not selected_ua:
                 selected_ua = fingerprint['gologin'].get('navigator', {}).get('userAgent')
            
            if selected_ua:
                print(f"[{profile_id}] Using Fingerprint UA: {selected_ua}")
            
            # Check for resolution in fingerprint (if present in gologin section)
            # In the sample, it was screenWidth/screenHeight at root['gologin']
            try:
                w = fingerprint['gologin'].get('screenWidth')
                h = fingerprint['gologin'].get('screenHeight')
                
                if w and h:
                    if window_args is None: window_args = {}
                    # Only override if not set by window_args logic (optional, but requested to use params)
                    # We'll trust user table/MainWindow settings for window SIZE (view), 
                    # but maybe we should match it? 
                    # User usually sets window size in UI for *viewing*. The *fingerprint* resolution is implicit.
                    pass 
            except:
                pass

        # 3. Prepare Profile (Copy & Inject)
        # Pass fingerprint data to be injected into Preferences
        self.prepare_profile(profile_id, proxy, selected_ua, timezone, lat, lon, fingerprint_data=fingerprint)

        # 4. Launch Options
        options = webdriver.ChromeOptions()
        options.binary_location = self.chrome_exe_path
        
        profile_path = os.path.join(self.base_profile_dir, f'profile_{profile_id}')
        options.add_argument(f"user-data-dir={profile_path}")
        
        # Go-Browser specific flags
        options.add_argument("--restore-last-session")
        options.add_argument("--font-masking-mode=2")
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
        options.add_argument("--disable-infobars")
        options.add_argument("--disable-notifications")
        
        if timezone:
             options.add_argument(f"--timezone={timezone}")

        if scale != 1.0:
             options.add_argument(f"--force-device-scale-factor={scale}")

        if is_mobile and selected_ua:
            # For Go-Browser/Chrome, simply setting UA might be enough if passed in prefs,
            # but for mobile view dimensions we still need mobileEmulation or similar?
            # Go-Browser usually handles UA via prefs, but metrics might need flag or CDP.
            # Let's keep mobileEmulation for Metrics (Resolution)
            mobile_emulation = {
                "deviceMetrics": { "width": 412, "height": 915, "pixelRatio": 3.0 },
                "userAgent": selected_ua # Redundant if in prefs but safe
            }
            options.add_experimental_option("mobileEmulation", mobile_emulation)

        # Anti-detect measures (Standard)
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)

        try:
            # We don't need 'webdriver_manager' since we use specific binary
            # We just need a driver compatible with the binary version.
            # Usually standard chromedriver works if version matches.
            # Only issue: if chrome.exe is very modified/old.
            # Assuming widely compatible or user has chromedriver in path?
            # Actually Go-Browser usually comes with its own chromedriver or works with standard.
            # Let's try standard.
            
            driver = webdriver.Chrome(options=options)
            self.drivers[profile_id] = driver
            
            # Hide webdriver property (just in case)
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": """
                    Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                    })
                """
            })
            
            # Clear browsing data for fresh start
            try:
                print(f"[{profile_id}] Clearing browsing data...")
                driver.execute_cdp_cmd("Network.clearBrowserCache", {})
                driver.execute_cdp_cmd("Network.clearBrowserCookies", {})
                # Clear storage data
                driver.execute_cdp_cmd("Storage.clearDataForOrigin", {
                    "origin": "*",
                    "storageTypes": "all"
                })
                print(f"[{profile_id}] Browsing data cleared.")
            except Exception as e:
                print(f"[{profile_id}] Could not clear browsing data: {e}")
            
            # Close all old tabs and open fresh new tab
            try:
                print(f"[{profile_id}] Closing old tabs...")
                # Get all window handles
                all_handles = driver.window_handles
                
                # If there are multiple tabs, close all except the first one
                if len(all_handles) > 1:
                    for handle in all_handles[1:]:
                        driver.switch_to.window(handle)
                        driver.close()
                    # Switch back to the first tab
                    driver.switch_to.window(all_handles[0])
                
                # Navigate to blank page to clear any content
                driver.get("about:blank")
                print(f"[{profile_id}] Old tabs closed, ready for fresh start.")
            except Exception as e:
                print(f"[{profile_id}] Could not close old tabs: {e}")
            
            # Position Window
            if window_args:
                self.position_window(driver, int(profile_id), window_args)
            
            # Cookie Injection
            if cookie:
                try:
                    # Injects cookies if possible
                    if self.inject_cookies(driver, cookie):
                        driver.refresh()
                except Exception as e:
                    print(f"Cookie injection error: {e}")

            return True, "Browser Started"
        except Exception as e:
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

    def get_visible_posts(self, profile_id):
        """
        Scrapes visible posts. Returns a list of dicts: {'text': str, 'element': WebElement, 'id': str}
        """
        driver = self.drivers.get(profile_id)
        if not driver:
            return []
        
        posts_data = []
        try:
            # User-provided XPath for post containers
            post_containers = driver.find_elements(By.XPATH, "//div[@role='article' or @role='feed']//div[@class='x1n2onr6 x1ja2u2z']")
            
            import re
            
            for container in post_containers:
                try:
                    # Skip if already commented by bot (DOM check)
                    if container.get_attribute('data-bot-commented') == 'true':
                        continue
                    
                    text_content = container.text
                    if len(text_content) > 50: # Filter short/empty ones
                        
                        # Extract Post ID
                        post_id = None
                        try:
                            # User-suggested XPath logic: find the timestamp/link that contains 'posts' or similar
                            # We search for ANY link that looks like a permalink within this container
                            # Prioritize user's 'posts' keyword
                            links = container.find_elements(By.XPATH, ".//a[contains(@href, '/posts/') or contains(@href, '/permalink/') or contains(@href, '/videos/') or contains(@href, 'fbid=')]")
                            
                            valid_link = None
                            for link in links:
                                href = link.get_attribute('href')
                                if href and ('facebook.com' in href or 'fb.com' in href):
                                    valid_link = href
                                    break
                            
                            if valid_link:
                                # Regex to extract ID
                                # Matches: /posts/12345, /permalink/12345, fbid=12345
                                match = re.search(r'(?:posts/|permalink/|fbid=|videos/)(\d+)', valid_link)
                                if match:
                                    post_id = match.group(1)
                        except Exception as e:
                            print(f"ID extraction error: {e}")

                        posts_data.append({'text': text_content, 'element': container, 'id': post_id, 'link': valid_link})
                except:
                    continue
        except Exception as e:
            print(f"Error getting posts: {e}")
            
        return posts_data

    def comment_on_post(self, profile_id, post_element, comment_text):
        driver = self.drivers.get(profile_id)
        if not driver:
            return False
            
        try:
            # 1. Scroll current post to view center to ensure visibility
            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", post_element)
            time.sleep(2)
            
            # 2. Find the input area.
            # We search relative to the post_element first, then check global dialogs.
            from selenium.webdriver.common.action_chains import ActionChains
            
            # XPaths for inline editors
            editor_xpaths = [
                ".//div[@role='textbox']",
                ".//div[@data-lexical-editor='true']",
                ".//div[@contenteditable='true']",
            ]
            
            editors = []
            for xpath in editor_xpaths:
                editors = post_element.find_elements(By.XPATH, xpath)
                if editors:
                    break
            
            if not editors:
                # Try clicking Comment button
                btn_xpaths = [
                    ".//div[@aria-label='Comment']",
                    ".//span[text()='Comment']",
                    ".//span[contains(text(), 'Bình luận')]",
                     ".//div[@aria-label='Bình luận']",
                ]
                
                clicked = False
                for btn_xpath in btn_xpaths:
                    try:
                        btns = post_element.find_elements(By.XPATH, btn_xpath)
                        if btns:
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", btns[0])
                            time.sleep(0.5)
                            try:
                                btns[0].click()
                            except:
                                driver.execute_script("arguments[0].click();", btns[0])
                            time.sleep(2)
                            clicked = True
                            break
                    except:
                        continue
                
                # Search again after click - INLINE
                for xpath in editor_xpaths:
                    editors = post_element.find_elements(By.XPATH, xpath)
                    if editors:
                        break
                
                # If still not found, search GLOBAL DIALOG
                if not editors:
                    dialog_xpaths = [
                        "//div[@role='dialog']//div[@role='textbox']",
                        "//div[@role='dialog']//div[@data-lexical-editor='true']",
                        "//div[@role='dialog']//div[@contenteditable='true']"
                    ]
                    for d_xpath in dialog_xpaths:
                        editors = driver.find_elements(By.XPATH, d_xpath)
                        if editors:
                            # Filter for visible ones
                            editors = [e for e in editors if e.is_displayed()]
                        if editors:
                            break

            if editors:
                editor = editors[0]
                
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", editor)
                    time.sleep(1)
                except Exception as e:
                    pass
                
                try:
                    driver.execute_script("arguments[0].click(); arguments[0].focus();", editor)
                    time.sleep(1)
                except Exception as e:
                    try:
                        editor.click()
                    except:
                        pass
                
                try:
                    editor.send_keys(comment_text)
                    time.sleep(1)
                except Exception as e:
                    # Try ActionChains as fallback
                    try:
                        actions = ActionChains(driver)
                        actions.send_keys(comment_text).perform()
                    except Exception as e2:
                        return False
                
                try:
                    editor.send_keys(Keys.ENTER)
                    time.sleep(1)
                except Exception as e:
                    try:
                        actions = ActionChains(driver)
                        actions.send_keys(Keys.ENTER).perform()
                    except Exception as e2:
                        return False
                
                time.sleep(random.uniform(2, 4))
                return True
            else:
                print(f"[{profile_id}] Could not find comment editor.")
                return False

        except Exception as e:
            print(f"Error commenting: {e}")
            return False
