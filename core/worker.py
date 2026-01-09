from PyQt5.QtCore import QThread, pyqtSignal
from selenium.common.exceptions import WebDriverException, InvalidSessionIdException, NoSuchWindowException
import time
import os
import random
import datetime
from .browser_manager import BrowserManager
from .gemini_bot import GeminiBot
import json
from threading import Lock

# Global lock for history file access
history_lock = Lock()

class AutomationWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str) # New signal for "Last Action" column

    def __init__(self, profile_id, api_key, group_list=None, fallback_comments=None, filtering_keywords=None, proxy=None, cookie=None, window_args=None, delay_range=None, comment_limit=1, analyze_prompt=None, reply_prompt=None, daily_limit=20, reply_settings=None):
        super().__init__()
        self.profile_id = profile_id
        self.api_key = api_key
        self.group_list = group_list if group_list else ["https://www.facebook.com/groups/feed/"]
        self.fallback_comments = fallback_comments if fallback_comments else []
        self.filtering_keywords = filtering_keywords if filtering_keywords else []
        self.proxy = proxy
        self.cookie = cookie
        self.window_args = window_args
        self.delay_range = delay_range if delay_range else [30, 60]
        self.comment_limit = comment_limit # Comments per post
        self.daily_limit = daily_limit # Total comments for this session
        self.analyze_prompt = analyze_prompt
        self.reply_prompt = reply_prompt
        self.reply_settings = reply_settings if reply_settings else {"enabled": False}
        
        # Performance/Limit tracking
        self.total_comments_made = 0
        self.limit_per_group = max(1, daily_limit // len(self.group_list)) if self.group_list else daily_limit

        self.is_running = True
        self.browser_manager = BrowserManager()
        self.gemini_bot = GeminiBot(api_key)
        self.processed_posts = set()
        
        # History Setup
        self.history_file = os.path.join(os.getcwd(), 'history.json')
        self.history_data = self.load_history()

    def load_history(self):
        with history_lock:
            try:
                if os.path.exists(self.history_file):
                    with open(self.history_file, 'r', encoding='utf-8') as f:
                        return json.load(f)
            except Exception as e:
                self.log_signal.emit(f"Error loading history: {e}")
            return {}

    def save_history_entry(self, post_id, link):
        """
        Thread-safe update of history.json
        """
        with history_lock:
            # 1. Load latest state from DISK
            data = {}
            if os.path.exists(self.history_file):
                try:
                    with open(self.history_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except:
                    data = {}
            
            # 2. Update specific profile data
            pid_str = str(self.profile_id)
            if pid_str not in data:
                data[pid_str] = {}
            
            data[pid_str][post_id] = {
                "timestamp": datetime.datetime.now().isoformat(),
                "link": link
            }
            
            # 3. Write back
            try:
                with open(self.history_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=4)
                
                # Update local cache
                self.history_data = data
            except Exception as e:
                print(f"Error saving history: {e}")

    def get_replied_users(self):
        """
        Get set of previously replied user IDs from history
        """
        with history_lock:
            data = {}
            if os.path.exists(self.history_file):
                try:
                    with open(self.history_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except:
                    data = {}
            
            pid_str = str(self.profile_id)
            if pid_str in data:
                return set(data[pid_str].get("__replied_users__", []))
            return set()

    def save_replied_users(self, user_ids):
        """
        Thread-safe append of new user IDs to history
        """
        if not user_ids: return
        
        with history_lock:
            data = {}
            if os.path.exists(self.history_file):
                try:
                    with open(self.history_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                except:
                    data = {}
            
            pid_str = str(self.profile_id)
            if pid_str not in data:
                data[pid_str] = {}
            
            current_list = data[pid_str].get("__replied_users__", [])
            # Append unique
            updated_set = set(current_list)
            updated_set.update(user_ids)
            data[pid_str]["__replied_users__"] = list(updated_set)
            
            try:
                with open(self.history_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=4)
                self.history_data = data
            except Exception as e:
                print(f"Error saving replied users: {e}")

    # Deprecated
    def save_history(self):
        pass

    def update_action(self, action_text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.action_signal.emit(f"{action_text} ({timestamp})")

    def interruptible_sleep(self, seconds):
        """Sleeps in small increments to allow for immediate stop."""
        start_time = time.time()
        while self.is_running and (time.time() - start_time) < seconds:
            time.sleep(0.5)
    
    # --- Logic ---

    def run(self):
        try:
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
            self.interruptible_sleep(5) 

            # Loop through groups
            remaining_groups = len(self.group_list)
            for group_url in self.group_list:
                if not self.is_running: break
                if self.total_comments_made >= self.daily_limit:
                    self.log_signal.emit(f"[{self.profile_id}] Daily limit reached ({self.daily_limit}). Stopping.")
                    break
                
                # Optimized distribution: remaining quota divided by remaining groups
                current_group_limit = (self.daily_limit - self.total_comments_made + remaining_groups - 1) // remaining_groups
                self.log_signal.emit(f"[{self.profile_id}] Processing Group: {group_url} (Quota: {current_group_limit})")
                
                self.status_signal.emit("Navigating...")
                self.update_action(f"Go to {group_url[-20:]}...")
                
                if not self.browser_manager.navigate_to_group(self.profile_id, group_url):
                    self.log_signal.emit(f"[{self.profile_id}] Failed to navigate.")
                    remaining_groups -= 1
                    continue

                # Auto-Join Check
                status = self.browser_manager.get_join_status(self.profile_id)
                if status == "not_joined":
                    self.update_action("Joining Group...")
                    self.log_signal.emit(f"[{self.profile_id}] Joining group...")
                    if self.browser_manager.join_group(self.profile_id):
                        self.update_action("Joined. Waiting approval...")
                        self.interruptible_sleep(5)
                    else:
                        self.log_signal.emit(f"[{self.profile_id}] Failed to click Join.")
                elif status == "pending":
                    self.update_action("Join Pending. Skipping.")
                    remaining_groups -= 1
                    continue
                
                # Now Interact with Feed
                self.interact_with_feed(current_group_limit)
                
                remaining_groups -= 1
                if self.is_running:
                    # Random delay before next group
                    self.interruptible_sleep(random.uniform(10, 20))
        
        except (InvalidSessionIdException, NoSuchWindowException, WebDriverException) as e:
            self.log_signal.emit(f"[{self.profile_id}] Browser disconnected/closed: {e}")
            self.status_signal.emit("Disconnected")
            self.update_action("Browser Closed")
            self.is_running = False
        except Exception as e:
            self.log_signal.emit(f"Worker {self.profile_id} Fatal Error: {e}")
            self.status_signal.emit("Error")
            self.update_action("Crashed")
        finally:
            self.browser_manager.close_browser(self.profile_id)
            if self.is_running: # If not stopped by exception
                self.status_signal.emit("Stopped")
                self.update_action("Stopped")
                self.log_signal.emit(f"Worker {self.profile_id} finished. Total comments: {self.total_comments_made}")
            else:
                 self.log_signal.emit(f"Worker {self.profile_id} stopped.")

    def interact_with_feed(self, group_quota):
        no_activity_count = 0
        # Process a limited number of scrolls/posts per group to avoid getting stuck
        max_loops_per_group = 10 
        group_comments_made = 0
        
        loop_count = 0
        while self.is_running and loop_count < max_loops_per_group:
            if group_comments_made >= group_quota or self.total_comments_made >= self.daily_limit:
                break
                
            loop_count += 1
            try:
                self.status_signal.emit("Scrolling...")
                if not self.browser_manager.scroll_feed(self.profile_id, scrolls=1):
                    break
                
                self.status_signal.emit("Analyzing...")
                self.update_action("Reading Posts")
                posts = self.browser_manager.get_visible_posts(self.profile_id)
                
                self.log_signal.emit(f"[{self.profile_id}] Found {len(posts)} posts")
                
                # Refresh history cache to ensure we respect manual edits or other updates
                self.history_data = self.load_history()
                
                action_taken = False

                if self.reply_settings.get("enabled", False):
                    # --- REPLY COMMENT MODE ---
                    self.log_signal.emit(f"[{self.profile_id}] Mode: Reply to Comments")
                    for post in posts:
                        if not self.is_running: break
                        if group_comments_made >= group_quota or self.total_comments_made >= self.daily_limit:
                            break
                        
                        # Use browser_manager to handle the complex UI interaction
                        # Load previous replied users to avoid duplicates
                        previous_users = self.get_replied_users()
                        
                        replied_count, new_users = self.browser_manager.process_reply_comments(
                            self.profile_id, 
                            post['element'], 
                            self.reply_settings,
                            previously_replied_users=previous_users
                        )
                        
                        # Save new users to history
                        if new_users:
                            self.save_replied_users(new_users)
                        
                        if replied_count > 0:
                            self.total_comments_made += replied_count
                            group_comments_made += replied_count
                            self.update_action(f"Replied: {self.total_comments_made}/{self.daily_limit}")
                            action_taken = True
                            
                            self.status_signal.emit("Waiting...")
                            wait_time = random.uniform(self.delay_range[0], self.delay_range[1])
                            self.interruptible_sleep(wait_time)
                else:
                    # --- STANDARD COMMENT POST MODE ---
                    for post in posts:
                        if not self.is_running: break
                        if group_comments_made >= group_quota or self.total_comments_made >= self.daily_limit:
                            break
                        
                        text = post['text']
                        # New: Check history based on ID if available
                        post_id = post.get('id')
                        if post_id:
                            if str(self.profile_id) in self.history_data:
                                if post_id in self.history_data[str(self.profile_id)]:
                                    self.log_signal.emit(f"[{self.profile_id}] Skipped (Already Commented): {post_id}")
                                    continue
                        
                        # Fallback hash check for session-based dupe prevention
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
                        analysis = self.gemini_bot.analyze_content(text, custom_prompt=self.analyze_prompt)
                        reply = None
                        
                        if analysis:
                            self.log_signal.emit(f"[{self.profile_id}] Target Found: {analysis}")
                            self.update_action(f"Generating Reply...")
                            reply = self.gemini_bot.generate_reply(analysis, text, custom_prompt=self.reply_prompt)
                        elif self.fallback_comments:
                             # Fallback Logic
                             self.log_signal.emit(f"[{self.profile_id}] AI ignored. Using fallback.")
                             reply = random.choice(self.fallback_comments)
                        
                        if reply:
                            for comment_idx in range(self.comment_limit):
                                if not self.is_running: break
                                if self.total_comments_made >= self.daily_limit:
                                    break
                                
                                self.status_signal.emit(f"Commenting {comment_idx + 1}/{self.comment_limit}...")
                                self.log_signal.emit(f"[{self.profile_id}] Replying: {reply}")
                                
                                if self.browser_manager.comment_on_post(self.profile_id, post['element'], reply):
                                    self.log_signal.emit(f"[{self.profile_id}] Commented Successfully.")
                                    self.total_comments_made += 1
                                    group_comments_made += 1
                                    self.update_action(f"Comments: {self.total_comments_made}/{self.daily_limit}")
                                    action_taken = True
                                    
                                    # Mark this post element as commented to prevent re-commenting
                                    try:
                                        driver = self.browser_manager.drivers.get(self.profile_id)
                                        if driver:
                                            driver.execute_script("arguments[0].setAttribute('data-bot-commented', 'true');", post['element'])
                                    except:
                                        pass
                                    
                                    # SAVE TO HISTORY
                                    if post_id:
                                        self.save_history_entry(post_id, post.get('link', ''))
                                    
                                    # Wait before next comment or next post
                                    self.status_signal.emit("Waiting...")
                                    wait_time = random.uniform(self.delay_range[0], self.delay_range[1])
                                    self.update_action(f"Resting {int(wait_time)}s")
                                    self.interruptible_sleep(wait_time)
                                    
                                    # If we need more than 1 reply, generate a new one if it's AI? 
                                    if self.comment_limit > 1 and comment_idx < self.comment_limit - 1:
                                        if analysis:
                                            reply = self.gemini_bot.generate_reply(analysis, text, custom_prompt=self.reply_prompt)
                                        elif self.fallback_comments:
                                            reply = random.choice(self.fallback_comments)
                                else:
                                    self.update_action("Failed to comment")
                                    break # Stop trying on this post if one fails
                        else:
                            # No analysis and no fallback (or empty fallback list)
                            self.interruptible_sleep(random.uniform(2, 5)) 
                            pass
                
                if not action_taken:
                    no_activity_count += 1
                    self.interruptible_sleep(random.uniform(5, 10))
                else:
                    no_activity_count = 0
                
                # Random delay between loops
                self.interruptible_sleep(random.uniform(10, 20))

                if no_activity_count > 3: # Move to next group earlier if nothing found
                    self.log_signal.emit(f"[{self.profile_id}] No targets found. Moving on.")
                    break
            except (InvalidSessionIdException, NoSuchWindowException, WebDriverException) as e:
                # Re-raise to be caught in run()
                raise e
            except Exception as e:
                self.log_signal.emit(f"Worker Error: {e}")
                self.interruptible_sleep(5)

    def stop(self):
        self.is_running = False
