"""
Remind Flow Mega Pro v25.0 — Database Engine
Async JSON-based storage with locks and auto-save.
"""
import os
import json
import asyncio
import logging
from datetime import datetime
from typing import Any, Optional

import aiofiles
import pytz

from src.config import DATA_FILE, TIMEZONE, SUPER_ADMIN_ID

logger = logging.getLogger(__name__)

DATA_LOCK = asyncio.Lock()

# ==========================================
# 📦 GLOBAL DATA SCHEMA
# ==========================================
DEFAULT_DATA = {
    "users": {},
    "tasks": {},
    "admins": {},
    "templates": {},
    "statistics": {},
    "ab_tests": {},
    "chains": {},
    "referrals": {},
    "promo_codes": {},
    "bans": {},
    "audit_log": [],
    "campaigns": {},
    "backup_settings": {},
}

GLOBAL_DATA: dict = {}


def init_data_file():
    """Dastur boshlanganda data faylni yuklash"""
    global GLOBAL_DATA
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            try:
                content = f.read().strip()
                if content:
                    GLOBAL_DATA = json.loads(content)
            except Exception as e:
                logger.critical(f"Baza yuklanishida kritik xato: {e}")
                GLOBAL_DATA = {}

    # Har bir kalit mavjudligini ta'minlash
    for key, default_val in DEFAULT_DATA.items():
        GLOBAL_DATA.setdefault(key, default_val if not isinstance(default_val, dict) else {})
    if isinstance(DEFAULT_DATA.get("audit_log"), list):
        GLOBAL_DATA.setdefault("audit_log", [])


async def save_data():
    """Async fayl saqlash"""
    async with DATA_LOCK:
        try:
            async with aiofiles.open(DATA_FILE, "w", encoding="utf-8") as f:
                await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=2, default=str))
        except Exception as e:
            logger.error(f"Faylga yozishda xatolik: {e}")


async def register_user(user) -> dict:
    """Yangi foydalanuvchini ro'yxatga olish"""
    uid = str(user.id)
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][uid] = {
                "username": user.username or "",
                "first_name": user.first_name or "User",
                "is_premium": user.id == SUPER_ADMIN_ID,
                "tariff": "platinum" if user.id == SUPER_ADMIN_ID else "free",
                "premium_until": None,
                "registered_at": now.strftime("%Y-%m-%d %H:%M"),
                "last_active": now.strftime("%Y-%m-%d %H:%M"),
                "total_posts": 0,
                "rank": "🌱 Yangi",
                "referral_code": f"ref_{uid[-6:]}",
                "referred_by": None,
                "referral_bonus_days": 0,
                "xp": 0,
                "achievements": [],
                "onboarding_done": False,
                "dark_mode": False,
                "spam_count": 0,
                "spam_reset_time": None,
            }
        else:
            # Faollik yangilash
            GLOBAL_DATA["users"][uid]["last_active"] = now.strftime("%Y-%m-%d %H:%M")
            if user.username:
                GLOBAL_DATA["users"][uid]["username"] = user.username

    await save_data()
    return GLOBAL_DATA["users"][uid]


def get_user(user_id: int) -> Optional[dict]:
    """Foydalanuvchi ma'lumotini olish"""
    return GLOBAL_DATA["users"].get(str(user_id))


def get_user_tariff(user_id: int) -> str:
    """Foydalanuvchi tarifini olish"""
    user = get_user(user_id)
    if not user:
        return "free"
    if user.get("is_premium"):
        return user.get("tariff", "platinum")
    return "free"


# ==========================================
# 📊 STATISTIKA
# ==========================================
async def log_post_sent(user_id: int, task_id: str, target: str):
    """Post yuborilganda statistika yozish"""
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["statistics"]:
            GLOBAL_DATA["statistics"][uid] = {"posts": []}

        GLOBAL_DATA["statistics"][uid]["posts"].append({
            "task_id": task_id,
            "target": target,
            "sent_at": now.strftime("%Y-%m-%d %H:%M"),
            "hour": now.hour,
            "weekday": now.weekday(),
            "views": 0,
        })

        # Foydalanuvchi post soni
        if uid in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][uid]["total_posts"] = \
                GLOBAL_DATA["users"][uid].get("total_posts", 0) + 1

    await save_data()


async def update_post_views(user_id: int, task_id: str, views: int):
    """Post ko'rishlar sonini yangilash"""
    uid = str(user_id)
    async with DATA_LOCK:
        stats = GLOBAL_DATA["statistics"].get(uid, {}).get("posts", [])
        for post in stats:
            if post.get("task_id") == task_id:
                post["views"] = views
                break
    await save_data()


# ==========================================
# 🔐 AUDIT LOG
# ==========================================
async def audit_log(user_id: int, action: str, details: str = ""):
    """Harakatlar logini yozish"""
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    entry = {
        "user_id": str(user_id),
        "action": action,
        "details": details,
        "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
    }

    async with DATA_LOCK:
        if not isinstance(GLOBAL_DATA.get("audit_log"), list):
            GLOBAL_DATA["audit_log"] = []
        GLOBAL_DATA["audit_log"].append(entry)
        # Oxirgi 1000 ta yozuvni saqlash
        if len(GLOBAL_DATA["audit_log"]) > 1000:
            GLOBAL_DATA["audit_log"] = GLOBAL_DATA["audit_log"][-1000:]

    await save_data()


