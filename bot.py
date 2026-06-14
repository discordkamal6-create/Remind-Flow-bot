import os
import logging
import asyncio
import json
from datetime import datetime, timedelta
import pytz
import aiofiles

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, CallbackQueryHandler, filters, ContextTypes
)
from telegram.error import TelegramError

# ==========================================
# 📊 LOGGING VA SOZLAMALAR
# ==========================================
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN", "8342735054:AAGwRFGP2LhwD5kxOyJKoMzdMouK-Hy5OlY")
DATA_FILE = "data.json"
SUPER_ADMIN_ID = 7849779997  # Faqat siz — bosh admin, o'zgartirib bo'lmaydi

DATA_LOCK = asyncio.Lock()
GLOBAL_DATA = {"users": {}, "tasks": {}, "admins": {}}

# Mavjud ruxsatlar ro'yxati
ALL_PERMISSIONS = [
    "grant_premium",    # Premium berish
    "revoke_premium",   # Premium olish
    "broadcast",        # Reklama yuborish
    "view_users",       # Foydalanuvchilar ro'yxati
    "manage_tasks",     # Vazifalarni boshqarish
]

PERMISSION_LABELS = {
    "grant_premium":  "💎 Premium berish",
    "revoke_premium": "🚫 Premium olish",
    "broadcast":      "📢 Reklama yuborish",
    "view_users":     "👥 Foydalanuvchilar",
    "manage_tasks":   "🗂 Vazifalar boshqaruvi",
}

# State-mashina holatlari
(
    WAITING_MEDIA, WAITING_TEXT, WAITING_BUTTONS, WAITING_TIME,
    WAITING_INTERVAL, WAITING_DAYS, WAITING_AUTODELETE, WAITING_CHANNEL,
    ADMIN_BROADCAST, WAITING_ADMIN_ID, WAITING_PERM_TOGGLE
) = range(11)

WEEKDAYS = {"0": "Dush", "1": "Sesh", "2": "Chor", "3": "Pay", "4": "Jum", "5": "Shan", "6": "Yak"}


# ==========================================
# 💾 DATA STORAGE ENGINE (JSON)
# ==========================================
def init_data_file():
    global GLOBAL_DATA
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                content = f.read().strip()
                if content:
                    GLOBAL_DATA = json.loads(content)
            except Exception as e:
                logger.critical(f"Baza yuklanishida kritik xato: {e}")
    GLOBAL_DATA.setdefault("users", {})
    GLOBAL_DATA.setdefault("tasks", {})
    GLOBAL_DATA.setdefault("admins", {})


async def async_save_data():
    async with DATA_LOCK:
        try:
            async with aiofiles.open(DATA_FILE, "w", encoding="utf-8") as f:
                await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=4))
        except Exception as e:
            logger.error(f"Faylga yozishda xatolik: {e}")


async def register_user(user):
    uid = str(user.id)
    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][uid] = {
                "username": user.username or "User",
                "first_name": user.first_name,
                "is_premium": True if user.id == SUPER_ADMIN_ID else False,
                "premium_until": None,
                "registered_at": datetime.now().strftime("%Y-%m-%d %H:%M")
            }
    await async_save_data()


# ==========================================
# 🔐 RUXSAT TEKSHIRUVCHI YORDAMCHILAR
# ==========================================
def is_super_admin(user_id: int) -> bool:
    return user_id == SUPER_ADMIN_ID


def is_sub_admin(user_id: int) -> bool:
    return str(user_id) in GLOBAL_DATA.get("admins", {})


def has_permission(user_id: int, perm: str) -> bool:
    if is_super_admin(user_id):
        return True
    uid = str(user_id)
    admin_data = GLOBAL_DATA.get("admins", {}).get(uid)
    if not admin_data:
        return False
    return perm in admin_data.get("permissions", [])


def is_premium(user_id: int) -> bool:
    uid = str(user_id)
    return GLOBAL_DATA["users"].get(uid, {}).get("is_premium", False)


# ==========================================
# 🎨 UI/UX KEYBOARDS
# ==========================================
def get_main_keyboard(user_id: int) -> ReplyKeyboardMarkup:
    """Foydalanuvchi turiga qarab menyu ko'rsatish"""
    # Asosiy qator — hamma uchun
    base_row = [KeyboardButton("📝 Yangi Post"), KeyboardButton("🤖 Status")]
    premium_row = [KeyboardButton("🗂 Darhol Ko'rish"), KeyboardButton("❌ Jarayonni Yakunlash")]

    if is_super_admin(user_id):
        # Bosh admin — hamma narsa
        keyboard = [
            base_row,
            [KeyboardButton("⭐ Premium"), KeyboardButton("📢 Reklama")],
            [KeyboardButton("👑 Admin Panel"), KeyboardButton("👥 Adminlar")],
            premium_row,
        ]
    elif is_sub_admin(user_id):
        # Sub-admin — ruxsatlariga qarab
        admin_row = [KeyboardButton("👑 Admin Panel")]
        keyboard = [
            base_row,
            [KeyboardButton("⭐ Premium"), KeyboardButton("📢 Reklama")],
            admin_row,
            premium_row,
        ]
    elif is_premium(user_id):
        # Premium foydalanuvchi
        keyboard = [
            base_row,
            [KeyboardButton("⭐ Premium"), KeyboardButton("📢 Reklama")],
            premium_row,
        ]
    else:
        # Oddiy foydalanuvchi
        keyboard = [
            base_row,
            [KeyboardButton("⭐ Premium olish")],
            [KeyboardButton("🗂 Darhol Ko'rish"), KeyboardButton("❌ Jarayonni Yakunlash")],
        ]

    return ReplyKeyboardMarkup(keyboard, resize_keyboard=True)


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
    keyboard.append([InlineKeyboardButton("✨ Tasdiqlash va Davom Etish", callback_data="days_done")])
    return InlineKeyboardMarkup(keyboard)


