# -*- coding: utf-8 -*-
"""
core.py
-------
Bu modul GUI (PySide6) ga bog'liq bo'lmagan barcha "biznes-mantiq"ni
o'z ichiga oladi: baza bilan ishlash, GS1 kodlarni parslash, zakaz
yaratish va Telegram botni ishga tushirish.

Nega alohida fayl?
  - `main.py` (desktop dastur / .exe) shu moduldan faqat kerakli
    narsalarni import qiladi va Telegram botni ISHGA TUSHIRMAYDI.
  - `bot_server.py` (monoblokda alohida ishlaydigan skript) ham shu
    moduldan foydalanadi, lekin PySide6 talab qilmaydi - shuning
    uchun monoblokda faqat botni ishga tushirish uchun PySide6
    o'rnatilgan bo'lishi shart emas.

Ya'ni bitta joyda baza/bot logikasi, ikkita alohida "kirish nuqtasi"
(entry point): biri GUI uchun, biri bot uchun.
"""

import os
import re
import shutil
import sqlite3
import sys
import tempfile
import threading
import traceback
import uuid
import zipfile
from datetime import datetime
from dotenv import load_dotenv

try:
    import rarfile

    RAR_AVAILABLE = True
except ImportError:
    RAR_AVAILABLE = False

# ------------------------------------------------------------------
# Aiogram bot uchun importlar (ixtiyoriy - o'rnatilmagan bo'lsa dastur
# baribir ishlayveradi)
# ------------------------------------------------------------------
try:
    import asyncio
    from aiogram import Bot, Dispatcher, types

    BOT_AVAILABLE = True
except ImportError:
    BOT_AVAILABLE = False

TOKEN = os.getenv("BOT_TOKEN")  # O'zingizning bot tokeningizni shu yerga yozing

# ------------------------------------------------------------------
# Bazaning manzili (DB_PATH)
# ------------------------------------------------------------------
# Odatda dastur o'zi turgan papkadagi database.db faylini ishlatadi.
# Lekin bir nechta kompyuter (masalan monoblok + noutbuklar) bitta
# umumiy bazadan foydalanishi kerak bo'lsa, config.txt fayliga
# tarmoqdagi umumiy papka manzilini (masalan
# \\MONOBLOK-PC\Muhandis\database.db) yozib qo'yish kifoya - dastur
# birinchi navbatda o'sha manzilni tekshiradi.
# config.txt fayli har bir kompyuterda alohida bo'lishi mumkin, shuning
# uchun manzilni o'zgartirish uchun kodni tahrirlash shart emas.
#
# MUHIM (.exe uchun): PyInstaller --onefile bilan yig'ilganda __file__
# haqiqiy .exe turgan joyni emas, vaqtinchalik ochilgan papkani
# ko'rsatadi. Shuning uchun "frozen" holatda config.txt/database.db ni
# sys.executable turgan papkadan (ya'ni .exe faylning o'zi turgan
# joydan) qidiramiz.
if getattr(sys, "frozen", False):
    _APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    _APP_DIR = os.path.dirname(os.path.abspath(__file__))

_CONFIG_PATH = os.path.join(_APP_DIR, "config.txt")

# Boshqa modullar (masalan main.py) uchun ochiq nom - bu doim SHU
# kompyuterning o'zidagi (exe/skript turgan) papkani bildiradi, DB_PATH
# tarmoqdagi umumiy joyni ko'rsatsa ham. session.txt kabi "faqat shu
# kompyuterga tegishli" fayllar shu papkada saqlanishi kerak, tarmoq
# papkasida EMAS.
LOCAL_APP_DIR = _APP_DIR


