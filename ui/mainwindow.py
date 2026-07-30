from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox, QCheckBox, QTabWidget, QComboBox,
                             QTimeEdit, QDialog, QDialogButtonBox)
from PyQt5.QtCore import pyqtSlot, Qt, QTimer

from core.click_ads_worker import ClickAdsWorker
from core.clear_chrome_worker import ClearChromeWorker
import datetime
import json
import os
import time

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Click Ads Tool - @huyit32")
        self.resize(1200, 700)
        
        # Load state
        data = self.load_data()
        self.profile_names = data.get("names", {})
        self.profile_proxies = data.get("proxies", {})
        self.profile_cookies = data.get("cookies", {}) # Load cookies
        self.profile_count = data.get("count", 5)
        self.profile_settings = data.get("settings", {"width": 500, "height": 600, "scale": 0.7})
        self.click_ads_data = data.get("click_ads_data", "")
        self.click_ads_settings = data.get("click_ads_settings", {
            "device_type": "PC",
            "scroll_duration_min": 20,
            "scroll_duration_max": 45,
            "restart_mode": "After list complete / Sau khi hết list",
            "restart_interval_minutes": 60
        })
        # Remove deprecated settings
        for key in ["enable_form_fill", "enable_zalo_click"]:
            if key in self.click_ads_settings:
                del self.click_ads_settings[key]

        # Migrate old single "scroll_duration" value to a min-max range
        if "scroll_duration" in self.click_ads_settings:
            old_value = self.click_ads_settings.pop("scroll_duration")
            self.click_ads_settings.setdefault("scroll_duration_min", old_value)
            self.click_ads_settings.setdefault("scroll_duration_max", max(old_value, 20))


        self.ui_lang = data.get("ui_lang", "English")
        self.name_lang = data.get("name_lang", "English")
        self.schedule_enabled = data.get("schedule_enabled", False)
        self.schedule_time = data.get("schedule_time", "09:00")
        self.schedule_daily = data.get("schedule_daily", False)
        self.schedule_last_run = data.get("schedule_last_run", None)

        # Browser API settings
        self.api_base_url = data.get("api_base_url", "")
        
        # Central Widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # --- TAB WIDGET ---
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)
        
        # ================== TAB 1: DASHBOARD ==================
        self.dashboard_tab = QWidget()
        self.dashboard_layout = QVBoxLayout(self.dashboard_tab)
        
        # Global Controls (Start/Stop/Add)
        control_layout = QHBoxLayout()
        

        
        control_layout.addStretch() # Spacer
        
        self.start_all_btn = QPushButton("Run Selected")
        self.start_all_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        self.start_all_btn.clicked.connect(self.start_all_workers)
        
        self.stop_all_btn = QPushButton("Stop All")
        self.stop_all_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
        self.stop_all_btn.clicked.connect(self.stop_all_workers)
        
        self.load_profiles_btn = QPushButton("Load Profiles from API")
        self.load_profiles_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 10px;")
        self.load_profiles_btn.clicked.connect(self.load_profiles_from_api)

        self.select_all_btn = QPushButton("Select All")
        self.select_all_btn.setStyleSheet("padding: 10px;")
        self.select_all_btn.clicked.connect(self.toggle_select_all)

        self.clear_selected_btn = QPushButton("Clear Selected")
        self.clear_selected_btn.setStyleSheet("background-color: #009688; color: white; font-weight: bold; padding: 10px;")
        self.clear_selected_btn.clicked.connect(self.clear_selected_profiles)

        control_layout.addWidget(self.select_all_btn)
        control_layout.addWidget(self.start_all_btn)
        control_layout.addWidget(self.stop_all_btn)
        control_layout.addWidget(self.clear_selected_btn)
        control_layout.addWidget(self.load_profiles_btn)
        self.dashboard_layout.addLayout(control_layout)


        # Accounts Table
        self.table = QTableWidget()
        self.table.setColumnCount(5)
        self.table.setHorizontalHeaderLabels(["", "Profile Name", "Status", "Last Action", "Controls"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.table.itemChanged.connect(self.on_table_item_changed)
        self.dashboard_layout.addWidget(self.table)
        
        # Log Area (Small at bottom of dashboard)
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setMaximumHeight(150)
        self.dashboard_layout.addWidget(self.log_area)
        
        self.tabs.addTab(self.dashboard_tab, "Dashboard")
        



        
        # ================== TAB: CLICK ADS ==================
        self.click_ads_tab = QWidget()
        click_ads_layout = QVBoxLayout(self.click_ads_tab)
        
        # Input Area
        self.click_ads_label = QLabel("Keywords | Domain (e.g., diệt mối|https://ok.com):")
        click_ads_layout.addWidget(self.click_ads_label)
        
        self.click_ads_input = QTextEdit()
        self.click_ads_input.setPlaceholderText("keyword|https://domain.com\nkeyword2|https://domain2.com")
        self.click_ads_input.setText(self.click_ads_data)
        click_ads_layout.addWidget(self.click_ads_input)
        
        # Settings
        click_settings_group = QGroupBox("Click Ads Settings")
        click_settings_layout = QVBoxLayout()
        
        # First row: Device Type and Scroll Duration
        row1_layout = QHBoxLayout()
        self.device_type_label = QLabel("Device Type:")
        row1_layout.addWidget(self.device_type_label)
        self.device_type_combo = QComboBox()
        self.device_type_combo.addItems(["PC", "Mobile"])
        self.device_type_combo.setCurrentText(self.click_ads_settings.get("device_type", "PC"))
        row1_layout.addWidget(self.device_type_combo)
        
        self.scroll_duration_label = QLabel("Browse Time (s): from")
        row1_layout.addWidget(self.scroll_duration_label)
        self.scroll_duration_min_spin = QSpinBox()
        self.scroll_duration_min_spin.setRange(5, 600)
        self.scroll_duration_min_spin.setValue(self.click_ads_settings.get("scroll_duration_min", 20))
        row1_layout.addWidget(self.scroll_duration_min_spin)
        self.scroll_duration_to_label = QLabel("to")
        row1_layout.addWidget(self.scroll_duration_to_label)
        self.scroll_duration_max_spin = QSpinBox()
        self.scroll_duration_max_spin.setRange(5, 600)
        self.scroll_duration_max_spin.setValue(self.click_ads_settings.get("scroll_duration_max", 45))
        row1_layout.addWidget(self.scroll_duration_max_spin)
        row1_layout.addStretch()
        click_settings_layout.addLayout(row1_layout)
        
        # Auto Restart Settings
        auto_restart_label = QLabel("Auto Restart Settings / Cài Đặt Tự Động Chạy Lại:")
        auto_restart_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        click_settings_layout.addWidget(auto_restart_label)
        
        # Restart mode: After list complete or by time
        restart_mode_layout = QHBoxLayout()
        self.restart_mode_label = QLabel("Restart Mode / Chế Độ:")
        restart_mode_layout.addWidget(self.restart_mode_label)
        self.restart_mode_combo = QComboBox()
        self.restart_mode_combo.addItems(["After list complete / Sau khi hết list", "By time / Theo thời gian"])
        restart_mode = self.click_ads_settings.get("restart_mode", "After list complete / Sau khi hết list")
        if restart_mode in ["After list complete / Sau khi hết list", "after_list"]:
            self.restart_mode_combo.setCurrentIndex(0)
        else:
            self.restart_mode_combo.setCurrentIndex(1)
        restart_mode_layout.addWidget(self.restart_mode_combo)
        restart_mode_layout.addStretch()
        click_settings_layout.addLayout(restart_mode_layout)
        
        # Restart interval - "By time" mode: restart every X minutes.
        # "After list complete" mode: minimum minutes between restarts, so a
        # short keyword list doesn't restart the browser every few seconds.
        restart_interval_layout = QHBoxLayout()
        self.restart_interval_label = QLabel("Restart Interval (minutes) / Khoảng thời gian (phút):")
        restart_interval_layout.addWidget(self.restart_interval_label)
        self.restart_interval_spin = QSpinBox()
        self.restart_interval_spin.setRange(1, 180)
        self.restart_interval_spin.setValue(self.click_ads_settings.get("restart_interval_minutes", 60))
        restart_interval_layout.addWidget(self.restart_interval_spin)
        restart_interval_layout.addStretch()
        click_settings_layout.addLayout(restart_interval_layout)

        # Update label/tooltip to match what the interval means for the selected mode
        def update_restart_interval_visibility():
            current_mode = self.restart_mode_combo.currentText()
            if "time" in current_mode.lower() or "thời gian" in current_mode.lower():
                self.restart_interval_label.setText("Restart Interval (minutes) / Khoảng thời gian (phút):")
                self.restart_interval_spin.setToolTip("Restart every N minutes / Chạy lại mỗi N phút")
            else:
                self.restart_interval_label.setText("Min. Time Before Restart (minutes) / Thời gian tối thiểu giữa 2 lần restart (phút):")
                self.restart_interval_spin.setToolTip(
                    "If the keyword list finishes sooner than this, keep browsing instead of "
                    "restarting the browser right away / Nếu hết list sớm hơn thời gian này, "
                    "tiếp tục duyệt thay vì restart ngay"
                )

        # Update label/tooltip when mode changes
        self.restart_mode_combo.currentTextChanged.connect(update_restart_interval_visibility)

        # Set initial label/tooltip
        update_restart_interval_visibility()
        
        click_settings_group.setLayout(click_settings_layout)
        click_ads_layout.addWidget(click_settings_group)
        
        self.save_click_ads_btn = QPushButton("Save Click Ads Settings")
        self.save_click_ads_btn.clicked.connect(self.save_click_ads_settings)
        click_ads_layout.addWidget(self.save_click_ads_btn)
        
        self.tabs.addTab(self.click_ads_tab, "Click Ads")

        # ================== TAB 4: SETTINGS ==================
        self.settings_tab = QWidget()
        settings_tab_layout = QVBoxLayout(self.settings_tab)
        


        # Window Settings
        self.win_group = QGroupBox("Browser Window")
        win_layout = QHBoxLayout()
        
        self.width_label = QLabel("Width:")
        win_layout.addWidget(self.width_label)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(200, 3000)
        self.width_spin.setValue(self.profile_settings.get("width", 500))
        win_layout.addWidget(self.width_spin)

        self.height_label = QLabel("Height:")
        win_layout.addWidget(self.height_label)
        self.height_spin = QSpinBox()
        self.height_spin.setRange(200, 3000)
        self.height_spin.setValue(self.profile_settings.get("height", 600))
        win_layout.addWidget(self.height_spin)

        self.scale_label = QLabel("Scale:")
        win_layout.addWidget(self.scale_label)
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.1, 3.0)
        self.scale_spin.setSingleStep(0.1)
        self.scale_spin.setValue(self.profile_settings.get("scale", 0.7))
        win_layout.addWidget(self.scale_spin)
        
        self.win_group.setLayout(win_layout)
        settings_tab_layout.addWidget(self.win_group)
        
        # --- Language Settings ---
        self.lang_group = QGroupBox("Language Settings")
        lang_layout = QVBoxLayout()
        
        # UI Language
        self.ui_lang_label = QLabel("Interface Language / Ngôn ngữ Giao diện:")
        lang_layout.addWidget(self.ui_lang_label)
        self.ui_lang_combo = QComboBox()
        self.ui_lang_combo.addItems(["English", "Vietnamese"])
        lang_layout.addWidget(self.ui_lang_combo)
        
        # Name Gen Language
        self.name_lang_label = QLabel("Profile Name Language / Ngôn ngữ Tên:")
        lang_layout.addWidget(self.name_lang_label)
        self.name_gen_combo = QComboBox()
        self.name_gen_combo.addItems(["English", "Vietnamese"])
        lang_layout.addWidget(self.name_gen_combo)

        self.save_lang_btn = QPushButton("Save & Apply Language")
        self.save_lang_btn.clicked.connect(self.apply_language_settings)
        lang_layout.addWidget(self.save_lang_btn)
        
        self.lang_group.setLayout(lang_layout)
        settings_tab_layout.addWidget(self.lang_group)
        
        # --- Schedule Settings ---
        self.schedule_group = QGroupBox("Schedule / Hẹn Giờ")
        schedule_layout = QVBoxLayout()
        
        # Enable Schedule Checkbox
        self.schedule_enable_check = QCheckBox("Enable Scheduled Start / Bật Hẹn Giờ")
        self.schedule_enable_check.setChecked(self.schedule_enabled)
        self.schedule_enable_check.stateChanged.connect(self.on_schedule_enabled_changed)
        schedule_layout.addWidget(self.schedule_enable_check)
        
        # Time Selection
        time_layout = QHBoxLayout()
        self.schedule_time_label = QLabel("Start Time / Giờ Bắt Đầu:")
        time_layout.addWidget(self.schedule_time_label)
        
        self.schedule_time_edit = QTimeEdit()
        self.schedule_time_edit.setDisplayFormat("HH:mm")
        # Parse saved time
        try:
            hour, minute = map(int, self.schedule_time.split(":"))
            from PyQt5.QtCore import QTime
            self.schedule_time_edit.setTime(QTime(hour, minute))
        except:
            from PyQt5.QtCore import QTime
            self.schedule_time_edit.setTime(QTime(9, 0))
        time_layout.addWidget(self.schedule_time_edit)
        schedule_layout.addLayout(time_layout)
        
        # Daily Schedule Checkbox
        self.schedule_daily_check = QCheckBox("Repeat Daily / Lặp Lại Hàng Ngày")
        self.schedule_daily_check.setChecked(self.schedule_daily)
        schedule_layout.addWidget(self.schedule_daily_check)
        
        # Status Label
        self.schedule_status_label = QLabel("Status: Inactive / Trạng thái: Không hoạt động")
        schedule_layout.addWidget(self.schedule_status_label)
        
        self.schedule_group.setLayout(schedule_layout)
        settings_tab_layout.addWidget(self.schedule_group)
        

        # --- Browser API Settings ---
        self.api_group = QGroupBox("Browser API (GoLogin/AdsPower v.v.)")
        api_layout = QVBoxLayout()
        
        api_url_layout = QHBoxLayout()
        self.api_url_label = QLabel("API Base URL:")
        api_url_layout.addWidget(self.api_url_label)
        
        self.api_url_input = QLineEdit()
        self.api_url_input.setPlaceholderText("http://localhost:35353")
        self.api_url_input.setText(self.api_base_url)
        api_url_layout.addWidget(self.api_url_input)
        api_layout.addLayout(api_url_layout)
        
        self.api_desc = QLabel("Để trống nếu muốn tự quản lý profile (chế độ cũ). Điền URL nếu dùng API external.")
        self.api_desc.setStyleSheet("color: gray; font-size: 9px;")
        self.api_desc.setWordWrap(True)
        api_layout.addWidget(self.api_desc)
        
        self.api_group.setLayout(api_layout)
        settings_tab_layout.addWidget(self.api_group)
        
        # Save Button
        self.save_settings_btn = QPushButton("Save All Settings")
        self.save_settings_btn.clicked.connect(self.save_settings)
        settings_tab_layout.addWidget(self.save_settings_btn)
        
        settings_tab_layout.addStretch()
        self.tabs.addTab(self.settings_tab, "Settings")
        
        # ================== TAB 5: HISTORY ==================
        self.history_tab = QWidget()
        history_layout = QVBoxLayout(self.history_tab)
        
        # History Table
        self.history_table = QTableWidget()
        self.history_table.setColumnCount(4)
        self.history_table.setHorizontalHeaderLabels(["Profile", "Domain", "Clicks", "Last Click"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.history_table.setSelectionBehavior(QTableWidget.SelectRows)
        history_layout.addWidget(self.history_table)
        
        # History Controls
        history_controls = QHBoxLayout()
        self.clear_history_btn = QPushButton("Clear History")
        self.clear_history_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 8px;")
        self.clear_history_btn.clicked.connect(self.clear_history)
        history_controls.addWidget(self.clear_history_btn)
        history_controls.addStretch()
        history_layout.addLayout(history_controls)
        
        self.tabs.addTab(self.history_tab, "History")
        
        # Initialize history data
        self.click_history = {}  # Structure: {profile_id: {domain: {'count': int, 'last_time': str}}}
        self.load_history()
        self.update_history_table()
        

        
        # ================== TAB 6: HELP / HƯỚNG DẪN ==================
        self.help_tab = QWidget()
        help_layout = QVBoxLayout(self.help_tab)
        
        self.help_text = QTextEdit()
        self.help_text.setReadOnly(True)
        self.help_text.setStyleSheet("font-size: 11px; line-height: 1.6;")
        help_layout.addWidget(self.help_text)
        
        self.tabs.addTab(self.help_tab, "Help / Hướng Dẫn")

        # Initialize Data
        self.workers = {}
        self.clear_workers = {}
        self.is_initializing_table = False
        self.init_table_data()
        
        # Set language combo boxes to saved values
        self.ui_lang_combo.setCurrentText(self.ui_lang)
        self.name_gen_combo.setCurrentText(self.name_lang)
        
        # Initialize Schedule Timer
        self.schedule_timer = QTimer()
        self.schedule_timer.timeout.connect(self.check_schedule)
        self.schedule_timer.start(60000)  # Check every minute
        
        self.update_ui_text()
        self.update_schedule_status()
        self.update_help_text()
        self.log("Application started.")

        # Auto-sync profiles/IDs from OmniLogin on startup so "Start" doesn't
        # use stale/local row ids before the user remembers to click Reload.
        if self.api_base_url:
            QTimer.singleShot(300, lambda: self.load_profiles_from_api(silent=True))


    def load_data(self):
        try:
            if os.path.exists("profiles.json"):
                with open("profiles.json", "r", encoding='utf-8') as f:
                    data = json.load(f)
                    if "names" not in data and "count" not in data:
                         return {"names": data, "count": max(5, len(data)), "proxies": {}, "cookies": {}}
                    return data
        except Exception as e:
            print(f"[ERROR] Failed to load profiles.json: {e}")
            pass
        return {
            "names": {},
            "count": 0,
            "proxies": {},
            "cookies": {},
        }

    def save_data(self):
        try:
            # Get schedule time
            schedule_time_str = self.schedule_time_edit.time().toString("HH:mm")
            data = {
                "names": self.profile_names,
                "count": self.profile_count,
                "proxies": self.profile_proxies,
                "cookies": self.profile_cookies,
                "ui_lang": getattr(self, "ui_lang", "English"),
                "name_lang": getattr(self, "name_lang", "English"),
                "schedule_enabled": self.schedule_enable_check.isChecked(),
                "schedule_time": schedule_time_str,
                "schedule_daily": self.schedule_daily_check.isChecked(),
                "schedule_last_run": getattr(self, "schedule_last_run", None),
                "click_ads_data": self.click_ads_data,
                "click_ads_settings": self.click_ads_settings,
                "api_base_url": self.api_url_input.text().strip(),
                "settings": {
                    "width": self.width_spin.value(),
                    "height": self.height_spin.value(),
                    "scale": self.scale_spin.value(),
                    "is_mobile": False  # Mobile mode is now set in Click Ads tab
                }
            }
            with open("profiles.json", "w", encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Error saving data: {e}")

    def save_click_ads_settings(self):
        self.click_ads_data = self.click_ads_input.toPlainText()
        self.click_ads_settings["device_type"] = self.device_type_combo.currentText()
        self.click_ads_settings["scroll_duration_min"] = min(self.scroll_duration_min_spin.value(), self.scroll_duration_max_spin.value())
        self.click_ads_settings["scroll_duration_max"] = max(self.scroll_duration_min_spin.value(), self.scroll_duration_max_spin.value())
        self.click_ads_settings["restart_mode"] = self.restart_mode_combo.currentText()
        self.click_ads_settings["restart_interval_minutes"] = self.restart_interval_spin.value()
        
        self.save_data()
        self.log("Click Ads settings saved.")
    
    def save_settings(self):
        # Update API base URL from input
        self.api_base_url = self.api_url_input.text().strip()
        
        # We just call save_data to persist everything
        self.save_data()
        self.schedule_enabled = self.schedule_enable_check.isChecked()
        self.schedule_time = self.schedule_time_edit.time().toString("HH:mm")
        self.schedule_daily = self.schedule_daily_check.isChecked()
        self.update_schedule_status()
        self.log("Settings saved.")
        if self.api_base_url:
            self.log(f"Browser API URL: {self.api_base_url}")
    
    def load_profiles_from_api(self, silent=False):
        """Load profiles from external API and populate the table.

        silent: when True (e.g. auto-sync on startup), skip the popup dialogs
        and just log - a missing/unreachable API shouldn't block the UI.
        """
        api_url = self.api_url_input.text().strip() if hasattr(self, 'api_url_input') else self.api_base_url

        if not api_url:
            if not silent:
                QMessageBox.warning(self, "No API URL",
                    "Please enter the Browser API URL in Settings tab first.\n"
                    "Example: http://localhost:35353")
            return

        try:
            from core.api_browser_client import ApiBrowserClient
            client = ApiBrowserClient(api_url)

            self.log(f"Connecting to API: {api_url} ...")

            # Test connection first
            if not client.test_connection():
                self.log(f"Cannot connect to API: {api_url}")
                if not silent:
                    QMessageBox.critical(self, "Connection Failed",
                        f"Cannot connect to Browser API at:\n{api_url}\n\n"
                        "Make sure the browser manager software is running.")
                return

            # Fetch profiles
            profiles = client.get_profiles(page_size=200)

            if not profiles:
                self.log("No profiles returned from API.")
                if not silent:
                    QMessageBox.information(self, "No Profiles",
                        "No profiles found from API. Make sure you have created profiles in the browser manager software.")
                return
            
            # Clear existing data
            self.profile_names = {}
            self.profile_proxies = {}
            self.profile_cookies = {}

            # Build profile data from API response
            # The API profile id is stored as the profile_id key
            # We map sequential row indices → API profile ids
            self.api_profile_ids = {}  # Map row_id (1-based str) → API profile id
            
            for idx, profile in enumerate(profiles):
                row_id = str(idx + 1)
                api_id = profile.get("id", idx + 1)
                name = profile.get("name", f"Profile {api_id}")
                
                self.api_profile_ids[row_id] = str(api_id)
                self.profile_names[row_id] = name
                
                # Extract proxy info if available
                proxy_data = profile.get("proxy") or profile.get("embedded_proxy")
                if proxy_data and proxy_data.get("host"):
                    host = proxy_data.get("host", "")
                    port = proxy_data.get("port", "")
                    user = proxy_data.get("user_name", "")
                    password = proxy_data.get("password", "")
                    if user and password:
                        self.profile_proxies[row_id] = f"{user}:{password}@{host}:{port}"
                    elif host:
                        self.profile_proxies[row_id] = f"{host}:{port}"
            
            self.profile_count = len(profiles)
            
            # Update table
            self.is_initializing_table = True
            self.table.setRowCount(self.profile_count)
            for i in range(self.profile_count):
                self.render_row(i)
            self.is_initializing_table = False
            
            self.save_data()
            self.log(f"Loaded {self.profile_count} profiles from API.")
            if not silent:
                QMessageBox.information(self, "Loaded", f"Loaded {self.profile_count} profiles from API successfully.")

        except Exception as e:
            self.log(f"Error loading profiles from API: {e}")
            if not silent:
                QMessageBox.critical(self, "Error", f"Failed to load profiles:\n{e}")

    
    # Alias for compatibility
    def save_profiles(self):
        self.save_data()


    def init_table_data(self):
        self.table.setRowCount(self.profile_count)
        for i in range(self.profile_count):
            self.render_row(i)

    def render_row(self, row_idx):
        profile_id = str(row_idx + 1)
        display_name = self.profile_names.get(profile_id, f"Profile {profile_id}")

        # 0: Select checkbox
        select_item = QTableWidgetItem()
        select_item.setFlags((select_item.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsEditable)
        select_item.setCheckState(Qt.Checked)
        self.table.setItem(row_idx, 0, select_item)

        # 1: Name
        self.table.setItem(row_idx, 1, QTableWidgetItem(display_name))

        # 2: Status
        status_item = QTableWidgetItem("Idle")
        status_item.setFlags(status_item.flags() ^ Qt.ItemIsEditable)
        status_item.setForeground(Qt.gray)
        self.table.setItem(row_idx, 2, status_item)

        # 3: Action
        action_item = QTableWidgetItem("-")
        action_item.setFlags(action_item.flags() ^ Qt.ItemIsEditable)
        self.table.setItem(row_idx, 3, action_item)

        # 4: Controls (Start/Stop and Delete buttons)
        controls_widget = QWidget()
        controls_layout = QHBoxLayout(controls_widget)
        controls_layout.setContentsMargins(2, 2, 2, 2)
        controls_layout.setSpacing(5)

        # Start/Stop Button
        btn = QPushButton("Start")
        btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 5px;")
        btn.clicked.connect(lambda checked, pid=int(profile_id): self.toggle_single_worker(pid))
        controls_layout.addWidget(btn)

        # Clear Chrome Button
        clear_btn = QPushButton("Clear")
        clear_btn.setStyleSheet("background-color: #009688; color: white; font-weight: bold; padding: 5px;")
        clear_btn.clicked.connect(lambda checked, pid=int(profile_id): self.clear_profile_chrome(pid))
        controls_layout.addWidget(clear_btn)

        # Delete Button
        delete_btn = QPushButton("Del")
        delete_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 5px;")
        delete_btn.clicked.connect(lambda checked, pid=int(profile_id): self.delete_profile(pid))
        controls_layout.addWidget(delete_btn)

        self.table.setCellWidget(row_idx, 4, controls_widget)

    def toggle_select_all(self):
        """Chọn hoặc bỏ chọn tất cả profile trong bảng."""
        any_unchecked = any(
            self.table.item(r, 0) and self.table.item(r, 0).checkState() != Qt.Checked
            for r in range(self.profile_count)
        )
        new_state = Qt.Checked if any_unchecked else Qt.Unchecked
        for r in range(self.profile_count):
            item = self.table.item(r, 0)
            if item:
                item.setCheckState(new_state)

    def delete_profile(self, profile_id):
        """Delete a profile by ID"""
        # Check if profile is running
        if profile_id in self.workers and self.workers[profile_id].isRunning():
            reply = QMessageBox.question(
                self, 
                "Confirm Delete", 
                f"Profile {profile_id} is currently running. Stop and delete?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
            # Stop the worker
            self.stop_single_worker(profile_id)
        
        # Confirm deletion
        profile_name = self.profile_names.get(str(profile_id), f"Profile {profile_id}")
        reply = QMessageBox.question(
            self, 
            "Confirm Delete", 
            f"Are you sure you want to delete '{profile_name}' (Profile {profile_id})?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.No:
            return
        
        # Remove from workers if exists
        if profile_id in self.workers:
            if self.workers[profile_id].isRunning():
                self.workers[profile_id].stop()
            del self.workers[profile_id]
        
        # Remove from data
        profile_id_str = str(profile_id)
        if profile_id_str in self.profile_names:
            del self.profile_names[profile_id_str]
        if profile_id_str in self.profile_proxies:
            del self.profile_proxies[profile_id_str]
        if profile_id_str in self.profile_cookies:
            del self.profile_cookies[profile_id_str]

        # Rebuild profile data with sequential IDs
        old_names = self.profile_names.copy()
        old_cookies = self.profile_cookies.copy()
        
        self.profile_names = {}
        self.profile_cookies = {}
        
        new_id = 1
        for old_id in sorted([int(k) for k in old_names.keys() if k != profile_id_str]):
            self.profile_names[str(new_id)] = old_names[str(old_id)]
            if str(old_id) in old_cookies:
                self.profile_cookies[str(new_id)] = old_cookies[str(old_id)]
            new_id += 1
        
        # Update profile count
        self.profile_count -= 1
        # Allow profile_count to be 0 (no profiles)
        
        # Rebuild workers dict with new IDs
        old_workers = self.workers.copy()
        self.workers = {}
        new_worker_id = 1
        for old_worker_id in sorted(old_workers.keys()):
            if old_worker_id != profile_id:
                self.workers[new_worker_id] = old_workers[old_worker_id]
                new_worker_id += 1
        
        # Refresh table
        self.is_initializing_table = True
        self.table.setRowCount(self.profile_count)
        for i in range(self.profile_count):
            self.render_row(i)
        self.is_initializing_table = False
        
        self.save_data()
        self.log(f"Deleted Profile {profile_id} ({profile_name}).")

    def on_table_item_changed(self, item):
        if self.is_initializing_table: return
        
        row = item.row()
        col = item.column()
        profile_id = str(row + 1)
        
        text = item.text()
        
        if col == 1: # Name
            self.profile_names[profile_id] = text
            self.save_data()
            self.log(f"Renamed Profile ID {profile_id} to '{text}'")


    def toggle_single_worker(self, profile_id):
        if str(profile_id) in self.workers and self.workers[str(profile_id)].isRunning():
            self.stop_single_worker(profile_id)
        else:
            self.start_single_worker(profile_id)




    def log(self, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_area.append(f"[{timestamp}] {message}")



    def start_all_workers(self):
        selected = [
            i + 1 for i in range(self.profile_count)
            if self.table.item(i, 0) and self.table.item(i, 0).checkState() == Qt.Checked
        ]
        if not selected:
            # No blocking dialog here: this also runs unattended from the schedule timer,
            # where a modal popup would stall the app waiting for a click that never comes.
            self.log("No profile selected. Tick the checkbox next to a profile before running.")
            return

        self.log(f"Batch start ({len(selected)} selected profile(s))...")
        for profile_id in selected:
            self.start_single_worker(profile_id)

    def stop_all_workers(self):
        self.log("Batch stop...")
        for pid, worker in self.workers.items():
            worker.stop()
        self.workers.clear()
        # Also update status UI for all rows? 
        # The worker.finished signal will handle individual status updates if connected.
        # But if we clear self.workers, we might lose track.
        # Better to iterate existing workers and stop them.

    def _resolve_api_profile_id(self, pid_str):
        """API mode: map the table row id to the real OmniLogin profile id."""
        api_mode = bool(getattr(self, 'api_base_url', ''))
        if api_mode and hasattr(self, 'api_profile_ids') and pid_str in self.api_profile_ids:
            return self.api_profile_ids[pid_str]
        return pid_str

    def start_single_worker(self, profile_id):
        pid_str = str(profile_id)
        if pid_str in self.workers and self.workers[pid_str].isRunning():
            self.log(f"Profile {pid_str} is already running.")
            return
        if pid_str in self.clear_workers and self.clear_workers[pid_str].isRunning():
            self.log(f"Profile {pid_str} is being cleared. Please wait for it to finish.")
            return

        proxy = self.profile_proxies.get(pid_str, "").strip()
        cookie = self.profile_cookies.get(pid_str, "").strip()

        # Get Window Settings
        width = self.width_spin.value()
        height = self.height_spin.value()
        scale = self.scale_spin.value()

        worker_profile_id = self._resolve_api_profile_id(pid_str)
        if worker_profile_id != pid_str:
            self.log(f"API mode: row {pid_str} → API profile id={worker_profile_id}")

        # Start Click Ads Worker
        data_list = self.click_ads_input.toPlainText()
        device_type = self.device_type_combo.currentText()
        scroll_duration_min = self.scroll_duration_min_spin.value()
        scroll_duration_max = self.scroll_duration_max_spin.value()
        restart_mode = self.restart_mode_combo.currentText()
        restart_interval_minutes = self.restart_interval_spin.value()

        max_retry_on_error = 3
        is_mobile = (device_type == "Mobile")
        profile_name = self.profile_names.get(pid_str, f"Profile {pid_str}")

        worker = ClickAdsWorker(
            profile_id=worker_profile_id,
            data_list=data_list,
            device_type=device_type,
            scroll_duration_min=scroll_duration_min,
            scroll_duration_max=scroll_duration_max,
            window_args={'width': width, 'height': height, 'scale': scale, 'total': self.profile_count, 'is_mobile': is_mobile},
            profile_name=profile_name,
            max_retry_on_error=max_retry_on_error,
            restart_mode=restart_mode,
            restart_interval_minutes=restart_interval_minutes,
            api_base_url=getattr(self, 'api_base_url', '')
        )


        worker.log_signal.connect(self.log)
        worker.status_signal.connect(lambda status, r=int(profile_id)-1: self.update_status(r, status))
        worker.action_signal.connect(lambda action, r=int(profile_id)-1: self.update_action(r, action))
        
        if hasattr(worker, 'click_tracked'):
            worker.click_tracked.connect(self.track_click)

        if hasattr(worker, 'restart_needed'):
            worker.restart_needed.connect(lambda pid: self.handle_worker_restart(pid))
        
        worker.finished.connect(lambda r=int(profile_id)-1: self.on_worker_finished(r))
        
        worker.start()
        self.workers[pid_str] = worker
        self.update_status(int(profile_id)-1, "Starting")

    def stop_single_worker(self, profile_id):
        if str(profile_id) in self.workers:
            self.workers[str(profile_id)].stop()
            self.log(f"Stopping Profile {profile_id}...")
            # Status update will happen via signal or finished
        else:
            self.log(f"Profile {profile_id} is not running.")

    def clear_profile_chrome(self, profile_id):
        """Xóa cookie/cache/localStorage Chrome của 1 profile (profile phải đang dừng)."""
        pid_str = str(profile_id)
        if pid_str in self.workers and self.workers[pid_str].isRunning():
            self.log(f"Profile {pid_str} is running. Stop it before clearing Chrome data.")
            return
        if pid_str in self.clear_workers and self.clear_workers[pid_str].isRunning():
            self.log(f"Profile {pid_str} is already being cleared.")
            return

        api_base_url = getattr(self, 'api_base_url', '')
        if not api_base_url:
            self.log("Set the Browser API URL in Settings first.")
            return

        worker_profile_id = self._resolve_api_profile_id(pid_str)
        profile_name = self.profile_names.get(pid_str, f"Profile {pid_str}")
        row = int(profile_id) - 1

        clear_worker = ClearChromeWorker(worker_profile_id, api_base_url, profile_name=profile_name)
        clear_worker.log_signal.connect(self.log)
        clear_worker.finished_signal.connect(
            lambda pid, success, r=row: self._on_clear_chrome_finished(pid_str, r, success)
        )

        status_item = self.table.item(row, 2)
        if status_item:
            status_item.setText("Clearing...")
            status_item.setForeground(Qt.blue)

        self.clear_workers[pid_str] = clear_worker
        clear_worker.start()

    def _on_clear_chrome_finished(self, pid_str, row, success):
        self.clear_workers.pop(pid_str, None)
        status_item = self.table.item(row, 2)
        if status_item:
            status_item.setText("Idle" if success else "Error")
            status_item.setForeground(Qt.gray if success else Qt.red)
        self.log(f"Clear Chrome {'done' if success else 'failed'} for Profile {pid_str}.")

    def clear_selected_profiles(self):
        selected = [
            i + 1 for i in range(self.profile_count)
            if self.table.item(i, 0) and self.table.item(i, 0).checkState() == Qt.Checked
        ]
        if not selected:
            self.log("No profile selected. Tick the checkbox next to a profile before clearing.")
            return

        self.log(f"Clearing Chrome data for {len(selected)} selected profile(s)...")
        for profile_id in selected:
            self.clear_profile_chrome(profile_id)

    def update_status(self, row, status):
        item = self.table.item(row, 2)
        if item:
            item.setText(status)
            if status in ["Starting", "Initializing..."]:
                item.setForeground(Qt.blue)
            elif status == "Error":
                item.setForeground(Qt.red)
            elif status == "Stopped":
                item.setForeground(Qt.gray)
            else:
                item.setForeground(Qt.darkGreen)
            
        # Update Toggle Button (Column 4 - first button in controls widget)
        controls_widget = self.table.cellWidget(row, 4)
        if controls_widget:
            # Find the first button (Start/Stop button)
            layout = controls_widget.layout()
            if layout and layout.count() > 0:
                btn = layout.itemAt(0).widget()
                if isinstance(btn, QPushButton):
                    if status in ["Stopped", "Error", "Idle"]:
                        btn.setText("Start")
                        btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 5px;")
                    else:
                        btn.setText("Stop")
                        btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 5px;")

    def update_action(self, row, action):
        item = self.table.item(row, 3)
        if item:
            item.setText(action)

    def on_worker_finished(self, row):
        self.update_status(row, "Stopped")

    def handle_worker_restart(self, profile_id):
        """Handle auto restart when worker requests it"""
        self.log(f"Auto restart requested for Profile {profile_id}. Restarting...")
        # Wait a bit before restarting
        time.sleep(2)
        # Start worker again (will auto get new IP)
        self.start_single_worker(int(profile_id))
    def on_schedule_enabled_changed(self):
        self.schedule_enabled = self.schedule_enable_check.isChecked()
        self.save_data()
        self.update_schedule_status()
        if self.schedule_enabled:
            self.log("Schedule enabled. Workers will start automatically at the scheduled time.")
        else:
            self.log("Schedule disabled.")
    
    def update_schedule_status(self):
        if not hasattr(self, 'schedule_status_label'):
            return
        
        t = {
            "English": {
                "schedule_status_active": "Status: Active - Will start at",
                "schedule_status_inactive": "Status: Inactive",
            },
            "Vietnamese": {
                "schedule_status_active": "Trạng thái: Đang hoạt động - Sẽ chạy lúc",
                "schedule_status_inactive": "Trạng thái: Không hoạt động",
            }
        }
        
        lang_texts = t.get(self.ui_lang, t["English"])
        
        if self.schedule_enable_check.isChecked():
            schedule_time_str = self.schedule_time_edit.time().toString("HH:mm")
            status_text = f"{lang_texts['schedule_status_active']} {schedule_time_str}"
            if self.schedule_daily_check.isChecked():
                status_text += " (Daily)" if self.ui_lang == "English" else " (Hàng ngày)"
            self.schedule_status_label.setText(status_text)
        else:
            self.schedule_status_label.setText(lang_texts['schedule_status_inactive'])
    
    def check_schedule(self):
        """Check if it's time to start workers based on schedule"""
        if not self.schedule_enable_check.isChecked():
            return
        
        # Don't start if workers are already running
        if any(w.isRunning() for w in self.workers.values()):
            return
        
        current_time = datetime.datetime.now()
        schedule_time = self.schedule_time_edit.time()
        scheduled_datetime = datetime.datetime.combine(
            current_time.date(),
            datetime.time(schedule_time.hour(), schedule_time.minute())
        )
        
        # Check if we're within 1 minute of the scheduled time
        time_diff = abs((current_time - scheduled_datetime).total_seconds())
        
        if time_diff <= 60:  # Within 1 minute
            # Check if we've already run today (for daily schedule)
            if self.schedule_daily_check.isChecked():
                today = current_time.date().isoformat()
                if self.schedule_last_run == today:
                    return  # Already ran today
                self.schedule_last_run = today
            else:
                # One-time schedule - check if we've already run
                if self.schedule_last_run is not None:
                    return  # Already ran
                self.schedule_last_run = current_time.isoformat()
            
            self.save_data()
            self.log(f"Schedule triggered! Starting all workers at {schedule_time.toString('HH:mm')}...")
            self.start_all_workers()

    def apply_language_settings(self):
        new_ui_lang = self.ui_lang_combo.currentText()
        new_name_lang = self.name_gen_combo.currentText()
        
        self.ui_lang = new_ui_lang
        self.name_lang = new_name_lang
        
        self.save_data()
        self.update_ui_text()
        self.update_help_text()
        QMessageBox.information(self, "Success", "Language settings saved.")

    def update_ui_text(self):
        # Comprehensive translation dictionary
        texts = {
            "English": {
                # Buttons
                "start_all": "Run Selected",
                "stop_all": "Stop All",
                "select_all": "Select All",
                "clear_selected": "Clear Selected",
                "delete_profile": "Delete",
                "save_settings": "Save All Settings",
                "save_lang": "Save & Apply Language",
                # Tabs
                "dashboard": "Dashboard",
                "settings": "Settings",
                "history_tab": "History",
                # Table Headers
                "col_select": "",
                "col_name": "Profile Name",
                "col_status": "Status",
                "col_action": "Last Action",
                "col_controls": "Controls",
                # Settings - Window
                "win_group": "Browser Window",
                "width_label": "Width:",
                "height_label": "Height:",
                "scale_label": "Scale:",
                # Settings - Language
                "lang_group": "Language Settings",
                "ui_lang_label": "Interface Language:",
                "name_lang_label": "Profile Name Language:",
                # Settings - Schedule
                "schedule_group": "Schedule",
                "schedule_enable": "Enable Scheduled Start",
                "schedule_time_label": "Start Time:",
                "schedule_daily": "Repeat Daily",
                # Help Tab
                "help_tab": "Help",
            },
            "Vietnamese": {
                # Buttons
                "start_all": "Chạy Đã Chọn",
                "stop_all": "Dừng Tất Cả",
                "select_all": "Chọn Tất Cả",
                "clear_selected": "Xóa Chrome Đã Chọn",
                "delete_profile": "Xóa",
                "save_settings": "Lưu Toàn Bộ",
                "save_lang": "Lưu & Áp Dụng",
                # Tabs
                "dashboard": "Bảng Điều Khiển",
                "settings": "Cài Đặt",
                "history_tab": "Lịch Sử",
                # Table Headers
                "col_select": "",
                "col_name": "Tên Profile",
                "col_status": "Trạng Thái",
                "col_action": "Hoạt Động",
                "col_controls": "Điều Khiển",
                # Settings - Window
                "win_group": "Cửa Sổ Trình Duyệt",
                "width_label": "Rộng:",
                "height_label": "Cao:",
                "scale_label": "Tỷ Lệ:",
                # Settings - Language
                "lang_group": "Cài Đặt Ngôn Ngữ",
                "ui_lang_label": "Ngôn ngữ giao diện:",
                "name_lang_label": "Ngôn ngữ tên profile:",
                # Settings - Schedule
                "schedule_group": "Hẹn Giờ",
                "schedule_enable": "Bật Hẹn Giờ Chạy",
                "schedule_time_label": "Giờ Bắt Đầu:",
                "schedule_daily": "Lặp Lại Hàng Ngày",
                # Help Tab
                "help_tab": "Hướng Dẫn",
            }
        }
        
        t = texts.get(self.ui_lang, texts["English"])
        
        # Buttons
        self.start_all_btn.setText(t["start_all"])
        self.stop_all_btn.setText(t["stop_all"])
        self.select_all_btn.setText(t["select_all"])
        self.clear_selected_btn.setText(t["clear_selected"])

        self.save_settings_btn.setText(t["save_settings"])
        self.save_lang_btn.setText(t["save_lang"])
        
        # Tabs
        self.tabs.setTabText(0, t["dashboard"])
        self.tabs.setTabText(1, "Click Ads") # Keep static name for now
        self.tabs.setTabText(2, t["settings"])
        self.tabs.setTabText(3, t["history_tab"])
        self.tabs.setTabText(4, t["help_tab"])
        
        # Table Headers
        self.table.setHorizontalHeaderLabels([
            t["col_select"], t["col_name"], t["col_status"],
            t["col_action"], t["col_controls"]
        ])
        
        # Settings
        self.win_group.setTitle(t["win_group"])
        self.width_label.setText(t["width_label"])
        self.height_label.setText(t["height_label"])
        self.scale_label.setText(t["scale_label"])
        
        self.lang_group.setTitle(t["lang_group"])
        self.ui_lang_label.setText(t["ui_lang_label"])
        self.name_lang_label.setText(t["name_lang_label"])
        
        # Schedule
        self.schedule_group.setTitle(t["schedule_group"])
        self.schedule_enable_check.setText(t["schedule_enable"])
        self.schedule_time_label.setText(t["schedule_time_label"])
        self.schedule_daily_check.setText(t["schedule_daily"])

    
    def update_help_text(self):
        """Update help text based on current language"""
        if not hasattr(self, 'help_text'):
            return
        
        help_content = {
            "English": """
<h2>User Guide - Click Ads Tool</h2>

<h3>1. Dashboard Tab</h3>
<p><b>Profile Management:</b></p>
<ul>
    <li><b>Load Profiles:</b> Click "Load Profiles from API" to import profiles from OmniLogin</li>
    <li><b>Select Profiles:</b> Tick the checkbox on each row (or "Select All") to choose which profiles to run</li>
    <li><b>Edit Profile:</b> Click on the Profile Name field to rename it directly in the table</li>
    <li><b>Delete Profile:</b> Click "Delete" button in the Controls column</li>
    <li><b>Start/Stop:</b> Use "Start" or "Stop" button for individual profiles, or tick checkboxes and click "Run Selected" to run several at once ("Stop All" stops everything running)</li>
    <li><b>Clear Chrome:</b> Click "Clear" on a row (or "Clear Selected") to wipe that profile's cookies/cache/localStorage - profile must be stopped first</li>
</ul>

<p><b>Profile Configuration:</b></p>
<ul>
    <li><b>Profile Name:</b> Edit directly in the table</li>
    <li><b>Proxy:</b> Format: IP:Port (e.g., 117.7.145.57:21035). Can be set manually or auto-fetched from proxy service</li>
    <li><b>Cookie:</b> Paste Netscape or JSON format cookie (optional)</li>
    <li><b>Proxy Service:</b> Each profile can have its own TMProxy config (API key, location, ISP settings)</li>
</ul>

<h3>2. Click Ads Tab</h3>
<p><b>Input Format:</b></p>
<ul>
    <li>Enter keywords and domains in format: <code>keyword|https://domain.com</code></li>
    <li>One entry per line</li>
    <li>Example: <code>diệt mối đà nẵng|https://dietcontrungsaonam.com</code></li>
</ul>

<p><b>Settings:</b></p>
<ul>
    <li><b>Device Type:</b> Choose PC or Mobile mode</li>
    <li><b>Scroll Duration:</b> Time (in seconds) to browse the website after clicking ad (5-300 seconds)</li>
</ul>

<h3>3. Settings Tab</h3>
<p><b>Browser Window:</b></p>
<ul>
    <li><b>Width/Height:</b> Adjust browser window size</li>
    <li><b>Scale:</b> Adjust display scale (0.1 - 3.0)</li>
    <li><b>Mobile Mode:</b> Enable mobile view</li>
</ul>

<p><b>Schedule:</b></p>
<ul>
    <li>Enable scheduled start to automatically run profiles at a specific time</li>
    <li>Set start time (HH:mm format)</li>
    <li>Enable "Repeat Daily" for daily automation</li>
</ul>

<p><b>Language Settings:</b></p>
<ul>
    <li>Choose interface language (English/Vietnamese)</li>
    <li>Choose profile name generation language</li>
</ul>

<h3>4. History Tab</h3>
<p>View click history for all profiles:</p>
<ul>
    <li>See which domains were clicked by each profile</li>
    <li>View click count and last click time</li>
    <li>Clear history if needed</li>
</ul>

<h3>5. How It Works</h3>
<ol>
    <li><b>Configure Profiles:</b>
        <ul>
            <li>Load profiles from OmniLogin (proxy is configured there, per profile)</li>
            <li>Add cookies if needed (optional)</li>
        </ul>
    </li>
    <li><b>Setup Click Ads:</b>
        <ul>
            <li>Enter keywords and target domains in "Click Ads" tab</li>
            <li>Configure device type (PC/Mobile) and scroll duration</li>
        </ul>
    </li>
    <li><b>Configure Settings:</b>
        <ul>
            <li>Set browser window size and scale</li>
            <li>Set up schedule if needed</li>
        </ul>
    </li>
    <li><b>Start Profiles:</b>
        <ul>
            <li>Click "Start" on individual profiles, or tick checkboxes and click "Run Selected"</li>
            <li>Bot will automatically:
                <ul>
                    <li>Open Chrome browser with configured proxy</li>
                    <li>Search Google for keywords</li>
                    <li>Find and click ads matching target domains</li>
                    <li>Browse the website (scroll and random clicks)</li>
                </ul>
            </li>
        </ul>
    </li>
</ol>

<h3>Important Notes</h3>
<ul>
    <li>Proxy is managed in OmniLogin directly, per profile - not in this app</li>
    <li>Don't run too many profiles simultaneously to avoid detection</li>
    <li>Monitor the log area for status updates</li>
    <li>Stop profiles before closing the application</li>
    <li>Check History tab to see click statistics</li>
</ul>

<p><b>Created by: @huyit32</b></p>
            """,
            "Vietnamese": """
<h2>Hướng Dẫn Sử Dụng - Click Ads Tool</h2>

<h3>1. Tab Bảng Điều Khiển</h3>
<p><b>Quản Lý Profile:</b></p>
<ul>
    <li><b>Tải Profile:</b> Nhấn "Load Profiles from API" để nạp profile từ OmniLogin</li>
    <li><b>Chọn Profile:</b> Tích vào ô chọn ở mỗi dòng (hoặc "Chọn Tất Cả") để chọn profile muốn chạy</li>
    <li><b>Sửa Profile:</b> Nhấn vào ô Tên Profile để đổi tên trực tiếp trong bảng</li>
    <li><b>Xóa Profile:</b> Nhấn nút "Xóa" trong cột Điều Khiển</li>
    <li><b>Chạy/Dừng:</b> Dùng nút "Start"/"Stop" cho từng profile, hoặc tích chọn rồi nhấn "Chạy Đã Chọn" để chạy nhiều profile cùng lúc ("Dừng Tất Cả" sẽ dừng mọi profile đang chạy)</li>
    <li><b>Xóa Chrome:</b> Nhấn nút "Clear" trên từng dòng (hoặc "Xóa Chrome Đã Chọn") để xóa cookie/cache/localStorage của profile đó - profile phải đang dừng trước</li>
</ul>

<p><b>Cấu Hình Profile:</b></p>
<ul>
    <li><b>Tên Profile:</b> Sửa trực tiếp trong bảng</li>
    <li><b>Proxy:</b> Định dạng: IP:Port (ví dụ: 117.7.145.57:21035). Có thể nhập thủ công hoặc tự động lấy từ dịch vụ proxy</li>
    <li><b>Cookie:</b> Dán cookie định dạng Netscape hoặc JSON (tùy chọn)</li>
    <li><b>Dịch Vụ Proxy:</b> Mỗi profile có thể có cấu hình TMProxy riêng (API key, location, ISP)</li>
</ul>

<h3>2. Tab Click Ads</h3>
<p><b>Định Dạng Nhập:</b></p>
<ul>
    <li>Nhập từ khóa và domain theo format: <code>từ khóa|https://domain.com</code></li>
    <li>Mỗi dòng một entry</li>
    <li>Ví dụ: <code>diệt mối đà nẵng|https://dietcontrungsaonam.com</code></li>
</ul>

<p><b>Cài Đặt:</b></p>
<ul>
    <li><b>Loại Thiết Bị:</b> Chọn chế độ PC hoặc Mobile</li>
    <li><b>Thời Gian Lướt:</b> Thời gian (giây) để duyệt website sau khi click quảng cáo (5-300 giây)</li>
</ul>

<h3>3. Tab Cài Đặt</h3>
<p><b>Cửa Sổ Trình Duyệt:</b></p>
<ul>
    <li><b>Rộng/Cao:</b> Điều chỉnh kích thước cửa sổ trình duyệt</li>
    <li><b>Tỷ Lệ:</b> Điều chỉnh tỷ lệ hiển thị (0.1 - 3.0)</li>
    <li><b>Chế Độ Di Động:</b> Bật chế độ xem mobile</li>
</ul>

<p><b>Hẹn Giờ:</b></p>
<ul>
    <li>Bật hẹn giờ để tự động chạy profiles vào thời gian cụ thể</li>
    <li>Đặt giờ bắt đầu (định dạng HH:mm)</li>
    <li>Bật "Lặp Lại Hàng Ngày" để tự động hóa hàng ngày</li>
</ul>

<p><b>Cài Đặt Ngôn Ngữ:</b></p>
<ul>
    <li>Chọn ngôn ngữ giao diện (Tiếng Anh/Tiếng Việt)</li>
    <li>Chọn ngôn ngữ tạo tên profile</li>
</ul>

<h3>4. Tab Lịch Sử</h3>
<p>Xem lịch sử click của tất cả profiles:</p>
<ul>
    <li>Xem domain nào đã được click bởi profile nào</li>
    <li>Xem số lần click và thời gian click cuối cùng</li>
    <li>Xóa lịch sử nếu cần</li>
</ul>

<h3>5. Cách Hoạt Động</h3>
<ol>
    <li><b>Cấu Hình Profiles:</b>
        <ul>
            <li>Nạp profiles từ OmniLogin (proxy được cấu hình sẵn bên đó, theo từng profile)</li>
            <li>Thêm cookies nếu cần (tùy chọn)</li>
        </ul>
    </li>
    <li><b>Thiết Lập Click Ads:</b>
        <ul>
            <li>Nhập từ khóa và domain đích trong tab "Click Ads"</li>
            <li>Cấu hình loại thiết bị (PC/Mobile) và thời gian lướt</li>
        </ul>
    </li>
    <li><b>Cấu Hình Settings:</b>
        <ul>
            <li>Đặt kích thước và tỷ lệ cửa sổ trình duyệt</li>
            <li>Thiết lập hẹn giờ nếu cần</li>
        </ul>
    </li>
    <li><b>Chạy Profiles:</b>
        <ul>
            <li>Nhấn "Start" trên từng profile, hoặc tích chọn rồi nhấn "Chạy Đã Chọn"</li>
            <li>Bot sẽ tự động:
                <ul>
                    <li>Mở Chrome với proxy đã cấu hình</li>
                    <li>Tìm kiếm Google với từ khóa</li>
                    <li>Tìm và click quảng cáo khớp với domain đích</li>
                    <li>Duyệt website (scroll và click ngẫu nhiên)</li>
                </ul>
            </li>
        </ul>
    </li>
</ol>

<h3>Lưu Ý Quan Trọng</h3>
<ul>
    <li>Proxy được quản lý trực tiếp trong OmniLogin, theo từng profile - không phải trong app này</li>
    <li>Không chạy quá nhiều profiles cùng lúc để tránh bị phát hiện</li>
    <li>Theo dõi vùng log để cập nhật trạng thái</li>
    <li>Dừng profiles trước khi đóng ứng dụng</li>
    <li>Kiểm tra tab Lịch Sử để xem thống kê click</li>
</ul>

<p><b>Được tạo bởi: @huyit32</b></p>
            """
        }
        
        lang = getattr(self, 'ui_lang', 'English')
        content = help_content.get(lang, help_content['English'])
        self.help_text.setHtml(content)
    # ==================== HISTORY METHODS ====================
    
    def load_history(self):
        """Load click history from history.json"""
        try:
            if os.path.exists("history.json"):
                with open("history.json", "r", encoding='utf-8') as f:
                    self.click_history = json.load(f)
        except Exception as e:
            self.log(f"Error loading history: {e}")
            self.click_history = {}
    
    def save_history(self):
        """Save click history to history.json"""
        try:
            with open("history.json", "w", encoding='utf-8') as f:
                json.dump(self.click_history, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Error saving history: {e}")
    
    def track_click(self, profile_id, domain):
        """Track an ad click for history"""
        import datetime
        
        # Initialize profile history if not exists
        if profile_id not in self.click_history:
            self.click_history[profile_id] = {}
        
        # Initialize domain history if not exists  
        if domain not in self.click_history[profile_id]:
            self.click_history[profile_id][domain] = {'count': 0, 'last_time': ''}
        
        # Increment click count
        self.click_history[profile_id][domain]['count'] += 1
        self.click_history[profile_id][domain]['last_time'] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Save and update display
        self.save_history()
        self.update_history_table()
        
        profile_name = self.profile_names.get(profile_id, f"Profile {profile_id}")
        count = self.click_history[profile_id][domain]['count']
        self.log(f"[{profile_name}] Clicked '{domain}' - Total: {count} times")
    
    def update_history_table(self):
        """Update history table display"""
        self.history_table.setRowCount(0)
        
        row = 0
        for profile_id, domains in self.click_history.items():
            profile_name = self.profile_names.get(profile_id, f"Profile {profile_id}")
            
            for domain, data in domains.items():
                self.history_table.insertRow(row)
                
                # Profile Name
                self.history_table.setItem(row, 0, QTableWidgetItem(profile_name))
                
                # Domain
                self.history_table.setItem(row, 1, QTableWidgetItem(domain))
                
                # Click Count
                count_item = QTableWidgetItem(str(data['count']))
                count_item.setTextAlignment(Qt.AlignCenter)
                self.history_table.setItem(row, 2, count_item)
                
                # Last Click Time
                self.history_table.setItem(row, 3, QTableWidgetItem(data['last_time']))
                
                row += 1
    
    def clear_history(self):
        """Clear all click history"""
        reply = QMessageBox.question(
            self,
            "Confirm Clear",
            "Are you sure you want to clear all click history?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            self.click_history = {}
            self.save_history()
            self.update_history_table()
            self.log("History cleared.")
