# Solana Crypto Scout — Premium Edition + /stats
import asyncio
import os
import time
import re
import html
import aiohttp
import aiosqlite
from datetime import datetime, timezone, timedelta
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command, StateFilter
from aiogram.types import (
    Message, InlineKeyboardMarkup, InlineKeyboardButton,
    CallbackQuery, LabeledPrice, PreCheckoutQuery, BotCommand
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from loguru import logger

BOT_TOKEN = os.getenv("BOT_TOKEN")
GROQ_KEY = os.getenv("GROQ_API_KEY")
ADMIN_IDS = [int(x) for x in os.getenv("ADMIN_IDS", "").replace(" ", "").split(",") if x.isdigit()]
DB_PATH = "scout.db"

PREMIUM_MONTH_DAYS = 30
PREMIUM_YEAR_DAYS = 365
PREMIUM_MONTH_STARS = 100
PREMIUM_YEAR_STARS = 800
TRIAL_HOURS = 48

BASE58_RE = re.compile(r'^[1-9A-HJ-NP-Za-km-z]{32,44}$')
RUGCHECK_API = "https://api.rugcheck.xyz/v1/tokens/{mint}/report"
DEX_TOKEN_API = "https://api.dexscreener.com/latest/dex/tokens/{mint}"

if not BOT_TOKEN:
    logger.error("BOT_TOKEN не найден!")
    exit(1)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
scheduler = AsyncIOScheduler()

GROQ_MODELS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
_AI_RATE = {}
AI_RATE_FREE = 10
AI_RATE_PREMIUM = 100
AI_RATE_WINDOW = 60

_PAIRS_CACHE = {"ts": 0.0, "data": []}
PAIRS_TTL = 60

_SCAN_CACHE = {}
SCAN_TTL = 300

IMG_MAIN = "https://images.unsplash.com/photo-1451187580459-43490279c0fa?q=80&w=1000&auto=format&fit=crop"
IMG_NEW = "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?q=80&w=1000&auto=format&fit=crop"
IMG_WHALE = "https://images.unsplash.com/photo-1568430462989-44163eb1752f?q=80&w=1000&auto=format&fit=crop"
IMG_TOP = "https://images.unsplash.com/photo-1621761191319-c6fb62004040?q=80&w=1000&auto=format&fit=crop"
IMG_LANG = "https://images.unsplash.com/photo-1451187580459-43490279c0fa?q=80&w=1000&auto=format&fit=crop"
IMG_PREMIUM = "https://images.unsplash.com/photo-1621504450181-5d356f61d307?q=80&w=1000&auto=format&fit=crop"
IMG_SCAN = "https://images.unsplash.com/photo-1639762681485-074b7f938ba0?q=80&w=1000&auto=format&fit=crop"


class NewPairAlertState(StatesGroup):
    waiting_liq = State()


class ScanState(StatesGroup):
    waiting_mint = State()


TEXTS = {
    "ru": {
        "welcome_title": "🚀 <b>Solana Crypto Scout</b>",
        "welcome_line": "━━━━━━━━━━━━━",
        "welcome_greeting": "👋 <b>Привет, {name}!</b>",
        "welcome_features": (
            "📈 Свежие пары Solana и алерты\n"
            "🐋 Smart Money сигналы\n"
            "🤖 AI-анализ токенов\n"
            "🔬 Проверка токена на скам"
        ),
        "welcome_choose_lang": "🌐 <b>Выбери язык, чтобы продолжить:</b>",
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
        "btn_premium": "⭐ Premium",
        "btn_scan": "🔬 Scan токена",
        "ai_help": "✍️ Напиши свой вопрос про крипту или мемкоин.",
        "ai_thinking": "⏳ Думаю...",
        "ai_rate_limit": "⏳ Слишком много вопросов. Подожди минуту.",
        "ai_too_long": "📏 Слишком длинный вопрос (макс. 1000 символов).",
        "filter_title": "⏱ <b>Фильтр по возрасту</b>\n\nВыбери максимальный возраст пары:",
        "filter_btn": "⏱ Фильтр по возрасту",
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
                       "Я буду присылать новые пары.\n\n"
                       "💧 <b>Ликвидность</b> — это сколько денег в пуле токена.\n"
                       "Чем больше — тем меньше риск.\n\n"
                       "✍️ <b>Введи минимальную ликвидность в $</b>\n"
                       "Например: <code>500</code> или <code>5000</code>",
        "alert_invalid": "❌ Это не число. Введи, например: <code>500</code>",
        "alert_set": "✅ <b>Алерт установлен!</b>\n\n"
                     "💧 Ликвидность: > <code>${liq}</code>\n\n"
                     "Я пришлю сообщение, когда появится новая пара с ликвидностью выше ${liq}.",
        "alerts_list_title": "🔔 <b>Твои алерты</b> ({count}/{max})\n\n",
        "alerts_list_item": "🔔 <b>#{id}</b> · 💧 > <code>${liq}</code>\n",
        "alerts_list_empty": "🔔 <b>Алертов нет</b>\n\nДобавь первый — я слежу за новыми парами.",
        "alert_add_new": "➕ Добавить алерт",
        "alert_del_btn": "🗑 Удалить #{id}",
        "alert_limit_free": "⚠️ <b>Лимит алертов (1).</b>\nКупи Premium — до 5 алертов и проверка раз в 1 минуту.",
        "alert_limit_max": "⚠️ Достигнут лимит алертов (5).",
        "alert_deleted": "🗑 Алерт удалён.",
        "risk_low": "🟢 Низкий риск",
        "risk_med": "🟡 Средний риск",
        "risk_high": "🔴 Высокий риск",
        "risk_line": "🎯 Риск: {risk}\n💧 Ликв: <code>${liq:,.0f}</code>\n📊 Объём 1ч: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 Язык изменён!",
        "choose_lang": "🌐 <b>Выбери язык:</b>",
        "menu_hint": "💡 Нажми «🔔 Следить за новыми» — бот будет присылать новые пары.",
        "filter_applied": "⏱ Возраст: {age}",
        "age_lt_min": "<1 мин", "age_min": "{m} мин", "age_h": "{h} ч", "age_d": "{d} д",
        "premium_sales": "⭐ <b>Solana Crypto Scout Premium</b>\n\n"
                         "<b>Что даёт Premium:</b>\n"
                         "🔔 До <b>5 алертов</b> одновременно (Free: 1)\n"
                         "⚡️ Проверка раз в <b>1 минуту</b> (Free: 5 мин)\n"
                         "🔬 <b>Token Scan</b> — проверка токена на скам (RugCheck)\n"
                         "🤖 <b>AI Analyst</b> — 100 вопросов/мин, контекст 20, знает данные токена\n\n"
                         "<b>Тарифы:</b>\n"
                         "📅 Месяц — 100 ⭐\n"
                         "📅 Год — 800 ⭐ <i>(экономия 33%)</i>\n\n"
                         "<i>Оплата через Telegram Stars ⭐</i>",
        "premium_active": "⭐ <b>Premium активен</b>\n\n📅 До: {until}\n⏳ Осталось дней: {days}\n\n"
                          "🔔 До 5 алертов\n⚡️ Проверка раз в 1 мин\n🔬 Token Scan\n🤖 AI Analyst",
        "premium_active_forever": "⭐ <b>Premium активен навсегда</b>",
        "premium_active_trial": "🎁 <b>Триал Premium</b>\n\n📅 До: {until}",
        "btn_pay_month": "💳 Месяц — 100 ⭐",
        "btn_pay_year": "💳 Год — 800 ⭐ (−33%)",
        "btn_trial": "🎁 Попробовать 48ч бесплатно",
        "premium_desc_month": "Premium на 30 дней: 5 алертов, проверка раз в 1 мин, Token Scan, AI Analyst",
        "premium_desc_year": "Premium на 365 дней: 5 алертов, проверка раз в 1 мин, Token Scan, AI Analyst (экономия 33%)",
        "premium_success": "🎉 <b>Premium активирован!</b>\n\n"
                           "<b>Что тебе теперь доступно:</b>\n"
                           "🔔 До <b>5 алертов</b> на новые пары\n"
                           "⚡️ Проверка алертов раз в <b>1 минуту</b>\n"
                           "🔬 <b>Token Scan</b> — проверка токена на скам\n"
                           "🤖 <b>AI Analyst</b> — 100 вопросов/мин, контекст 20, разбор токенов\n\n"
                           "📅 Действует до: <b>{until}</b>",
        "trial_started": "🎁 <b>Триал Premium на 48 часов активирован!</b>\n\n"
                         "Попробуй все Premium-фичи:\n"
                         "🔔 До 5 алертов\n⚡️ Проверка раз в 1 мин\n🔬 Token Scan\n🤖 AI Analyst\n\n"
                         "📅 Действует до: <b>{until}</b>",
        "trial_used": "❌ Триал уже был использован.",
        "premium_only": "🔒 <b>Это в Premium</b>\n\nОткрой Premium, чтобы получить доступ к этой функции.",
        "scan_prompt": "🔬 <b>Token Scan</b>\n\n✍️ Отправь mint-адрес токена:\n"
                       "Например: <code>So11111111111111111111111111111111111111112</code>\n\n"
                       "<i>Проверка через RugCheck</i>",
        "scan_invalid_mint": "❌ Неверный mint-адрес.",
        "scan_loading": "⏳ Сканирую токен...",
        "scan_error": "❌ Не удалось получить данные. Попробуй позже.",
        "scan_result": "🔬 <b>Token Scan</b>\n\n"
                       "🪙 <b>{symbol}</b>\n"
                       "📋 <code>{mint}</code>\n\n"
                       "{verdict}\n\n"
                       "🔐 LP locked: {lp_locked}\n"
                       "👥 Top-10 holders: {top10}\n"
                       "⚠️ Риски: {risks}\n\n"
                       "💧 Ликв: <code>${liq:,.0f}</code>\n"
                       "📊 Объём 1ч: <code>${vol:,.0f}</code>\n\n"
                       "🔗 <a href='https://dexscreener.com/solana/{mint}'>DexScreener</a> · "
                       "<a href='https://rugcheck.xyz/tokens/{mint}'>RugCheck</a>",
        "scan_verdict_good": "🟢 <b>Выглядит безопасно</b>",
        "scan_verdict_warn": "🟡 <b>Есть риски</b>",
        "scan_verdict_bad": "🔴 <b>Высокий риск</b>",
        "scan_verdict_unknown": "⚪️ Недостаточно данных",
        "scan_no_risks": "нет явных",
        "btn_scan_again": "🔬 Ещё раз",
        "stats_title": "📊 <b>Статистика Solana Crypto Scout</b>",
        "stats_users": "👥 Пользователей: <code>{n}</code>",
        "stats_premium": "⭐ Premium активных: <code>{n}</code>",
        "stats_trial": "🎁 Триал использовали: <code>{n}</code>",
        "stats_new24": "🆕 Новых за 24ч: <code>{n}</code>",
        "stats_alerts": "🔔 Активных алертов: <code>{n}</code>",
        "stats_users_with_alerts": "👤 Пользователей с алертами: <code>{n}</code>",
        "stats_seen_pairs": "👁 Просмотрено пар (всего): <code>{n}</code>",
        "stats_ai24": "🤖 AI-вопросов за 24ч: <code>{n}</code>",
        "stats_cache": "📦 Пар в кэше: <code>{n}</code>",
        "stats_cache_age": "🕐 Кэш обновлён: <code>{age}</code> назад",
        "stats_db_size": "💾 Размер БД: <code>{size}</code>",
        "stats_time": "⏰ Время: <code>{now}</code>",
        "stats_no_access": "❌ Команда только для администраторов.",
        "no_access": "❌ Нет доступа.",
    },
    "en": {
        "welcome_title": "🚀 <b>Solana Crypto Scout</b>",
        "welcome_line": "━━━━━━━━━━━━━",
        "welcome_greeting": "👋 <b>Welcome, {name}!</b>",
        "welcome_features": (
            "📈 Fresh Solana pairs & alerts\n"
            "🐋 Smart Money signals\n"
            "🤖 AI-powered token analysis\n"
            "🔬 RugCheck token scan"
        ),
        "welcome_choose_lang": "🌐 <b>Choose your language to continue:</b>",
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
        "btn_premium": "⭐ Premium",
        "btn_scan": "🔬 Scan token",
        "ai_help": "✍️ Ask a question about crypto or memecoins.",
        "ai_thinking": "⏳ Thinking...",
        "ai_rate_limit": "⏳ Too many questions. Wait a minute.",
        "ai_too_long": "📏 Question too long (max 1000 chars).",
        "filter_title": "⏱ <b>Age filter</b>\n\nChoose max pair age:",
        "filter_btn": "⏱ Age filter",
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
                       "I'll send new pairs.\n\n"
                       "💧 <b>Liquidity</b> — how much money is in the token pool.\n"
                       "More = less risk.\n\n"
                       "✍️ <b>Enter minimum liquidity in $</b>\n"
                       "Example: <code>500</code> or <code>5000</code>",
        "alert_invalid": "❌ Not a number. Enter e.g. <code>500</code>",
        "alert_set": "✅ <b>Alert set!</b>\n\n"
                     "💧 Liquidity: > <code>${liq}</code>\n\n"
                     "I'll message you when a new pair appears with liquidity above ${liq}.",
        "alerts_list_title": "🔔 <b>Your alerts</b> ({count}/{max})\n\n",
        "alerts_list_item": "🔔 <b>#{id}</b> · 💧 > <code>${liq}</code>\n",
        "alerts_list_empty": "🔔 <b>No alerts</b>\n\nAdd your first — I watch new pairs.",
        "alert_add_new": "➕ Add alert",
        "alert_del_btn": "🗑 Delete #{id}",
        "alert_limit_free": "⚠️ <b>Alert limit (1).</b>\nBuy Premium — up to 5 alerts and 1-min checks.",
        "alert_limit_max": "⚠️ Alert limit reached (5).",
        "alert_deleted": "🗑 Alert deleted.",
        "risk_low": "🟢 Low risk",
        "risk_med": "🟡 Medium risk",
        "risk_high": "🔴 High risk",
        "risk_line": "🎯 Risk: {risk}\n💧 Liq: <code>${liq:,.0f}</code>\n📊 Vol 1h: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 Language changed!",
        "choose_lang": "🌐 <b>Choose language:</b>",
        "menu_hint": "💡 Press «🔔 Watch New» — the bot will send new pairs.",
        "filter_applied": "⏱ Age: {age}",
        "age_lt_min": "<1 min", "age_min": "{m} min", "age_h": "{h} h", "age_d": "{d} d",
        "premium_sales": "⭐ <b>Solana Crypto Scout Premium</b>\n\n"
                         "<b>What Premium gives:</b>\n"
                         "🔔 Up to <b>5 alerts</b> at once (Free: 1)\n"
                         "⚡️ Checks every <b>1 minute</b> (Free: 5 min)\n"
                         "🔬 <b>Token Scan</b> — RugCheck scam check\n"
                         "🤖 <b>AI Analyst</b> — 100 req/min, context 20, knows token data\n\n"
                         "<b>Plans:</b>\n"
                         "📅 Month — 100 ⭐\n"
                         "📅 Year — 800 ⭐ <i>(save 33%)</i>\n\n"
                         "<i>Paid via Telegram Stars ⭐</i>",
        "premium_active": "⭐ <b>Premium active</b>\n\n📅 Until: {until}\n⏳ Days left: {days}\n\n"
                          "🔔 Up to 5 alerts\n⚡️ 1-min checks\n🔬 Token Scan\n🤖 AI Analyst",
        "premium_active_forever": "⭐ <b>Premium active forever</b>",
        "premium_active_trial": "🎁 <b>Premium trial</b>\n\n📅 Until: {until}",
        "btn_pay_month": "💳 Month — 100 ⭐",
        "btn_pay_year": "💳 Year — 800 ⭐ (−33%)",
        "btn_trial": "🎁 Try 48h free",
        "premium_desc_month": "Premium 30 days: 5 alerts, 1-min checks, Token Scan, AI Analyst",
        "premium_desc_year": "Premium 365 days: 5 alerts, 1-min checks, Token Scan, AI Analyst (save 33%)",
        "premium_success": "🎉 <b>Premium activated!</b>\n\n"
                           "<b>What you get:</b>\n"
                           "🔔 Up to <b>5 alerts</b> on new pairs\n"
                           "⚡️ Alert checks every <b>1 minute</b>\n"
                           "🔬 <b>Token Scan</b> — RugCheck scam check\n"
                           "🤖 <b>AI Analyst</b> — 100 req/min, context 20, token analysis\n\n"
                           "📅 Valid until: <b>{until}</b>",
        "trial_started": "🎁 <b>48h Premium trial activated!</b>\n\n"
                         "Try all Premium features:\n"
                         "🔔 Up to 5 alerts\n⚡️ 1-min checks\n🔬 Token Scan\n🤖 AI Analyst\n\n"
                         "📅 Valid until: <b>{until}</b>",
        "trial_used": "❌ Trial already used.",
        "premium_only": "🔒 <b>This is Premium</b>\n\nOpen Premium to access this feature.",
        "scan_prompt": "🔬 <b>Token Scan</b>\n\n✍️ Send token mint address:\n"
                       "Example: <code>So11111111111111111111111111111111111111112</code>\n\n"
                       "<i>Powered by RugCheck</i>",
        "scan_invalid_mint": "❌ Invalid mint address.",
        "scan_loading": "⏳ Scanning token...",
        "scan_error": "❌ Failed to fetch data. Try later.",
        "scan_result": "🔬 <b>Token Scan</b>\n\n"
                       "🪙 <b>{symbol}</b>\n"
                       "📋 <code>{mint}</code>\n\n"
                       "{verdict}\n\n"
                       "🔐 LP locked: {lp_locked}\n"
                       "👥 Top-10 holders: {top10}\n"
                       "⚠️ Risks: {risks}\n\n"
                       "💧 Liq: <code>${liq:,.0f}</code>\n"
                       "📊 Vol 1h: <code>${vol:,.0f}</code>\n\n"
                       "🔗 <a href='https://dexscreener.com/solana/{mint}'>DexScreener</a> · "
                       "<a href='https://rugcheck.xyz/tokens/{mint}'>RugCheck</a>",
        "scan_verdict_good": "🟢 <b>Looks safe</b>",
        "scan_verdict_warn": "🟡 <b>Some risks</b>",
        "scan_verdict_bad": "🔴 <b>High risk</b>",
        "scan_verdict_unknown": "⚪️ Not enough data",
        "scan_no_risks": "none obvious",
        "btn_scan_again": "🔬 Scan again",
        "stats_title": "📊 <b>Solana Crypto Scout Stats</b>",
        "stats_users": "👥 Users: <code>{n}</code>",
        "stats_premium": "⭐ Active Premium: <code>{n}</code>",
        "stats_trial": "🎁 Trial used: <code>{n}</code>",
        "stats_new24": "🆕 New in 24h: <code>{n}</code>",
        "stats_alerts": "🔔 Active alerts: <code>{n}</code>",
        "stats_users_with_alerts": "👤 Users with alerts: <code>{n}</code>",
        "stats_seen_pairs": "👁 Pairs seen (total): <code>{n}</code>",
        "stats_ai24": "🤖 AI questions in 24h: <code>{n}</code>",
        "stats_cache": "📦 Pairs in cache: <code>{n}</code>",
        "stats_cache_age": "🕐 Cache updated: <code>{age}</code> ago",
        "stats_db_size": "💾 DB size: <code>{size}</code>",
        "stats_time": "⏰ Time: <code>{now}</code>",
        "stats_no_access": "❌ Admins only.",
        "no_access": "❌ No access.",
    },
    "es": {
        "welcome_title": "🚀 <b>Solana Crypto Scout</b>",
        "welcome_line": "━━━━━━━━━━━━━",
        "welcome_greeting": "👋 <b>¡Hola, {name}!</b>",
        "welcome_features": (
            "📈 Pares nuevos de Solana y alertas\n"
            "🐋 Señales Smart Money\n"
            "🤖 Análisis de tokens con AI\n"
            "🔬 Escaneo de tokens (RugCheck)"
        ),
        "welcome_choose_lang": "🌐 <b>Elige tu idioma para continuar:</b>",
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
        "btn_premium": "⭐ Premium",
        "btn_scan": "🔬 Scan token",
        "ai_help": "✍️ Pregunta sobre cripto o memecoins.",
        "ai_thinking": "⏳ Pensando...",
        "ai_rate_limit": "⏳ Demasiadas preguntas. Espera un minuto.",
        "ai_too_long": "📏 Pregunta demasiado larga (máx. 1000).",
        "filter_title": "⏱ <b>Filtro de edad</b>\n\nElige edad máxima:",
        "filter_btn": "⏱ Filtro de edad",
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
                       "Te enviaré nuevos pares.\n\n"
                       "💧 <b>Liquidez</b> — cuánto dinero hay en el pool.\n"
                       "Más = menos riesgo.\n\n"
                       "✍️ <b>Ingresa liquidez mínima en $</b>\n"
                       "Ejemplo: <code>500</code> o <code>5000</code>",
        "alert_invalid": "❌ No es un número. Ingresa ej. <code>500</code>",
        "alert_set": "✅ <b>¡Alerta activada!</b>\n\n"
                     "💧 Liquidez: > <code>${liq}</code>\n\n"
                     "Te avisaré cuando aparezca un nuevo par con liquidez mayor a ${liq}.",
        "alerts_list_title": "🔔 <b>Tus alertas</b> ({count}/{max})\n\n",
        "alerts_list_item": "🔔 <b>#{id}</b> · 💧 > <code>${liq}</code>\n",
        "alerts_list_empty": "🔔 <b>Sin alertas</b>\n\nAgrega la primera — vigilo nuevos pares.",
        "alert_add_new": "➕ Agregar alerta",
        "alert_del_btn": "🗑 Eliminar #{id}",
        "alert_limit_free": "⚠️ <b>Límite de alertas (1).</b>\nCompra Premium — hasta 5 alertas y chequeo cada 1 min.",
        "alert_limit_max": "⚠️ Límite de alertas alcanzado (5).",
        "alert_deleted": "🗑 Alerta eliminada.",
        "risk_low": "🟢 Riesgo bajo",
        "risk_med": "🟡 Riesgo medio",
        "risk_high": "🔴 Riesgo alto",
        "risk_line": "🎯 Riesgo: {risk}\n💧 Liq: <code>${liq:,.0f}</code>\n📊 Vol 1h: <code>${vol:,.0f}</code>",
        "lang_set": "🟣 ¡Idioma cambiado!",
        "choose_lang": "🌐 <b>Elige idioma:</b>",
        "menu_hint": "💡 Pulsa «🔔 Vigilar nuevos» — el bot enviará nuevos pares.",
        "filter_applied": "⏱ Edad: {age}",
        "age_lt_min": "<1 min", "age_min": "{m} min", "age_h": "{h} h", "age_d": "{d} d",
        "premium_sales": "⭐ <b>Solana Crypto Scout Premium</b>\n\n"
                         "<b>Qué incluye Premium:</b>\n"
                         "🔔 Hasta <b>5 alertas</b> (Free: 1)\n"
                         "⚡️ Chequeo cada <b>1 minuto</b> (Free: 5 min)\n"
                         "🔬 <b>Token Scan</b> — chequeo anti-scam (RugCheck)\n"
                         "🤖 <b>AI Analyst</b> — 100 preguntas/min, contexto 20, datos del token\n\n"
                         "<b>Planes:</b>\n"
                         "📅 Mes — 100 ⭐\n"
                         "📅 Año — 800 ⭐ <i>(ahorra 33%)</i>\n\n"
                         "<i>Pago con Telegram Stars ⭐</i>",
        "premium_active": "⭐ <b>Premium activo</b>\n\n📅 Hasta: {until}\n⏳ Días restantes: {days}\n\n"
                          "🔔 Hasta 5 alertas\n⚡️ Chequeo 1 min\n🔬 Token Scan\n🤖 AI Analyst",
        "premium_active_forever": "⭐ <b>Premium activo para siempre</b>",
        "premium_active_trial": "🎁 <b>Prueba Premium</b>\n\n📅 Hasta: {until}",
        "btn_pay_month": "💳 Mes — 100 ⭐",
        "btn_pay_year": "💳 Año — 800 ⭐ (−33%)",
        "btn_trial": "🎁 Probar 48h gratis",
        "premium_desc_month": "Premium 30 días: 5 alertas, chequeo 1 min, Token Scan, AI Analyst",
        "premium_desc_year": "Premium 365 días: 5 alertas, chequeo 1 min, Token Scan, AI Analyst (ahorra 33%)",
        "premium_success": "🎉 <b>¡Premium activado!</b>\n\n"
                           "<b>Lo que tienes ahora:</b>\n"
                           "🔔 Hasta <b>5 alertas</b> de nuevos pares\n"
                           "⚡️ Chequeo cada <b>1 minuto</b>\n"
                           "🔬 <b>Token Scan</b> — chequeo anti-scam\n"
                           "🤖 <b>AI Analyst</b> — 100 preg/min, contexto 20, análisis de tokens\n\n"
                           "📅 Válido hasta: <b>{until}</b>",
        "trial_started": "🎁 <b>¡Prueba Premium de 48h activada!</b>\n\n"
                         "Prueba todas las funciones Premium:\n"
                         "🔔 Hasta 5 alertas\n⚡️ Chequeo 1 min\n🔬 Token Scan\n🤖 AI Analyst\n\n"
                         "📅 Válido hasta: <b>{until}</b>",
        "trial_used": "❌ La prueba ya fue usada.",
        "premium_only": "🔒 <b>Esto es Premium</b>\n\nAbre Premium para acceder a esta función.",
        "scan_prompt": "🔬 <b>Token Scan</b>\n\n✍️ Envía la dirección mint del token:\n"
                       "Ejemplo: <code>So11111111111111111111111111111111111111112</code>\n\n"
                       "<i>Powered by RugCheck</i>",
        "scan_invalid_mint": "❌ Dirección mint inválida.",
        "scan_loading": "⏳ Escaneando token...",
        "scan_error": "❌ No se pudieron obtener datos. Intenta luego.",
        "scan_result": "🔬 <b>Token Scan</b>\n\n"
                       "🪙 <b>{symbol}</b>\n"
                       "📋 <code>{mint}</code>\n\n"
                       "{verdict}\n\n"
                       "🔐 LP locked: {lp_locked}\n"
                       "👥 Top-10 holders: {top10}\n"
                       "⚠️ Riesgos: {risks}\n\n"
                       "💧 Liq: <code>${liq:,.0f}</code>\n"
                       "📊 Vol 1h: <code>${vol:,.0f}</code>\n\n"
                       "🔗 <a href='https://dexscreener.com/solana/{mint}'>DexScreener</a> · "
                       "<a href='https://rugcheck.xyz/tokens/{mint}'>RugCheck</a>",
        "scan_verdict_good": "🟢 <b>Parece seguro</b>",
        "scan_verdict_warn": "🟡 <b>Hay riesgos</b>",
        "scan_verdict_bad": "🔴 <b>Riesgo alto</b>",
        "scan_verdict_unknown": "⚪️ Pocos datos",
        "scan_no_risks": "ninguno obvio",
        "btn_scan_again": "🔬 Escanear otra vez",
        "stats_title": "📊 <b>Estadísticas de Solana Crypto Scout</b>",
        "stats_users": "👥 Usuarios: <code>{n}</code>",
        "stats_premium": "⭐ Premium activos: <code>{n}</code>",
        "stats_trial": "🎁 Prueba usada: <code>{n}</code>",
        "stats_new24": "🆕 Nuevos en 24h: <code>{n}</code>",
        "stats_alerts": "🔔 Alertas activas: <code>{n}</code>",
        "stats_users_with_alerts": "👤 Usuarios con alertas: <code>{n}</code>",
        "stats_seen_pairs": "👁 Pares vistos (total): <code>{n}</code>",
        "stats_ai24": "🤖 Preguntas AI en 24h: <code>{n}</code>",
        "stats_cache": "📦 Pares en caché: <code>{n}</code>",
        "stats_cache_age": "🕐 Caché actualizado: <code>{age}</code> atrás",
        "stats_db_size": "💾 Tamaño DB: <code>{size}</code>",
        "stats_time": "⏰ Hora: <code>{now}</code>",
        "stats_no_access": "❌ Solo administradores.",
        "no_access": "❌ Sin acceso.",
    },
}
for _lc in ("ru", "es"):
    for _k, _v in TEXTS["en"].items():
        TEXTS[_lc].setdefault(_k, _v)


# ============================================================
# DB
# ============================================================
async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            lang TEXT DEFAULT 'ru',
            age_filter_sec INTEGER DEFAULT 300,
            alert_liq REAL DEFAULT 0,
            alert_active INTEGER DEFAULT 0,
            is_premium INTEGER DEFAULT 0,
            premium_until TEXT,
            is_trial INTEGER DEFAULT 0,
            trial_used INTEGER DEFAULT 0,
            last_notify_ts REAL DEFAULT 0,
            created_at TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS alerts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            min_liq REAL NOT NULL,
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS user_seen_pairs (
            user_id INTEGER NOT NULL,
            pair_address TEXT NOT NULL,
            seen_at TEXT,
            PRIMARY KEY (user_id, pair_address)
        )""")
        await db.execute("""CREATE TABLE IF NOT EXISTS ai_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_ai_hist_user ON ai_history(user_id, id)")

        migrations = [
            "ALTER TABLE users ADD COLUMN age_filter_sec INTEGER DEFAULT 300",
            "ALTER TABLE users ADD COLUMN is_premium INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN premium_until TEXT",
            "ALTER TABLE users ADD COLUMN is_trial INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN trial_used INTEGER DEFAULT 0",
            "ALTER TABLE users ADD COLUMN last_notify_ts REAL DEFAULT 0",
            "ALTER TABLE users ADD COLUMN created_at TEXT",
        ]
        for m in migrations:
            try:
                await db.execute(m)
            except Exception:
                pass

        async with db.execute(
            "SELECT user_id, alert_liq FROM users WHERE alert_active = 1 AND alert_liq > 0"
        ) as cur:
            legacy = await cur.fetchall()
        for uid, liq in legacy:
            async with db.execute(
                "SELECT COUNT(*) FROM alerts WHERE user_id = ?", (uid,)
            ) as cur:
                cnt = (await cur.fetchone())[0]
            if cnt == 0:
                await db.execute(
                    "INSERT INTO alerts (user_id, min_liq, is_active, created_at) VALUES (?, ?, 1, ?)",
                    (uid, liq, datetime.now(timezone.utc).isoformat())
                )

        for admin_id in ADMIN_IDS:
            await db.execute(
                "INSERT INTO users (user_id, lang, is_premium, premium_until, created_at) "
                "VALUES (?, 'ru', 1, NULL, ?) "
                "ON CONFLICT(user_id) DO UPDATE SET is_premium = 1",
                (admin_id, datetime.now(timezone.utc).isoformat())
            )
        await db.commit()


async def get_user(user_id: int) -> dict:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT lang, age_filter_sec, is_premium, premium_until, is_trial, trial_used "
            "FROM users WHERE user_id = ?", (user_id,)
        ) as cur:
            row = await cur.fetchone()
        if not row:
            await db.execute(
                "INSERT OR IGNORE INTO users (user_id, created_at) VALUES (?, ?)",
                (user_id, datetime.now(timezone.utc).isoformat())
            )
            await db.commit()
            return {
                "lang": "ru", "age_filter_sec": 300,
                "is_premium": 0, "premium_until": None,
                "is_trial": 0, "trial_used": 0
            }
        return {
            "lang": row[0] or "ru",
            "age_filter_sec": row[1] or 300,
            "is_premium": row[2] or 0,
            "premium_until": row[3],
            "is_trial": row[4] or 0,
            "trial_used": row[5] or 0,
        }


