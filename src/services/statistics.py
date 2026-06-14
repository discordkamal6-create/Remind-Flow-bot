"""
Remind Flow v25.0 — Statistics Service
Statistika: post ko'rishlari, eng faol vaqtlar, haftalik hisobot.
"""
import logging
from datetime import datetime, timedelta
from collections import Counter
from typing import Optional

import pytz

from src.config import TIMEZONE, WEEKDAYS
from src.database import GLOBAL_DATA, DATA_LOCK, save_data

logger = logging.getLogger(__name__)


def get_user_stats(user_id: int) -> dict:
    """Foydalanuvchi statistikasini olish"""
    uid = str(user_id)
    stats = GLOBAL_DATA.get("statistics", {}).get(uid, {})
    posts = stats.get("posts", [])

    if not posts:
        return {
            "total_posts": 0,
            "total_views": 0,
            "avg_views": 0,
            "best_hour": None,
            "best_day": None,
            "posts_this_week": 0,
            "posts_today": 0,
        }

    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    today_str = now.strftime("%Y-%m-%d")
    week_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")

    total_views = sum(p.get("views", 0) for p in posts)
    avg_views = total_views // len(posts) if posts else 0

    # Eng yaxshi soat
    hours = [p.get("hour", 0) for p in posts]
    hour_counter = Counter(hours)
    best_hour = hour_counter.most_common(1)[0][0] if hour_counter else None

    # Eng yaxshi kun
    days = [p.get("weekday", 0) for p in posts]
    day_counter = Counter(days)
    best_day_num = day_counter.most_common(1)[0][0] if day_counter else None
    best_day = WEEKDAYS.get(str(best_day_num), "?") if best_day_num is not None else None

    # Bu haftadagi postlar
    posts_this_week = sum(
        1 for p in posts
        if p.get("sent_at", "")[:10] >= week_ago
    )

    # Bugungi postlar
    posts_today = sum(
        1 for p in posts
        if p.get("sent_at", "")[:10] == today_str
    )

    return {
        "total_posts": len(posts),
        "total_views": total_views,
        "avg_views": avg_views,
        "best_hour": best_hour,
        "best_day": best_day,
        "posts_this_week": posts_this_week,
        "posts_today": posts_today,
    }


def format_stats_message(user_id: int) -> str:
    """Statistika xabarini formatlash"""
    stats = get_user_stats(user_id)

    if stats["total_posts"] == 0:
        return (
            "📊 <b>Sizning statistikangiz</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━\n"
            "📭 Hozircha hech qanday post yuborilmagan.\n"
            "Yangi post yaratish uchun: 📝 Yangi Post"
        )

    best_hour_str = f"{stats['best_hour']:02d}:00" if stats['best_hour'] is not None else "—"

    return (
        f"📊 <b>Sizning statistikangiz</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 Jami postlar: <b>{stats['total_posts']}</b>\n"
        f"👁 Jami ko'rishlar: <b>{stats['total_views']}</b>\n"
        f"📈 O'rtacha ko'rish: <b>{stats['avg_views']}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"⏰ Eng yaxshi soat: <b>{best_hour_str}</b>\n"
        f"📅 Eng yaxshi kun: <b>{stats['best_day'] or '—'}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📆 Bu hafta: <b>{stats['posts_this_week']} ta</b>\n"
        f"📅 Bugun: <b>{stats['posts_today']} ta</b>"
    )


def get_global_stats() -> str:
    """Admin uchun global statistika"""
    users = GLOBAL_DATA.get("users", {})
    tasks = GLOBAL_DATA.get("tasks", {})
    stats = GLOBAL_DATA.get("statistics", {})

    total_users = len(users)
    premium_users = sum(1 for u in users.values() if u.get("is_premium"))
    total_active_tasks = sum(len(t) for t in tasks.values())
    total_posts_sent = sum(len(s.get("posts", [])) for s in stats.values())

    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    today_str = now.strftime("%Y-%m-%d")
    week_ago = (now - timedelta(days=7)).strftime("%Y-%m-%d")

    # Bugun yangi foydalanuvchilar
    new_today = sum(
        1 for u in users.values()
        if u.get("registered_at", "")[:10] == today_str
    )

    # Haftalik faol foydalanuvchilar
    active_week = sum(
        1 for u in users.values()
        if u.get("last_active", "")[:10] >= week_ago
    )

    return (
        f"📊 <b>Global Statistika</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"👥 Jami foydalanuvchilar: <b>{total_users}</b>\n"
        f"💎 Premium: <b>{premium_users}</b>\n"
        f"🆕 Bugun yangi: <b>{new_today}</b>\n"
        f"🟢 Haftalik faol: <b>{active_week}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📅 Faol taymerlar: <b>{total_active_tasks}</b>\n"
        f"📨 Jami yuborilgan postlar: <b>{total_posts_sent}</b>"
    )
