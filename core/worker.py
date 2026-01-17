from PyQt5.QtCore import QThread, pyqtSignal
from selenium.common.exceptions import WebDriverException, InvalidSessionIdException, NoSuchWindowException
import time
import os
import random
import datetime
from .browser_manager import BrowserManager
import json
from threading import Lock

# Global lock for history file access
history_lock = Lock()

class AutomationWorker(QThread):
    log_signal = pyqtSignal(str)
    status_signal = pyqtSignal(str)
    action_signal = pyqtSignal(str) # New signal for "Last Action" column

    def __init__(self, profile_id, api_key, group_list=None, proxy=None, cookie=None, window_args=None, delay_range=None, daily_limit=20, posts_count=15, reply_settings=None):
        super().__init__()
        self.profile_id = profile_id
        self.api_key = api_key
        self.group_list = group_list if group_list else ["https://www.facebook.com/groups/feed/"]
        self.proxy = proxy
        self.cookie = cookie
        self.window_args = window_args
        self.delay_range = delay_range if delay_range else [30, 60]
        self.daily_limit = daily_limit # Total replies for this session
        self.posts_count = posts_count # Number of posts to collect
        self.reply_settings = reply_settings if reply_settings else {"enabled": False}
        
        # Performance/Limit tracking
        self.total_replies_made = 0
        self.limit_per_group = max(1, daily_limit // len(self.group_list)) if self.group_list else daily_limit

        self.is_running = True
        self.browser_manager = BrowserManager()
        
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

    def save_comment_history(self, comment_contents):
        """
        Thread-safe save of comment contents to history
        comment_contents: List of dicts with {'user_id': str, 'comment_text': str}
        """
        if not comment_contents: return
        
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
            
            # Initialize comments list if not exists
            if "comments" not in data[pid_str]:
                data[pid_str]["comments"] = []
            
            # Append new comment entries with timestamp
            for comment_data in comment_contents:
                entry = {
                    "timestamp": datetime.datetime.now().isoformat(),
                    "comment_text": comment_data.get("comment_text", ""),
                    "user_id": comment_data.get("user_id", "unknown")
                }
                data[pid_str]["comments"].append(entry)
            
            try:
                with open(self.history_file, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=4)
                self.history_data = data
            except Exception as e:
                print(f"Error saving comment history: {e}")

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
                if self.total_replies_made >= self.daily_limit:
                    self.log_signal.emit(f"[{self.profile_id}] Daily limit reached ({self.daily_limit}). Stopping.")
                    break
                
                # Optimized distribution: remaining quota divided by remaining groups
                current_group_limit = (self.daily_limit - self.total_replies_made + remaining_groups - 1) // remaining_groups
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
                self.log_signal.emit(f"Worker {self.profile_id} finished. Total replies: {self.total_replies_made}")
            else:
                 self.log_signal.emit(f"Worker {self.profile_id} stopped.")

    def interact_with_feed(self, group_quota):
        # 1. Collect Posts First
        self.status_signal.emit("Scrolling to collect posts...")
        self.update_action("Scanning Feed...")
        
        # Use posts_count from settings
        target_count = self.posts_count
        
        posts = self.browser_manager.collect_posts_batch(self.profile_id, min_count=target_count)
        self.log_signal.emit(f"[{self.profile_id}] Collected {len(posts)} posts for processing.")
        
        if not posts:
            self.log_signal.emit(f"[{self.profile_id}] No posts found.")
            return

        # 2. Scroll back to first post before processing
        if posts:
            self.log_signal.emit(f"[{self.profile_id}] Scrolling back to first post...")
            self.status_signal.emit("Scrolling to first post...")
            self.update_action("Returning to start...")
            first_post = posts[0]['element']
            self.browser_manager.scroll_to_first_post(self.profile_id, first_post)
            self.interruptible_sleep(2)  # Wait a bit after scrolling

        # 3. Process Sequentially
        group_comments_made = 0
        action_taken = False
        
        for i, post in enumerate(posts):
            if not self.is_running: break
            if group_comments_made >= group_quota or self.total_replies_made >= self.daily_limit:
                break
            
            # Refresh history cache
            self.history_data = self.load_history()

            # --- REPLY COMMENT MODE ONLY ---
            self.log_signal.emit(f"[{self.profile_id}] Processing Post {i+1}/{len(posts)} (Reply Mode)")
            
            previous_users = self.get_replied_users()
            
            replied_count, new_users, comment_contents = self.browser_manager.process_reply_comments(
                self.profile_id, 
                post['element'], 
                self.reply_settings,
                previously_replied_users=previous_users
            )
            
            if new_users:
                self.save_replied_users(new_users)
            
            # Save comment contents to history
            if comment_contents:
                self.save_comment_history(comment_contents)
            
            if replied_count > 0:
                self.total_replies_made += replied_count
                group_comments_made += replied_count
                self.update_action(f"Replied: {self.total_replies_made}/{self.daily_limit}")
                action_taken = True
                
                self.status_signal.emit("Waiting...")
                wait_time = random.uniform(self.delay_range[0], self.delay_range[1])
                self.interruptible_sleep(wait_time)
        
        if not action_taken:
            self.log_signal.emit(f"[{self.profile_id}] detailed scan finished with no actions in this batch.")

    def stop(self):
        self.is_running = False