async def set_user_field(user_id: int, field: str, value):
    allowed = {
        "lang", "age_filter_sec", "alert_liq", "alert_active",
        "is_premium", "premium_until", "is_trial", "trial_used",
        "last_notify_ts",
    }
    if field not in allowed:
        raise ValueError(f"bad field {field}")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(f"UPDATE users SET {field} = ? WHERE user_id = ?", (value, user_id))
        await db.commit()


def _parse_iso(s: str):
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


async def is_user_premium(user_id: int) -> bool:
    if user_id in ADMIN_IDS:
        return True
    user = await get_user(user_id)
    if user["is_premium"] != 1:
        return False
    if not user["premium_until"]:
        return True
    until = _parse_iso(user["premium_until"])
    if not until:
        return True
    return until > datetime.now(timezone.utc)


async def get_premium_info(user_id: int) -> dict:
    if user_id in ADMIN_IDS:
        return {"active": True, "until": None, "days_left": None, "is_trial": False}
    user = await get_user(user_id)
    if user["is_premium"] != 1:
        return {"active": False, "until": None, "days_left": 0, "is_trial": False}
    if not user["premium_until"]:
        return {"active": True, "until": None, "days_left": None, "is_trial": bool(user["is_trial"])}
    until = _parse_iso(user["premium_until"])
    if not until:
        return {"active": True, "until": None, "days_left": None, "is_trial": bool(user["is_trial"])}
    now = datetime.now(timezone.utc)
    if until <= now:
        return {"active": False, "until": until, "days_left": 0, "is_trial": False}
    days = (until - now).days
    return {"active": True, "until": until, "days_left": days, "is_trial": bool(user["is_trial"])}


