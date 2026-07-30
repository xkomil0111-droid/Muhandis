# -*- coding: utf-8 -*-
"""
main.py
-------
Bu FAQAT desktop (PySide6) dasturi - login oynasi va asosiy oyna.
Telegram bot bu yerda ISHGA TUSHMAYDI (uni alohida `bot_server.py`
monoblokda doimiy ishlatib turadi).

Shunday qilib:
  - Monoblok:    `python bot_server.py`   -> faqat Telegram botni ishlatadi
  - Har bir kompyuter / .exe: `python main.py` (yoki tayyor .exe) ->
    faqat desktop interfeysni ochadi va (config.txt orqali) monoblokdagi
    umumiy bazaga ulanadi.
"""

import os
import re
import shutil
import sqlite3
import sys
import traceback
from datetime import datetime

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import DB_PATH, LOCAL_APP_DIR, tr, init_db
INCOMING_DIR = os.path.join(os.path.dirname(DB_PATH), "incoming_orders")


def log_error(context: str, exc: Exception):
    """Xatolikni konsolga (agar bo'lsa) HAM, doim esa mahalliy error.log
    fayliga yozadi. --windowed rejimda yig'ilgan .exe'da konsol ko'rinmasligi
    sababli, xatolik "hech narsa bo'lmagandek" yo'qolib ketmasligi uchun
    kerak - shu faylni ochib, aniq nima bo'lganini ko'rish mumkin."""
    traceback.print_exc()
    try:
        log_path = os.path.join(LOCAL_APP_DIR, "error.log")
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {context}\n")
            f.write(traceback.format_exc())
            f.write("\n")
    except Exception:
        pass


def resolve_incoming_path(stored_value):
    """Bazada saqlangan fayl yo'li boshqa operatsion tizimda (masalan
    serverda Linux, mijozda Windows) yaratilgan bo'lishi mumkin - shuning
    uchun yo'l ko'rinishidan qat'iy nazar faqat FAYL NOMINI ajratib olib,
    joriy kompyuterning o'z INCOMING_DIR papkasi bilan qo'shamiz. Bu orqali
    "/" yoki "\\" bilan yozilgan yo'llar farqi muammo tug'dirmaydi."""
    if not stored_value:
        return None
    basename = stored_value.replace("\\", "/").rsplit("/", 1)[-1]
    return os.path.join(INCOMING_DIR, basename)

class LoginDialog(QDialog):
    def __init__(self):
        super().__init__()
        self.current_lang = "ru"
        self.user_data = None
        self.init_ui()
        self.load_saved_user()

    def init_ui(self):
        self.setWindowTitle(tr("login_title", self.current_lang))
        self.setFixedSize(420, 330)
        self.setStyleSheet("""
            QDialog { background-color: #f4f6f9; }
            QLabel { font-size: 14px; color: #2f3640; font-weight: bold; }
            QLineEdit, QComboBox { font-size: 14px; color: #2f3640; padding: 8px 12px; min-height: 25px; border: 1px solid #ced4da; border-radius: 6px; background: white; }
            QPushButton { font-size: 14px; background-color: #1e3799; color: white; border: none; padding: 10px 20px; border-radius: 6px; font-weight: bold; }
            QPushButton:hover { background-color: #0984e3; }
        """)

        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        layout.setContentsMargins(25, 25, 25, 25)

        lang_layout = QHBoxLayout()
        lang_layout.addStretch()
        lang_layout.addWidget(QLabel(tr("lang_label", self.current_lang)))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("O'zbekcha", "uz")
        self.lang_combo.setCurrentIndex(0 if self.current_lang == "ru" else 1)
        self.lang_combo.currentIndexChanged.connect(self.change_language)
        lang_layout.addWidget(self.lang_combo)
        layout.addLayout(lang_layout)

        title_label = QLabel("Muhandis")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("font-size: 30px; font-weight: bold; color: #1e3799;")
        layout.addWidget(title_label)

        form_layout = QFormLayout()
        self.user_input = QLineEdit()
        self.pass_input = QLineEdit()
        self.pass_input.setEchoMode(QLineEdit.Password)
        form_layout.addRow(tr("username", self.current_lang), self.user_input)
        form_layout.addRow(tr("password", self.current_lang), self.pass_input)
        layout.addLayout(form_layout)

        self.remember_chk = QCheckBox(tr("remember", self.current_lang))
        layout.addWidget(self.remember_chk)

        btn_layout = QHBoxLayout()
        cancel_btn = QPushButton(tr("cancel_btn", self.current_lang))
        cancel_btn.setStyleSheet("font-size: 14px; background-color: #e1e2e6; color: #2f3640;")
        cancel_btn.clicked.connect(self.reject)
        self.login_btn = QPushButton(tr("login_btn", self.current_lang))
        self.login_btn.clicked.connect(self.check_login)
        btn_layout.addWidget(cancel_btn)
        btn_layout.addWidget(self.login_btn)
        layout.addLayout(btn_layout)

        # Enter tugmasi bilan ham kirish mumkin bo'lsin
        self.pass_input.returnPressed.connect(self.check_login)

    def change_language(self):
        self.current_lang = self.lang_combo.currentData()
        u, p, r = (
            self.user_input.text(),
            self.pass_input.text(),
            self.remember_chk.isChecked(),
        )
        # eski layoutni tozalab qayta chizamiz
        old_layout = self.layout()
        if old_layout is not None:
            QWidget().setLayout(old_layout)
        self.init_ui()
        self.user_input.setText(u)
        self.pass_input.setText(p)
        self.remember_chk.setChecked(r)

    def load_saved_user(self):
        session_path = os.path.join(LOCAL_APP_DIR, "session.txt")
        if os.path.exists(session_path):
            with open(session_path, "r", encoding="utf-8") as f:
                su = f.read().strip()
                if su:
                    self.user_input.setText(su)
                    self.remember_chk.setChecked(True)

    def check_login(self):
        username = self.user_input.text().strip()
        password = self.pass_input.text().strip()

        if not username or not password:
            QMessageBox.warning(self, "Error", tr("login_error", self.current_lang))
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute(
                "SELECT id, username, role FROM users WHERE username = ? AND password = ?",
                (username, password),
            )
            user = cursor.fetchone()
            conn.close()
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "DB Error", f"Bazaga ulanishda xatolik:\n{e}")
            return

        if user:
            session_path = os.path.join(LOCAL_APP_DIR, "session.txt")
            if self.remember_chk.isChecked():
                with open(session_path, "w", encoding="utf-8") as f:
                    f.write(username)
            else:
                if os.path.exists(session_path):
                    os.remove(session_path)

            self.user_data = {"id": user[0], "username": user[1], "role": user[2]}
            self.accept()
        else:
            QMessageBox.warning(self, "Error", tr("login_error", self.current_lang))
            self.pass_input.clear()


