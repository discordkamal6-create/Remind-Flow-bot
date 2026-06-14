"""
Remind Flow v25.0 — Multi-Channel Posting Service
Bitta post bir vaqtda bir nechta kanalga yuborish.
Variant A: Bir xil post — barcha kanallarga
Variant B: Har kanalga alohida sozlash
"""
import logging
from datetime import datetime
from typing import Optional

import pytz

from src.config import TIMEZONE, TARIFFS
from src.database import GLOBAL_DATA, DATA_LOCK, save_data, get_user_tariff

logger = logging.getLogger(__name__)


def get_max_channels(user_id: int) -> int:
    """Foydalanuvchi nechta kanalga post yuborishi mumkinligini aniqlash"""
    tariff = get_user_tariff(user_id)
    config = TARIFFS.get(tariff, TARIFFS["free"])
    return config.get("max_channels", 1)


async def send_to_multiple_channels(bot, post_data: dict, channels: list) -> dict:
    """
    Bitta postni bir nechta kanalga yuborish.
    Returns: {"success": [...], "failed": [...]}
    """
    results = {"success": [], "failed": []}

    for channel in channels:
        try:
            reply_markup = None
            if post_data.get("buttons"):
                from telegram import InlineKeyboardButton, InlineKeyboardMarkup
                reply_markup = InlineKeyboardMarkup(
                    [[InlineKeyboardButton(b["text"], url=b["url"])] for b in post_data["buttons"]]
                )

            m_type = post_data.get("media_type", "text")
            text = post_data.get("text", "")
            f_id = post_data.get("file_id")

            if m_type == "photo" and f_id:
                await bot.send_photo(
                    chat_id=channel, photo=f_id, caption=text,
                    reply_markup=reply_markup, parse_mode="HTML"
                )
            elif m_type == "video" and f_id:
                await bot.send_video(
                    chat_id=channel, video=f_id, caption=text,
                    reply_markup=reply_markup, parse_mode="HTML"
                )
            else:
                await bot.send_message(
                    chat_id=channel, text=text,
                    reply_markup=reply_markup, parse_mode="HTML"
                )

            results["success"].append(channel)

        except Exception as e:
            logger.error(f"Kanalga yuborishda xatolik ({channel}): {e}")
            results["failed"].append({"channel": channel, "error": str(e)})

    return results


def format_multi_channel_result(results: dict) -> str:
    """Ko'p kanalga yuborish natijasini formatlash"""
    text = "📡 <b>Ko'p kanalga yuborish natijalari:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"

    if results["success"]:
        text += f"✅ Muvaffaqiyatli: <b>{len(results['success'])}</b> ta kanal\n"
        for ch in results["success"]:
            text += f"   • {ch}\n"

    if results["failed"]:
        text += f"\n❌ Xatolik: <b>{len(results['failed'])}</b> ta kanal\n"
        for fail in results["failed"]:
            text += f"   • {fail['channel']}: {fail['error'][:50]}\n"

    return text
