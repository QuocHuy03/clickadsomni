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

    def __init__(self, profile_id, api_key, group_url="https://www.facebook.com/groups/feed/", proxy=None, window_args=None):
        super().__init__()
        self.profile_id = profile_id
        self.api_key = api_key
        self.group_url = group_url
        self.proxy = proxy
        self.window_args = window_args
        self.is_running = True
        self.browser_manager = BrowserManager()
        self.gemini_bot = GeminiBot(api_key)
        self.processed_posts = set()

    def update_action(self, action_text):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.action_signal.emit(f"{action_text} ({timestamp})")

    def run(self):
        self.log_signal.emit(f"Worker {self.profile_id} started. Proxy: {self.proxy if self.proxy else 'Direct'}")
        self.status_signal.emit("Initializing...")
        self.update_action("Starting Browser")
        
        success, msg = self.browser_manager.start_browser(self.profile_id, proxy=self.proxy, window_args=self.window_args)
        if not success:
            self.log_signal.emit(f"Worker {self.profile_id} Failed: {msg}")
            self.status_signal.emit("Error")
            self.update_action("Failed to start")
            return

        self.status_signal.emit("Browser Open")
        time.sleep(5) 

        self.status_signal.emit("Navigating...")
        self.update_action("Going to Groups Feed")
        self.browser_manager.navigate_to_group(self.profile_id, self.group_url)
        
        no_activity_count = 0
        while self.is_running:
            try:
                self.status_signal.emit("Scrolling...")
                self.browser_manager.scroll_feed(self.profile_id, scrolls=1)
                
                self.status_signal.emit("Analyzing...")
                self.update_action("Reading Posts")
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
                    if analysis:
                        self.log_signal.emit(f"[{self.profile_id}] Target Found: {analysis}")
                        self.update_action(f"Generating Reply: {analysis}")
                        reply = self.gemini_bot.generate_reply(analysis, text)
                        
                        self.status_signal.emit("Commenting...")
                        self.log_signal.emit(f"[{self.profile_id}] Replying: {reply}")
                        
                        if self.browser_manager.comment_on_post(self.profile_id, post['element'], reply):
                            self.log_signal.emit(f"[{self.profile_id}] Commented Successfully.")
                            self.update_action("Commented successfully")
                            action_taken = True
                            
                            self.status_signal.emit("Waiting...")
                            time.sleep(random.uniform(5, 10)) 
                        else:
                            self.update_action("Failed to comment")
                    else:
                        pass
                
                if not action_taken:
                    no_activity_count += 1
                else:
                    no_activity_count = 0

                if no_activity_count > 5:
                    self.status_signal.emit("Searching...")
                    self.update_action("Scrolling for more content")
                
                self.status_signal.emit("Idle")
                time.sleep(random.uniform(2, 5))
                
            except Exception as e:
                self.log_signal.emit(f"Error in loop {self.profile_id}: {e}")
                self.status_signal.emit("Error")
                time.sleep(5)
        
        self.browser_manager.close_browser(self.profile_id)
        self.status_signal.emit("Stopped")
        self.update_action("Stopped")
        self.log_signal.emit(f"Worker {self.profile_id} stopped.")

    def stop(self):
        self.is_running = False
