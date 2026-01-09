from selenium import webdriver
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

    def process_reply_comments(self, profile_id, post_element, settings, previously_replied_users=None):
        """
        Special mode: Click 'View more answers', scan comments, check keywords, and reply.
        Returns: (replies_made_count, new_replied_user_ids_list)
        """
        import re 
        driver = self.drivers.get(profile_id)
        if not driver: return 0, []
        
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
        if previously_replied_users is None:
            previously_replied_users = set()

        # Clean inputs
        keywords = [k.strip().lower() for k in keywords if k.strip()]
        responses = [r.strip() for r in responses if r.strip()]
        
        if not keywords or not responses:
            print(f"[{profile_id}] No keywords or responses loaded.")
            return 0, []
            
        print(f"[{profile_id}] Search Keywords: {keywords}")

        try:
            # 1. Check for 'View more answers'
            # STRICT User XPath: .//span[text()='View more answers']
            # print(f"[{profile_id}] Checking for 'View more answers' button...")
            try:
                view_more_btns = post_element.find_elements(By.XPATH, ".//span[text()='View more answers']")
                if not view_more_btns:
                    # Silent return or low verbosity to avoid spam
                    return 0, []
                
                # Click it
                print(f"[{profile_id}] Found 'View more answers'. Clicking...")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", view_more_btns[0])
                time.sleep(1)
                view_more_btns[0].click()
                time.sleep(3) # Wait for modal to open
            except Exception as e:
                print(f"[{profile_id}] Error clicking View More: {e}")
                return 0, []
            
            # 2. Modal interaction
            # Check if modal is present: //div[@role="dialog"]//div[@class='x1a2a7pz']
            # print(f"[{profile_id}] Waiting for modal dialog...")
            try:
                WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.XPATH, "//div[@role='dialog']//div[@class='x1a2a7pz']")))
                modal_dialog = driver.find_element(By.XPATH, "//div[@role='dialog']//div[@class='x1a2a7pz']")
            except:
                print(f"[{profile_id}] Modal dialog not found.")
                return 0, []
            
            # 3. Scroll and Scan comments in modal
            time.sleep(2)
            
            # Scroll down to ensure comments render
            print(f"[{profile_id}] Finding scrollable element...")
            try:
                # User Identified Scroll Container: //div[@role="dialog"]//div[contains(@class, "xy5w88m")]
                scroll_container = driver.find_element(By.XPATH, "//div[@role='dialog']//div[contains(@class, 'xy5w88m')]")
                
                print(f"[{profile_id}] Scrolling container...")
                # Scroll the specific container
                driver.execute_script("arguments[0].scrollTop = arguments[0].scrollHeight", scroll_container)
                time.sleep(1)
                
                # Send PAGE_DOWN to the container primarily
                scroll_container.click() # Focus it first (might be risky if it clicks something, but usually safe on container)
                from selenium.webdriver.common.action_chains import ActionChains
                ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
                time.sleep(2)
            except Exception as e:
                print(f"[{profile_id}] Error scrolling specific container: {e}")
                # Fallback: try global page down
                try:
                    ActionChains(driver).send_keys(Keys.PAGE_DOWN).perform()
                except: pass
            
            # Use contains() as requested to match classes flexibly
            comment_items = modal_dialog.find_elements(By.XPATH, ".//div[contains(@class,'x18xomjl') and contains(@class,'xbcz3fp')]")
            print(f"[{profile_id}] Found {len(comment_items)} comment items in modal.")

            # Iterate
            for i, item in enumerate(comment_items):
                if replies_made >= limit: break
                
                try:
                    # 4. Check Content
                    # User XPath: .//span[starts-with(@lang,"vi") or starts-with(@lang,"en")]
                    text_elements = item.find_elements(By.XPATH, ".//span[starts-with(@lang,'vi') or starts-with(@lang,'en')]")
                    
                    if not text_elements: 
                        # print(f"[{profile_id}] Item {i}: No text element found matching XPath.")
                        continue
                    
                    comment_text = text_elements[0].text.lower()
                    # print(f"[{profile_id}] Item {i} text: '{comment_text[:30]}...'")
                    
                    # Check Keywords
                    if any(k in comment_text for k in keywords):
                        print(f"[{profile_id}] Found keyword match!")
                        
                        # --- USER DEDUPLICATION ---
                        # Attempt to find user ID link
                        user_id = None
                        try:
                            # Look for any link with /user/ in href inside this item
                            user_links = item.find_elements(By.XPATH, ".//a[contains(@href, '/user/')]")
                            for link in user_links:
                                href = link.get_attribute("href")
                                if href:
                                    match = re.search(r'/user/(\d+)', href)
                                    if match:
                                        user_id = match.group(1)
                                        break
                        except: pass
                        
                        if user_id:
                            if user_id in previously_replied_users or user_id in new_replied_users:
                                print(f"[{profile_id}] Skipping User {user_id} (Already replied).")
                                continue
                            # print(f"[{profile_id}] New User found: {user_id}")
                        else:
                            # If we can't find user ID, proceed safely? Or skip?
                            # Usually safer to proceed but log. 
                            # But if user wants strict strict, well..
                            pass
                        
                        # 5. Click Reply
                        # User XPath: .//div[text()='Reply']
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
                        
                        # 6. Find Input and Type
                        # User XPath: (.//span[@data-lexical-text="true"])[2] relative to the ITEM
                        
                        lexical_spans = item.find_elements(By.XPATH, ".//span[@data-lexical-text='true']")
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
                                    
                                print(f"[{profile_id}] Replied: {reply_text}")
                                time.sleep(random.uniform(3, 5))
                            except Exception as e:
                                print(f"[{profile_id}] Error sending keys: {e}")
                        else:
                            print(f"[{profile_id}] Input span not found (found {len(lexical_spans)} spans)")

                except Exception as e:
                    print(f"Error replying to comment {i}: {e}")
                    continue
            
            # Close modal (Escape)
            try:
                print(f"[{profile_id}] Processing complete. Closing modal.")
                from selenium.webdriver.common.action_chains import ActionChains
                ActionChains(driver).send_keys(Keys.ESCAPE).perform()
            except:
                pass
                
        except Exception as e:
            print(f"Error in process_reply_comments: {e}")
            
        return replies_made, new_replied_users
