# Solana AI Hunter — AI chat + Fresh Pairs + Smart Money
import asyncio
import os
import time
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from loguru import logger

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_KEY = os.getenv("GROQ_API_KEY")

if not BOT_TOKEN:
    logger.error("BOT_TOKEN не найден!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

_history = {}

# --- AI (Groq, актуальная модель) ---
async def ask_ai(user_id: int, prompt: str) -> str:
    if not GROQ_KEY:
        return "❌ GROQ_API_KEY не настроен. Добавь переменную в Railway → Variables."
    hist = _history.get(user_id, [])[-10:]
    messages = [
        {"role": "system", "content": (
            "Ты — крипто-ассистент в Telegram-боте. Отвечай кратко (до 8 строк), с эмодзи. "
            "Не даёшь финансовых советов, только объясняешь факты. "
            "Про мемкоины всегда упоминай риск."
        )}
    ] + hist + [{"role": "user", "content": prompt}]
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": messages,
                    "max_tokens": 400
                },
                timeout=30
            ) as r:
                data = await r.json()
                if "choices" in data:
                    return data["choices"][0]["message"]["content"]
                err = data.get("error", {}).get("message", str(data))
                logger.error(f"Groq error: {err}")
                return f"❌ Ошибка Groq: {err}"
    except Exception as e:
        logger.error(f"AI error: {e}")
        return f"❌ AI error: {e}"

# --- Свежие пары Solana ---
async def fetch_new_pairs():
    """Свежие пары Solana из DexScreener token-profiles."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=10) as r:
                profiles = await r.json()
        logger.info(f"Profiles count: {len(profiles) if isinstance(profiles, list) else 'not list'}")
        if not isinstance(profiles, list) or not profiles:
            return []
        now_ms = time.time() * 1000
        fresh = []
        async with aiohttp.ClientSession() as session:
            for prof in profiles[:30]:
                if prof.get("chainId") not in ("solana", None):
                    continue
                addr = prof.get("tokenAddress")
                if not addr:
                    continue
                async with session.get(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=10) as r2:
                    tdata = await r2.json()
                pairs = tdata.get("pairs") or []
                for p in pairs:
                    created = p.get("pairCreatedAt")
                    if not created:
                        continue
                    age = (now_ms - created) / 1000
                    fresh.append({
                        "address": p.get("pairAddress"),
                        "symbol": (p.get("baseToken") or {}).get("symbol", "?"),
                        "liquidity": (p.get("liquidity") or {}).get("usd", 0) or 0,
                        "price": p.get("priceUsd") or "0",
                        "age_sec": int(age),
                    })
                    break
        logger.info(f"Fresh pairs found: {len(fresh)}")
        return sorted(fresh, key=lambda x: x["age_sec"])[:10]
    except Exception as e:
        logger.error(f"new pairs error: {e}")
        return []

# --- Smart Money ---
async def fetch_smart_money():
    """Smart Money — топ по объёму 1ч из token-profiles."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get("https://api.dexscreener.com/token-profiles/latest/v1", timeout=10) as r:
                profiles = await r.json()
        if not isinstance(profiles, list) or not profiles:
            return []
        out = []
        async with aiohttp.ClientSession() as session:
            for prof in profiles[:30]:
                if prof.get("chainId") not in ("solana", None):
                    continue
                addr = prof.get("tokenAddress")
                if not addr:
                    continue
                async with session.get(f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=10) as r2:
                    tdata = await r2.json()
                pairs = tdata.get("pairs") or []
                best = None
                for p in pairs:
                    vol = p.get("volume") or {}
                    h1 = vol.get("h1", 0) or 0
                    ch = (p.get("priceChange") or {}).get("h1", 0) or 0
                    liq = (p.get("liquidity") or {}).get("usd", 0) or 0
                    if h1 > 0 and liq > 5_000:
                        item = {
                            "symbol": (p.get("baseToken") or {}).get("symbol", "?"),
                            "price": p.get("priceUsd") or "0",
                            "change_h1": ch,
                            "vol_h1": h1,
                            "address": p.get("pairAddress"),
                        }
                        if not best or item["vol_h1"] > best["vol_h1"]:
                            best = item
                if best:
                    out.append(best)
        return sorted(out, key=lambda x: x["vol_h1"], reverse=True)[:10]
    except Exception as e:
        logger.error(f"smart money error: {e}")
        return []

# --- Handlers ---
@dp.message(CommandStart())
async def start(message: Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🆕 Свежие пары", callback_data="new_pairs")],
        [InlineKeyboardButton(text="🐋 Smart Money", callback_data="smart_money")],
        [InlineKeyboardButton(text="🤖 Спросить AI", callback_data="ai_help")]
    ])
    await message.answer(
        "🤖 <b>Solana AI Hunter</b>\n\n"
        "Выбери раздел или просто напиши вопрос про крипту/мемкоин.",
        reply_markup=kb,
        parse_mode="HTML"
    )

@dp.callback_query(F.data == "ai_help")
async def ai_help(callback: CallbackQuery):
    await callback.message.answer("✍️ Напиши свой вопрос про крипту или мемкоин.")
    await callback.answer()

@dp.callback_query(F.data == "new_pairs")
async def new_pairs_menu(callback: CallbackQuery):
    pairs = await fetch_new_pairs()
    if not pairs:
        text = "🆕 <b>Свежие пары</b>\n\nПока нет новых пар."
    else:
        text = "🆕 <b>Самые свежие пары</b>\n━━━━━━━━━━━━━\n\n"
        for p in pairs:
            age_min = p['age_sec'] // 60
            age_str = f"{age_min} мин" if age_min < 60 else f"{age_min // 60} ч"
            text += (
                f"🪙 <b>{p['symbol']}</b> · <i>{age_str}</i>\n"
                f"💵 <code>${p['price']}</code>\n"
                f"💧 Ликв: <code>${p['liquidity']:,.0f}</code>\n"
                f"🔗 <a href='https://dexscreener.com/solana/{p['address']}'>DexScreener</a>\n\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="new_pairs")]
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
    await callback.answer()

@dp.callback_query(F.data == "smart_money")
async def smart_money_menu(callback: CallbackQuery):
    items = await fetch_smart_money()
    if not items:
        text = "🐋 <b>Smart Money</b>\n\nПока нет активных токенов."
    else:
        text = "🐋 <b>Smart Money (по объёму 1ч)</b>\n━━━━━━━━━━━━━\n\n"
        for it in items:
            text += (
                f"🚀 <b>{it['symbol']}</b> · <b>{it['change_h1']:+.1f}%</b>\n"
                f"💵 <code>${it['price']}</code>\n"
                f"📊 Объём 1ч: <code>${it['vol_h1']:,.0f}</code>\n"
                f"🔗 <a href='https://dexscreener.com/solana/{it['address']}'>DexScreener</a>\n\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔄 Обновить", callback_data="smart_money")]
    ])
    await callback.message.answer(text, reply_markup=kb, parse_mode="HTML", disable_web_page_preview=True)
    await callback.answer()

@dp.message(F.text)
async def on_text(message: Message):
    user_id = message.from_user.id
    thinking = await message.answer("⏳ Думаю...")
    answer = await ask_ai(user_id, message.text)
    try:
        await thinking.delete()
    except:
        pass
    _history.setdefault(user_id, []).append({"role": "user", "content": message.text})
    _history[user_id].append({"role": "assistant", "content": answer})
    await message.answer(answer, parse_mode="HTML")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
