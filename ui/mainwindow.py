from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox, QCheckBox, QTabWidget, QComboBox)
from PyQt5.QtCore import pyqtSlot, Qt
from core.worker import AutomationWorker
import datetime
import json
import os
import time

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Facebook Interaction Tool - @huyit32")
        self.resize(1200, 700)
        
        # Load state
        data = self.load_data()
        self.profile_names = data.get("names", {})
        self.profile_proxies = data.get("proxies", {})
        self.profile_cookies = data.get("cookies", {}) # Load cookies
        self.profile_count = data.get("count", 5)
        self.profile_settings = data.get("settings", {"width": 500, "height": 600, "scale": 0.7, "is_mobile": False})
        self.group_list_data = data.get("groups", "") # Load groups
        self.comment_list_data = data.get("fallback_comments", "") # Load fallback comments
        self.keyword_list_data = data.get("filtering_keywords", "") # Load keywords
        self.ui_lang = data.get("ui_lang", "English")
        self.name_lang = data.get("name_lang", "English")
        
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
        
        self.groups_label = QLabel("Paste Group URLs below (one per line):")
        groups_layout.addWidget(self.groups_label)
        self.group_input = QTextEdit()
        self.group_input.setPlaceholderText("https://www.facebook.com/groups/example1\nhttps://www.facebook.com/groups/example2")
        self.group_input.setText(self.group_list_data)
        groups_layout.addWidget(self.group_input)
        
        self.save_groups_btn = QPushButton("Save Groups")
        self.save_groups_btn.clicked.connect(self.save_groups)
        groups_layout.addWidget(self.save_groups_btn)
        
        self.tabs.addTab(self.groups_tab, "Groups List")

        # ================== TAB 3: COMMENTS (Fallback) ==================
        self.comments_tab = QWidget()
        comments_layout = QVBoxLayout(self.comments_tab)
        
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
        
        self.save_comments_btn = QPushButton("Save Comments")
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
        
        # Save Button
        self.save_settings_btn = QPushButton("Save All Settings")
        self.save_settings_btn.clicked.connect(self.save_settings)
        settings_tab_layout.addWidget(self.save_settings_btn)
        
        settings_tab_layout.addStretch()
        self.tabs.addTab(self.settings_tab, "Settings")

        # Initialize Data
        self.workers = {}
        self.is_initializing_table = False
        self.init_table_data()
        
        # Set language combo boxes to saved values
        self.ui_lang_combo.setCurrentText(self.ui_lang)
        self.name_gen_combo.setCurrentText(self.name_lang)
        
        self.update_ui_text()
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
            data = {
                "names": self.profile_names,
                "count": self.profile_count,
                "proxies": self.profile_proxies,
                "cookies": self.profile_cookies,
                "groups": self.group_input.toPlainText(),
                "fallback_comments": self.comment_input.toPlainText(),
                "filtering_keywords": self.keyword_input.toPlainText(),
                "ui_lang": getattr(self, "ui_lang", "English"),
                "name_lang": getattr(self, "name_lang", "English"),
                "settings": {
                    "width": self.width_spin.value(),
                    "height": self.height_spin.value(),
                    "scale": self.scale_spin.value(),
                    "is_mobile": self.mobile_check.isChecked()
                }
            }
            with open("profiles.json", "w", encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Error saving data: {e}")

    def save_groups(self):
        self.save_data()
        self.log("Groups saved.")
        
    def save_comments(self):
        self.save_data()
        self.log("Comments saved.")

    # Alias for compatibility
    def save_profiles(self):
        self.save_data()

    def save_settings(self):
        # We just call save_data to persist everything
        self.save_data()
        self.log("Settings saved.")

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
        
        # 5: Toggle Button
        btn = QPushButton("Start")
        btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        btn.clicked.connect(lambda checked, pid=int(profile_id): self.toggle_single_worker(pid))
        self.table.setCellWidget(row_idx, 5, btn)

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
        raw_groups = self.group_input.toPlainText().split('\n')
        group_list = [g.strip() for g in raw_groups if g.strip()]

        # Get Fallback Comments
        raw_comments = self.comment_input.toPlainText().split('\n')
        comment_list = [c.strip() for c in raw_comments if c.strip()]

        # Get Filtering Keywords
        raw_keywords = self.keyword_input.toPlainText().split('\n')
        keyword_list = [k.strip().lower() for k in raw_keywords if k.strip()]
        
        worker = AutomationWorker(
            profile_id, api_key, 
            group_list=group_list,
            fallback_comments=comment_list,
            filtering_keywords=keyword_list,
            proxy=proxy if proxy else None,
            cookie=cookie if cookie else None,
            window_args={'width': width, 'height': height, 'scale': scale, 'total': self.profile_count, 'is_mobile': is_mobile}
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
            
        # Update Toggle Button (Column 5)
        btn = self.table.cellWidget(row, 5)
        if btn:
            if status in ["Stopped", "Error", "Idle"]:
                btn.setText("Start")
                btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
            else:
                btn.setText("Stop")
                btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold;")

    def update_action(self, row, action):
        self.table.item(row, 2).setText(action)

    def on_worker_finished(self, row):
        self.update_status(row, "Stopped")

    def apply_language_settings(self):
        new_ui_lang = self.ui_lang_combo.currentText()
        new_name_lang = self.name_gen_combo.currentText()
        
        self.ui_lang = new_ui_lang
        self.name_lang = new_name_lang
        
        self.save_data()
        self.update_ui_text()
        QMessageBox.information(self, "Success", "Language settings saved.")

    def update_ui_text(self):
        # Comprehensive translation dictionary
        texts = {
            "English": {
                # Buttons
                "start_all": "Start All",
                "stop_all": "Stop All",
                "add_profile": "+ Add Profile",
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
                "groups_label": "Paste Group URLs below (one per line):",
                # Comments Tab
                "keyword_label": "Filtering Keywords (post MUST contain one of these to comment, empty = all):",
                "fallback_label": "Fallback Comments (one per line, used if AI ignores):",
                # Settings - API
                "api_group": "Gemini API",
                "api_key_label": "API Key:",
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
            },
            "Vietnamese": {
                # Buttons
                "start_all": "Chạy Tất Cả",
                "stop_all": "Dừng Tất Cả",
               "add_profile": "+ Thêm Profile",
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
                "groups_label": "Dán link nhóm bên dưới (mỗi dòng 1 link):",
                # Comments Tab
                "keyword_label": "Từ khóa lọc (bài viết PHẢI chứa từ này, để trống = tất cả):",
                "fallback_label": "Bình luận dự phòng (mỗi dòng 1 câu, dùng khi AI bỏ qua):",
                # Settings - API
                "api_group": "Gemini API",
                "api_key_label": "Khóa API:",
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
        
        # Table Headers
        self.table.setHorizontalHeaderLabels([
            t["col_name"], t["col_status"], t["col_action"],
            t["col_proxy"], t["col_cookie"], t["col_controls"]
        ])
        
        # Labels
        self.groups_label.setText(t["groups_label"])
        self.keyword_label.setText(t["keyword_label"])
        self.fallback_label.setText(t["fallback_label"])
        
        # Settings
        self.key_group.setTitle(t["api_group"])
        self.api_key_label.setText(t["api_key_label"])
        
        self.win_group.setTitle(t["win_group"])
        self.width_label.setText(t["width_label"])
        self.height_label.setText(t["height_label"])
        self.scale_label.setText(t["scale_label"])
        self.mobile_check.setText(t["mobile_check"])
        
        self.lang_group.setTitle(t["lang_group"])
        self.ui_lang_label.setText(t["ui_lang_label"])
        self.name_lang_label.setText(t["name_lang_label"])
