import asyncio
import logging
from datetime import date, datetime, timedelta
from pathlib import Path

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    FSInputFile,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    )

from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer

from typing import Any, Awaitable, Callable, Dict
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

import config
import database as db
from scheduler import setup_scheduler
from video_processor import merge_clips, normalize_clip

logging.basicConfig(level=logging.INFO)

session = AiohttpSession(
    api=TelegramAPIServer.from_base("http://telegram-bot-api:8081", is_local=True)
)
bot = Bot(token=config.BOT_TOKEN, session=session)
dp = Dispatcher()

class WhitelistMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = getattr(event, "from_user", None)
        if user and user.id not in config.ALLOWED_USERS:
            if isinstance(event, types.Message):
                await event.answer("⛔ Доступ запрещён. Это приватный бот.")
            elif isinstance(event, types.CallbackQuery):
                await event.answer("⛔ Доступ запрещён.", show_alert=True)
            return
        return await handler(event, data)

dp.message.outer_middleware(WhitelistMiddleware())
dp.callback_query.outer_middleware(WhitelistMiddleware())

class BotStates(StatesGroup):
    waiting_for_date = State()
    waititing_for_vido_for_date = State()
    waiting_for_reminder_time = State()

def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📅 Добавить / заменить по дате")],
            [KeyboardButton(text="🎬 Смонтировать видео"), KeyboardButton(text="⏰ Время напоминания")],
        ],
        resize_keyboard=True,
    )

@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    await db.register_user(message.from_user.id)
    await message.answer(
        "Привет! Я помогаю собрать твой фильм из 1-секундных роликов.\n\n"
        "• Отправь видел или кружок - я обрежу его до 1 секунды и сохраню за сегодня.\n"
        "• Используй меню ниже, чтобы добавить/заменить прошлую дату, настроить напоминание или смонтировать фильм.",
        reply_markup=main_menu(),
    )

@dp.message(F.text == "⏰ Время напоминания")
async def ask_reminder_time(message: types.Message, state: FSMContext):
    await state.set_state(BotStates.waiting_for_reminder_time)
    await message.answer("Введи время напоминания в формате ЧЧ:ММ (например, `20:30`):", parse_mode="Markdown")

@dp.message(BotStates.waiting_for_reminder_time)
async def save_reminder(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("Введи время текстом в формате `20:30`.", parse_mode="Markdown")
        return

    text = message.text.strip()
    try:
        h, m = map(int, text.split(":"))
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError
        formatted = f"{h:02d}:{m:02d}"
    except ValueError:
        await message.answer("Неверный формат. Введи время как `20:30`.", parse_mode="Markdown")
        return

    await db.set_reminder_time(message.from_user.id, formatted)
    await state.clear()
    await message.answer(f"Готово! Буду напоминать каждый день в {formatted}.", reply_markup=main_menu())

@dp.message(F.text == "📅 Добавить / заменить по дате")
async def ask_date(message: types.Message, state:FSMContext):
    await state.set_state(BotStates.waiting_for_date)
    today = datetime.strptime(text, "%d-%m-%Y").date()
    await message.answer(
        f"Введи дату в формате ДД-ММ-ГГГГ (например, `{today}`):",
        parse_mode="Markdown",
    )
    
@dp.message(BotStates.waiting_for_date)
async def receive_date(message: types.Message, state: FSMContext):
    if not message.text:
        await message.answer("Сначала отправь дату текстом в формате ДД-ММ-ГГГГ (например, `25-12-2026`).", parse_mode="Markdown")
        return

    text = message.text.strip()
    try:
        parsed_date = datetime.strptime(text, "%d-%m-%Y").date()
    except ValueError:
        await message.answer("Неверный формат даты. Нужно ГГГГ-ММ-ДД, например `25-12-2026`.", parse_mode="Markdown")
        return

    await state.update_data(target_date=parsed_date.isoformat())
    await state.set_state(BotStates.waititing_for_vido_for_date)
    await message.answer(f"Отлично! Теперь отправь видео или кружочек для даты {text}.")

async def process_incoming_video(message: types.Message, clip_date: str):
    user_id = message.from_user.id
    media = message.video or message.video_note
    if not media:
        await message.answer("Пожалуйста, отправь именно видео или видео-кружочек.")
        return

    status_msg = await message.answer(f"⏳ Обрабатываю видео за {clip_date}...")

    raw_path = config.TEMP_DIR / f"{user_id}_{clip_date}_raw.mp4"
    final_path=config.VIDEOS_DIR / str(user_id) / f"{clip_date}.mp4"

    try:
        file_info = await bot.get_file(media.file_id)
        await bot.download_file(file_info.file_path, destination=raw_path)

        await normalize_clip(raw_path, final_path)
        await db.save_clip(user_id, clip_date, str(final_path), media.file_id)

        await status_msg.edit_text(f"✅ Готово! Клип за {clip_date} сохранён (1 секунда).")
    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка при обработке видео: {e}")
    finally:
        raw_path.unlink(missing_ok=True)

@dp.message(BotStates.waititing_for_vido_for_date, F.video | F.video_note)
async def handle_video_for_date(message: types.Message, state: FSMContext):
    data = await state.get_data()
    target_date = data["target_date"]
    await state.clear()
    await process_incoming_video(message, target_date)

@dp.message(F.video | F.video_note)
async def handle_today_video(message: types.Message):
    today_str = date.today().isoformat()
    await process_incoming_video(message, today_str)

@dp.message(F.text == "🎬 Смонтировать видео")
async def ask_period(message: types.Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="1 месяц", callback_data="mount:1"),
                InlineKeyboardButton(text="2 месяца", callback_data="mount:2"),
                InlineKeyboardButton(text="3 месяца", callback_data="mount:3"),
            ],
            [
                InlineKeyboardButton(text="6 месяцев", callback_data="mount:6"),
                InlineKeyboardButton(text="12 месяцев", callback_data="mount:12"),
            ],
        ]
    )
    await message.answer("За какой период смонтировать фильм?", reply_markup=kb)

@dp.callback_query(F.data.startswith("mount:"))
async def do_mount(callback: types.CallbackQuery):
    months = int(callback.data.split(":")[1])
    user_id = callback.from_user.id

    end_date = date.today()
    start_date = end_date - timedelta(days=months * 30)

    clips = await db.get_clips_by_period(user_id, start_date.isoformat(), end_date.isoformat())
    if not clips:
        await callback.message.answer("За этот преод пока нет сохранённых клипов.")
        await callback.answer()
        return

    await callback.answer("Начинаю монтаж...")
    status_msg = await callback.message.answer(f"🎞 Склеиваю {len(clips)} клип(ов)...")

    output_path = config.TEMP_DIR / f"movie_{user_id}_{months}m.mp4"
    try:
        await merge_clips(clips, output_path)
        await callback.message.answer_video(
            FSInputFile(output_path),
            caption=f"Твой фильм за последние {months} мес. ({len(clips)} сек.)",
        )
        await status_msg.delete()
    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка при монтаже: {e}")
    finally:
        output_path.unlink(missing_ok=True)

async def main():
    await db.init_db()
    setup_scheduler(bot)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())