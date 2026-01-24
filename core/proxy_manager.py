import requests
import time
from typing import Optional, Dict, Any

class KiotProxyManager:
    """Quản lý proxy từ KiotProxy API"""
    
    BASE_URL = "https://api.kiotproxy.com/api/v1/proxies"
    
    def __init__(self, api_key: str, region: str = "random"):
        """
        Args:
            api_key: API key từ KiotProxy
            region: 'bac', 'trung', 'nam', hoặc 'random'
        """
        self.api_key = api_key
        self.region = region
        self.current_proxy = None
    
    def get_new_proxy(self) -> Optional[Dict[str, Any]]:
        """Lấy proxy mới từ KiotProxy"""
        try:
            url = f"{self.BASE_URL}/new"
            params = {
                "key": self.api_key,
                "region": self.region
            }
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("success") and data.get("data"):
                    self.current_proxy = data["data"]
                    return self.current_proxy
                else:
                    print(f"KiotProxy API error: {data.get('message', 'Unknown error')}")
                    return None
            else:
                print(f"KiotProxy API HTTP error: {response.status_code}")
                return None
        except Exception as e:
            print(f"Error getting KiotProxy: {e}")
            return None
    
    def get_current_proxy(self) -> Optional[Dict[str, Any]]:
        """Lấy thông tin proxy hiện tại"""
        try:
            url = f"{self.BASE_URL}/current"
            params = {"key": self.api_key}
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("success") and data.get("data"):
                    self.current_proxy = data["data"]
                    return self.current_proxy
            return None
        except Exception as e:
            print(f"Error getting current KiotProxy: {e}")
            return None
    
    def release_proxy(self) -> bool:
        """Thoát proxy khỏi key"""
        try:
            url = f"{self.BASE_URL}/out"
            params = {"key": self.api_key}
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                return data.get("success", False)
            return False
        except Exception as e:
            print(f"Error releasing KiotProxy: {e}")
            return False
    
    def format_proxy_string(self, proxy_data: Dict[str, Any], proxy_type: str = "http") -> str:
        """
        Format proxy data thành chuỗi IP:Port
        
        Args:
            proxy_data: Dữ liệu proxy từ API
            proxy_type: 'http' hoặc 'socks5'
        """
        if not proxy_data:
            return ""
        
        if proxy_type == "http":
            return proxy_data.get("http", "")
        elif proxy_type == "socks5":
            return proxy_data.get("socks5", "")
        else:
            # Fallback: dùng host và port
            host = proxy_data.get("host", "")
            port = proxy_data.get("httpPort" if proxy_type == "http" else "socks5Port", "")
            if host and port:
                return f"{host}:{port}"
        return ""


