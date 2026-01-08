from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
import time
import os
import random

import math

class BrowserManager:
    def __init__(self):
        self.drivers = {}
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
        # options.add_argument("--start-maximized") # Handle size manually
        
        if proxy:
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
            driver = webdriver.Chrome(options=options)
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
            for _ in range(scrolls):
                # Smooth scroll with smaller increments
                scroll_amount = random.randint(300, 600)  # Pixels to scroll
                num_steps = random.randint(3, 6)  # Number of small scrolls
                
                for step in range(num_steps):
                    driver.execute_script(f"window.scrollBy(0, {scroll_amount // num_steps});")
                    time.sleep(random.uniform(0.2, 0.5))  # Small pause between steps
                
                # Random pause between full scrolls
                time.sleep(random.uniform(1.5, 3.0))
            
            # Occasional random scroll back up (human-like)
            if random.random() > 0.7:
                scroll_back = random.randint(100, 300)
                driver.execute_script(f"window.scrollBy(0, -{scroll_back});")
                time.sleep(random.uniform(0.5, 1.5))
        except:
            pass

    def get_visible_posts(self, profile_id):
        """
        Scrapes visible posts. Returns a list of dicts: {'text': str, 'element': WebElement}
        Note: Selectors are fragile and need update if FB changes.
        """
        driver = self.drivers.get(profile_id)
        if not driver:
            return []
        
        posts_data = []
        try:
            # Common container selector for posts (feeds)
            # This is a generic approach; specific class names change often.
            # We look for elements that contain text.
            articles = driver.find_elements(By.XPATH, "//div[@role='article']")
            
            for art in articles:
                try:
                    text_content = art.text
                    if len(text_content) > 50: # Filter short/empty ones
                        posts_data.append({'text': text_content, 'element': art})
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
            
            # 2. Find the input area. User provided XPath: //div[@data-lexical-editor="true"]
            # We search relative to the post_element.
            from selenium.webdriver.common.action_chains import ActionChains
            
            # Check for immediate editor (already open?)
            editors = post_element.find_elements(By.XPATH, ".//div[@role='textbox']") # Broad, includes lexical
            
            if not editors:
                # Try clicking "Comment" button to open it
                # XPath for Comment button (Text or Aria Label)
                try:
                    btns = post_element.find_elements(By.XPATH, ".//div[@aria-label='Comment'] | .//span[text()='Comment']")
                    if btns:
                        # Scroll button to view
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", btns[0])
                        time.sleep(1)
                        btns[0].click()
                        time.sleep(2) # Wait for editor to appear
                except:
                    pass
                
                # Search again for editor
                editors = post_element.find_elements(By.XPATH, ".//div[@role='textbox']")

            if editors:
                editor = editors[0]
                # Scroll editor to view
                driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", editor)
                time.sleep(1)
                
                # Click to focus
                editor.click()
                time.sleep(1)
                
                # Type comment
                actions = ActionChains(driver)
                actions.move_to_element(editor).click().send_keys(comment_text).perform()
                time.sleep(1)
                actions.send_keys(Keys.ENTER).perform()
                
                time.sleep(random.uniform(2, 4))
                return True
            else:
                print(f"[{profile_id}] Could not find comment editor.")
                return False

        except Exception as e:
            print(f"Error commenting: {e}")
            return False