def _load_db_path():
    if os.path.exists(_CONFIG_PATH):
        try:
            with open(_CONFIG_PATH, "r", encoding="utf-8-sig") as f:
                custom_path = f.read().strip().strip('"').strip("'")
            if custom_path:
                print(f"[INFO] config.txt topildi: {_CONFIG_PATH}")
                print(f"[INFO] config.txt ichidagi manzil ishlatilmoqda: {custom_path}")
                return custom_path
            else:
                print(f"[OGOHLANTIRISH] config.txt topildi lekin BO'SH: {_CONFIG_PATH}")
        except Exception:
            traceback.print_exc()
    else:
        print(f"[INFO] config.txt topilmadi ({_CONFIG_PATH}) - lokal baza ishlatiladi.")
    return os.path.join(_APP_DIR, "database.db")


DB_PATH = _load_db_path()

TRANSLATIONS = {
    "uz": {
        "window_title": "Muhandis @ {username}",
        "login_title": "Avtorizatsiya",
        "username": "Foydalanuvchi nomi",
        "password": "Parol",
        "remember": "Meni eslab qolish",
        "login_btn": "Kirish",
        "cancel_btn": "Bekor qilish",
        "logout_btn": "Chiqish",
        "login_error": "Login yoki parol noto'g'ri!",
        "tab_orders": "Yangi zakazlar",
        "tab_completed": "Bajarilgan zakazlar",
        "tab_nomenclature": "Nomenklatura",
        "tab_materials": "Materiallar (Stikelar va Ribbonlar)",
        "tab_users": "Foydalanuvchilar",
        "client": "Mijoz",
        "all_clients": "Barcha mijozlar",
        "gtin": "GTIN",
        "refresh": "Yangilash",
        "delete": "O'chirish",
        "download_selected": "Yuklab olish",
        "select_folder": "Papka tanlash",
        "folder_not_selected": "Iltimos, avval papka tanlang!",
        "success_download": "Zakaz muvaffaqiyatli yuklab olindi!",
        "file_name_col": "Fayl nomi / Mijoz",
        "qty_col": "Miqdor",
        "product_col": "Mahsulot nomi",
        "date_col": "Sana",
        "downloaded_by": "Kim yuklab olgan",
        "period_from": "Davr: c:",
        "period_to": "po:",
        "material": "Material",
        "type": "Tipi",
        "spent": "Sarflangan (Ishlatilgan)",
        "unit": "O'lchov birligi",
        "save": "Saqlash",
        "success_save": "Ma'lumot saqlandi!",
        "nom_error": "GTIN va Tovar nomini kiritish majburiy!",
        "nom_exists": "Bunday GTIN bilan ma'lumot allaqachon mavjud!",
        "add_user": "Yangi foydalanuvchi qo'shish",
        "role_admin": "admin",
        "role_user": "user",
        "login_col": "Login",
        "pass_col": "Parol",
        "role_col": "Rol",
        "lang_label": "Til / Язык:",
    },
    "ru": {
        "window_title": "Muhandis @ {username}",
        "login_title": "Авторизация",
        "username": "Имя пользователя",
        "password": "Пароль",
        "remember": "Запомнить меня",
        "login_btn": "Войти",
        "cancel_btn": "Отмена",
        "logout_btn": "Выйти",
        "login_error": "Неверный логин или пароль!",
        "tab_orders": "Заказы (Новые)",
        "tab_completed": "Завершенные заказы",
        "tab_nomenclature": "Номенклатура",
        "tab_materials": "Материалы (Стикеры и Риббоны)",
        "tab_users": "Пользователи",
        "client": "Клиент",
        "all_clients": "Все клиенты",
        "gtin": "GTIN",
        "refresh": "Обновить",
        "delete": "Удалить",
        "download_selected": "Скачать",
        "select_folder": "Выбрать папку",
        "folder_not_selected": "Сначала выберите папку для сохранения!",
        "success_download": "Заказ успешно скачан!",
        "file_name_col": "Имя файла / Клиент",
        "qty_col": "Количество",
        "product_col": "Название товара",
        "date_col": "Дата скачивания",
        "downloaded_by": "Кто скачал",
        "period_from": "Период: с:",
        "period_to": "по:",
        "material": "Материал",
        "type": "Тип",
        "spent": "Израсходовано",
        "unit": "Единица измерения",
        "save": "Сохранить",
        "success_save": "Данные сохранены!",
        "nom_error": "Заполните GTIN и Название товара!",
        "nom_exists": "Данные с таким GTIN уже существуют!",
        "add_user": "Добавить пользователя",
        "role_admin": "admin",
        "role_user": "user",
        "login_col": "Логин",
        "pass_col": "Пароль",
        "role_col": "Роль",
        "lang_label": "Язык / Til:",
    },
}


