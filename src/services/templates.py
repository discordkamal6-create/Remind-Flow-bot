"""
Remind Flow v25.0 — Post Templates Service
Tez-tez ishlatilgan postlarni shablon sifatida saqlash.
"""
import logging
from datetime import datetime

import pytz

from src.config import TIMEZONE, TARIFFS
from src.database import GLOBAL_DATA, DATA_LOCK, save_data, get_user_tariff

logger = logging.getLogger(__name__)


async def save_template(user_id: int, name: str, content: dict) -> tuple[bool, str]:
    """Yangi shablon saqlash"""
    uid = str(user_id)
    tariff = get_user_tariff(user_id)
    tariff_config = TARIFFS.get(tariff, TARIFFS["free"])
    max_templates = tariff_config.get("templates", 2)

    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["templates"]:
            GLOBAL_DATA["templates"][uid] = []

        current_count = len(GLOBAL_DATA["templates"][uid])
        if max_templates != -1 and current_count >= max_templates:
            return False, (
                f"❌ Shablon limiti tugadi ({current_count}/{max_templates}).\n"
                f"💎 Ko'proq shablon uchun tarifni oshiring."
            )

        template = {
            "id": f"tpl_{int(datetime.now(pytz.timezone(TIMEZONE)).timestamp())}",
            "name": name,
            "media_type": content.get("media_type", "text"),
            "file_id": content.get("file_id"),
            "text": content.get("text", ""),
            "buttons": content.get("buttons", []),
            "created_at": datetime.now(pytz.timezone(TIMEZONE)).strftime("%Y-%m-%d %H:%M"),
        }
        GLOBAL_DATA["templates"][uid].append(template)

    await save_data()
    return True, f"✅ Shablon «{name}» saqlandi!"


async def delete_template(user_id: int, template_id: str) -> tuple[bool, str]:
    """Shablonni o'chirish"""
    uid = str(user_id)

    async with DATA_LOCK:
        templates = GLOBAL_DATA.get("templates", {}).get(uid, [])
        new_list = [t for t in templates if t["id"] != template_id]

        if len(new_list) == len(templates):
            return False, "❌ Bunday shablon topilmadi."

        GLOBAL_DATA["templates"][uid] = new_list

    await save_data()
    return True, "✅ Shablon o'chirildi."


def get_template(user_id: int, template_id: str) -> dict | None:
    """Shablonni olish"""
    uid = str(user_id)
    templates = GLOBAL_DATA.get("templates", {}).get(uid, [])
    for t in templates:
        if t["id"] == template_id:
            return t
    return None


def list_templates(user_id: int) -> str:
    """Foydalanuvchi shablonlarini ro'yxatlash"""
    uid = str(user_id)
    templates = GLOBAL_DATA.get("templates", {}).get(uid, [])

    if not templates:
        return "📭 Hozircha shablonlar yo'q.\n📋 Shablon saqlash uchun: /save_template"

    tariff = get_user_tariff(user_id)
    tariff_config = TARIFFS.get(tariff, TARIFFS["free"])
    max_tpl = tariff_config.get("templates", 2)
    limit_str = "♾" if max_tpl == -1 else str(max_tpl)

    text = (
        f"📋 <b>Shablonlaringiz</b> ({len(templates)}/{limit_str})\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
    )
    for t in templates:
        preview = (t.get("text") or "")[:30]
        media_icon = {"photo": "📸", "video": "🎬", "text": "📝"}.get(t["media_type"], "📝")
        text += f"{media_icon} <b>{t['name']}</b> — {preview}...\n   ID: <code>{t['id']}</code>\n\n"

    return text