def build_permissions_keyboard(selected_perms: list, target_uid: str) -> InlineKeyboardMarkup:
    """Ruxsatlarni toggle qilish klaviaturasi (hafta kunlari uslubida)"""
    keyboard = []
    row = []
    for perm in ALL_PERMISSIONS:
        status = "🟢" if perm in selected_perms else "⚪"
        label = PERMISSION_LABELS[perm]
        row.append(InlineKeyboardButton(f"{status} {label}", callback_data=f"perm_{perm}"))
        if len(row) == 1:  # Har qatorda 1 ta (label uzun)
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([
        InlineKeyboardButton("✅ Tasdiqlash va Saqlash", callback_data=f"perms_done_{target_uid}"),
        InlineKeyboardButton("❌ Bekor qilish", callback_data="perms_cancel")
    ])
    return InlineKeyboardMarkup(keyboard)


# ==========================================
# 🚀 CORE COMMANDS
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return ConversationHandler.END
    user = update.effective_user
    await register_user(user)

    uid = str(user.id)
    info = GLOBAL_DATA["users"].get(uid, {})
    prem_until = info.get("premium_until")

    if is_super_admin(user.id):
        status = "👑 Bosh Admin"
    elif is_sub_admin(user.id):
        perms = GLOBAL_DATA["admins"][uid].get("permissions", [])
        perm_labels = ", ".join([PERMISSION_LABELS.get(p, p) for p in perms]) or "Yo'q"
        status = f"🛡 Sub-Admin\n<b>Ruxsatlar:</b> {perm_labels}"
    elif info.get("is_premium"):
        status = f"💎 Premium (Gacha: {prem_until})"
    else:
        status = "🆓 Bepul Paket"

    welcome_text = (
        f"<b>🤖 Remind Flow Mega Premium v24.0</b>\n\n"
        f"<b>Sizning ID:</b> <code>{user.id}</code>\n"
        f"<b>Ism:</b> {user.first_name}\n"
        f"<b>Status:</b> {status}\n\n"
        f"🚀 Pastki menyudan foydalanib ishingizni davom ettiring."
    )
    await update.message.reply_text(
        text=welcome_text,
        parse_mode="HTML",
        reply_markup=get_main_keyboard(user.id)
    )
    return ConversationHandler.END


async def premium_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    user_id = str(update.effective_user.id)
    info = GLOBAL_DATA["users"].get(user_id, {})

    status_text = ""
    if info.get("is_premium") and info.get("premium_until"):
        status_text = f"💚 <b>Holatingiz:</b> Faol (Muddati: <code>{info['premium_until']}</code> gacha)\n\n"

    text = (
        f"<b>💎 Premium Paket Afzalliklari:</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"{status_text}"
        f"• Cheksiz miqdorda postlarni rejalashtirish (Bepulda: 3 ta)\n"
        f"• Yuqori tezlikdagi server ustuvorligi\n"
        f"• Avto-o'chirish taymeridan cheksiz foydalanish\n"
        f"• Reklamasiz toza tizim\n\n"
        f"💳 <b>Satib olish:</b> Premiumga ulanish uchun Bosh Adminga murojaat qiling va "
        f"<b>ID raqamingizni</b> (<code>{update.effective_user.id}</code>) yuboring."
    )
    await update.message.reply_text(text, parse_mode="HTML")


async def status_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    user_id = str(update.effective_user.id)
    tasks_count = len(GLOBAL_DATA["tasks"].get(user_id, []))
    text = (
        f"<b>🤖 Tizim va Foydalanuvchi Statusingiz:</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 Jami faol rejalaringiz: <b>{tasks_count} ta</b>\n"
        f"⚙️ Tizim yuklamasi: <code>0.01s (Barqaror)</code>\n"
        f"⏰ Server vaqti (Toshkent): <code>{datetime.now(pytz.timezone('Asia/Tashkent')).strftime('%H:%M:%S')}</code>"
    )
    await update.message.reply_text(text, parse_mode="HTML")