def tr(key, lang="ru", **kwargs):
    text = TRANSLATIONS.get(lang, TRANSLATIONS["ru"]).get(key, key)
    return text.format(**kwargs)


def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_name TEXT,
            file_name TEXT,
            gtin TEXT,
            quantity INTEGER,
            product_name TEXT,
            status TEXT,
            completed_at TEXT,
            completed_by TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS nomenclature (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            gtin TEXT UNIQUE,
            product_name TEXT,
            client_name TEXT
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS ribbons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            description TEXT,
            capacity REAL,
            spent REAL,
            m_type TEXT,
            unit TEXT
        )
    """)

    cursor.execute("PRAGMA table_info(ribbons)")
    columns = [info[1] for info in cursor.fetchall()]
    if "balance" in columns and "spent" not in columns:
        cursor.execute("ALTER TABLE ribbons RENAME COLUMN balance TO spent")

    cursor.execute("SELECT COUNT(*) FROM ribbons")
    if cursor.fetchone()[0] == 0:
        initial_materials = [
            ("20 x 20", "", 1.0, 0.0, "Бумага", "шт"),
            ("30x300 S20", "", 13000.0, 0.0, "Риббон", "шт"),
        ]
        cursor.executemany(
            "INSERT INTO ribbons (name, description, capacity, spent, m_type, unit) VALUES (?, ?, ?, ?, ?, ?)",
            initial_materials,
        )

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT,
            role TEXT
        )
    """)
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES ('admin', '12345', 'admin')"
        )

    # ------------------------------------------------------------
    # Migratsiya: orders jadvaliga original_name ustuni (fayl nomi
    # ekranda ko'rinishi uchun, file_name esa haqiqiy diskdagi yo'l
    # bo'lib qoladi)
    # ------------------------------------------------------------
    cursor.execute("PRAGMA table_info(orders)")
    order_columns = [info[1] for info in cursor.fetchall()]
    if "original_name" not in order_columns:
        cursor.execute("ALTER TABLE orders ADD COLUMN original_name TEXT")
        cursor.execute("UPDATE orders SET original_name = file_name WHERE original_name IS NULL")

    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# GS1 kodlarni (Asl belgisi / DataMatrix) parse qilish va zakaz yaratish
# ------------------------------------------------------------------
GS1_CODE_RE = re.compile(r"01(\d{14})21(.+)")

INCOMING_DIR = os.path.join(os.path.dirname(DB_PATH), "incoming_orders")
try:
    os.makedirs(INCOMING_DIR, exist_ok=True)
except Exception:
    # Tarmoq papkasi vaqtincha mavjud bo'lmasa yoki ruxsat yetishmasa ham
    # (masalan Windows hali SMB ulanishini autentifikatsiya qilmagan bo'lsa),
    # dastur (ayniqsa GUI) shu yerda qulab tushmasin - shunchaki ogohlantiramiz.
    # Bot ishlayotgan bo'lsa, fayl kelganda qayta urinib ko'radi.
    print(f"[OGOHLANTIRISH] '{INCOMING_DIR}' papkasini yaratib bo'lmadi (tarmoq/ruxsat muammosi bo'lishi mumkin).")
    traceback.print_exc()


def parse_gs1_line(line: str):
    """
    Bitta qatordagi GS1 kodidan GTIN va seriyani ajratib oladi.
    Masalan: 0104780015532098217?=kLtZ,lsG-n93oC0Z
      -> GTIN:   04780015532098
      -> Seriya: 7?=kLtZ,lsG-n93oC0Z
    """
    line = line.strip().lstrip("\ufeff")
    if not line:
        return None
    m = GS1_CODE_RE.match(line)
    if not m:
        return None
    return m.group(1), m.group(2)


