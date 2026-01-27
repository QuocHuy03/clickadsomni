import sys
import logging
from PyQt5.QtWidgets import QApplication, QDialog
from PyQt5.QtGui import QFont
from ui.mainwindow import MainWindow
from auth.auth_guard import KeyLoginDialog, get_device_id

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

API_URL = "http://62.171.131.164:5000"
API_AUTH_ENDPOINT = f"{API_URL}/api/merger_video_ai/auth"

def main():
    app = QApplication(sys.argv)
    
    # Set Global Font
    font = QFont("Open Sans")
    font.setPointSize(10) # Set a reasonable default size
    app.setFont(font)
    
# Authenticate user
    # login_dialog = KeyLoginDialog(API_AUTH_ENDPOINT)
    # if login_dialog.exec_() != QDialog.Accepted or not login_dialog.validated:
    #     logger.warning("Authentication failed or cancelled")
    #     sys.exit(0)
    
    # Get authentication info
    # key_info = login_dialog.key_info
    # key = key_info.get("key")
    # remaining = key_info.get("remaining", 0)
    # device_id = get_device_id()[0]
    
    # logger.info(f"Authentication successful - Key: {key}, Device: {device_id}, Remaining: {remaining}")
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