# ==========================================
# 👑 ADMIN PANEL
# ==========================================
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return
    user_id = update.effective_user.id

    if not is_super_admin(user_id) and not is_sub_admin(user_id):
        await update.message.reply_text("❌ Bu joy faqat adminlar uchun!")
        return

    # Super admin uchun to'liq panel
    if is_super_admin(user_id):
        text = (
            f"⚙️ <b>Remind Flow — Bosh Admin Paneli</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"👥 Jami foydalanuvchilar: <b>{len(GLOBAL_DATA['users'])} ta</b>\n"
            f"🛡 Jami sub-adminlar: <b>{len(GLOBAL_DATA['admins'])} ta</b>\n"
            f"📅 Jami faol taymerlar: <b>{sum(len(t) for t in GLOBAL_DATA['tasks'].values())} ta</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Premium buyruqlar:</b>\n"
            f"• <code>/grant [user_id] [kun]</code>\n"
            f"• <code>/revoke [user_id]</code>\n"
            f"<b>Admin buyruqlar:</b>\n"
            f"• <code>/addadmin [user_id]</code>\n"
            f"• <code>/removeadmin [user_id]</code>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 Reklama Yuborish", callback_data="admin_broadcast")],
            [InlineKeyboardButton("👥 Foydalanuvchilar ro'yxati", callback_data="admin_view_users")],
        ])
    else:
        # Sub-admin uchun faqat ruxsat berilgan funksiyalar
        uid = str(user_id)
        perms = GLOBAL_DATA["admins"].get(uid, {}).get("permissions", [])
        perm_text = "\n".join([f"• {PERMISSION_LABELS.get(p, p)}" for p in perms]) or "• Hech qanday ruxsat yo'q"
        text = (
            f"⚙️ <b>Admin Paneli</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"<b>Sizning ruxsatlaringiz:</b>\n{perm_text}"
        )
        buttons = []
        if "broadcast" in perms:
            buttons.append([InlineKeyboardButton("📢 Reklama Yuborish", callback_data="admin_broadcast")])
        if "view_users" in perms:
            buttons.append([InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="admin_view_users")])
        if "grant_premium" in perms:
            buttons.append([InlineKeyboardButton("💎 Premium berish: /grant", callback_data="admin_noop")])
        if "revoke_premium" in perms:
            buttons.append([InlineKeyboardButton("🚫 Premium olish: /revoke", callback_data="admin_noop")])
        keyboard = InlineKeyboardMarkup(buttons) if buttons else None

    await update.message.reply_text(text=text, reply_markup=keyboard, parse_mode="HTML")


# ==========================================
# 🛡 SUB-ADMIN BOSHQARUVI
# ==========================================
async def add_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin qo'shish jarayonini boshlash"""
    if not update.effective_user or not update.message:
        return ConversationHandler.END
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Bu buyruq faqat Bosh Admin uchun!")
        return ConversationHandler.END

    await update.message.reply_text(
        "👤 <b>Admin qo'shish</b>\n\nAdmin qilmoqchi bo'lgan foydalanuvchining <b>ID raqamini</b> yuboring:\n"
        "<i>(Foydalanuvchi avval botga /start bosgan bo'lishi kerak)</i>",
        parse_mode="HTML"
    )
    return WAITING_ADMIN_ID


async def add_admin_get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ID ni qabul qilib ruxsatlar ekranini ko'rsatish"""
    if not update.message or context.user_data is None:
        return ConversationHandler.END

    target_uid = update.message.text.strip()

    # ID tekshirish
    if not target_uid.isdigit():
        await update.message.reply_text("❌ ID faqat raqamlardan iborat bo'lishi kerak. Qayta yuboring:")
        return WAITING_ADMIN_ID

    if int(target_uid) == SUPER_ADMIN_ID:
        await update.message.reply_text("❌ Bosh adminni sub-admin qilib bo'lmaydi!")
        return ConversationHandler.END

    if target_uid not in GLOBAL_DATA["users"]:
        await update.message.reply_text(
            f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.\n"
            f"<i>U avval botga /start bosishi kerak.</i>",
            parse_mode="HTML"
        )
        return WAITING_ADMIN_ID

    # Mavjud ruxsatlarni olish (agar allaqachon admin bo'lsa)
    existing_perms = GLOBAL_DATA["admins"].get(target_uid, {}).get("permissions", [])
    context.user_data["target_admin_uid"] = target_uid
    context.user_data["selected_perms"] = existing_perms.copy()

    user_info = GLOBAL_DATA["users"].get(target_uid, {})
    name = user_info.get("first_name", "Noma'lum")
    username = user_info.get("username", "")
    username_text = f"@{username}" if username else ""

    await update.message.reply_text(
        f"👤 <b>Foydalanuvchi:</b> {name} {username_text}\n"
        f"🆔 <b>ID:</b> <code>{target_uid}</code>\n\n"
        f"Quyidagi ruxsatlardan keraklisini <b>yoqing yoki o'chiring</b>:\n"
        f"🟢 — Ruxsat bor | ⚪ — Ruxsat yo'q",
        parse_mode="HTML",
        reply_markup=build_permissions_keyboard(existing_perms, target_uid)
    )
    return WAITING_PERM_TOGGLE


