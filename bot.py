import os
import io
import asyncio
import aiohttp
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import (
    Message, ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
    CallbackQuery, BufferedInputFile
)
from groq import AsyncGroq

from database import (
    init_db, get_or_create_user, increment_message_count,
    add_vocab, get_due_vocab, update_vocab_review,
    get_all_users, get_user_stats
)
from ai_service import correct_grammar, generate_word_details, generate_quiz
from tts_service import synthesize

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
groq_voice = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

MAIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📝 Grammar Check"), KeyboardButton(text="📚 Vocabulary")],
        [KeyboardButton(text="❓ Quiz"), KeyboardButton(text="🎤 Voice")],
        [KeyboardButton(text="📊 Stats")],
    ],
    resize_keyboard=True
)

active_quiz = {}

@dp.message(CommandStart())
async def start(msg: Message):
    await get_or_create_user(msg.from_user.id, msg.from_user.username or "", msg.from_user.full_name)
    await msg.answer(
        f"မင်္ဂလာပါ {msg.from_user.first_name}! 👋\n\n"
        f"English သင်ယူဖို့ Bot ပါ။\n\n"
        f"📝 Grammar Check — စာကြောင်းရိုက်ပြီး စစ်ပါ\n"
        f"📚 Vocabulary — စကားလုံး ထည့်/ပြန်လေ့ကျင့်\n"
        f"❓ Quiz — လေ့ကျင့်ခန်း ဖြေပါ\n"
        f"🎤 Voice — အသံပို့ပြီး လေ့ကျင့်ပါ\n"
        f"📊 Stats — တိုးတက်မှု ကြည့်ပါ",
        reply_markup=MAIN_KB
    )

@dp.message(F.text == "📊 Stats")
async def stats(msg: Message):
    s = await get_user_stats(msg.from_user.id)
    await msg.answer(
        f"📊 **သင့်တိုးတက်မှု**\n\n"
        f"📚 စကားလုံး: {s['vocab_count']}\n"
        f"✅ မှန်ကန်မှု: {s['correct']}\n"
        f"💬 ပို့ပြီးစာ: {s['messages']}",
        parse_mode="Markdown"
    )

@dp.message(F.text == "📚 Vocabulary")
async def vocab_menu(msg: Message):
    await msg.answer(
        "📚 စကားလုံးအသစ် ထည့်ဖို့ စကားလုံးရိုက်ပို့ပါ (ဥပမာ — `apple`)\n\n"
        "ပြန်လေ့ကျင့်ဖို့ `/review` ရိုက်ပါ။"
    )

@dp.message(F.text == "/review")
async def review(msg: Message):
    due = await get_due_vocab(msg.from_user.id, limit=1)
    if not due:
        await msg.answer("🎉 ဒီနေ့ ပြန်လေ့ကျင့်ဖို့ မရှိပါ။")
        return
    v = due[0]
    quiz = await generate_quiz(v["word"], v["meaning_mm"])
    if not quiz:
        await msg.answer("⚠️ ခဏနေမှ ပြန်စမ်းပါ။")
        return
    active_quiz[msg.from_user.id] = {"vocab_id": v["id"], "correct": quiz["correct_index"]}
    buttons = [[InlineKeyboardButton(text=opt, callback_data=f"q:{i}")] for i, opt in enumerate(quiz["options"])]
    await msg.answer(
        f"❓ **{quiz['question']}**",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
        parse_mode="Markdown"
    )

@dp.callback_query(F.data.startswith("q:"))
async def answer_quiz(cb: CallbackQuery):
    uid = cb.from_user.id
    if uid not in active_quiz:
        await cb.answer("ထပ်စပါ။")
        return
    selected = int(cb.data.split(":")[1])
    correct = active_quiz[uid]["correct"]
    await update_vocab_review(active_quiz[uid]["vocab_id"], selected == correct)
    del active_quiz[uid]
    if selected == correct:
        await cb.message.edit_text("✅ မှန်ပါတယ်! 🎉")
    else:
        await cb.message.edit_text(f"❌ မှားပါတယ်။ မှန်တာ: {correct + 1} ခု")
    await cb.answer()

@dp.message(F.text == "❓ Quiz")
async def quiz_btn(msg: Message):
    await review(msg)

@dp.message(F.text == "🎤 Voice")
async def voice_menu(msg: Message):
    await msg.answer("🎤 အင်္ဂလိပ်လို အသံဖိုင် ပို့ပါ။ စာသားပြောင်းပြီး စစ်ပေးမယ်။")