async def get_max_alerts(user_id: int) -> int:
    return 5 if await is_user_premium(user_id) else 1


async def activate_premium(user_id: int, days: int, is_trial: bool = False) -> datetime:
    now = datetime.now(timezone.utc)
    user = await get_user(user_id)
    base = now
    if user["is_premium"] == 1 and user["premium_until"]:
        until = _parse_iso(user["premium_until"])
        if until and until > now:
            base = until
    new_until = base + timedelta(days=days)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE users SET is_premium = 1, premium_until = ?, is_trial = ?, "
            "trial_used = CASE WHEN ? = 1 THEN 1 ELSE trial_used END WHERE user_id = ?",
            (new_until.isoformat(), 1 if is_trial else 0, 1 if is_trial else 0, user_id)
        )
        await db.commit()
    return new_until


async def get_ai_history(user_id: int, limit: int = 10) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT role, content FROM ai_history WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        ) as cur:
            rows = await cur.fetchall()
    return [{"role": r[0], "content": r[1]} for r in reversed(rows)]


async def add_ai_history(user_id: int, role: str, content: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO ai_history (user_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (user_id, role, content, datetime.now(timezone.utc).isoformat())
        )
        await db.commit()


async def get_user_alerts(user_id: int) -> list:
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, min_liq FROM alerts WHERE user_id = ? AND is_active = 1 ORDER BY id",
            (user_id,)
        ) as cur:
            return await cur.fetchall()


