import os
import asyncio
import requests
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, BotCommand

# ──────────────────────────────
# CONFIG
# ──────────────────────────────
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
JELLYSEERR_URL = os.getenv("JELLYSEERR_URL")
JELLYSEERR_API_KEY = os.getenv("JELLYSEERR_API_KEY")
TMDB_API_KEY = os.getenv("TMDB_API_KEY")

if not all([BOT_TOKEN, JELLYSEERR_URL, JELLYSEERR_API_KEY, TMDB_API_KEY]):
    raise RuntimeError("Missing required environment variables")

HEADERS = {
    "X-Api-Key": JELLYSEERR_API_KEY,
    "Content-Type": "application/json"
}

TMDB_BASE = "https://api.themoviedb.org/3"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ──────────────────────────────
# STATE
# ──────────────────────────────
USER_STATE = {}
# USER_STATE[user_id] = {
#   media_type,
#   results
# }

# ──────────────────────────────
# KEYBOARDS
# ──────────────────────────────
MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="🔎 Search"), KeyboardButton(text="❌ Annuler")]],
    resize_keyboard=True
)

# ──────────────────────────────
# BOT COMMANDS
# ──────────────────────────────
async def set_commands():
    await bot.set_my_commands([
        BotCommand(command="search", description="Lancer une recherche"),
        BotCommand(command="cancel", description="Annuler la recherche en cours"),
    ])

# ──────────────────────────────
# START / SEARCH
# ──────────────────────────────
@dp.message(Command("start"))
@dp.message(Command("search"))
async def start_search(message: types.Message):
    USER_STATE.pop(message.from_user.id, None)

    kb = InlineKeyboardBuilder()
    kb.button(text="🎬 Film", callback_data="type:movie")
    kb.button(text="📺 Série", callback_data="type:tv")
    kb.adjust(1)

    await message.answer(
        "Tu cherches un film ou une série ?",
        reply_markup=kb.as_markup()
    )
    await message.answer("👇", reply_markup=MAIN_KB)

# ──────────────────────────────
# TEXT BUTTONS
# ──────────────────────────────
@dp.message(lambda m: m.text == "🔎 Search")
async def text_search(message: types.Message):
    await start_search(message)

@dp.message(lambda m: m.text == "❌ Annuler")
@dp.message(Command("cancel"))
async def cancel_search(message: types.Message):
    USER_STATE.pop(message.from_user.id, None)
    await message.answer("❌ Recherche annulée.", reply_markup=MAIN_KB)

# ──────────────────────────────
# TYPE CHOICE
# ──────────────────────────────
@dp.callback_query(lambda c: c.data.startswith("type:"))
async def choose_type(call: types.CallbackQuery):
    media_type = call.data.split(":", 1)[1]
    USER_STATE[call.from_user.id] = {"media_type": media_type}

    await call.message.answer("Parfait 👍 Envoie-moi le titre recherché.")
    await call.answer()

# ──────────────────────────────
# SEARCH TMDB
# ──────────────────────────────
@dp.message()
async def search_tmdb(message: types.Message):
    user_id = message.from_user.id
    state = USER_STATE.get(user_id)

    if not state or "media_type" not in state:
        return

    query = message.text.strip()
    media_type = state["media_type"]
    endpoint = "search/movie" if media_type == "movie" else "search/tv"

    try:
        r = requests.get(
            f"{TMDB_BASE}/{endpoint}",
            params={
                "api_key": TMDB_API_KEY,
                "query": query,
                "language": "fr-FR"
            },
            timeout=10
        )
        r.raise_for_status()
        results = r.json().get("results", [])
    except Exception as e:
        print("[TMDB ERROR]", e)
        await message.answer("❌ Erreur lors de la recherche.")
        return

    if not results:
        await message.answer("😕 Aucun résultat trouvé.")
        return

    results = sorted(results, key=lambda x: x.get("popularity", 0), reverse=True)[:6]
    state["results"] = results

    text = "Please select a result:\n\n"
    kb = InlineKeyboardBuilder()

    for item in results:
        title = item.get("title") or item.get("name")
        date = item.get("release_date") or item.get("first_air_date")
        year = date[:4] if date else "?"
        tmdb_id = item["id"]

        text += f"{title} ({year})\n"
        kb.button(
            text=f"{title} ({year})",
            callback_data=f"select:{media_type}:{tmdb_id}"
        )

    kb.button(text="❌ Cancel", callback_data="inline_cancel")
    kb.adjust(1)

    await message.answer(text, reply_markup=kb.as_markup())

# ──────────────────────────────
# INLINE CANCEL
# ──────────────────────────────
@dp.callback_query(lambda c: c.data == "inline_cancel")
async def inline_cancel(call: types.CallbackQuery):
    USER_STATE.pop(call.from_user.id, None)
    await call.message.answer("❌ Recherche annulée.", reply_markup=MAIN_KB)
    await call.answer()

