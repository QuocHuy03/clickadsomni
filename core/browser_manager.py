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
            # Check for "Joined" button or "Invite" button which implies joined
            # Desktop: aria-label="Joined" or text "Joined"
            # Mobile: text "Joined"
            
            # Simple text check first (fastest)
            page_source = driver.page_source.lower()
            
            # If we see "join group" button, likely not joined
            # Note: FB changes classes often, checking for specific button existence is safer
            
            # Try finding "Join Group" button
            try:
                # Desktop & Mobile variations
                join_btns = driver.find_elements(By.XPATH, "//div[@aria-label='Join group'] | //span[text()='Join group'] | //div[@aria-label='Join Group']")
                if join_btns:
                    return "not_joined"
            except:
                pass
                
            # Try finding "Joined" button
            try:
                joined_btns = driver.find_elements(By.XPATH, "//div[@aria-label='Joined'] | //span[text()='Joined'] | //div[@aria-label='Manage'] | //span[text()='Invite']")
                if joined_btns:
                    return "joined"
            except:
                pass

            # If uncertain, assume joined to avoid spamming join? Or not joined?
            # Safer to return unknown or check for "Answer questions" (Pending)
            if "answer questions" in page_source or "cancel request" in page_source:
                return "pending"
                
            # Default fallback
            return "joined" 
        except:
            return "unknown"

    def join_group(self, profile_id):
        driver = self.drivers.get(profile_id)
        if not driver: return False
        try:
            # specific click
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
                driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.END)
                time.sleep(random.uniform(3, 7)) # Random wait between scrolls
            
            # Additional small random scroll up/down to mimic human
            if random.random() > 0.7:
                 driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.PAGE_UP)
                 time.sleep(random.uniform(1, 3))
                 driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.PAGE_DOWN)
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
            # 1. Find the comment button or input area within the post element
            # This is simplified. Sometimes we need to click 'Comment' first.
            
            # Try to find generic input field visible in the viewport near the post
            # Or click "Comment" button
            try:
                comment_btn = post_element.find_element(By.XPATH, ".//div[@aria-label='Comment']")
                comment_btn.click()
                time.sleep(2)
            except:
                pass # Maybe input is already there

            # Input field
            active_elem = driver.switch_to.active_element
            active_elem.send_keys(comment_text)
            time.sleep(1)
            active_elem.send_keys(Keys.ENTER)
            time.sleep(random.uniform(2, 4))
            return True
        except Exception as e:
            print(f"Error commenting: {e}")
            return False
