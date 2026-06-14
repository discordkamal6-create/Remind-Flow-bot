"""
Remind Flow v25.0 — Keyboard Utilities
Barcha klaviaturalar bir joyda.
"""
from telegram import (
    InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)

from src.config import (
    SUPER_ADMIN_ID, ALL_PERMISSIONS, PERMISSION_LABELS, WEEKDAYS
)
from src.database import GLOBAL_DATA


def is_super_admin(user_id: int) -> bool:
    return user_id == SUPER_ADMIN_ID


def is_sub_admin(user_id: int) -> bool:
    return str(user_id) in GLOBAL_DATA.get("admins", {})


def is_premium(user_id: int) -> bool:
    uid = str(user_id)
    return GLOBAL_DATA.get("users", {}).get(uid, {}).get("is_premium", False)


def has_permission(user_id: int, perm: str) -> bool:
    if is_super_admin(user_id):
        return True
    uid = str(user_id)
    admin_data = GLOBAL_DATA.get("admins", {}).get(uid)
    if not admin_data:
        return False
    return perm in admin_data.get("permissions", [])


# ==========================================
# 🎨 ASOSIY MENYU
# ==========================================
def get_main_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    """Foydalanuvchi turiga qarab dinamik menyu"""
    base_row = [KeyboardButton("📝 Yangi Post"), KeyboardButton("🤖 Status")]
    tools_row = [KeyboardButton("📋 Shablonlar"), KeyboardButton("📊 Statistika")]
    manage_row = [KeyboardButton("🗂 Vazifalarim"), KeyboardButton("🔗 Zanjir Post")]
    premium_row = [KeyboardButton("💎 Tariflar"), KeyboardButton("👤 Profil")]

    if is_super_admin(user_id):
        keyboard = [
            base_row,
            tools_row,
            manage_row,
            [KeyboardButton("👑 Admin Panel"), KeyboardButton("📢 Reklama")],
            [KeyboardButton("💾 Backup"), KeyboardButton("📋 Audit Log")],
            premium_row,
            [KeyboardButton("❌ Bekor qilish")],
        ]
    elif is_sub_admin(user_id):
        keyboard = [
            base_row,
            tools_row,
            manage_row,
            [KeyboardButton("👑 Admin Panel"), KeyboardButton("📢 Reklama")],
            premium_row,
            [KeyboardButton("❌ Bekor qilish")],
        ]
    elif is_premium(user_id):
        keyboard = [
            base_row,
            tools_row,
            manage_row,
            premium_row,
            [KeyboardButton("❌ Bekor qilish")],
        ]
    else:
        keyboard = [
            base_row,
            [KeyboardButton("💎 Tariflar"), KeyboardButton("👤 Profil")],
            [KeyboardButton("🗂 Vazifalarim"), KeyboardButton("❌ Bekor qilish")],
        ]

    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


# ==========================================
# 📅 HAFTA KUNLARI KLAVIATURASI
# ==========================================
def build_days_keyboard(selected_days: list) -> InlineKeyboardMarkup:
    keyboard = []
    row = []
    for num, name in WEEKDAYS.items():
        status = "🟢" if num in selected_days else "⚪"
        row.append(InlineKeyboardButton(f"{status} {name}", callback_data=f"day_{num}"))
        if len(row) == 3:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("✨ Tasdiqlash", callback_data="days_done")])
    return InlineKeyboardMarkup(keyboard)


# ==========================================
# 🔑 RUXSATLAR KLAVIATURASI
# ==========================================
def build_permissions_keyboard(selected_perms: list, target_uid: str) -> InlineKeyboardMarkup:
    keyboard = []
    for perm in ALL_PERMISSIONS:
        status = "🟢" if perm in selected_perms else "⚪"
        label = PERMISSION_LABELS.get(perm, perm)
        keyboard.append([InlineKeyboardButton(f"{status} {label}", callback_data=f"perm_{perm}")])
    keyboard.append([
        InlineKeyboardButton("✅ Saqlash", callback_data=f"perms_done_{target_uid}"),
        InlineKeyboardButton("❌ Bekor", callback_data="perms_cancel")
    ])
    return InlineKeyboardMarkup(keyboard)


# ==========================================
# 💳 TO'LOV USULLARI
# ==========================================
def build_payment_keyboard(tariff: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💳 Payme", callback_data=f"pay_payme_{tariff}")],
        [InlineKeyboardButton("💳 Click", callback_data=f"pay_click_{tariff}")],
        [InlineKeyboardButton("💳 Stripe (Xalqaro)", callback_data=f"pay_stripe_{tariff}")],
        [InlineKeyboardButton("🔙 Orqaga", callback_data="pay_back")],
    ])


def build_tariff_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🥈 Silver — 29,000 so'm/oy", callback_data="tariff_silver")],
        [InlineKeyboardButton("🥇 Gold — 59,000 so'm/oy", callback_data="tariff_gold")],
        [InlineKeyboardButton("💎 Platinum — 99,000 so'm/oy", callback_data="tariff_platinum")],
        [InlineKeyboardButton("📅 Yillik rejalar (Chegirma!)", callback_data="tariff_yearly")],
    ])


def build_period_keyboard(tariff: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📅 Oylik", callback_data=f"period_monthly_{tariff}")],
        [InlineKeyboardButton("📅 Yillik (2 oy bepul!)", callback_data=f"period_yearly_{tariff}")],
        [InlineKeyboardButton("🔙 Orqaga", callback_data="pay_back")],
    ])


# ==========================================
# 💾 BACKUP USULLARI
# ==========================================
def build_backup_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("💬 Telegram ga saqlash", callback_data="backup_telegram")],
        [InlineKeyboardButton("📁 Google Drive ga saqlash", callback_data="backup_gdrive")],
        [InlineKeyboardButton("💻 Mahalliy saqlash", callback_data="backup_local")],
        [InlineKeyboardButton("⏰ Avto-backup sozlash", callback_data="backup_auto")],
    ])


# ==========================================
# 📋 SHABLONLAR
# ==========================================
def build_templates_keyboard(user_id: int) -> InlineKeyboardMarkup:
    uid = str(user_id)
    templates = GLOBAL_DATA.get("templates", {}).get(uid, [])
    keyboard = []

    for t in templates[:10]:
        keyboard.append([InlineKeyboardButton(
            f"📋 {t['name']}", callback_data=f"use_tpl_{t['id']}"
        )])

    keyboard.append([InlineKeyboardButton("➕ Yangi shablon", callback_data="new_template")])
    return InlineKeyboardMarkup(keyboard)


# ==========================================
# 🔬 A/B TEST
# ==========================================
def build_ab_test_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🆕 Yangi A/B test", callback_data="ab_new")],
        [InlineKeyboardButton("📊 Natijalar", callback_data="ab_results")],
        [InlineKeyboardButton("⏹ Testni yakunlash", callback_data="ab_finish")],
    ])