async def handle_perm_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ruxsatlarni toggle qilish"""
    query = update.callback_query
    if not query or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    if query.data == "perms_cancel":
        await query.edit_message_text("❌ Admin qo'shish bekor qilindi.")
        return ConversationHandler.END

    if query.data.startswith("perms_done_"):
        target_uid = query.data.replace("perms_done_", "")
        selected_perms = context.user_data.get("selected_perms", [])

        async with DATA_LOCK:
            if selected_perms:
                GLOBAL_DATA["admins"][target_uid] = {
                    "permissions": selected_perms,
                    "added_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "added_by": str(update.effective_user.id)
                }
            else:
                # Hech qanday ruxsat yo'q bo'lsa — adminlikdan olib tashlash
                GLOBAL_DATA["admins"].pop(target_uid, None)

        await async_save_data()

        if selected_perms:
            perm_text = "\n".join([f"• {PERMISSION_LABELS.get(p, p)}" for p in selected_perms])
            await query.edit_message_text(
                f"✅ <b>Admin muvaffaqiyatli tayinlandi!</b>\n\n"
                f"🆔 ID: <code>{target_uid}</code>\n"
                f"<b>Berilgan ruxsatlar:</b>\n{perm_text}",
                parse_mode="HTML"
            )
            # Adminga xabar yuborish
            try:
                await context.bot.send_message(
                    chat_id=int(target_uid),
                    text=f"🛡 <b>Siz Admin etib tayinlandingiz!</b>\n\n"
                         f"<b>Ruxsatlaringiz:</b>\n{perm_text}\n\n"
                         f"Admin panelini ko'rish uchun: 👑 Admin Panel tugmasini bosing.",
                    parse_mode="HTML"
                )
            except Exception:
                pass
        else:
            await query.edit_message_text(
                f"⚠️ Hech qanday ruxsat tanlanmadi. <code>{target_uid}</code> adminlikdan olib tashlandi.",
                parse_mode="HTML"
            )

        return ConversationHandler.END

    if query.data.startswith("perm_"):
        perm = query.data.replace("perm_", "")
        selected_perms = context.user_data.get("selected_perms", [])
        target_uid = context.user_data.get("target_admin_uid", "")

        if perm in selected_perms:
            selected_perms.remove(perm)
        else:
            selected_perms.append(perm)

        context.user_data["selected_perms"] = selected_perms
        await query.edit_message_reply_markup(
            reply_markup=build_permissions_keyboard(selected_perms, target_uid)
        )
        return WAITING_PERM_TOGGLE

    if query.data == "admin_noop":
        await query.answer("Bu funksiya buyruq orqali ishlatiladi.", show_alert=True)
        return ConversationHandler.END


async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Sub-adminni o'chirish"""
    if not update.effective_user or not update.message:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Bu buyruq faqat Bosh Admin uchun!")
        return

    if not context.args:
        await update.message.reply_text(
            "⚠️ Format: <code>/removeadmin [user_id]</code>",
            parse_mode="HTML"
        )
        return

    target_uid = context.args[0]

    async with DATA_LOCK:
        if target_uid not in GLOBAL_DATA["admins"]:
            await update.message.reply_text(f"❌ <code>{target_uid}</code> admin emas.", parse_mode="HTML")
            return
        GLOBAL_DATA["admins"].pop(target_uid)

    await async_save_data()

    try:
        await context.bot.send_message(
            chat_id=int(target_uid),
            text="⚠️ Sizning admin ruxsatlaringiz Bosh Admin tomonidan bekor qilindi.",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await update.message.reply_text(
        f"✅ <code>{target_uid}</code> adminlikdan muvaffaqiyatli olib tashlandi.",
        parse_mode="HTML"
    )


async def list_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Adminlar ro'yxatini ko'rish"""
    if not update.effective_user or not update.message:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Bu buyruq faqat Bosh Admin uchun!")
        return

    admins = GLOBAL_DATA.get("admins", {})
    if not admins:
        await update.message.reply_text("📭 Hozirda sub-adminlar mavjud emas.")
        return

    text = "🛡 <b>Sub-Adminlar ro'yxati:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"
    for uid, data in admins.items():
        user_info = GLOBAL_DATA["users"].get(uid, {})
        name = user_info.get("first_name", "Noma'lum")
        username = user_info.get("username", "")
        perms = data.get("permissions", [])
        perm_text = ", ".join([PERMISSION_LABELS.get(p, p) for p in perms]) or "Yo'q"
        text += (
            f"\n👤 <b>{name}</b> {'@' + username if username else ''}\n"
            f"🆔 <code>{uid}</code>\n"
            f"🔑 {perm_text}\n"
            f"📅 {data.get('added_at', '')}\n"
        )

    # Har bir admin uchun o'chirish tugmasi
    keyboard = []
    for uid in admins.keys():
        user_info = GLOBAL_DATA["users"].get(uid, {})
        name = user_info.get("first_name", "?")
        keyboard.append([InlineKeyboardButton(f"🗑 {name} ({uid}) ni o'chirish", callback_data=f"rmadmin_{uid}")])

    await update.message.reply_text(
        text,
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None
    )


async def handle_remove_admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Inline tugma orqali adminni o'chirish"""
    query = update.callback_query
    if not query or not update.effective_user:
        return
    await query.answer()

    if not is_super_admin(update.effective_user.id):
        await query.answer("❌ Ruxsat yo'q!", show_alert=True)
        return

    target_uid = query.data.replace("rmadmin_", "")

    async with DATA_LOCK:
        GLOBAL_DATA["admins"].pop(target_uid, None)
    await async_save_data()

    try:
        await context.bot.send_message(
            chat_id=int(target_uid),
            text="⚠️ Sizning admin ruxsatlaringiz bekor qilindi.",
        )
    except Exception:
        pass

    await query.edit_message_text(
        f"✅ <code>{target_uid}</code> adminlikdan olib tashlandi.",
        parse_mode="HTML"
    )


# ==========================================
# ⚙️ PREMIUM BOSHQARUV TIZIMI
# ==========================================
async def grant_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return
    user_id = update.effective_user.id

    if not is_super_admin(user_id) and not has_permission(user_id, "grant_premium"):
        await update.message.reply_text("❌ Bu buyruq uchun ruxsatingiz yo'q!")
        return

    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "⚠️ Format: <code>/grant [user_id] [kunlar]</code>\nMasalan: <code>/grant 12345678 30</code>",
            parse_mode="HTML"
        )
        return

    target_uid = context.args[0]
    try:
        days = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Kunlar soni butun son bo'lishi kerak!")
        return

    async with DATA_LOCK:
        if target_uid not in GLOBAL_DATA["users"]:
            await update.message.reply_text(
                f"❌ <code>{target_uid}</code> ID li foydalanuvchi topilmadi.",
                parse_mode="HTML"
            )
            return

        tz = pytz.timezone("Asia/Tashkent")
        expire_dt = datetime.now(tz) + timedelta(days=days)
        expire_str = expire_dt.strftime("%Y-%m-%d %H:%M")

        GLOBAL_DATA["users"][target_uid]["is_premium"] = True
        GLOBAL_DATA["users"][target_uid]["premium_until"] = expire_str

    await async_save_data()

    try:
        await context.bot.send_message(
            chat_id=int(target_uid),
            text=f"💎 <b>Tabriklaymiz!</b> Sizga <b>{days} kunga</b> Premium berildi.\n"
                 f"📅 Muddat: <code>{expire_str}</code> gacha.",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await update.message.reply_text(
        f"✅ <code>{target_uid}</code> ga <b>{days} kunlik</b> premium berildi.\nMuddat: <code>{expire_str}</code>",
        parse_mode="HTML"
    )


async def revoke_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return
    user_id = update.effective_user.id

    if not is_super_admin(user_id) and not has_permission(user_id, "revoke_premium"):
        await update.message.reply_text("❌ Bu buyruq uchun ruxsatingiz yo'q!")
        return

    if not context.args:
        await update.message.reply_text(
            "⚠️ Format: <code>/revoke [user_id]</code>",
            parse_mode="HTML"
        )
        return

    target_uid = context.args[0]

    async with DATA_LOCK:
        if target_uid not in GLOBAL_DATA["users"]:
            await update.message.reply_text("❌ Foydalanuvchi topilmadi.")
            return
        GLOBAL_DATA["users"][target_uid]["is_premium"] = False
        GLOBAL_DATA["users"][target_uid]["premium_until"] = None

    await async_save_data()

    try:
        await context.bot.send_message(
            chat_id=int(target_uid),
            text="⚠️ Sizning Premium paketingiz admin tomonidan bekor qilindi.",
            parse_mode="HTML"
        )
    except Exception:
        pass

    await update.message.reply_text(
        f"🚫 <code>{target_uid}</code> dan premium olib tashlandi.",
        parse_mode="HTML"
    )


async def check_premium_expiry_job(context: ContextTypes.DEFAULT_TYPE):
    tz = pytz.timezone("Asia/Tashkent")
    now = datetime.now(tz)
    changed = False

    async with DATA_LOCK:
        for uid, info in list(GLOBAL_DATA["users"].items()):
            if int(uid) == SUPER_ADMIN_ID:
                continue
            if info.get("is_premium") and info.get("premium_until"):
                try:
                    expire_dt = tz.localize(datetime.strptime(info["premium_until"], "%Y-%m-%d %H:%M"))
                    if now >= expire_dt:
                        GLOBAL_DATA["users"][uid]["is_premium"] = False
                        GLOBAL_DATA["users"][uid]["premium_until"] = None
                        changed = True
                        try:
                            await context.bot.send_message(
                                chat_id=int(uid),
                                text="⏳ <b>Premium muddati tugadi!</b> Status bepul rejimga o'tkazildi.",
                                parse_mode="HTML"
                            )
                        except Exception:
                            pass
                except Exception:
                    pass

    if changed:
        try:
            async with aiofiles.open(DATA_FILE, "w", encoding="utf-8") as f:
                await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=4))
        except Exception:
            pass


