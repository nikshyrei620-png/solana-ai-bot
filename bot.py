import asyncio
import os
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.types import Message
from loguru import logger

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_KEY = os.getenv("GROQ_API_KEY")

if not BOT_TOKEN:
    logger.error("BOT_TOKEN не найден!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

_history = {}

async def ask_ai(user_id: int, prompt: str) -> str:
    if not GROQ_KEY:
        return "❌ GROQ_API_KEY не настроен."
    hist = _history.get(user_id, [])[-10:]
    messages = [
        {"role": "system", "content": (
            "Ты — крипто-ассистент. Отвечай кратко (до 8 строк), с эмодзи. "
            "Не даёшь финансовых советов. Про мемкоины всегда упоминай риск."
        )}
    ] + hist + [{"role": "user", "content": prompt}]
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": "llama-3.3-70b-versatile", "messages": messages, "max_tokens": 400},
                timeout=30
            ) as r:
                data = await r.json()
                return data["choices"][0]["message"]["content"]
    except Exception as e:
        logger.error(f"AI error: {e}")
        return "❌ AI временно недоступен."

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🤖 <b>Solana AI Hunter</b>\n\n"
        "Напиши вопрос про крипту или мемкоин.\n"
        "Например: <i>«Что такое ликвидность?»</i>",
        parse_mode="HTML"
    )

@dp.message(F.text)
async def on_text(message: Message):
    user_id = message.from_user.id
    thinking = await message.answer("⏳ Думаю...")
    answer = await ask_ai(user_id, message.text)
    try: await thinking.delete()
    except: pass
    _history.setdefault(user_id, []).append({"role": "user", "content": message.text})
    _history[user_id].append({"role": "assistant", "content": answer})
    await message.answer(answer, parse_mode="HTML")

async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
