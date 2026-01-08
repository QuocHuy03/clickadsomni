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

    def start_browser(self, profile_id, proxy=None, window_args=None):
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
            
            driver.get("https://www.facebook.com")
            return True, "Browser Started"
        except Exception as e:
            return False, str(e)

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
            time.sleep(random.uniform(3, 5))
            return True
        except:
            return False

    def scroll_feed(self, profile_id, scrolls=3):
        driver = self.drivers.get(profile_id)
        if not driver:
            return
        try:
            for _ in range(scrolls):
                driver.find_element(By.TAG_NAME, 'body').send_keys(Keys.END)
                time.sleep(random.uniform(2, 4))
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