# ==========================================
# 📝 FSM CORE ENGINE (POSTING)
# ==========================================
async def post_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return ConversationHandler.END
    user_id = str(update.effective_user.id)
    user_tasks = GLOBAL_DATA["tasks"].get(user_id, [])
    user_is_premium = is_premium(update.effective_user.id)

    if int(user_id) != SUPER_ADMIN_ID and not user_is_premium and len(user_tasks) >= 3:
        await update.message.reply_text(
            "⚠️ <b>Cheklov!</b> Bepul paketda faqat 3 ta faol vazifa yaratish mumkin.\n"
            "💎 Premium olish uchun: ⭐ Premium olish tugmasini bosing.",
            parse_mode="HTML"
        )
        return ConversationHandler.END

    context.user_data.clear()
    await update.message.reply_text(
        "📸 <b>[1/8] - Media yuklash:</b> Rasm yoki Video yuboring.\n"
        "Faqat matn bo'lsa: /skip bosing."
    )
    return WAITING_MEDIA


async def post_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or context.user_data is None:
        return ConversationHandler.END
    if msg.photo:
        context.user_data["media_type"] = "photo"
        context.user_data["file_id"] = msg.photo[-1].file_id
    elif msg.video:
        context.user_data["media_type"] = "video"
        context.user_data["file_id"] = msg.video.file_id

    await msg.reply_text("📝 <b>[2/8] - Post matni:</b> Endi post uchun matn kiriting:")
    return WAITING_TEXT


async def skip_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["media_type"] = "text"
    await update.message.reply_text("📝 <b>[2/8] - Post matni:</b> Post matnini kiriting:")
    return WAITING_TEXT


async def post_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["post_text"] = update.message.text
    await update.message.reply_text(
        "🔗 <b>[3/8] - Tugmalar:</b> Inline tugmalar qo'shasizmi?\n"
        "Format: <code>Tugma nomi - https://link.com</code>\n"
        "Tugma kerak bo'lmasa: /skip bosing.",
        parse_mode="HTML"
    )
    return WAITING_BUTTONS


