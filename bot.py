import asyncio
import sqlite3
import random
from aiogram import Bot, Dispatcher
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext

TOKEN = "7991920232:AAFgSw82BeYdJ0imvYoaNkashAtoMd9gyC0"
ADMIN_ID = 7810887250

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# БД
conn = sqlite3.connect("game_bot.db")
cursor = conn.cursor()
cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    balance INTEGER DEFAULT 2500
)
""")
conn.commit()

def get_user(user_id):
    cursor.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    row = cursor.fetchone()
    if not row:
        cursor.execute("INSERT INTO users (user_id, balance) VALUES (?, 2500)", (user_id,))
        conn.commit()
        return 2500
    return row[0]

def update_balance(user_id, delta):
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (delta, user_id))
    conn.commit()

def is_admin(user_id):
    return user_id == ADMIN_ID

# ================= СТАРТ =================

@dp.message(lambda m: m.text and m.text.lower() == "старт")
async def start(m: Message):
    await m.answer(
        "🎮 Команды:\n"
        "Мины [ставка]\n"
        "Б — баланс\n"
        "Топ т\n"
        "Т [сумма] (ответом)"
    )

@dp.message(lambda m: m.text and m.text.lower() in ["б", "баланс"])
async def balance(m: Message):
    bal = get_user(m.from_user.id)
    await m.answer(f"💰 Баланс: {bal}")

# ================= МИНЫ =================

class Game(StatesGroup):
    mines = State()

def create_keyboard(clicked):
    kb = []
    for i in range(5):
        row = []
        for j in range(5):
            idx = i*5+j
            if idx in clicked:
                row.append(InlineKeyboardButton(text="🟩", callback_data="none"))
            else:
                row.append(InlineKeyboardButton(text="🟦", callback_data=f"c_{idx}"))
        kb.append(row)
    kb.append([InlineKeyboardButton(text="💰 ЗАБРАТЬ", callback_data="cash")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

@dp.message(lambda m: m.text and m.text.lower().startswith("мины"))
async def mines(m: Message, state: FSMContext):
    try:
        bet = int(m.text.split()[1])
    except:
        return
    
    bal = get_user(m.from_user.id)
    if bet <= 0 or bet > bal:
        await m.answer("❌ Неверная ставка")
        return
    
    update_balance(m.from_user.id, -bet)
    
    bombs = set(random.sample(range(25), 5))
    
    await state.set_state(Game.mines)
    await state.update_data(bet=bet, bombs=bombs, clicked=set())
    
    await m.answer("💣 МИНЫ", reply_markup=create_keyboard(set()))

@dp.callback_query(lambda c: c.data.startswith("c_"))
async def click(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data:
        return
    
    idx = int(callback.data.split("_")[1])
    
    if idx in data["bombs"]:
        await callback.message.edit_text("💥 ПРОИГРАЛ")
        await state.clear()
        return
    
    clicked = data["clicked"]
    clicked.add(idx)
    
    mult = 1 + len(clicked)*0.4
    win = int(data["bet"] * mult)
    
    await state.update_data(clicked=clicked)
    
    await callback.message.edit_text(
        f"💣 x{mult:.2f}\n💰 {win}",
        reply_markup=create_keyboard(clicked)
    )

@dp.callback_query(lambda c: c.data == "cash")
async def cash(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data:
        return
    
    win = int(data["bet"] * (1 + len(data["clicked"])*0.4))
    update_balance(callback.from_user.id, win)
    
    await callback.message.edit_text(f"✅ Забрал {win}")
    await state.clear()

# ================= АДМИН =================

@dp.message(lambda m: m.text and m.text.lower().startswith("дать т"))
async def give(m: Message):
    if not is_admin(m.from_user.id):
        return
    if not m.reply_to_message:
        return
    
    try:
        amount = int(m.text.split()[2])
    except:
        return
    
    uid = m.reply_to_message.from_user.id
    update_balance(uid, amount)
    
    await m.answer(f"🛡️ Выдано {amount}")

@dp.message(lambda m: m.text and m.text.lower().startswith("отобрать т"))
async def take(m: Message):
    if not is_admin(m.from_user.id):
        return
    if not m.reply_to_message:
        return
    
    try:
        amount = int(m.text.split()[2])
    except:
        return
    
    uid = m.reply_to_message.from_user.id
    update_balance(uid, -amount)
    
    await m.answer(f"❌ Забрано {amount}")

# ================= ПЕРЕВОД =================

@dp.message(lambda m: m.text and m.text.lower().startswith("т "))
async def transfer(m: Message):
    if not m.reply_to_message:
        return
    
    try:
        amount = int(m.text.split()[1])
    except:
        return
    
    sender = m.from_user.id
    target = m.reply_to_message.from_user.id
    
    if sender == target:
        return
    
    bal = get_user(sender)
    if amount <= 0 or amount > bal:
        await m.answer("❌ Ошибка суммы")
        return
    
    update_balance(sender, -amount)
    update_balance(target, amount)
    
    await m.answer(f"✅ Перевод {amount}")

# ================= ТОП =================

@dp.message(lambda m: m.text and m.text.lower() == "топ т")
async def top(m: Message):
    cursor.execute("SELECT user_id, balance FROM users ORDER BY balance DESC LIMIT 10")
    users = cursor.fetchall()
    
    text = "🏆 ТОП:\n\n"
    
    for i, (uid, bal) in enumerate(users, 1):
        try:
            user = await bot.get_chat(uid)
            name = f"@{user.username}" if user.username else user.first_name
        except:
            name = str(uid)
        
        text += f"{i}. {name} — {bal}\n"
    
    await m.answer(text)

# ================= ЗАПУСК =================

async def main():
    print("✅ Бот запущен")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())