"""
Remind Flow v25.0 — Onboarding & Engagement
Yangi foydalanuvchi uchun qadamba-qadam yo'llanma.
"""
import logging
from src.database import GLOBAL_DATA, DATA_LOCK, save_data

logger = logging.getLogger(__name__)


ONBOARDING_STEPS = [
    {
        "step": 1,
        "title": "👋 Xush kelibsiz!",
        "text": (
            "🤖 <b>Remind Flow</b> — Telegram kanal/guruhlar uchun avtomatik post rejalashtirish boti.\n\n"
            "Bu bot orqali siz:\n"
            "• ⏰ Postlarni belgilangan vaqtda yuborasiz\n"
            "• 🔄 Takrorlanuvchi kontentni avtomatlashtrasiz\n"
            "• 📊 Statistikani kuzatasiz\n"
            "• 🔗 Zanjir postlar yaratasiz\n\n"
            "Keyingi qadam uchun tugmani bosing 👇"
        ),
        "button": "Davom ➡️",
    },
    {
        "step": 2,
        "title": "📝 Birinchi Post",
        "text": (
            "<b>Post yaratish juda oson:</b>\n\n"
            "1️⃣ 📝 Yangi Post tugmasini bosing\n"
            "2️⃣ Rasm/video yuboring (yoki /skip)\n"
            "3️⃣ Matn yozing\n"
            "4️⃣ Tugma qo'shing (ixtiyoriy)\n"
            "5️⃣ Vaqt va kanalini tanlang\n\n"
            "🎯 Hammasi 1 daqiqada tayyor!"
        ),
        "button": "Tushundim ➡️",
    },
    {
        "step": 3,
        "title": "💎 Tariflar",
        "text": (
            "<b>Bepul rejada:</b>\n"
            "• 3 ta faol post\n"
            "• 1 ta kanal\n"
            "• 2 ta shablon\n\n"
            "<b>Premium rejada:</b>\n"
            "• Cheksiz postlar\n"
            "• Ko'p kanal\n"
            "• A/B test, zanjir post\n"
            "• Backup, statistika\n\n"
            "💳 Tariflar tugmasi orqali batafsil ko'ring!"
        ),
        "button": "Tayyor! ✅",
    },
]


def get_onboarding_step(user_id: int) -> dict | None:
    """Foydalanuvchi uchun keyingi onboarding qadamini olish"""
    uid = str(user_id)
    user = GLOBAL_DATA.get("users", {}).get(uid, {})

    if user.get("onboarding_done"):
        return None

    current_step = user.get("onboarding_step", 0)
    if current_step >= len(ONBOARDING_STEPS):
        return None

    return ONBOARDING_STEPS[current_step]


async def advance_onboarding(user_id: int) -> dict | None:
    """Onboardingda keyingi qadamga o'tish"""
    uid = str(user_id)

    async with DATA_LOCK:
        user = GLOBAL_DATA.get("users", {}).get(uid)
        if not user:
            return None

        current = user.get("onboarding_step", 0)
        next_step = current + 1

        if next_step >= len(ONBOARDING_STEPS):
            user["onboarding_done"] = True
            user["onboarding_step"] = next_step
            await save_data()
            return None

        user["onboarding_step"] = next_step

    await save_data()
    return ONBOARDING_STEPS[next_step]


async def reset_onboarding(user_id: int):
    """Onboardingni qayta boshlash"""
    uid = str(user_id)
    async with DATA_LOCK:
        user = GLOBAL_DATA.get("users", {}).get(uid)
        if user:
            user["onboarding_done"] = False
            user["onboarding_step"] = 0
    await save_data()