async def post_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    text = update.message.text.strip()
    buttons = []
    try:
        for line in text.split("\n"):
            if "-" in line:
                btn_name, btn_url = line.split("-", 1)
                url = btn_url.strip()
                if not url.startswith(("http://", "https://")):
                    url = "https://" + url
                buttons.append({"text": btn_name.strip(), "url": url})
        context.user_data["buttons"] = buttons
    except Exception:
        await update.message.reply_text("❌ Tugma formati noto'g'ri. Qayta yuboring yoki /skip bosing:")
        return WAITING_BUTTONS
    return await ask_time(update)


async def skip_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["buttons"] = []
    return await ask_time(update)


async def ask_time(update: Update):
    await update.message.reply_text(
        "🕒 <b>[4/8] - Vaqtni sozlash:</b> Birinchi xabar qaysi vaqtda yuborilsin?\n"
        "Format: <code>GG.OO.YYYY SS:MM</code>\nMasalan: <code>15.06.2026 14:30</code>",
        parse_mode="HTML"
    )
    return WAITING_TIME


async def post_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    time_str = update.message.text.strip()
    try:
        tz = pytz.timezone("Asia/Tashkent")
        naive_dt = datetime.strptime(time_str, "%d.%m.%Y %H:%M")
        localized_dt = tz.localize(naive_dt)
        if localized_dt <= datetime.now(tz):
            await update.message.reply_text("🌱 <i>Iltimos faqat kelajak vaqtini yozing:</i>", parse_mode="HTML")
            return WAITING_TIME
        context.user_data["post_time"] = localized_dt
    except ValueError:
        await update.message.reply_text("❌ Noto'g'ri format. Namunaga qarang (GG.OO.YYYY SS:MM):")
        return WAITING_TIME

    await update.message.reply_text(
        "🔄 <b>[5/8] - Davriylik:</b> Har necha daqiqada yuborilsin?\n"
        "Takrorlanmasligi uchun <code>0</code> yozing:",
        parse_mode="HTML"
    )
    return WAITING_INTERVAL


async def post_interval(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    try:
        context.user_data["interval"] = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ Iltimos, faqat butun son kiriting:")
        return WAITING_INTERVAL

    context.user_data["selected_days"] = []
    await update.message.reply_text(
        "📅 <b>[6/8] - Faol kunlar:</b> Haftaning qaysi kunlarida yuborilsin?",
        reply_markup=build_days_keyboard([])
    )
    return WAITING_DAYS


async def handle_day_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    selected_days = context.user_data.get("selected_days", [])
    if query.data.startswith("day_"):
        day_num = query.data.split("_")[1]
        if day_num in selected_days:
            selected_days.remove(day_num)
        else:
            selected_days.append(day_num)
        context.user_data["selected_days"] = selected_days
        await query.edit_message_reply_markup(reply_markup=build_days_keyboard(selected_days))
        return WAITING_DAYS
    elif query.data == "days_done":
        if query.message:
            try:
                await query.message.delete()
            except Exception:
                pass
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="🗑 <b>[7/8] - Avto-o'chirish:</b> Post necha daqiqadan so'ng o'chirilsin?\n"
                 "O'chirilmasligi uchun <code>0</code> kiriting:",
            parse_mode="HTML"
        )
        return WAITING_AUTODELETE


async def post_autodelete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    try:
        context.user_data["autodelete"] = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ Faqat raqam yozing:")
        return WAITING_AUTODELETE
    await update.message.reply_text(
        "📢 <b>[8/8] - Manzil:</b> Maqsadli kanal/guruh ID yoki username kiriting (@kanal_shakli):"
    )
    return WAITING_CHANNEL


async def post_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user or context.user_data is None:
        return ConversationHandler.END
    target_chat = update.message.text.strip()
    user_id = str(update.effective_user.id)

    try:
        member = await context.bot.get_chat_member(chat_id=target_chat, user_id=context.bot.id)
        can_post = getattr(member, 'can_post_messages', False)
        if getattr(member, 'status', '') in ['creator', 'administrator']:
            can_post = True

        if not can_post and target_chat.startswith("@"):
            await update.message.reply_text(
                "⚠️ <b>Huquq yetarsiz:</b> Bot kanalda admin emas. Meni admin qilib qayta yuboring:"
            )
            return WAITING_CHANNEL

    except TelegramError as te:
        logger.error(f"Telegram API istisnosi: {te}")
        await update.message.reply_text(
            "❌ <b>Xato:</b> Kanal topilmadi yoki bot u yerga qo'shilmagan. Qayta tekshirib yozing:"
        )
        return WAITING_CHANNEL
    except Exception as e:
        logger.error(f"Kanal integratsiyasida kutilmagan xato: {e}")
        await update.message.reply_text("❌ Tizim xatosi. Kanal nomini tekshiring:")
        return WAITING_CHANNEL

    task_id = f"task_{int(datetime.now().timestamp())}"
    task_dict = {
        "id": task_id,
        "media_type": context.user_data["media_type"],
        "file_id": context.user_data.get("file_id"),
        "text": context.user_data["post_text"],
        "buttons": context.user_data["buttons"],
        "time": context.user_data["post_time"].strftime("%d.%m.%Y %H:%M"),
        "interval": context.user_data["interval"],
        "days": context.user_data["selected_days"],
        "autodelete": context.user_data["autodelete"],
        "target": target_chat
    }

    async with DATA_LOCK:
        GLOBAL_DATA["tasks"].setdefault(user_id, []).append(task_dict)
    await async_save_data()

    tz = pytz.timezone("Asia/Tashkent")
    delay = (context.user_data["post_time"] - datetime.now(tz)).total_seconds()
    interval = task_dict["interval"]

    job_kwargs = {
        "callback": send_scheduled_message,
        "chat_id": update.effective_chat.id,
        "name": task_id,
        "data": task_dict
    }
    if interval > 0:
        context.application.job_queue.run_repeating(interval=interval * 60, first=delay, **job_kwargs)
    else:
        context.application.job_queue.run_once(when=delay, **job_kwargs)

    await update.message.reply_text(
        "🎉 <b>Muvaffaqiyatli rejalashtirildi!</b>",
        parse_mode="HTML",
        reply_markup=get_main_keyboard(update.effective_user.id)
    )
    return ConversationHandler.END


