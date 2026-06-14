"""
Remind Flow v25.0 — Gamification & Engagement Service
Unvonlar, yutuqlar, kunlik eslatmalar, mood tracker.
"""
import logging
from datetime import datetime
from typing import Optional

import pytz

from src.config import TIMEZONE, RANKS
from src.database import GLOBAL_DATA, DATA_LOCK, save_data

logger = logging.getLogger(__name__)


def calculate_rank(total_posts: int) -> str:
    """Post soniga qarab unvon aniqlash"""
    current_rank = "🌱 Yangi"
    for threshold, rank_name in sorted(RANKS.items()):
        if total_posts >= threshold:
            current_rank = rank_name
    return current_rank


async def update_user_rank(user_id: int):
    """Foydalanuvchi unvonini yangilash"""
    uid = str(user_id)
    async with DATA_LOCK:
        user = GLOBAL_DATA["users"].get(uid)
        if user:
            total = user.get("total_posts", 0)
            new_rank = calculate_rank(total)
            old_rank = user.get("rank", "")
            user["rank"] = new_rank
            if old_rank != new_rank:
                await save_data()
                return new_rank  # Yangi unvon oldi
    return None


async def add_xp(user_id: int, amount: int = 1):
    """XP qo'shish"""
    uid = str(user_id)
    async with DATA_LOCK:
        user = GLOBAL_DATA["users"].get(uid)
        if user:
            user["xp"] = user.get("xp", 0) + amount
    await save_data()


# ==========================================
# 🏆 YUTUQLAR (ACHIEVEMENTS)
# ==========================================
ACHIEVEMENTS = {
    "first_post": {"name": "🎯 Birinchi Post", "desc": "Birinchi postingizni yuboirdingiz!", "condition": lambda u: u.get("total_posts", 0) >= 1},
    "ten_posts": {"name": "🔟 10 ta Post", "desc": "10 ta post yuborildingiz!", "condition": lambda u: u.get("total_posts", 0) >= 10},
    "hundred_posts": {"name": "💯 100 ta Post", "desc": "100 ta post — ajoyib natija!", "condition": lambda u: u.get("total_posts", 0) >= 100},
    "week_streak": {"name": "🔥 7 kun ketma-ket", "desc": "7 kun ketma-ket faol bo'ldingiz!", "condition": lambda u: False},  # Alohida hisoblash kerak
    "referral_master": {"name": "🤝 Referral Master", "desc": "5 ta do'stni taklif qildingiz!", "condition": lambda u: len(GLOBAL_DATA.get("referrals", {}).get(str(u.get("_uid", "")), [])) >= 5},
}


async def check_achievements(user_id: int) -> list[str]:
    """Yangi yutuqlarni tekshirish"""
    uid = str(user_id)
    new_achievements = []

    async with DATA_LOCK:
        user = GLOBAL_DATA["users"].get(uid)
        if not user:
            return []

        user["_uid"] = uid  # condition uchun vaqtinchalik
        current = user.get("achievements", [])

        for ach_id, ach_data in ACHIEVEMENTS.items():
            if ach_id not in current:
                try:
                    if ach_data["condition"](user):
                        current.append(ach_id)
                        new_achievements.append(ach_data["name"])
                except Exception:
                    pass

        user["achievements"] = current
        user.pop("_uid", None)

    if new_achievements:
        await save_data()

    return new_achievements


def format_achievements(user_id: int) -> str:
    """Yutuqlarni formatlash"""
    uid = str(user_id)
    user = GLOBAL_DATA["users"].get(uid, {})
    earned = user.get("achievements", [])

    text = "🏆 <b>Yutuqlaringiz:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"

    for ach_id, ach_data in ACHIEVEMENTS.items():
        if ach_id in earned:
            text += f"✅ {ach_data['name']} — {ach_data['desc']}\n"
        else:
            text += f"🔒 {ach_data['name']} — {ach_data['desc']}\n"

    return text


def format_user_profile(user_id: int) -> str:
    """Foydalanuvchi profilini formatlash"""
    uid = str(user_id)
    user = GLOBAL_DATA["users"].get(uid, {})

    rank = user.get("rank", "🌱 Yangi")
    xp = user.get("xp", 0)
    total_posts = user.get("total_posts", 0)
    achievements_count = len(user.get("achievements", []))
    referral_code = user.get("referral_code", "—")
    referral_count = len(GLOBAL_DATA.get("referrals", {}).get(uid, []))

    return (
        f"👤 <b>Sizning Profilingiz</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🏅 Unvon: <b>{rank}</b>\n"
        f"⚡ XP: <b>{xp}</b>\n"
        f"📝 Jami postlar: <b>{total_posts}</b>\n"
        f"🏆 Yutuqlar: <b>{achievements_count}</b> ta\n"
        f"🤝 Taklif qilganlar: <b>{referral_count}</b> ta\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔗 Referral kodingiz: <code>{referral_code}</code>\n"
        f"<i>Do'stlaringizga ulashing — har biri uchun +3 kun bonus!</i>"
    )


# ==========================================
# 📅 KUNLIK ESLATMA
# ==========================================
MOTIVATIONAL_MESSAGES = [
    "🌟 Bugun post rejalashtirishni unutmadingizmi?",
    "🚀 Doimiy kontent — muvaffaqiyat kaliti!",
    "💡 Yangi post yarating — auditoriyangiz kutmoqda!",
    "📈 Faollik = O'sish. Bugun nima post qilasiz?",
    "🎯 Bir qadam oldinda bo'lish uchun — rejalashtiring!",
    "⏰ Eng yaxshi vaqt — hozir. Post yarating!",
    "🔥 Ketma-ketlik muhim. Bugun ham post qiling!",
]


async def send_daily_reminders(context):
    """Kunlik motivatsion xabar yuborish (Job Queue)"""
    import random
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    for uid, user in GLOBAL_DATA.get("users", {}).items():
        # Faqat faol foydalanuvchilarga
        last_active = user.get("last_active", "")
        if not last_active:
            continue

        try:
            last_dt = datetime.strptime(last_active[:10], "%Y-%m-%d")
            days_inactive = (now.date() - last_dt.date()).days
            # 1-7 kun orasida nofaol bo'lganlarga
            if 1 <= days_inactive <= 7:
                msg = random.choice(MOTIVATIONAL_MESSAGES)
                try:
                    await context.bot.send_message(
                        chat_id=int(uid),
                        text=msg,
                        parse_mode="HTML"
                    )
                except Exception:
                    pass
        except Exception:
            pass
