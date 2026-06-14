"""
╔══════════════════════════════════════════════════╗
║   Remind Flow Mega Pro v25.0                     ║
║   Full-featured Telegram Post Scheduler          ║
║   Author: @discordkamal6                         ║
╚══════════════════════════════════════════════════╝
"""
import os
import sys
import logging
import asyncio
from datetime import datetime, timedelta

import pytz
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    ConversationHandler, CallbackQueryHandler, filters, ContextTypes
)
from telegram.error import TelegramError

# ==========================================
# 📊 LOGGING
# ==========================================
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# ==========================================
# 📦 IMPORTS
# ==========================================
from src.config import *
from src.database import (
    init_data_file, save_data, register_user, GLOBAL_DATA, DATA_LOCK,
    get_user, get_user_tariff, log_post_sent, audit_log,
    ban_user, unban_user, is_banned,
    create_promo_code, use_promo_code, apply_referral,
)
from src.utils.keyboards import (
    get_main_keyboard, build_days_keyboard, build_permissions_keyboard,
    build_payment_keyboard, build_tariff_keyboard, build_period_keyboard,
    build_backup_keyboard, build_templates_keyboard, build_ab_test_keyboard,
    is_super_admin, is_sub_admin, is_premium, has_permission,
)
from src.services.statistics import format_stats_message, get_global_stats
from src.services.backup import backup_to_telegram, backup_to_google_drive, backup_local, auto_backup_job
from src.services.ab_test import (
    create_ab_test, get_next_variant, update_ab_metric,
    finish_ab_test, get_ab_test_results, list_user_ab_tests
)
from src.services.templates import save_template, delete_template, get_template, list_templates
from src.services.multi_channel import send_to_multiple_channels, get_max_channels, format_multi_channel_result
from src.services.chain_posts import (
    create_chain, mark_chain_post_sent, get_next_chain_post,
    pause_chain, resume_chain, list_chains
)
from src.services.gamification import (
    update_user_rank, add_xp, check_achievements,
    format_achievements, format_user_profile, send_daily_reminders
)
from src.services.security import security_check, generate_2fa_code, verify_2fa_code, get_audit_log
from src.services.payments import create_payment, confirm_payment, format_tariffs_message
from src.services.onboarding import get_onboarding_step, advance_onboarding


# ==========================================
# 🚀 /START
# ==========================================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not update.message:
        return ConversationHandler.END

    user = update.effective_user
    await register_user(user)
    await audit_log(user.id, "START", "Bot ishga tushirildi")

    # Deep link parametrlari
    args = context.args
    if args:
        arg = args[0]
        # Referral
        if arg.startswith("ref_"):
            success, msg = await apply_referral(user.id, arg)
            if success:
                await update.message.reply_text(msg, parse_mode="HTML")

        # Payment callback
        elif arg == "payment_success":
            await update.message.reply_text("✅ To'lov muvaffaqiyatli! Premium faollashtirildi.", parse_mode="HTML")
        elif arg == "payment_cancel":
            await update.message.reply_text("❌ To'lov bekor qilindi.", parse_mode="HTML")

    # Onboarding tekshirish
    uid = str(user.id)
    user_data = GLOBAL_DATA["users"].get(uid, {})
    if not user_data.get("onboarding_done"):
        step = get_onboarding_step(user.id)
        if step:
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(step["button"], callback_data="onboarding_next")]
            ])
            await update.message.reply_text(
                step["text"], parse_mode="HTML", reply_markup=keyboard
            )
            await update.message.reply_text(
                "👇 Menyudan foydalaning:",
                reply_markup=get_main_keyboard(user.id)
            )
            return ConversationHandler.END

    # Oddiy start
    info = GLOBAL_DATA["users"].get(uid, {})
    tariff_name = TARIFFS.get(info.get("tariff", "free"), {}).get("name", "🆓 Bepul")
    rank = info.get("rank", "🌱 Yangi")

    welcome = (
        f"<b>🤖 Remind Flow Mega Pro v25.0</b>\n\n"
        f"👤 <b>{user.first_name}</b>\n"
        f"🆔 <code>{user.id}</code>\n"
        f"💎 Tarif: {tariff_name}\n"
        f"🏅 Unvon: {rank}\n\n"
        f"📝 Post yaratish — <b>📝 Yangi Post</b>\n"
        f"📊 Statistika — <b>📊 Statistika</b>\n"
        f"💎 Premium — <b>💎 Tariflar</b>"
    )
    await update.message.reply_text(
        welcome, parse_mode="HTML",
        reply_markup=get_main_keyboard(user.id)
    )
    return ConversationHandler.END


