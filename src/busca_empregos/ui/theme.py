"""Tema visual moderno (Dark Slate & Indigo) para a interface PySide6."""

APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f172a;
    color: #e2e8f0;
    font-family: "Inter", "Segoe UI", "Ubuntu", sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #111827;
    border-right: 1px solid #1e293b;
}

QLabel#AppBrand {
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
    padding: 8px 4px;
}

QLabel#AppSubtitle {
    font-size: 11px;
    color: #94a3b8;
    padding-bottom: 12px;
}

QPushButton#NavButton {
    text-align: left;
    padding: 10px 14px;
    border-radius: 8px;
    border: none;
    background-color: transparent;
    color: #cbd5e1;
    font-weight: 500;
}

QPushButton#NavButton:hover {
    background-color: #1e293b;
    color: #f8fafc;
}

QPushButton#NavButton[active="true"] {
    background-color: #4f46e5;
    color: #ffffff;
    font-weight: 600;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    color: #f8fafc;
    selection-background-color: #4f46e5;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #6366f1;
}

QPushButton {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    color: #f1f5f9;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #334155;
}

QPushButton:disabled {
    background-color: #1e293b;
    color: #64748b;
    border-color: #1e293b;
}

QPushButton#PrimaryButton {
    background-color: #4f46e5;
    border: 1px solid #6366f1;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #4338ca;
}

QPushButton#SuccessButton {
    background-color: #059669;
    border: 1px solid #10b981;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#SuccessButton:hover {
    background-color: #047857;
}

QPushButton#WarningButton {
    background-color: #d97706;
    border: 1px solid #f59e0b;
    color: #ffffff;
    font-weight: 600;
}

QPushButton#WarningButton:hover {
    background-color: #b45309;
}

QTableWidget {
    background-color: #111827;
    alternate-background-color: #172033;
    gridline-color: #1e293b;
    border: 1px solid #1e293b;
    border-radius: 8px;
    selection-background-color: #312e81;
    selection-color: #ffffff;
}

QHeaderView::section {
    background-color: #1e293b;
    color: #cbd5e1;
    padding: 7px 8px;
    border: none;
    border-right: 1px solid #334155;
    font-weight: 600;
}

QGroupBox, QFrame#Card {
    background-color: #111827;
    border: 1px solid #1e293b;
    border-radius: 10px;
    margin-top: 8px;
    padding: 10px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 6px;
    color: #93c5fd;
    font-weight: 600;
}

QFrame#BannerWarning {
    background-color: #422006;
    border: 1px solid #d97706;
    border-radius: 8px;
    padding: 8px;
}

QTabWidget::pane {
    border: 1px solid #1e293b;
    border-radius: 6px;
    background-color: #111827;
}

QTabBar::tab {
    background-color: #1e293b;
    color: #94a3b8;
    padding: 7px 14px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    margin-right: 4px;
}

QTabBar::tab:selected {
    background-color: #4f46e5;
    color: #ffffff;
    font-weight: 600;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QStatusBar {
    background-color: #111827;
    border-top: 1px solid #1e293b;
    color: #94a3b8;
}
"""