@dp.message(F.voice)
async def handle_voice(msg: Message):
    await msg.answer("🎧 နားထောင်နေပါတယ်...")
    file = await bot.get_file(msg.voice.file_id)
    buf = io.BytesIO()
    await bot.download_file(file.file_path, buf)
    buf.name = "voice.ogg"
    buf.seek(0)
    try:
        tr = await groq_voice.audio.transcriptions.create(model="whisper-large-v3", file=buf)
        text = tr.text
    except Exception:
        await msg.answer("⚠️ အသံ ဖတ်မရပါ။ ထပ်စမ်းပါ။")
        return
    if not text.strip():
        await msg.answer("🤔 ဘာမှ မကြားရပါ။")
        return
    result = await correct_grammar(text)
    score = result.get("score", 0)
    emoji = "🎉" if score >= 90 else "👍" if score >= 70 else "📝"
    await msg.answer(
        f"🎤 **မင်းပြောတာ:**\n_{text}_\n\n"
        f"{emoji} **Score: {score}/100**\n\n"
        f"✅ **ပြင်ပြီး:**\n{result['corrected']}\n\n"
        f"💡 {result['explanation_mm']}",
        parse_mode="Markdown"
    )
    try:
        audio = await synthesize(result['corrected'])
        await msg.answer_voice(BufferedInputFile(audio, filename="reply.mp3"), caption="🔊 မှန်ကန်တဲ့ အသံထွက်")
    except Exception:
        pass

@dp.message(F.text == "📝 Grammar Check")
async def grammar_btn(msg: Message):
    await msg.answer("📝 သင့်အင်္ဂလိပ်စာကြောင်း ရိုက်ပို့ပါ။")

@dp.message(F.text & ~F.text.startswith("/") & (F.text.len() > 2))
async def handle_text(msg: Message):
    if msg.text in ["📝 Grammar Check", "📚 Vocabulary", "❓ Quiz", "🎤 Voice", "📊 Stats"]:
        return
    await increment_message_count(msg.from_user.id)

    # Single English word → add to vocab
    if msg.text.strip().replace("-", "").replace("'", "").replace(" ", "").isalpha() and " " not in msg.text.strip():
        word = msg.text.strip().lower()
        details = await generate_word_details(word)
        await add_vocab(msg.from_user.id, word, details["meaning_mm"], details["example"])
        await msg.answer(
            f"✅ **{details['word']}** ထည့်ပြီးပါပြီ\n\n"
            f"📖 **အဓိပ္ပာယ်:** {details['meaning_mm']}\n"
            f"📝 **ဥပမာ:** _{details['example']}_",
            parse_mode="Markdown"
        )
        return

    # Sentence → grammar check
    result = await correct_grammar(msg.text)
    score = result.get("score", 0)
    emoji = "🎉" if score >= 90 else "👍" if score >= 70 else "📝"
    await msg.answer(
        f"{emoji} **Score: {score}/100**\n\n"
        f"❌ **မူရင်း:**\n{result['original']}\n\n"
        f"✅ **ပြင်ပြီး:**\n{result['corrected']}\n\n"
        f"💡 **ရှင်းပြချက်:**\n{result['explanation_mm']}\n\n"
        f"📌 **Tip:**\n{result['tip_mm']}",
        parse_mode="Markdown"
    )

# HTTP server for Render health check + self-ping
from aiohttp import web

async def health(request):
    return web.Response(text="OK")

async def self_ping():
    url = os.getenv("RENDER_EXTERNAL_URL")
    if not url:
        return
    while True:
        await asyncio.sleep(600)  # 10 minutes
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as resp:
                    print(f"Self-ping: {resp.status}")
        except Exception as e:
            print(f"Ping fail: {e}")

async def main():
    await init_db()

    # Start HTTP server for Render
    app = web.Application()
    app.router.add_get("/", health)
    runner = web.AppRunner(app)
    await runner.setup()
    
    # Render က PORT ကို 10000 ပေးတယ်။ မရှိရင် 8080 ကို သုံးမယ်။
    port = int(os.environ.get("PORT", 8080)) 
    
    # 0.0.0.0 မှာ Bind လုပ်ရမယ် (localhost မဟုတ်ဘူး)
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"✅ HTTP server listening on 0.0.0.0:{port}")

    asyncio.create_task(self_ping())

    # Delete webhook (use polling)
    await bot.delete_webhook(drop_pending_updates=True)
    print("✅ Bot starting (polling)...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
