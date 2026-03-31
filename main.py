import asyncio
import asyncpg
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, CommandObject

# --- 1. НАСТРОЙКИ (Берем из переменных окружения для безопасности) ---
API_TOKEN = os.getenv('BOT_TOKEN')
# Ссылка из Supabase (URI): postgresql://postgres:[пароль]@db.example.supabase.co:5432/postgres
DB_URL = os.getenv('DATABASE_URL')
BOT_USERNAME = 'Your_Secret_Messege_bot'

bot = Bot(token=API_TOKEN)
dp = Dispatcher()
active_chats = {}

# --- 2. БАЗА ДАННЫХ ---
async def init_db():
    conn = await asyncpg.connect(DB_URL)
    await conn.execute('''
        CREATE TABLE IF NOT EXISTS messages 
        (id SERIAL PRIMARY KEY, s_id BIGINT, s_name TEXT, r_id BIGINT, txt TEXT)
    ''')
    await conn.close()

# --- 3. ЛОГИКА БОТА ---

@dp.message(CommandStart())
async def start_handler(message: types.Message, command: CommandObject):
    user_id = message.from_user.id
    target_id = command.args

    if target_id:
        active_chats[user_id] = int(target_id)
        await message.answer("🤫 <b>РЕЖИМ АНОНИМНОСТИ ВКЛЮЧЕН!</b>\n\nНапиши текст сообщения.", parse_mode="HTML")
    else:
        link = f"https://t.me/{BOT_USERNAME}?start={user_id}"
        btn = types.InlineKeyboardButton(text="🚀 ПРОВЕРИТЬ", url=f"tg://resolve?domain={BOT_USERNAME}&start={user_id}")
        await message.answer(
            f"🚀 <b>Твоя ссылка:</b>\n<code>{link}</code>",
            reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[btn]]),
            parse_mode="HTML"
        )

@dp.message(F.text, ~F.text.startswith('/'))
async def message_handler(message: types.Message):
    u_id = message.from_user.id
    if u_id in active_chats:
        target_id = active_chats[u_id]
        sender_name = message.from_user.full_name

        # Сохранение в Postgres
        conn = await asyncpg.connect(DB_URL)
        m_id = await conn.fetchval(
            "INSERT INTO messages (s_id, s_name, r_id, txt) VALUES ($1, $2, $3, $4) RETURNING id",
            u_id, sender_name, target_id, message.text
        )
        await conn.close()

        rev_btn = types.InlineKeyboardButton(text="🕵️ Узнать автора (25 ⭐️)", callback_data=f"buy_{m_id}")

        try:
            await bot.send_message(
                target_id,
                f"📩 <b>Новое анонимное сообщение:</b>\n\n{message.text}",
                reply_markup=types.InlineKeyboardMarkup(inline_keyboard=[[rev_btn]]),
                parse_mode="HTML"
            )
            await message.answer("✅ Отправлено анонимно!")
            del active_chats[u_id]
        except:
            await message.answer("❌ Пользователь заблокировал бота.")
    else:
        await message.answer("Перейди по ссылке пользователя!")

@dp.callback_query(F.data.startswith("buy_"))
async def create_invoice(call: types.CallbackQuery):
    msg_id = int(call.data.split("_")[1])
    await bot.send_invoice(
        chat_id=call.from_user.id,
        title="Раскрытие автора",
        description=f"Узнать автора сообщения №{msg_id}",
        payload=f"reveal_{msg_id}",
        provider_token="",
        currency="XTR",
        prices=[types.LabeledPrice(label="Узнать автора", amount=25)]
    )
    await call.answer()

@dp.pre_checkout_query()
async def pre_checkout_confirm(query: types.PreCheckoutQuery):
    await query.answer(ok=True)

@dp.message(F.successful_payment)
async def payment_done(message: types.Message):
    msg_id = int(message.successful_payment.invoice_payload.split("_")[1])

    conn = await asyncpg.connect(DB_URL)
    res = await conn.fetchrow("SELECT s_name, s_id FROM messages WHERE id = $1", msg_id)
    await conn.close()

    if res:
        mention = f'<a href="tg://user?id={res["s_id"]}">{res["s_name"]}</a>'
        await message.answer(f"✅ Автор: {mention}\n🆔 ID: <code>{res['s_id']}</code>", parse_mode="HTML")

async def main():
    await init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
