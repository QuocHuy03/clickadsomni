import sys
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont
from ui.mainwindow import MainWindow

def main():
    app = QApplication(sys.argv)
    
    # Set Global Font
    font = QFont("Open Sans")
    font.setPointSize(10) # Set a reasonable default size
    app.setFont(font)
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