# ============================================================
# HELPERS
# ============================================================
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


def format_age(age_sec: int, lang: str) -> str:
    t = TEXTS[lang]
    if age_sec < 60:
        return t["age_lt_min"]
    m = age_sec // 60
    if m < 60: return t["age_min"].format(m=m)
    if m < 1440: return t["age_h"].format(h=m // 60)
    return t["age_d"].format(d=m // 1440)


def format_price(price: float) -> str:
    if price >= 1.0: return f"{price:.2f}"
    elif price >= 0.01: return f"{price:.4f}"
    elif price >= 0.0001: return f"{price:.6f}"
    else: return f"{price:.8f}"


def parse_pair(p, now_ms: float):
    if p.get("chainId") != "solana":
        return None
    created = p.get("pairCreatedAt")
    if not created:
        return None
    age = (now_ms - created) / 1000
    if age < 0:
        return None
    vol = p.get("volume") or {}
    liq = (p.get("liquidity") or {}).get("usd", 0) or 0
    ch = (p.get("priceChange") or {}).get("h1", 0) or 0
    return {
        "address": p.get("pairAddress"),
        "mint": (p.get("baseToken") or {}).get("address"),
        "symbol": (p.get("baseToken") or {}).get("symbol", "?"),
        "name": (p.get("baseToken") or {}).get("name", "?"),
        "price": p.get("priceUsd") or "0",
        "liquidity": liq,
        "vol_h1": vol.get("h1", 0) or 0,
        "vol_h24": vol.get("h24", 0) or 0,
        "change_h1": ch,
        "age_sec": int(age),
    }


async def fetch_all_pairs(force: bool = False) -> list:
    if not force and time.time() - _PAIRS_CACHE["ts"] < PAIRS_TTL:
        return _PAIRS_CACHE["data"]

    now_ms = time.time() * 1000
    result = []
    seen = set()
    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(
                "https://api.dexscreener.com/latest/dex/search?q=solana", timeout=15
            ) as r:
                data = await r.json()
            for p in (data.get("pairs") or []):
                item = parse_pair(p, now_ms)
                if item and item["address"] and item["address"] not in seen:
                    seen.add(item["address"])
                    result.append(item)
        except Exception as e:
            logger.error(f"search error: {e}")

        try:
            async with session.get(
                "https://api.dexscreener.com/token-profiles/latest/v1", timeout=10
            ) as r:
                profiles = await r.json()
            if isinstance(profiles, list):
                for prof in profiles[:30]:
                    if prof.get("chainId") not in ("solana", None):
                        continue
                    addr = prof.get("tokenAddress")
                    if not addr:
                        continue
                    try:
                        async with session.get(
                            f"https://api.dexscreener.com/latest/dex/tokens/{addr}", timeout=10
                        ) as r2:
                            tdata = await r2.json()
                    except Exception:
                        continue
                    for p in (tdata.get("pairs") or []):
                        item = parse_pair(p, now_ms)
                        if item and item["address"] and item["address"] not in seen:
                            seen.add(item["address"])
                            result.append(item)
                            break
        except Exception as e:
            logger.error(f"profiles error: {e}")

    _PAIRS_CACHE["ts"] = time.time()
    _PAIRS_CACHE["data"] = result
    return result


# ============================================================
# RUGCHECK
# ============================================================
async def fetch_token_dex(mint: str) -> dict:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(DEX_TOKEN_API.format(mint=mint), timeout=12) as r:
                data = await r.json()
        pairs = data.get("pairs") or []
        if not pairs:
            return {}
        pairs.sort(key=lambda p: ((p.get("liquidity") or {}).get("usd") or 0), reverse=True)
        p = pairs[0]
        return {
            "symbol": (p.get("baseToken") or {}).get("symbol", "?"),
            "name": (p.get("baseToken") or {}).get("name", "?"),
            "price": p.get("priceUsd") or "0",
            "liquidity": (p.get("liquidity") or {}).get("usd", 0) or 0,
            "vol_h1": (p.get("volume") or {}).get("h1", 0) or 0,
            "vol_h24": (p.get("volume") or {}).get("h24", 0) or 0,
            "change_h1": (p.get("priceChange") or {}).get("h1", 0) or 0,
            "created": p.get("pairCreatedAt"),
        }
    except Exception as e:
        logger.error(f"dex token error {mint}: {e}")
        return {}


async def fetch_rugcheck(mint: str) -> dict:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(RUGCHECK_API.format(mint=mint), timeout=15) as r:
                if r.status != 200:
                    return {}
                return await r.json()
    except Exception as e:
        logger.error(f"rugcheck error {mint}: {e}")
        return {}


def summarize_scan(mint: str, dex: dict, rug: dict, lang: str) -> str:
    t = TEXTS[lang]
    symbol = html.escape(dex.get("symbol") or rug.get("tokenMeta", {}).get("symbol") or "?")
    liq = float(dex.get("liquidity") or 0)
    vol = float(dex.get("vol_h1") or 0)

    verdict = t["scan_verdict_unknown"]
    lp_locked = "—"
    top10 = "—"
    risks_txt = t["scan_no_risks"]

    if rug:
        risks = rug.get("risks") or []
        rugged = bool(rug.get("rugged"))
        mint_auth = rug.get("mintAuthority")
        freeze_auth = rug.get("freezeAuthority")
        score_norm = rug.get("score_normalised")

        bad_levels = [r for r in risks if str(r.get("level", "")).lower() == "danger"]
        warn_levels = [r for r in risks if str(r.get("level", "")).lower() == "warn"]

        if rugged or bad_levels:
            verdict = t["scan_verdict_bad"]
        elif warn_levels or mint_auth or freeze_auth:
            verdict = t["scan_verdict_warn"]
        elif score_norm is not None and float(score_norm) <= 20:
            verdict = t["scan_verdict_good"]
        else:
            verdict = t["scan_verdict_warn"]

        if risks:
            names = [str(r.get("name", "?")) for r in risks[:4]]
            risks_txt = ", ".join(names)

        markets = rug.get("markets") or []
        best_lp = None
        for m in markets:
            lp = (m.get("lp") or {})
            pct = lp.get("lpLockedPct")
            if pct is not None:
                try:
                    v = float(pct)
                    if best_lp is None or v > best_lp:
                        best_lp = v
                except Exception:
                    pass
        if best_lp is not None:
            lp_locked = f"{best_lp:.1f}%"

        holders = rug.get("topHolders") or []
        if holders:
            s = 0.0
            for h in holders[:10]:
                try:
                    s += float(h.get("pct", 0) or 0)
                except Exception:
                    pass
            top10 = f"{s:.1f}%"

    return t["scan_result"].format(
        symbol=symbol,
        mint=mint,
        verdict=verdict,
        lp_locked=lp_locked,
        top10=top10,
        risks=html.escape(risks_txt),
        liq=liq,
        vol=vol,
    )


# ============================================================
# AI
# ============================================================
def _check_ai_rate(user_id: int, is_premium: bool) -> bool:
    now = time.time()
    limit = AI_RATE_PREMIUM if is_premium else AI_RATE_FREE
    ts = _AI_RATE.get(user_id, [])
    ts = [t for t in ts if now - t < AI_RATE_WINDOW]
    if len(ts) >= limit:
        _AI_RATE[user_id] = ts
        return False
    ts.append(now)
    _AI_RATE[user_id] = ts
    return True


async def build_token_context(prompt: str) -> str:
    mints = re.findall(r'\b[1-9A-HJ-NP-Za-km-z]{32,44}\b', prompt)
    if not mints:
        return ""
    mint = mints[0]
    dex = await fetch_token_dex(mint)
    rug = await fetch_rugcheck(mint)
    parts = [f"Token mint: {mint}"]
    if dex:
        parts.append(
            f"DexScreener: symbol={dex.get('symbol')}, price=${dex.get('price')}, "
            f"liq=${dex.get('liquidity', 0):,.0f}, vol1h=${dex.get('vol_h1', 0):,.0f}, "
            f"vol24h=${dex.get('vol_h24', 0):,.0f}, change1h={dex.get('change_h1', 0)}%"
        )
    if rug:
        risks = ", ".join(str(r.get("name", "?")) for r in (rug.get("risks") or [])[:5]) or "none"
        parts.append(
            f"RugCheck: rugged={rug.get('rugged')}, score_norm={rug.get('score_normalised')}, "
            f"mintAuthority={rug.get('mintAuthority')}, freezeAuthority={rug.get('freezeAuthority')}, "
            f"risks={risks}"
        )
    return "\n".join(parts)


async def ask_ai(user_id: int, prompt: str, lang: str, is_premium: bool) -> str:
    if not GROQ_KEY:
        return "❌ GROQ_API_KEY не настроен."

    hist_limit = 20 if is_premium else 10
    hist = await get_ai_history(user_id, limit=hist_limit)
    lang_name = {"ru": "Russian", "en": "English", "es": "Spanish"}.get(lang, "English")

    sys_prompt = (
        f"You are a crypto assistant in the Solana Crypto Scout bot. Answer in {lang_name}. "
        "Be concise (max 8 lines), with emojis. Never give financial advice. "
        "Always mention risk for memecoins."
    )
    if is_premium:
        ctx = await build_token_context(prompt)
        if ctx:
            sys_prompt += "\n\nLive token data:\n" + ctx

    messages = [{"role": "system", "content": sys_prompt}] + hist + [
        {"role": "user", "content": prompt}
    ]

    last_error = None
    async with aiohttp.ClientSession() as session:
        for model in GROQ_MODELS:
            try:
                async with session.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {GROQ_KEY}",
                        "Content-Type": "application/json",
                    },
                    json={"model": model, "messages": messages, "max_tokens": 400},
                    timeout=30,
                ) as r:
                    if r.status == 429:
                        return "⏳ AI перегружен. Попробуй через минуту."
                    if r.status == 404:
                        last_error = f"model {model} not found"
                        continue
                    data = await r.json()
                    if "choices" in data:
                        return data["choices"][0]["message"]["content"]
                    last_error = data.get("error", {}).get("message", str(data))
                    if "model" in str(last_error).lower():
                        continue
                    return f"❌ Groq: {last_error}"
            except Exception as e:
                last_error = str(e)
                logger.error(f"AI error with {model}: {e}")
                continue
    return f"❌ AI error: {last_error}"


