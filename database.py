import aiosqlite
from config import DB_PATH

async def init_db():
	async with aiosqlite.connect(DB_PATH) as db:
		await db.execute("""
			CREATE TABLE IF NOT EXISTS users (
				user_id INTEGER PRIMARY KEY,
				reminder_time TEXT DEFAULT '20:00'
			)
		""")
		await db.execute("""
			CREATE TABLE IF NOT EXISTS clips (
				id INTEGER PRIMARY KEY AUTOINCREMENT,
				user_id INTEGER,
				clip_date TEXT,
				file_path TEXT,
				telegram_file_id TEXT,
				UNIQUE(user_id, clip_date)
			)
		""")
		await db.commit()

async def register_user(user_id: int):
	async with aiosqlite.connect(DB_PATH) as db:
		await db.execute(
			"INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,)
		)
		await db.commit()

async def set_reminder_time(user_id: int, time_str: str):
	async with aiosqlite.connect(DB_PATH) as db:
		await db.execute(
			"UPDATE users SET reminder_time = ? WHERE user_id = ?",
			(time_str, user_id),
		)
		await db.commit()

async def save_clip(user_id: int, clip_date: str, file_path: str, file_id: str):
	async with aiosqlite.connect(DB_PATH) as db:
		await db.execute(
			"""
			INSERT OR REPLACE INTO clips (user_id, clip_date, file_path, telegram_file_id)
			VALUES (?, ?, ?, ?)
			""",
			(user_id, clip_date, file_path, file_id),
		)
		await db.commit()

async def get_clips_by_period(user_id: int, start_date: str, end_date: str) -> list[str]:
	async with aiosqlite.connect(DB_PATH) as db:
		cursor = await db.execute(
			"""
			SELECT file_path FROM clips
			WHERE user_id = ? AND clip_date BETWEEN ? AND ?
			ORDER BY clip_date ASC
			""",
			(user_id, start_date, end_date),
		)
		rows = await cursor.fetchall()
		return [row[0] for row in rows]

async def get_users_to_remind(current_hh_mm: str, today_str: str) -> list[int]:
	async with aiosqlite.connect(DB_PATH) as db:
		cursor = await db.execute (
			"""
			SELECT u.user_id FROM users u
			WHERE u.reminder_time = ?
				AND NOT EXISTS (
					SELECT 1 FROM clips c
					WHERE c.user_id = u.user_id AND c.clip_date = ?
				)
			""",
			(current_hh_mm, today_str),
		)
		rows = await cursor.fetchall()
		return [row[0] for row in rows]