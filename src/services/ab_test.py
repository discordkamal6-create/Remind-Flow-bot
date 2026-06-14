"""
Remind Flow v25.0 — A/B Testing Service
Bir postning 2 versiyasini yaratib, qaysi biri yaxshiroq ishlashini tekshirish.
"""
import logging
import random
from datetime import datetime
from typing import Optional

import pytz

from src.config import TIMEZONE
from src.database import GLOBAL_DATA, DATA_LOCK, save_data

logger = logging.getLogger(__name__)


async def create_ab_test(
    user_id: int,
    task_id: str,
    variant_a: dict,
    variant_b: dict,
    target: str,
    metric: str = "views",  # "views" yoki "clicks"
) -> str:
    """A/B test yaratish"""
    uid = str(user_id)
    tz = pytz.timezone(TIMEZONE)
    test_id = f"ab_{int(datetime.now(tz).timestamp())}"

    async with DATA_LOCK:
        if uid not in GLOBAL_DATA["ab_tests"]:
            GLOBAL_DATA["ab_tests"][uid] = []

        GLOBAL_DATA["ab_tests"][uid].append({
            "test_id": test_id,
            "task_id": task_id,
            "target": target,
            "variant_a": {
                "text": variant_a.get("text", ""),
                "media_type": variant_a.get("media_type", "text"),
                "file_id": variant_a.get("file_id"),
                "sent_count": 0,
                "views": 0,
                "clicks": 0,
            },
            "variant_b": {
                "text": variant_b.get("text", ""),
                "media_type": variant_b.get("media_type", "text"),
                "file_id": variant_b.get("file_id"),
                "sent_count": 0,
                "views": 0,
                "clicks": 0,
            },
            "metric": metric,
            "status": "active",
            "winner": None,
            "created_at": datetime.now(tz).strftime("%Y-%m-%d %H:%M"),
        })

    await save_data()
    return test_id


def get_next_variant(user_id: int, test_id: str) -> Optional[dict]:
    """Navbatdagi variantni tanlash (50/50 random)"""
    uid = str(user_id)
    tests = GLOBAL_DATA.get("ab_tests", {}).get(uid, [])

    for test in tests:
        if test["test_id"] == test_id and test["status"] == "active":
            # 50/50 tasodifiy tanlash
            if random.random() < 0.5:
                test["variant_a"]["sent_count"] += 1
                return {"variant": "A", "data": test["variant_a"]}
            else:
                test["variant_b"]["sent_count"] += 1
                return {"variant": "B", "data": test["variant_b"]}

    return None


async def update_ab_metric(user_id: int, test_id: str, variant: str, metric: str, value: int = 1):
    """A/B test metrikasini yangilash"""
    uid = str(user_id)

    async with DATA_LOCK:
        tests = GLOBAL_DATA.get("ab_tests", {}).get(uid, [])
        for test in tests:
            if test["test_id"] == test_id:
                key = f"variant_{variant.lower()}"
                if key in test:
                    test[key][metric] = test[key].get(metric, 0) + value
                break

    await save_data()


async def finish_ab_test(user_id: int, test_id: str) -> Optional[str]:
    """A/B testni yakunlash va g'olibni aniqlash"""
    uid = str(user_id)

    async with DATA_LOCK:
        tests = GLOBAL_DATA.get("ab_tests", {}).get(uid, [])
        for test in tests:
            if test["test_id"] == test_id:
                metric = test["metric"]
                a_score = test["variant_a"].get(metric, 0)
                b_score = test["variant_b"].get(metric, 0)

                if a_score > b_score:
                    winner = "A"
                elif b_score > a_score:
                    winner = "B"
                else:
                    winner = "Teng"

                test["status"] = "completed"
                test["winner"] = winner

                await save_data()
                return winner

    return None


def get_ab_test_results(user_id: int, test_id: str) -> Optional[str]:
    """A/B test natijalarini formatlash"""
    uid = str(user_id)
    tests = GLOBAL_DATA.get("ab_tests", {}).get(uid, [])

    for test in tests:
        if test["test_id"] == test_id:
            a = test["variant_a"]
            b = test["variant_b"]
            metric = test["metric"]
            status = "🟢 Faol" if test["status"] == "active" else "✅ Yakunlangan"
            winner = test.get("winner", "—")

            return (
                f"🔬 <b>A/B Test Natijalari</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"📊 Metrika: <b>{metric}</b>\n"
                f"📌 Status: {status}\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"<b>Variant A:</b>\n"
                f"  📨 Yuborildi: {a['sent_count']}\n"
                f"  👁 Ko'rishlar: {a['views']}\n"
                f"  👆 Bosishlar: {a['clicks']}\n\n"
                f"<b>Variant B:</b>\n"
                f"  📨 Yuborildi: {b['sent_count']}\n"
                f"  👁 Ko'rishlar: {b['views']}\n"
                f"  👆 Bosishlar: {b['clicks']}\n"
                f"━━━━━━━━━━━━━━━━━━━━━\n"
                f"🏆 G'olib: <b>Variant {winner}</b>"
            )

    return None


def list_user_ab_tests(user_id: int) -> str:
    """Foydalanuvchi A/B testlarini ro'yxatlash"""
    uid = str(user_id)
    tests = GLOBAL_DATA.get("ab_tests", {}).get(uid, [])

    if not tests:
        return "📭 Hozircha A/B testlar yo'q."

    text = "🔬 <b>A/B Testlaringiz:</b>\n━━━━━━━━━━━━━━━━━━━━━\n"
    for t in tests[-10:]:  # Oxirgi 10 ta
        status = "🟢" if t["status"] == "active" else "✅"
        winner = f" → G'olib: {t['winner']}" if t.get("winner") else ""
        text += f"{status} <code>{t['test_id']}</code>{winner}\n"

    return text
