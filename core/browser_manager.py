"""
browser_manager.py
Quản lý browser qua external API (GoLogin / AdsPower local API v.v.)
Kết nối Playwright qua CDP sau khi API mở browser.
GoLogin fingerprint / zero_profile / proxy injection đã được XÓA hoàn toàn
vì browser API xử lý tất cả.
"""

from playwright.sync_api import sync_playwright
import time


class BrowserManager:

    def __init__(self):
        self.playwrights = {}    # thread_id -> playwright instance
        self.browsers = {}       # profile_id -> Browser
        self.pages = {}          # profile_id -> Page
        self.contexts = {}       # profile_id -> BrowserContext
        self._api_profiles = {}  # profile_id -> api_base_url

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_playwright(self):
        """Get or create playwright instance for current thread."""
        import threading
        thread_id = threading.current_thread().ident
        if thread_id not in self.playwrights:
            self.playwrights[thread_id] = sync_playwright().start()
        return self.playwrights[thread_id]

    def log(self, msg):
        print(msg)

    # ------------------------------------------------------------------
    # API-based browser management
    # ------------------------------------------------------------------

    def start_browser_via_api(self, profile_id, api_base_url: str, scale=None) -> tuple:
        """
        Mở browser bằng cách gọi GET /open?profile_id=<id>,
        sau đó connect Playwright qua CDP vào remote_debug_address.
        Proxy do OmniLogin quản lý sẵn trên từng profile.

        Returns:
            (True, "Browser Started via API") hoặc (False, error_message)
        """
        if profile_id in self.pages:
            return True, "Already Running"

        try:
            from .api_browser_client import ApiBrowserClient
            client = ApiBrowserClient(api_base_url)

            self.log(f"[{profile_id}] Calling API /open ...")
            result = client.open_browser(profile_id, scale=scale)

            remote_debug_address = result.get("remote_debug_address", "")
            ws_url = result.get("web_socket_debugger_url", "")

            if not remote_debug_address and not ws_url:
                return False, f"API /open did not return a debug address: {result}"

            cdp_endpoint = ws_url if ws_url else f"http://{remote_debug_address}"
            self.log(f"[{profile_id}] Connecting via CDP: {cdp_endpoint}")

            playwright = self._get_playwright()
            browser = playwright.chromium.connect_over_cdp(cdp_endpoint)

            contexts = browser.contexts
            context = contexts[0] if contexts else browser.new_context()

            pages = context.pages
            page = pages[0] if pages else context.new_page()

            # Đóng các tab thừa
            for i, p in enumerate(pages):
                if i > 0:
                    try:
                        p.close()
                    except:
                        pass

            self.contexts[profile_id] = context
            self.pages[profile_id] = page
            self.browsers[profile_id] = browser

            # Anti-detection (best-effort)
            try:
                page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            except:
                pass

            self._api_profiles[profile_id] = api_base_url

            self.log(f"[{profile_id}] Browser connected via API successfully")
            return True, "Browser Started via API"

        except Exception as e:
            msg = str(e)
            self.log(f"[{profile_id}] Error starting browser via API: {msg}")
            return False, msg

    def close_browser_via_api(self, profile_id) -> bool:
        """Gọi API /close/<profile_id> nếu browser được mở qua API."""
        api_base_url = self._api_profiles.pop(profile_id, None)
        if not api_base_url:
            return False
        try:
            from .api_browser_client import ApiBrowserClient
            client = ApiBrowserClient(api_base_url)
            return client.close_browser(profile_id)
        except Exception as e:
            print(f"[{profile_id}] close_browser_via_api error: {e}")
            return False

    def close_browser(self, profile_id):
        """Close Playwright objects and call API /close to release the profile."""
        if profile_id in self.pages:
            try:
                if profile_id in self.contexts:
                    try:
                        self.contexts[profile_id].close()
                    except:
                        pass
                    del self.contexts[profile_id]

                if profile_id in self.browsers:
                    try:
                        self.browsers[profile_id].close()
                    except:
                        pass
                    del self.browsers[profile_id]

                del self.pages[profile_id]
                print(f"[{profile_id}] Browser closed")
            except Exception as e:
                print(f"[{profile_id}] Error closing browser: {e}")

        # Release profile on API side
        self.close_browser_via_api(profile_id)

    # ------------------------------------------------------------------
    # Page accessor
    # ------------------------------------------------------------------

    def get_page(self, profile_id):
        return self.pages.get(profile_id)

    def is_browser_running(self, profile_id) -> bool:
        return profile_id in self.pages

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def __del__(self):
        for playwright in self.playwrights.values():
            try:
                playwright.stop()
            except:
                pass