# ==========================================
# 🚷 BAN TIZIMI
# ==========================================
async def ban_user(user_id: int, duration: int = 0, reason: str = ""):
    """Foydalanuvchini bloklash. duration=0 — doimiy"""
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    async with DATA_LOCK:
        GLOBAL_DATA["bans"][uid] = {
            "banned_at": now.strftime("%Y-%m-%d %H:%M"),
            "duration": duration,  # soniyada, 0 = doimiy
            "reason": reason,
            "type": "permanent" if duration == 0 else "temporary",
        }
    await save_data()
    await audit_log(user_id, "BAN", f"Duration: {duration}s, Reason: {reason}")


async def unban_user(user_id: int):
    """Foydalanuvchini blokdan chiqarish"""
    uid = str(user_id)
    async with DATA_LOCK:
        GLOBAL_DATA["bans"].pop(uid, None)
    await save_data()
    await audit_log(user_id, "UNBAN", "")


def is_banned(user_id: int) -> bool:
    """Foydalanuvchi bloklangan yoki yo'qligini tekshirish"""
    uid = str(user_id)
    ban_info = GLOBAL_DATA.get("bans", {}).get(uid)
    if not ban_info:
        return False

    if ban_info["type"] == "permanent":
        return True

    # Vaqtinchalik ban — muddati o'tganmi?
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    try:
        banned_at = tz.localize(datetime.strptime(ban_info["banned_at"], "%Y-%m-%d %H:%M"))
        from datetime import timedelta
        if now >= banned_at + timedelta(seconds=ban_info["duration"]):
            # Ban muddati tugagan — avtomatik olib tashlash
            GLOBAL_DATA["bans"].pop(uid, None)
            return False
        return True
    except Exception:
        return False


# ==========================================
# 🎯 PROMO KODLAR
# ==========================================
async def create_promo_code(code: str, tariff: str, days: int, max_uses: int = 1):
    """Yangi promo-kod yaratish"""
    async with DATA_LOCK:
        GLOBAL_DATA["promo_codes"][code.upper()] = {
            "tariff": tariff,
            "days": days,
            "max_uses": max_uses,
            "used_count": 0,
            "used_by": [],
            "created_at": datetime.now(pytz.timezone(TIMEZONE)).strftime("%Y-%m-%d %H:%M"),
            "active": True,
        }
    await save_data()


async def use_promo_code(user_id: int, code: str) -> tuple[bool, str]:
    """Promo-kodni ishlatish. Returns (success, message)"""
    code = code.upper()
    uid = str(user_id)

    async with DATA_LOCK:
        promo = GLOBAL_DATA["promo_codes"].get(code)
        if not promo:
            return False, "❌ Bunday promo-kod mavjud emas."
        if not promo.get("active"):
            return False, "❌ Bu promo-kod faol emas."
        if promo["used_count"] >= promo["max_uses"]:
            return False, "❌ Bu promo-kod limiti tugagan."
        if uid in promo.get("used_by", []):
            return False, "❌ Siz bu promo-kodni allaqachon ishlatgansiz."

        # Qo'llash
        promo["used_count"] += 1
        promo["used_by"].append(uid)

        # Foydalanuvchiga premium berish
        from datetime import timedelta
        tz = pytz.timezone(TIMEZONE)
        expire_dt = datetime.now(tz) + timedelta(days=promo["days"])

        if uid in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][uid]["is_premium"] = True
            GLOBAL_DATA["users"][uid]["tariff"] = promo["tariff"]
            GLOBAL_DATA["users"][uid]["premium_until"] = expire_dt.strftime("%Y-%m-%d %H:%M")

    await save_data()
    return True, f"✅ Promo-kod qabul qilindi! {promo['days']} kunga {promo['tariff']} tarifi berildi."


# ==========================================
# 🔗 REFERRAL TIZIMI
# ==========================================
async def apply_referral(user_id: int, referral_code: str) -> tuple[bool, str]:
    """Referral kodni qo'llash"""
    uid = str(user_id)

    async with DATA_LOCK:
        # O'z kodini ishlatishni taqiqlash
        user_data = GLOBAL_DATA["users"].get(uid, {})
        if user_data.get("referral_code") == referral_code:
            return False, "❌ O'z referral kodingizni ishlata olmaysiz."

        if user_data.get("referred_by"):
            return False, "❌ Siz allaqachon referral orqali keldingiz."

        # Kod egasini topish
        referrer_uid = None
        for r_uid, r_data in GLOBAL_DATA["users"].items():
            if r_data.get("referral_code") == referral_code:
                referrer_uid = r_uid
                break

        if not referrer_uid:
            return False, "❌ Bunday referral kod topilmadi."

        # Bonus berish
        GLOBAL_DATA["users"][uid]["referred_by"] = referrer_uid
        GLOBAL_DATA["users"][referrer_uid]["referral_bonus_days"] = \
            GLOBAL_DATA["users"][referrer_uid].get("referral_bonus_days", 0) + 3

        # Referral statistika
        if referrer_uid not in GLOBAL_DATA["referrals"]:
            GLOBAL_DATA["referrals"][referrer_uid] = []
        GLOBAL_DATA["referrals"][referrer_uid].append({
            "user_id": uid,
            "date": datetime.now(pytz.timezone(TIMEZONE)).strftime("%Y-%m-%d %H:%M"),
        })

    await save_data()
    return True, "✅ Referral qabul qilindi! Taklif qiluvchiga 3 kun bonus berildi."
