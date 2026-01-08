from PyQt5.QtCore import QThread, pyqtSignal
import time
import random
import datetime
from .browser_manager import BrowserManager
from .gemini_bot import GeminiBot

class AutomationWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str) # New signal for "Last Action" column

    def __init__(self, profile_id, api_key, group_list=None, fallback_comments=None, filtering_keywords=None, proxy=None, cookie=None, window_args=None):
        super().__init__()
        self.profile_id = profile_id
        self.api_key = api_key
        self.group_list = group_list if group_list else ["https://www.facebook.com/groups/feed/"]
        self.fallback_comments = fallback_comments if fallback_comments else []
        self.filtering_keywords = filtering_keywords if filtering_keywords else []
        self.proxy = proxy
        self.cookie = cookie
        self.window_args = window_args
        self.is_running = True
        self.browser_manager = BrowserManager()
        self.gemini_bot = GeminiBot(api_key)
        self.processed_posts = set()
    
    def update_action(self, action_text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.action_signal.emit(f"{action_text} ({timestamp})")
    
    # ... (rest of class)

    def interact_with_feed(self):
        # ... (setup)
        
        while self.is_running and loop_count < max_loops_per_group:
            loop_count += 1
            try:
                # ... (scroll)
                posts = self.browser_manager.get_visible_posts(self.profile_id)
                
                action_taken = False
                for post in posts:
                    if not self.is_running: break
                    
                    text = post['text']
                    post_hash = hash(text)
                    if post_hash in self.processed_posts:
                        continue
                    self.processed_posts.add(post_hash)

                    # Analyze
                    analysis = self.gemini_bot.analyze_content(text)
                    reply = None
                    
                    if analysis:
                        self.log_signal.emit(f"[{self.profile_id}] Target Found: {analysis}")
                        self.update_action(f"Generating Reply...")
                        reply = self.gemini_bot.generate_reply(analysis, text)
                    elif self.fallback_comments:
                         # Fallback Logic
                         self.log_signal.emit(f"[{self.profile_id}] AI ignored. Using fallback.")
                         reply = random.choice(self.fallback_comments)
                    
                    if reply:
                        self.status_signal.emit("Commenting...")
                        self.log_signal.emit(f"[{self.profile_id}] Replying: {reply}")
                        
                        if self.browser_manager.comment_on_post(self.profile_id, post['element'], reply):
                            self.log_signal.emit(f"[{self.profile_id}] Commented Successfully.")
                            self.update_action("Commented successfully")
                            action_taken = True
                            
                            self.status_signal.emit("Waiting...")
                            # Wait longer after commenting to act human
                            wait_time = random.uniform(30, 60)
                            self.update_action(f"Resting {int(wait_time)}s")
                            time.sleep(wait_time) 
                        else:
                            self.update_action("Failed to comment")
                    else:
                        # No analysis and no fallback (or empty fallback list)
                        time.sleep(random.uniform(2, 5)) 
                        pass
                
                if not action_taken:
                    no_activity_count += 1
                else:
                    no_activity_count = 0
                
                # Random delay between loops
                time.sleep(random.uniform(10, 20))

                if no_activity_count > 3: 
                    self.log_signal.emit(f"[{self.profile_id}] No targets found. Moving on.")
                    break
            except Exception as e:
                self.log_signal.emit(f"Worker Error: {e}")
                time.sleep(5)

    def run(self):
        self.log_signal.emit(f"Worker {self.profile_id} started. Proxy: {self.proxy if self.proxy else 'Direct'}")
        self.status_signal.emit("Initializing...")
        self.update_action("Starting Browser")
        
        success, msg = self.browser_manager.start_browser(
            self.profile_id, 
            proxy=self.proxy, 
            cookie=self.cookie,
            window_args=self.window_args
        )
        if not success:
            self.log_signal.emit(f"Worker {self.profile_id} Failed: {msg}")
            self.status_signal.emit("Error")
            self.update_action("Failed to start")
            return

        self.status_signal.emit("Browser Open")
        time.sleep(5) 

        # Loop through groups
        for group_url in self.group_list:
            if not self.is_running: break
            
            self.log_signal.emit(f"[{self.profile_id}] Processing Group: {group_url}")
            self.status_signal.emit("Navigating...")
            self.update_action(f"Go to {group_url[-20:]}...")
            
            if not self.browser_manager.navigate_to_group(self.profile_id, group_url):
                self.log_signal.emit(f"[{self.profile_id}] Failed to navigate.")
                continue

            # Auto-Join Check
            status = self.browser_manager.get_join_status(self.profile_id)
            if status == "not_joined":
                self.update_action("Joining Group...")
                self.log_signal.emit(f"[{self.profile_id}] Joining group...")
                if self.browser_manager.join_group(self.profile_id):
                    self.update_action("Joined. Waiting approval...")
                    time.sleep(5)
                else:
                    self.log_signal.emit(f"[{self.profile_id}] Failed to click Join.")
            elif status == "pending":
                self.update_action("Join Pending. Skipping.")
                continue
            
            # Now Interact with Feed
            self.interact_with_feed()
            
            # Random delay before next group
            time.sleep(random.uniform(10, 20))
        
        self.browser_manager.close_browser(self.profile_id)
        self.status_signal.emit("Stopped")
        self.update_action("Stopped")
        self.log_signal.emit(f"Worker {self.profile_id} stopped.")

    def interact_with_feed(self):
        no_activity_count = 0
        # Process a limited number of scrolls/posts per group to avoid getting stuck
        max_loops_per_group = 5 
        
        loop_count = 0
        while self.is_running and loop_count < max_loops_per_group:
            loop_count += 1
            try:
                self.status_signal.emit("Scrolling...")
                self.browser_manager.scroll_feed(self.profile_id, scrolls=1)
                
                self.status_signal.emit("Analyzing...")
                self.update_action("Reading Posts")
                posts = self.browser_manager.get_visible_posts(self.profile_id)
                
                self.log_signal.emit(f"[{self.profile_id}] Found {len(posts)} posts")
                
                action_taken = False
                for post in posts:
                    if not self.is_running: break
                    
                    text = post['text']
                    post_hash = hash(text)
                    if post_hash in self.processed_posts:
                        continue
                    self.processed_posts.add(post_hash)

                    # FILTERING
                    if self.filtering_keywords:
                         if not any(k in text.lower() for k in self.filtering_keywords):
                             self.log_signal.emit(f"[{self.profile_id}] Skipped: No Keyword")
                             continue

                    self.log_signal.emit(f"[{self.profile_id}] Analyzing post (len={len(text)})...")

                    # Analyze
                    analysis = self.gemini_bot.analyze_content(text)
                    reply = None
                    
                    if analysis:
                        self.log_signal.emit(f"[{self.profile_id}] Target Found: {analysis}")
                        self.update_action(f"Generating Reply...")
                        reply = self.gemini_bot.generate_reply(analysis, text)
                    elif self.fallback_comments:
                         # Fallback Logic
                         self.log_signal.emit(f"[{self.profile_id}] AI ignored. Using fallback.")
                         reply = random.choice(self.fallback_comments)
                    
                    if reply:
                        self.status_signal.emit("Commenting...")
                        self.log_signal.emit(f"[{self.profile_id}] Replying: {reply}")
                        
                        if self.browser_manager.comment_on_post(self.profile_id, post['element'], reply):
                            self.log_signal.emit(f"[{self.profile_id}] Commented Successfully.")
                            self.update_action("Commented successfully")
                            action_taken = True
                            
                            # Mark this post element as commented to prevent re-commenting
                            try:
                                driver = self.browser_manager.drivers.get(self.profile_id)
                                if driver:
                                    driver.execute_script("arguments[0].setAttribute('data-bot-commented', 'true');", post['element'])
                            except:
                                pass
                            
                            self.status_signal.emit("Waiting...")
                            # Wait longer after commenting to act human
                            wait_time = random.uniform(30, 60)
                            self.update_action(f"Resting {int(wait_time)}s")
                            time.sleep(wait_time) 
                        else:
                            self.update_action("Failed to comment")
                    else:
                        # No analysis and no fallback (or empty fallback list)
                        time.sleep(random.uniform(2, 5)) 
                        pass
                
                if not action_taken:
                    no_activity_count += 1
                    time.sleep(random.uniform(5, 10))
                else:
                    no_activity_count = 0
                
                # Random delay between loops
                time.sleep(random.uniform(10, 20))

                if no_activity_count > 3: # Move to next group earlier if nothing found
                    self.log_signal.emit(f"[{self.profile_id}] No targets found. Moving on.")
                    break
            except Exception as e:
                self.log_signal.emit(f"Worker Error: {e}")
                time.sleep(5)
        self.browser_manager.close_browser(self.profile_id)
        self.status_signal.emit("Stopped")
        self.update_action("Stopped")
        self.log_signal.emit(f"Worker {self.profile_id} stopped.")

    def stop(self):
        self.is_running = False