# ==========================================
# 🛡 MIDDLEWARE — har bir xabar oldidan xavfsizlik
# ==========================================
async def security_middleware(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Har bir handlerda chaqiriladi. False = bloklangan"""
    if not update.effective_user:
        return False
    allowed, msg = await security_check(update.effective_user.id)
    if not allowed:
        if update.message:
            await update.message.reply_text(msg, parse_mode="HTML")
        elif update.callback_query:
            await update.callback_query.answer(msg[:200], show_alert=True)
        return False
    return True


# ==========================================
# 📝 POST YARATISH (FSM)
# ==========================================
async def post_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return ConversationHandler.END
    if not update.effective_user or not update.message:
        return ConversationHandler.END

    user_id = update.effective_user.id
    uid = str(user_id)
    tariff = get_user_tariff(user_id)
    tariff_config = TARIFFS.get(tariff, TARIFFS["free"])
    max_posts = tariff_config["max_posts"]

    user_tasks = GLOBAL_DATA.get("tasks", {}).get(uid, [])
    if max_posts != -1 and len(user_tasks) >= max_posts:
        await update.message.reply_text(
            f"⚠️ <b>Limit!</b> Sizning tarifingizda faqat {max_posts} ta post mumkin.\n"
            f"💎 Ko'proq post uchun tarifni oshiring: /tariffs",
            parse_mode="HTML"
        )
        return ConversationHandler.END

    context.user_data.clear()
    await update.message.reply_text(
        "📸 <b>[1/8] - Media:</b> Rasm yoki Video yuboring.\n"
        "Faqat matn: /skip",
        parse_mode="HTML"
    )
    return WAITING_MEDIA


async def post_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or context.user_data is None:
        return ConversationHandler.END
    if msg.photo:
        context.user_data["media_type"] = "photo"
        context.user_data["file_id"] = msg.photo[-1].file_id
    elif msg.video:
        context.user_data["media_type"] = "video"
        context.user_data["file_id"] = msg.video.file_id
    await msg.reply_text("📝 <b>[2/8] - Matn:</b> Post matni kiriting:", parse_mode="HTML")
    return WAITING_TEXT


async def skip_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["media_type"] = "text"
    context.user_data["file_id"] = None
    await update.message.reply_text("📝 <b>[2/8] - Matn:</b> Post matni kiriting:", parse_mode="HTML")
    return WAITING_TEXT


async def post_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["post_text"] = update.message.text
    await update.message.reply_text(
        "🔗 <b>[3/8] - Tugmalar:</b>\n"
        "Format: <code>Nomi - https://link.com</code>\n"
        "Kerak emas: /skip",
        parse_mode="HTML"
    )
    return WAITING_BUTTONS


async def post_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    text = update.message.text.strip()
    buttons = []
    try:
        for line in text.split("\n"):
            if "-" in line:
                parts = line.split("-", 1)
                btn_name = parts[0].strip()
                url = parts[1].strip()
                if not url.startswith(("http://", "https://")):
                    url = "https://" + url
                buttons.append({"text": btn_name, "url": url})
        context.user_data["buttons"] = buttons
    except Exception:
        await update.message.reply_text("❌ Noto'g'ri format. Qayta yuboring yoki /skip:")
        return WAITING_BUTTONS
    return await _ask_time(update)


async def skip_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    context.user_data["buttons"] = []
    return await _ask_time(update)


async def _ask_time(update: Update):
    await update.message.reply_text(
        "🕒 <b>[4/8] - Vaqt:</b> Birinchi yuborish vaqti?\n"
        "Format: <code>KK.OO.YYYY SS:MM</code>\n"
        "Masalan: <code>15.06.2026 14:30</code>",
        parse_mode="HTML"
    )
    return WAITING_TIME


async def post_time(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    time_str = update.message.text.strip()
    try:
        tz = pytz.timezone(TIMEZONE)
        naive_dt = datetime.strptime(time_str, "%d.%m.%Y %H:%M")
        localized_dt = tz.localize(naive_dt)
        if localized_dt <= datetime.now(tz):
            await update.message.reply_text("⏰ Faqat kelajak vaqtini yozing:", parse_mode="HTML")
            return WAITING_TIME
        context.user_data["post_time"] = localized_dt
    except ValueError:
        await update.message.reply_text("❌ Noto'g'ri format. Namuna: <code>15.06.2026 14:30</code>", parse_mode="HTML")
        return WAITING_TIME

    await update.message.reply_text(
        "🔄 <b>[5/8] - Interval:</b> Har necha daqiqada takrorlansin?\n"
        "Bir marta: <code>0</code>",
        parse_mode="HTML"
    )
    return WAITING_INTERVAL


async def post_interval(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    try:
        context.user_data["interval"] = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ Faqat son kiriting:")
        return WAITING_INTERVAL

    context.user_data["selected_days"] = []
    await update.message.reply_text(
        "📅 <b>[6/8] - Kunlar:</b> Qaysi kunlarda?",
        parse_mode="HTML",
        reply_markup=build_days_keyboard([])
    )
    return WAITING_DAYS


async def handle_day_selection(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    selected_days = context.user_data.get("selected_days", [])
    if query.data.startswith("day_"):
        day_num = query.data.split("_")[1]
        if day_num in selected_days:
            selected_days.remove(day_num)
        else:
            selected_days.append(day_num)
        context.user_data["selected_days"] = selected_days
        await query.edit_message_reply_markup(reply_markup=build_days_keyboard(selected_days))
        return WAITING_DAYS

    elif query.data == "days_done":
        if query.message:
            try:
                await query.message.delete()
            except Exception:
                pass
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="🗑 <b>[7/8] - Avto-o'chirish:</b> Post necha daqiqadan so'ng o'chirilsin?\n"
                 "O'chirilmasin: <code>0</code>",
            parse_mode="HTML"
        )
        return WAITING_AUTODELETE


async def post_autodelete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    try:
        context.user_data["autodelete"] = int(update.message.text.strip())
    except ValueError:
        await update.message.reply_text("❌ Faqat raqam:")
        return WAITING_AUTODELETE

    # Ko'p kanal imkoniyati
    max_ch = get_max_channels(update.effective_user.id)
    if max_ch > 1:
        await update.message.reply_text(
            f"📡 <b>[8/8] - Kanallar:</b> Maqsadli kanal(lar)ni kiriting.\n"
            f"Ko'p kanal uchun har birini yangi qatordan yozing (max: {max_ch}):\n"
            f"Masalan:\n<code>@kanal1\n@kanal2</code>",
            parse_mode="HTML"
        )
    else:
        await update.message.reply_text(
            "📡 <b>[8/8] - Kanal:</b> Maqsadli kanal ID yoki username (@kanal):",
            parse_mode="HTML"
        )
    return WAITING_CHANNEL


async def post_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user or context.user_data is None:
        return ConversationHandler.END

    text = update.message.text.strip()
    channels = [ch.strip() for ch in text.split("\n") if ch.strip()]
    user_id = update.effective_user.id
    uid = str(user_id)

    max_ch = get_max_channels(user_id)
    if max_ch != -1 and len(channels) > max_ch:
        await update.message.reply_text(
            f"⚠️ Sizning tarifingizda max {max_ch} ta kanal. Qisqartiring:",
            parse_mode="HTML"
        )
        return WAITING_CHANNEL

    # Birinchi kanalni tekshirish
    target_chat = channels[0]
    try:
        member = await context.bot.get_chat_member(chat_id=target_chat, user_id=context.bot.id)
        can_post = getattr(member, 'can_post_messages', False)
        if getattr(member, 'status', '') in ['creator', 'administrator']:
            can_post = True
        if not can_post and target_chat.startswith("@"):
            await update.message.reply_text("⚠️ Bot kanalda admin emas. Admin qilib qayta urinib ko'ring:")
            return WAITING_CHANNEL
    except TelegramError:
        await update.message.reply_text("❌ Kanal topilmadi yoki bot qo'shilmagan. Qayta tekshiring:")
        return WAITING_CHANNEL
    except Exception:
        await update.message.reply_text("❌ Tizim xatosi. Kanal nomini tekshiring:")
        return WAITING_CHANNEL

    # Vazifa yaratish
    task_id = f"task_{int(datetime.now().timestamp())}"
    task_dict = {
        "id": task_id,
        "media_type": context.user_data["media_type"],
        "file_id": context.user_data.get("file_id"),
        "text": context.user_data["post_text"],
        "buttons": context.user_data["buttons"],
        "time": context.user_data["post_time"].strftime("%d.%m.%Y %H:%M"),
        "interval": context.user_data["interval"],
        "days": context.user_data["selected_days"],
        "autodelete": context.user_data["autodelete"],
        "target": target_chat,
        "channels": channels,  # Ko'p kanal
        "user_id": uid,
    }

    async with DATA_LOCK:
        GLOBAL_DATA["tasks"].setdefault(uid, []).append(task_dict)
    await save_data()
    await audit_log(user_id, "POST_CREATED", f"Task: {task_id}, Target: {target_chat}")

    # Job Queue
    tz = pytz.timezone(TIMEZONE)
    delay = (context.user_data["post_time"] - datetime.now(tz)).total_seconds()
    interval = task_dict["interval"]

    job_kwargs = {
        "callback": send_scheduled_message,
        "chat_id": update.effective_chat.id,
        "name": task_id,
        "data": task_dict,
    }
    if interval > 0:
        context.application.job_queue.run_repeating(interval=interval * 60, first=delay, **job_kwargs)
    else:
        context.application.job_queue.run_once(when=delay, **job_kwargs)

    # XP va achievement
    await add_xp(user_id, 5)
    new_rank = await update_user_rank(user_id)
    achievements = await check_achievements(user_id)

    result_text = "🎉 <b>Post muvaffaqiyatli rejalashtirildi!</b>"
    if len(channels) > 1:
        result_text += f"\n📡 Kanallar: {len(channels)} ta"
    if new_rank:
        result_text += f"\n\n🏅 Yangi unvon: <b>{new_rank}</b>"
    if achievements:
        result_text += f"\n🏆 Yangi yutuq: {', '.join(achievements)}"

    await update.message.reply_text(
        result_text, parse_mode="HTML",
        reply_markup=get_main_keyboard(user_id)
    )
    return ConversationHandler.END


# ==========================================
# ⏰ SCHEDULED SENDER
# ==========================================
async def send_scheduled_message(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    if not job or not job.data:
        return
    task_data = job.data
    tz = pytz.timezone(TIMEZONE)

    # Kun tekshirish
    if task_data.get("days") and str(datetime.now(tz).weekday()) not in task_data["days"]:
        return

    reply_markup = None
    if task_data.get("buttons"):
        reply_markup = InlineKeyboardMarkup(
            [[InlineKeyboardButton(b["text"], url=b["url"])] for b in task_data["buttons"]]
        )

    channels = task_data.get("channels", [task_data.get("target", "")])

    for target in channels:
        if not target:
            continue
        try:
            m_type = task_data.get("media_type")
            f_id = task_data.get("file_id")
            caption = task_data.get("text")

            if m_type == "photo" and f_id:
                sent_msg = await context.bot.send_photo(
                    chat_id=target, photo=f_id, caption=caption,
                    reply_markup=reply_markup, parse_mode="HTML"
                )
            elif m_type == "video" and f_id:
                sent_msg = await context.bot.send_video(
                    chat_id=target, video=f_id, caption=caption,
                    reply_markup=reply_markup, parse_mode="HTML"
                )
            else:
                sent_msg = await context.bot.send_message(
                    chat_id=target, text=caption,
                    reply_markup=reply_markup, parse_mode="HTML"
                )

            # Avto-o'chirish
            if sent_msg and task_data.get("autodelete", 0) > 0:
                context.application.job_queue.run_once(
                    _delete_msg_job, when=task_data["autodelete"] * 60,
                    data={"target": target, "message_id": sent_msg.message_id}
                )

            # Statistika
            user_id = int(task_data.get("user_id", 0))
            if user_id:
                await log_post_sent(user_id, task_data["id"], target)

        except Exception as e:
            logger.error(f"Yuborishda xatolik ({target}): {e}")


async def _delete_msg_job(context: ContextTypes.DEFAULT_TYPE):
    job = context.job
    try:
        await context.bot.delete_message(
            chat_id=job.data["target"],
            message_id=job.data["message_id"]
        )
    except Exception:
        pass


# ==========================================
# 📊 STATISTIKA
# ==========================================
async def stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return

    user_id = update.effective_user.id
    tariff = get_user_tariff(user_id)
    tariff_config = TARIFFS.get(tariff, TARIFFS["free"])

    if not tariff_config.get("statistics") and not is_super_admin(user_id):
        await update.message.reply_text(
            "📊 Statistika faqat Silver+ tarifda mavjud.\n💎 /tariffs — tarifni oshiring.",
            parse_mode="HTML"
        )
        return

    text = format_stats_message(user_id)
    await update.message.reply_text(text, parse_mode="HTML")


# ==========================================
# 👤 PROFIL
# ==========================================
async def profile_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    text = format_user_profile(update.effective_user.id)
    await update.message.reply_text(text, parse_mode="HTML")


# ==========================================
# 💎 TARIFLAR
# ==========================================
async def tariffs_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message:
        return
    text = format_tariffs_message()
    await update.message.reply_text(text, parse_mode="HTML", reply_markup=build_tariff_keyboard())


async def handle_tariff_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    await query.answer()

    if query.data.startswith("tariff_"):
        tariff = query.data.replace("tariff_", "")
        if tariff == "yearly":
            await query.edit_message_text(
                format_tariffs_message() + "\n\n<i>Yillik reja tanlang:</i>",
                parse_mode="HTML", reply_markup=build_tariff_keyboard()
            )
        else:
            await query.edit_message_text(
                f"📅 <b>Davrni tanlang:</b>", parse_mode="HTML",
                reply_markup=build_period_keyboard(tariff)
            )

    elif query.data.startswith("period_"):
        parts = query.data.replace("period_", "").split("_", 1)
        period = parts[0]
        tariff = parts[1] if len(parts) > 1 else "silver"
        await query.edit_message_text(
            "💳 <b>To'lov usulini tanlang:</b>", parse_mode="HTML",
            reply_markup=build_payment_keyboard(f"{period}_{tariff}")
        )

    elif query.data.startswith("pay_"):
        if query.data == "pay_back":
            await query.edit_message_text(
                format_tariffs_message(), parse_mode="HTML",
                reply_markup=build_tariff_keyboard()
            )
            return

        parts = query.data.replace("pay_", "").split("_")
        method = parts[0]
        rest = "_".join(parts[1:])
        # rest = "monthly_silver" yoki "yearly_gold"
        period_parts = rest.split("_", 1)
        period = period_parts[0] if period_parts else "monthly"
        tariff = period_parts[1] if len(period_parts) > 1 else "silver"

        success, url_or_err = await create_payment(
            update.effective_user.id, tariff, period, method
        )
        if success:
            await query.edit_message_text(
                f"💳 <b>To'lov havolasi tayyor!</b>\n\n"
                f"👇 Quyidagi havola orqali to'lang:\n{url_or_err}\n\n"
                f"<i>To'lovdan so'ng avtomatik faollashadi.</i>",
                parse_mode="HTML"
            )
        else:
            await query.edit_message_text(url_or_err, parse_mode="HTML")


# ==========================================
# 📋 SHABLONLAR
# ==========================================
async def templates_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    text = list_templates(update.effective_user.id)
    await update.message.reply_text(
        text, parse_mode="HTML",
        reply_markup=build_templates_keyboard(update.effective_user.id)
    )


# ==========================================
# 🗂 VAZIFALAR BOSHQARUVI
# ==========================================
async def tasks_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    uid = str(update.effective_user.id)
    user_tasks = GLOBAL_DATA.get("tasks", {}).get(uid, [])

    if not user_tasks:
        await update.message.reply_text("📭 Faol vazifalar yo'q.")
        return

    keyboard = []
    for t in user_tasks:
        display = (t.get("text") or "")[:20] or "📸 Media"
        target = t.get("target", "?")
        keyboard.append([InlineKeyboardButton(
            f"🗑 {display} → {target}",
            callback_data=f"del_{t['id']}"
        )])

    await update.message.reply_text(
        f"📋 <b>Faol vazifalaringiz:</b> {len(user_tasks)} ta\n\nO'chirish uchun tanlang:",
        parse_mode="HTML",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def handle_task_deletion(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not update.effective_user:
        return
    await query.answer()
    task_id = query.data.replace("del_", "")
    uid = str(update.effective_user.id)

    async with DATA_LOCK:
        if uid in GLOBAL_DATA.get("tasks", {}):
            try:
                jobs = context.application.job_queue.get_jobs_by_name(task_id)
                for job in jobs:
                    job.schedule_removal()
            except Exception:
                pass
            GLOBAL_DATA["tasks"][uid] = [
                t for t in GLOBAL_DATA["tasks"][uid] if t.get("id") != task_id
            ]
    await save_data()
    await audit_log(update.effective_user.id, "TASK_DELETED", task_id)
    await query.edit_message_text("✅ Vazifa o'chirildi.")


# ==========================================
# 🔗 ZANJIR POST
# ==========================================
async def chain_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    text = list_chains(update.effective_user.id)
    await update.message.reply_text(text, parse_mode="HTML")


# ==========================================
# 💾 BACKUP
# ==========================================
async def backup_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Faqat Bosh Admin uchun!")
        return
    await update.message.reply_text(
        "💾 <b>Backup usulini tanlang:</b>",
        parse_mode="HTML", reply_markup=build_backup_keyboard()
    )


async def handle_backup_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not update.effective_user:
        return
    await query.answer()

    if not is_super_admin(update.effective_user.id):
        await query.answer("❌ Ruxsat yo'q!", show_alert=True)
        return

    if query.data == "backup_telegram":
        success, msg = await backup_to_telegram(context.bot)
        await query.edit_message_text(msg, parse_mode="HTML")
    elif query.data == "backup_gdrive":
        success, msg = await backup_to_google_drive()
        await query.edit_message_text(msg, parse_mode="HTML")
    elif query.data == "backup_local":
        success, msg = await backup_local()
        await query.edit_message_text(msg, parse_mode="HTML")
    elif query.data == "backup_auto":
        await query.edit_message_text(
            "⏰ Avto-backup har 6 soatda ishlaydi.\n"
            "Sozlash uchun .env faylda TELEGRAM_BACKUP_CHAT_ID belgilang.",
            parse_mode="HTML"
        )


# ==========================================
# 📋 AUDIT LOG
# ==========================================
async def audit_log_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Faqat Bosh Admin!")
        return
    text = get_audit_log(30)
    await update.message.reply_text(text, parse_mode="HTML")


# ==========================================
# 👑 ADMIN PANEL
# ==========================================
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    user_id = update.effective_user.id

    if not is_super_admin(user_id) and not is_sub_admin(user_id):
        await update.message.reply_text("❌ Faqat adminlar uchun!")
        return

    if is_super_admin(user_id):
        text = get_global_stats()
        text += (
            f"\n\n<b>Admin buyruqlar:</b>\n"
            f"• <code>/grant [id] [kun]</code> — Premium\n"
            f"• <code>/revoke [id]</code> — Premium olish\n"
            f"• <code>/addadmin [id]</code> — Admin qo'shish\n"
            f"• <code>/removeadmin [id]</code> — Admin olish\n"
            f"• <code>/ban [id] [soniya] [sabab]</code>\n"
            f"• <code>/unban [id]</code>\n"
            f"• <code>/promo [kod] [tarif] [kun] [limit]</code>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📢 Reklama", callback_data="admin_broadcast")],
            [InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="admin_view_users")],
        ])
    else:
        uid = str(user_id)
        perms = GLOBAL_DATA.get("admins", {}).get(uid, {}).get("permissions", [])
        perm_text = "\n".join([f"• {PERMISSION_LABELS.get(p, p)}" for p in perms]) or "• Yo'q"
        text = f"⚙️ <b>Admin Panel</b>\n\n<b>Ruxsatlaringiz:</b>\n{perm_text}"
        buttons = []
        if "broadcast" in perms:
            buttons.append([InlineKeyboardButton("📢 Reklama", callback_data="admin_broadcast")])
        if "view_users" in perms:
            buttons.append([InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="admin_view_users")])
        keyboard = InlineKeyboardMarkup(buttons) if buttons else None

    await update.message.reply_text(text, parse_mode="HTML", reply_markup=keyboard)


async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return ConversationHandler.END
    await query.answer()
    user_id = update.effective_user.id

    if query.data == "admin_broadcast":
        if not is_super_admin(user_id) and not has_permission(user_id, "broadcast"):
            await query.answer("❌ Ruxsat yo'q!", show_alert=True)
            return ConversationHandler.END
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="📝 <b>Reklama matni/media yuboring:</b>", parse_mode="HTML"
        )
        return ADMIN_BROADCAST

    elif query.data == "admin_view_users":
        if not is_super_admin(user_id) and not has_permission(user_id, "view_users"):
            await query.answer("❌ Ruxsat yo'q!", show_alert=True)
            return ConversationHandler.END
        users = GLOBAL_DATA["users"]
        premium_count = sum(1 for u in users.values() if u.get("is_premium"))
        text = (
            f"👥 <b>Foydalanuvchilar:</b>\n"
            f"Jami: <b>{len(users)}</b> | Premium: <b>{premium_count}</b>\n\n"
        )
        for uid, info in list(users.items())[-15:]:
            name = info.get("first_name", "?")
            tariff = info.get("tariff", "free")
            text += f"{'💎' if info.get('is_premium') else '🆓'} {name} — <code>{uid}</code> [{tariff}]\n"
        await context.bot.send_message(chat_id=update.effective_chat.id, text=text, parse_mode="HTML")
        return ConversationHandler.END

    return ConversationHandler.END


async def admin_broadcast_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg:
        return ConversationHandler.END

    count = 0
    photo_id = msg.photo[-1].file_id if msg.photo else None
    video_id = msg.video.file_id if msg.video else None
    caption_text = msg.caption or msg.text or ""

    for uid in GLOBAL_DATA["users"].keys():
        try:
            if photo_id:
                await context.bot.send_photo(chat_id=int(uid), photo=photo_id, caption=caption_text, parse_mode="HTML")
            elif video_id:
                await context.bot.send_video(chat_id=int(uid), video=video_id, caption=caption_text, parse_mode="HTML")
            else:
                await context.bot.send_message(chat_id=int(uid), text=caption_text, parse_mode="HTML")
            count += 1
            await asyncio.sleep(0.05)
        except Exception:
            pass

    await msg.reply_text(
        f"✅ Reklama <b>{count}</b> ta foydalanuvchiga yuborildi.",
        parse_mode="HTML", reply_markup=get_main_keyboard(update.effective_user.id)
    )
    await audit_log(update.effective_user.id, "BROADCAST", f"Sent to {count} users")
    return ConversationHandler.END


# ==========================================
# 🛡 ADMIN COMMANDS
# ==========================================
async def grant_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id) and not has_permission(update.effective_user.id, "grant_premium"):
        await update.message.reply_text("❌ Ruxsat yo'q!")
        return
    if not context.args or len(context.args) < 2:
        await update.message.reply_text("Format: <code>/grant [user_id] [kunlar]</code>", parse_mode="HTML")
        return

    target_uid = context.args[0]
    try:
        days = int(context.args[1])
    except ValueError:
        await update.message.reply_text("❌ Kunlar soni xato!")
        return

    tariff = context.args[2] if len(context.args) > 2 else "platinum"

    async with DATA_LOCK:
        if target_uid not in GLOBAL_DATA["users"]:
            await update.message.reply_text("❌ Foydalanuvchi topilmadi.")
            return
        tz = pytz.timezone(TIMEZONE)
        expire = (datetime.now(tz) + timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
        GLOBAL_DATA["users"][target_uid]["is_premium"] = True
        GLOBAL_DATA["users"][target_uid]["tariff"] = tariff
        GLOBAL_DATA["users"][target_uid]["premium_until"] = expire
    await save_data()
    await audit_log(update.effective_user.id, "GRANT_PREMIUM", f"{target_uid}: {days}d, {tariff}")

    try:
        await context.bot.send_message(
            chat_id=int(target_uid),
            text=f"💎 Sizga <b>{days} kunga {tariff}</b> premium berildi!", parse_mode="HTML"
        )
    except Exception:
        pass
    await update.message.reply_text(f"✅ <code>{target_uid}</code> ga {days}kun {tariff} berildi.", parse_mode="HTML")


async def revoke_premium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id) and not has_permission(update.effective_user.id, "revoke_premium"):
        await update.message.reply_text("❌ Ruxsat yo'q!")
        return
    if not context.args:
        await update.message.reply_text("Format: <code>/revoke [user_id]</code>", parse_mode="HTML")
        return
    target_uid = context.args[0]
    async with DATA_LOCK:
        if target_uid in GLOBAL_DATA["users"]:
            GLOBAL_DATA["users"][target_uid]["is_premium"] = False
            GLOBAL_DATA["users"][target_uid]["tariff"] = "free"
            GLOBAL_DATA["users"][target_uid]["premium_until"] = None
    await save_data()
    await update.message.reply_text(f"🚫 <code>{target_uid}</code> dan premium olib tashlandi.", parse_mode="HTML")


async def ban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id) and not has_permission(update.effective_user.id, "manage_bans"):
        await update.message.reply_text("❌ Ruxsat yo'q!")
        return
    if not context.args:
        await update.message.reply_text("Format: <code>/ban [id] [soniya] [sabab]</code>", parse_mode="HTML")
        return

    target_uid = int(context.args[0])
    duration = int(context.args[1]) if len(context.args) > 1 else 0
    reason = " ".join(context.args[2:]) if len(context.args) > 2 else "Admin tomonidan"

    await ban_user(target_uid, duration, reason)
    dur_text = "doimiy" if duration == 0 else f"{duration} soniya"
    await update.message.reply_text(f"🚷 <code>{target_uid}</code> bloklandi ({dur_text}).", parse_mode="HTML")


async def unban_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id) and not has_permission(update.effective_user.id, "manage_bans"):
        await update.message.reply_text("❌ Ruxsat yo'q!")
        return
    if not context.args:
        await update.message.reply_text("Format: <code>/unban [id]</code>", parse_mode="HTML")
        return
    await unban_user(int(context.args[0]))
    await update.message.reply_text(f"✅ <code>{context.args[0]}</code> blokdan chiqarildi.", parse_mode="HTML")


async def promo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Faqat Bosh Admin!")
        return
    if not context.args or len(context.args) < 3:
        await update.message.reply_text(
            "Format: <code>/promo [kod] [tarif] [kun] [limit]</code>\n"
            "Masalan: <code>/promo GOLD30 gold 30 100</code>",
            parse_mode="HTML"
        )
        return

    code = context.args[0]
    tariff = context.args[1]
    days = int(context.args[2])
    max_uses = int(context.args[3]) if len(context.args) > 3 else 1

    await create_promo_code(code, tariff, days, max_uses)
    await update.message.reply_text(
        f"✅ Promo-kod yaratildi!\n"
        f"🔑 Kod: <code>{code.upper()}</code>\n"
        f"💎 Tarif: {tariff} | 📅 {days} kun | 👥 Max: {max_uses}",
        parse_mode="HTML"
    )


async def redeem_promo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not context.args:
        await update.message.reply_text("Format: <code>/redeem [kod]</code>", parse_mode="HTML")
        return
    success, msg = await use_promo_code(update.effective_user.id, context.args[0])
    await update.message.reply_text(msg, parse_mode="HTML")


# ==========================================
# 🛡 SUB-ADMIN BOSHQARUVI
# ==========================================
async def add_admin_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return ConversationHandler.END
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Faqat Bosh Admin!")
        return ConversationHandler.END
    await update.message.reply_text("👤 Admin ID raqamini yuboring:", parse_mode="HTML")
    return WAITING_ADMIN_ID


async def add_admin_get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or context.user_data is None:
        return ConversationHandler.END
    target_uid = update.message.text.strip()
    if not target_uid.isdigit():
        await update.message.reply_text("❌ Faqat raqam!")
        return WAITING_ADMIN_ID
    if int(target_uid) == SUPER_ADMIN_ID:
        await update.message.reply_text("❌ Bosh adminni tayinlab bo'lmaydi!")
        return ConversationHandler.END
    if target_uid not in GLOBAL_DATA["users"]:
        await update.message.reply_text("❌ Foydalanuvchi topilmadi. Avval /start bosishi kerak.")
        return WAITING_ADMIN_ID

    existing_perms = GLOBAL_DATA.get("admins", {}).get(target_uid, {}).get("permissions", [])
    context.user_data["target_admin_uid"] = target_uid
    context.user_data["selected_perms"] = existing_perms.copy()

    name = GLOBAL_DATA["users"].get(target_uid, {}).get("first_name", "?")
    await update.message.reply_text(
        f"👤 <b>{name}</b> (<code>{target_uid}</code>)\nRuxsatlarni tanlang:",
        parse_mode="HTML",
        reply_markup=build_permissions_keyboard(existing_perms, target_uid)
    )
    return WAITING_PERM_TOGGLE


async def handle_perm_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or context.user_data is None:
        return ConversationHandler.END
    await query.answer()

    if query.data == "perms_cancel":
        await query.edit_message_text("❌ Bekor qilindi.")
        return ConversationHandler.END

    if query.data.startswith("perms_done_"):
        target_uid = query.data.replace("perms_done_", "")
        selected_perms = context.user_data.get("selected_perms", [])
        async with DATA_LOCK:
            if selected_perms:
                GLOBAL_DATA["admins"][target_uid] = {
                    "permissions": selected_perms,
                    "added_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
            else:
                GLOBAL_DATA["admins"].pop(target_uid, None)
        await save_data()
        await query.edit_message_text(f"✅ Admin tayinlandi! Ruxsatlar: {len(selected_perms)} ta", parse_mode="HTML")
        return ConversationHandler.END

    if query.data.startswith("perm_"):
        perm = query.data.replace("perm_", "")
        selected_perms = context.user_data.get("selected_perms", [])
        target_uid = context.user_data.get("target_admin_uid", "")
        if perm in selected_perms:
            selected_perms.remove(perm)
        else:
            selected_perms.append(perm)
        context.user_data["selected_perms"] = selected_perms
        await query.edit_message_reply_markup(reply_markup=build_permissions_keyboard(selected_perms, target_uid))
        return WAITING_PERM_TOGGLE

    return ConversationHandler.END


async def remove_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.effective_user:
        return
    if not is_super_admin(update.effective_user.id):
        await update.message.reply_text("❌ Faqat Bosh Admin!")
        return
    if not context.args:
        await update.message.reply_text("Format: <code>/removeadmin [id]</code>", parse_mode="HTML")
        return
    target_uid = context.args[0]
    async with DATA_LOCK:
        GLOBAL_DATA["admins"].pop(target_uid, None)
    await save_data()
    await update.message.reply_text(f"✅ <code>{target_uid}</code> adminlikdan olib tashlandi.", parse_mode="HTML")


# ==========================================
# 🔄 ONBOARDING CALLBACK
# ==========================================
async def handle_onboarding_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not update.effective_user:
        return
    await query.answer()

    if query.data == "onboarding_next":
        next_step = await advance_onboarding(update.effective_user.id)
        if next_step:
            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(next_step["button"], callback_data="onboarding_next")]
            ])
            await query.edit_message_text(next_step["text"], parse_mode="HTML", reply_markup=keyboard)
        else:
            await query.edit_message_text(
                "✅ <b>Tayyor!</b> Endi botdan to'liq foydalanishingiz mumkin.\n"
                "📝 Yangi Post tugmasidan boshlang!",
                parse_mode="HTML"
            )


# ==========================================
# ⏰ PREMIUM EXPIRY CHECKER
# ==========================================
async def check_premium_expiry_job(context: ContextTypes.DEFAULT_TYPE):
    tz = pytz.timezone(TIMEZONE)
    now = datetime.now(tz)
    changed = False

    async with DATA_LOCK:
        for uid, info in list(GLOBAL_DATA.get("users", {}).items()):
            if int(uid) == SUPER_ADMIN_ID:
                continue
            if info.get("is_premium") and info.get("premium_until"):
                try:
                    expire_dt = tz.localize(datetime.strptime(info["premium_until"], "%Y-%m-%d %H:%M"))
                    if now >= expire_dt:
                        GLOBAL_DATA["users"][uid]["is_premium"] = False
                        GLOBAL_DATA["users"][uid]["tariff"] = "free"
                        GLOBAL_DATA["users"][uid]["premium_until"] = None
                        changed = True
                        try:
                            await context.bot.send_message(
                                chat_id=int(uid),
                                text="⏳ <b>Premium muddati tugadi!</b> Bepul rejimga qaytdingiz.",
                                parse_mode="HTML"
                            )
                        except Exception:
                            pass
                except Exception:
                    pass

    if changed:
        await save_data()


# ==========================================
# 🤖 STATUS
# ==========================================
async def status_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await security_middleware(update, context):
        return
    if not update.message or not update.effective_user:
        return
    uid = str(update.effective_user.id)
    tasks_count = len(GLOBAL_DATA.get("tasks", {}).get(uid, []))
    tz = pytz.timezone(TIMEZONE)
    await update.message.reply_text(
        f"<b>🤖 Bot Status</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━\n"
        f"📝 Faol vazifalar: <b>{tasks_count}</b>\n"
        f"⏰ Server: <code>{datetime.now(tz).strftime('%H:%M:%S')}</code>\n"
        f"✅ Barqaror ishlamoqda",
        parse_mode="HTML"
    )


# ==========================================
# ❌ CANCEL
# ==========================================
async def force_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message and update.effective_user:
        await update.message.reply_text(
            "🔒 Bekor qilindi.",
            reply_markup=get_main_keyboard(update.effective_user.id)
        )
    return ConversationHandler.END


# ==========================================
# 🏁 MAIN
# ==========================================
if __name__ == "__main__":
    init_data_file()
    print("=" * 50)
    print("  Remind Flow Mega Pro v25.0")
    print("  Barcha funksiyalar yuklandi...")
    print("=" * 50)

    app = Application.builder().token(BOT_TOKEN).build()

    # ⏰ Periodic jobs
    app.job_queue.run_repeating(check_premium_expiry_job, interval=60, first=10)
    app.job_queue.run_repeating(auto_backup_job, interval=21600, first=60)  # Har 6 soat
    app.job_queue.run_repeating(send_daily_reminders, interval=86400, first=3600)  # Har 24 soat

    # Fallbacks
    global_fallbacks = [
        CommandHandler("cancel", force_cancel),
        MessageHandler(filters.Regex(r"^❌ Bekor qilish$"), force_cancel),
        CommandHandler("start", start),
    ]

    # Post yaratish conversation
    post_conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex(r"^📝 Yangi Post$"), post_start),
            CommandHandler("post", post_start),
        ],
        states={
            WAITING_MEDIA: [
                MessageHandler(filters.PHOTO | filters.VIDEO, post_media),
                CommandHandler("skip", skip_media),
            ],
            WAITING_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_text)],
            WAITING_BUTTONS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, post_buttons),
                CommandHandler("skip", skip_buttons),
            ],
            WAITING_TIME: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_time)],
            WAITING_INTERVAL: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_interval)],
            WAITING_DAYS: [CallbackQueryHandler(handle_day_selection)],
            WAITING_AUTODELETE: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_autodelete)],
            WAITING_CHANNEL: [MessageHandler(filters.TEXT & ~filters.COMMAND, post_channel)],
        },
        fallbacks=global_fallbacks,
        per_message=False,
    )

    # Admin conversation
    admin_conv = ConversationHandler(
        entry_points=[CallbackQueryHandler(admin_callback, pattern=r"^admin_")],
        states={
            ADMIN_BROADCAST: [
                MessageHandler(
                    filters.PHOTO | filters.VIDEO | (filters.TEXT & ~filters.COMMAND),
                    admin_broadcast_send
                )
            ],
        },
        fallbacks=global_fallbacks,
        per_message=False,
    )

    # Sub-admin conversation
    add_admin_conv = ConversationHandler(
        entry_points=[CommandHandler("addadmin", add_admin_start)],
        states={
            WAITING_ADMIN_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_admin_get_id)],
            WAITING_PERM_TOGGLE: [CallbackQueryHandler(handle_perm_toggle, pattern=r"^(perm_|perms_)")],
        },
        fallbacks=global_fallbacks,
        per_message=False,
    )

    # ==========================================
    # HANDLERS
    # ==========================================
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("grant", grant_premium))
    app.add_handler(CommandHandler("revoke", revoke_premium))
    app.add_handler(CommandHandler("ban", ban_command))
    app.add_handler(CommandHandler("unban", unban_command))
    app.add_handler(CommandHandler("promo", promo_command))
    app.add_handler(CommandHandler("redeem", redeem_promo))
    app.add_handler(CommandHandler("removeadmin", remove_admin))
    app.add_handler(CommandHandler("tariffs", tariffs_handler))

    # Menu handlers
    app.add_handler(MessageHandler(filters.Regex(r"^👑 Admin Panel$"), admin_panel))
    app.add_handler(MessageHandler(filters.Regex(r"^📢 Reklama$"), admin_panel))
    app.add_handler(MessageHandler(filters.Regex(r"^📊 Statistika$"), stats_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^👤 Profil$"), profile_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^💎 Tariflar$"), tariffs_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^📋 Shablonlar$"), templates_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^🗂 Vazifalarim$"), tasks_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^🔗 Zanjir Post$"), chain_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^💾 Backup$"), backup_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^📋 Audit Log$"), audit_log_handler))
    app.add_handler(MessageHandler(filters.Regex(r"^🤖 Status$"), status_handler))

    # Callback handlers
    app.add_handler(CallbackQueryHandler(handle_task_deletion, pattern=r"^del_"))
    app.add_handler(CallbackQueryHandler(handle_tariff_callback, pattern=r"^(tariff_|period_|pay_)"))
    app.add_handler(CallbackQueryHandler(handle_backup_callback, pattern=r"^backup_"))
    app.add_handler(CallbackQueryHandler(handle_onboarding_callback, pattern=r"^onboarding_"))

    # Conversation handlers
    app.add_handler(add_admin_conv)
    app.add_handler(admin_conv)
    app.add_handler(post_conv)

    # Run
    if USE_WEBHOOK:
        print(f"🌐 Webhook rejimida ishga tushmoqda: {WEBHOOK_URL}")
        app.run_webhook(
            listen="0.0.0.0",
            port=WEBHOOK_PORT,
            url_path=WEBHOOK_PATH,
            webhook_url=f"{WEBHOOK_URL}{WEBHOOK_PATH}",
        )
    else:
        print("🔄 Polling rejimida ishga tushmoqda...")
        app.run_polling()
