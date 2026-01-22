from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox, QCheckBox, QTabWidget, QComboBox,
                             QTimeEdit, QDialog, QDialogButtonBox)
from PyQt5.QtCore import pyqtSlot, Qt, QTimer

from core.click_ads_worker import ClickAdsWorker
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
        self.profile_proxy_services = data.get("proxy_services", {})  # Proxy service config per profile
        self.profile_count = data.get("count", 5)
        self.profile_settings = data.get("settings", {"width": 500, "height": 600, "scale": 0.7})
        self.click_ads_data = data.get("click_ads_data", "")
        self.click_ads_settings = data.get("click_ads_settings", {
            "device_type": "PC", 
            "scroll_duration": 10,
            "max_captcha_before_restart": 3,
            "max_clicks_before_restart": 20,
            "min_restart_interval": 300,  # 5 minutes in seconds
            "max_retry_on_error": 3,  # Max retries when encountering proxy/network errors
            "auto_rotate_on_proxy_error": True  # Auto rotate IP when proxy error occurs
        })
        
        self.ui_lang = data.get("ui_lang", "English")
        self.name_lang = data.get("name_lang", "English")
        self.schedule_enabled = data.get("schedule_enabled", False)
        self.schedule_time = data.get("schedule_time", "09:00")
        self.schedule_daily = data.get("schedule_daily", False)
        self.schedule_last_run = data.get("schedule_last_run", None)
        
        # CapSolver API Key
        self.capsolver_api_key = data.get("capsolver_api_key", "")
        print(f"[DEBUG MAINWINDOW] Loaded CapSolver API key from file: '{self.capsolver_api_key[:20] if self.capsolver_api_key else 'EMPTY'}...'")

        # Proxy Service Settings
        self.proxy_service_type = data.get("proxy_service_type", "None")
        self.proxy_api_key = data.get("proxy_api_key", "")
        self.proxy_region = data.get("proxy_region", "random")
        self.proxy_province_id = data.get("proxy_province_id", -1)
        self.proxy_auto_rotate = data.get("proxy_auto_rotate", False)
        self.proxy_rotate_interval = data.get("proxy_rotate_interval", 30)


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
        
        self.start_all_btn = QPushButton("Start All")
        self.start_all_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        self.start_all_btn.clicked.connect(self.start_all_workers)
        
        self.stop_all_btn = QPushButton("Stop All")
        self.stop_all_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
        self.stop_all_btn.clicked.connect(self.stop_all_workers)
        
        self.add_profile_btn = QPushButton("+ Add Profile")
        self.add_profile_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 10px;")
        self.add_profile_btn.clicked.connect(self.add_profile)
        
        control_layout.addWidget(self.start_all_btn)
        control_layout.addWidget(self.stop_all_btn)
        control_layout.addWidget(self.add_profile_btn)
        self.dashboard_layout.addLayout(control_layout)

        
        # Accounts Table
        self.table = QTableWidget()
        self.table.setColumnCount(6) 
        self.table.setHorizontalHeaderLabels(["Profile Name", "Status", "Last Action", "Proxy (IP:Port)", "Cookie (Netscape/JSON)", "Controls"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeToContents)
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
        
        self.scroll_duration_label = QLabel("Scroll Duration (s):")
        row1_layout.addWidget(self.scroll_duration_label)
        self.scroll_duration_spin = QSpinBox()
        self.scroll_duration_spin.setRange(5, 300)
        self.scroll_duration_spin.setValue(self.click_ads_settings.get("scroll_duration", 10))
        row1_layout.addWidget(self.scroll_duration_spin)
        row1_layout.addStretch()
        click_settings_layout.addLayout(row1_layout)
        
        # Second row: IP Rotation Settings
        ip_rotation_label = QLabel("IP Rotation Settings (Auto Restart):")
        ip_rotation_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        click_settings_layout.addWidget(ip_rotation_label)
        
        row2_layout = QHBoxLayout()
        self.captcha_restart_label = QLabel("Max CAPTCHAs before restart:")
        row2_layout.addWidget(self.captcha_restart_label)
        self.captcha_restart_spin = QSpinBox()
        self.captcha_restart_spin.setRange(1, 10)
        self.captcha_restart_spin.setValue(self.click_ads_settings.get("max_captcha_before_restart", 3))
        self.captcha_restart_spin.setToolTip("Restart browser with new IP after this many consecutive CAPTCHAs")
        row2_layout.addWidget(self.captcha_restart_spin)
        row2_layout.addStretch()
        click_settings_layout.addLayout(row2_layout)
        
        row3_layout = QHBoxLayout()
        self.clicks_restart_label = QLabel("Max clicks before restart:")
        row3_layout.addWidget(self.clicks_restart_label)
        self.clicks_restart_spin = QSpinBox()
        self.clicks_restart_spin.setRange(5, 100)
        self.clicks_restart_spin.setValue(self.click_ads_settings.get("max_clicks_before_restart", 20))
        self.clicks_restart_spin.setToolTip("Restart browser with new IP after this many ad clicks")
        row3_layout.addWidget(self.clicks_restart_spin)
        row3_layout.addStretch()
        click_settings_layout.addLayout(row3_layout)
        
        row4_layout = QHBoxLayout()
        self.min_interval_label = QLabel("Min restart interval (minutes):")
        row4_layout.addWidget(self.min_interval_label)
        self.min_interval_spin = QSpinBox()
        self.min_interval_spin.setRange(1, 60)
        self.min_interval_spin.setValue(self.click_ads_settings.get("min_restart_interval", 300) // 60)  # Convert seconds to minutes
        self.min_interval_spin.setToolTip("Minimum time (in minutes) between automatic restarts")
        row4_layout.addWidget(self.min_interval_spin)
        row4_layout.addStretch()
        click_settings_layout.addLayout(row4_layout)
        
        # Third section: Error Handling Settings
        error_handling_label = QLabel("Error Handling Settings:")
        error_handling_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        click_settings_layout.addWidget(error_handling_label)
        
        row5_layout = QHBoxLayout()
        self.max_retry_label = QLabel("Max retries on proxy/network error:")
        row5_layout.addWidget(self.max_retry_label)
        self.max_retry_spin = QSpinBox()
        self.max_retry_spin.setRange(1, 10)
        self.max_retry_spin.setValue(self.click_ads_settings.get("max_retry_on_error", 3))
        self.max_retry_spin.setToolTip("Number of times to retry when encountering proxy authentication or network errors")
        row5_layout.addWidget(self.max_retry_spin)
        row5_layout.addStretch()
        click_settings_layout.addLayout(row5_layout)
        
        row6_layout = QHBoxLayout()
        self.auto_rotate_on_error_checkbox = QCheckBox("Auto rotate IP on proxy error")
        self.auto_rotate_on_error_checkbox.setChecked(self.click_ads_settings.get("auto_rotate_on_proxy_error", True))
        self.auto_rotate_on_error_checkbox.setToolTip("Automatically get new IP/proxy when proxy authentication error occurs")
        row6_layout.addWidget(self.auto_rotate_on_error_checkbox)
        row6_layout.addStretch()
        click_settings_layout.addLayout(row6_layout)
        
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
        
        # --- CapSolver Settings ---
        self.capsolver_group = QGroupBox("CapSolver API (reCAPTCHA Bypass)")
        capsolver_layout = QVBoxLayout()
        
        # API Key Input
        api_key_layout = QHBoxLayout()
        self.capsolver_label = QLabel("API Key:")
        api_key_layout.addWidget(self.capsolver_label)
        
        self.capsolver_api_key_input = QLineEdit()
        self.capsolver_api_key_input.setPlaceholderText("Enter your CapSolver API key")
        self.capsolver_api_key_input.setEchoMode(QLineEdit.Password)
        api_key_layout.addWidget(self.capsolver_api_key_input)
        capsolver_layout.addLayout(api_key_layout)
        
        # Description
        self.capsolver_desc = QLabel("Get API key from capsolver.com | Used to bypass Google reCAPTCHA")
        self.capsolver_desc.setStyleSheet("color: gray; font-size: 9px;")
        capsolver_layout.addWidget(self.capsolver_desc)
        
        self.capsolver_group.setLayout(capsolver_layout)
        settings_tab_layout.addWidget(self.capsolver_group)
        
        # Set loaded API key
        self.capsolver_api_key_input.setText(self.capsolver_api_key)
        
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
        if self.capsolver_api_key:
            self.log(f"CapSolver Key loaded: ...{self.capsolver_api_key[-6:]}")
        else:
            self.log("CapSolver Key: Not set")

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
            "proxy_services": {},
            "proxy_service_type": "None",
            "proxy_api_key": "",
            "proxy_region": "random",
            "proxy_province_id": -1,
            "proxy_auto_rotate": False,
            "proxy_rotate_interval": 30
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
                "proxy_services": self.profile_proxy_services,
                "ui_lang": getattr(self, "ui_lang", "English"),
                "name_lang": getattr(self, "name_lang", "English"),
                "schedule_enabled": self.schedule_enable_check.isChecked(),
                "schedule_time": schedule_time_str,
                "schedule_daily": self.schedule_daily_check.isChecked(),
                "schedule_last_run": getattr(self, "schedule_last_run", None),
                "click_ads_data": self.click_ads_data,
                "click_ads_settings": self.click_ads_settings,
                "capsolver_api_key": self.capsolver_api_key_input.text(),
                "proxy_service_type": self.proxy_service_type,
                "proxy_api_key": self.proxy_api_key,
                "proxy_region": self.proxy_region,
                "proxy_province_id": self.proxy_province_id,
                "proxy_auto_rotate": self.proxy_auto_rotate,
                "proxy_rotate_interval": self.proxy_rotate_interval,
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
        self.click_ads_settings["scroll_duration"] = self.scroll_duration_spin.value()
        self.click_ads_settings["max_captcha_before_restart"] = self.captcha_restart_spin.value()
        self.click_ads_settings["max_clicks_before_restart"] = self.clicks_restart_spin.value()
        self.click_ads_settings["min_restart_interval"] = self.min_interval_spin.value() * 60  # Convert minutes to seconds
        self.click_ads_settings["max_retry_on_error"] = self.max_retry_spin.value()
        self.click_ads_settings["auto_rotate_on_proxy_error"] = self.auto_rotate_on_error_checkbox.isChecked()
        self.save_data()
        self.log("Click Ads settings saved.")


    def save_settings(self):
        # Update capsolver API key from input
        self.capsolver_api_key = self.capsolver_api_key_input.text()
        
        # We just call save_data to persist everything
        self.save_data()
        self.schedule_enabled = self.schedule_enable_check.isChecked()
        self.schedule_time = self.schedule_time_edit.time().toString("HH:mm")
        self.schedule_daily = self.schedule_daily_check.isChecked()
        self.update_schedule_status()
        self.log("Settings saved.")
    
    def open_proxy_config_dialog(self, profile_id: int):
        """Open dialog to configure proxy service for a specific profile"""
        dialog = QDialog(self)
        dialog.setWindowTitle(f"Proxy Service Config - Profile {profile_id}")
        dialog.setMinimumWidth(600)
        dialog.setMinimumHeight(400)
        
        layout = QVBoxLayout(dialog)
        
        # Get current config for this profile
        profile_id_str = str(profile_id)
        current_config = self.profile_proxy_services.get(profile_id_str, {
            "type": "None",
            "api_key": "",
            "region": "random",
            "province_id": -1,
            "province_name": "Random",
            "location_id": 0,
            "location_name": "Random",
            "isp_id": 0,
            "isp_name": "Random",
            "auto_rotate": False,
            "rotate_interval": 30
        })
        
        # Proxy Type
        type_layout = QHBoxLayout()
        type_layout.addWidget(QLabel("Proxy Type:"))
        proxy_type_combo = QComboBox()
        proxy_type_combo.addItems(["None", "KiotProxy", "WWProxy", "TMProxy"])
        proxy_type_combo.setCurrentText(current_config.get("type", "None"))
        type_layout.addWidget(proxy_type_combo)
        layout.addLayout(type_layout)
        
        # API Key
        api_key_layout = QHBoxLayout()
        api_key_layout.addWidget(QLabel("API Key:"))
        api_key_input = QLineEdit()
        api_key_input.setPlaceholderText("Enter API key")
        api_key_input.setEchoMode(QLineEdit.Password)
        api_key_input.setText(current_config.get("api_key", ""))
        api_key_layout.addWidget(api_key_input)
        layout.addLayout(api_key_layout)
        
        # Region (KiotProxy)
        region_layout = QHBoxLayout()
        region_label = QLabel("Region (KiotProxy):")
        region_combo = QComboBox()
        region_combo.addItems(["random", "bac", "trung", "nam"])
        region_combo.setCurrentText(current_config.get("region", "random"))
        region_layout.addWidget(region_label)
        region_layout.addWidget(region_combo)
        layout.addLayout(region_layout)
        
        # Province (WWProxy) - ComboBox instead of SpinBox
        province_layout = QHBoxLayout()
        province_label = QLabel("Province (WWProxy):")
        province_combo = QComboBox()
        province_combo.setEditable(False)
        # Add "Random" option first
        province_combo.addItem("Random (-1)", -1)
        province_layout.addWidget(province_label)
        province_layout.addWidget(province_combo)
        layout.addLayout(province_layout)
        
        # Location (TMProxy) - ComboBox instead of SpinBox
        location_layout = QHBoxLayout()
        location_label = QLabel("Location (TMProxy):")
        location_combo = QComboBox()
        location_combo.setEditable(False)
        # Add "Random" option first
        location_combo.addItem("Random (0)", 0)
        location_layout.addWidget(location_label)
        location_layout.addWidget(location_combo)
        layout.addLayout(location_layout)
        
        # ISP (TMProxy) - ComboBox instead of SpinBox
        isp_layout = QHBoxLayout()
        isp_label = QLabel("ISP (TMProxy):")
        isp_combo = QComboBox()
        isp_combo.setEditable(False)
        # Add "Random" option first
        isp_combo.addItem("Random (0)", 0)
        isp_layout.addWidget(isp_label)
        isp_layout.addWidget(isp_combo)
        layout.addLayout(isp_layout)
        
        # Loading label for async operations
        loading_label = QLabel("Loading...")
        loading_label.setVisible(False)
        loading_label.setStyleSheet("color: blue;")
        layout.addWidget(loading_label)
        
        # Function to load WWProxy provinces
        def load_wwproxy_provinces():
            if proxy_type_combo.currentText() != "WWProxy":
                return
            
            loading_label.setText("Loading provinces...")
            loading_label.setVisible(True)
            dialog.repaint()
            
            try:
                from core.proxy_manager import WWProxyManager
                manager = WWProxyManager("", -1)  # Dummy key for fetching provinces
                provinces = manager.get_provinces()
                
                province_combo.clear()
                province_combo.addItem("Random (-1)", -1)
                
                current_province_id = current_config.get("province_id", -1)
                current_index = 0
                
                for idx, province in enumerate(provinces):
                    province_id = province.get("id", -1)
                    province_name = province.get("name", f"Province {province_id}")
                    province_combo.addItem(f"{province_name} ({province_id})", province_id)
                    
                    if province_id == current_province_id:
                        current_index = idx + 1  # +1 because of "Random" option
                
                province_combo.setCurrentIndex(current_index if current_index > 0 else 0)
            except Exception as e:
                self.log(f"Error loading WWProxy provinces: {e}")
                province_combo.clear()
                province_combo.addItem("Random (-1)", -1)
            finally:
                loading_label.setVisible(False)
        
        # Function to load TMProxy locations and ISPs
        def load_tmproxy_data():
            if proxy_type_combo.currentText() != "TMProxy":
                return
            
            loading_label.setText("Loading locations and ISPs...")
            loading_label.setVisible(True)
            dialog.repaint()
            
            try:
                from core.proxy_manager import TMProxyManager
                manager = TMProxyManager("", 0, 0)  # Dummy key for fetching data
                
                # Load locations
                locations = manager.get_locations()
                location_combo.clear()
                location_combo.addItem("Random (0)", 0)
                
                current_location_id = current_config.get("location_id", 0)
                current_location_index = 0
                
                for idx, location in enumerate(locations):
                    loc_id = location.get("id_location", 0)
                    loc_name = location.get("name", f"Location {loc_id}")
                    location_combo.addItem(f"{loc_name}", loc_id)
                    
                    if loc_id == current_location_id:
                        current_location_index = idx + 1
                
                location_combo.setCurrentIndex(current_location_index if current_location_index > 0 else 0)
                
                # Load ISPs
                isps = manager.get_isps()
                isp_combo.clear()
                isp_combo.addItem("Random (0)", 0)
                
                current_isp_id = current_config.get("isp_id", 0)
                current_isp_index = 0
                
                for idx, isp in enumerate(isps):
                    isp_id = isp.get("id_isp", 0)
                    isp_name = isp.get("name", f"ISP {isp_id}")
                    isp_combo.addItem(f"{isp_name} ({isp_id})", isp_id)
                    
                    if isp_id == current_isp_id:
                        current_isp_index = idx + 1
                
                isp_combo.setCurrentIndex(current_isp_index if current_isp_index > 0 else 0)
                
            except Exception as e:
                self.log(f"Error loading TMProxy data: {e}")
                location_combo.clear()
                location_combo.addItem("Random (0)", 0)
                isp_combo.clear()
                isp_combo.addItem("Random (0)", 0)
            finally:
                loading_label.setVisible(False)
        
        # Update visibility and load data based on proxy type
        def update_visibility():
            proxy_type = proxy_type_combo.currentText()
            region_label.setVisible(proxy_type == "KiotProxy")
            region_combo.setVisible(proxy_type == "KiotProxy")
            
            province_label.setVisible(proxy_type == "WWProxy")
            province_combo.setVisible(proxy_type == "WWProxy")
            
            location_label.setVisible(proxy_type == "TMProxy")
            location_combo.setVisible(proxy_type == "TMProxy")
            isp_label.setVisible(proxy_type == "TMProxy")
            isp_combo.setVisible(proxy_type == "TMProxy")
            
            # Load data when switching to specific proxy type
            if proxy_type == "WWProxy" and province_combo.count() == 1:  # Only "Random" option
                load_wwproxy_provinces()
            elif proxy_type == "TMProxy" and location_combo.count() == 1:  # Only "Random" option
                load_tmproxy_data()
        
        proxy_type_combo.currentTextChanged.connect(update_visibility)
        
        # Load initial data if proxy type is already set
        if current_config.get("type") == "WWProxy":
            load_wwproxy_provinces()
        elif current_config.get("type") == "TMProxy":
            load_tmproxy_data()
        
        update_visibility()
        
        # Auto Rotate
        auto_rotate_check = QCheckBox("Auto Rotate IP")
        auto_rotate_check.setChecked(current_config.get("auto_rotate", False))
        layout.addWidget(auto_rotate_check)
        
        # Rotate Interval
        interval_layout = QHBoxLayout()
        interval_layout.addWidget(QLabel("Rotate Interval (minutes):"))
        interval_spin = QSpinBox()
        interval_spin.setRange(1, 1440)
        interval_spin.setValue(current_config.get("rotate_interval", 30))
        interval_layout.addWidget(interval_spin)
        layout.addLayout(interval_layout)
        
        # Buttons
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        
        if dialog.exec_() == QDialog.Accepted:
            # Save config
            config = {
                "type": proxy_type_combo.currentText(),
                "api_key": api_key_input.text(),
                "auto_rotate": auto_rotate_check.isChecked(),
                "rotate_interval": interval_spin.value()
            }
            
            # Add type-specific config
            if proxy_type_combo.currentText() == "KiotProxy":
                config["region"] = region_combo.currentText()
            elif proxy_type_combo.currentText() == "WWProxy":
                province_id = province_combo.currentData()
                if province_id is None:
                    province_id = -1
                config["province_id"] = province_id
                config["province_name"] = province_combo.currentText()
            elif proxy_type_combo.currentText() == "TMProxy":
                location_id = location_combo.currentData()
                if location_id is None:
                    location_id = 0
                config["location_id"] = location_id
                config["location_name"] = location_combo.currentText()
                
                isp_id = isp_combo.currentData()
                if isp_id is None:
                    isp_id = 0
                config["isp_id"] = isp_id
                config["isp_name"] = isp_combo.currentText()
            
            self.profile_proxy_services[profile_id_str] = config
            self.save_data()
            self.log(f"Proxy service config saved for Profile {profile_id}")
    
    def fetch_proxy_from_service(self, profile_id: str = None) -> str:
        """Fetch proxy from configured service for a specific profile or global"""
        try:
            # Get proxy service config for this profile or use global
            if profile_id and profile_id in self.profile_proxy_services:
                config = self.profile_proxy_services[profile_id]
                proxy_type = config.get("type", "None")
                api_key = config.get("api_key", "")
                region = config.get("region", "random")
                province_id = config.get("province_id", -1)
                location_id = config.get("location_id", 0)
                isp_id = config.get("isp_id", 0)
            else:
                # Use global settings
                proxy_type = self.proxy_service_type
                api_key = self.proxy_api_key
                region = self.proxy_region
                province_id = self.proxy_province_id
                location_id = getattr(self, 'proxy_location_id', 0)
                isp_id = getattr(self, 'proxy_isp_id', 0)
            
            if proxy_type == "None" or not api_key:
                return ""
            
            from core.proxy_manager import KiotProxyManager, WWProxyManager, TMProxyManager
            
            if proxy_type == "KiotProxy":
                manager = KiotProxyManager(api_key, region)
                proxy_data = manager.get_new_proxy()
                if proxy_data:
                    return manager.format_proxy_string(proxy_data, "http")
            
            elif proxy_type == "WWProxy":
                manager = WWProxyManager(api_key, province_id)
                proxy_data = manager.get_new_proxy()
                if proxy_data:
                    return manager.format_proxy_string(proxy_data)
            
            elif proxy_type == "TMProxy":
                # Get location_id and isp_id from config
                if profile_id and profile_id in self.profile_proxy_services:
                    config = self.profile_proxy_services[profile_id]
                    location_id = config.get("location_id", 0)
                    isp_id = config.get("isp_id", 0)
                else:
                    location_id = getattr(self, 'proxy_location_id', 0)
                    isp_id = getattr(self, 'proxy_isp_id', 0)
                
                manager = TMProxyManager(api_key, location_id, isp_id)
                proxy_data = manager.get_new_proxy()
                if proxy_data:
                    return manager.format_proxy_string(proxy_data, "https")
            
            return ""
        except Exception as e:
            self.log(f"Error fetching proxy from service: {e}")
            return ""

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
        proxy_val = self.profile_proxies.get(profile_id, "")
        cookie_val = self.profile_cookies.get(profile_id, "")
        
        # 0: Name
        self.table.setItem(row_idx, 0, QTableWidgetItem(display_name))
        
        # 1: Status
        status_item = QTableWidgetItem("Idle")
        status_item.setFlags(status_item.flags() ^ Qt.ItemIsEditable)
        status_item.setForeground(Qt.gray)
        self.table.setItem(row_idx, 1, status_item)
        
        # 2: Action
        action_item = QTableWidgetItem("-")
        action_item.setFlags(action_item.flags() ^ Qt.ItemIsEditable)
        self.table.setItem(row_idx, 2, action_item)

        # 3: Proxy
        proxy_item = QTableWidgetItem(proxy_val)
        self.table.setItem(row_idx, 3, proxy_item)

        # 4: Cookie
        cookie_item = QTableWidgetItem(cookie_val)
        self.table.setItem(row_idx, 4, cookie_item)
        
        # 5: Controls (Start/Stop and Delete buttons)
        controls_widget = QWidget()
        controls_layout = QHBoxLayout(controls_widget)
        controls_layout.setContentsMargins(2, 2, 2, 2)
        controls_layout.setSpacing(5)
        
        # Start/Stop Button
        btn = QPushButton("Start")
        btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 5px;")
        btn.clicked.connect(lambda checked, pid=int(profile_id): self.toggle_single_worker(pid))
        controls_layout.addWidget(btn)
        
        # Proxy Config Button
        proxy_config_btn = QPushButton("Proxy Config")
        proxy_config_btn.setStyleSheet("background-color: #FF9800; color: white; font-weight: bold; padding: 5px;")
        proxy_config_btn.clicked.connect(lambda checked, pid=int(profile_id): self.open_proxy_config_dialog(pid))
        controls_layout.addWidget(proxy_config_btn)
        
        # Delete Button
        delete_btn = QPushButton("Delete")
        delete_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 5px;")
        delete_btn.clicked.connect(lambda checked, pid=int(profile_id): self.delete_profile(pid))
        controls_layout.addWidget(delete_btn)
        
        self.table.setCellWidget(row_idx, 5, controls_widget)

    def add_profile(self):
        from PyQt5.QtWidgets import QInputDialog
        
        # Show input dialog for profile name
        profile_name, ok = QInputDialog.getText(
            self, 
            'Enter Profile Name',  # Dialog title
            'Profile Name:',  # Label
            text=f'Profile {self.profile_count + 1}'  # Default value
        )
        
        # User cancelled or entered empty name
        if not ok:
            return
        
        # Validate: trim whitespace and check if empty
        profile_name = profile_name.strip()
        if not profile_name:
            QMessageBox.warning(self, 'Invalid Name', 'Profile name cannot be empty!')
            return
        
        # Create the profile
        self.profile_count += 1
        self.table.setRowCount(self.profile_count)
        
        # Save the custom name
        self.profile_names[str(self.profile_count)] = profile_name

        self.is_initializing_table = True
        self.render_row(self.profile_count - 1)
        self.is_initializing_table = False
        
        self.save_data()
        self.log(f'Added Profile {self.profile_count}: "{profile_name}"')
    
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
        if profile_id_str in self.profile_proxy_services:
            del self.profile_proxy_services[profile_id_str]
        
        # Rebuild profile data with sequential IDs
        old_names = self.profile_names.copy()
        old_proxies = self.profile_proxies.copy()
        old_cookies = self.profile_cookies.copy()
        old_proxy_services = self.profile_proxy_services.copy()
        
        self.profile_names = {}
        self.profile_proxies = {}
        self.profile_cookies = {}
        self.profile_proxy_services = {}
        
        new_id = 1
        for old_id in sorted([int(k) for k in old_names.keys() if k != profile_id_str]):
            self.profile_names[str(new_id)] = old_names[str(old_id)]
            if str(old_id) in old_proxies:
                self.profile_proxies[str(new_id)] = old_proxies[str(old_id)]
            if str(old_id) in old_cookies:
                self.profile_cookies[str(new_id)] = old_cookies[str(old_id)]
            if str(old_id) in old_proxy_services:
                self.profile_proxy_services[str(new_id)] = old_proxy_services[str(old_id)]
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
        
        if col == 0: # Name
            self.profile_names[profile_id] = text
            self.save_data()
            self.log(f"Renamed Profile ID {profile_id} to '{text}'")
        elif col == 3: # Proxy
            self.profile_proxies[profile_id] = text
            self.save_data()
            self.log(f"Updated Proxy for ID {profile_id} to '{text}'")
        elif col == 4: # Cookie
            self.profile_cookies[profile_id] = text
            self.save_data()
            self.log(f"Updated Cookie for ID {profile_id} to '{text}'")


    def toggle_single_worker(self, profile_id):
        if profile_id in self.workers and self.workers[profile_id].isRunning():
            self.stop_single_worker(profile_id)
        else:
            self.start_single_worker(profile_id)

    def start_single_worker(self, profile_id):
        if str(profile_id) in self.workers and self.workers[str(profile_id)].isRunning():
            return
            
        self.log(f"Starting Profile {profile_id}...")
        
        proxy = self.profile_proxies.get(str(profile_id), "")
        cookie = self.profile_cookies.get(str(profile_id), "")
        
        if self.task_mode == "Click Ads":
            # Start Click Ads Worker
            data_list = self.click_ads_input.toPlainText()
            device_type = self.click_ads_settings.get("device_type", "PC")
            scroll_duration = self.click_ads_settings.get("scroll_duration", 10)
            max_captcha_before_restart = self.click_ads_settings.get("max_captcha_before_restart", 3)
            max_clicks_before_restart = self.click_ads_settings.get("max_clicks_before_restart", 20)
            min_restart_interval = self.click_ads_settings.get("min_restart_interval", 300)
            max_retry_on_error = self.click_ads_settings.get("max_retry_on_error", 3)
            auto_rotate_on_proxy_error = self.click_ads_settings.get("auto_rotate_on_proxy_error", True)
            
            # Get profile name
            profile_name = self.profile_names.get(str(profile_id), f"Profile {profile_id}")
            
            # Get proxy service config for this profile (profile-specific or global)
            pid_str = str(profile_id)
            profile_proxy_config = self.profile_proxy_services.get(pid_str, {})
            if profile_proxy_config.get("type") != "None":
                proxy_service_config = {
                    "type": profile_proxy_config.get("type", "None"),
                    "api_key": profile_proxy_config.get("api_key", ""),
                    "region": profile_proxy_config.get("region", "random"),
                    "province_id": profile_proxy_config.get("province_id", -1),
                    "location_id": profile_proxy_config.get("location_id", 0),
                    "isp_id": profile_proxy_config.get("isp_id", 0),
                    "auto_rotate": profile_proxy_config.get("auto_rotate", False),
                    "rotate_interval": profile_proxy_config.get("rotate_interval", 30)
                }
            else:
                proxy_service_config = {
                    "type": self.proxy_service_type,
                    "api_key": self.proxy_api_key,
                    "region": self.proxy_region,
                    "province_id": self.proxy_province_id,
                    "location_id": getattr(self, 'proxy_location_id', 0),
                    "isp_id": getattr(self, 'proxy_isp_id', 0),
                    "auto_rotate": self.proxy_auto_rotate,
                    "rotate_interval": self.proxy_rotate_interval
                }
            
            # Debug: Check API key before passing to worker
            print(f"[DEBUG MAINWINDOW] Starting worker for Profile {profile_id}. self.capsolver_api_key repr={repr(self.capsolver_api_key)}")
            
            worker = ClickAdsWorker(
                profile_id=str(profile_id),
                data_list=data_list,
                device_type=device_type,
                scroll_duration=scroll_duration,
                proxy=proxy,
                cookie=cookie,
                window_args=self.profile_settings,
                profile_name=profile_name,
                capsolver_api_key=self.capsolver_api_key,
                proxy_service_config=proxy_service_config,
                max_captcha_before_restart=max_captcha_before_restart,
                max_clicks_before_restart=max_clicks_before_restart,
                min_restart_interval=min_restart_interval,
                max_retry_on_error=max_retry_on_error,
                auto_rotate_on_proxy_error=auto_rotate_on_proxy_error
            )
        else:
            # Start Facebook Comment Worker (Original)
            # Use Global or Profile-specific settings
            group_list = self.group_list_data.split('\n')
            if str(profile_id) in self.profile_groups_data:
                 group_list = self.profile_groups_data[str(profile_id)].split('\n')
            group_list = [g.strip() for g in group_list if g.strip()]
            
            fallback = self.comment_list_data.split('\n')
            if str(profile_id) in self.profile_comments_data:
                fallback = self.profile_comments_data[str(profile_id)].split('\n')
            fallback = [c.strip() for c in fallback if c.strip()]
            
            keywords = self.keyword_list_data.split('\n')
            if str(profile_id) in self.profile_keywords_data:
                keywords = self.profile_keywords_data[str(profile_id)].split('\n')
            keywords = [k.strip() for k in keywords if k.strip()]
            
            analyze_prompt = self.analyze_prompt_data
            if str(profile_id) in self.profile_analyze_prompts_data and self.profile_analyze_prompts_data[str(profile_id)].strip():
                analyze_prompt = self.profile_analyze_prompts_data[str(profile_id)]
                
            worker = AutomationWorker(
                profile_id=str(profile_id),
                api_key=self.api_key_input.text(),
                group_list=group_list,
                fallback_comments=fallback,
                filtering_keywords=keywords,
                proxy=proxy,
                cookie=cookie,
                window_args=self.profile_settings,
                delay_range=[self.delay_min_spin.value(), self.delay_max_spin.value()],
                comment_limit=self.comment_limit_spin.value(),
                analyze_prompt=analyze_prompt,
                daily_limit=self.daily_limit_spin.value()
            )
            
        worker.log_signal.connect(self.log)
        
        # Connect status signal
        worker.status_signal.connect(lambda s, r=int(profile_id)-1: self.update_status_cell(r, s))
        worker.action_signal.connect(lambda s, r=int(profile_id)-1: self.update_action_cell(r, s))
        
        # Connect click tracking for history
        if hasattr(worker, 'click_tracked'):
            worker.click_tracked.connect(self.track_click)
        
        # Connect finished signal to cleanup
        worker.finished.connect(lambda pid=str(profile_id): self.on_worker_finished(pid))
        
        self.workers[str(profile_id)] = worker
        worker.start()
        
        # Update UI button to 'Stop'
        try:
             # Find the button in the table
             # This is a bit hacky, but we can re-render row or just update button text
             # Easier: Just reload row controls
             self.render_row(int(profile_id) - 1)
             
             # But wait, self.render_row recreates widgets, which might break layout slightly or reset state?
             # Actually render_row sets 'Start' button with connection. We need to chance it to Stop?
             # The toggle_single_worker logic handles it if we just update the text.
             # Let's access the cell widget
             controls_widget = self.table.cellWidget(int(profile_id)-1, 5)
             if controls_widget:
                 btn = controls_widget.layout().itemAt(0).widget()
                 btn.setText("Stop")
                 btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 5px;")
        except:
             pass

    def stop_single_worker(self, profile_id):
        if str(profile_id) in self.workers:
            self.workers[str(profile_id)].stop()
            # self.workers[str(profile_id)].wait() # Don't block UI
            # self.on_worker_finished will handle cleanup
    
    def on_worker_finished(self, profile_id):
        if profile_id in self.workers:
            # Check if actually finished
             if not self.workers[profile_id].isRunning():
                 del self.workers[profile_id]
        
        # Update UI
        try:
             idx = int(profile_id) - 1
             controls_widget = self.table.cellWidget(idx, 5)
             if controls_widget:
                 btn = controls_widget.layout().itemAt(0).widget()
                 btn.setText("Start")
                 btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 5px;")
                 
             self.update_status_cell(idx, "Stopped")
        except:
             pass

    def update_status_cell(self, row, text):
        item = self.table.item(row, 1)
        if item:
            item.setText(text)
            
    def update_action_cell(self, row, text):
        item = self.table.item(row, 2)
        if item:
            item.setText(text)

    def start_all_workers(self):
        for i in range(self.profile_count):
            self.start_single_worker(i + 1)
            time.sleep(1) # Stagger start

    def stop_all_workers(self):
        for pid in list(self.workers.keys()):
            self.workers[pid].stop()

    def log(self, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_area.append(f"[{timestamp}] {message}")



    def start_all_workers(self):
        self.log("Batch start...")
        for i in range(self.profile_count):
            self.start_single_worker(i + 1)

    def stop_all_workers(self):
        self.log("Batch stop...")
        for pid, worker in self.workers.items():
            worker.stop()
        self.workers.clear()
        # Also update status UI for all rows? 
        # The worker.finished signal will handle individual status updates if connected.
        # But if we clear self.workers, we might lose track.
        # Better to iterate existing workers and stop them.

    def start_single_worker(self, profile_id):
        pid_str = str(profile_id)
        if pid_str in self.workers and self.workers[pid_str].isRunning():
            self.log(f"Profile {pid_str} is already running.")
            return

        # api_key = self.api_key_input.text() # Not used
        proxy = self.profile_proxies.get(pid_str, "").strip()
        
        # Auto fetch proxy from service if enabled and no proxy set
        # Check profile-specific config first, then global
        profile_proxy_config = self.profile_proxy_services.get(pid_str, {})
        proxy_service_type = profile_proxy_config.get("type", self.proxy_service_type)
        
        # Only fetch proxy if service is configured and no proxy is set
        if proxy_service_type != "None" and not proxy:
            try:
                proxy = self.fetch_proxy_from_service(pid_str)
                if proxy:
                    # Update proxy in table and save
                    self.profile_proxies[pid_str] = proxy
                    self.save_data()
                    # Update table display
                    try:
                        row_idx = int(pid_str) - 1
                        if row_idx >= 0:
                            proxy_item = self.table.item(row_idx, 3)
                            if proxy_item:
                                proxy_item.setText(proxy)
                    except:
                        pass
                    self.log(f"[Profile {pid_str}] Auto-fetched proxy: {proxy[:50]}...")
                else:
                    self.log(f"[Profile {pid_str}] Failed to fetch proxy from service. Running without proxy.")
            except Exception as e:
                self.log(f"[Profile {pid_str}] Error fetching proxy: {e}. Running without proxy.")
        elif not proxy:
            # Profile has no proxy and no proxy service configured - that's OK, just log it
            pass  # Silent - no need to log if no proxy is configured
        
        cookie = self.profile_cookies.get(pid_str, "").strip()
        
        # Get Window Settings
        width = self.width_spin.value()
        height = self.height_spin.value()
        scale = self.scale_spin.value()
        
        # Start Click Ads Worker
        data_list = self.click_ads_input.toPlainText()
        device_type = self.click_ads_settings.get("device_type", "PC")
        scroll_duration = self.click_ads_settings.get("scroll_duration", 10)
        max_captcha_before_restart = self.click_ads_settings.get("max_captcha_before_restart", 3)
        max_clicks_before_restart = self.click_ads_settings.get("max_clicks_before_restart", 20)
        min_restart_interval = self.click_ads_settings.get("min_restart_interval", 300)
        # Mobile mode is determined by device_type in Click Ads tab
        is_mobile = (device_type == "Mobile")
        
        # Get profile name
        profile_name = self.profile_names.get(pid_str, f"Profile {pid_str}")
        
        # Get proxy service config for this profile (profile-specific or global)
        profile_proxy_config = self.profile_proxy_services.get(pid_str, {})
        if profile_proxy_config.get("type") != "None":
            # Use profile-specific config
            proxy_service_config = {
                "type": profile_proxy_config.get("type", "None"),
                "api_key": profile_proxy_config.get("api_key", ""),
                "region": profile_proxy_config.get("region", "random"),
                "province_id": profile_proxy_config.get("province_id", -1),
                "location_id": profile_proxy_config.get("location_id", 0),
                "isp_id": profile_proxy_config.get("isp_id", 0),
                "auto_rotate": profile_proxy_config.get("auto_rotate", False),
                "rotate_interval": profile_proxy_config.get("rotate_interval", 30)
            }
        else:
            # Use global config
            proxy_service_config = {
                "type": self.proxy_service_type,
                "api_key": self.proxy_api_key,
                "region": self.proxy_region,
                "province_id": self.proxy_province_id,
                "location_id": getattr(self, 'proxy_location_id', 0),
                "isp_id": getattr(self, 'proxy_isp_id', 0),
                "auto_rotate": self.proxy_auto_rotate,
                "rotate_interval": self.proxy_rotate_interval
            }
        
        # Test proxy connection before starting
        if proxy and proxy.strip():
            from core.browser_manager import BrowserManager
            temp_bm = BrowserManager()
            if not temp_bm.test_proxy_connection(proxy):
                self.log(f"[Profile {pid_str}] ⚠️ Proxy connection failed: {proxy[:50]}...")
                # Try to get new proxy from service
                if proxy_service_config.get("type") != "None":
                    try:
                        new_proxy = self.fetch_proxy_from_service(pid_str)
                        if new_proxy:
                            proxy = new_proxy
                            self.profile_proxies[pid_str] = proxy
                            self.save_data()
                            # Update table display
                            try:
                                row_idx = int(pid_str) - 1
                                if row_idx >= 0:
                                    proxy_item = self.table.item(row_idx, 3)
                                    if proxy_item:
                                        proxy_item.setText(proxy)
                            except:
                                pass
                            self.log(f"[Profile {pid_str}] ✅ Got new proxy: {proxy[:50]}...")
                        else:
                            self.log(f"[Profile {pid_str}] ⚠️ Failed to get new proxy. Removing old proxy.")
                            proxy = ""
                            self.profile_proxies[pid_str] = ""
                            self.save_data()
                            # Update table display
                            try:
                                row_idx = int(pid_str) - 1
                                if row_idx >= 0:
                                    proxy_item = self.table.item(row_idx, 3)
                                    if proxy_item:
                                        proxy_item.setText("")
                            except:
                                pass
                    except Exception as e:
                        self.log(f"[Profile {pid_str}] Error getting new proxy: {e}. Removing old proxy.")
                        proxy = ""
                        self.profile_proxies[pid_str] = ""
                        self.save_data()
                else:
                    # No proxy service config, remove invalid proxy
                    self.log(f"[Profile {pid_str}] ⚠️ No proxy service config. Removing invalid proxy.")
                    proxy = ""
                    self.profile_proxies[pid_str] = ""
                    self.save_data()
                    # Update table display
                    try:
                        row_idx = int(pid_str) - 1
                        if row_idx >= 0:
                            proxy_item = self.table.item(row_idx, 3)
                            if proxy_item:
                                proxy_item.setText("")
                    except:
                        pass
        
        max_retry_on_error = self.click_ads_settings.get("max_retry_on_error", 3)
        auto_rotate_on_proxy_error = self.click_ads_settings.get("auto_rotate_on_proxy_error", True)
        
        worker = ClickAdsWorker(
            profile_id=pid_str,
            data_list=data_list,
            device_type=device_type,
            scroll_duration=scroll_duration,
            proxy=proxy,
            cookie=cookie,
            window_args={'width': width, 'height': height, 'scale': scale, 'total': self.profile_count, 'is_mobile': is_mobile},
            profile_name=profile_name,
            capsolver_api_key=self.capsolver_api_key,
            proxy_service_config=proxy_service_config,
            max_captcha_before_restart=max_captcha_before_restart,
            max_clicks_before_restart=max_clicks_before_restart,
            min_restart_interval=min_restart_interval,
            max_retry_on_error=max_retry_on_error,
            auto_rotate_on_proxy_error=auto_rotate_on_proxy_error
        )


        worker.log_signal.connect(self.log)
        worker.status_signal.connect(lambda status, r=int(profile_id)-1: self.update_status(r, status))
        worker.action_signal.connect(lambda action, r=int(profile_id)-1: self.update_action(r, action))
        
        # Connect click tracking for history
        if hasattr(worker, 'click_tracked'):
            worker.click_tracked.connect(self.track_click)
        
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

    def update_status(self, row, status):
        item = self.table.item(row, 1)
        item.setText(status)
        if status in ["Starting", "Initializing..."]:
            item.setForeground(Qt.blue)
        elif status == "Error":
            item.setForeground(Qt.red)
        elif status == "Stopped":
            item.setForeground(Qt.gray)
        else:
            item.setForeground(Qt.darkGreen)
            
        # Update Toggle Button (Column 5 - first button in controls widget)
        controls_widget = self.table.cellWidget(row, 5)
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
        self.table.item(row, 2).setText(action)

    def on_worker_finished(self, row):
        self.update_status(row, "Stopped")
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
                "start_all": "Start All",
                "stop_all": "Stop All",
                "add_profile": "+ Add Profile",
                "delete_profile": "Delete",
                "save_settings": "Save All Settings",
                "save_lang": "Save & Apply Language",
                # Tabs
                "dashboard": "Dashboard",
                "settings": "Settings",
                "history_tab": "History",
                # Table Headers
                "col_name": "Profile Name",
                "col_status": "Status",
                "col_action": "Last Action",
                "col_proxy": "Proxy (IP:Port)",
                "col_cookie": "Cookie (Netscape/JSON)",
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
                # Settings - CapSolver
                "capsolver_group": "CapSolver API (reCAPTCHA Bypass)",
                "capsolver_label": "API Key:",
                # Help Tab
                "help_tab": "Help",
            },
            "Vietnamese": {
                # Buttons
                "start_all": "Chạy Tất Cả",
                "stop_all": "Dừng Tất Cả",
               "add_profile": "+ Thêm Profile",
                "delete_profile": "Xóa",
                "save_settings": "Lưu Toàn Bộ",
                "save_lang": "Lưu & Áp Dụng",
                # Tabs
                "dashboard": "Bảng Điều Khiển",
                "settings": "Cài Đặt",
                "history_tab": "Lịch Sử",
                # Table Headers
                "col_name": "Tên Profile",
                "col_status": "Trạng Thái",
                "col_action": "Hoạt Động",
                "col_proxy": "Proxy (IP:Port)",
                "col_cookie": "Cookie (Netscape/JSON)",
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
                # Settings - CapSolver
                "capsolver_group": "CapSolver API (Vượt reCAPTCHA)",
                "capsolver_label": "API Key:",
                # Help Tab
                "help_tab": "Hướng Dẫn",
            }
        }
        
        t = texts.get(self.ui_lang, texts["English"])
        
        # Buttons
        self.start_all_btn.setText(t["start_all"])
        self.stop_all_btn.setText(t["stop_all"])
        self.add_profile_btn.setText(t["add_profile"])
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
            t["col_name"], t["col_status"], t["col_action"],
            t["col_proxy"], t["col_cookie"], t["col_controls"]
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
        
        self.capsolver_group.setTitle(t["capsolver_group"])
        self.capsolver_label.setText(t["capsolver_label"])

    
    def update_help_text(self):
        """Update help text based on current language"""
        if not hasattr(self, 'help_text'):
            return
        
        help_content = {
            "English": """
<h2>📖 User Guide - Click Ads Tool</h2>

<h3>1. Dashboard Tab</h3>
<p><b>Profile Management:</b></p>
<ul>
    <li><b>Add Profile:</b> Click "+ Add Profile" button to create a new profile</li>
    <li><b>Edit Profile:</b> Click on Profile Name, Proxy, or Cookie fields to edit directly in the table</li>
    <li><b>Delete Profile:</b> Click "Delete" button in the Controls column</li>
    <li><b>Start/Stop:</b> Use "Start" or "Stop" button for individual profiles, or "Start All"/"Stop All" for all profiles</li>
    <li><b>Proxy Config:</b> Click "Proxy Config" button to configure proxy service (KiotProxy/WWProxy/TMProxy) for each profile</li>
</ul>

<p><b>Profile Configuration:</b></p>
<ul>
    <li><b>Profile Name:</b> Edit directly in the table</li>
    <li><b>Proxy:</b> Format: IP:Port (e.g., 117.7.145.57:21035). Can be set manually or auto-fetched from proxy service</li>
    <li><b>Cookie:</b> Paste Netscape or JSON format cookie (optional)</li>
    <li><b>Proxy Service:</b> Each profile can have its own proxy service config (API key, region, auto-rotate settings)</li>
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

<p><b>CapSolver API:</b></p>
<ul>
    <li>Enter your CapSolver API key to bypass Google reCAPTCHA</li>
    <li>Get API key from <a href="https://capsolver.com">capsolver.com</a></li>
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
            <li>Add profiles with names</li>
            <li>Set proxy manually or configure proxy service (KiotProxy/WWProxy/TMProxy) for auto-fetch</li>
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
            <li>Configure CapSolver API key for CAPTCHA bypass</li>
            <li>Set up schedule if needed</li>
        </ul>
    </li>
    <li><b>Start Profiles:</b>
        <ul>
            <li>Click "Start" on individual profiles or "Start All"</li>
            <li>Bot will automatically:
                <ul>
                    <li>Open Chrome browser with configured proxy</li>
                    <li>Search Google for keywords</li>
                    <li>Find and click ads matching target domains</li>
                    <li>Browse the website (scroll and random clicks)</li>
                    <li>Handle CAPTCHA if detected (with CapSolver)</li>
                </ul>
            </li>
        </ul>
    </li>
</ol>

<h3>6. Proxy Service Configuration</h3>
<p><b>Per-Profile Proxy Service:</b></p>
<ul>
    <li>Click "Proxy Config" button on each profile</li>
    <li>Choose proxy service type: KiotProxy, WWProxy, or TMProxy</li>
    <li>Enter API key for that profile</li>
    <li>Configure region (KiotProxy), province ID (WWProxy), or location/ISP ID (TMProxy)</li>
    <li>Enable auto-rotate IP with interval (minutes)</li>
    <li>Each profile can have different API key and settings</li>
</ul>

<p><b>Auto Proxy Management:</b></p>
<ul>
    <li>If proxy fails or expires, system will automatically fetch new proxy from service</li>
    <li>If no proxy service configured, invalid proxy will be removed and profile runs without proxy</li>
    <li>Auto-rotate IP feature changes proxy at configured intervals</li>
</ul>

<h3>⚠️ Important Notes</h3>
<ul>
    <li>Proxy is optional - profiles can run without proxy</li>
    <li>Use valid proxy service API keys for auto-fetch feature</li>
    <li>Don't run too many profiles simultaneously to avoid detection</li>
    <li>Monitor the log area for status updates</li>
    <li>Stop profiles before closing the application</li>
    <li>Check History tab to see click statistics</li>
</ul>

<p><b>Created by: @huyit32</b></p>
            """,
            "Vietnamese": """
<h2>📖 Hướng Dẫn Sử Dụng - Click Ads Tool</h2>

<h3>1. Tab Bảng Điều Khiển</h3>
<p><b>Quản Lý Profile:</b></p>
<ul>
    <li><b>Thêm Profile:</b> Nhấn nút "+ Thêm Profile" để tạo profile mới</li>
    <li><b>Sửa Profile:</b> Nhấn vào các ô Tên Profile, Proxy, hoặc Cookie để chỉnh sửa trực tiếp</li>
    <li><b>Xóa Profile:</b> Nhấn nút "Xóa" trong cột Điều Khiển</li>
    <li><b>Chạy/Dừng:</b> Dùng nút "Start"/"Stop" cho từng profile, hoặc "Chạy Tất Cả"/"Dừng Tất Cả" cho tất cả</li>
    <li><b>Cấu Hình Proxy:</b> Nhấn nút "Proxy Config" để cấu hình dịch vụ proxy (KiotProxy/WWProxy/TMProxy) cho từng profile</li>
</ul>

<p><b>Cấu Hình Profile:</b></p>
<ul>
    <li><b>Tên Profile:</b> Sửa trực tiếp trong bảng</li>
    <li><b>Proxy:</b> Định dạng: IP:Port (ví dụ: 117.7.145.57:21035). Có thể nhập thủ công hoặc tự động lấy từ dịch vụ proxy</li>
    <li><b>Cookie:</b> Dán cookie định dạng Netscape hoặc JSON (tùy chọn)</li>
    <li><b>Dịch Vụ Proxy:</b> Mỗi profile có thể có cấu hình proxy service riêng (API key, vùng, tự động đổi IP)</li>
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

<p><b>CapSolver API:</b></p>
<ul>
    <li>Nhập API key CapSolver để vượt Google reCAPTCHA</li>
    <li>Lấy API key từ <a href="https://capsolver.com">capsolver.com</a></li>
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
            <li>Thêm profiles với tên</li>
            <li>Đặt proxy thủ công hoặc cấu hình proxy service (KiotProxy/WWProxy/TMProxy) để tự động lấy</li>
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
            <li>Cấu hình CapSolver API key để vượt CAPTCHA</li>
            <li>Thiết lập hẹn giờ nếu cần</li>
        </ul>
    </li>
    <li><b>Chạy Profiles:</b>
        <ul>
            <li>Nhấn "Start" trên từng profile hoặc "Chạy Tất Cả"</li>
            <li>Bot sẽ tự động:
                <ul>
                    <li>Mở Chrome với proxy đã cấu hình</li>
                    <li>Tìm kiếm Google với từ khóa</li>
                    <li>Tìm và click quảng cáo khớp với domain đích</li>
                    <li>Duyệt website (scroll và click ngẫu nhiên)</li>
                    <li>Xử lý CAPTCHA nếu phát hiện (với CapSolver)</li>
                </ul>
            </li>
        </ul>
    </li>
</ol>

<h3>6. Cấu Hình Dịch Vụ Proxy</h3>
<p><b>Proxy Service Theo Profile:</b></p>
<ul>
    <li>Nhấn nút "Proxy Config" trên mỗi profile</li>
    <li>Chọn loại proxy service: KiotProxy, WWProxy, hoặc TMProxy</li>
    <li>Nhập API key cho profile đó</li>
    <li>Cấu hình vùng (KiotProxy), ID tỉnh (WWProxy), hoặc location/ISP ID (TMProxy)</li>
    <li>Bật tự động đổi IP với khoảng thời gian (phút)</li>
    <li>Mỗi profile có thể có API key và cài đặt khác nhau</li>
</ul>

<p><b>Quản Lý Proxy Tự Động:</b></p>
<ul>
    <li>Nếu proxy lỗi hoặc hết hạn, hệ thống sẽ tự động lấy proxy mới từ dịch vụ</li>
    <li>Nếu không có cấu hình proxy service, proxy không hợp lệ sẽ bị xóa và profile chạy không proxy</li>
    <li>Tính năng tự động đổi IP sẽ đổi proxy theo khoảng thời gian đã cấu hình</li>
</ul>

<h3>⚠️ Lưu Ý Quan Trọng</h3>
<ul>
    <li>Proxy là tùy chọn - profiles có thể chạy không cần proxy</li>
    <li>Sử dụng API key hợp lệ của dịch vụ proxy để dùng tính năng tự động lấy proxy</li>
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
