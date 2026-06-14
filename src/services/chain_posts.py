"""
Remind Flow v25.0 — Chain Posts Service
Ketma-ket postlar: biri yuborilgach, keyingisi avtomatik yuboriladi.
Variant A: Vaqt oralig'i bilan | Variant B: Darhol ketma-ket
"""
import logging
from datetime import datetime
from typing import Optional

import pytz

from src.config import TIMEZONE
from src.database import GLOBAL_DATA, DATA_LOCK, save_data

logger = logging.getLogger(__name__)


async def create_chain(user_id: int, posts: list, target: str, delay_minutes: int = 0) -> str:
    """
    Zanjir post yaratish.
    delay_minutes=0 — darhol ketma-ket (Variant B)
    delay_minutes>0 — vaqt oralig'i bilan (Variant A)
    """
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)
    chain_id = f"chain_{int(datetime.now(tz).timestamp())}"

    chain_data = {
        "chain_id": chain_id,
        "target": target,
        "delay_minutes": delay_minutes,
        "posts": [],
        "current_index": 0,
        "status": "pending",  # pending, running, completed, paused
        "created_at": datetime.now(tz).strftime("%Y-%m-%d %H:%M"),
    }

    for i, post in enumerate(posts):
        chain_data["posts"].append({
            "index": i,
            "media_type": post.get("media_type", "text"),
            "file_id": post.get("file_id"),
            "text": post.get("text", ""),
            "buttons": post.get("buttons", []),
            "sent": False,
            "sent_at": None,
        })

    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["chains"]:
            GLOBAL_DATA["chains"][uid] = []
        GLOBAL_DATA["chains"][uid].append(chain_data)

    await save_data()
    return chain_id


async def mark_chain_post_sent(user_id: int, chain_id: str, index: int):
    """Zanjirdagi postni yuborilgan deb belgilash"""
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)

    async with DATA_LOCK:
        chains = GLOBAL_DATA.get("chains", {}).get(uid, [])
        for chain in chains:
            if chain["chain_id"] == chain_id:
                if index < len(chain["posts"]):
                    chain["posts"][index]["sent"] = True
                    chain["posts"][index]["sent_at"] = datetime.now(tz).strftime("%Y-%m-%d %H:%M")
                    chain["current_index"] = index + 1

                    # Hammasi yuborilganmi?
                    if chain["current_index"] >= len(chain["posts"]):
                        chain["status"] = "completed"
                    else:
                        chain["status"] = "running"
                break

    await save_data()


def get_next_chain_post(user_id: int, chain_id: str) -> Optional[dict]:
    """Zanjirdagi navbatdagi postni olish"""
    uid = str(user_id)
    chains = GLOBAL_DATA.get("chains", {}).get(uid, [])

    for chain in chains:
        if chain["chain_id"] == chain_id and chain["status"] in ("pending", "running"):
            idx = chain["current_index"]
            if idx < len(chain["posts"]):
                return {
                    "chain_id": chain_id,
                    "index": idx,
                    "post": chain["posts"][idx],
                    "target": chain["target"],
                    "delay_minutes": chain["delay_minutes"],
                    "total": len(chain["posts"]),
                }
    return None


async def pause_chain(user_id: int, chain_id: str) -> bool:
    """Zanjirni to'xtatish"""
    uid = str(user_id)
    async with DATA_LOCK:
        chains = GLOBAL_DATA.get("chains", {}).get(uid, [])
        for chain in chains:
            if chain["chain_id"] == chain_id:
                chain["status"] = "paused"
                await save_data()
                return True
    return False


async def resume_chain(user_id: int, chain_id: str) -> bool:
    """Zanjirni davom ettirish"""
    uid = str(user_id)
    async with DATA_LOCK:
        chains = GLOBAL_DATA.get("chains", {}).get(uid, [])
        for chain in chains:
            if chain["chain_id"] == chain_id and chain["status"] == "paused":
                chain["status"] = "running"
                await save_data()
                return True
    return False


def list_chains(user_id: int) -> str:
    """Foydalanuvchi zanjirlarini ro'yxatlash"""
    uid = str(user_id)
    chains = GLOBAL_DATA.get("chains", {}).get(uid, [])

    if not chains:
        return "📭 Hozircha zanjir postlar yo'q."

    status_icons = {
        "pending": "⏳",
        "running": "▶️",
        "completed": "✅",
        "paused": "⏸",
    }

    text = "🔗 <b>Zanjir Postlaringiz:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"
    for c in chains[-10:]:
        icon = status_icons.get(c["status"], "❓")
        sent = sum(1 for p in c["posts"] if p["sent"])
        total = len(c["posts"])
        delay_text = f"har {c['delay_minutes']} daqiqa" if c["delay_minutes"] > 0 else "darhol"
        text += (
            f"{icon} <code>{c['chain_id']}</code>\n"
            f"   📨 {sent}/{total} yuborildi | ⏱ {delay_text}\n"
            f"   🎯 {c['target']}\n\n"
        )

    return text