# ============================================================
# UI
# ============================================================
def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit - 3] + "..."


async def send_menu(callback: CallbackQuery, text: str, kb: InlineKeyboardMarkup, img: str = IMG_MAIN):
    try:
        if callback.message:
            await callback.message.delete()
    except Exception:
        pass

    if len(text) <= 1024:
        try:
            await bot.send_photo(
                callback.from_user.id, photo=img, caption=text,
                reply_markup=kb, parse_mode="HTML"
            )
            return
        except Exception:
            pass

    text = _truncate(text, 4096)
    try:
        await bot.send_message(
            callback.from_user.id, text, reply_markup=kb,
            parse_mode="HTML", disable_web_page_preview=True
        )
    except Exception as e:
        logger.error(f"send_menu failed: {e}")


def build_lang_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang_en")],
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang_ru")],
        [InlineKeyboardButton(text="🇪🇸 Español", callback_data="setlang_es")],
    ])


async def build_main_kb(lang: str, is_premium: bool = False):
    t = TEXTS[lang]
    prem_btn = t["btn_premium"] + (" ✅" if is_premium else "")
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_new"], callback_data="new_pairs"),
         InlineKeyboardButton(text=t["btn_smart"], callback_data="smart_money")],
        [InlineKeyboardButton(text=t["btn_top_vol"], callback_data="top_vol"),
         InlineKeyboardButton(text=t["btn_top_gain"], callback_data="top_gain")],
        [InlineKeyboardButton(text=t["btn_top_loss"], callback_data="top_loss"),
         InlineKeyboardButton(text=t["btn_alert"], callback_data="alert_new")],
        [InlineKeyboardButton(text=t["btn_scan"], callback_data="scan_token"),
         InlineKeyboardButton(text=prem_btn, callback_data="premium_menu")],
        [InlineKeyboardButton(text=t["btn_lang"], callback_data="change_lang"),
         InlineKeyboardButton(text=t["btn_ai"], callback_data="ai_help")],
    ])


