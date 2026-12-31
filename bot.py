# Solana Crypto Scout — AI + New Pairs + Smart Money + Alerts + i18n
import asyncio
import os
import time
import aiohttp
import aiosqlite
from datetime import datetime
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_KEY = os.getenv("GROQ_API_KEY")
DB_PATH = "scout.db"

if not BOT_TOKEN:
    logger.error("BOT_TOKEN не найден!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler()
_history = {}

IMG_MAIN = "https://images.unsplash.com/photo-1618005182384-a83a8bd57fbe?q=80&w=1000&auto=format&fit=crop"
IMG_NEW = "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?q=80&w=1000&auto=format&fit=crop"
IMG_WHALE = "https://images.unsplash.com/photo-1568430462989-44163eb1752f?q=80&w=1000&auto=format&fit=crop"
IMG_TOP = "https://images.unsplash.com/photo-1621761191319-c6fb62004040?q=80&w=1000&auto=format&fit=crop"
IMG_LANG = "https://images.unsplash.com/photo-1451187580459-43490279c0fa?q=80&w=1000&auto=format&fit=crop"

class NewPairAlertState(StatesGroup):
    waiting_liq = State()

TEXTS = {
    "ru": {
        "start_title": "🤖 <b>Solana Crypto Scout</b>",
        "start_sub": "Твой AI-разведчик по Solana и мемкоинам.\n\n📊 Выбери раздел ниже.",
        "btn_new": "🆕 Свежие пары",
        "btn_smart": "🐋 Smart Money",
        "btn_ai": "🤖 Спросить AI",
        "btn_top_vol": "📊 Топ объём 1ч",
        "btn_top_gain": "🚀 Топ рост 1ч",
        "btn_top_loss": "🩸 Топ падение 1ч",
        "btn_alert": "🔔 Следить за новыми",
        "btn_lang": "🌐 Язык",
        "btn_back": "⬅️ Назад",
        "btn_refresh": "🔄 Обновить",
        "ai_help": "✍️ Напиши свой вопрос про крипту или мемкоин.",
        "ai_thinking": "⏳ Думаю...",
        "filter_title": "⏱ <b>Фильтр по возрасту</b>\n\nВыбери максимальный возраст пары:",
        "age_5": "⏱ <5 мин", "age_15": "⏱ <15 мин",
        "age_60": "⏱ <1 час", "age_1440": "⏱ <24 часа",
        "new_title": "🆕 <b>Свежие пары</b>",
        "new_empty": "🆕 <b>Свежие пары</b>\n\nЗа выбранный возраст пар не найдено.\nПопробуй увеличить возраст или нажми «⏱ Фильтр по возрасту».",
        "smart_title": "🐋 <b>Smart Money (по объёму 1ч)</b>",
        "smart_empty": "🐋 <b>Smart Money</b>\n\nПока нет активных токенов (ликв > $10k и рост > 0).",
        "top_vol_title": "📊 <b>Топ по объёму 1ч</b>",
        "top_gain_title": "🚀 <b>Топ по росту 1ч</b>",
        "top_loss_title": "🩸 <b>Топ по падению 1ч</b>",
        "alert_title": "🔔 <b>Следить за новыми парами</b>",
        "alert_intro": "🔔 <b>Следить за новыми парами</b>\n\n"
                       "Я буду присылать новые пары каждые 5 минут.\n\n"
                       "💧 <b>Ликвидность</b> — это сколько денег в пуле токена.\n"
                       "Чем больше — тем меньше риск.\n\n"
                       "✍️ <b>Введи минимальную ликвидность в $</b>\n"
                       "Например: <code>500</code> или <code>5000</code>",
        "alert_ask_liq": "✍️ Введи число (например 500):",
        "alert_invalid": "❌ Это не число. Введи, например: <code>500</code>",
        "alert_set": "✅ <b>Алерт установлен!</b>\n\n"
                     "💧 Ликвидность: > <code>${liq}</code>\n"
                     "⏱ Проверка: каждые 5 минут\n\n"
                     "Я пришлю сообщение, когда появится новая пара с ликвидностью выше ${liq}.",
        "alert_set_active": "🔔 <b>Твой алерт активен</b>\n\n"
                            "💧 Ликвидность: > <code>${liq}</code>\n"
                            "⏱ Проверка: каждые 5 минут",
        "alert_none": "❌ Нет активных алертов.",
        "alert_stop": "⏹ Остановить",
        "alert_delete": "🗑 Удалить",
        "alert_stopped": "⏹ Алерт остановлен.",
        "alert_deleted": "🗑 Алерт удалён.",
        "risk_low": "🟢 Низкий риск",
        "risk_med": "🟡 Средний риск",
        "risk_high": "🔴 Высокий риск",
        "risk_line": "🎯 Риск: {risk}\n💧 Ликв: <code>${liq:,.0f}</code>\n📊 Объём 1ч: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 Язык изменён!",
        "choose_lang": "🌐 <b>Выбери язык:</b>",
        "invalid_num": "❌ Введи число.",
        "menu_hint": "💡 Нажми «🔔 Следить за новыми» — бот будет присылать новые пары каждые 5 минут.",
        "filter_applied": "⏱ Возраст: {age}",
    },
    "en": {
        "start_title": "🤖 <b>Solana Crypto Scout</b>",
        "start_sub": "Your AI scout for Solana and memecoins.\n\n📊 Choose a section below.",
        "btn_new": "🆕 New Pairs",
        "btn_smart": "🐋 Smart Money",
        "btn_ai": "🤖 Ask AI",
        "btn_top_vol": "📊 Top Vol 1h",
        "btn_top_gain": "🚀 Top Gain 1h",
        "btn_top_loss": "🩸 Top Loss 1h",
        "btn_alert": "🔔 Watch New",
        "btn_lang": "🌐 Language",
        "btn_back": "⬅️ Back",
        "btn_refresh": "🔄 Refresh",
        "ai_help": "✍️ Ask a question about crypto or memecoins.",
        "ai_thinking": "⏳ Thinking...",
        "filter_title": "⏱ <b>Age filter</b>\n\nChoose max pair age:",
        "age_5": "⏱ <5 min", "age_15": "⏱ <15 min",
        "age_60": "⏱ <1 hour", "age_1440": "⏱ <24 hours",
        "new_title": "🆕 <b>Fresh pairs</b>",
        "new_empty": "🆕 <b>Fresh pairs</b>\n\nNo pairs found for this age.\nTry a larger age or press «⏱ Age filter».",
        "smart_title": "🐋 <b>Smart Money (by 1h volume)</b>",
        "smart_empty": "🐋 <b>Smart Money</b>\n\nNo active tokens (liq > $10k and gain > 0).",
        "top_vol_title": "📊 <b>Top by volume 1h</b>",
        "top_gain_title": "🚀 <b>Top gainers 1h</b>",
        "top_loss_title": "🩸 <b>Top losers 1h</b>",
        "alert_title": "🔔 <b>Watch new pairs</b>",
        "alert_intro": "🔔 <b>Watch new pairs</b>\n\n"
                       "I'll send new pairs every 5 minutes.\n\n"
                       "💧 <b>Liquidity</b> — how much money is in the token pool.\n"
                       "More = less risk.\n\n"
                       "✍️ <b>Enter minimum liquidity in $</b>\n"
                       "Example: <code>500</code> or <code>5000</code>",
        "alert_ask_liq": "✍️ Enter a number (e.g. 500):",
        "alert_invalid": "❌ Not a number. Enter e.g. <code>500</code>",
        "alert_set": "✅ <b>Alert set!</b>\n\n"
                     "💧 Liquidity: > <code>${liq}</code>\n"
                     "⏱ Check: every 5 minutes\n\n"
                     "I'll message you when a new pair appears with liquidity above ${liq}.",
        "alert_set_active": "🔔 <b>Your alert is active</b>\n\n"
                            "💧 Liquidity: > <code>${liq}</code>\n"
                            "⏱ Check: every 5 minutes",
        "alert_none": "❌ No active alerts.",
        "alert_stop": "⏹ Stop",
        "alert_delete": "🗑 Delete",
        "alert_stopped": "⏹ Alert stopped.",
        "alert_deleted": "🗑 Alert deleted.",
        "risk_low": "🟢 Low risk",
        "risk_med": "🟡 Medium risk",
        "risk_high": "🔴 High risk",
        "risk_line": "🎯 Risk: {risk}\n💧 Liq: <code>${liq:,.0f}</code>\n📊 Vol 1h: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 Language changed!",
        "choose_lang": "🌐 <b>Choose language:</b>",
        "invalid_num": "❌ Enter a number.",
        "menu_hint": "💡 Press «🔔 Watch New» — the bot will send new pairs every 5 minutes.",
        "filter_applied": "⏱ Age: {age}",
    },
    "es": {
        "start_title": "🤖 <b>Solana Crypto Scout</b>",
        "start_sub": "Tu explorador de Solana y memecoins.\n\n📊 Elige una sección abajo.",
        "btn_new": "🆕 Nuevos pares",
        "btn_smart": "🐋 Smart Money",
        "btn_ai": "🤖 Preguntar AI",
        "btn_top_vol": "📊 Top Vol 1h",
        "btn_top_gain": "🚀 Top Subida 1h",
        "btn_top_loss": "🩸 Top Bajada 1h",
        "btn_alert": "🔔 Vigilar nuevos",
        "btn_lang": "🌐 Idioma",
        "btn_back": "⬅️ Atrás",
        "btn_refresh": "🔄 Actualizar",
        "ai_help": "✍️ Pregunta sobre cripto o memecoins.",
        "ai_thinking": "⏳ Pensando...",
        "filter_title": "⏱ <b>Filtro de edad</b>\n\nElige edad máxima:",
        "age_5": "⏱ <5 min", "age_15": "⏱ <15 min",
        "age_60": "⏱ <1 hora", "age_1440": "⏱ <24 horas",
        "new_title": "🆕 <b>Pares nuevos</b>",
        "new_empty": "🆕 <b>Pares nuevos</b>\n\nNo se encontraron pares para esta edad.\nPrueba una edad mayor o pulsa «⏱ Filtro de edad».",
        "smart_title": "🐋 <b>Smart Money (volumen 1h)</b>",
        "smart_empty": "🐋 <b>Smart Money</b>\n\nSin tokens activos (liq > $10k y subida > 0).",
        "top_vol_title": "📊 <b>Top por volumen 1h</b>",
        "top_gain_title": "🚀 <b>Top subidas 1h</b>",
        "top_loss_title": "🩸 <b>Top bajadas 1h</b>",
        "alert_title": "🔔 <b>Vigilar nuevos pares</b>",
        "alert_intro": "🔔 <b>Vigilar nuevos pares</b>\n\n"
                       "Te enviaré nuevos pares cada 5 minutos.\n\n"
                       "💧 <b>Liquidez</b> — cuánto dinero hay en el pool.\n"
                       "Más = menos riesgo.\n\n"
                       "✍️ <b>Ingresa liquidez mínima en $</b>\n"
                       "Ejemplo: <code>500</code> o <code>5000</code>",
        "alert_ask_liq": "✍️ Ingresa un número (ej. 500):",
        "alert_invalid": "❌ No es un número. Ingresa ej. <code>500</code>",
        "alert_set": "✅ <b>¡Alerta activada!</b>\n\n"
                     "💧 Liquidez: > <code>${liq}</code>\n"
                     "⏱ Revisión: cada 5 minutos\n\n"
                     "Te avisaré cuando aparezca un nuevo par con liquidez mayor a ${liq}.",
        "alert_set_active": "🔔 <b>Tu alerta está activa</b>\n\n"
                            "💧 Liquidez: > <code>${liq}</code>\n"
                            "⏱ Revisión: cada 5 minutos",
        "alert_none": "❌ Sin alertas activas.",
        "alert_stop": "⏹ Detener",
        "alert_delete": "🗑 Eliminar",
        "alert_stopped": "⏹ Alerta detenida.",
        "alert_deleted": "🗑 Alerta eliminada.",
        "risk_low": "🟢 Riesgo bajo",
        "risk_med": "🟡 Riesgo medio",
        "risk_high": "🔴 Riesgo alto",
        "risk_line": "🎯 Riesgo: {risk}\n💧 Liq: <code>${liq:,.0f}</code>\n📊 Vol 1h: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 ¡Idioma cambiado!",
        "choose_lang": "🌐 <b>Elige idioma:</b>",
        "invalid_num": "❌ Ingresa un número.",
        "menu_hint": "💡 Pulsa «🔔 Vigilar nuevos» — el bot enviará nuevos pares cada 5 minutos.",
        "filter_applied": "⏱ Edad: {age}",
    }
}
for _lc in ("ru", "es"):
    for _k, _v in TEXTS["en"].items():
        TEXTS[_lc].setdefault(_k, _v)

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            lang TEXT DEFAULT 'ru',
            age_filter_sec INTEGER DEFAULT 300,
            alert_liq REAL DEFAULT 0,
            alert_active INTEGER DEFAULT 0
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS seen_pairs (
            pair_address TEXT PRIMARY KEY,
            seen_at TEXT
        )""")
        # миграция для старых БД
        for m in [
            "ALTER TABLE users ADD COLUMN age_filter_sec INTEGER DEFAULT 300",
        ]:
            try: await db.execute(m)
            except: pass
        await db.commit()

async def get_user(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT lang, age_filter_sec, alert_liq, alert_active FROM users WHERE user_id = ?", (user_id,)) as cur:
            row = await cur.fetchone()
        if not row:
            await db.execute("INSERT INTO users (user_id) VALUES (?)", (user_id,))
            await db.commit()
            return {"lang": "ru", "age_filter_sec": 300, "alert_liq": 0, "alert_active": 0}
        return {"lang": row[0], "age_filter_sec": row[1] or 300, "alert_liq": row[2] or 0, "alert_active": row[3] or 0}

async def set_user_field(user_id: int, field: str, value):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        await db.commit()

def risk_level(liq: float, vol1h: float, age_sec: int, change1h: float) -> str:
    score = 0
    if liq < 5_000: score += 2
    elif liq < 20_000: score += 1
    if vol1h < 1_000: score += 2
    elif vol1h < 10_000: score += 1
    if age_sec < 3600: score += 2
    elif age_sec < 86400: score += 1
    if abs(change1h) > 80: score += 1
    if score >= 4: return "risk_high"
    if score >= 2: return "risk_med"
    return "risk_low"

def age_label(sec: int, lang: str) -> str:
    if sec <= 300: return TEXTS[lang]["age_5"]
    if sec <= 900: return TEXTS[lang]["age_15"]
    if sec <= 3600: return TEXTS[lang]["age_60"]
    return TEXTS[lang]["age_1440"]

def format_age(age_sec: int, lang: str) -> str:
    m = age_sec // 60
    if lang == "ru":
        if m < 60: return f"{m} мин"
        if m < 1440: return f"{m // 60} ч"
        return f"{m // 1440} д"
    else:
        if m < 60: return f"{m} min"
        if m < 1440: return f"{m // 60} h"
        return f"{m // 1440} d"

def parse_pair(p, now_ms: float):
    if p.get("chainId") != "solana":
        return None
    created = p.get("pairCreatedAt")
    age = ((now_ms - created) / 1000) if created else None
    if age is None:
        return None
    vol = p.get("volume") or {}
    liq = (p.get("liquidity") or {}).get("usd", 0) or 0
    ch = (p.get("priceChange") or {}).get("h1", 0) or 0
    return {
        "address": p.get("pairAddress"),
        "symbol": (p.get("baseToken") or {}).get("symbol", "?"),
        "price": p.get("priceUsd") or "0",
        "liquidity": liq,
        "vol_h1": vol.get("h1", 0) or 0,
        "vol_h24": vol.get("h24", 0) or 0,
        "change_h1": ch,
        "age_sec": int(age),
    }

async def fetch_all_pairs():
    """Комбинированный источник: search?q=solana + token-profiles."""
    now_ms = time.time() * 1000
    result = []
    seen = set()
    async with aiohttp.ClientSession() as session:
        # 1) search
        try:
            async with session.get("https://api.dexscreener.com/latest/dex/search?q=solana", timeout=15) as r:
                data = await r.json()
            for p in (data.get("pairs") or []):
                item = parse_pair(p, now_ms)
                if item and item["address"] and item["address"] not in seen:
                    seen.add(item["address"]); result.append(item)
        except Exception as e:
            logger.error(f"search error: {e}")
        # 2) token-profiles
        try:
            async with session.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=10) as r:
                profiles = await r.json()
            if isinstance(profiles, list):
                for prof in profiles[:30]:
                    if prof.get("chainId") not in ("solana", None):
                        continue
                    addr = prof.get("tokenAddress")
                    if not addr:
                        continue
                    try:
                        async with session.get(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=10) as r2:
                            tdata = await r2.json()
                    except:
                        continue
                    for p in (tdata.get("pairs") or []):
                        item = parse_pair(p, now_ms)
                        if item and item["address"] and item["address"] not in seen:
                            seen.add(item["address"]); result.append(item)
                            break
        except Exception as e:
            logger.error(f"profiles error: {e}")
    return result

async def ask_ai(user_id: int, prompt: str, lang: str) -> str:
    if not GROQ_KEY:
        return "❌ GROQ_API_KEY не настроен."
    hist = _history.get(user_id, [])[-10:]
    lang_name = {"ru": "Russian", "en": "English", "es": "Spanish"}.get(lang, "English")
    messages = [
        {"role": "system", "content": (
            f"You are a crypto assistant in the Solana Crypto Scout bot. Answer in {lang_name}. "
            "Be concise (max 8 lines), with emojis. Never give financial advice. "
            "Always mention risk for memecoins."
        )}
    ] + hist + [{"role": "user", "content": prompt}]
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": "openai/gpt-oss-120b", "messages": messages, "max_tokens": 400},
                timeout=30
            ) as r:
                data = await r.json()
                if "choices" in data:
                    return data["choices"][0]["message"]["content"]
                return f"❌ Groq: {data.get('error', {}).get('message', str(data))}"
    except Exception as e:
        logger.error(f"AI error: {e}")
        return f"❌ AI error: {e}"

async def send_menu(callback: CallbackQuery, text: str, kb: InlineKeyboardMarkup, img: str = IMG_MAIN):
    try: await callback.message.delete()
    except: pass
    try:
        await bot.send_photo(callback.from_user.id, photo=img, caption=text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await bot.send_message(callback.from_user.id, text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)

async def build_main_kb(lang: str):
    t = TEXTS[lang]
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_new"], callback_data="new_pairs"),
         InlineKeyboardButton(text=t["btn_smart"], callback_data="smart_money")],
        [InlineKeyboardButton(text=t["btn_top_vol"], callback_data="top_vol"),
         InlineKeyboardButton(text=t["btn_top_gain"], callback_data="top_gain")],
        [InlineKeyboardButton(text=t["btn_top_loss"], callback_data="top_loss"),
         InlineKeyboardButton(text=t["btn_alert"], callback_data="alert_new")],
        [InlineKeyboardButton(text=t["btn_lang"], callback_data="change_lang"),
         InlineKeyboardButton(text=t["btn_ai"], callback_data="ai_help")]
    ])

@dp.message(CommandStart())
async def start(message: Message):
    user = await get_user(message.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    caption = f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}"
    kb = await build_main_kb(lang)
    try:
        await message.answer_photo(photo=IMG_MAIN, caption=caption, reply_markup=kb, parse_mode="HTML")
    except:
        await message.answer(caption, reply_markup=kb, parse_mode="HTML")

@dp.callback_query(F.data == "main_menu")
async def back_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    await send_menu(callback, f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}", await build_main_kb(lang), IMG_MAIN)
    await callback.answer()

@dp.callback_query(F.data == "ai_help")
async def ai_help(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    await callback.message.answer(TEXTS[user["lang"]]["ai_help"])
    await callback.answer()

@dp.callback_query(F.data == "change_lang")
async def change_lang(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang_ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang_en")],
        [InlineKeyboardButton(text="🇪🇸 Español", callback_data="setlang_es")],
        [InlineKeyboardButton(text="⬅️", callback_data="main_menu")]
    ])
    await send_menu(callback, TEXTS["en"]["choose_lang"], kb, IMG_LANG)
    await callback.answer()

@dp.callback_query(F.data.startswith("setlang_"))
async def setlang(callback: CallbackQuery):
    lang = callback.data.split("_")[1]
    await set_user_field(callback.from_user.id, "lang", lang)
    await callback.answer(TEXTS[lang]["lang_set"], show_alert=True)
    t = TEXTS[lang]
    await send_menu(callback, f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}", await build_main_kb(lang), IMG_MAIN)

# --- New pairs ---
@dp.callback_query(F.data == "new_pairs")
async def new_pairs_handler(callback: CallbackQuery, state: FSMContext):
    """Показывает экран фильтра по возрасту."""
    await state.clear()
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["age_5"], callback_data="age_300"),
         InlineKeyboardButton(text=t["age_15"], callback_data="age_900")],
        [InlineKeyboardButton(text=t["age_60"], callback_data="age_3600"),
         InlineKeyboardButton(text=t["age_1440"], callback_data="age_86400")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    await send_menu(callback, t["filter_title"], kb, IMG_NEW)
    await callback.answer()

@dp.callback_query(F.data.startswith("age_"))
async def set_age_filter(callback: CallbackQuery, state: FSMContext):
    sec = int(callback.data.split("_")[1])
    await set_user_field(callback.from_user.id, "age_filter_sec", sec)
    user = await get_user(callback.from_user.id)
    await show_new_pairs(callback, user)
    await callback.answer("✅")

@dp.callback_query(F.data == "new_pairs_refresh")
async def new_pairs_refresh(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    await show_new_pairs(callback, user)
    await callback.answer()

async def show_new_pairs(callback: CallbackQuery, user: dict):
    max_age = user["age_filter_sec"]
    lang = user["lang"]; t = TEXTS[lang]
    all_pairs = await fetch_all_pairs()
    pairs = [p for p in all_pairs if p["age_sec"] < max_age]
    pairs.sort(key=lambda x: x["age_sec"])
    age_str = format_age(max_age, lang)
    header = f"{t['new_title']}\n<i>{t['filter_applied'].format(age=age_str)}</i>\n━━━━━━━━━━━━━\n\n"
    if not pairs:
        text = header + t["new_empty"]
    else:
        text = header
        for p in pairs[:10]:
            a = format_age(p["age_sec"], lang)
            risk = t[risk_level(p["liquidity"], p["vol_h1"], p["age_sec"], p["change_h1"])]
            text += (
                f"🪙 <b>{p['symbol']}</b> · <i>{a}</i>\n"
                f"💵 <code>${p['price']}</code>\n"
                f"{t['risk_line'].format(risk=risk, liq=p['liquidity'], vol=p['vol_h1'])}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{p['address']}'>DexScreener</a>\n\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_refresh"], callback_data="new_pairs_refresh")],
        [InlineKeyboardButton(text=t["filter_title"].split("\n")[0].replace("<b>", "").replace("</b>", ""), callback_data="new_pairs")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    await send_menu(callback, text, kb, IMG_NEW)

# --- Smart Money ---
@dp.callback_query(F.data == "smart_money")
async def smart_money_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]; t = TEXTS[lang]
    pairs = await fetch_all_pairs()
    filtered = [p for p in pairs if p["vol_h1"] > 0 and p["liquidity"] > 10_000 and p["change_h1"] > 0]
    filtered.sort(key=lambda x: x["vol_h1"], reverse=True)
    filtered = filtered[:10]
    if not filtered:
        text = t["smart_empty"]
    else:
        text = t["smart_title"] + "\n━━━━━━━━━━━━━\n\n"
        for it in filtered:
            risk = t[risk_level(it["liquidity"], it["vol_h1"], it["age_sec"], it["change_h1"])]
            text += (
                f"🚀 <b>{it['symbol']}</b> · <b>{it['change_h1']:+.1f}%</b>\n"
                f"💵 <code>${it['price']}</code>\n"
                f"📊 Vol 1h: <code>${it['vol_h1']:,.0f}</code>\n"
                f"{t['risk_line'].format(risk=risk, liq=it['liquidity'], vol=it['vol_h1'])}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{it['address']}'>DexScreener</a>\n\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_refresh"], callback_data="smart_money")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    await send_menu(callback, text, kb, IMG_WHALE)
    await callback.answer()

# --- Top lists ---
async def show_top(callback: CallbackQuery, title_key: str, sort_key: str, reverse: bool, img: str):
    user = await get_user(callback.from_user.id)
    lang = user["lang"]; t = TEXTS[lang]
    pairs = await fetch_all_pairs()
    filtered = [p for p in pairs if p["liquidity"] > 5_000]
    filtered.sort(key=lambda x: x[sort_key], reverse=reverse)
    filtered = filtered[:10]
    text = t[title_key] + "\n━━━━━━━━━━━━━\n\n"
    if not filtered:
        text += "—"
    else:
        for it in filtered:
            text += (
                f"🪙 <b>{it['symbol']}</b>\n"
                f"💵 <code>${it['price']}</code>\n"
                f"📊 {it['change_h1']:+.1f}% · Vol 1h ${it['vol_h1']:,.0f}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{it['address']}'>DexScreener</a>\n\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    await send_menu(callback, text, kb, img)
    await callback.answer()

@dp.callback_query(F.data == "top_vol")
async def top_vol(callback: CallbackQuery):
    await show_top(callback, "top_vol_title", "vol_h1", True, IMG_TOP)

@dp.callback_query(F.data == "top_gain")
async def top_gain(callback: CallbackQuery):
    await show_top(callback, "top_gain_title", "change_h1", True, IMG_TOP)

@dp.callback_query(F.data == "top_loss")
async def top_loss(callback: CallbackQuery):
    await show_top(callback, "top_loss_title", "change_h1", False, IMG_TOP)

# --- Alerts ---
@dp.callback_query(F.data == "alert_new")
async def alert_new_start(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    if user["alert_active"]:
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=t["alert_stop"], callback_data="alert_stop")],
            [InlineKeyboardButton(text=t["alert_delete"], callback_data="alert_delete")],
            [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
        ])
        await send_menu(callback, t["alert_set_active"].format(liq=f"{user['alert_liq']:,.0f}"), kb, IMG_NEW)
        await callback.answer(); return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    try: await callback.message.delete()
    except: pass
    msg = await callback.message.answer(t["alert_intro"], reply_markup=kb, parse_mode="HTML")
    await state.update_data(prompt_id=msg.message_id)
    await state.set_state(NewPairAlertState.waiting_liq)
    await callback.answer()

@dp.message(NewPairAlertState.waiting_liq)
async def alert_new_liq(message: Message, state: FSMContext):
    user = await get_user(message.from_user.id)
    t = TEXTS[user["lang"]]
    try:
        val = float(message.text.replace(",", ".").replace("$", ""))
        if val <= 0: raise ValueError
    except:
        await message.answer(t["alert_invalid"], parse_mode="HTML")
        return
    data = await state.get_data()
    if data.get("prompt_id"):
        try: await bot.delete_message(message.chat.id, data["prompt_id"])
        except: pass
    try: await message.delete()
    except: pass
    await set_user_field(message.from_user.id, "alert_liq", val)
    await set_user_field(message.from_user.id, "alert_active", 1)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["alert_stop"], callback_data="alert_stop")],
        [InlineKeyboardButton(text=t["alert_delete"], callback_data="alert_delete")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")]
    ])
    await message.answer(t["alert_set"].format(liq=f"{val:,.0f}"), reply_markup=kb, parse_mode="HTML")
    await state.clear()

@dp.callback_query(F.data == "alert_stop")
async def alert_stop(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    await set_user_field(callback.from_user.id, "alert_active", 0)
    await callback.answer(t["alert_stopped"], show_alert=True)
    await send_menu(callback, f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}", await build_main_kb(user["lang"]), IMG_MAIN)

@dp.callback_query(F.data == "alert_delete")
async def alert_delete(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    await set_user_field(callback.from_user.id, "alert_active", 0)
    await set_user_field(callback.from_user.id, "alert_liq", 0)
    await callback.answer(t["alert_deleted"], show_alert=True)
    await send_menu(callback, f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}", await build_main_kb(user["lang"]), IMG_MAIN)

# --- Auto notify ---
async def auto_notify_new():
    try:
        pairs = await fetch_all_pairs()
        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute("SELECT user_id, lang, alert_liq FROM users WHERE alert_active = 1") as cur:
                users = await cur.fetchall()
        if not users: return
        now_iso = datetime.utcnow().isoformat()
        for uid, lang, liq in users:
            new_for_user = []
            for p in pairs:
                if p["liquidity"] < liq: continue
                async with aiosqlite.connect(DB_PATH) as db:
                    async with db.execute("SELECT 1 FROM seen_pairs WHERE pair_address = ?", (p["address"],)) as cur:
                        seen = await cur.fetchone()
                if seen: continue
                new_for_user.append(p)
            if not new_for_user: continue
            t = TEXTS[lang]
            text = f"{t['new_title']}\n━━━━━━━━━━━━━\n\n"
            for p in new_for_user[:5]:
                a = format_age(p["age_sec"], lang)
                risk = t[risk_level(p["liquidity"], p["vol_h1"], p["age_sec"], p["change_h1"])]
                text += (
                    f"🪙 <b>{p['symbol']}</b> · {a}\n"
                    f"💵 <code>${p['price']}</code>\n"
                    f"{t['risk_line'].format(risk=risk, liq=p['liquidity'], vol=p['vol_h1'])}\n"
                    f"🔗 <a href='https://dexscreener.com/solana/{p['address']}'>DexScreener</a>\n\n"
                )
                async with aiosqlite.connect(DB_PATH) as db:
                    await db.execute("INSERT OR IGNORE INTO seen_pairs (pair_address, seen_at) VALUES (?, ?)", (p["address"], now_iso))
                    await db.commit()
            try:
                await bot.send_message(uid, text, parse_mode="HTML", disable_web_page_preview=True)
            except: pass
    except Exception as e:
        logger.error(f"auto notify error: {e}")

@dp.message(F.text)
async def on_text(message: Message):
    user = await get_user(message.from_user.id)
    lang = user["lang"]; t = TEXTS[lang]
    thinking = await message.answer(t["ai_thinking"])
    answer = await ask_ai(message.from_user.id, message.text, lang)
    try: await thinking.delete()
    except: pass
    _history.setdefault(message.from_user.id, []).append({"role": "user", "content": message.text})
    _history[message.from_user.id].append({"role": "assistant", "content": answer})
    await message.answer(answer, parse_mode="HTML")

async def main():
    await init_db()
    scheduler.add_job(auto_notify_new, "interval", minutes=5)
    scheduler.start()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
