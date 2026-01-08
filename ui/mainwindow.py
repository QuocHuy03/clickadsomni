from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QTableWidget, QTableWidgetItem, QLabel, 
                             QLineEdit, QTextEdit, QHeaderView, QGroupBox, QMessageBox,
                             QSpinBox, QDoubleSpinBox)
from PyQt5.QtCore import pyqtSlot, Qt
from core.worker import AutomationWorker
import datetime
import json
import os
import time

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Facebook Interaction Tool - Gemini Powered")
        self.resize(1200, 700)
        
        # Load state
        data = self.load_data()
        self.profile_names = data.get("names", {})
        self.profile_proxies = data.get("proxies", {})
        self.profile_count = data.get("count", 5)
        self.profile_settings = data.get("settings", {"width": 500, "height": 600, "scale": 0.7})
        
        # Central Widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Main Layout
        main_layout = QVBoxLayout(central_widget)
        
        # --- Settings Section ---
        settings_group = QGroupBox("Settings")
        # --- Settings Section ---
        settings_group = QGroupBox("Settings")
        settings_layout = QHBoxLayout()
        
        settings_layout.addWidget(QLabel("Gemini Key:"))
        self.api_key_input = QLineEdit()
        self.api_key_input.setPlaceholderText("Enter Key...")
        self.api_key_input.setEchoMode(QLineEdit.Password)
        settings_layout.addWidget(self.api_key_input)

        # Window Size Settings
        settings_layout.addWidget(QLabel("W:"))
        self.width_spin = QSpinBox()
        self.width_spin.setRange(200, 3000)
        self.width_spin.setValue(self.profile_settings.get("width", 500))
        settings_layout.addWidget(self.width_spin)

        settings_layout.addWidget(QLabel("H:"))
        self.height_spin = QSpinBox()
        self.height_spin.setRange(200, 3000)
        self.height_spin.setValue(self.profile_settings.get("height", 600))
        settings_layout.addWidget(self.height_spin)

        settings_layout.addWidget(QLabel("Scale:"))
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.1, 3.0)
        self.scale_spin.setSingleStep(0.1)
        self.scale_spin.setValue(self.profile_settings.get("scale", 0.7))
        settings_layout.addWidget(self.scale_spin)
        
        self.save_key_btn = QPushButton("Save Settings")
        self.save_key_btn.clicked.connect(self.save_settings)
        settings_layout.addWidget(self.save_key_btn)
        
        settings_group.setLayout(settings_layout)
        main_layout.addWidget(settings_group)
        
        # --- Global Controls ---
        control_layout = QHBoxLayout()
        self.start_all_btn = QPushButton("Start All Processes")
        self.start_all_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold; padding: 10px;")
        self.start_all_btn.clicked.connect(self.start_all_workers)
        
        self.stop_all_btn = QPushButton("Stop All Processes")
        self.stop_all_btn.setStyleSheet("background-color: #f44336; color: white; font-weight: bold; padding: 10px;")
        self.stop_all_btn.clicked.connect(self.stop_all_workers)
        
        self.add_profile_btn = QPushButton("+ Add Profile")
        self.add_profile_btn.setStyleSheet("background-color: #2196F3; color: white; font-weight: bold; padding: 10px;")
        self.add_profile_btn.clicked.connect(self.add_profile)
        
        control_layout.addWidget(self.start_all_btn)
        control_layout.addWidget(self.stop_all_btn)
        control_layout.addWidget(self.add_profile_btn)
        main_layout.addLayout(control_layout)
        
        # --- Accounts Table ---
        self.table = QTableWidget()
        # Cols: Name, Status, Action, Proxy, Controls
        self.table.setColumnCount(5) 
        self.table.setHorizontalHeaderLabels(["Profile Name (Editable)", "Status", "Last Action", "Proxy (IP:Port)", "Controls"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        
        self.table.itemChanged.connect(self.on_table_item_changed)
        main_layout.addWidget(self.table)
        
        # --- Logs ---
        log_group = QGroupBox("Activity Logs")
        log_layout = QVBoxLayout()
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        log_layout.addWidget(self.log_area)
        log_group.setLayout(log_layout)
        main_layout.addWidget(log_group)
        
        # State
        self.workers = {}
        
        self.is_initializing_table = True
        self.init_table_data()
        self.is_initializing_table = False

    def load_data(self):
        try:
            if os.path.exists("profiles.json"):
                with open("profiles.json", "r", encoding='utf-8') as f:
                    data = json.load(f)
                    if "names" not in data and "count" not in data:
                         return {"names": data, "count": max(5, len(data)), "proxies": {}}
                    return data
        except:
            pass
        return {"names": {}, "count": 5, "proxies": {}}

    def save_data(self):
        try:
            data = {
                "names": self.profile_names,
                "count": self.profile_count,
                "proxies": self.profile_proxies,
                "settings": {
                    "width": self.width_spin.value(),
                    "height": self.height_spin.value(),
                    "scale": self.scale_spin.value()
                }
            }
            with open("profiles.json", "w", encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            self.log(f"Error saving data: {e}")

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
        
        # 4: Toggle Button
        btn = QPushButton("Start")
        btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        btn.clicked.connect(lambda checked, pid=int(profile_id): self.toggle_single_worker(pid))
        self.table.setCellWidget(row_idx, 4, btn)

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
        
        # Get Window Settings
        width = self.width_spin.value()
        height = self.height_spin.value()
        scale = self.scale_spin.value()
        
        worker = AutomationWorker(
            profile_id, api_key, 
            proxy=proxy if proxy else None,
            window_args={'width': width, 'height': height, 'scale': scale, 'total': self.profile_count}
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
            
        # Update Toggle Button
        btn = self.table.cellWidget(row, 4)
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
