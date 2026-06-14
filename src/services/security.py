"""
Remind Flow v25.0 — Security Service
2FA, spam himoya, IP cheklash, harakatlar logi.
"""
import logging
import random
import string
from datetime import datetime
from typing import Optional

import pytz

from src.config import TIMEZONE, SPAM_LIMIT, SPAM_WINDOW
from src.database import GLOBAL_DATA, DATA_LOCK, save_data, audit_log, is_banned

logger = logging.getLogger(__name__)


# ==========================================
# 🛡 SPAM HIMOYA
# ==========================================
async def check_spam(user_id: int) -> tuple[bool, str]:
    """
    Spam tekshirish. 1 daqiqada SPAM_LIMIT dan ko'p buyruq = bloklash.
    Returns: (is_spam, message)
    """
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    async with DATA_LOCK:
        user = GLOBAL_DATA["users"].get(uid)
        if not user:
            return False, ""

        reset_time_str = user.get("spam_reset_time")
        if reset_time_str:
            try:
                reset_time = tz.localize(datetime.strptime(reset_time_str, "%Y-%m-%d %H:%M:%S"))
                elapsed = (now - reset_time).total_seconds()
                if elapsed > SPAM_WINDOW:
                    # Vaqt o'tdi — resetlash
                    user["spam_count"] = 1
                    user["spam_reset_time"] = now.strftime("%Y-%m-%d %H:%M:%S")
                    return False, ""
                else:
                    user["spam_count"] = user.get("spam_count", 0) + 1
            except Exception:
                user["spam_count"] = 1
                user["spam_reset_time"] = now.strftime("%Y-%m-%d %H:%M:%S")
                return False, ""
        else:
            user["spam_count"] = 1
            user["spam_reset_time"] = now.strftime("%Y-%m-%d %H:%M:%S")
            return False, ""

        if user["spam_count"] > SPAM_LIMIT:
            return True, (
                "⚠️ <b>Spam himoyasi!</b>\n"
                f"1 daqiqada {SPAM_LIMIT} dan ko'p buyruq yubordingiz.\n"
                "Iltimos, biroz kuting."
            )

    return False, ""


# ==========================================
# 🔐 2FA TIZIMI
# ==========================================
_2fa_codes: dict[str, dict] = {}  # {user_id: {"code": "123456", "expires": datetime}}


def generate_2fa_code(user_id: int) -> str:
    """6 xonali 2FA kod generatsiyasi"""
    code = "".join(random.choices(string.digits, k=6))
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    from datetime import timedelta
    _2fa_codes[str(user_id)] = {
        "code": code,
        "expires": now + timedelta(minutes=5),
    }
    return code


def verify_2fa_code(user_id: int, code: str) -> bool:
    """2FA kodni tekshirish"""
    uid = str(user_id)
    stored = _2fa_codes.get(uid)
    if not stored:
        return False

    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)

    if now > stored["expires"]:
        _2fa_codes.pop(uid, None)
        return False

    if stored["code"] == code.strip():
        _2fa_codes.pop(uid, None)
        return True

    return False


# ==========================================
# 🔒 XAVFSIZLIK MIDDLEWARE
# ==========================================
async def security_check(user_id: int) -> tuple[bool, str]:
    """
    Umumiy xavfsizlik tekshiruvi.
    Returns: (allowed, error_message)
    """
    # 1. Ban tekshirish
    if is_banned(user_id):
        ban_info = GLOBAL_DATA.get("bans", {}).get(str(user_id), {})
        reason = ban_info.get("reason", "Ko'rsatilmagan")
        return False, (
            "🚫 <b>Siz bloklangansiz!</b>\n"
            f"Sabab: {reason}\n"
            "Agar xatolik bo'lsa, adminga murojaat qiling."
        )

    # 2. Spam tekshirish
    is_spam, spam_msg = await check_spam(user_id)
    if is_spam:
        await audit_log(user_id, "SPAM_DETECTED", f"Count exceeded {SPAM_LIMIT}")
        return False, spam_msg

    return True, ""


def get_audit_log(limit: int = 50) -> str:
    """Audit logni formatlash"""
    logs = GLOBAL_DATA.get("audit_log", [])
    if not logs:
        return "📭 Audit log bo'sh."

    recent = logs[-limit:]
    recent.reverse()

    text = "📋 <b>Harakatlar Logi</b>\n━━━━━━━━━━━━━━━━━━━━━\n"
    for entry in recent[:20]:
        text += (
            f"⏰ {entry.get('timestamp', '?')}\n"
            f"👤 <code>{entry.get('user_id', '?')}</code>\n"
            f"📌 {entry.get('action', '?')}: {entry.get('details', '')}\n\n"
        )

    return text