async def send_main_menu(callback: CallbackQuery, lang: str, is_premium: bool):
    t = TEXTS[lang]
    await send_menu(
        callback,
        f"{t['start_title']}\n\n{t['start_sub']}\n\n{t['menu_hint']}",
        await build_main_kb(lang, is_premium),
        IMG_MAIN
    )


# ============================================================
# START / STATS
# ============================================================
@dp.message(CommandStart())
async def start(message: Message):
    name = html.escape(message.from_user.first_name or "friend")
    user = await get_user(message.from_user.id)
    lang = user["lang"] if user["lang"] in TEXTS else "en"
    t = TEXTS[lang]

    caption = (
        f"{t['welcome_title']}\n"
        f"{t['welcome_line']}\n"
        f"{t['welcome_greeting'].format(name=name)}\n\n"
        f"{t['welcome_features']}\n\n"
        f"{t['welcome_choose_lang']}"
    )
    try:
        await message.answer_photo(
            photo=IMG_MAIN, caption=caption,
            reply_markup=build_lang_kb(), parse_mode="HTML"
        )
    except Exception:
        await message.answer(caption, reply_markup=build_lang_kb(), parse_mode="HTML")


def _fmt_sec_age(sec: float) -> str:
    sec = int(sec)
    if sec < 60:
        return f"{sec} сек"
    if sec < 3600:
        return f"{sec // 60} мин"
    if sec < 86400:
        return f"{sec // 3600} ч"
    return f"{sec // 86400} д"


def _human_size(n: int) -> str:
    if n < 1024: return f"{n} B"
    if n < 1024 * 1024: return f"{n / 1024:.1f} KB"
    if n < 1024 * 1024 * 1024: return f"{n / 1024 / 1024:.2f} MB"
    return f"{n / 1024 / 1024 / 1024:.2f} GB"


async def collect_stats() -> dict:
    now_iso = datetime.now(timezone.utc).isoformat()
    day_ago_iso = (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()

    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute("SELECT COUNT(*) FROM users") as cur:
            total_users = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE is_premium = 1 AND "
            "(premium_until IS NULL OR premium_until > ?)",
            (now_iso,)
        ) as cur:
            premium_active = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE trial_used = 1"
        ) as cur:
            trial_used = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM users WHERE created_at IS NOT NULL AND created_at > ?",
            (day_ago_iso,)
        ) as cur:
            new_24h = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM alerts WHERE is_active = 1"
        ) as cur:
            active_alerts = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(DISTINCT user_id) FROM alerts WHERE is_active = 1"
        ) as cur:
            users_with_alerts = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM user_seen_pairs"
        ) as cur:
            seen_pairs = (await cur.fetchone())[0]

        async with db.execute(
            "SELECT COUNT(*) FROM ai_history WHERE role = 'user' AND created_at > ?",
            (day_ago_iso,)
        ) as cur:
            ai_24h = (await cur.fetchone())[0]

    db_size = 0
    if os.path.exists(DB_PATH):
        try:
            db_size = os.path.getsize(DB_PATH)
        except Exception:
            db_size = 0

    cache_age = time.time() - _PAIRS_CACHE["ts"] if _PAIRS_CACHE["ts"] else -1

    return {
        "total_users": total_users,
        "premium_active": premium_active,
        "trial_used": trial_used,
        "new_24h": new_24h,
        "active_alerts": active_alerts,
        "users_with_alerts": users_with_alerts,
        "seen_pairs": seen_pairs,
        "ai_24h": ai_24h,
        "pairs_in_cache": len(_PAIRS_CACHE["data"]),
        "cache_age": cache_age,
        "db_size": db_size,
    }


@dp.message(Command("stats"))
async def cmd_stats(message: Message, state: FSMContext):
    await state.clear()

    user = await get_user(message.from_user.id)
    lang = user["lang"] if user["lang"] in TEXTS else "en"
    t = TEXTS[lang]

    if ADMIN_IDS and message.from_user.id not in ADMIN_IDS:
        await message.answer(t["stats_no_access"])
        return
    if not ADMIN_IDS:
        await message.answer(t["stats_no_access"])
        return

    s = await collect_stats()

    if s["cache_age"] >= 0:
        cache_age_str = _fmt_sec_age(s["cache_age"])
    else:
        cache_age_str = "—"

    text = (
        f"{t['stats_title']}\n"
        f"━━━━━━━━━━━━━\n\n"
        f"{t['stats_users'].format(n=s['total_users'])}\n"
        f"{t['stats_premium'].format(n=s['premium_active'])}\n"
        f"{t['stats_trial'].format(n=s['trial_used'])}\n"
        f"{t['stats_new24'].format(n=s['new_24h'])}\n\n"
        f"{t['stats_alerts'].format(n=s['active_alerts'])}\n"
        f"{t['stats_users_with_alerts'].format(n=s['users_with_alerts'])}\n"
        f"{t['stats_seen_pairs'].format(n=s['seen_pairs'])}\n"
        f"{t['stats_ai24'].format(n=s['ai_24h'])}\n\n"
        f"{t['stats_cache'].format(n=s['pairs_in_cache'])}\n"
        f"{t['stats_cache_age'].format(age=cache_age_str)}\n"
        f"{t['stats_db_size'].format(size=_human_size(s['db_size']))}\n\n"
        f"{t['stats_time'].format(now=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC'))}"
    )

    try:
        await message.answer(text, parse_mode="HTML", disable_web_page_preview=True)
    except Exception:
        await message.answer(_truncate(text, 4096))


# ============================================================
# CALLBACKS
# ============================================================
@dp.callback_query(F.data.startswith("setlang_"))
async def setlang(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = callback.data.split("_", 1)[1]
    if lang not in TEXTS:
        await callback.answer("❌")
        return
    await set_user_field(callback.from_user.id, "lang", lang)
    await callback.answer(TEXTS[lang]["lang_set"], show_alert=True)
    is_prem = await is_user_premium(callback.from_user.id)
    await send_main_menu(callback, lang, is_prem)


@dp.callback_query(F.data == "main_menu")
async def back_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    is_prem = await is_user_premium(callback.from_user.id)
    await send_main_menu(callback, lang, is_prem)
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
    user = await get_user(callback.from_user.id)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang_ru")],
        [InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang_en")],
        [InlineKeyboardButton(text="🇪🇸 Español", callback_data="setlang_es")],
        [InlineKeyboardButton(text=TEXTS[user["lang"]]["btn_back"], callback_data="main_menu")],
    ])
    await send_menu(callback, TEXTS[user["lang"]]["choose_lang"], kb, IMG_LANG)
    await callback.answer()