class WWProxyManager:
    """Quản lý proxy từ WWProxy API"""
    
    BASE_URL = "https://wwproxy.com/api/client"
    
    def __init__(self, api_key: str, province_id: int = -1):
        """
        Args:
            api_key: Key từ WWProxy (UUID)
            province_id: ID tỉnh thành (-1 = random)
        """
        self.api_key = api_key
        self.province_id = province_id
        self.current_proxy = None
    
    def get_provinces(self) -> list:
        """Lấy danh sách các tỉnh có proxy"""
        try:
            url = f"{self.BASE_URL}/province"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "OK" and data.get("data"):
                    return data["data"]
            return []
        except Exception as e:
            print(f"Error getting WWProxy provinces: {e}")
            return []
    
    def get_new_proxy(self) -> Optional[Dict[str, Any]]:
        """Lấy IP mới từ WWProxy"""
        try:
            url = f"{self.BASE_URL}/proxy/available"
            params = {
                "key": self.api_key,
                "provinceId": self.province_id
            }
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "OK" and data.get("data"):
                    self.current_proxy = data["data"]
                    return self.current_proxy
                else:
                    print(f"WWProxy API error: {data.get('message', 'Unknown error')}")
                    return None
            else:
                print(f"WWProxy API HTTP error: {response.status_code}")
                return None
        except Exception as e:
            print(f"Error getting WWProxy: {e}")
            return None
    
    def get_current_proxy(self) -> Optional[Dict[str, Any]]:
        """Lấy thông tin IP hiện tại"""
        try:
            url = f"{self.BASE_URL}/proxy/current"
            params = {"key": self.api_key}
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("status") == "OK" and data.get("data"):
                    self.current_proxy = data["data"]
                    return self.current_proxy
            return None
        except Exception as e:
            print(f"Error getting current WWProxy: {e}")
            return None
    
    def remove_proxy(self) -> bool:
        """Xóa IP cũ"""
        try:
            url = f"{self.BASE_URL}/proxy/remove"
            params = {"key": self.api_key}
            response = requests.post(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                return data.get("status") == "OK" and data.get("data") == True
            return False
        except Exception as e:
            print(f"Error removing WWProxy: {e}")
            return False
    
    def format_proxy_string(self, proxy_data: Dict[str, Any]) -> str:
        """Format proxy data thành chuỗi IP:Port"""
        if not proxy_data:
            return ""
        
        proxy_str = proxy_data.get("proxy", "")
        if proxy_str:
            return proxy_str
        
        # Fallback: dùng ipAddress và port
        ip = proxy_data.get("ipAddress", "")
        port = proxy_data.get("port", "")
        if ip and port:
            return f"{ip}:{port}"
        return ""


class TMProxyManager:
    """Quản lý proxy từ TMProxy API (tmproxy.com)"""
    
    BASE_URL = "https://tmproxy.com/api/proxy"
    
    def __init__(self, api_key: str, id_location: int = 0, id_isp: int = 0):
        """
        Args:
            api_key: API key từ TMProxy
            id_location: ID location (0 = Random)
            id_isp: ID ISP (0 = Random)
        """
        self.api_key = api_key
        self.id_location = id_location
        self.id_isp = id_isp
    
    def get_locations(self) -> list:
        """Lấy danh sách các location có proxy (POST)"""
        try:
            url = f"{self.BASE_URL}/location"
            response = requests.post(url, json={}, headers={'accept': 'application/json'}, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("code") == 0 and data.get("data", {}).get("locations"):
                    return data["data"]["locations"]
            return []
        except Exception as e:
            print(f"Error getting TMProxy locations: {e}")
            return []
    
    def get_isps(self) -> list:
        """Lấy danh sách các ISP (POST)"""
        try:
            url = f"{self.BASE_URL}/isp"
            response = requests.post(url, json={}, headers={'accept': 'application/json'}, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                if data.get("code") == 0 and data.get("data", {}).get("list_isp"):
                    return data["data"]["list_isp"]
            return []
        except Exception as e:
            print(f"Error getting TMProxy ISPs: {e}")
            return []
    
    def get_new_proxy(self) -> Dict[str, Any]:
        """Lấy proxy mới từ TMProxy (POST)"""
        try:
            url = f"{self.BASE_URL}/get-new-proxy"
            payload = {
                "api_key": self.api_key,
                "id_location": self.id_location,
                "id_isp": self.id_isp
            }
            response = requests.post(
                url, 
                json=payload, 
                headers={'accept': 'application/json', 'Content-Type': 'application/json'}, 
                timeout=15
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return {"code": -1, "message": f"HTTP Error {response.status_code}"}
        except Exception as e:
            return {"code": -1, "message": str(e)}
    
    def get_current_proxy(self) -> Dict[str, Any]:
        """Lấy thông tin proxy hiện tại (POST)"""
        try:
            url = f"{self.BASE_URL}/get-current-proxy"
            payload = {"api_key": self.api_key}
            response = requests.post(
                url, 
                json=payload, 
                headers={'accept': 'application/json', 'Content-Type': 'application/json'}, 
                timeout=15
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                return {"code": -1, "message": f"HTTP Error {response.status_code}"}
        except Exception as e:
            return {"code": -1, "message": str(e)}
    
    def format_proxy_string(self, proxy_data: Dict[str, Any]) -> str:
        """
        Format proxy data thành chuỗi user:pass@ip:port hoặc ip:port
        """
        if not proxy_data:
            return ""
        
        # Lấy data object
        data = proxy_data.get("data", {}) if "data" in proxy_data else proxy_data
        if not data:
            return ""

        # Ưu tiên IP từ public_ip
        ip = data.get("public_ip")
        
        # Thử tìm port từ https hoặc socks5
        port = ""
        for key in ["https", "socks5"]:
            val = data.get(key, "")
            if ":" in val:
                port = val.split(":")[-1]
                break
        
        # Nếu không có public_ip, thử parse từ chuỗi proxy
        if not ip:
            proxy_val = data.get("https") or data.get("socks5") or ""
            if "@" in proxy_val:
                # user:pass@ip:port
                ip = proxy_val.split("@")[-1].split(":")[0]
            elif ":" in proxy_val:
                # ip:port
                ip = proxy_val.split(":")[0]
        
        if ip and port:
            user = data.get("username", "")
            pw = data.get("password", "")
            if user and pw:
                return f"{user}:{pw}@{ip}:{port}"
            return f"{ip}:{port}"
            
        return ""

