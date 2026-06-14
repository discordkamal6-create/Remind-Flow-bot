"""
Remind Flow Mega Pro v25.0 — Configuration
"""
import os

# ==========================================
# 🔑 ASOSIY SOZLAMALAR
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
SUPER_ADMIN_ID = int(os.getenv("SUPER_ADMIN_ID", "7849779997"))

# ==========================================
# 💾 MA'LUMOTLAR BAZASI
# ==========================================
DATA_FILE = os.getenv("DATA_FILE", "data.json")
BACKUP_DIR = os.getenv("BACKUP_DIR", "backups")

# ==========================================
# 🌐 WEBHOOK SOZLAMALARI
# ==========================================
USE_WEBHOOK = os.getenv("USE_WEBHOOK", "false").lower() == "true"
WEBHOOK_URL = os.getenv("WEBHOOK_URL", "")
WEBHOOK_PORT = int(os.getenv("WEBHOOK_PORT", "8443"))
WEBHOOK_PATH = os.getenv("WEBHOOK_PATH", "/webhook")

# ==========================================
# 💰 TO'LOV TIZIMLARI
# ==========================================
PAYME_MERCHANT_ID = os.getenv("PAYME_MERCHANT_ID", "")
PAYME_SECRET_KEY = os.getenv("PAYME_SECRET_KEY", "")
CLICK_MERCHANT_ID = os.getenv("CLICK_MERCHANT_ID", "")
CLICK_SECRET_KEY = os.getenv("CLICK_SECRET_KEY", "")
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")

# ==========================================
# 📁 GOOGLE DRIVE BACKUP
# ==========================================
GOOGLE_DRIVE_ENABLED = os.getenv("GOOGLE_DRIVE_ENABLED", "false").lower() == "true"
GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
GOOGLE_DRIVE_FOLDER_ID = os.getenv("GOOGLE_DRIVE_FOLDER_ID", "")

# ==========================================
# 💬 TELEGRAM BACKUP
# ==========================================
TELEGRAM_BACKUP_ENABLED = os.getenv("TELEGRAM_BACKUP_ENABLED", "true").lower() == "true"
TELEGRAM_BACKUP_CHAT_ID = os.getenv("TELEGRAM_BACKUP_CHAT_ID", "")

# ==========================================
# ⏰ VAQT ZONASI
# ==========================================
TIMEZONE = os.getenv("TIMEZONE", "Asia/Tashkent")

# ==========================================
# 📊 TARIFLAR
# ==========================================
TARIFFS = {
    "free": {
        "name": "🆓 Bepul",
        "max_posts": 3,
        "max_channels": 1,
        "ab_test": False,
        "chain_posts": False,
        "templates": 2,
        "backup": False,
        "statistics": False,
        "price_monthly": 0,
        "price_yearly": 0,
    },
    "silver": {
        "name": "🥈 Silver",
        "max_posts": 15,
        "max_channels": 3,
        "ab_test": False,
        "chain_posts": True,
        "templates": 10,
        "backup": True,
        "statistics": True,
        "price_monthly": 29000,  # so'm
        "price_yearly": 290000,
    },
    "gold": {
        "name": "🥇 Gold",
        "max_posts": 50,
        "max_channels": 10,
        "ab_test": True,
        "chain_posts": True,
        "templates": 50,
        "backup": True,
        "statistics": True,
        "price_monthly": 59000,
        "price_yearly": 590000,
    },
    "platinum": {
        "name": "💎 Platinum",
        "max_posts": -1,  # Cheksiz
        "max_channels": -1,
        "ab_test": True,
        "chain_posts": True,
        "templates": -1,
        "backup": True,
        "statistics": True,
        "price_monthly": 99000,
        "price_yearly": 990000,
    },
}

# ==========================================
# 🎮 GAMIFIKATSIYA
# ==========================================
RANKS = {
    0: "🌱 Yangi",
    5: "📝 Faol",
    20: "⚡ Pro",
    50: "🏆 Guru",
    100: "👑 Legend",
}

# ==========================================
# 🔐 XAVFSIZLIK
# ==========================================
SPAM_LIMIT = int(os.getenv("SPAM_LIMIT", "5"))  # 1 daqiqada max buyruq
SPAM_WINDOW = 60  # soniya
BAN_DURATION_DEFAULT = 3600  # 1 soat (soniyada)

# ==========================================
# 📅 HAFTA KUNLARI
# ==========================================
WEEKDAYS = {
    "0": "Dush", "1": "Sesh", "2": "Chor",
    "3": "Pay", "4": "Jum", "5": "Shan", "6": "Yak"
}

# ==========================================
# 🎯 CONVERSATION STATES
# ==========================================
(
    # Post yaratish
    WAITING_MEDIA, WAITING_TEXT, WAITING_BUTTONS, WAITING_TIME,
    WAITING_INTERVAL, WAITING_DAYS, WAITING_AUTODELETE, WAITING_CHANNEL,
    # Admin
    ADMIN_BROADCAST, WAITING_ADMIN_ID, WAITING_PERM_TOGGLE,
    # Yangi funksiyalar
    WAITING_TEMPLATE_NAME, WAITING_TEMPLATE_CONTENT,
    WAITING_AB_VARIANT_B, WAITING_CHAIN_NEXT,
    WAITING_MULTI_CHANNELS, WAITING_PROMO_CODE,
    WAITING_PAYMENT_METHOD, WAITING_TARIFF_SELECT,
    WAITING_BACKUP_METHOD, WAITING_2FA_CODE,
) = range(21)

# ==========================================
# 🔑 RUXSATLAR
# ==========================================
ALL_PERMISSIONS = [
    "grant_premium",
    "revoke_premium",
    "broadcast",
    "view_users",
    "manage_tasks",
    "manage_templates",
    "view_stats",
    "manage_bans",
]

PERMISSION_LABELS = {
    "grant_premium": "💎 Premium berish",
    "revoke_premium": "🚫 Premium olish",
    "broadcast": "📢 Reklama yuborish",
    "view_users": "👥 Foydalanuvchilar",
    "manage_tasks": "🗂 Vazifalar boshqaruvi",
    "manage_templates": "📋 Shablonlar",
    "view_stats": "📊 Statistika",
    "manage_bans": "🚷 Ban boshqaruvi",
}