@dp.callback_query(F.data == "new_pairs")
async def new_pairs_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["age_5"], callback_data="age_300"),
         InlineKeyboardButton(text=t["age_15"], callback_data="age_900")],
        [InlineKeyboardButton(text=t["age_60"], callback_data="age_3600"),
         InlineKeyboardButton(text=t["age_1440"], callback_data="age_86400")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    await send_menu(callback, t["filter_title"], kb, IMG_NEW)
    await callback.answer()


@dp.callback_query(F.data.startswith("age_"))
async def set_age_filter(callback: CallbackQuery):
    try:
        sec = int(callback.data.split("_", 1)[1])
    except ValueError:
        await callback.answer("❌")
        return
    if sec not in (300, 900, 3600, 86400):
        await callback.answer("❌")
        return
    await set_user_field(callback.from_user.id, "age_filter_sec", sec)
    user = await get_user(callback.from_user.id)
    await show_new_pairs(callback, user)
    await callback.answer("✅")


@dp.callback_query(F.data == "new_pairs_refresh")
async def new_pairs_refresh(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    await fetch_all_pairs(force=True)
    await show_new_pairs(callback, user)
    await callback.answer()


async def show_new_pairs(callback: CallbackQuery, user: dict):
    max_age = user["age_filter_sec"]
    lang = user["lang"]
    t = TEXTS[lang]
    all_pairs = await fetch_all_pairs()
    pairs = [p for p in all_pairs if p["age_sec"] < max_age]
    pairs.sort(key=lambda x: x["age_sec"])

    age_str = format_age(max_age, lang)
    header = (
        f"{t['new_title']}\n"
        f"<i>{t['filter_applied'].format(age=age_str)}</i>\n"
        f"━━━━━━━━━━━━━\n\n"
    )
    if not pairs:
        text = header + t["new_empty"]
    else:
        text = header
        for p in pairs[:8]:
            a = format_age(p["age_sec"], lang)
            risk = t[risk_level(p["liquidity"], p["vol_h1"], p["age_sec"], p["change_h1"])]
            text += (
                f"🪙 <b>{html.escape(p['symbol'])}</b> · <i>{a}</i>\n"
                f"💵 <code>${html.escape(p['price'])}</code>\n"
                f"{t['risk_line'].format(risk=risk, liq=p['liquidity'], vol=p['vol_h1'])}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{p['address']}'>DexScreener</a>\n\n"
            )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_refresh"], callback_data="new_pairs_refresh")],
        [InlineKeyboardButton(text=t["filter_btn"], callback_data="new_pairs")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    await send_menu(callback, text, kb, IMG_NEW)


@dp.callback_query(F.data == "smart_money")
async def smart_money_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    pairs = await fetch_all_pairs()
    filtered = [
        p for p in pairs
        if p["vol_h1"] > 0 and p["liquidity"] > 10_000 and p["change_h1"] > 0
    ]
    filtered.sort(key=lambda x: x["vol_h1"], reverse=True)
    filtered = filtered[:8]

    if not filtered:
        text = t["smart_empty"]
    else:
        text = t["smart_title"] + "\n━━━━━━━━━━━━━\n\n"
        for it in filtered:
            risk = t[risk_level(it["liquidity"], it["vol_h1"], it["age_sec"], it["change_h1"])]
            text += (
                f"🚀 <b>{html.escape(it['symbol'])}</b> · <b>{it['change_h1']:+.1f}%</b>\n"
                f"💵 <code>${html.escape(it['price'])}</code>\n"
                f"📊 Vol 1h: <code>${it['vol_h1']:,.0f}</code>\n"
                f"{t['risk_line'].format(risk=risk, liq=it['liquidity'], vol=it['vol_h1'])}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{it['address']}'>DexScreener</a>\n\n"
            )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_refresh"], callback_data="smart_money")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    await send_menu(callback, text, kb, IMG_WHALE)
    await callback.answer()


async def show_top(callback: CallbackQuery, title_key: str, sort_key: str,
                   reverse: bool, img: str):
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    pairs = await fetch_all_pairs()
    filtered = [p for p in pairs if p["liquidity"] > 5_000]
    filtered.sort(key=lambda x: x[sort_key], reverse=reverse)
    filtered = filtered[:8]

    text = t[title_key] + "\n━━━━━━━━━━━━━\n\n"
    if not filtered:
        text += "—"
    else:
        for it in filtered:
            text += (
                f"🪙 <b>{html.escape(it['symbol'])}</b>\n"
                f"💵 <code>${html.escape(it['price'])}</code>\n"
                f"📊 {it['change_h1']:+.1f}% · Vol 1h ${it['vol_h1']:,.0f}\n"
                f"🔗 <a href='https://dexscreener.com/solana/{it['address']}'>DexScreener</a>\n\n"
            )

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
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


# ============================================================
# ALERTS
# ============================================================
async def build_alerts_view(user_id: int, lang: str):
    t = TEXTS[lang]
    is_prem = await is_user_premium(user_id)
    max_alerts = 5 if is_prem else 1
    alerts = await get_user_alerts(user_id)

    if not alerts:
        text = t["alerts_list_empty"]
    else:
        text = t["alerts_list_title"].format(count=len(alerts), max=max_alerts)
        for aid, min_liq in alerts:
            text += t["alerts_list_item"].format(id=aid, liq=f"{min_liq:,.0f}")

    rows = []
    if len(alerts) < max_alerts:
        rows.append([InlineKeyboardButton(text=t["alert_add_new"], callback_data="alert_add")])
    for aid, _ in alerts:
        rows.append([InlineKeyboardButton(text=t["alert_del_btn"].format(id=aid),
                                          callback_data=f"alert_del_{aid}")])
    rows.append([InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")])
    kb = InlineKeyboardMarkup(inline_keyboard=rows)
    return text, kb


@dp.callback_query(F.data == "alert_new")
async def alert_new_list(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    text, kb = await build_alerts_view(callback.from_user.id, user["lang"])
    await send_menu(callback, text, kb, IMG_NEW)
    await callback.answer()


@dp.callback_query(F.data == "alert_add")
async def alert_add(callback: CallbackQuery, state: FSMContext):
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    is_prem = await is_user_premium(callback.from_user.id)
    max_alerts = 5 if is_prem else 1
    alerts = await get_user_alerts(callback.from_user.id)

    if len(alerts) >= max_alerts:
        if not is_prem:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=t["btn_premium"], callback_data="premium_menu")],
                [InlineKeyboardButton(text=t["btn_back"], callback_data="alert_new")],
            ])
            await send_menu(callback, t["alert_limit_free"], kb, IMG_PREMIUM)
        else:
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text=t["btn_back"], callback_data="alert_new")],
            ])
            await send_menu(callback, t["alert_limit_max"], kb, IMG_NEW)
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="alert_new")],
    ])
    try:
        if callback.message:
            await callback.message.delete()
    except Exception:
        pass
    msg = await callback.message.answer(t["alert_intro"], reply_markup=kb, parse_mode="HTML")
    await state.update_data(prompt_id=msg.message_id)
    await state.set_state(NewPairAlertState.waiting_liq)
    await callback.answer()


@dp.message(NewPairAlertState.waiting_liq)
async def alert_waiting_liq(message: Message, state: FSMContext):
    user = await get_user(message.from_user.id)
    t = TEXTS[user["lang"]]

    raw = (message.text or "").replace(",", ".").replace("$", "").replace(" ", "").strip()
    try:
        val = float(raw)
        if val <= 0 or val != val or val == float("inf"):
            raise ValueError
    except Exception:
        await message.answer(t["alert_invalid"], parse_mode="HTML")
        return

    data = await state.get_data()
    if data.get("prompt_id"):
        try:
            await bot.delete_message(message.chat.id, data["prompt_id"])
        except Exception:
            pass
    try:
        await message.delete()
    except Exception:
        pass

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO alerts (user_id, min_liq, is_active, created_at) VALUES (?, ?, 1, ?)",
            (message.from_user.id, val, datetime.now(timezone.utc).isoformat())
        )
        await db.commit()

    await state.clear()
    text, kb = await build_alerts_view(message.from_user.id, user["lang"])
    await message.answer(text, reply_markup=kb, parse_mode="HTML")


@dp.callback_query(F.data.startswith("alert_del_"))
async def alert_del(callback: CallbackQuery):
    try:
        aid = int(callback.data.split("_", 2)[2])
    except Exception:
        await callback.answer("❌")
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM alerts WHERE id = ? AND user_id = ?",
                         (aid, callback.from_user.id))
        await db.commit()
    user = await get_user(callback.from_user.id)
    text, kb = await build_alerts_view(callback.from_user.id, user["lang"])
    await send_menu(callback, text, kb, IMG_NEW)
    await callback.answer(TEXTS[user["lang"]]["alert_deleted"])