# ==========================================
# ⏰ WORKER SCHEDULER
# ==========================================
async def send_scheduled_message(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    if not job or not job.data:
        return
    task_data = job.data
    tz = pytz.timezone("Asia/Tashkent")
    if task_data.get("days") and str(datetime.now(tz).weekday()) not in task_data["days"]:
        return

    reply_markup = None
    if task_data.get("buttons"):
        reply_markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(b["text"], url=b["url"])] for b in task_data["buttons"]]
        )

    try:
        target = task_data["target"]
        caption = task_data.get("text")
        m_type = task_data.get("media_type")
        f_id = task_data.get("file_id")

        if m_type == "photo":
            sent_msg = await context.bot.send_photo(
                chat_id=target, photo=f_id, caption=caption,
                reply_markup=reply_markup, parse_mode="HTML"
            )
        elif m_type == "video":
            sent_msg = await context.bot.send_video(
                chat_id=target, video=f_id, caption=caption,
                reply_markup=reply_markup, parse_mode="HTML"
            )
        else:
            sent_msg = await context.bot.send_message(
                chat_id=target, text=caption,
                reply_markup=reply_markup, parse_mode="HTML"
            )

        if sent_msg and task_data.get("autodelete", 0) > 0:
            context.application.job_queue.run_once(
                delete_msg_job, when=task_data["autodelete"] * 60,
                data={"target": target, "message_id": sent_msg.message_id}
            )
    except Exception as e:
        logger.error(f"Avtomatik yuborish mexanizmida xatolik: {e}")


