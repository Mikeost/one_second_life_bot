from datetime import datetime
from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import database as db

async def send_daily_reminders(bot: Bot):
	now = datetime.now()
	current_hh_mm = now.strftime("%H:%M")
	today_str = now.strftime("%Y-%m-%d")

	user_ids = await db.get_users_to_remind(current_hh_mm, today_str)
	for user_id in user_ids:
		try:
			await bot.send_message(
				user_id,
				"🎬 Пора записать 1 секунду сегодняшнего дня!\n"
				"Отправь мне видео или кружочек, и я сохраню его сегодня.",
				)
		except Exception as e:
			print(f"Не удалось отправить напоминание {user_id}: {e}")

def setup_scheduler(bot: Bot) -> AsyncIOScheduler:
	scheduler = AsyncIOScheduler()
	scheduler.add_job(send_daily_reminders, "cron", minute="*", args=[bot])
	scheduler.start()
	return scheduler