def read_lines_any_encoding(path: str):
    """CSV faylni bir nechta kodировка bilan sinab o'qiydi."""
    for encoding in ("utf-8-sig", "utf-8", "cp1251", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as f:
                return f.readlines()
        except (UnicodeDecodeError, LookupError):
            continue
    return []


def extract_gtin_quantities(csv_path: str):
    """CSV fayldan GTIN bo'yicha nechta kod uchraganini hisoblaydi: {gtin: soni}."""
    counts = {}
    for raw_line in read_lines_any_encoding(csv_path):
        # Qatordagi ichki vergul (seriya kodi tarkibida) CSV ustuni sifatida
        # noto'g'ri bo'linib ketmasligi uchun butun qatorni bitta kod deb olamiz
        parsed = parse_gs1_line(raw_line)
        if parsed:
            gtin, _serial = parsed
            counts[gtin] = counts.get(gtin, 0) + 1
    return counts


def lookup_nomenclature(gtin: str):
    """GTIN bo'yicha mahsulot nomi va mijozni Nomenklaturadan topadi."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT product_name, client_name FROM nomenclature WHERE gtin = ?",
            (gtin,),
        )
        row = cursor.fetchone()
        conn.close()
        if row:
            return (row[0] or "Noma'lum mahsulot"), (row[1] or "Noma'lum mijoz")
    except Exception:
        traceback.print_exc()
    return "Noma'lum mahsulot", "Noma'lum mijoz"


def create_orders_from_csv(csv_path: str, original_display_name: str):
    counts = extract_gtin_quantities(csv_path)
    if not counts:
        return []

    # Fayl nomini xavfsiz holatga keltiramiz, lekin uuid QO'SHMAYMIZ
    safe_name = re.sub(r"[^\w.\-]+", "_", original_display_name)
    stored_path = os.path.join(INCOMING_DIR, safe_name)

    # Agar bir xil nomli fayl oldindan bo'lsa, xatolik chiqmasligi uchun nusxalaymiz
    shutil.copy(csv_path, stored_path)

    results = []
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    for gtin, qty in counts.items():
        product_name, client_name = lookup_nomenclature(gtin)
        is_known = product_name != "Noma'lum mahsulot"

        # Bazaga safe_name (ya'ni o'zingiz qo'ygan asl nom) ni yozamiz
        cursor.execute(
            """INSERT INTO orders (client_name, file_name, original_name, gtin, quantity, product_name, status)
               VALUES (?, ?, ?, ?, ?, ?, 'new')""",
            (client_name, safe_name, original_display_name, gtin, qty, product_name),
        )
        results.append((gtin, product_name, client_name, qty, is_known))
    conn.commit()
    conn.close()
    return results


def process_uploaded_file(local_path: str, original_name: str):
    """
    Telegramdan kelgan faylni (.zip, .rar, .csv) qayta ishlaydi va
    orders jadvaliga yozadi. Qaytaradi: (True, xabar_matni) yoki (False, xato_matni)
    """
    ext = os.path.splitext(original_name)[1].lower()
    all_results = []

    try:
        if ext == ".csv":
            all_results.extend(create_orders_from_csv(local_path, original_name))

        elif ext == ".zip":
            with tempfile.TemporaryDirectory() as tmp_dir:
                with zipfile.ZipFile(local_path) as zf:
                    zf.extractall(tmp_dir)
                for root, _dirs, files in os.walk(tmp_dir):
                    for fname in files:
                        if fname.lower().endswith(".csv"):
                            all_results.extend(
                                create_orders_from_csv(os.path.join(root, fname), fname)
                            )

        elif ext == ".rar":
            if not RAR_AVAILABLE:
                return False, (
                    "RAR fayllarni ochish uchun 'rarfile' kutubxonasi kerak.\n"
                    "O'rnatish: pip install rarfile\n"
                    "Bundan tashqari, kompyuterda WinRAR yoki UnRAR o'rnatilgan bo'lishi shart."
                )
            with tempfile.TemporaryDirectory() as tmp_dir:
                with rarfile.RarFile(local_path) as rf:
                    rf.extractall(tmp_dir)
                for root, _dirs, files in os.walk(tmp_dir):
                    for fname in files:
                        if fname.lower().endswith(".csv"):
                            all_results.extend(
                                create_orders_from_csv(os.path.join(root, fname), fname)
                            )
        else:
            return False, "Iltimos, .zip, .rar yoki .csv formatidagi fayl yuboring."

    except zipfile.BadZipFile:
        return False, "Zip fayl buzilgan yoki noto'g'ri formatda."
    except Exception as e:
        traceback.print_exc()
        return False, f"Faylni qayta ishlashda xatolik: {e}"

    if not all_results:
        return False, (
            "Faylda tanib bo'ladigan GS1 kod topilmadi.\n"
            "Kodlar '01' + 14 xonali GTIN + '21' + seriya bilan boshlanishi kerak."
        )

    lines = ["✅ <b>Zakazlar yaratildi:</b>", ""]
    unknown_gtins = []
    for gtin, product_name, client_name, qty, is_known in all_results:
        lines.append(f"• GTIN <code>{gtin}</code> — {product_name} ({client_name}): <b>{qty} ta</b>")
        if not is_known:
            unknown_gtins.append(gtin)

    if unknown_gtins:
        lines.append("")
        lines.append(
            "⚠️ Quyidagi GTIN'lar Nomenklaturada topilmadi. "
            "Dasturda ularni qo'shishni unutmang:"
        )
        for g in unknown_gtins:
            lines.append(f"— <code>{g}</code>")

    return True, "\n".join(lines)


def run_telegram_bot():
    """Telegram botni alohida oqimda (thread) ishga tushirish (ixtiyoriy)."""
    if not BOT_AVAILABLE:
        return
    try:
        from aiogram import F
        from aiogram.filters import Command

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

        bot = Bot(token=TOKEN)
        dp = Dispatcher()

        @dp.message(Command("start"))
        async def send_welcome(message: types.Message):
            await message.reply(
                "Salom! NZ-MUHANDIS tizimi botiga xush kelibsiz.\n\n"
                "Zakaz yaratish uchun menga .zip, .rar yoki .csv fayl yuboring "
                "(fayl ichida GS1 (Asl belgisi) kodlari bo'lgan CSV bo'lishi kerak)."
            )

        @dp.message(F.document)
        async def handle_document(message: types.Message):
            doc = message.document
            original_name = doc.file_name or "file"
            ext = os.path.splitext(original_name)[1].lower()

            if ext not in (".zip", ".rar", ".csv"):
                await message.reply(
                    "Iltimos, faqat .zip, .rar yoki .csv formatidagi fayl yuboring."
                )
                return

            status_msg = await message.reply("⏳ Fayl qabul qilindi, qayta ishlanmoqda...")

            try:
                with tempfile.TemporaryDirectory() as tmp_dir:
                    local_path = os.path.join(tmp_dir, original_name)
                    tg_file = await bot.get_file(doc.file_id)
                    await bot.download_file(tg_file.file_path, local_path)
                    ok, result_text = process_uploaded_file(local_path, original_name)
            except Exception as e:
                traceback.print_exc()
                ok, result_text = False, f"Kutilmagan xatolik: {e}"

            await status_msg.edit_text(result_text, parse_mode="HTML")

        print("[INFO] Telegram bot ishga tushdi (aiogram v3)...")
        loop.run_until_complete(dp.start_polling(bot))
    except Exception as e:
        # Bot ishlamasa ham desktop dastur ishlashda davom etadi
        print(f"[WARNING] Telegram botni ishga tushirishda xatolik: {e}")
        print(
            "[MASLAHAT] Agar xato 'aiogram' versiyasi bilan bog'liq bo'lsa: "
            "pip install -U aiogram"
        )
