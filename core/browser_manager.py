from playwright.sync_api import sync_playwright, Browser, Page, BrowserContext
import requests
import json
import shutil
import time
import os
import random
import math

class BrowserManager:
    MOBILE_USER_AGENTS = [
        # iOS
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Mobile/15E148 Safari/604.1",
        "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1",
        # Android
        "Mozilla/5.0 (Linux; Android 13; SM-S908B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Mobile Safari/537.36",
        "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/112.0.0.0 Mobile Safari/537.36",
    ]

    def __init__(self):
        # Don't initialize playwright here (thread issues)
        self.playwrights = {}  # Map thread_id -> playwright instance
        self.browsers = {}   # Map profile_id -> Browser
        self.pages = {}      # Map profile_id -> Page
        self.contexts = {}   # Map profile_id -> BrowserContext
        
        # Paths
        self.base_profile_dir = os.path.join(os.getcwd(), 'profiles')
        self.go_browser_dir = os.path.join(os.getcwd(), 'go-browser')
        self.profiles_individual_dir = os.path.join(os.getcwd(), 'profiles_individual')
        self.zero_profile_path = os.path.join(self.go_browser_dir, 'zero_profile')
        self.chrome_exe_path = os.path.join(self.go_browser_dir, 'chrome.exe')
        
        if not os.path.exists(self.base_profile_dir):
            os.makedirs(self.base_profile_dir)
    
    def _get_playwright(self):
        """Get or create playwright instance for current thread."""
        import threading
        thread_id = threading.current_thread().ident
        
        if thread_id not in self.playwrights:
            self.playwrights[thread_id] = sync_playwright().start()
        
        return self.playwrights[thread_id]

    def fetch_ip_info(self, proxy=None):
        """Fetch IP info (timezone, geo) using specific proxy."""
        try:
            proxies = {}
            if proxy:
                proxies = {'http': f'http://{proxy}', 'https': f'http://{proxy}'}
            
            resp = requests.get("http://ip-api.com/json", proxies=proxies, timeout=10)
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            print(f"Error fetching IP info: {e}")
        return None
    
    def test_proxy_connection(self, proxy):
        """Test if proxy is working by trying to connect"""
        if not proxy or not proxy.strip():
            return True  # No proxy is valid
        
        try:
            proxies = {'http': f'http://{proxy}', 'https': f'http://{proxy}'}
            resp = requests.get("http://ip-api.com/json", proxies=proxies, timeout=5)
            return resp.status_code == 200
        except:
            return False

    def get_fingerprint(self, profile_id, device_type="PC"):
        """Load consistent fingerprint from profiles_individual based on device type."""
        try:
            # Select subdirectory based on device type
            if device_type == "Mobile":
                fingerprint_dir = os.path.join(self.profiles_individual_dir, 'android')
            else:
                fingerprint_dir = os.path.join(self.profiles_individual_dir, 'web')
            
            if not os.path.exists(fingerprint_dir):
                print(f"[{profile_id}] Fingerprint directory not found: {fingerprint_dir}")
                return None
            
            files = [f for f in os.listdir(fingerprint_dir) if f.endswith('.json')]
            if not files:
                print(f"[{profile_id}] No fingerprint JSON files found in {fingerprint_dir}")
                return None
                
            selected_file = random.choice(files)
            path = os.path.join(fingerprint_dir, selected_file)
            
            with open(path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                
            data = json.loads(content)
            
            if 'gologin' not in data:
                print(f"[{profile_id}] Fingerprint ({device_type}) loaded from {selected_file}, wrapping in gologin structure")
                return {'gologin': data}
            else:
                print(f"[{profile_id}] Fingerprint ({device_type}) loaded from {selected_file}")
                return data
        except Exception as e:
            print(f"[{profile_id}] Error loading fingerprint: {e}")
            return None

    def prepare_profile(self, profile_id, proxy=None, user_agent=None, timezone_id=None, lat=None, lon=None, fingerprint_data=None, profile_name=None):
        """Copy zero_profile and inject preferences."""
        profile_path = os.path.join(self.base_profile_dir, f'profile_{profile_id}')
        
        # Copy zero_profile if not exists
        if not os.path.exists(profile_path):
            if os.path.exists(self.zero_profile_path):
                print(f"[{profile_id}] Copying zero_profile...")
                shutil.copytree(self.zero_profile_path, profile_path)
            else:
                print(f"[{profile_id}] Error: zero_profile not found at {self.zero_profile_path}")
                os.makedirs(profile_path)

        # Ensure Default directory exists
        default_dir = os.path.join(profile_path, 'Default')
        if not os.path.exists(default_dir):
            print(f"[{profile_id}] Creating Default directory...")
            os.makedirs(default_dir, exist_ok=True)
        
        prefs_file = os.path.join(default_dir, 'Preferences')
        
        try:
            if os.path.exists(prefs_file):
                with open(prefs_file, 'r', encoding='utf-8') as f:
                    prefs = json.load(f)
            else:
                print(f"[{profile_id}] Creating new Preferences file...")
                prefs = {}
            
            if 'gologin' not in prefs:
                prefs['gologin'] = {}
            
            # Inject fingerprint data
            if fingerprint_data and 'gologin' in fingerprint_data:
                prefs['gologin'].update(fingerprint_data['gologin'])
            
            # Inject Proxy (only if proxy is provided)
            if proxy and proxy.strip():
                parts = proxy.split(':')
                proxy_host = ""
                proxy_port = ""
                
                if len(parts) == 2:
                    # Format: IP:Port
                    proxy_host = parts[0]
                    proxy_port = parts[1]
                elif len(parts) == 4:
                    # Format: IP:Port:User:Pass
                    proxy_host = parts[0]
                    proxy_port = parts[1]
                    # Note: Chrome command line doesn't support auth, will need to handle separately
                
                if proxy_host and proxy_port:
                    # Set Chrome proxy preferences (standard format)
                    if 'profile' not in prefs:
                        prefs['profile'] = {}
                    if 'default_content_settings' not in prefs:
                        prefs['default_content_settings'] = {}
                    
                    # Set proxy in Chrome preferences
                    prefs['profile']['default_content_settings'] = prefs.get('profile', {}).get('default_content_settings', {})
                    
                    # Chrome proxy settings
                    proxy_config = {
                        "mode": "fixed_servers",
                        "server": f"{proxy_host}:{proxy_port}"
                    }
                    
                    # Set in both gologin format (for compatibility) and Chrome format
                    prefs['gologin']['proxy'] = {
                        "mode": "fixed_servers",
                        "server": f"http://{proxy_host}:{proxy_port}"
                    }
                    
                    # Also set Chrome's proxy preferences
                    if 'proxy' not in prefs:
                        prefs['proxy'] = {}
                    prefs['proxy']['mode'] = 'fixed_servers'
                    prefs['proxy']['server'] = f"{proxy_host}:{proxy_port}"
                    
                    print(f"[{profile_id}] Proxy configured: {proxy_host}:{proxy_port}")
            
            # --- SUPPRESS PROTOCOL HANDLER DIALOGS & PERMISSIONS ---
            # This prevents "Open Google Chrome?" dialogs for tel:, callto:, etc.
            if 'protocol_handler' not in prefs:
                prefs['protocol_handler'] = {}
            
            prefs['protocol_handler']['excluded_schemes'] = {
                "tel": True,
                "callto": True,
                "mailto": True,
                "skype": True,
                "sms": True,
                "market": True,
                "intent": True,
                "wtai": True
            }
            
            # Suppress various permission prompts (Notifications, Geo, Media)
            if 'profile' not in prefs: prefs['profile'] = {}
            if 'managed_default_content_settings' not in prefs['profile']:
                prefs['profile']['managed_default_content_settings'] = {}
            
            # 1=Allow, 2=Block
            prefs['profile']['managed_default_content_settings'].update({
                "notifications": 2,
                "geolocation": 2,
                "media_stream": 2,
            })
            # -----------------------------------------
            
            # Inject Timezone
            if timezone_id:
                prefs['gologin']['timezone'] = {"id": timezone_id, "fill_on_start": True}
                
            # Inject Geo
            if lat is not None and lon is not None:
                prefs['gologin']['geoLocation'] = {
                     "latitude": lat, "longitude": lon, "accuracy": 100, "mode": "manual"
                }

            # Inject UA
            if user_agent:
                 prefs['gologin']['userAgent'] = user_agent
            
            # Inject Profile Name
            if profile_name:
                prefs['gologin']['name'] = profile_name
                print(f"[{profile_id}] Set profile name to: {profile_name}")
            
            # Save
            with open(prefs_file, 'w', encoding='utf-8') as f:
                json.dump(prefs, f, indent=2)
                
            return True
        except Exception as e:
            print(f"[{profile_id}] Error preparing profile prefs: {e}")
            return False

    def start_browser(self, profile_id, proxy=None, cookie=None, window_args=None, profile_name=None, proxy_service_config=None, on_proxy_failed=None):
        """Start browser with Playwright using GoLogin Chrome."""
        if profile_id in self.pages:
            return True, "Already Running"

        # Test proxy connection first
        if proxy and proxy.strip():
            print(f"[{profile_id}] Testing proxy connection: {proxy[:50]}...")
            if not self.test_proxy_connection(proxy):
                print(f"[{profile_id}] ⚠️ Proxy connection failed: {proxy[:50]}...")
                if on_proxy_failed:
                    try:
                        new_proxy = on_proxy_failed(profile_id, proxy)
                        if new_proxy:
                            print(f"[{profile_id}] ✅ Got new proxy: {new_proxy[:50]}...")
                            proxy = new_proxy
                        else:
                            print(f"[{profile_id}] ⚠️ No new proxy available. Running without proxy.")
                            proxy = None
                    except Exception as e:
                        print(f"[{profile_id}] Error getting new proxy: {e}. Running without proxy.")
                        proxy = None
                else:
                    print(f"[{profile_id}] ⚠️ No proxy service config. Running without proxy.")
                    proxy = None

        # Fetch IP Info
        print(f"[{profile_id}] Fetching IP Info...")
        ip_info = self.fetch_ip_info(proxy)
        timezone = ip_info.get('timezone') if ip_info else None
        lat = ip_info.get('lat') if ip_info else None
        lon = ip_info.get('lon') if ip_info else None
        
        # Window settings
        is_mobile = False
        scale = 1.0
        if window_args:
             scale = window_args.get('scale', 1.0)
             is_mobile = window_args.get('is_mobile', False)
        
        # Load Fingerprint
        device_type = "Mobile" if is_mobile else "PC"
        fingerprint = self.get_fingerprint(profile_id, device_type)
        selected_ua = None
        if fingerprint and 'gologin' in fingerprint:
            selected_ua = fingerprint['gologin'].get('userAgent') or fingerprint['gologin'].get('navigator', {}).get('userAgent')
            if selected_ua:
                print(f"[{profile_id}] Using Fingerprint UA: {selected_ua}")

        # Prepare Profile
        self.prepare_profile(profile_id, proxy, selected_ua, timezone, lat, lon, fingerprint_data=fingerprint, profile_name=profile_name)

        # Launch Browser with Playwright
        profile_path = os.path.join(self.base_profile_dir, f'profile_{profile_id}')
        
        try:
            # --- TÍNH TOÁN VỊ TRÍ CỬA SỔ (AUTO ARRANGE) ---
            window_width = 500
            window_height = 600
            if window_args:
                window_width = window_args.get('width', 500)
                window_height = window_args.get('height', 600)

            # Giả sử màn hình có độ phân giải phổ biến hoặc lấy từ window_args nếu có
            screen_width = 1920
            screen_height = 1080
            
            # Tính toán vị trí dựa trên Profile ID (profile_id thường là chuỗi "1", "2"...)
            try:
                p_id = int(profile_id) - 1 # Chuyển về 0-based index
            except:
                p_id = 0

            # Tính số cột có thể hiển thị trên màn hình
            cols = max(1, screen_width // window_width)
            
            row = p_id // cols
            col = p_id % cols
            
            x_pos = col * (window_width + 10) # 10px khoảng cách giữa các cửa sổ
            y_pos = row * (window_height + 40) # 40px cho thanh title bar
            
            # Đảm bảo không tràn khỏi màn hình quá nhiều (quay vòng)
            if y_pos + window_height > screen_height:
                y_pos = (row % 3) * 100 # Reset nhẹ nếu quá nhiều hàng

            # --- XỬ LÝ PROXY CHÍNH XÁC ---
            playwright_proxy = None
            if proxy:
                # Định dạng mong muốn: user:pass@ip:port
                if "@" in proxy:
                    auth_part, server_part = proxy.split("@")
                    user, pw = auth_part.split(":")
                    playwright_proxy = {
                        "server": f"http://{server_part}",
                        "username": user,
                        "password": pw
                    }
                    print(f"[{profile_id}] Using authenticated proxy: {server_part}")
                else:
                    # Định dạng: ip:port
                    playwright_proxy = {
                        "server": f"http://{proxy}"
                    }
                    print(f"[{profile_id}] Using proxy: {proxy}")
            
            # Launch args
            launch_args = [
                f"--window-position={x_pos},{y_pos}", # THÊM VỊ TRÍ
                f"--window-size={window_width},{window_height}", # THÊM KÍCH THƯỚC
                "--restore-last-session",
                "--font-masking-mode=2",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-infobars",
                "--disable-notifications",
                "--disable-blink-features=AutomationControlled",
            ]
            
            if scale != 1.0:
                launch_args.append(f"--force-device-scale-factor={scale}")
            
            # Get playwright instance
            playwright = self._get_playwright()
            
            # Check for device emulation request
            device_descriptor = {}
            use_emulation = False
            
            if window_args and window_args.get('device_name'):
                device_name = window_args.get('device_name')
                device_descriptor = playwright.devices.get(device_name)
                if device_descriptor:
                    print(f"[{profile_id}] Emulating Device: {device_name}")
                    use_emulation = True
                    # Remove keys that might not be valid for launch_persistent_context if any (e.g. default_browser_type)
                    if 'default_browser_type' in device_descriptor:
                        del device_descriptor['default_browser_type']
            
            # Prepare launch kwargs
            launch_kwargs = {
                "user_data_dir": profile_path,
                "executable_path": self.chrome_exe_path,
                "headless": False,
                "args": launch_args,
                "proxy": playwright_proxy,
                "user_agent": selected_ua if selected_ua else None,
                "no_viewport": True # Default to True (manual window size)
            }
            
            # If emulating, merge device descriptor and adjust conflicting args
            if use_emulation:
                # Update kwargs with device settings (viewport, UA, scale factor, etc.)
                launch_kwargs.update(device_descriptor)
                
                # Turn off no_viewport since device descriptor provides a viewport
                if 'no_viewport' in launch_kwargs:
                    del launch_kwargs['no_viewport']
                    
                # If device descriptor has UA, it overrides the fingerprint UA (unless we strictly want fingerprint)
                # Usually if emulating a specific device, we want that device's UA.
                # But if 'selected_ua' (from fingerprint) is present, we might want to keep it?
                # User request implies using the device bundle. Let's prioritize device descriptor if it has UA.
                # However, launch_kwargs.update already overwrote 'user_agent' if it was in device_descriptor.
                
                # Also, we might want/need to suppress explicit window-size arg if it conflicts, 
                # but usually window-size sets the container, viewport sets the content. 
                # Playwright Mobile emulation often works better if we don't force "--window-size" constraint strictly 
                # or if we match it. But let's leave "--window-size" in args as it controls the OS window size.
            
            context = playwright.chromium.launch_persistent_context(**launch_kwargs)
            
            pages = context.pages
            print(f"[{profile_id}] Closing old tabs...")
            for i, old_page in enumerate(pages):
                if i > 0:
                    try: old_page.close()
                    except: pass
            
            page = pages[0] if pages else context.new_page()
            print(f"[{profile_id}] Fresh tab ready")
            
            self.contexts[profile_id] = context
            self.pages[profile_id] = page
            if context.browser:
                self.browsers[profile_id] = context.browser
            
            # Anti-detection
            page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            page.goto("about:blank")
            print(f"[{profile_id}] Browser started successfully")
            return True, "Browser Started"
            
        except Exception as e:
            print(f"[{profile_id}] Error starting browser: {e}")
            return False, str(e)

    def close_browser(self, profile_id):
        """Close browser and cleanup."""
        if profile_id in self.pages:
            try:
                if profile_id in self.contexts:
                    self.contexts[profile_id].close()
                    del self.contexts[profile_id]
                
                if profile_id in self.browsers:
                    self.browsers[profile_id].close()
                    del self.browsers[profile_id]
                
                del self.pages[profile_id]
                print(f"[{profile_id}] Browser closed")
            except Exception as e:
                print(f"[{profile_id}] Error closing browser: {e}")
    
    def __del__(self):
        """Cleanup on destruction."""
        for playwright in self.playwrights.values():
            try:
                playwright.stop()
            except:
                pass