class MainWindow(QMainWindow):
    def __init__(self, current_user, lang="ru"):
        super().__init__()
        self.current_user = current_user
        self.current_lang = lang
        self.selected_output_folder = ""
        self.editing_nom_id = None
        self.editing_user_id = None
        self.wants_logout = False
        self.resize(1300, 750)
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle(
            tr("window_title", self.current_lang, username=self.current_user["username"])
        )
        self.setStyleSheet("""
            QMainWindow { background-color: #eef1f7; }

            /* --- Tablar: pane bilan bitta yaxlit blok bo'lib ko'rinadi --- */
            QTabWidget::pane {
                border: 1px solid #e1e5ee;
                border-radius: 12px;
                background: #ffffff;
                top: -1px;
                padding: 14px;
            }
            QTabWidget::tab-bar { left: 10px; }
            QTabBar::tab {
                background: #e9ecf5;
                color: #6b7280;
                padding: 10px 22px;
                margin-right: 4px;
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                font-weight: 600;
                font-size: 13px;
                min-width: 90px;
            }
            QTabBar::tab:hover:!selected {
                background: #dde2f2;
                color: #3730a3;
            }
            QTabBar::tab:selected {
                background: #ffffff;
                color: #4338ca;
                border: 1px solid #e1e5ee;
                border-bottom: 2px solid #ffffff;
            }

            /* --- Tugmalar --- */
            QPushButton {
                background-color: #4f46e5;
                color: white;
                border: none;
                padding: 9px 18px;
                border-radius: 8px;
                font-weight: 600;
                font-size: 13px;
            }
            QPushButton:hover { background-color: #4338ca; }
            QPushButton:pressed { background-color: #3730a3; }

            /* --- Kirish maydonlari --- */
            QLineEdit, QComboBox, QDateEdit {
                padding: 7px 10px;
                border: 1px solid #d7dbe6;
                border-radius: 8px;
                background: white;
                font-size: 13px;
                color: #1f2937;
            }
            QLineEdit:focus, QComboBox:focus, QDateEdit:focus {
                border: 1px solid #6366f1;
            }

            /* --- Jadvallar --- */
            QTableWidget {
                gridline-color: #eef0f5;
                background-color: #ffffff;
                alternate-background-color: #f7f8fc;
                border: 1px solid #e1e5ee;
                border-radius: 10px;
                font-size: 13px;
            }
            QTableWidget::item { padding: 6px 4px; }
            /* Sichqoncha ustidan o'tganda - och ko'k; bosilgan (tanlangan) qator esa
               doim yashil bo'lib qoladi, boshqa qator bosilmaguncha */
            QTableWidget::item:hover { background-color: #dbe4fd; }
            QTableWidget::item:selected { background-color: #90ee90; color: #1f2937; }
            QTableWidget::item:selected:hover { background-color: #90ee90; color: #1f2937; }
            QHeaderView::section {
                background-color: #f3f4fb;
                color: #4b5563;
                padding: 9px;
                border: none;
                border-bottom: 1px solid #e1e5ee;
                font-weight: 600;
                font-size: 12px;
            }

            /* --- Klient bo'yicha guruhlangan buyurtmalar daraxti --- */
            QTreeWidget {
                gridline-color: #eef0f5;
                background-color: #ffffff;
                alternate-background-color: #f7f8fc;
                border: 1px solid #e1e5ee;
                border-radius: 10px;
                font-size: 13px;
                outline: 0;
            }
            QTreeWidget::item {
                padding: 8px 6px;
                border-bottom: 1px solid #eef0f5;
            }
            /* Sichqoncha ustidan o'tganda - och ko'k; bosilgan (tanlangan) qator esa
               doim yashil bo'lib qoladi, boshqa qator bosilmaguncha */
            QTreeWidget::item:hover { background-color: #dbe4fd; }
            QTreeWidget::item:selected { background-color: #90ee90; color: #1f2937; }
            QTreeWidget::item:selected:hover { background-color: #90ee90; color: #1f2937; }
            QTreeWidget::branch { background: transparent; border: none; image: none; }

            /* --- Label / Checkbox --- */
            QLabel { color: #374151; font-size: 13px; }
            QCheckBox { spacing: 6px; }
        """)

        if self.centralWidget():
            self.centralWidget().deleteLater()
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)

        top_bar = QHBoxLayout()
        logout_btn = QPushButton(tr("logout_btn", self.current_lang))
        logout_btn.setStyleSheet("background-color: #d63031;")
        logout_btn.clicked.connect(self.logout)
        top_bar.addWidget(logout_btn)
        top_bar.addStretch()

        top_bar.addWidget(QLabel(tr("lang_label", self.current_lang)))
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("O'zbekcha", "uz")
        self.lang_combo.setCurrentIndex(0 if self.current_lang == "ru" else 1)
        self.lang_combo.currentIndexChanged.connect(self.change_main_language)
        top_bar.addWidget(self.lang_combo)
        self.main_layout.addLayout(top_bar)

        self.tabs = QTabWidget()
        self.main_layout.addWidget(self.tabs)

        self.tab_orders = QWidget()
        self.tab_completed = QWidget()
        self.tab_nomenclature = QWidget()
        self.tab_materials = QWidget()

        self.tabs.addTab(self.tab_orders, tr("tab_orders", self.current_lang))
        self.tabs.addTab(self.tab_completed, tr("tab_completed", self.current_lang))
        self.tabs.addTab(self.tab_nomenclature, tr("tab_nomenclature", self.current_lang))
        self.tabs.addTab(self.tab_materials, tr("tab_materials", self.current_lang))

        if self.current_user["role"] == "admin":
            self.tab_users = QWidget()
            self.tabs.addTab(self.tab_users, tr("tab_users", self.current_lang))
            self.init_users_tab()

        self.init_orders_tab()
        self.init_completed_tab()
        self.init_nomenclature_tab()
        self.init_materials_tab()

        # Barcha bo'limlarni har 3 soniyada avtomatik yangilab turadigan
        # timer. init_ui() til almashtirilganda qayta chaqirilishi mumkin,
        # shuning uchun timer faqat BIR MARTA yaratiladi (hasattr tekshiruvi
        # orqali), aks holda bir nechta timer bir vaqtda ishlab qolardi.
        if not hasattr(self, "_auto_refresh_timer"):
            self._auto_refresh_timer = QTimer(self)
            self._auto_refresh_timer.timeout.connect(self.auto_refresh_all)
            self._auto_refresh_timer.start(3000)

    def _any_order_checked(self):
        """Zakazlar daraxtida hech bo'lmasa bitta chekbox belgilanganmi -
        agar ha bo'lsa, avtomatik yangilash shu safar zakazlar daraxtini
        qayta qurmaydi, aks holda foydalanuvchi belgilagan chekboxlar
        yo'qolib qolardi."""
        if not hasattr(self, "orders_table"):
            return False
        for g_idx in range(self.orders_table.topLevelItemCount()):
            group_item = self.orders_table.topLevelItem(g_idx)
            for c_idx in range(group_item.childCount()):
                child = group_item.child(c_idx)
                cell_widget = self.orders_table.itemWidget(child, 0)
                if cell_widget:
                    chk = cell_widget.findChild(QCheckBox)
                    if chk and chk.isChecked():
                        return True
        return False

    def auto_refresh_all(self):
        """Har 3 soniyada barcha bo'limlarni bazadan qayta yuklaydi, shunda
        boshqa kompyuterda qilingan o'zgarishlar (yangi zakaz, yuklab
        olingan zakaz va h.k.) darhol ko'rinadi."""
        if hasattr(self, "orders_table") and not self._any_order_checked():
            self.load_orders()
        if hasattr(self, "completed_table"):
            self.load_completed_orders()
        if hasattr(self, "materials_table"):
            self.load_materials()
        if hasattr(self, "nom_table"):
            self.load_nomenclature()
        if self.current_user["role"] == "admin" and hasattr(self, "users_table"):
            self.load_users()

    def logout(self):
        self.wants_logout = True
        self.close()

    def change_main_language(self):
        sz = self.size()
        self.current_lang = self.lang_combo.currentData()
        self.init_ui()
        self.resize(sz)

    # ---------------------- ORDERS TAB ----------------------
    def init_orders_tab(self):
        layout = QVBoxLayout(self.tab_orders)
        filter_layout = QHBoxLayout()

        self.client_combo = QComboBox()
        self.client_combo.addItem(tr("all_clients", self.current_lang))
        self.client_combo.currentIndexChanged.connect(self.load_orders)
        filter_layout.addWidget(QLabel(tr("client", self.current_lang)))
        filter_layout.addWidget(self.client_combo)

        self.gtin_input = QLineEdit()
        self.gtin_input.setPlaceholderText("GTIN...")
        self.gtin_input.textChanged.connect(self.load_orders)
        filter_layout.addWidget(QLabel(tr("gtin", self.current_lang)))
        filter_layout.addWidget(self.gtin_input)

        select_folder_btn = QPushButton(tr("select_folder", self.current_lang))
        select_folder_btn.setStyleSheet("background-color: #00b894;")
        select_folder_btn.clicked.connect(self.select_output_folder)
        filter_layout.addWidget(select_folder_btn)

        download_btn = QPushButton(tr("download_selected", self.current_lang))
        download_btn.setStyleSheet("background-color: #0984e3;")
        download_btn.clicked.connect(self.download_selected_orders)
        filter_layout.addWidget(download_btn)

        refresh_btn = QPushButton(tr("refresh", self.current_lang))
        refresh_btn.clicked.connect(self.load_orders)
        filter_layout.addWidget(refresh_btn)

        if self.current_user["role"] == "admin":
            delete_btn = QPushButton(tr("delete", self.current_lang))
            delete_btn.setStyleSheet("background-color: #d63031;")
            delete_btn.clicked.connect(self.delete_selected_orders)
            filter_layout.addWidget(delete_btn)

        layout.addLayout(filter_layout)

        # Buyurtmalar endi klient bo'yicha guruhlab (papka kabi ochilib-yopilib)
        # ko'rsatiladi, shuning uchun oddiy jadval o'rniga QTreeWidget ishlatamiz.
        self.orders_table = QTreeWidget()
        self.orders_table.setColumnCount(8)
        self.orders_table.setHeaderLabels([
            "Tanlash",
            "ID",
            tr("file_name_col", self.current_lang),
            tr("gtin", self.current_lang),
            tr("qty_col", self.current_lang),
            tr("product_col", self.current_lang),
            tr("client", self.current_lang),
            "Qabul vaqti" if self.current_lang == "uz" else "Дата приёма",
        ])
        header = self.orders_table.header()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)

        self.orders_table.setSelectionMode(QTreeWidget.SingleSelection)
        self.orders_table.setSelectionBehavior(QTreeWidget.SelectRows)
        self.orders_table.setAlternatingRowColors(True)
        # Standart strelka o'rniga o'zimizning ▼/▶ belgimizni ishlatamiz
        self.orders_table.setRootIsDecorated(False)
        self.orders_table.setIndentation(18)
        self.orders_table.setUniformRowHeights(True)
        self.orders_table.itemClicked.connect(self.on_order_row_clicked)
        self.orders_table.itemExpanded.connect(self.on_order_group_toggled)
        self.orders_table.itemCollapsed.connect(self.on_order_group_toggled)
        self.orders_table.itemDoubleClicked.connect(self.on_order_double_clicked_download)

        layout.addWidget(self.orders_table)
        self.load_orders()

    def select_output_folder(self):
        dir_path = QFileDialog.getExistingDirectory(self, "Papka tanlash")
        if dir_path:
            self.selected_output_folder = dir_path
            QMessageBox.information(self, "Info", f"Papka tanlandi:\n{dir_path}")

    def ask_sticker_type(self):
        """Foydalanuvchidan qaysi stiker turini tanlashni so'raydi.
        Qaytarish: (sticker_name, ribbon_name, ribbon_per_codes) yoki None (bekor qilinsa)"""
        dialog = QDialog(self)
        dialog.setWindowTitle(
            "Stiker turini tanlang" if self.current_lang == "uz" else "Выберите тип стикера"
        )
        dialog.setFixedSize(400, 200)
        dialog.setStyleSheet("""
            QDialog { background-color: #f4f6f9; }
            QLabel { font-size: 14px; color: #2f3640; font-weight: bold; }
            QPushButton { 
                font-size: 14px; 
                background-color: #4f46e5; 
                color: white; 
                border: none; 
                padding: 12px 24px; 
                border-radius: 8px; 
                font-weight: bold; 
                min-width: 150px;
            }
            QPushButton:hover { background-color: #4338ca; }
        """)
        
        layout = QVBoxLayout(dialog)
        layout.setSpacing(15)
        layout.setContentsMargins(30, 30, 30, 30)
        
        label = QLabel(
            "Qaysi stikerga yuklab olmoqchisiz?" if self.current_lang == "uz" 
            else "На какой стикер хотите скачать?"
        )
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)
        
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(15)
        
        result = {"sticker": None, "ribbon": None, "ratio": None}
        
        btn_20x20 = QPushButton("20 x 20")
        btn_20x20.clicked.connect(lambda: self._on_sticker_selected(dialog, result, "20 x 20", "30x300 S20", 13000))
        btn_layout.addWidget(btn_20x20)
        
        btn_17x17 = QPushButton("17 x 17")
        btn_17x17.setStyleSheet("background-color: #00b894;")
        btn_17x17.clicked.connect(lambda: self._on_sticker_selected(dialog, result, "17 x 17", "30x300 S20", 13000))
        btn_layout.addWidget(btn_17x17)
        
        layout.addLayout(btn_layout)
        
        cancel_btn = QPushButton(
            "Bekor qilish" if self.current_lang == "uz" else "Отмена"
        )
        cancel_btn.setStyleSheet("background-color: #6b7280; min-width: 100px;")
        cancel_btn.clicked.connect(dialog.reject)
        layout.addWidget(cancel_btn, alignment=Qt.AlignCenter)
        
        if dialog.exec() == QDialog.Accepted and result["sticker"]:
            return result["sticker"], result["ribbon"], result["ratio"]
        return None

    def _on_sticker_selected(self, dialog, result, sticker_name, ribbon_name, ratio):
        """Stiker tanlanganda natijani saqlab, dialogni yopadi."""
        result["sticker"] = sticker_name
        result["ribbon"] = ribbon_name
        result["ratio"] = ratio
        dialog.accept()

    def ensure_output_folder(self):
        """Chiqish (yuklab olish) papkasi hali tanlanmagan bo'lsa, papka tanlash
        oynasini avtomatik ochadi. Bir marta tanlangan papka dastur ochiq turgan
        davomida saqlanib qoladi va keyingi yuklab olishlarda qayta so'ralmaydi."""
        if self.selected_output_folder:
            return True
        self.select_output_folder()
        return bool(self.selected_output_folder)

    def load_orders(self):
        # Avtomatik yangilash (har 3 soniyada) foydalanuvchi qo'lda yopib
        # qo'ygan guruhlarni qayta ochib yubormasligi uchun, hozirgi
        # yopiq turgan klient guruhlarini eslab qolamiz.
        collapsed_clients = set()
        for g_idx in range(self.orders_table.topLevelItemCount()):
            group_item = self.orders_table.topLevelItem(g_idx)
            if not group_item.isExpanded():
                data = group_item.data(0, Qt.UserRole)
                if data:
                    collapsed_clients.add(data[0])

        self.orders_table.clear()
        selected_client = self.client_combo.currentText()
        gtin_filter = self.gtin_input.text().strip()

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            query = (
                "SELECT id, file_name, gtin, quantity, product_name, client_name, original_name "
                "FROM orders WHERE status='new'"
            )
            params = []
            if selected_client != tr("all_clients", self.current_lang):
                query += " AND client_name = ?"
                params.append(selected_client)
            if gtin_filter:
                query += " AND gtin LIKE ?"
                params.append(f"%{gtin_filter}%")
            cursor.execute(query, params)
            rows = cursor.fetchall()

            cursor.execute("SELECT DISTINCT client_name FROM orders WHERE status='new'")
            clients = [row[0] for row in cursor.fetchall() if row[0]]

            current_client_text = self.client_combo.currentText()
            self.client_combo.blockSignals(True)
            self.client_combo.clear()
            self.client_combo.addItem(tr("all_clients", self.current_lang))
            for c in clients:
                self.client_combo.addItem(c)
            idx = self.client_combo.findText(current_client_text)
            if idx >= 0:
                self.client_combo.setCurrentIndex(idx)
            self.client_combo.blockSignals(False)
            conn.close()

            # Buyurtmalarni klient nomi bo'yicha guruhlaymiz
            groups = {}
            for row in rows:
                client_name = row[5] or (
                    "Noma'lum klient" if self.current_lang == "uz" else "Неизвестный клиент"
                )
                groups.setdefault(client_name, []).append(row)

            global_idx = 0
            for client_name in sorted(groups.keys(), key=lambda c: c.lower()):
                client_rows = groups[client_name]
                # Har bir guruh ichida fayl nomidagi raqam bo'yicha (o'sish tartibida) saralaymiz
                client_rows.sort(
                    key=lambda row: self.extract_file_number(
                        row[6] or os.path.basename(row[1] or "")
                    )
                )

                count = len(client_rows)
                count_text = (
                    f"{count} ta buyurtma" if self.current_lang == "uz" else f"{count} заказов"
                )
                is_expanded = client_name not in collapsed_clients
                group_item = QTreeWidgetItem(self.orders_table)
                group_item.setText(0, self._group_label(client_name, count_text, expanded=is_expanded))
                # keyinchalik ochilganda/yopilganda matnni yangilash uchun saqlab qo'yamiz
                group_item.setData(0, Qt.UserRole, (client_name, count_text))
                group_item.setFirstColumnSpanned(True)
                group_item.setExpanded(is_expanded)
                # Guruh sarlavhasi tanlanib "yashil" bo'lib qolmasin - faqat ochish/yopish uchun
                group_item.setFlags(group_item.flags() & ~Qt.ItemIsSelectable)
                group_font = group_item.font(0)
                group_font.setBold(True)
                group_font.setPointSize(group_font.pointSize() + 1)
                group_item.setFont(0, group_font)
                group_item.setBackground(0, QColor("#eef1fb"))
                group_item.setForeground(0, QColor("#3730a3"))

                for row in client_rows:
                    o_id, file_name, gtin, qty, prod_name, cl_name, original_name = row
                    display_name = original_name or os.path.basename(file_name or "")
                    global_idx += 1

                    child_item = QTreeWidgetItem(group_item)
                    values = [
                        str(global_idx), display_name, str(gtin), str(qty),
                        str(prod_name), str(cl_name),
                    ]
                    for c_idx, val in enumerate(values):
                        col = c_idx + 1
                        child_item.setText(col, val)
                        child_item.setFlags(child_item.flags() & ~Qt.ItemIsEditable)
                    child_item.setData(1, Qt.UserRole, o_id)
                    # haqiqiy diskdagi yo'lni keyinchalik yuklab olish uchun saqlab qo'yamiz
                    child_item.setData(2, Qt.UserRole, file_name)

                    chk_box = QCheckBox()
                    chk_layout = QHBoxLayout()
                    chk_layout.addWidget(chk_box)
                    chk_layout.setAlignment(Qt.AlignCenter)
                    chk_layout.setContentsMargins(10, 4, 10, 4)
                    chk_widget = QWidget()
                    chk_widget.setLayout(chk_layout)
                    self.orders_table.setItemWidget(child_item, 0, chk_widget)
        except Exception as e:
            log_error("load_orders", e)

    @staticmethod
    def _group_label(client_name, count_text, expanded):
        """Klient guruhi sarlavhasini papka emojisi va ochilish/yopilish
        belgisi (chevron) bilan tayyorlaydi."""
        arrow = "▼" if expanded else "▶"
        return f"{arrow}  📁  {client_name}   ({count_text})"

    def on_order_group_toggled(self, item):
        """Guruh ochilganda/yopilganda chevron belgisini (▼/▶) yangilaydi."""
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        client_name, count_text = data
        item.setText(0, self._group_label(client_name, count_text, item.isExpanded()))

    def on_order_row_clicked(self, item, column):
        # Guruh sarlavhasi (klient nomi) bosilsa - ochamiz/yopamiz.
        # Oddiy zakaz qatori bosilganda esa Qt'ning o'zi (stylesheetdagi
        # QTreeWidget::item:selected qoidasi orqali) uni yashil rangda
        # doimiy belgilab turadi - qo'lda rang bo'yash shart emas.
        if item.parent() is None:
            item.setExpanded(not item.isExpanded())

    def on_order_double_clicked_download(self, item, column):
        # Guruh sarlavhasini ikki marta bosish shunchaki ochish/yopishni ta'minlaydi
        if item.parent() is None:
            return
        if column == 0:
            return
        order_id = item.data(1, Qt.UserRole)
        file_name = item.data(2, Qt.UserRole)
        try:
            qty = int(item.text(4))
        except ValueError:
            qty = 0

        if not self.ensure_output_folder():
            return

        # Stiker turini tanlash
        sticker_choice = self.ask_sticker_type()
        if not sticker_choice:
            return
        
        sticker_name, ribbon_name, ribbon_ratio = sticker_choice
        required_ribbon = round(qty / float(ribbon_ratio), 2)

        msg = (
            f"<b>{'Sarf qilinadigan material:' if self.current_lang == 'uz' else 'Расход материалов для заказа:'}</b><br><br>"
            f"• Stiker (<b>{sticker_name}</b>): <b>{qty:,} ta</b><br>"
            f"• Ribbon (<b>{ribbon_name}</b>): <b>~{required_ribbon} ta</b><br><br>"
            f"{'Ushbu zakazni yuklab olishni tasdiqlaysizmi?' if self.current_lang == 'uz' else 'Подтверждаете скачивание этого заказа?'}"
        )

        reply = QMessageBox.question(
            self, tr("download_selected", self.current_lang), msg,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )

        if reply == QMessageBox.Yes:
            copy_warning = None
            claimed = False
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                username = self.current_user["username"]

                # Faqat hali "yangi" bo'lsa band qilamiz - shu payt ichida
                # boshqa foydalanuvchi ulgurib olgan bo'lsa (rowcount 0),
                # materialni ikki marta hisoblab qo'ymaymiz va faylni
                # qayta ko'chirmaymiz.
                cursor.execute(
                    "UPDATE orders SET status='completed', completed_at=?, completed_by=? "
                    "WHERE id = ? AND status = 'new'",
                    (now_str, username, order_id),
                )
                claimed = cursor.rowcount > 0

                if claimed:
                    if not file_name:
                        copy_warning = (
                            "Ushbu zakaz uchun fayl manzili bazada saqlanmagan."
                            if self.current_lang == "uz"
                            else "Путь к файлу для этого заказа не сохранён в базе."
                        )
                    else:
                        real_file_path = resolve_incoming_path(file_name)
                        if not os.path.exists(real_file_path):
                            copy_warning = (
                                f"Fayl diskda topilmadi:\n{real_file_path}\n\n"
                                "Zakaz \"bajarildi\" deb belgilandi, lekin CSV nusxalanmadi."
                                if self.current_lang == "uz"
                                else f"Файл не найден на диске:\n{real_file_path}\n\n"
                                     "Заказ отмечен как выполненный, но CSV не скопирован."
                            )
                        else:
                            try:
                                shutil.copy(real_file_path, self.selected_output_folder)
                            except Exception as e:
                                copy_warning = (
                                    f"Faylni ko'chirishda xatolik:\n{real_file_path}\n\n{e}"
                                    if self.current_lang == "uz"
                                    else f"Ошибка при копировании файла:\n{real_file_path}\n\n{e}"
                                )

                conn.commit()
                conn.close()
            except Exception as e:
                log_error("on_order_double_clicked_download", e)
                QMessageBox.critical(self, "DB Error", str(e))
                return

            if not claimed:
                QMessageBox.warning(
                    self, "Info",
                    "Bu zakazni allaqachon boshqa foydalanuvchi yuklab olgan!"
                    if self.current_lang == "uz"
                    else "Этот заказ уже был скачан другим пользователем!",
                )
            else:
                self.save_material_usage(sticker_name, qty, ribbon_name, required_ribbon)
                if copy_warning:
                    QMessageBox.warning(self, "Warning", copy_warning)
                else:
                    QMessageBox.information(self, "Success", tr("success_download", self.current_lang))
            self.load_orders()
            self.load_completed_orders()
            self.load_materials()

    def download_selected_orders(self):
        if not self.ensure_output_folder():
            return

        selected_rows = []
        total_stickers = 0

        for g_idx in range(self.orders_table.topLevelItemCount()):
            group_item = self.orders_table.topLevelItem(g_idx)
            for c_idx in range(group_item.childCount()):
                child = group_item.child(c_idx)
                cell_widget = self.orders_table.itemWidget(child, 0)
                if cell_widget:
                    chk = cell_widget.findChild(QCheckBox)
                    if chk and chk.isChecked():
                        order_id = child.data(1, Qt.UserRole)
                        file_name = child.data(2, Qt.UserRole)
                        try:
                            qty = int(child.text(4))
                        except ValueError:
                            qty = 0
                        selected_rows.append((order_id, file_name, qty))
                        total_stickers += qty

        if not selected_rows:
            QMessageBox.warning(
                self, "Warning",
                "Yuklab olish uchun chekbox orqali zakazlarni belgilang!"
                if self.current_lang == "uz" else "Выберите заказы с помощью чекбокса!",
            )
            return

        # Stiker turini tanlash
        sticker_choice = self.ask_sticker_type()
        if not sticker_choice:
            return
        
        sticker_name, ribbon_name, ribbon_ratio = sticker_choice
        required_ribbon = round(total_stickers / float(ribbon_ratio), 2)

        msg = (
            f"<b>{'Sarf qilinadigan jami materiallar:' if self.current_lang == 'uz' else 'Общий расход материалов:'}</b><br><br>"
            f"• Stiker (<b>{sticker_name}</b>): <b>{total_stickers:,} ta</b><br>"
            f"• Ribbon (<b>{ribbon_name}</b>): <b>~{required_ribbon} ta</b><br><br>"
            f"{'Tanlangan zakazlarni yuklab olishni tasdiqlaysizmi?' if self.current_lang == 'uz' else 'Подтверждаете скачивание выбранных заказов?'}"
        )

        reply = QMessageBox.question(
            self, tr("download_selected", self.current_lang), msg,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )

        if reply == QMessageBox.Yes:
            missing_files = []
            copy_errors = []
            claimed_qty_total = 0
            skipped_count = 0
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                username = self.current_user["username"]

                for order_id, file_name, qty in selected_rows:
                    # Faqat hali "yangi" bo'lgan zakazlarni o'zimizga "band"
                    # qilamiz - shu payt ichida boshqa foydalanuvchi
                    # allaqachon yuklab olgan bo'lsa, rowcount 0 bo'ladi va
                    # biz uni o'tkazib yuboramiz.
                    cursor.execute(
                        "UPDATE orders SET status='completed', completed_at=?, completed_by=? "
                        "WHERE id = ? AND status = 'new'",
                        (now_str, username, order_id),
                    )
                    if cursor.rowcount == 0:
                        skipped_count += 1
                        continue

                    claimed_qty_total += qty
                    if not file_name:
                        missing_files.append("(bazada fayl manzili yo'q)")
                    else:
                        real_file_path = resolve_incoming_path(file_name)
                        if not os.path.exists(real_file_path):
                            missing_files.append(real_file_path)
                        else:
                            try:
                                shutil.copy(real_file_path, self.selected_output_folder)
                            except Exception as e:
                                copy_errors.append(f"{real_file_path}: {e}")

                conn.commit()
                conn.close()
            except Exception as e:
                log_error("download_selected_orders", e)
                QMessageBox.critical(self, "DB Error", str(e))
                return

            if claimed_qty_total:
                claimed_ribbon = round(claimed_qty_total / float(ribbon_ratio), 2)
                self.save_material_usage(sticker_name, claimed_qty_total, ribbon_name, claimed_ribbon)

            if skipped_count:
                QMessageBox.warning(
                    self, "Info",
                    f"{skipped_count} ta zakaz allaqachon boshqa foydalanuvchi tomonidan yuklab olingan edi, o'tkazib yuborildi."
                    if self.current_lang == "uz"
                    else f"{skipped_count} заказ(ов) уже были скачаны другим пользователем и пропущены.",
                )

            if missing_files or copy_errors:
                lines = []
                if missing_files:
                    lines.append(
                        ("Diskda topilmagan fayllar:" if self.current_lang == "uz" else "Файлы не найдены на диске:")
                        + "\n" + "\n".join(missing_files)
                    )
                if copy_errors:
                    lines.append(
                        ("Nusxalashda xatolik:" if self.current_lang == "uz" else "Ошибка при копировании:")
                        + "\n" + "\n".join(copy_errors)
                    )
                lines.append(
                    "Zakazlar \"bajarildi\" deb belgilandi, lekin ba'zi CSVlar nusxalanmadi."
                    if self.current_lang == "uz"
                    else "Заказы отмечены как выполненные, но некоторые CSV не скопированы."
                )
                QMessageBox.warning(self, "Warning", "\n\n".join(lines))
            elif claimed_qty_total:
                QMessageBox.information(self, "Success", tr("success_download", self.current_lang))
            self.load_orders()
            self.load_completed_orders()
            self.load_materials()

    def save_material_usage(self, sticker_name, sticker_qty, ribbon_name, ribbon_qty):
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            # Stiker nomiga qarab to'g'ri yozuvni yangilaymiz
            cursor.execute(
                "UPDATE ribbons SET spent = spent + ? WHERE name = ?", (sticker_qty, sticker_name)
            )
            cursor.execute(
                "UPDATE ribbons SET spent = spent + ? WHERE name = ?", (ribbon_qty, ribbon_name)
            )
            conn.commit()
            conn.close()
            self.load_materials()
        except Exception as e:
            log_error("save_material_usage", e)

    def subtract_material_usage(self, sticker_name, sticker_qty, ribbon_name, ribbon_qty):
        """Sarflangan (spent) miqdoridan ayiradi - 0 dan pastga tushirmaydi."""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute(
                "UPDATE ribbons SET spent = MAX(0, spent - ?) WHERE name = ?", (sticker_qty, sticker_name)
            )
            cursor.execute(
                "UPDATE ribbons SET spent = MAX(0, spent - ?) WHERE name = ?", (ribbon_qty, ribbon_name)
            )
            conn.commit()
            conn.close()
            self.load_materials()
        except Exception as e:
            log_error("subtract_material_usage", e)

    def delete_selected_orders(self):
        selected_ids = []
        for g_idx in range(self.orders_table.topLevelItemCount()):
            group_item = self.orders_table.topLevelItem(g_idx)
            for c_idx in range(group_item.childCount()):
                child = group_item.child(c_idx)
                cell_widget = self.orders_table.itemWidget(child, 0)
                if cell_widget:
                    chk = cell_widget.findChild(QCheckBox)
                    if chk and chk.isChecked():
                        selected_ids.append(child.data(1, Qt.UserRole))

        if not selected_ids:
            QMessageBox.warning(self, "Warning", "Zakaz belgilanmagan!")
            return

        if (
            QMessageBox.question(
                self, "Delete", "O'chirishni tasdiqlaysizmi?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                for o_id in selected_ids:
                    cursor.execute("DELETE FROM orders WHERE id=?", (o_id,))
                conn.commit()
                conn.close()
                self.load_orders()
            except Exception as e:
                traceback.print_exc()
                QMessageBox.critical(self, "DB Error", str(e))

    # ---------------------- COMPLETED TAB ----------------------
    def init_completed_tab(self):
        layout = QVBoxLayout(self.tab_completed)
        filter_layout = QHBoxLayout()
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDate(QDate.currentDate().addDays(-30))
        self.date_from.dateChanged.connect(self.load_completed_orders)
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDate(QDate.currentDate())
        self.date_to.dateChanged.connect(self.load_completed_orders)

        filter_layout.addWidget(QLabel(tr("period_from", self.current_lang)))
        filter_layout.addWidget(self.date_from)
        filter_layout.addWidget(QLabel(tr("period_to", self.current_lang)))
        filter_layout.addWidget(self.date_to)

        # GTIN qidiruv + Sana + Qidirish tugmasi (user talabi)
        self.completed_gtin_input = QLineEdit()
        self.completed_gtin_input.setPlaceholderText("GTIN...")
        filter_layout.addWidget(QLabel("GTIN:"))
        filter_layout.addWidget(self.completed_gtin_input)

        search_btn = QPushButton("Qidirish" if self.current_lang == "uz" else "Поиск")
        search_btn.clicked.connect(self.load_completed_orders)
        filter_layout.addWidget(search_btn)

        refresh_btn = QPushButton(tr("refresh", self.current_lang))
        refresh_btn.clicked.connect(self.load_completed_orders)
        filter_layout.addWidget(refresh_btn)
        layout.addLayout(filter_layout)

        self.completed_table = QTableWidget(0, 7)
        self.completed_table.setHorizontalHeaderLabels([
            "ID",
            tr("file_name_col", self.current_lang),
            tr("gtin", self.current_lang),
            tr("qty_col", self.current_lang),
            tr("product_col", self.current_lang),
            tr("date_col", self.current_lang),
            tr("downloaded_by", self.current_lang),
        ])
        header = self.completed_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Stretch)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(6, QHeaderView.ResizeToContents)
        self.completed_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.completed_table.setSelectionMode(QTableWidget.SingleSelection)
        self.completed_table.setAlternatingRowColors(True)

        layout.addWidget(self.completed_table)
        self.load_completed_orders()

    def load_completed_orders(self):
        self.completed_table.setRowCount(0)
        d_from = self.date_from.date().toString("yyyy-MM-dd")
        d_to = self.date_to.date().addDays(1).toString("yyyy-MM-dd")
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            query = """
                    SELECT id, original_name, gtin, quantity, product_name, completed_at, completed_by
                    FROM orders
                    WHERE status = 'completed'
                      AND completed_at >= ?
                      AND completed_at < ?
                    """
            params = [d_from, d_to]
            gtin_filter = self.completed_gtin_input.text().strip() if hasattr(self, "completed_gtin_input") else ""
            if gtin_filter:
                query += " AND gtin LIKE ?"
                params.append(f"%{gtin_filter}%")
            query += " ORDER BY completed_at DESC, id DESC"
            cursor.execute(query, params)
            rows = cursor.fetchall()
            conn.close()

            # Yangi bajarilgan zakazlar tepada, eskilari pastda bo'lishi
            # uchun eng oxirgi yuklab olingandan (completed_at) boshlab
            # kamayish tartibida ko'rsatamiz.
            rows = list(rows)

            self.completed_table.setRowCount(len(rows))
            for r_idx, row in enumerate(rows):
                row = list(row)
                row[0] = r_idx + 1  # oddiy tartib raqami, bazadagi xom ID emas
                if not row[1]:
                    row[1] = ""
                for c_idx, val in enumerate(row):
                    item = QTableWidgetItem(str(val))
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    self.completed_table.setItem(r_idx, c_idx, item)
        except Exception as e:
            log_error("load_completed_orders", e)

    # ---------------------- NOMENCLATURE TAB ----------------------
    def init_nomenclature_tab(self):
        layout = QVBoxLayout(self.tab_nomenclature)

        if self.current_user["role"] == "admin":
            form_layout = QHBoxLayout()
            self.nom_gtin = QLineEdit()
            self.nom_gtin.setPlaceholderText("GTIN")
            self.nom_name = QLineEdit()
            self.nom_name.setPlaceholderText("Mahsulot nomi")
            self.nom_client = QComboBox()
            self.nom_client.setEditable(True)
            self.load_clients_into_combo()

            save_btn = QPushButton(tr("save", self.current_lang))
            save_btn.clicked.connect(self.save_nomenclature)
            del_btn = QPushButton(tr("delete", self.current_lang))
            del_btn.setStyleSheet("background-color: #d63031;")
            del_btn.clicked.connect(self.delete_nomenclature)
            nom_refresh_btn = QPushButton(tr("refresh", self.current_lang))
            nom_refresh_btn.clicked.connect(self.load_nomenclature)

            form_layout.addWidget(self.nom_gtin)
            form_layout.addWidget(self.nom_name)
            form_layout.addWidget(self.nom_client)
            form_layout.addWidget(save_btn)
            form_layout.addWidget(del_btn)
            form_layout.addWidget(nom_refresh_btn)
            layout.addLayout(form_layout)
        else:
            top_row = QHBoxLayout()
            top_row.addStretch()
            nom_refresh_btn = QPushButton(tr("refresh", self.current_lang))
            nom_refresh_btn.clicked.connect(self.load_nomenclature)
            top_row.addWidget(nom_refresh_btn)
            layout.addLayout(top_row)

        # GTIN yoki mahsulot nomi bo'yicha qidiruv - admin uchun ham,
        # oddiy foydalanuvchi uchun ham bir xil ishlaydi.
        search_layout = QHBoxLayout()
        search_layout.addWidget(QLabel(
            "Qidirish (GTIN yoki nomi):" if self.current_lang == "uz" else "Поиск (GTIN или название):"
        ))
        self.nom_search_input = QLineEdit()
        self.nom_search_input.setPlaceholderText(
            "GTIN yoki mahsulot nomini yozing..." if self.current_lang == "uz"
            else "Введите GTIN или название товара..."
        )
        self.nom_search_input.textChanged.connect(self.load_nomenclature)
        search_layout.addWidget(self.nom_search_input)
        layout.addLayout(search_layout)

        self.nom_table = QTableWidget(0, 4)
        self.nom_table.setHorizontalHeaderLabels([
            "ID", "GTIN", tr("product_col", self.current_lang), tr("client", self.current_lang),
        ])
        header = self.nom_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        self.nom_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.nom_table.setSelectionMode(QTableWidget.SingleSelection)
        self.nom_table.setAlternatingRowColors(True)

        if self.current_user["role"] == "admin":
            self.nom_table.cellDoubleClicked.connect(self.on_nomenclature_double_clicked)

        layout.addWidget(self.nom_table)
        self.load_nomenclature()

    def load_clients_into_combo(self):
        if self.current_user["role"] != "admin":
            return
        self.nom_client.clear()
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT client_name FROM nomenclature WHERE client_name IS NOT NULL")
            c1 = [r[0] for r in cursor.fetchall()]
            cursor.execute("SELECT DISTINCT client_name FROM orders WHERE client_name IS NOT NULL")
            c2 = [r[0] for r in cursor.fetchall()]
            conn.close()
            for c in sorted(set(c1 + c2)):
                self.nom_client.addItem(c)
        except Exception as e:
            traceback.print_exc()
            print(f"Error: {e}")

    def load_nomenclature(self):
        self.nom_table.setRowCount(0)
        search_text = self.nom_search_input.text().strip() if hasattr(self, "nom_search_input") else ""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            if search_text:
                cursor.execute(
                    "SELECT id, gtin, product_name, client_name FROM nomenclature "
                    "WHERE gtin LIKE ? OR product_name LIKE ? ORDER BY id",
                    (f"%{search_text}%", f"%{search_text}%"),
                )
            else:
                cursor.execute("SELECT id, gtin, product_name, client_name FROM nomenclature ORDER BY id")
            rows = cursor.fetchall()
            conn.close()
            for r_idx, row in enumerate(rows):
                self.nom_table.insertRow(r_idx)
                for c_idx, val in enumerate(row):
                    item = QTableWidgetItem(str(val))
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    self.nom_table.setItem(r_idx, c_idx, item)
        except Exception as e:
            log_error("load_nomenclature", e)

    def on_nomenclature_double_clicked(self, row, column):
        if self.current_user["role"] != "admin":
            return
        self.editing_nom_id = self.nom_table.item(row, 0).text()
        self.nom_gtin.setText(self.nom_table.item(row, 1).text())
        self.nom_name.setText(self.nom_table.item(row, 2).text())
        client = self.nom_table.item(row, 3).text()
        idx = self.nom_client.findText(client)
        if idx >= 0:
            self.nom_client.setCurrentIndex(idx)
        else:
            self.nom_client.setEditText(client)

    def save_nomenclature(self):
        if self.current_user["role"] != "admin":
            return
        gtin = self.nom_gtin.text().strip()
        name = self.nom_name.text().strip()
        client = self.nom_client.currentText().strip()

        if not gtin or not name:
            QMessageBox.warning(self, "Warning", tr("nom_error", self.current_lang))
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            if self.editing_nom_id:
                cursor.execute(
                    "UPDATE nomenclature SET gtin = ?, product_name = ?, client_name = ? WHERE id = ?",
                    (gtin, name, client, self.editing_nom_id),
                )
                self.editing_nom_id = None
            else:
                cursor.execute(
                    "INSERT INTO nomenclature (gtin, product_name, client_name) VALUES (?, ?, ?)",
                    (gtin, name, client),
                )
            # Nomenklatura saqlangach, shu GTIN bilan bazada allaqachon
            # mavjud bo'lgan zakazlarni ham yangi mahsulot/mijoz nomi bilan
            # yangilab qo'yamiz - shunda "Noma'lum mahsulot" bo'lib qolgan
            # eski zakazlar ham avtomatik to'g'irlanadi (qayta yuklab olish
            # shart emas).
            cursor.execute(
                "UPDATE orders SET product_name = ?, client_name = ? WHERE gtin = ?",
                (name, client, gtin),
            )
            updated_orders = cursor.rowcount
            conn.commit()
            conn.close()
            self.nom_gtin.clear()
            self.nom_name.clear()
            self.load_nomenclature()
            self.load_orders()
            self.load_completed_orders()
            if updated_orders:
                extra = (
                    f"\n({updated_orders} ta zakaz avtomatik yangilandi)"
                    if self.current_lang == "uz"
                    else f"\n(автоматически обновлено заказов: {updated_orders})"
                )
            else:
                extra = ""
            QMessageBox.information(self, "Success", tr("success_save", self.current_lang) + extra)
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Warning", tr("nom_exists", self.current_lang))
        except Exception as e:
            traceback.print_exc()
            QMessageBox.warning(self, "Error", f"Xatolik: {e}")

    def delete_nomenclature(self):
        if self.current_user["role"] != "admin":
            return
        if not self.editing_nom_id:
            selected_items = self.nom_table.selectedItems()
            if selected_items:
                row = selected_items[0].row()
                self.editing_nom_id = self.nom_table.item(row, 0).text()

        if not self.editing_nom_id:
            QMessageBox.warning(
                self, "Warning",
                "O'chirish uchun nomenklaturani tanlang!"
                if self.current_lang == "uz" else "Выберите номенклатуру для удаления!",
            )
            return

        if (
            QMessageBox.question(
                self, "Delete",
                "O'chirishni tasdiqlaysizmi?" if self.current_lang == "uz" else "Подтверждаете удаление?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            == QMessageBox.Yes
        ):
            try:
                conn = sqlite3.connect(DB_PATH)
                cursor = conn.cursor()
                cursor.execute("DELETE FROM nomenclature WHERE id = ?", (self.editing_nom_id,))
                conn.commit()
                conn.close()
                self.editing_nom_id = None
                self.nom_gtin.clear()
                self.nom_name.clear()
                self.load_nomenclature()
            except Exception as e:
                traceback.print_exc()
                print(f"Xatolik: {e}")

    # ---------------------- MATERIALS TAB ----------------------
    def init_materials_tab(self):
        layout = QVBoxLayout(self.tab_materials)

        top_row = QHBoxLayout()
        top_row.addStretch()
        materials_refresh_btn = QPushButton(tr("refresh", self.current_lang))
        materials_refresh_btn.clicked.connect(self.load_materials)
        top_row.addWidget(materials_refresh_btn)

        if self.current_user["role"] == "admin":
            reset_materials_btn = QPushButton(
                "Barchasini 0 ga qaytarish" if self.current_lang == "uz" else "Сбросить всё до 0"
            )
            reset_materials_btn.setStyleSheet("background-color: #d63031;")
            reset_materials_btn.clicked.connect(self.reset_materials_usage)
            top_row.addWidget(reset_materials_btn)

        layout.addLayout(top_row)

        if self.current_user["role"] == "admin":
            # Admin test/sinov uchun qo'lda olib tashlangan stiker sonini
            # kiritishi mumkin - mos ribbon miqdori avtomatik hisoblanib,
            # ikkalasi ham "Sarflangan" ustunidan AYIRILADI.
            test_layout = QHBoxLayout()
            test_layout.addWidget(QLabel(
                "Test uchun olib tashlangan stiker (dona):" if self.current_lang == "uz"
                else "Снято стикеров для теста (шт):"
            ))
            self.test_usage_input = QLineEdit()
            self.test_usage_input.setPlaceholderText(
                "Masalan: 500" if self.current_lang == "uz" else "Например: 500"
            )
            test_layout.addWidget(self.test_usage_input)

            add_test_usage_btn = QPushButton(
                "Sarfdan ayirish" if self.current_lang == "uz" else "Вычесть из расхода"
            )
            add_test_usage_btn.setStyleSheet("background-color: #e17055;")
            add_test_usage_btn.clicked.connect(self.add_test_usage)
            test_layout.addWidget(add_test_usage_btn)
            layout.addLayout(test_layout)

        self.materials_table = QTableWidget(0, 6)
        self.materials_table.setHorizontalHeaderLabels([
            "ID",
            tr("material", self.current_lang),
            "Description",
            tr("spent", self.current_lang),
            tr("type", self.current_lang),
            tr("unit", self.current_lang),
        ])
        header = self.materials_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(5, QHeaderView.ResizeToContents)
        self.materials_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.materials_table.setSelectionMode(QTableWidget.SingleSelection)
        self.materials_table.setAlternatingRowColors(True)

        layout.addWidget(self.materials_table)
        self.load_materials()

    def add_test_usage(self):
        """Admin test/sinov uchun qo'lda stiker sonini kiritadi - shu
        miqdor va unga mos ribbon 'Sarflangan' ustunidan AYIRILADI
        (kamaytiriladi), 0 dan pastga tushmaydi."""
        if self.current_user["role"] != "admin":
            return

        text = self.test_usage_input.text().strip()
        try:
            qty = int(text)
        except ValueError:
            qty = 0

        if qty <= 0:
            QMessageBox.warning(
                self, "Warning",
                "Musbat butun son kiriting!" if self.current_lang == "uz" else "Введите положительное целое число!",
            )
            return

        # Stiker turini tanlash
        sticker_choice = self.ask_sticker_type()
        if not sticker_choice:
            return
        
        sticker_name, ribbon_name, ribbon_ratio = sticker_choice
        required_ribbon = round(qty / float(ribbon_ratio), 2)

        msg = (
            f"<b>{'Sarflangandan ayiriladi:' if self.current_lang == 'uz' else 'Будет вычтено из расхода:'}</b><br><br>"
            f"• Stiker (<b>{sticker_name}</b>): <b>{qty:,} ta</b><br>"
            f"• Ribbon (<b>{ribbon_name}</b>): <b>~{required_ribbon} ta</b><br><br>"
            f"{'Tasdiqlaysizmi?' if self.current_lang == 'uz' else 'Подтверждаете?'}"
        )
        reply = QMessageBox.question(
            self, "Test", msg,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return

        self.subtract_material_usage(sticker_name, qty, ribbon_name, required_ribbon)
        self.test_usage_input.clear()
        QMessageBox.information(
            self, "Success",
            f"{qty:,} ta stiker va ~{required_ribbon} ta ribbon sarflangandan ayirildi."
            if self.current_lang == "uz"
            else f"Из расхода вычтено: {qty:,} стикеров и ~{required_ribbon} риббона.",
        )

    @staticmethod
    def extract_file_number(name):
        """Fayl nomining boshidagi raqamni ajratib oladi.
        Masalan: '1) 2302  20000 ta' -> 1
        Agar raqam topilmasa, ro'yxat oxiriga suradi."""
        if not name:
            return float("inf")
        m = re.match(r"^\s*(\d+)", str(name))
        return int(m.group(1)) if m else float("inf")

    @staticmethod
    def format_spent(value):
        """Sonni 2 xonagacha yaxlitlab, keraksiz nollarni olib tashlaydi
        (masalan 29.810000000000002 -> '29.81', 387518.0 -> '387518')."""
        try:
            value = float(value)
        except (TypeError, ValueError):
            return str(value)
        rounded = round(value, 2)
        if rounded == int(rounded):
            return str(int(rounded))
        text = f"{rounded:.2f}".rstrip("0").rstrip(".")
        return text

    def load_materials(self):
        if not hasattr(self, "materials_table"):
            return
        self.materials_table.setRowCount(0)
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT id, name, description, spent, m_type, unit FROM ribbons")
            rows = cursor.fetchall()
            conn.close()
            self.materials_table.setRowCount(len(rows))
            for r_idx, row in enumerate(rows):
                row = list(row)
                row[3] = self.format_spent(row[3])
                for c_idx, val in enumerate(row):
                    item = QTableWidgetItem(str(val))
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    self.materials_table.setItem(r_idx, c_idx, item)
        except Exception as e:
            log_error("load_materials", e)

    def reset_materials_usage(self):
        if self.current_user["role"] != "admin":
            return

        confirm_msg = (
            "Barcha materiallarning sarflangan miqdori 0 ga qaytariladi. "
            "Bu amalni ortga qaytarib bo'lmaydi. Davom etasizmi?"
            if self.current_lang == "uz"
            else "Расход всех материалов будет сброшен до 0. "
                 "Это действие нельзя отменить. Продолжить?"
        )
        reply = QMessageBox.question(
            self, "Reset", confirm_msg,
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE ribbons SET spent = 0")
            conn.commit()
            conn.close()
            self.load_materials()
            QMessageBox.information(
                self, "Success",
                "Barcha materiallar 0 ga qaytarildi." if self.current_lang == "uz"
                else "Все материалы сброшены до 0.",
            )
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(self, "DB Error", str(e))

    # ---------------------- USERS TAB ----------------------
    def init_users_tab(self):
        layout = QVBoxLayout(self.tab_users)
        form_layout = QHBoxLayout()
        self.user_login_input = QLineEdit()
        self.user_login_input.setPlaceholderText(tr("login_col", self.current_lang))
        self.user_pass_input = QLineEdit()
        self.user_pass_input.setPlaceholderText(tr("pass_col", self.current_lang))
        self.user_role_combo = QComboBox()
        self.user_role_combo.addItem(tr("role_user", self.current_lang), "user")
        self.user_role_combo.addItem(tr("role_admin", self.current_lang), "admin")

        self.add_user_btn = QPushButton(tr("add_user", self.current_lang))
        self.add_user_btn.clicked.connect(self.add_or_update_user)

        self.cancel_edit_user_btn = QPushButton(
            "Bekor qilish" if self.current_lang == "uz" else "Отмена"
        )
        self.cancel_edit_user_btn.setStyleSheet("background-color: #6b7280;")
        self.cancel_edit_user_btn.clicked.connect(self.cancel_user_edit)
        self.cancel_edit_user_btn.hide()

        form_layout.addWidget(self.user_login_input)
        form_layout.addWidget(self.user_pass_input)
        form_layout.addWidget(self.user_role_combo)
        form_layout.addWidget(self.add_user_btn)
        form_layout.addWidget(self.cancel_edit_user_btn)
        layout.addLayout(form_layout)

        self.users_table = QTableWidget(0, 5)
        self.users_table.setHorizontalHeaderLabels([
            "ID",
            tr("login_col", self.current_lang),
            tr("pass_col", self.current_lang),
            tr("role_col", self.current_lang),
            "Amallar" if self.current_lang == "uz" else "Действия",
        ])
        header = self.users_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.users_table.verticalHeader().setVisible(False)
        self.users_table.setAlternatingRowColors(True)
        self.users_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.users_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.users_table.setSelectionMode(QTableWidget.SingleSelection)

        layout.addWidget(self.users_table)
        self.load_users()

    def load_users(self):
        self.users_table.setRowCount(0)
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT id, username, password, role FROM users")
            rows = cursor.fetchall()
            conn.close()
            self.users_table.setRowCount(len(rows))
            for r_idx, row in enumerate(rows):
                for c_idx, val in enumerate(row):
                    item = QTableWidgetItem(str(val))
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    self.users_table.setItem(r_idx, c_idx, item)

                actions_widget = QWidget()
                actions_layout = QHBoxLayout(actions_widget)
                actions_layout.setContentsMargins(4, 2, 4, 2)
                actions_layout.setSpacing(6)

                edit_btn = QPushButton("Tahrirlash" if self.current_lang == "uz" else "Изменить")
                edit_btn.setStyleSheet("background-color: #f0ad4e; padding: 5px 12px;")
                edit_btn.clicked.connect(lambda _, r=row: self.start_edit_user(r))
                actions_layout.addWidget(edit_btn)

                del_btn = QPushButton("O'chirish" if self.current_lang == "uz" else "Удалить")
                del_btn.setStyleSheet("background-color: #d63031; padding: 5px 12px;")
                del_btn.clicked.connect(lambda _, uid=row[0]: self.delete_user(uid))
                actions_layout.addWidget(del_btn)

                self.users_table.setCellWidget(r_idx, 4, actions_widget)
        except Exception as e:
            log_error("load_users", e)

    def start_edit_user(self, row):
        user_id, username, password, role = row
        self.editing_user_id = user_id
        self.user_login_input.setText(username)
        self.user_pass_input.setText(password)
        idx = self.user_role_combo.findData(role)
        if idx >= 0:
            self.user_role_combo.setCurrentIndex(idx)
        self.add_user_btn.setText(
            "Saqlash" if self.current_lang == "uz" else "Сохранить"
        )
        self.cancel_edit_user_btn.show()

    def cancel_user_edit(self):
        self.editing_user_id = None
        self.user_login_input.clear()
        self.user_pass_input.clear()
        self.user_role_combo.setCurrentIndex(0)
        self.add_user_btn.setText(tr("add_user", self.current_lang))
        self.cancel_edit_user_btn.hide()

    def add_or_update_user(self):
        login = self.user_login_input.text().strip()
        password = self.user_pass_input.text().strip()
        role = self.user_role_combo.currentData()

        if not login or not password:
            QMessageBox.warning(
                self, "Warning",
                "Login va parolni kiriting!" if self.current_lang == "uz" else "Введите логин и пароль!",
            )
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            if self.editing_user_id:
                cursor.execute(
                    "UPDATE users SET username = ?, password = ?, role = ? WHERE id = ?",
                    (login, password, role, self.editing_user_id),
                )
                success_msg = (
                    "Foydalanuvchi yangilandi!" if self.current_lang == "uz" else "Пользователь обновлён!"
                )
            else:
                cursor.execute(
                    "INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                    (login, password, role),
                )
                success_msg = (
                    "Foydalanuvchi qo'shildi!" if self.current_lang == "uz" else "Пользователь добавлен!"
                )
            conn.commit()
            conn.close()
            self.cancel_user_edit()
            self.load_users()
            QMessageBox.information(self, "Success", success_msg)
        except sqlite3.IntegrityError:
            QMessageBox.warning(
                self, "Warning",
                "Bunday login allaqachon mavjud!" if self.current_lang == "uz" else "Такой логин уже существует!",
            )
        except Exception as e:
            traceback.print_exc()
            print(f"Xato: {e}")

    def delete_user(self, user_id):
        if user_id == self.current_user["id"]:
            QMessageBox.warning(
                self, "Warning",
                "O'zingizni o'chira olmaysiz!" if self.current_lang == "uz" else "Нельзя удалить самого себя!",
            )
            return

        if (
            QMessageBox.question(
                self, "Delete",
                "O'chirishni tasdiqlaysizmi?" if self.current_lang == "uz" else "Подтверждаете удаление?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            != QMessageBox.Yes
        ):
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
            conn.close()
            if self.editing_user_id == user_id:
                self.cancel_user_edit()
            self.load_users()
        except Exception as e:
            traceback.print_exc()
            print(f"Xato: {e}")


if __name__ == "__main__":
    print("=" * 50)
    print("🚀 NZ-MUHANDIS v2.0 Tizimi ishga tushirilmoqda...")
    print(f"[INFO] Baza manzili: {DB_PATH}")
    print("=" * 50)

    try:
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        init_db()
    except Exception as e:
        traceback.print_exc()
        _tmp_app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(
            None,
            "Bazaga ulanish xatosi",
            "Bazaga ulanib bo'lmadi:\n"
            f"{DB_PATH}\n\n"
            f"Xatolik: {e}\n\n"
            "Agar bu tarmoqdagi umumiy papka bo'lsa - monoblok yoqilganligini, "
            "papka ulashilganligini (Share) va config.txt fayldagi manzil "
            "to'g'riligini tekshiring.",
        )
        sys.exit(1)

    # ESLATMA: Telegram bot endi bu yerda ISHGA TUSHIRILMAYDI.
    # Bot alohida - monoblokda `bot_server.py` orqali doimiy ishlab
    # turadi. Bu .exe/dastur faqat desktop interfeysni ko'rsatadi.
    print("[INFO] Desktop interfeys (PySide6) ishga tushirilmoqda...")
    app = QApplication(sys.argv)

    while True:
        login_dlg = LoginDialog()
        if login_dlg.exec() == QDialog.Accepted:
            # LoginDialog o'zi tekshirib topgan user ma'lumotini to'g'ridan-to'g'ri ishlatamiz
            user_dict = login_dlg.user_data
            if not user_dict:
                # ehtiyot chorasi - bo'lmasligi kerak, lekin bo'lib qolsa dastur qulamasin
                print("[XATO] Login user_data bo'sh, dastur davom etolmaydi.")
                continue

            try:
                window = MainWindow(current_user=user_dict, lang=login_dlg.current_lang)
                # Oyna ekrandan tashqarida yoki fon ortida qolib ketmasligi uchun
                # uni majburan ekran markaziga chiqaramiz va oldinga chaqiramiz
                screen = app.primaryScreen()
                if screen is not None:
                    geo = screen.availableGeometry()
                    x = geo.x() + (geo.width() - window.width()) // 2
                    y = geo.y() + (geo.height() - window.height()) // 2
                    window.move(max(x, geo.x()), max(y, geo.y()))
                window.show()
                window.raise_()
                window.activateWindow()
                print(f"[INFO] MainWindow ochildi: {user_dict}")
            except Exception:
                print("[XATO] MainWindow ochilishida istisno yuz berdi:")
                traceback.print_exc()
                QMessageBox.critical(
                    None, "Xatolik",
                    "Asosiy oynani ochishda xatolik yuz berdi. Konsoldagi xabarni tekshiring."
                )
                continue

            app.exec()

            if not window.wants_logout:
                # Oyna "Chiqish" tugmasi orqali emas, X (yopish) orqali
                # yopilgan - login oynasiga qaytmasdan dasturni butunlay
                # yakunlaymiz.
                print("[INFO] Dastur oynasi yopildi, dastur yakunlanmoqda.")
                break
            print("[INFO] Foydalanuvchi tizimdan chiqdi, login oynasi qayta ochilmoqda.")
        else:
            print("[WARNING] Desktop dastur yopildi!")
            break