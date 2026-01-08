from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox, QCheckBox, QTabWidget)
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
        
        groups_layout.addWidget(QLabel("Paste Group URLs below (one per line):"))
        self.group_input = QTextEdit()
        self.group_input.setPlaceholderText("https://www.facebook.com/groups/example1\nhttps://www.facebook.com/groups/example2")
        self.group_input.setText(self.group_list_data)
        groups_layout.addWidget(self.group_input)
        
        save_groups_btn = QPushButton("Save Groups")
        save_groups_btn.clicked.connect(self.save_groups) # We can reuse save_settings/data
        groups_layout.addWidget(save_groups_btn)
        
        self.tabs.addTab(self.groups_tab, "Groups List")

        # ================== TAB 3: COMMENTS (Fallback) ==================
        self.comments_tab = QWidget()
        comments_layout = QVBoxLayout(self.comments_tab)
        
        comments_layout.addWidget(QLabel("Fallback Comments (one per line, used if AI ignores):"))
        self.comment_input = QTextEdit()
        self.comment_input.setPlaceholderText("Tuyệt vời\nInobx mình nhé\nXin giá")
        self.comment_input.setText(self.comment_list_data)
        comments_layout.addWidget(self.comment_input)
        
        save_comments_btn = QPushButton("Save Comments")
        save_comments_btn.clicked.connect(self.save_comments) 
        comments_layout.addWidget(save_comments_btn)
        
        self.tabs.addTab(self.comments_tab, "Comments")

        # ================== TAB 4: SETTINGS ==================
        self.settings_tab = QWidget()
        settings_tab_layout = QVBoxLayout(self.settings_tab)
        
        # API Key
        key_group = QGroupBox("Gemini API")
        key_layout = QVBoxLayout()
        key_layout.addWidget(QLabel("API Key:"))
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        key_layout.addWidget(self.api_key_input)
        key_group.setLayout(key_layout)
        settings_tab_layout.addWidget(key_group)

        # Window Settings
        win_group = QGroupBox("Browser Window")
        win_layout = QHBoxLayout()
        
        win_layout.addWidget(QLabel("Width:"))
        self.width_spin = QSpinBox()
        self.width_spin.setRange(200, 3000)
        self.width_spin.setValue(self.profile_settings.get("width", 500))
        win_layout.addWidget(self.width_spin)

        win_layout.addWidget(QLabel("Height:"))
        self.height_spin = QSpinBox()
        self.height_spin.setRange(200, 3000)
        self.height_spin.setValue(self.profile_settings.get("height", 600))
        win_layout.addWidget(self.height_spin)

        win_layout.addWidget(QLabel("Scale:"))
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.1, 3.0)
        self.scale_spin.setSingleStep(0.1)
        self.scale_spin.setValue(self.profile_settings.get("scale", 0.7))
        win_layout.addWidget(self.scale_spin)
        
        self.mobile_check = QCheckBox("Mobile Mode")
        self.mobile_check.setChecked(self.profile_settings.get("is_mobile", False))
        win_layout.addWidget(self.mobile_check)
        
        win_group.setLayout(win_layout)
        settings_tab_layout.addWidget(win_group)
        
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
        
        worker = AutomationWorker(
            profile_id, api_key, 
            group_list=group_list,
            fallback_comments=comment_list,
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
