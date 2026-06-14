"""
Remind Flow v25.0 — Payment Integration Service
Variant A: Payme/Click (O'zbekiston) | Variant B: Stripe (Xalqaro)
"""
import logging
import hashlib
import time
from datetime import datetime, timedelta
from typing import Optional

import pytz

from src.config import (
    TIMEZONE, TARIFFS,
    PAYME_MERCHANT_ID, PAYME_SECRET_KEY,
    CLICK_MERCHANT_ID, CLICK_SECRET_KEY,
    STRIPE_SECRET_KEY,
)
from src.database import GLOBAL_DATA, DATA_LOCK, save_data, audit_log

logger = logging.getLogger(__name__)


# ==========================================
# 💳 TO'LOV YARATISH
# ==========================================
async def create_payment(
    user_id: int,
    tariff: str,
    period: str = "monthly",  # "monthly" yoki "yearly"
    method: str = "payme",  # "payme", "click", "stripe"
) -> tuple[bool, str]:
    """
    To'lov linki yaratish.
    Returns: (success, payment_url_or_error)
    """
    uid = str(user_id)
    tariff_config = TARIFFS.get(tariff)
    if not tariff_config:
        return False, "❌ Noto'g'ri tarif."

    # Narx
    if period == "yearly":
        amount = tariff_config["price_yearly"]
    else:
        amount = tariff_config["price_monthly"]

    if amount <= 0:
        return False, "❌ Bepul tarif uchun to'lov kerak emas."

    order_id = f"order_{uid}_{int(time.time())}"

    # ==========================================
    # PAYME
    # ==========================================
    if method == "payme":
        if not PAYME_MERCHANT_ID:
            return False, "❌ Payme sozlanmagan. Admin bilan bog'laning."

        # Payme checkout URL generatsiyasi
        import base64
        params = f"m={PAYME_MERCHANT_ID};ac.order_id={order_id};a={amount * 100}"
        encoded = base64.b64encode(params.encode()).decode()
        payment_url = f"https://checkout.paycom.uz/{encoded}"

        await _save_pending_payment(uid, order_id, tariff, period, amount, method)
        return True, payment_url

    # ==========================================
    # CLICK
    # ==========================================
    elif method == "click":
        if not CLICK_MERCHANT_ID:
            return False, "❌ Click sozlanmagan. Admin bilan bog'laning."

        payment_url = (
            f"https://my.click.uz/services/pay?"
            f"service_id={CLICK_MERCHANT_ID}"
            f"&merchant_id={CLICK_MERCHANT_ID}"
            f"&amount={amount}"
            f"&transaction_param={order_id}"
        )

        await _save_pending_payment(uid, order_id, tariff, period, amount, method)
        return True, payment_url

    # ==========================================
    # STRIPE
    # ==========================================
    elif method == "stripe":
        if not STRIPE_SECRET_KEY:
            return False, "❌ Stripe sozlanmagan. Admin bilan bog'laning."

        try:
            import stripe
            stripe.api_key = STRIPE_SECRET_KEY

            session = stripe.checkout.Session.create(
                payment_method_types=["card"],
                line_items=[{
                    "price_data": {
                        "currency": "uzs",
                        "unit_amount": amount * 100,  # tiyin
                        "product_data": {
                            "name": f"Remind Flow — {tariff_config['name']} ({period})",
                        },
                    },
                    "quantity": 1,
                }],
                mode="payment",
                metadata={"user_id": uid, "order_id": order_id, "tariff": tariff, "period": period},
                success_url="https://t.me/your_bot?start=payment_success",
                cancel_url="https://t.me/your_bot?start=payment_cancel",
            )

            await _save_pending_payment(uid, order_id, tariff, period, amount, method)
            return True, session.url

        except ImportError:
            return False, "❌ Stripe kutubxonasi o'rnatilmagan. pip install stripe"
        except Exception as e:
            logger.error(f"Stripe xatolik: {e}")
            return False, f"❌ Stripe xatolik: {e}"

    return False, "❌ Noma'lum to'lov usuli."


async def _save_pending_payment(uid: str, order_id: str, tariff: str, period: str, amount: int, method: str):
    """Kutilayotgan to'lovni saqlash"""
    tz = pytz.timezone(TIMEZONE)
    async with DATA_LOCK:
        if "payments" not in GLOBAL_DATA:
            GLOBAL_DATA["payments"] = {}
        GLOBAL_DATA["payments"][order_id] = {
            "user_id": uid,
            "tariff": tariff,
            "period": period,
            "amount": amount,
            "method": method,
            "status": "pending",
            "created_at": datetime.now(tz).strftime("%Y-%m-%d %H:%M"),
        }
    await save_data()


async def confirm_payment(order_id: str) -> tuple[bool, str]:
    """To'lovni tasdiqlash va premium berish"""
    async with DATA_LOCK:
        payments = GLOBAL_DATA.get("payments", {})
        payment = payments.get(order_id)
        if not payment:
            return False, "❌ To'lov topilmadi."
        if payment["status"] == "confirmed":
            return False, "⚠️ Bu to'lov allaqachon tasdiqlangan."

        uid = payment["user_id"]
        tariff = payment["tariff"]
        period = payment["period"]

        # Muddat hisoblash
        days = 30 if period == "monthly" else 365
        tz = pytz.timezone(TIMEZONE)
        expire_dt = datetime.now(tz) + timedelta(days=days)

        # Premium berish
        if uid in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][uid]["is_premium"] = True
            GLOBAL_DATA["users"][uid]["tariff"] = tariff
            GLOBAL_DATA["users"][uid]["premium_until"] = expire_dt.strftime("%Y-%m-%d %H:%M")

        payment["status"] = "confirmed"
        payment["confirmed_at"] = datetime.now(tz).strftime("%Y-%m-%d %H:%M")

    await save_data()
    await audit_log(int(uid), "PAYMENT_CONFIRMED", f"Order: {order_id}, Tariff: {tariff}")
    return True, f"✅ To'lov tasdiqlandi! {tariff} tarifi {days} kunga berildi."


def format_tariffs_message() -> str:
    """Tariflar xabarini formatlash"""
    text = "💎 <b>Tariflar</b>\n━━━━━━━━━━━━━━━━━━━━━\n\n"

    for key, t in TARIFFS.items():
        if key == "free":
            continue
        posts = "♾" if t["max_posts"] == -1 else str(t["max_posts"])
        channels = "♾" if t["max_channels"] == -1 else str(t["max_channels"])
        templates = "♾" if t["templates"] == -1 else str(t["templates"])

        text += (
            f"{t['name']}\n"
            f"  📝 Postlar: {posts} | 📡 Kanallar: {channels}\n"
            f"  📋 Shablonlar: {templates}\n"
            f"  🔬 A/B test: {'✅' if t['ab_test'] else '❌'}\n"
            f"  🔗 Zanjir: {'✅' if t['chain_posts'] else '❌'}\n"
            f"  💰 Oylik: {t['price_monthly']:,} so'm\n"
            f"  💰 Yillik: {t['price_yearly']:,} so'm (tejamkor!)\n\n"
        )

    text += "━━━━━━━━━━━━━━━━━━━━━\n💳 To'lov: Payme / Click / Stripe"
    return text
