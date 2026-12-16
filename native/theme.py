from pathlib import Path

STYLE = """
QMainWindow, QWidget { background: #101721; color: #d7e0eb; font-family: '.AppleSystemUIFont'; font-size: 13px; }
QWidget#header { background: #141d29; border-bottom: 1px solid #2a3848; }
QLabel, QCheckBox { background: transparent; }
QLabel#brand { font-size: 21px; font-weight: 650; letter-spacing: 3px; color: #edf2f8; }
QLabel#sub { color: #8192a8; font-size: 11px; letter-spacing: 1.6px; }
QLabel#badge { color: #70d5d5; border: 1px solid #35555e; padding: 5px 10px; background: #182b36; border-radius: 3px; font-size: 11px; }
QFrame#section { border: 1px solid #293747; background: #111a26; }
QLabel#sectionTitle { color: #9fb0c4; font-size: 11px; font-weight: 600; letter-spacing: 1.6px; }
QLabel#muted { color: #9cacc1; font-size: 12px; }
QLabel#mono { font-family: 'Menlo', 'Consolas', monospace; color: #b7c8db; font-size: 12px; }
QLabel#number { font-family: 'Menlo', 'Consolas', monospace; font-size: 26px; font-weight: 500; color: #e0e9f4; }
QLabel#positive { color: #7cd7bc; font-family: 'Menlo', monospace; font-size: 13px; }
QPushButton { background: #1d2b3b; border: 1px solid #3a4b60; border-radius: 4px; padding: 7px 12px; min-height: 17px; color: #d6e1ee; }
QPushButton:hover { background: #2a3d50; border-color: #617992; }
QPushButton:pressed { background: #365366; }
QPushButton:disabled { color: #59697c; border-color: #293747; background: #18212e; }
QPushButton#primary { background: #26636d; border-color: #438d98; color: #e4fafb; font-weight: 600; }
QPushButton#primary:hover { background: #317e88; }
QPushButton#danger { color: #d7b69a; background: transparent; }
QComboBox, QSpinBox { background: #162130; border: 1px solid #35485e; border-radius: 4px; padding: 6px 9px; min-height: 18px; }
QComboBox::drop-down { border: none; width: 23px; }
QComboBox::down-arrow { image: url("ASSETS/caret.svg"); width: 12px; height: 8px; }
QComboBox QAbstractItemView { background: #1e2b3c; selection-background-color: #35556a; padding: 5px; }
QCheckBox { color: #9eafc3; spacing: 6px; }
QCheckBox::indicator { width: 12px; height: 12px; border: 1px solid #4b6078; border-radius: 2px; background: #141f2d; }
QCheckBox::indicator:checked { image: url("ASSETS/check.svg"); background: #57a9b5; border-color: #82ccd5; }
QTabWidget::pane { border: 1px solid #293747; background: #111a26; }
QTabBar::tab { background: #111924; color: #889bb3; padding: 9px 22px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { background: #172433; color: #dce8f6; border-bottom: 2px solid #64bdc8; }
QSplitter::handle { background: #273545; height: 4px; width: 4px; }
QProgressBar { background: #162231; color: #dbe8f5; border: 1px solid #34495c; border-radius: 3px; text-align: center; min-height: 21px; }
QProgressBar::chunk { background: #315d70; }
QStatusBar { background: #121b26; color: #8396ad; border-top: 1px solid #2a3848; font-size: 11px; }
QTableWidget { background: #101923; alternate-background-color: #14202d; border: 0; gridline-color: #263648; font-family: 'Menlo', monospace; font-size: 12px; selection-background-color: #2b495e; }
QHeaderView::section { background: #1c2a3a; color: #93a8c0; padding: 6px; border: 0; border-right: 1px solid #2b3c4f; }
QTextBrowser, QPlainTextEdit { background: #101923; border: none; color: #a0b3c9; padding: 8px; selection-background-color: #30566a; }
QScrollBar:vertical { background: #111a26; width: 9px; }
QScrollBar::handle:vertical { background: #3a4c63; border-radius: 4px; min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QToolTip { background: #243648; color: #e2edf8; border: 1px solid #5b778f; padding: 6px; }
""".replace("ASSETS", Path(__file__).resolve().parent.as_posix())
