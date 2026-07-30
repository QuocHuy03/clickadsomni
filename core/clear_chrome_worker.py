"""
clear_chrome_worker.py
Mở 1 profile qua OmniLogin API, xóa cookie/cache/localStorage/sessionStorage
rồi đóng lại. Chạy trong QThread riêng để không đứng UI.
"""

from PyQt5.QtCore import QThread, pyqtSignal
from .browser_manager import BrowserManager


class ClearChromeWorker(QThread):
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(str, bool)  # (profile_id, success)

    def __init__(self, profile_id, api_base_url, profile_name=None):
        super().__init__()
        self.profile_id = profile_id
        self.api_base_url = api_base_url.strip() if api_base_url else ""
        self.profile_name = profile_name or str(profile_id)
        self.browser_manager = BrowserManager()

    def log(self, msg):
        self.log_signal.emit(f"[{self.profile_name}] {msg}")

    def run(self):
        success = False
        try:
            self.log("Opening browser to clear Chrome data...")
            ok, msg = self.browser_manager.start_browser_via_api(
                self.profile_id, api_base_url=self.api_base_url
            )
            if not ok:
                self.log(f"Could not open browser: {msg}")
                self.finished_signal.emit(str(self.profile_id), False)
                return

            page = self.browser_manager.pages.get(self.profile_id)
            context = self.browser_manager.contexts.get(self.profile_id)
            if not page or not context:
                self.log("No page/context to clear.")
                self.finished_signal.emit(str(self.profile_id), False)
                return

            self.log("Clearing cookies...")
            try:
                context.clear_cookies()
            except Exception as e:
                self.log(f"Could not clear cookies: {e}")

            self.log("Clearing browser cache...")
            try:
                cdp = context.new_cdp_session(page)
                cdp.send("Network.clearBrowserCache")
                cdp.send("Network.clearBrowserCookies")
            except Exception as e:
                self.log(f"Could not clear cache via CDP: {e}")

            self.log("Clearing localStorage/sessionStorage...")
            try:
                page.goto("https://www.google.com", timeout=30000)
                page.evaluate("""
                    () => {
                        try { localStorage.clear(); } catch (e) {}
                        try { sessionStorage.clear(); } catch (e) {}
                    }
                """)
            except Exception as e:
                self.log(f"Could not clear storage: {e}")

            self.log("Chrome data cleared.")
            success = True
        except Exception as e:
            self.log(f"Error clearing Chrome: {e}")
        finally:
            try:
                self.browser_manager.close_browser(self.profile_id)
            except Exception:
                pass
            self.finished_signal.emit(str(self.profile_id), success)
