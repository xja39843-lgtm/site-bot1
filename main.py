import asyncio
import logging
import sqlite3
import random
import string
import aiohttp
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiohttp import web

# ================= الإعدادات =================
BOT_TOKEN = "9137981023:AAH5Ux8iVLn40sTKeZpa-QdVrezXFKTUf3s"
OWNER_ID = 9137981023
# ==============================================

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= قاعدة البيانات (SQLite) =================
conn = sqlite3.connect("bot_database.db", check_same_thread=False)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT,
    is_approved INTEGER DEFAULT 0,
    key_used TEXT
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS keys (
    key_code TEXT PRIMARY KEY,
    duration_days INTEGER,
    max_devices INTEGER DEFAULT 1,
    used_by INTEGER DEFAULT 0
)
""")
conn.commit()

# ================= الحالات (FSM) =================
class AdminStates(StatesGroup):
    waiting_for_key_duration = State()

class UserStates(StatesGroup):
    waiting_for_website_request = State()

# ================= دوال مساعدة =================
def generate_key():
    return "SITE-" + ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))

def check_user_access(user_id):
    cursor.execute("SELECT is_approved FROM users WHERE user_id = ?", (user_id,))
    res = cursor.fetchone()
    return res and res[0] == 1

# دالة توليد الموقع (تقدر تربيها مع OpenAI API هنا)
async def generate_website_code(prompt):
    await asyncio.sleep(2) # محاكاة للتفكير
    return f"<b>تم إنشاء موقعك بنجاح! ✅</b>\n\n<b>طلبك:</b> {prompt}\n\n<i>(هنا يضع كود HTML/CSS الذي يولده الذكاء الاصطناعي)</i>"

# ================= أزرار الأدمن =================
def get_admin_keyboard():
    kb = [
        [KeyboardButton(text="🔑 إنشاء مفتاح"), KeyboardButton(text="📊 الإحصائيات")],
        [KeyboardButton(text="📢 رسالة جماعية"), KeyboardButton(text="🔙 رجوع")]
    ]
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)

# ================= أوامر البداية =================
@dp.message(Command("start"))
async def start_cmd(message: types.Message):
    user_id = message.from_user.id
    username = message.from_user.username or "لا يوجد"
    
    # تسجيل المستخدم
    cursor.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)", (user_id, username))
    conn.commit()

    if user_id == OWNER_ID:
        await message.answer(f"أهلاً بك يا مدير 👑\nلوحة التحكم جاهزة.", reply_markup=get_admin_keyboard())
    else:
        if check_user_access(user_id):
            await message.answer("أهلاً بك! ✅\nحسابك مفعل. أرسل لي وصف الموقع الذي تريده وسأقوم بإنشائه.")
        else:
            await message.answer("🔒 <b>البوت محمي!</b>\n\nعذراً، يجب عليك إدخال مفتاح تفعيل للاستفادة من خدماتنا.\nأرسل المفتاح الآن:", parse_mode="HTML")

# ================= التحقق من المفتاح =================
@dp.message(F.text.startswith("SITE-"))
async def handle_key(message: types.Message):
    user_id = message.from_user.id
    key = message.text.strip()

    if check_user_access(user_id):
        await message.answer("أنت مفعل مسبقاً ✅")
        return

    cursor.execute("SELECT used_by FROM keys WHERE key_code = ?", (key,))
    result = cursor.fetchone()

    if result:
        if result[0] == 0: # مفتاح جديد
            cursor.execute("UPDATE keys SET used_by = ? WHERE key_code = ?", (user_id, key))
            cursor.execute("UPDATE users SET is_approved = 1, key_used = ? WHERE user_id = ?", (key, user_id))
            conn.commit()
            await message.answer("🎉 <b>تم تفعيل حسابك بنجاح!</b>\n\nيمكنك الآن إرسال طلبك لإنشاء موقع.", parse_mode="HTML")
        else:
            await message.answer("❌ هذا المفتاح مستعمل من قبل.")
    else:
        await message.answer("❌ المفتاح غير صحيح.")

# ================= طلبات المستخدمين =================
@dp.message(F.text & ~F.text.startswith("/"))
async def user_request(message: types.Message, state: FSMContext):
    user_id = message.from_user.id
    
    # التعامل مع أزرار الأدمن
    if user_id == OWNER_ID:
        if message.text == "🔑 إنشاء مفتاح":
            await message.answer("أرسل عدد الأيام للمفتاح (مثال: 30):")
            await state.set_state(AdminStates.waiting_for_key_duration)
            return
        elif message.text == "📊 الإحصائيات":
            cursor.execute("SELECT COUNT(*) FROM users")
            total_users = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM users WHERE is_approved = 1")
            active_users = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM keys WHERE used_by = 0")
            available_keys = cursor.fetchone()[0]
            await message.answer(f"📊 <b>الإحصائيات:</b>\n\n👥 إجمالي المستخدمين: {total_users}\n✅ المستخدمين المفعلين: {active_users}\n🔑 مفاتيح متاحة: {available_keys}", parse_mode="HTML")
            return
        elif message.text == "🔙 رجوع":
            await message.answer("القائمة الرئيسية:", reply_markup=get_admin_keyboard())
            return

    # التعامل مع طلبات المستخدمين العاديين
    if not check_user_access(user_id):
        await message.answer("🔒 يجب تفعيل حسابك أولاً. أرسل مفتاح التفعيل.")
        return

    await message.answer("⏳ جاري تحليل طلبك وتوليد الموقع...")
    response = await generate_website_code(message.text)
    await message.answer(response, parse_mode="HTML")

# ================= معالجة إنشاء المفتاح من الأدمن =================
@dp.message(AdminStates.waiting_for_key_duration)
async def process_key_creation(message: types.Message, state: FSMContext):
    if message.from_user.id != OWNER_ID:
        return
    
    if not message.text.isdigit():
        await message.answer("❌ أرسل رقم صحيح للأيام.")
        return

    days = int(message.text)
    new_key = generate_key()

    cursor.execute("INSERT INTO keys (key_code, duration_days, max_devices) VALUES (?, ?, 1)", (new_key, days))
    conn.commit()
    
    await state.clear()
    await message.answer(f"✅ <b>تم إنشاء المفتاح بنجاح!</b>\n\n🔑 المفتاح: <code>{new_key}</code>\n⏳ المدة: {days} يوم\n💻 جهاز واحد فقط.", parse_mode="HTML")

# ================= تشغيل البوت على Railway =================
async def health_check(request):
    return web.Response(text="Bot is running!")

async def web_server():
    app = web.Application()
    app.router.add_get('/', health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, '0.0.0.0', 8080) # Railway يعطيك PORT تلقائي
    await site.start()

async def main():
    await web_server()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