# ============================================================
# PREMIUM
# ============================================================
def build_premium_kb(lang: str, info: dict, trial_used: int):
    t = TEXTS[lang]
    rows = []
    if not info["active"]:
        if not trial_used:
            rows.append([InlineKeyboardButton(text=t["btn_trial"], callback_data="premium_trial")])
        rows.append([InlineKeyboardButton(text=t["btn_pay_month"], callback_data="pay_month")])
        rows.append([InlineKeyboardButton(text=t["btn_pay_year"], callback_data="pay_year")])
    rows.append([InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@dp.callback_query(F.data == "premium_menu")
async def premium_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    info = await get_premium_info(callback.from_user.id)

    if info["active"]:
        if info["until"] is None:
            text = t["premium_active_forever"]
        elif info["is_trial"]:
            until_str = info["until"].strftime("%Y-%m-%d %H:%M UTC")
            text = t["premium_active_trial"].format(until=until_str)
        else:
            until_str = info["until"].strftime("%Y-%m-%d %H:%M UTC")
            text = t["premium_active"].format(until=until_str, days=info["days_left"])
    else:
        text = t["premium_sales"]

    kb = build_premium_kb(lang, info, user["trial_used"])
    await send_menu(callback, text, kb, IMG_PREMIUM)
    await callback.answer()


@dp.callback_query(F.data == "premium_trial")
async def premium_trial(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    if user["trial_used"]:
        await callback.answer(t["trial_used"], show_alert=True)
        return
    until = await activate_premium(callback.from_user.id, TRIAL_HOURS / 24, is_trial=True)
    until_str = until.strftime("%Y-%m-%d %H:%M UTC")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    await send_menu(callback, t["trial_started"].format(until=until_str), kb, IMG_PREMIUM)
    await callback.answer("🎁")


@dp.callback_query(F.data == "pay_month")
async def pay_month(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    try:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title="Solana Crypto Scout Premium",
            description=t["premium_desc_month"],
            payload="premium_month",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="Premium Month", amount=PREMIUM_MONTH_STARS)],
        )
    except Exception as e:
        logger.error(f"invoice error: {e}")
    await callback.answer()


@dp.callback_query(F.data == "pay_year")
async def pay_year(callback: CallbackQuery):
    user = await get_user(callback.from_user.id)
    t = TEXTS[user["lang"]]
    try:
        await bot.send_invoice(
            chat_id=callback.from_user.id,
            title="Solana Crypto Scout Premium",
            description=t["premium_desc_year"],
            payload="premium_year",
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="Premium Year", amount=PREMIUM_YEAR_STARS)],
        )
    except Exception as e:
        logger.error(f"invoice error: {e}")
    await callback.answer()


@dp.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery):
    await query.answer(ok=True)


@dp.message(F.successful_payment)
async def successful_payment(message: Message):
    payload = message.successful_payment.invoice_payload
    days = PREMIUM_MONTH_DAYS if payload == "premium_month" else PREMIUM_YEAR_DAYS
    until = await activate_premium(message.from_user.id, days, is_trial=False)
    user = await get_user(message.from_user.id)
    t = TEXTS[user["lang"]]
    until_str = until.strftime("%Y-%m-%d %H:%M UTC")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    await message.answer(
        t["premium_success"].format(until=until_str),
        reply_markup=kb, parse_mode="HTML"
    )


# ============================================================
# SCAN
# ============================================================
@dp.callback_query(F.data == "scan_token")
async def scan_token(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    user = await get_user(callback.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    if not await is_user_premium(callback.from_user.id):
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=t["btn_premium"], callback_data="premium_menu")],
            [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
        ])
        await send_menu(callback, t["premium_only"], kb, IMG_PREMIUM)
        await callback.answer()
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    try:
        if callback.message:
            await callback.message.delete()
    except Exception:
        pass
    await callback.message.answer(t["scan_prompt"], reply_markup=kb, parse_mode="HTML")
    await state.set_state(ScanState.waiting_mint)
    await callback.answer()


@dp.message(ScanState.waiting_mint)
async def scan_waiting_mint(message: Message, state: FSMContext):
    user = await get_user(message.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]

    mint = (message.text or "").strip()
    if not BASE58_RE.match(mint):
        await message.answer(t["scan_invalid_mint"])
        return

    await state.clear()
    loading = await message.answer(t["scan_loading"])

    now = time.time()
    cached = _SCAN_CACHE.get(mint)
    if cached and now - cached[0] < SCAN_TTL:
        dex, rug = cached[1], cached[2]
    else:
        dex = await fetch_token_dex(mint)
        rug = await fetch_rugcheck(mint)
        _SCAN_CACHE[mint] = (now, dex, rug)

    try:
        await loading.delete()
    except Exception:
        pass

    if not dex and not rug:
        await message.answer(t["scan_error"])
        return

    text = summarize_scan(mint, dex, rug, lang)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t["btn_scan_again"], callback_data="scan_token")],
        [InlineKeyboardButton(text=t["btn_back"], callback_data="main_menu")],
    ])
    if len(text) <= 1024:
        try:
            await message.answer_photo(photo=IMG_SCAN, caption=text, reply_markup=kb, parse_mode="HTML")
            return
        except Exception:
            pass
    await message.answer(_truncate(text, 4096), reply_markup=kb, parse_mode="HTML",
                         disable_web_page_preview=True)


# ============================================================
# AUTO NOTIFY
# ============================================================
async def auto_notify_new():
    try:
        pairs = await fetch_all_pairs(force=True)
        if not pairs:
            return

        now_ts = time.time()
        now_iso = datetime.now(timezone.utc).isoformat()

        async with aiosqlite.connect(DB_PATH) as db:
            async with db.execute(
                "SELECT user_id, lang, is_premium, premium_until, last_notify_ts FROM users"
            ) as cur:
                users = await cur.fetchall()

        for uid, lang, is_prem_db, prem_until, last_ts in users:
            if uid in ADMIN_IDS:
                is_prem = True
            else:
                is_prem = False
                if is_prem_db == 1:
                    if not prem_until:
                        is_prem = True
                    else:
                        until = _parse_iso(prem_until)
                        is_prem = bool(until and until > datetime.now(timezone.utc))

            interval = 60 if is_prem else 300
            if last_ts and (now_ts - last_ts) < interval:
                continue

            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT min_liq FROM alerts WHERE user_id = ? AND is_active = 1", (uid,)
                ) as cur:
                    thresholds = [r[0] for r in await cur.fetchall()]
            if not thresholds:
                continue

            async with aiosqlite.connect(DB_PATH) as db:
                async with db.execute(
                    "SELECT pair_address FROM user_seen_pairs WHERE user_id = ?", (uid,)
                ) as cur:
                    seen = {r[0] for r in await cur.fetchall()}

            new_for_user = []
            for p in pairs:
                if p["address"] in seen:
                    continue
                if any(p["liquidity"] >= th for th in thresholds):
                    new_for_user.append(p)

            async with aiosqlite.connect(DB_PATH) as db:
                await db.execute(
                    "UPDATE users SET last_notify_ts = ? WHERE user_id = ?",
                    (now_ts, uid)
                )
                await db.commit()

            if not new_for_user:
                continue

            new_for_user.sort(key=lambda x: x["age_sec"])
            new_for_user = new_for_user[:5]

            t = TEXTS[lang]
            text = f"{t['new_title']}\n━━━━━━━━━━━━━\n\n"
            for p in new_for_user:
                a = format_age(p["age_sec"], lang)
                risk = t[risk_level(p["liquidity"], p["vol_h1"], p["age_sec"], p["change_h1"])]
                text += (
                    f"🪙 <b>{html.escape(p['symbol'])}</b> · {a}\n"
                    f"💵 <code>${html.escape(p['price'])}</code>\n"
                    f"{t['risk_line'].format(risk=risk, liq=p['liquidity'], vol=p['vol_h1'])}\n"
                    f"🔗 <a href='https://dexscreener.com/solana/{p['address']}'>DexScreener</a>\n\n"
                )

            async with aiosqlite.connect(DB_PATH) as db:
                await db.executemany(
                    "INSERT OR IGNORE INTO user_seen_pairs (user_id, pair_address, seen_at) "
                    "VALUES (?, ?, ?)",
                    [(uid, p["address"], now_iso) for p in new_for_user]
                )
                await db.commit()

            try:
                await bot.send_message(uid, _truncate(text, 4096), parse_mode="HTML",
                                       disable_web_page_preview=True)
            except Exception as e:
                logger.warning(f"notify failed for {uid}: {e}")

    except Exception as e:
        logger.error(f"auto notify error: {e}")


# ============================================================
# AI FREE TEXT (registered LAST)
# ============================================================
@dp.message(StateFilter(None), F.text)
async def on_text(message: Message):
    text = (message.text or "").strip()
    if not text or text.startswith("/"):
        return

    user = await get_user(message.from_user.id)
    lang = user["lang"]
    t = TEXTS[lang]
    is_prem = await is_user_premium(message.from_user.id)

    if len(text) > 1000:
        await message.answer(t["ai_too_long"])
        return
    if not _check_ai_rate(message.from_user.id, is_prem):
        await message.answer(t["ai_rate_limit"])
        return

    thinking = await message.answer(t["ai_thinking"])
    answer = await ask_ai(message.from_user.id, text, lang, is_prem)
    try:
        await thinking.delete()
    except Exception:
        pass

    await add_ai_history(message.from_user.id, "user", text)
    await add_ai_history(message.from_user.id, "assistant", answer)

    safe = _truncate(html.escape(answer), 4000)
    try:
        await message.answer(safe, parse_mode="HTML")
    except Exception:
        await message.answer(_truncate(answer, 4000))


# ============================================================
# MAIN
# ============================================================
async def set_commands():
    await bot.set_my_commands([
        BotCommand(command="start", description="Start / Перезапуск"),
    ])


async def main():
    await init_db()
    await set_commands()
    scheduler.add_job(auto_notify_new, "interval", minutes=1)
    scheduler.start()
    logger.info("Solana Crypto Scout (Premium + /stats) started")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
