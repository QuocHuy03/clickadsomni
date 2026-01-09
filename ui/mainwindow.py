from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox, QCheckBox, QTabWidget, QComboBox,
                             QTimeEdit)
from PyQt5.QtCore import pyqtSlot, Qt, QTimer
from core.worker import AutomationWorker
import datetime
import json
import os
import time

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Facebook Interaction Tool V2.0 - @huyit32")
        self.resize(1200, 700)
        
        # Load state
        data = self.load_data()
        self.profile_names = data.get("names", {})
        self.profile_proxies = data.get("proxies", {})
        self.profile_cookies = data.get("cookies", {}) # Load cookies
        self.profile_count = data.get("count", 5)
        self.profile_settings = data.get("settings", {"width": 500, "height": 600, "scale": 0.7, "is_mobile": False})
        self.group_list_data = data.get("groups", "") # Global groups
        self.profile_groups_data = data.get("profile_groups", {}) # Per-profile groups
        self.comment_list_data = data.get("fallback_comments", "") # Global fallback
        self.profile_comments_data = data.get("profile_comments", {})
        self.keyword_list_data = data.get("filtering_keywords", "") # Global keywords
        self.profile_keywords_data = data.get("profile_keywords", {})
        self.ui_lang = data.get("ui_lang", "English")
        self.name_lang = data.get("name_lang", "English")
        self.daily_limit_data = data.get("daily_limit", 20)
        self.comment_limit_data = data.get("comment_limit", 1)
        self.delay_range_data = data.get("delay_range", [30, 60])
        self.analyze_prompt_data = data.get("analyze_prompt", "")
        self.profile_analyze_prompts_data = data.get("profile_analyze_prompts", {})
        self.reply_prompt_data = data.get("reply_prompt", "")
        self.profile_reply_prompts_data = data.get("profile_reply_prompts", {})
        self.schedule_enabled = data.get("schedule_enabled", False)
        self.schedule_time = data.get("schedule_time", "09:00")
        self.schedule_daily = data.get("schedule_daily", True)
        self.schedule_last_run = data.get("schedule_last_run", None)
        self.reply_comments_enabled = data.get("reply_comments_enabled", False)
        self.reply_keywords_data = data.get("reply_keywords", "")
        self.reply_responses_data = data.get("reply_responses", "")
        self.reply_limit_data = data.get("reply_limit", 5)
        self.profile_reply_data = data.get("profile_reply_settings", {})
        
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
        
        # ================== TAB 2: GROUPS ==================
        self.groups_tab = QWidget()
        groups_layout = QVBoxLayout(self.groups_tab)
        
        # Group selection header
        header_layout = QHBoxLayout()
        self.groups_label = QLabel("Facebook Groups (one per line):")
        header_layout.addWidget(self.groups_label)
        header_layout.addStretch()
        
        self.profile_selector_label = QLabel("Select Profile:")
        header_layout.addWidget(self.profile_selector_label)
        self.group_profile_selector = QComboBox()
        self.group_profile_selector.addItem("Global / Tất cả", "global")
        for i in range(1, self.profile_count + 1):
            name = self.profile_names.get(str(i), f"Profile {i}")
            self.group_profile_selector.addItem(f"[{i}] {name}", str(i))
        self.group_profile_selector.currentIndexChanged.connect(self.on_group_profile_changed)
        header_layout.addWidget(self.group_profile_selector)
        groups_layout.addLayout(header_layout)
        
        self.group_input = QTextEdit()
        self.group_input.setPlaceholderText("https://www.facebook.com/groups/feed/\nhttps://www.facebook.com/groups/123456")
        self.group_input.setText(self.group_list_data)
        groups_layout.addWidget(self.group_input)
        
        self.save_groups_btn = QPushButton("Save Groups")
        self.save_groups_btn.clicked.connect(self.save_groups)
        groups_layout.addWidget(self.save_groups_btn)
        
        self.tabs.addTab(self.groups_tab, "Groups List")

        # ================== TAB 3: COMMENTS (Fallback) ==================
        self.comments_tab = QWidget()
        comments_layout = QVBoxLayout(self.comments_tab)
        
        # Profile Selector for Comments
        comment_header_layout = QHBoxLayout()
        self.comment_profile_label = QLabel("Select Profile / Chọn Profile:")
        comment_header_layout.addWidget(self.comment_profile_label)
        self.comment_profile_selector = QComboBox()
        self.comment_profile_selector.addItem("Global / Tất cả", "global")
        for i in range(1, self.profile_count + 1):
            name = self.profile_names.get(str(i), f"Profile {i}")
            self.comment_profile_selector.addItem(f"[{i}] {name}", str(i))
        self.comment_profile_selector.currentIndexChanged.connect(self.on_comment_profile_changed)
        comment_header_layout.addWidget(self.comment_profile_selector)
        comment_header_layout.addStretch()
        comments_layout.addLayout(comment_header_layout)

        self.keyword_label = QLabel("Filtering Keywords (post MUST contain one of these to comment, empty = all):")
        comments_layout.addWidget(self.keyword_label)
        self.keyword_input = QTextEdit()
        self.keyword_input.setPlaceholderText("mua\nbán\ncần tìm\n(Leave empty to process all posts)")
        self.keyword_input.setFixedHeight(100)
        self.keyword_input.setText(self.keyword_list_data)
        comments_layout.addWidget(self.keyword_input)

        self.fallback_label = QLabel("Fallback Comments (one per line, used if AI ignores):")
        comments_layout.addWidget(self.fallback_label)
        self.comment_input = QTextEdit()
        self.comment_input.setPlaceholderText("Tuyệt vời\nInobx mình nhé\nXin giá")
        self.comment_input.setText(self.comment_list_data)
        comments_layout.addWidget(self.comment_input)

        # AI Prompts
        self.analyze_prompt_label = QLabel("AI Analysis Prompt (Use {post_text}):")
        comments_layout.addWidget(self.analyze_prompt_label)
        self.analyze_prompt_input = QTextEdit()
        self.analyze_prompt_input.setPlaceholderText("Leave empty for default")
        self.analyze_prompt_input.setFixedHeight(80)
        self.analyze_prompt_input.setText(self.analyze_prompt_data)
        comments_layout.addWidget(self.analyze_prompt_input)

        self.reply_prompt_label = QLabel("AI Reply Prompt (Use {reason}, {context_text}):")
        comments_layout.addWidget(self.reply_prompt_label)
        self.reply_prompt_input = QTextEdit()
        self.reply_prompt_input.setPlaceholderText("Leave empty for default")
        self.reply_prompt_input.setFixedHeight(80)
        self.reply_prompt_input.setText(self.reply_prompt_data)
        comments_layout.addWidget(self.reply_prompt_input)
        
        self.save_comments_btn = QPushButton("Save Comments & Prompts")
        self.save_comments_btn.clicked.connect(self.save_comments)
        comments_layout.addWidget(self.save_comments_btn)
        
        self.tabs.addTab(self.comments_tab, "Comments")

        # ================== TAB 4: SETTINGS ==================
        self.settings_tab = QWidget()
        settings_tab_layout = QVBoxLayout(self.settings_tab)
        
        # API Key
        self.key_group = QGroupBox("Gemini API")
        key_layout = QVBoxLayout()
        self.api_key_label = QLabel("API Key:")
        key_layout.addWidget(self.api_key_label)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        key_layout.addWidget(self.api_key_input)
        self.key_group.setLayout(key_layout)
        settings_tab_layout.addWidget(self.key_group)

        # Behavioral Settings (Daily limit, delays)
        self.behavior_group = QGroupBox("Behavior Settings")
        behavior_layout = QVBoxLayout()
        
        limit_layout = QHBoxLayout()
        self.daily_limit_label = QLabel("Daily Comment Limit:")
        limit_layout.addWidget(self.daily_limit_label)
        self.daily_limit_spin = QSpinBox()
        self.daily_limit_spin.setRange(1, 1000)
        self.daily_limit_spin.setValue(self.daily_limit_data)
        limit_layout.addWidget(self.daily_limit_spin)

        self.comment_limit_label = QLabel("Comments per Post:")
        limit_layout.addWidget(self.comment_limit_label)
        self.comment_limit_spin = QSpinBox()
        self.comment_limit_spin.setRange(1, 10)
        self.comment_limit_spin.setValue(self.comment_limit_data)
        limit_layout.addWidget(self.comment_limit_spin)
        behavior_layout.addLayout(limit_layout)

        delay_layout = QHBoxLayout()
        self.delay_min_label = QLabel("Delay Min (s):")
        delay_layout.addWidget(self.delay_min_label)
        self.delay_min_spin = QSpinBox()
        self.delay_min_spin.setRange(1, 3600)
        self.delay_min_spin.setValue(self.delay_range_data[0])
        delay_layout.addWidget(self.delay_min_spin)

        self.delay_max_label = QLabel("Delay Max (s):")
        delay_layout.addWidget(self.delay_max_label)
        self.delay_max_spin = QSpinBox()
        self.delay_max_spin.setRange(1, 3600)
        self.delay_max_spin.setValue(self.delay_range_data[1])
        delay_layout.addWidget(self.delay_max_spin)
        behavior_layout.addLayout(delay_layout)
        
        self.behavior_group.setLayout(behavior_layout)
        settings_tab_layout.addWidget(self.behavior_group)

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
        
        self.mobile_check = QCheckBox("Mobile Mode")
        self.mobile_check.setChecked(self.profile_settings.get("is_mobile", False))
        win_layout.addWidget(self.mobile_check)
        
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
        
        # Save Button
        self.save_settings_btn = QPushButton("Save All Settings")
        self.save_settings_btn.clicked.connect(self.save_settings)
        settings_tab_layout.addWidget(self.save_settings_btn)
        
        settings_tab_layout.addStretch()
        self.tabs.addTab(self.settings_tab, "Settings")
        
        # ================== TAB 5: HISTORY / LỊCH SỬ ==================
        self.history_tab = QWidget()
        history_layout = QVBoxLayout(self.history_tab)
        
        # Controls
        hist_controls = QHBoxLayout()
        
        self.history_filter_label = QLabel("Filter Profile:")
        hist_controls.addWidget(self.history_filter_label)
        
        self.history_profile_filter = QComboBox()
        self.history_profile_filter.addItem("All / Tất cả", "all")
        # Items for filter will be updated when loading UI or on show, 
        # but for simplicity let's populate them now or in load_history_ui
        self.history_profile_filter.currentIndexChanged.connect(self.load_history_ui)
        hist_controls.addWidget(self.history_profile_filter)

        self.refresh_hist_btn = QPushButton("Refresh History / Tải lại")
        self.refresh_hist_btn.clicked.connect(self.load_history_ui)
        hist_controls.addWidget(self.refresh_hist_btn)
        
        self.clear_hist_btn = QPushButton("Clear History / Xóa lịch sử")
        self.clear_hist_btn.setStyleSheet("background-color: #f44336; color: white;")
        self.clear_hist_btn.clicked.connect(self.clear_history_data)
        hist_controls.addWidget(self.clear_hist_btn)
        
        hist_controls.addStretch()
        history_layout.addLayout(hist_controls)
        
        # History Table
        self.hist_table = QTableWidget()
        self.hist_table.setColumnCount(4)
        self.hist_table.setHorizontalHeaderLabels(["Profile ID", "Post ID", "Link Posts", "Timestamp / Thời gian"])
        self.hist_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.hist_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.hist_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeToContents)
        history_layout.addWidget(self.hist_table)
        
        self.tabs.addTab(self.history_tab, "History")
        
        # ================== TAB 6: HELP / HƯỚNG DẪN ==================
        self.help_tab = QWidget()
        help_layout = QVBoxLayout(self.help_tab)
        
        self.help_text = QTextEdit()
        self.help_text.setReadOnly(True)
        self.help_text.setStyleSheet("font-size: 11px; line-height: 1.6;")
        help_layout.addWidget(self.help_text)
        
        self.tabs.addTab(self.help_tab, "Help / Hướng Dẫn")

        # ================== TAB 7: REPLY COMMENTS ==================
        self.reply_tab = QWidget()
        reply_layout = QVBoxLayout(self.reply_tab)
        
        # Profile Selector
        reply_header_layout = QHBoxLayout()
        self.reply_profile_label = QLabel("Select Profile / Chọn Profile:")
        reply_header_layout.addWidget(self.reply_profile_label)
        self.reply_profile_selector = QComboBox()
        self.reply_profile_selector.addItem("Global / Tất cả", "global")
        for i in range(1, self.profile_count + 1):
            name = self.profile_names.get(str(i), f"Profile {i}")
            self.reply_profile_selector.addItem(f"[{i}] {name}", str(i))
        self.reply_profile_selector.currentIndexChanged.connect(self.on_reply_profile_changed)
        reply_header_layout.addWidget(self.reply_profile_selector)
        reply_header_layout.addStretch()
        reply_layout.addLayout(reply_header_layout)

        # Enable Checkbox
        self.reply_enable_check = QCheckBox("Enable Reply Comment Mode / Bật Chế độ Reply Comment")
        self.reply_enable_check.setChecked(self.reply_comments_enabled)
        reply_layout.addWidget(self.reply_enable_check)

        # Keywords
        self.reply_keyword_label = QLabel("Keywords to Search (in 'View more answers' modal):")
        reply_layout.addWidget(self.reply_keyword_label)
        self.reply_keyword_input = QTextEdit()
        self.reply_keyword_input.setPlaceholderText("inbox\ngiá\ntư vấn")
        self.reply_keyword_input.setText(self.reply_keywords_data)
        reply_layout.addWidget(self.reply_keyword_input)

        # Responses
        self.reply_response_label = QLabel("Responses to Reply (Randomly selected):")
        reply_layout.addWidget(self.reply_response_label)
        self.reply_response_input = QTextEdit()
        self.reply_response_input.setPlaceholderText("Check inbox mình nhé\nĐã ib ạ")
        self.reply_response_input.setText(self.reply_responses_data)
        reply_layout.addWidget(self.reply_response_input)

        # Limit
        limit_layout = QHBoxLayout()
        self.reply_limit_label = QLabel("Max Replies per Post:")
        limit_layout.addWidget(self.reply_limit_label)
        self.reply_limit_spin = QSpinBox()
        self.reply_limit_spin.setRange(1, 50)
        self.reply_limit_spin.setValue(self.reply_limit_data)
        limit_layout.addWidget(self.reply_limit_spin)
        limit_layout.addStretch()
        reply_layout.addLayout(limit_layout)

        # Save Button
        self.save_reply_btn = QPushButton("Save Reply Settings")
        self.save_reply_btn.clicked.connect(self.save_reply_settings)
        reply_layout.addWidget(self.save_reply_btn)
        
        self.tabs.addTab(self.reply_tab, "Reply Comments")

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
        
        # History Auto-Refresh Timer
        self.last_history_mtime = 0
        self.history_timer = QTimer()
        self.history_timer.timeout.connect(self.check_history_update)
        self.history_timer.start(2000) # Check every 2 seconds
        
        # Connect Table Double Click
        self.hist_table.cellDoubleClicked.connect(self.on_history_cell_double_clicked)
        
        self.update_ui_text()
        self.update_schedule_status()
        self.update_help_text()
        self.log("Application started.")

    def load_data(self):
        try:
            if os.path.exists("profiles.json"):
                with open("profiles.json", "r", encoding='utf-8') as f:
                    data = json.load(f)
                    if "names" not in data and "count" not in data:
                         return {"names": data, "count": max(5, len(data)), "proxies": {}, "cookies": {}}
                    return data
        except:
            pass
        return {"names": {}, "count": 5, "proxies": {}, "cookies": {}}

    def save_data(self):
        try:
            # Get schedule time
            schedule_time_str = self.schedule_time_edit.time().toString("HH:mm")
            data = {
                "names": self.profile_names,
                "count": self.profile_count,
                "proxies": self.profile_proxies,
                "cookies": self.profile_cookies,
                "groups": self.group_list_data, # Global groups
                "profile_groups": self.profile_groups_data, # Per-profile groups
                "fallback_comments": self.comment_list_data,
                "profile_comments": self.profile_comments_data,
                "filtering_keywords": self.keyword_list_data,
                "profile_keywords": self.profile_keywords_data,
                "analyze_prompt": self.analyze_prompt_data,
                "profile_analyze_prompts": self.profile_analyze_prompts_data,
                "reply_prompt": self.reply_prompt_data,
                "profile_reply_prompts": self.profile_reply_prompts_data,
                "daily_limit": self.daily_limit_spin.value(),
                "comment_limit": self.comment_limit_spin.value(),
                "delay_range": [self.delay_min_spin.value(), self.delay_max_spin.value()],
                "ui_lang": getattr(self, "ui_lang", "English"),
                "name_lang": getattr(self, "name_lang", "English"),
                "schedule_enabled": self.schedule_enable_check.isChecked(),
                "schedule_time": schedule_time_str,
                "schedule_daily": self.schedule_daily_check.isChecked(),
                "schedule_last_run": getattr(self, "schedule_last_run", None),
                "settings": {
                    "width": self.width_spin.value(),
                    "height": self.height_spin.value(),
                    "scale": self.scale_spin.value(),
                    "scale": self.scale_spin.value(),
                    "is_mobile": self.mobile_check.isChecked()
                },
                "reply_comments_enabled": self.reply_enable_check.isChecked(),
                "reply_keywords": self.reply_keywords_data,
                "reply_responses": self.reply_responses_data,
                "reply_limit": self.reply_limit_data,
                "profile_reply_settings": self.profile_reply_data
            }
            with open("profiles.json", "w", encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Error saving data: {e}")

    def on_group_profile_changed(self, index):
        # Save current text to previous selection before switching
        # (This logic is a bit tricky since we don't know the PREVIOUS index easily)
        # For simplicity, we assume user saves before switching, or we auto-save.
        # Let's just load the new data.
        profile_id = self.group_profile_selector.currentData()
        if profile_id == "global":
            self.group_input.setText(self.group_list_data)
        else:
            txt = self.profile_groups_data.get(profile_id, "")
            self.group_input.setText(txt)

    def save_groups(self):
        profile_id = self.group_profile_selector.currentData()
        txt = self.group_input.toPlainText()
        
        if profile_id == "global":
            self.group_list_data = txt
        else:
            self.profile_groups_data[profile_id] = txt
            
        self.save_data()
        self.log(f"Groups saved for {self.group_profile_selector.currentText()}.")

    def on_comment_profile_changed(self, index):
        profile_id = self.comment_profile_selector.currentData()
        if profile_id == "global":
            self.keyword_input.setText(self.keyword_list_data)
            self.comment_input.setText(self.comment_list_data)
            self.analyze_prompt_input.setText(self.analyze_prompt_data)
            self.reply_prompt_input.setText(self.reply_prompt_data)
        else:
            self.keyword_input.setText(self.profile_keywords_data.get(profile_id, ""))
            self.comment_input.setText(self.profile_comments_data.get(profile_id, ""))
            self.analyze_prompt_input.setText(self.profile_analyze_prompts_data.get(profile_id, ""))
            self.reply_prompt_input.setText(self.profile_reply_prompts_data.get(profile_id, ""))

    def save_comments(self):
        profile_id = self.comment_profile_selector.currentData()
        keywords = self.keyword_input.toPlainText()
        comments = self.comment_input.toPlainText()
        analyze = self.analyze_prompt_input.toPlainText()
        reply = self.reply_prompt_input.toPlainText()
        
        if profile_id == "global":
            self.keyword_list_data = keywords
            self.comment_list_data = comments
            self.analyze_prompt_data = analyze
            self.reply_prompt_data = reply
        else:
            self.profile_keywords_data[profile_id] = keywords
            self.profile_comments_data[profile_id] = comments
            self.profile_analyze_prompts_data[profile_id] = analyze
            self.profile_reply_prompts_data[profile_id] = reply
            
        self.save_data()
        self.log(f"Comment settings saved for {self.comment_profile_selector.currentText()}.")

    def on_reply_profile_changed(self, index):
        profile_id = self.reply_profile_selector.currentData()
        
        if profile_id == "global":
            self.reply_enable_check.setChecked(self.reply_comments_enabled)
            self.reply_keyword_input.setText(self.reply_keywords_data)
            self.reply_response_input.setText(self.reply_responses_data)
            self.reply_limit_spin.setValue(self.reply_limit_data)
        else:
            p_data = self.profile_reply_data.get(profile_id, {})
            self.reply_enable_check.setChecked(p_data.get("enabled", False))
            self.reply_keyword_input.setText(p_data.get("keywords", ""))
            self.reply_response_input.setText(p_data.get("responses", ""))
            self.reply_limit_spin.setValue(p_data.get("limit", 5))

    def save_reply_settings(self):
        profile_id = self.reply_profile_selector.currentData()
        enabled = self.reply_enable_check.isChecked()
        keywords = self.reply_keyword_input.toPlainText()
        responses = self.reply_response_input.toPlainText()
        limit = self.reply_limit_spin.value()
        
        if profile_id == "global":
            self.reply_comments_enabled = enabled
            self.reply_keywords_data = keywords
            self.reply_responses_data = responses
            self.reply_limit_data = limit
        else:
            if profile_id not in self.profile_reply_data:
                self.profile_reply_data[profile_id] = {}
            
            self.profile_reply_data[profile_id]["enabled"] = enabled
            self.profile_reply_data[profile_id]["keywords"] = keywords
            self.profile_reply_data[profile_id]["responses"] = responses
            self.profile_reply_data[profile_id]["limit"] = limit
            
        self.save_data()
        self.log(f"Reply settings saved for {self.reply_profile_selector.currentText()}.")

    # Alias for compatibility
    def save_profiles(self):
        self.save_data()

    def save_settings(self):
        # We just call save_data to persist everything
        self.save_data()
        self.schedule_enabled = self.schedule_enable_check.isChecked()
        self.schedule_time = self.schedule_time_edit.time().toString("HH:mm")
        self.schedule_daily = self.schedule_daily_check.isChecked()
        self.update_schedule_status()
        self.log("Settings saved.")

    def save_reply_settings(self):
        self.save_data()
        self.log("Reply Comment settings saved.")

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
        
        # Delete Button
        delete_btn = QPushButton("Delete")
        delete_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 5px;")
        delete_btn.clicked.connect(lambda checked, pid=int(profile_id): self.delete_profile(pid))
        controls_layout.addWidget(delete_btn)
        
        self.table.setCellWidget(row_idx, 5, controls_widget)

    def add_profile(self):
        self.profile_count += 1
        self.table.setRowCount(self.profile_count)
        
        # Generate Name based on setting
        import random
        vn_names = ["Nguyễn Văn", "Trần Thị", "Lê Văn", "Phạm Thị", "Hoàng Văn", "Vũ Thị"]
        en_names = ["John", "Jane", "Michael", "Emily", "Robert", "Sarah"]
        
        pool = vn_names if getattr(self, "name_lang", "English") == "Vietnamese" else en_names
        name = f"{random.choice(pool)} {random.randint(100, 999)}"
        
        self.profile_names[str(self.profile_count)] = name

        self.is_initializing_table = True
        self.render_row(self.profile_count - 1)
        self.is_initializing_table = False
        
        self.save_data()
        self.log(f"Added Profile {self.profile_count}.")
    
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
        old_proxies = self.profile_proxies.copy()
        old_cookies = self.profile_cookies.copy()
        
        self.profile_names = {}
        self.profile_proxies = {}
        self.profile_cookies = {}
        
        new_id = 1
        for old_id in sorted([int(k) for k in old_names.keys() if k != profile_id_str]):
            self.profile_names[str(new_id)] = old_names[str(old_id)]
            if str(old_id) in old_proxies:
                self.profile_proxies[str(new_id)] = old_proxies[str(old_id)]
            if str(old_id) in old_cookies:
                self.profile_cookies[str(new_id)] = old_cookies[str(old_id)]
            new_id += 1
        
        # Update profile count
        self.profile_count -= 1
        if self.profile_count < 1:
            self.profile_count = 1
        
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

    def log(self, message):
        timestamp = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_area.append(f"[{timestamp}] {message}")

    def load_history_ui(self):
        try:
            # Refresh Filter Items if empty (except 'All')
            if self.history_profile_filter.count() <= 1:
                current_data = self.history_profile_filter.currentData()
                self.history_profile_filter.blockSignals(True)
                self.history_profile_filter.clear()
                self.history_profile_filter.addItem("All / Tất cả", "all")
                for i in range(1, self.profile_count + 1):
                     name = self.profile_names.get(str(i), f"Profile {i}")
                     self.history_profile_filter.addItem(f"[{i}] {name}", str(i))
                
                # Restore selection if valid
                idx = self.history_profile_filter.findData(current_data)
                if idx >= 0: self.history_profile_filter.setCurrentIndex(idx)
                self.history_profile_filter.blockSignals(False)

            self.hist_table.setRowCount(0)
            target_profile = self.history_profile_filter.currentData()
            
            if os.path.exists("history.json"):
                with open("history.json", "r", encoding='utf-8') as f:
                    data = json.load(f)
                    
                    rows = []
                    for pid, posts in data.items():
                        # Filter by profile check
                        if target_profile != "all" and pid != target_profile:
                            continue
                            
                        # Get profile name for display? Or just ID. ID is fine.
                        
                        for post_id, val in posts.items():
                            timestamp = ""
                            link = ""
                            
                            if isinstance(val, dict):
                                timestamp = val.get("timestamp", "")
                                link = val.get("link", "")
                            else:
                                timestamp = str(val) # Legacy support
                            
                            rows.append((pid, post_id, link, timestamp))
                    
                    # Sort by timestamp desc (index 3)
                    rows.sort(key=lambda x: x[3], reverse=True)
                    
                    self.hist_table.setRowCount(len(rows))
                    for i, (pid, post_id, link, ts) in enumerate(rows):
                        self.hist_table.setItem(i, 0, QTableWidgetItem(pid))
                        self.hist_table.setItem(i, 1, QTableWidgetItem(post_id))
                        self.hist_table.setItem(i, 2, QTableWidgetItem(link))
                        self.hist_table.setItem(i, 3, QTableWidgetItem(ts))
        except Exception as e:
            self.log(f"Error loading history: {e}")

    def clear_history_data(self):
        reply = QMessageBox.question(
            self, 
            "Confirm Clear", 
            "Are you sure you want to delete ALL history logs? / Bạn có chắc muốn xóa tất cả lịch sử?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            try:
                if os.path.exists("history.json"):
                    os.remove("history.json")
                self.load_history_ui()
                self.log("History cleared.")
            except Exception as e:
                self.log(f"Error clearing history: {e}")

    def check_history_update(self):
        try:
            if not os.path.exists("history.json"):
                return
            
            mtime = os.path.getmtime("history.json")
            if mtime != self.last_history_mtime:
                self.last_history_mtime = mtime
                # Only reload if the tab is visible to avoid lag
                if self.tabs.currentWidget() == self.history_tab:
                    self.load_history_ui()
        except:
            pass

    def on_history_cell_double_clicked(self, row, column):
        try:
            # Get link from column 2
            link_item = self.hist_table.item(row, 2)
            if link_item:
                link = link_item.text()
                if link.startswith("http"):
                    import webbrowser
                    webbrowser.open(link)
        except Exception as e:
            self.log(f"Error opening link: {e}")

    def save_api_key(self):
        key = self.api_key_input.text()
        if key: # In real app, save to file
            self.log("API Key saved.")
        else:
            QMessageBox.warning(self, "Warning", "API Key cannot be empty.")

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
        if profile_id in self.workers and self.workers[profile_id].isRunning():
            self.log(f"Profile {profile_id} is already running.")
            return

        api_key = self.api_key_input.text()
        proxy = self.profile_proxies.get(str(profile_id), "").strip()
        cookie = self.profile_cookies.get(str(profile_id), "").strip()
        
        # Get Window Settings
        width = self.width_spin.value()
        height = self.height_spin.value()
        scale = self.scale_spin.value()
        is_mobile = self.mobile_check.isChecked()
        
        # Get Group List
        # Priority: Profile-specific groups > Global groups
        profile_groups_raw = self.profile_groups_data.get(str(profile_id), "").strip()
        if profile_groups_raw:
            raw_groups = profile_groups_raw.split('\n')
            self.log(f"Profile {profile_id}: Using {len(raw_groups)} specific groups.")
        else:
            raw_groups = self.group_list_data.split('\n')
            self.log(f"Profile {profile_id}: No specific groups, using global list.")
            
        group_list = [g.strip() for g in raw_groups if g.strip()]

        # Get Fallback Comments
        profile_comments_raw = self.profile_comments_data.get(str(profile_id), "").strip()
        if profile_comments_raw:
            raw_comments = profile_comments_raw.split('\n')
        else:
            raw_comments = self.comment_list_data.split('\n')
        comment_list = [c.strip() for c in raw_comments if c.strip()]

        # Get Filtering Keywords
        profile_keywords_raw = self.profile_keywords_data.get(str(profile_id), "").strip()
        if profile_keywords_raw:
            raw_keywords = profile_keywords_raw.split('\n')
        else:
            raw_keywords = self.keyword_list_data.split('\n')
        keyword_list = [k.strip().lower() for k in raw_keywords if k.strip()]
        
        # New Settings
        daily_limit = self.daily_limit_spin.value()
        comment_limit = self.comment_limit_spin.value()
        delay_range = [self.delay_min_spin.value(), self.delay_max_spin.value()]
        
        # AI Prompts
        analyze_prompt = self.profile_analyze_prompts_data.get(str(profile_id), "").strip()
        if not analyze_prompt:
            analyze_prompt = self.analyze_prompt_data
            
        reply_prompt = self.profile_reply_prompts_data.get(str(profile_id), "").strip()
        if not reply_prompt:
            reply_prompt = self.reply_prompt_data
            
        profile_reply_config = self.profile_reply_data.get(str(profile_id), {})
        
        reply_settings = {
            "enabled": profile_reply_config.get("enabled", self.reply_comments_enabled),
            "keywords": profile_reply_config.get("keywords", self.reply_keywords_data),
            "responses": profile_reply_config.get("responses", self.reply_responses_data),
            "limit": profile_reply_config.get("limit", self.reply_limit_data)
        }

        # Initialize Worker
        worker = AutomationWorker(
            profile_id=profile_id,
            api_key=api_key,
            group_list=group_list,
            fallback_comments=comment_list,
            filtering_keywords=keyword_list,
            proxy=proxy if proxy else None,
            cookie=cookie if cookie else None,
            window_args={'width': width, 'height': height, 'scale': scale, 'total': self.profile_count, 'is_mobile': is_mobile},
            daily_limit=daily_limit,
            comment_limit=comment_limit,
            delay_range=delay_range,
            analyze_prompt=analyze_prompt if analyze_prompt else None,
            reply_prompt=reply_prompt if reply_prompt else None,
            reply_settings=reply_settings
        )
        worker.log_signal.connect(self.log)
        worker.status_signal.connect(lambda status, r=profile_id-1: self.update_status(r, status))
        worker.action_signal.connect(lambda action, r=profile_id-1: self.update_action(r, action))
        worker.finished.connect(lambda r=profile_id-1: self.on_worker_finished(r))
        
        worker.start()
        self.workers[profile_id] = worker
        self.update_status(profile_id-1, "Starting")

    def stop_single_worker(self, profile_id):
        if profile_id in self.workers:
            self.workers[profile_id].stop()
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
                "save_groups": "Save Groups",
                "save_comments": "Save Comments",
                "save_settings": "Save All Settings",
                "save_lang": "Save & Apply Language",
                # Tabs
                "dashboard": "Dashboard",
                "groups": "Groups List",
                "comments": "Comments",
                "settings": "Settings",
                # Table Headers
                "col_name": "Profile Name",
                "col_status": "Status",
                "col_action": "Last Action",
                "col_proxy": "Proxy (IP:Port)",
                "col_cookie": "Cookie (Netscape/JSON)",
                "col_controls": "Controls",
                # Groups Tab
                "groups_label": "Facebook Groups (one per line):",
                "profile_selector": "Select Profile:",
                "global_opt": "Global / All Profiles",
                # Comments Tab
                "comment_profile_label": "Select Profile:",
                "keyword_label": "Filtering Keywords (post MUST contain one of these to comment, empty = all):",
                "fallback_label": "Fallback Comments (one per line, used if AI ignores):",
                # Comments Tab - Prompts
                "analyze_prompt": "AI Analysis Prompt (Use {post_text}):",
                "reply_prompt": "AI Reply Prompt (Use {reason}, {context_text}):",
                "save_comments": "Save Comments & Prompts",
                # Settings - API
                "api_group": "Gemini API",
                "api_key_label": "API Key:",
                # Settings - Behavior
                "behavior_group": "Behavior Settings",
                "daily_limit": "Daily Comment Limit:",
                "comment_limit": "Comments per Post:",
                "delay_min": "Delay Min (s):",
                "delay_max": "Delay Max (s):",
                # Settings - Window
                "win_group": "Browser Window",
                "width_label": "Width:",
                "height_label": "Height:",
                "scale_label": "Scale:",
                "mobile_check": "Mobile Mode",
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
                "history_tab": "History",
                "filter_profile": "Filter Profile:",
                "reply_tab": "Reply Comments",
                # Reply Tab
                "reply_enable_check": "Enable Reply Comment Mode",
                "reply_keyword_label": "Keywords to Search (in 'View more answers' modal):",
                "reply_response_label": "Responses to Reply (Randomly selected):",
                "reply_limit_label": "Max Replies per Post:",
                "save_reply_btn": "Save Reply Settings",
            },
            "Vietnamese": {
                # Buttons
                "start_all": "Chạy Tất Cả",
                "stop_all": "Dừng Tất Cả",
               "add_profile": "+ Thêm Profile",
                "delete_profile": "Xóa",
                "save_groups": "Lưu Nhóm",
                "save_comments": "Lưu Bình Luận",
                "save_settings": "Lưu Toàn Bộ",
                "save_lang": "Lưu & Áp Dụng",
                # Tabs
                "dashboard": "Bảng Điều Khiển",
                "groups": "Danh Sách Nhóm",
                "comments": "Bình Luận",
                "settings": "Cài Đặt",
                # Table Headers
                "col_name": "Tên Profile",
                "col_status": "Trạng Thái",
                "col_action": "Hoạt Động",
                "col_proxy": "Proxy (IP:Port)",
                "col_cookie": "Cookie (Netscape/JSON)",
                "col_controls": "Điều Khiển",
                # Groups Tab
                "groups_label": "Danh sách nhóm Facebook (mỗi dòng 1 link):",
                "profile_selector": "Chọn Profile:",
                "global_opt": "Chung / Tất cả Profile",
                # Comments Tab
                "comment_profile_label": "Chọn Profile:",
                "keyword_label": "Từ khóa lọc (bài viết PHẢI chứa từ này, để trống = tất cả):",
                "fallback_label": "Bình luận dự phòng (mỗi dòng 1 câu, dùng khi AI bỏ qua):",
                # Comments Tab - Prompts
                "analyze_prompt": "Prompt Phân tích AI (Dùng {post_text}):",
                "reply_prompt": "Prompt Trả lời AI (Dùng {reason}, {context_text}):",
                "save_comments": "Lưu Bình Luận & Prompt",
                # Settings - API
                "api_group": "Gemini API",
                "api_key_label": "Khóa API:",
                # Settings - Behavior
                "behavior_group": "Cài Đặt Hành Vi",
                "daily_limit": "Giới hạn bình luận ngày:",
                "comment_limit": "Số bình luận / bài viết:",
                "delay_min": "Chờ tối thiểu (s):",
                "delay_max": "Chờ tối đa (s):",
                # Settings - Window
                "win_group": "Cửa Sổ Trình Duyệt",
                "width_label": "Rộng:",
                "height_label": "Cao:",
                "scale_label": "Tỷ Lệ:",
                "mobile_check": "Chế Độ Di Động",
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
                "history_tab": "Lịch Sử",
                "filter_profile": "Lọc theo Profile:",
                "reply_tab": "Trả lời bình luận",
                # Reply Tab
                "reply_enable_check": "Bật chế độ Trả lời bình luận",
                "reply_keyword_label": "Từ khóa tìm kiếm (trong modal 'Xem thêm câu trả lời'):",
                "reply_response_label": "Nội dung trả lời (Chọn ngẫu nhiên):",
                "reply_limit_label": "Số lượng trả lời tối đa mỗi bài:",
                "save_reply_btn": "Lưu Cài đặt Trả lời",
            }
        }
        
        t = texts.get(self.ui_lang, texts["English"])
        
        # Buttons
        self.start_all_btn.setText(t["start_all"])
        self.stop_all_btn.setText(t["stop_all"])
        self.add_profile_btn.setText(t["add_profile"])
        self.save_groups_btn.setText(t["save_groups"])
        self.save_comments_btn.setText(t["save_comments"])
        self.save_settings_btn.setText(t["save_settings"])
        self.save_lang_btn.setText(t["save_lang"])
        
        # Tabs
        self.tabs.setTabText(0, t["dashboard"])
        self.tabs.setTabText(1, t["groups"])
        self.tabs.setTabText(2, t["comments"])
        self.tabs.setTabText(3, t["settings"])
        self.tabs.setTabText(4, t["history_tab"])
        self.tabs.setTabText(3, t["settings"])
        self.tabs.setTabText(4, t["history_tab"])
        self.tabs.setTabText(5, t["help_tab"])
        self.tabs.setTabText(6, t["reply_tab"])
        
        if hasattr(self, 'history_filter_label'):
             self.history_filter_label.setText(t["filter_profile"])
             
        # Labels - Reply Tab
        if hasattr(self, 'reply_enable_check'):
             self.reply_enable_check.setText(t["reply_enable_check"])
             self.reply_keyword_label.setText(t["reply_keyword_label"])
             self.reply_response_label.setText(t["reply_response_label"])
             self.reply_limit_label.setText(t["reply_limit_label"])
             self.save_reply_btn.setText(t["save_reply_btn"])
             
        # Initialize History UI if needed (force populate filter)
        if hasattr(self, 'load_history_ui'):
             self.load_history_ui()
        
        # Update help text
        self.update_help_text()
        
        # Table Headers
        self.table.setHorizontalHeaderLabels([
            t["col_name"], t["col_status"], t["col_action"],
            t["col_proxy"], t["col_cookie"], t["col_controls"]
        ])
        
        # Labels - Groups List
        self.groups_label.setText(t["groups_label"])
        self.profile_selector_label.setText(t["profile_selector"])
        # Update combobox global item text
        self.group_profile_selector.setItemText(0, t["global_opt"])

        # Labels - Comments
        self.comment_profile_label.setText(t["comment_profile_label"])
        # Update comment profile selector global item
        self.comment_profile_selector.setItemText(0, t["global_opt"])
        
        self.keyword_label.setText(t["keyword_label"])
        self.fallback_label.setText(t["fallback_label"])
        self.analyze_prompt_label.setText(t["analyze_prompt"])
        self.reply_prompt_label.setText(t["reply_prompt"])
        
        # Settings
        self.key_group.setTitle(t["api_group"])
        self.api_key_label.setText(t["api_key_label"])
        
        self.behavior_group.setTitle(t["behavior_group"])
        self.daily_limit_label.setText(t["daily_limit"])
        self.comment_limit_label.setText(t["comment_limit"])
        self.delay_min_label.setText(t["delay_min"])
        self.delay_max_label.setText(t["delay_max"])
        
        self.win_group.setTitle(t["win_group"])
        self.width_label.setText(t["width_label"])
        self.height_label.setText(t["height_label"])
        self.scale_label.setText(t["scale_label"])
        self.mobile_check.setText(t["mobile_check"])
        
        self.lang_group.setTitle(t["lang_group"])
        self.ui_lang_label.setText(t["ui_lang_label"])
        self.name_lang_label.setText(t["name_lang_label"])
        
        # Schedule
        self.schedule_group.setTitle(t["schedule_group"])
        self.schedule_enable_check.setText(t["schedule_enable"])
        self.schedule_time_label.setText(t["schedule_time_label"])
        self.schedule_daily_check.setText(t["schedule_daily"])
        self.update_schedule_status()
    
    def update_help_text(self):
        """Update help text based on current language"""
        if not hasattr(self, 'help_text'):
            return
        
        help_content = {
            "English": """
<h2>📖 User Guide</h2>

<h3>1. Dashboard Tab</h3>
<p><b>Profile Management:</b></p>
<ul>
    <li><b>Add Profile:</b> Click "+ Add Profile" button to create a new profile</li>
    <li><b>Edit Profile:</b> Click on Profile Name, Proxy, or Cookie fields to edit</li>
    <li><b>Delete Profile:</b> Click "Delete" button in the Controls column</li>
    <li><b>Start/Stop:</b> Use "Start" or "Stop" button for individual profiles, or "Start All"/"Stop All" for all profiles</li>
</ul>

<p><b>Profile Configuration:</b></p>
<ul>
    <li><b>Profile Name:</b> Edit directly in the table</li>
    <li><b>Proxy:</b> Format: IP:Port (e.g., 192.168.1.1:8080)</li>
    <li><b>Cookie:</b> Paste Netscape or JSON format cookie</li>
</ul>

<h3>2. Groups List Tab</h3>
<ul>
    <li>Paste Facebook group URLs (one per line)</li>
    <li>Example: https://www.facebook.com/groups/example1</li>
    <li>Click "Save Groups" to save your list</li>
</ul>

<h3>3. Comments Tab</h3>
<p><b>Filtering Keywords:</b> Enter keywords that posts MUST contain to be processed.</p>
<p><b>Fallback Comments:</b> Used when AI decides not to reply or fails.</p>
<p><b>AI Prompts:</b> Customize how AI analyzes and replies. Use {post_text} in Analysis and {reason}, {context_text} in Reply.</p>

<h3>4. Settings Tab</h3>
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

<h3>5. How It Works</h3>
<ol>
    <li>Configure your profiles with cookies and proxies (optional)</li>
    <li>Add Facebook group URLs</li>
    <li>Set up filtering keywords and fallback comments</li>
    <li>Enter your Gemini API key</li>
    <li>Click "Start All" or start individual profiles</li>
    <li>The bot will automatically:
        <ul>
            <li>Join groups if needed</li>
            <li>Scroll through posts</li>
            <li>Analyze posts using AI</li>
            <li>Comment on relevant posts</li>
        </ul>
    </li>
</ol>

<h3>⚠️ Important Notes</h3>
<ul>
    <li>Always use valid cookies for Facebook accounts</li>
    <li>Don't run too many profiles simultaneously to avoid detection</li>
    <li>Use proxies to avoid IP bans</li>
    <li>Monitor the log area for status updates</li>
    <li>Stop profiles before closing the application</li>
</ul>

<p><b>Created by: @huyit32</b></p>
            """,
            "Vietnamese": """
<h2>📖 Hướng Dẫn Sử Dụng</h2>

<h3>1. Tab Bảng Điều Khiển</h3>
<p><b>Quản Lý Profile:</b></p>
<ul>
    <li><b>Thêm Profile:</b> Nhấn nút "+ Thêm Profile" để tạo profile mới</li>
    <li><b>Sửa Profile:</b> Nhấn vào các ô Tên Profile, Proxy, hoặc Cookie để chỉnh sửa</li>
    <li><b>Xóa Profile:</b> Nhấn nút "Xóa" trong cột Điều Khiển</li>
    <li><b>Chạy/Dừng:</b> Dùng nút "Start"/"Stop" cho từng profile, hoặc "Chạy Tất Cả"/"Dừng Tất Cả" cho tất cả</li>
</ul>

<p><b>Cấu Hình Profile:</b></p>
<ul>
    <li><b>Tên Profile:</b> Sửa trực tiếp trong bảng</li>
    <li><b>Proxy:</b> Định dạng: IP:Port (ví dụ: 192.168.1.1:8080)</li>
    <li><b>Cookie:</b> Dán cookie định dạng Netscape hoặc JSON</li>
</ul>

<h3>2. Tab Danh Sách Nhóm</h3>
<ul>
    <li>Dán link các nhóm Facebook (mỗi dòng một link)</li>
    <li>Ví dụ: https://www.facebook.com/groups/example1</li>
    <li>Nhấn "Lưu Nhóm" để lưu danh sách</li>
</ul>

<h3>3. Tab Bình Luận</h3>
<p><b>Từ Khóa Lọc:</b> Nhập các từ khóa mà bài viết PHẢI chứa để bot tương tác.</p>
<p><b>Bình Luận Dự Phòng:</b> Dùng khi AI không trả lời hoặc lỗi.</p>
<p><b>Prompt AI:</b> Tùy chỉnh cách AI phân tích và trả lời. Dùng {post_text} trong Phân tích và {reason}, {context_text} trong Trả lời.</p>

<h3>4. Tab Cài Đặt</h3>
<p><b>Gemini API:</b> Cần thiết để chạy logic AI.</p>
<p><b>Hành Vi:</b> 
    <ul>
        <li><b>Giới Hạn Ngày:</b> Số bình luận tối đa mỗi profile được chạy mỗi phiên.</li>
        <li><b>Số Bình Luận/Bài:</b> Số lượt trả lời cho mỗi bài viết.</li>
        <li><b>Thời Gian Chờ:</b> Thời gian chờ ngẫu nhiên giữa các lần bình luận để tránh bị quét.</li>
    </ul>
</p>
<p><b>Cửa Sổ Trình Duyệt:</b> Chỉnh kích thước, tỷ lệ hoặc bật Chế Độ Di Động.</p>
<p><b>Hẹn Giờ:</b> Tự động chạy tất cả profile vào giờ đã định.</p>

<p><b>Cài Đặt Ngôn Ngữ:</b></p>
<ul>
    <li>Chọn ngôn ngữ giao diện (Tiếng Anh/Tiếng Việt)</li>
    <li>Chọn ngôn ngữ tạo tên profile</li>
</ul>

<h3>5. Cách Hoạt Động</h3>
<ol>
    <li>Cấu hình profiles với cookie và proxy (tùy chọn)</li>
    <li>Thêm link các nhóm Facebook</li>
    <li>Thiết lập từ khóa lọc và bình luận dự phòng</li>
    <li>Nhập khóa API Gemini</li>
    <li>Nhấn "Chạy Tất Cả" hoặc chạy từng profile</li>
    <li>Bot sẽ tự động:
        <ul>
            <li>Tham gia nhóm nếu cần</li>
            <li>Cuộn qua các bài viết</li>
            <li>Phân tích bài viết bằng AI</li>
            <li>Bình luận vào các bài viết liên quan</li>
        </ul>
    </li>
</ol>

<h3>⚠️ Lưu Ý Quan Trọng</h3>
<ul>
    <li>Luôn sử dụng cookie hợp lệ cho tài khoản Facebook</li>
    <li>Không chạy quá nhiều profiles cùng lúc để tránh bị phát hiện</li>
    <li>Sử dụng proxy để tránh bị chặn IP</li>
    <li>Theo dõi vùng log để cập nhật trạng thái</li>
    <li>Dừng profiles trước khi đóng ứng dụng</li>
</ul>

<p><b>Được tạo bởi: @huyit32</b></p>
            """
        }
        
        lang = getattr(self, 'ui_lang', 'English')
        content = help_content.get(lang, help_content['English'])
        self.help_text.setHtml(content)