# ──────────────────────────────
# SELECT RESULT
# ──────────────────────────────
@dp.callback_query(lambda c: c.data.startswith("select:"))
async def select_result(call: types.CallbackQuery):
    _, media_type, tmdb_id = call.data.split(":")
    tmdb_id = int(tmdb_id)

    endpoint = "movie" if media_type == "movie" else "tv"
    r = requests.get(
        f"{TMDB_BASE}/{endpoint}/{tmdb_id}",
        params={"api_key": TMDB_API_KEY, "language": "fr-FR"},
        timeout=10
    )
    r.raise_for_status()
    item = r.json()

    title = item.get("title") or item.get("name")
    date = item.get("release_date") or item.get("first_air_date")
    year = date[:4] if date else "?"
    poster = item.get("poster_path")

    kb = InlineKeyboardBuilder()

    if media_type == "movie":
        kb.button(text="📥 Demander", callback_data=f"request_movie:{tmdb_id}")
    else:
        kb.button(text="📦 Toute la série", callback_data=f"request_tv_all:{tmdb_id}")
        seasons = item.get("number_of_seasons", 0)
        for s in range(1, seasons + 1):
            kb.button(text=f"Saison {s}", callback_data=f"request_tv_season:{tmdb_id}:{s}")

    kb.button(text="⬅️ Back", callback_data="back")
    kb.adjust(2)

    caption = f"*{title}* ({year})"
    if poster:
        await call.message.answer_photo(
            photo=f"https://image.tmdb.org/t/p/w500{poster}",
            caption=caption,
            parse_mode="Markdown",
            reply_markup=kb.as_markup()
        )
    else:
        await call.message.answer(caption, parse_mode="Markdown", reply_markup=kb.as_markup())

    await call.answer()

# ──────────────────────────────
# BACK
# ──────────────────────────────
@dp.callback_query(lambda c: c.data == "back")
async def back(call: types.CallbackQuery):
    state = USER_STATE.get(call.from_user.id)
    if not state:
        await call.answer()
        return

    results = state["results"]
    media_type = state["media_type"]

    text = "Please select a result:\n\n"
    kb = InlineKeyboardBuilder()

    for item in results:
        title = item.get("title") or item.get("name")
        date = item.get("release_date") or item.get("first_air_date")
        year = date[:4] if date else "?"
        tmdb_id = item["id"]

        text += f"{title} ({year})\n"
        kb.button(
            text=f"{title} ({year})",
            callback_data=f"select:{media_type}:{tmdb_id}"
        )

    kb.button(text="❌ Cancel", callback_data="inline_cancel")
    kb.adjust(1)

    await call.message.answer(text, reply_markup=kb.as_markup())
    await call.answer()

# ──────────────────────────────
# REQUESTS
# ──────────────────────────────
@dp.callback_query(lambda c: c.data.startswith("request_movie:"))
async def request_movie(call: types.CallbackQuery):
    tmdb_id = int(call.data.split(":")[1])
    payload = {"mediaType": "movie", "mediaId": tmdb_id, "is4k": False}

    r = requests.post(f"{JELLYSEERR_URL}/api/v1/request", headers=HEADERS, json=payload)
    print("[MOVIE]", r.status_code, r.text)

    await call.message.answer("✅ Film demandé" if r.status_code in (200, 201) else f"❌ Échec : {r.text}")
    await call.answer()

@dp.callback_query(lambda c: c.data.startswith("request_tv_all:"))
async def request_tv_all(call: types.CallbackQuery):
    tmdb_id = int(call.data.split(":")[1])
    payload = {"mediaType": "tv", "mediaId": tmdb_id, "seasons": "all"}

    r = requests.post(f"{JELLYSEERR_URL}/api/v1/request", headers=HEADERS, json=payload)
    print("[TV ALL]", r.status_code, r.text)

    await call.message.answer("✅ Série complète demandée" if r.status_code in (200, 201) else f"❌ Échec : {r.text}")
    await call.answer()

@dp.callback_query(lambda c: c.data.startswith("request_tv_season:"))
async def request_tv_season(call: types.CallbackQuery):
    _, tmdb_id, season = call.data.split(":")
    payload = {"mediaType": "tv", "mediaId": int(tmdb_id), "seasons": [int(season)]}

    r = requests.post(f"{JELLYSEERR_URL}/api/v1/request", headers=HEADERS, json=payload)
    print("[TV SEASON]", r.status_code, r.text)

    await call.message.answer(f"✅ Saison {season} demandée" if r.status_code in (200, 201) else f"❌ Échec : {r.text}")
    await call.answer()

# ──────────────────────────────
# MAIN
# ──────────────────────────────
async def main():
    await set_commands()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
