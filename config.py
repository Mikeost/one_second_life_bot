import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
DATA_DIR = Path(os.getenv("DATA_DIR", "data"))
VIDEOS_DIR = DATA_DIR / "videos"
TEMP_DIR = DATA_DIR / "temp"
DB_PATH = DATA_DIR / "bot.db"

VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_USERS: set[int] = {
    int(uid.strip())
    for uid in os.getenv("ALLOWED_USERS", "").split(",")
    if uid.strip()
}