async def delete_msg_job(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    try:
        await context.bot.delete_message(
            chat_id=job.data["target"],
            message_id=job.data["message_id"]
        )
    except Exception:
        pass


# ==========================================
# 🗑️ VAZIFALARNI O'CHIRISH
# ==========================================
async def cancel_task_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return
    user_id = str(update.effective_user.id)
    user_tasks = GLOBAL_DATA["tasks"].get(user_id, [])

    if not user_tasks:
        await update.message.reply_text("📭 Hozirda faol rejalashtirilgan xabarlaringiz mavjud emas.")
        return

    keyboard = []
    for t in user_tasks:
        display_text = t.get('text', '')[:15] if t.get('text') else '📸 Media Post'
        target_name = t.get('target', 'Kanal')
        keyboard.append([InlineKeyboardButton(
            f"🗑 {display_text} ➡️ {target_name}",
            callback_data=f"del_{t['id']}"
        )])

    await update.message.reply_text(
        "👇 O'chirmoqchi bo'lgan vazifangizni tanlang:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_task_deletion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not update.effective_user:
        return
    await query.answer()

    task_id = query.data.replace("del_", "")
    user_id = str(update.effective_user.id)

    async with DATA_LOCK:
        if user_id in GLOBAL_DATA["tasks"]:
            try:
                current_jobs = context.application.job_queue.get_jobs_by_name(task_id)
                if current_jobs:
                    for job in current_jobs:
                        job.schedule_removal()
            except Exception as je:
                logger.error(f"Job Queue'dan o'chirishda xatolik: {je}")

            GLOBAL_DATA["tasks"][user_id] = [
                t for t in GLOBAL_DATA["tasks"][user_id]
                if str(t.get("id")) != str(task_id)
            ]

    await async_save_data()
    await query.edit_message_text("✅ Vazifa va barcha taymerlar o'chirildi.")


# ==========================================
# 👑 BROADCAST (REKLAMA)
# ==========================================
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return ConversationHandler.END
    await query.answer()

    user_id = update.effective_user.id

    if query.data == "admin_broadcast":
        if not is_super_admin(user_id) and not has_permission(user_id, "broadcast"):
            await query.answer("❌ Bu funksiya uchun ruxsatingiz yo'q!", show_alert=True)
            return ConversationHandler.END
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="📝 <b>Barcha foydalanuvchilarga yuboriladigan reklamani kiriting:</b>",
            parse_mode="HTML"
        )
        return ADMIN_BROADCAST

    elif query.data == "admin_view_users":
        if not is_super_admin(user_id) and not has_permission(user_id, "view_users"):
            await query.answer("❌ Bu funksiya uchun ruxsatingiz yo'q!", show_alert=True)
            return ConversationHandler.END

        users = GLOBAL_DATA["users"]
        premium_count = sum(1 for u in users.values() if u.get("is_premium"))
        text = (
            f"👥 <b>Foydalanuvchilar:</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━━\n"
            f"Jami: <b>{len(users)} ta</b>\n"
            f"Premium: <b>{premium_count} ta</b>\n"
            f"Bepul: <b>{len(users) - premium_count} ta</b>\n\n"
        )
        # So'nggi 10 ta foydalanuvchi
        for uid, info in list(users.items())[-10:]:
            name = info.get("first_name", "?")
            prem = "💎" if info.get("is_premium") else "🆓"
            text += f"{prem} {name} — <code>{uid}</code>\n"

        await context.bot.send_message(chat_id=update.effective_chat.id, text=text, parse_mode="HTML")
        return ConversationHandler.END

    elif query.data == "admin_noop":
        return ConversationHandler.END


async def admin_broadcast_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return ConversationHandler.END

    count = 0
    photo_id = msg.photo[-1].file_id if msg.photo else None
    video_id = msg.video.file_id if msg.video else None
    caption_text = msg.caption or msg.text or ""

    for uid in GLOBAL_DATA["users"].keys():
        try:
            if photo_id:
                await context.bot.send_photo(
                    chat_id=int(uid), photo=photo_id,
                    caption=caption_text, parse_mode="HTML"
                )
            elif video_id:
                await context.bot.send_video(
                    chat_id=int(uid), video=video_id,
                    caption=caption_text, parse_mode="HTML"
                )
            else:
                await context.bot.send_message(
                    chat_id=int(uid), text=caption_text, parse_mode="HTML"
                )
            count += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass

    await msg.reply_text(
        f"✅ Reklama {count} ta foydalanuvchiga yetkazildi.",
        reply_markup=get_main_keyboard(update.effective_user.id)
    )
    return ConversationHandler.END


async def force_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        await update.message.reply_text(
            "🔒 Bekor qilindi.",
            reply_markup=get_main_keyboard(update.effective_user.id)
        )
    return ConversationHandler.END


# ==========================================
# 🏁 APPLICATION INITIALIZATION
# ==========================================
if __name__ == "__main__":
    init_data_file()
    print("Remind Flow MEGA Pro v24.0 muvaffaqiyatli yuklandi... 🚀")

    app = Application.builder().token(TOKEN).build()

    # Premium tekshiruvchi (har 60 soniyada)
    app.job_queue.run_repeating(check_premium_expiry_job, interval=60, first=10)

    global_fallbacks = [
        CommandHandler("cancel", force_cancel),
        MessageHandler(filters.Regex(r"^❌ Jarayonni Yakunlash$"), force_cancel),
        CommandHandler("start", start)
    ]

    # Post yaratish conversation
    post_handler = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(r"^📝 Yangi Post$") | filters.Regex(r"^/post$"), post_start)
        ],
        states={
            WAITING_MEDIA: [
                MessageHandler(filters.PHOTO | filters.VIDEO, post_media),
                CommandHandler("skip", skip_media)
            ],
            WAITING_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_text)],
            WAITING_BUTTONS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, post_buttons),
                CommandHandler("skip", skip_buttons)
            ],
            WAITING_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_time)],
            WAITING_INTERVAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_interval)],
            WAITING_DAYS: [CallbackQueryHandler(handle_day_selection)],
            WAITING_AUTODELETE: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_autodelete)],
            WAITING_CHANNEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_channel)],
        },
        fallbacks=global_fallbacks,
        per_message=False
    )

    # Admin conversation (broadcast + view_users)
    admin_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_callback, pattern=r"^admin_")],
        states={
            ADMIN_BROADCAST: [
                MessageHandler(
                    filters.PHOTO | filters.VIDEO | (filters.TEXT & ~filters.COMMAND),
                    admin_broadcast_send
                )
            ]
        },
        fallbacks=global_fallbacks,
        per_message=False
    )

    # Sub-admin qo'shish conversation
    add_admin_conv = ConversationHandler(
        entry_points=[CommandHandler("addadmin", add_admin_start)],
        states={
            WAITING_ADMIN_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_get_id)],
            WAITING_PERM_TOGGLE: [CallbackQueryHandler(handle_perm_toggle, pattern=r"^(perm_|perms_|admin_noop)")],
        },
        fallbacks=global_fallbacks,
        per_message=False
    )

    # Handlerlar ro'yxati
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("grant", grant_premium))
    app.add_handler(CommandHandler("revoke", revoke_premium))
    app.add_handler(CommandHandler("removeadmin", remove_admin))
    app.add_handler(CommandHandler("admins", list_admins))

    app.add_handler(MessageHandler(filters.Regex(r"^👑 Admin Panel$"), admin_panel))
    app.add_handler(MessageHandler(filters.Regex(r"^👥 Adminlar$"), list_admins))
    app.add_handler(MessageHandler(filters.Regex(r"^📢 Reklama$"), admin_panel))
    app.add_handler(MessageHandler(filters.Regex(r"^⭐ Premium$"), premium_info))
    app.add_handler(MessageHandler(filters.Regex(r"^⭐ Premium olish$"), premium_info))
    app.add_handler(MessageHandler(filters.Regex(r"^🤖 Status$"), status_info))
    app.add_handler(MessageHandler(filters.Regex(r"^🗂 Darhol Ko'rish$"), cancel_task_start))

    app.add_handler(CallbackQueryHandler(handle_task_deletion, pattern=r"^del_"))
    app.add_handler(CallbackQueryHandler(handle_remove_admin_callback, pattern=r"^rmadmin_"))

    app.add_handler(add_admin_conv)
    app.add_handler(admin_conv)
    app.add_handler(post_handler)

    app.run_polling()
