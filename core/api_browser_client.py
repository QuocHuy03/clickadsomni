"""
api_browser_client.py
Wrapper cho local Browser API (GoLogin / AdsPower / v.v.)
Base URL mặc định: http://localhost:35353
"""

import requests
import json


class ApiBrowserClient:
    def __init__(self, base_url: str = "http://localhost:35353"):
        # Chuẩn hoá URL: bỏ dấu / cuối
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.timeout = 30

    # ------------------------------------------------------------------
    # GET /profiles
    # ------------------------------------------------------------------
    def get_profiles(self, page: int = 1, page_size: int = 100, sort: str = "date_created", sort_type: str = "desc") -> list:
        """
        Lấy danh sách tất cả profile.
        Trả về list các dict profile (field 'docs' từ response).
        """
        try:
            params = {
                "page": page,
                "pageSize": page_size,
                "sort": sort,
                "sort_type": sort_type,
            }
            resp = self.session.get(f"{self.base_url}/profiles", params=params)
            resp.raise_for_status()
            data = resp.json()
            return data.get("docs", [])
        except Exception as e:
            print(f"[ApiBrowserClient] get_profiles error: {e}")
            return []

    # ------------------------------------------------------------------
    # GET /open?profile_id=<id>
    # ------------------------------------------------------------------
    def open_browser(self, profile_id, remote_debug_port: str = None, scale: float = None, headless: bool = False) -> dict:
        """
        Mở browser cho profile_id.
        Trả về dict với các key:
            status, profile_id, browser_location,
            remote_debug_address, drive_location, web_socket_debugger_url
        Ném exception nếu thất bại.
        """
        params = {"profile_id": str(profile_id)}
        if remote_debug_port:
            params["remote_debug_port"] = str(remote_debug_port)
        if scale is not None:
            params["scale"] = scale
        if headless:
            params["headless"] = "true"

        resp = self.session.get(f"{self.base_url}/open", params=params, timeout=60)
        resp.raise_for_status()
        data = resp.json()

        if not data.get("status"):
            raise RuntimeError(f"API /open returned status=false: {data}")

        return data

    # ------------------------------------------------------------------
    # GET /close/<profile_id>
    # ------------------------------------------------------------------
    def close_browser(self, profile_id) -> bool:
        """
        Đóng browser cho profile_id.
        Trả về True nếu thành công.
        """
        try:
            resp = self.session.get(f"{self.base_url}/close/{profile_id}", timeout=15)
            resp.raise_for_status()
            data = resp.json()
            return bool(data.get("closed", False))
        except Exception as e:
            print(f"[ApiBrowserClient] close_browser({profile_id}) error: {e}")
            return False

    # ------------------------------------------------------------------
    # Helper: test kết nối đến API
    # ------------------------------------------------------------------
    def test_connection(self) -> bool:
        """Kiểm tra xem API có đang chạy không."""
        try:
            resp = self.session.get(f"{self.base_url}/profiles", params={"pageSize": 1}, timeout=5)
            return resp.status_code == 200
        except Exception:
            return False
