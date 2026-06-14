"""
Remind Flow v25.0 — Backup Service
Variant A: Google Drive | Variant B: Telegram
"""
import os
import json
import logging
from datetime import datetime
from typing import Optional

import aiofiles
import pytz

from src.config import (
    TIMEZONE, BACKUP_DIR, DATA_FILE,
    GOOGLE_DRIVE_ENABLED, GOOGLE_CREDENTIALS_FILE, GOOGLE_DRIVE_FOLDER_ID,
    TELEGRAM_BACKUP_ENABLED, TELEGRAM_BACKUP_CHAT_ID,
)
from src.database import GLOBAL_DATA

logger = logging.getLogger(__name__)


# ==========================================
# 💬 VARIANT B: TELEGRAM BACKUP
# ==========================================
async def backup_to_telegram(bot) -> tuple[bool, str]:
    """Ma'lumotlarni Telegram chatga fayl sifatida yuborish"""
    if not TELEGRAM_BACKUP_ENABLED or not TELEGRAM_BACKUP_CHAT_ID:
        return False, "❌ Telegram backup sozlanmagan. TELEGRAM_BACKUP_CHAT_ID ni .env da belgilang."

    try:
        tz = pytz.timezone(TIMEZONE)
        now = datetime.now(tz)
        filename = f"backup_{now.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(BACKUP_DIR, filename)

        # Papka yaratish
        os.makedirs(BACKUP_DIR, exist_ok=True)

        # JSON yozish
        async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
            await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=2, default=str))

        # Telegramga yuborish
        with open(filepath, "rb") as doc:
            await bot.send_document(
                chat_id=TELEGRAM_BACKUP_CHAT_ID,
                document=doc,
                filename=filename,
                caption=(
                    f"📦 <b>Avtomatik Backup</b>\n"
                    f"📅 {now.strftime('%Y-%m-%d %H:%M')}\n"
                    f"👥 Foydalanuvchilar: {len(GLOBAL_DATA.get('users', {}))}\n"
                    f"📝 Vazifalar: {sum(len(t) for t in GLOBAL_DATA.get('tasks', {}).values())}"
                ),
                parse_mode="HTML",
            )

        # Mahalliy faylni o'chirish (ixtiyoriy)
        # os.remove(filepath)

        return True, f"✅ Backup Telegramga yuborildi: {filename}"

    except Exception as e:
        logger.error(f"Telegram backup xatolik: {e}")
        return False, f"❌ Backup xatolik: {e}"


# ==========================================
# 📁 VARIANT A: GOOGLE DRIVE BACKUP
# ==========================================
async def backup_to_google_drive() -> tuple[bool, str]:
    """Ma'lumotlarni Google Drive ga yuklash"""
    if not GOOGLE_DRIVE_ENABLED:
        return False, "❌ Google Drive backup yoqilmagan. GOOGLE_DRIVE_ENABLED=true qiling."

    if not os.path.exists(GOOGLE_CREDENTIALS_FILE):
        return False, "❌ Google credentials fayli topilmadi. credentials.json ni joylashtiring."

    try:
        from google.oauth2.service_account import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        tz = pytz.timezone(TIMEZONE)
        now = datetime.now(tz)
        filename = f"backup_{now.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(BACKUP_DIR, filename)

        os.makedirs(BACKUP_DIR, exist_ok=True)

        # JSON yozish
        async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
            await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=2, default=str))

        # Google Drive API
        creds = Credentials.from_service_account_file(
            GOOGLE_CREDENTIALS_FILE,
            scopes=["https://www.googleapis.com/auth/drive.file"]
        )
        service = build("drive", "v3", credentials=creds)

        file_metadata = {
            "name": filename,
            "mimeType": "application/json",
        }
        if GOOGLE_DRIVE_FOLDER_ID:
            file_metadata["parents"] = [GOOGLE_DRIVE_FOLDER_ID]

        media = MediaFileUpload(filepath, mimetype="application/json")
        service.files().create(body=file_metadata, media_body=media).execute()

        return True, f"✅ Backup Google Drive ga yuklandi: {filename}"

    except ImportError:
        return False, "❌ Google Drive kutubxonalari o'rnatilmagan. pip install google-api-python-client google-auth"
    except Exception as e:
        logger.error(f"Google Drive backup xatolik: {e}")
        return False, f"❌ Google Drive backup xatolik: {e}"


# ==========================================
# 🔄 LOCAL BACKUP
# ==========================================
async def backup_local() -> tuple[bool, str]:
    """Mahalliy backup (har doim ishlaydi)"""
    try:
        tz = pytz.timezone(TIMEZONE)
        now = datetime.now(tz)
        filename = f"backup_{now.strftime('%Y%m%d_%H%M%S')}.json"
        filepath = os.path.join(BACKUP_DIR, filename)

        os.makedirs(BACKUP_DIR, exist_ok=True)

        async with aiofiles.open(filepath, "w", encoding="utf-8") as f:
            await f.write(json.dumps(GLOBAL_DATA, ensure_ascii=False, indent=2, default=str))

        # Eski backuplarni tozalash (oxirgi 10 ta qoldiriladi)
        backups = sorted(
            [f for f in os.listdir(BACKUP_DIR) if f.startswith("backup_")],
            reverse=True
        )
        for old_file in backups[10:]:
            os.remove(os.path.join(BACKUP_DIR, old_file))

        return True, f"✅ Mahalliy backup saqlandi: {filename}"

    except Exception as e:
        logger.error(f"Local backup xatolik: {e}")
        return False, f"❌ Mahalliy backup xatolik: {e}"


# ==========================================
# ⏰ AVTOMATIK BACKUP (Job Queue uchun)
# ==========================================
async def auto_backup_job(context):
    """Har 6 soatda avtomatik backup"""
    bot = context.bot

    # Mahalliy backup — har doim
    await backup_local()

    # Telegram backup
    if TELEGRAM_BACKUP_ENABLED and TELEGRAM_BACKUP_CHAT_ID:
        await backup_to_telegram(bot)

    # Google Drive backup
    if GOOGLE_DRIVE_ENABLED:
        await backup_to_google_drive()

    logger.info("✅ Avtomatik backup muvaffaqiyatli bajarildi.")
