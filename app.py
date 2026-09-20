import os, json, asyncio, logging, uuid, shutil
from datetime import datetime, timezone, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton, ChatMemberUpdated
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, ChatMemberHandler, CallbackQueryHandler

last_sent_times = {}
pre_deleted_keys = set()

# ========== تسجيل الأخطاء ==========
from logging.handlers import RotatingFileHandler
error_log_file = "bot_errors_a7k3m9x2.log"   # اسم ثابت: السجل يبقى بعد إعادة التشغيل
logging.basicConfig(
    handlers=[RotatingFileHandler(error_log_file, maxBytes=1_000_000, backupCount=2, encoding="utf-8")],
    level=logging.ERROR,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
dlog = logging.getLogger("autodel")   # سجل الحذف التلقائي (INFO للقنوات فقط لتجنب الضخامة)
dlog.setLevel(logging.INFO)

BOT_TOKEN = "8882589526:AAEro1KATl4qlInPLb7BN07Yc87N8B2pCxA"
BOT_USERNAME = "a_222hBOT"
OWNER_USERNAME = "Malakk211"
OTHER_ADMIN_USERNAME = "a_222hi"
OWNER_ID = 7517892177
OTHER_ADMIN_ID = 8518959681
SOURCE_GROUP_ID = -1003782127974

# ========== أسماء ملفات خارجية عشوائية ==========
CHANNELS_FILE = "data_x7k2m9p4q1w5v8c3r6t9y2u5i8o1a4.txt"
SCHEDULE_FILE = "msg_a8s5d2f1g4h7j0k3l6m9n2p5q8r1t4.json"
SCHEDULE_TIMES_FILE = "times_z1x2c3v4b5n6m7a8s9d0f1g2h3j4.json"
ADMINS_FILE = "adm_d4e5r6t7y8u9i0o1p2q3w4e5r6t7.json"
TASKS_FILE = "task_q1w2e3r4t5y6u7i8o9p0a1s2d3f4.json"
USERS_FILE = "usr_h7j8k9l0m1n2b3v4c5x6z7a8s9d0.json"
CHANNEL_LINKS_FILE = "links_p0o9i8u7y6t5r4e3w2q1a2s3d4.json"
START_MSG_FILE = "start_f1g2h3j4k5l6m7n8b9v0c1x2z3.json"
CHANNEL_ADDERS_FILE = "adder_k1p2q3r4s5t6u7v8w9x0y1z2a3.json"
CHANNEL_SETTINGS_FILE = "chset_b1c2d3e4f5g6h7i8j9k0l1m2n3.json"
GLOBAL_FEATURES_FILE = "glbf_a1b2c3d4e5f6g7h8i9j0k1l2.json"
LAST_MESSAGES_FILE = "lastm_x1y2z3a4b5c6d7e8f9g0h1i2j3k4.json"

def ensure_file(filename, default=""):
    if not os.path.exists(filename):
        with open(filename, "w", encoding="utf-8") as f:
            if isinstance(default, (dict, list)):
                json.dump(default, f, ensure_ascii=False)
            else:
                f.write(str(default))

def load_channels():
    global channels
    ensure_file(CHANNELS_FILE)
    channels.clear()
    with open(CHANNELS_FILE) as f:
        for line in f:
            line = line.strip()
            if line: channels.add(line)

def save_channels():
    with open(CHANNELS_FILE, "w") as f:
        for ch in channels: f.write(ch + "\n")

def load_scheduled_msg():
    global scheduled_msg
    default = {"type": "text", "text": "", "photo": None, "caption": "", "days": [0,1,2,3,4,5,6]}
    ensure_file(SCHEDULE_FILE, default)
    with open(SCHEDULE_FILE) as f:
        data = json.load(f)
        if "type" not in data:
            data["type"] = "photo" if data.get("photo") else "text"
            if data["type"] == "text": data["text"] = data.get("caption", "")
        if "days" not in data: data["days"] = [0,1,2,3,4,5,6]
        scheduled_msg = data

def save_scheduled_msg():
    with open(SCHEDULE_FILE, "w") as f: json.dump(scheduled_msg, f, ensure_ascii=False)

def load_schedule_times():
    global schedule_times
    defaults = {"single_time": None, "morning": "05:00", "evening": "17:00"}
    ensure_file(SCHEDULE_TIMES_FILE, defaults)
    with open(SCHEDULE_TIMES_FILE) as f:
        data = json.load(f)
        for key in defaults:
            if key not in data: data[key] = defaults[key]
        schedule_times = data

def save_schedule_times():
    with open(SCHEDULE_TIMES_FILE, "w") as f: json.dump(schedule_times, f, ensure_ascii=False)

def load_admins():
    global extra_admins
    ensure_file(ADMINS_FILE, [])
    with open(ADMINS_FILE) as f:
        try:
            data = json.load(f)
            if isinstance(data, list): extra_admins = set(data)
        except: extra_admins = set()

def save_admins():
    with open(ADMINS_FILE, "w") as f: json.dump(list(extra_admins), f, ensure_ascii=False)

def load_tasks():
    global tasks
    ensure_file(TASKS_FILE, [])
    with open(TASKS_FILE) as f:
        try:
            tasks = json.load(f)
            for t in tasks:
                if "type" not in t: t["type"] = "photo" if t.get("photo") else "text"
                if "days" not in t: t["days"] = [0,1,2,3,4,5,6]
                if "id" not in t: t["id"] = uuid.uuid4().hex[:8]
        except: tasks = []

def save_tasks():
    with open(TASKS_FILE, "w") as f: json.dump(tasks, f, ensure_ascii=False)

def load_users():
    global bot_users
    ensure_file(USERS_FILE, [])
    with open(USERS_FILE) as f:
        try:
            data = json.load(f)
            if isinstance(data, list): bot_users = set(data)
        except: bot_users = set()

def save_users():
    with open(USERS_FILE, "w") as f: json.dump(list(bot_users), f, ensure_ascii=False)

def load_channel_links():
    global channel_links
    default = [
        {"name": "قناتنا لنشر الفوائد 🌱", "url": "https://t.me/a_222h3"},
        {"name": "قناتنا لنشر الكتب الإسلامية 📚", "url": "https://t.me/Islamic_bookssss"},
        {"name": "قناتنا لنشر شروحات الكتب 📚", "url": "https://t.me/a_222v"}
    ]
    ensure_file(CHANNEL_LINKS_FILE, default)
    with open(CHANNEL_LINKS_FILE) as f:
        try:
            data = json.load(f)
            if isinstance(data, list): channel_links = data
        except: channel_links = default

def save_channel_links():
    with open(CHANNEL_LINKS_FILE, "w") as f: json.dump(channel_links, f, ensure_ascii=False)

def load_start_text():
    global custom_start_text
    ensure_file(START_MSG_FILE, DEFAULT_START_TEXT)
    with open(START_MSG_FILE, encoding="utf-8") as f:
        custom_start_text = f.read().strip()
    if not custom_start_text: custom_start_text = DEFAULT_START_TEXT

def save_start_text(text):
    global custom_start_text
    custom_start_text = text
    with open(START_MSG_FILE, "w", encoding="utf-8") as f: f.write(text)

def load_channel_adders():
    global channel_adders
    ensure_file(CHANNEL_ADDERS_FILE, {})
    with open(CHANNEL_ADDERS_FILE) as f:
        try: channel_adders = json.load(f)
        except: channel_adders = {}

def save_channel_adders():
    with open(CHANNEL_ADDERS_FILE, "w") as f: json.dump(channel_adders, f, ensure_ascii=False)

def load_channel_settings():
    global channel_settings
    ensure_file(CHANNEL_SETTINGS_FILE, {})
    with open(CHANNEL_SETTINGS_FILE) as f:
        try: channel_settings = json.load(f)
        except: channel_settings = {}

def save_channel_settings():
    with open(CHANNEL_SETTINGS_FILE, "w") as f: json.dump(channel_settings, f, ensure_ascii=False)

def load_global_features():
    global global_features
    default = {
        "sleep_enabled": True, "friday_enabled": True, "tasbih_enabled": True,
        "sleep_msg": {"type": "text", "text": "🛌 أذكار النوم: ..."},
        "friday_msg": {"type": "text", "text": "🌿 سنن الجمعة: ...", "time": "15:00"},
        "tasbih_msg": {"type": "text", "text": " أذكار وادعية: ...", "time": "08:00"},
    }
    ensure_file(GLOBAL_FEATURES_FILE, default)
    with open(GLOBAL_FEATURES_FILE) as f:
        try: global_features = json.load(f)
        except: pass

def save_global_features():
    with open(GLOBAL_FEATURES_FILE, "w") as f: json.dump(global_features, f, ensure_ascii=False)

def load_last_messages():
    global last_messages
    ensure_file(LAST_MESSAGES_FILE, {})
    with open(LAST_MESSAGES_FILE) as f:
        try: last_messages = json.load(f)
        except: last_messages = {}

def save_last_messages():
    with open(LAST_MESSAGES_FILE, "w") as f: json.dump(last_messages, f, ensure_ascii=False)

channels = set()
scheduled_msg = {}
schedule_times = {}
tasks = []
base_admins = {OWNER_ID, OTHER_ADMIN_ID}
extra_admins = set()
bot_users = set()
channel_links = []
custom_start_text = ""
channel_adders = {}
channel_settings = {}
global_features = {}
last_messages = {}

DEFAULT_START_TEXT = (
    "👋 الســلام علــيكـم و رحــمة اللّٰه و بـركاتـــه\n\n"
    "هذا البوت لنشر الأذكار في قناتك أو مجموعتك\n\n"
    "📌 لإضافة قناتك او مجموعتك <a href='http://telegram.me/a_222hBOT?startgroup&startchannel&admin'>أضغط هنا</a>\n"
)

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton("أذكار الصباح والمساء")],
        [KeyboardButton("أذكار النوم"), KeyboardButton("سنن الجمعة"), KeyboardButton("أذكار وادعية")],
        [KeyboardButton("حذف الرسائل السابقة")],
        [KeyboardButton("إضافة قناة أو مجموعة")],
    ],
    resize_keyboard=True
)

awaiting_new_msg = False
waiting_for_task = False
waiting_for_edit = False
edit_task_index = None
waiting_for_user_msg = False
waiting_for_start_text = False
collecting_backup = False
backup_files_received = {}

app = None

DAY_NAMES = {0: "الإثنين", 1: "الثلاثاء", 2: "الأربعاء", 3: "الخميس", 4: "الجمعة", 5: "السبت", 6: "الأحد"}

# ========== دوال الحذف والتتبع ==========
def _is_channel_chat(chat_id):
    try: return int(chat_id) < 0
    except: return False

def _is_already_gone(e):
    m = str(e).lower()
    return "message to delete not found" in m or "message_id_invalid" in m

async def delete_previous_message(category, chat_id):
    try:
        cat_data = last_messages.get(category, {})
        entries = cat_data.get(str(chat_id))
        if not entries:
            if _is_channel_chat(chat_id):
                dlog.info(f"[{category}] {chat_id}: لا توجد رسالة سابقة مسجلة للحذف")
            return
        if isinstance(entries, dict):
            entries = [entries]
        now_ts = int(datetime.now(timezone.utc).timestamp())
        remaining = []
        for entry in entries:
            if isinstance(entry, dict):
                old_id = entry.get("message_id")
                ts = entry.get("timestamp", 0)
            else:
                old_id = entry
                ts = 0
            if not old_id:
                continue
            try:
                await app.bot.delete_message(chat_id=int(chat_id), message_id=int(old_id))
                if _is_channel_chat(chat_id):
                    dlog.info(f"[{category}] {chat_id}: تم حذف الرسالة {old_id}")
            except Exception as e:
                if _is_already_gone(e):
                    dlog.info(f"[{category}] {chat_id}: الرسالة {old_id} محذوفة مسبقاً")
                    continue
                logging.error(f"فشل حذف [{category}] في {chat_id} (msg {old_id}): {e}")
                too_old = bool(ts) and (now_ts - ts) > 47 * 3600
                if not too_old:
                    remaining.append(entry)   # نعيد المحاولة لاحقاً
        if remaining:
            cat_data[str(chat_id)] = remaining
        else:
            cat_data.pop(str(chat_id), None)
        save_last_messages()
    except Exception as e:
        logging.error(f"خطأ في delete_previous_message: {e}")

async def track_last_message(category, chat_id, message_id):
    try:
        cat_data = last_messages.setdefault(category, {})
        entries = cat_data.get(str(chat_id))
        if isinstance(entries, dict):
            entries = [entries]
        elif not isinstance(entries, list):
            entries = []
        entries.append({
            "message_id": int(message_id),
            "timestamp": int(datetime.now(timezone.utc).timestamp())
        })
        cat_data[str(chat_id)] = entries[-10:]
        save_last_messages()
        if _is_channel_chat(chat_id):
            dlog.info(f"[{category}] {chat_id}: تم تسجيل الرسالة {message_id}")
    except Exception as e:
        logging.error(f"خطأ في track_last_message: {e}")

async def auto_delete_enabled(chat_id):
    try:
        s = channel_settings.get(str(chat_id), {})
        return s.get("auto_delete", True)
    except:
        return True

async def batch_delete_items(items, delete_one):
    batch_size = 25
    for i in range(0, len(items), batch_size):
        chunk = items[i:i+batch_size]
        await asyncio.gather(*(delete_one(it) for it in chunk), return_exceptions=True)
        if i + batch_size < len(items):
            await asyncio.sleep(1)

async def pre_delete_category(category, skip_friday=True):
    if category == "friday" and skip_friday:
        return
    cat_data = last_messages.get(category, {})
    if not cat_data:
        return
    items = list(cat_data.keys())
    async def _del(chat_id):
        if await auto_delete_enabled(chat_id):
            await delete_previous_message(category, chat_id)
    await batch_delete_items(items, _del)
    save_last_messages()

# ---------- جميع الدوال ----------
async def is_authorized(update: Update):
    user = update.effective_user
    if user is None: return False
    if user.id in base_admins or user.id in extra_admins: return True
    if user.username == OWNER_USERNAME or user.username == OTHER_ADMIN_USERNAME: return True
    return False

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    print("✅ تم استدعاء start!")
    user_id = update.effective_user.id
    if user_id not in bot_users:
        bot_users.add(user_id); save_users()
    text = custom_start_text if custom_start_text else DEFAULT_START_TEXT
    keyboard = [[InlineKeyboardButton(link["name"], url=link["url"])] for link in channel_links]
    reply_markup = InlineKeyboardMarkup(keyboard)
    try:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode='HTML', disable_web_page_preview=True)
        await update.message.reply_text("اختر من القائمة:", reply_markup=MAIN_KEYBOARD)
        print("✅ تم إرسال الرد بنجاح!")
    except Exception as e:
        print(f"❌ فشل إرسال الرد: {e}")

async def handle_reply_buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user_id = update.effective_user.id
    user_channels = [cid for cid, uid in channel_adders.items() if uid == str(user_id)]

    if text == "إضافة قناة أو مجموعة":
        add_url = f"http://telegram.me/{BOT_USERNAME}?startgroup&startchannel&admin"
        await update.message.reply_text("أضغط لإضافة قناة أو مجموعة ⬇️", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("إضافة البوت", url=add_url)]]))
        return

    if text == "حذف الرسائل السابقة":
        if not user_channels:
            await update.message.reply_text("لا توجد قناة أو مجموعة مضافة")
            add_url = f"http://telegram.me/{BOT_USERNAME}?startgroup&startchannel&admin"
            await update.message.reply_text("أضغط لإضافة قناة أو مجموعة ⬇️", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("إضافة البوت", url=add_url)]]))
            return
        if len(user_channels) == 1:
            cid = user_channels[0]
            current = channel_settings.get(cid, {}).get("auto_delete", True)
            channel_settings.setdefault(cid, {})["auto_delete"] = not current
            save_channel_settings()
            state = "تفعيل" if not current else "تعطيل"
            await update.message.reply_text(f"تم {state} حذف الرسائل السابقة في قناتك.")
            return
        keyboard = []
        for cid in user_channels:
            try:
                chat = await context.bot.get_chat(int(cid)); name = chat.title or chat.username or cid
            except: name = cid
            keyboard.append([InlineKeyboardButton(name, callback_data=f"autodel_{cid}")])
        keyboard.append([InlineKeyboardButton("الكل", callback_data="autodel_all")])
        await update.message.reply_text("اختر القناة لتفعيل/تعطيل حذف الرسائل السابقة:", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    if not user_channels:
        if text in ("أذكار النوم", "سنن الجمعة", "أذكار وادعية", "أذكار الصباح والمساء"):
            await update.message.reply_text("لايوجد قناة مضافة")
            add_url = f"http://telegram.me/{BOT_USERNAME}?startgroup&startchannel&admin"
            await update.message.reply_text("أضغط لإضافة قناة أو مجموعة ⬇️", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("إضافة البوت", url=add_url)]]))
        return

    if text == "أذكار الصباح والمساء":
        await update.message.reply_text("أذكار الصباح والمساء مفعلة بالفعل ✅")
        return

    if text == "أذكار النوم":
        if len(user_channels) == 1:
            chat_id = user_channels[0]
            current = channel_settings.get(chat_id, {}).get("sleep", {}).get("enabled", False)
            if not current:
                channel_settings.setdefault(chat_id, {}).setdefault("sleep", {})["enabled"] = True
                save_channel_settings()
                await update.message.reply_text("✅ تم تفعيل أذكار النوم. الرجاء إرسال الوقت بصيغة HH:MM (مثال: 22:30).")
                context.user_data["awaiting_sleep_time"] = chat_id
            else:
                channel_settings.setdefault(chat_id, {}).setdefault("sleep", {})["enabled"] = False
                save_channel_settings()
                await update.message.reply_text("❌ تم تعطيل أذكار النوم في قناتك.")
        else:
            keyboard = []
            for cid in user_channels:
                try:
                    chat = await context.bot.get_chat(int(cid))
                    name = chat.title or chat.username or cid
                except:
                    name = cid
                keyboard.append([InlineKeyboardButton(name, callback_data=f"select_{cid}_sleep")])
            await update.message.reply_text("اختر القناة لتفعيل/تعطيل أذكار النوم:", reply_markup=InlineKeyboardMarkup(keyboard))
        return

    if len(user_channels) == 1:
        chat_id = user_channels[0]
        if text == "سنن الجمعة":
            current = channel_settings.get(chat_id, {}).get("friday", False)
            channel_settings.setdefault(chat_id, {})["friday"] = not current
            save_channel_settings()
            state = "تفعيل" if not current else "تعطيل"
            await update.message.reply_text(f"تم {state} سنن الجمعة في قناتك.")
        elif text == "أذكار وادعية":
            current = channel_settings.get(chat_id, {}).get("tasbih", False)
            channel_settings.setdefault(chat_id, {})["tasbih"] = not current
            save_channel_settings()
            state = "تفعيل" if not current else "تعطيل"
            await update.message.reply_text(f"تم {state} الأذكار والأدعية في قناتك.")
    else:
        keyboard = []
        for cid in user_channels:
            try:
                chat = await context.bot.get_chat(int(cid)); name = chat.title or chat.username or cid
            except: name = cid
            keyboard.append([InlineKeyboardButton(name, callback_data=f"select_{cid}_{text}")])
        keyboard.append([InlineKeyboardButton("الكل", callback_data=f"select_all_{text}")])
        await update.message.reply_text("اختر القناة:", reply_markup=InlineKeyboardMarkup(keyboard))

async def inline_select_channel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query; await query.answer()
    data = query.data; user_id = query.from_user.id
    user_channels = [cid for cid, uid in channel_adders.items() if uid == str(user_id)]

    if data.startswith("autodel_all"):
        for cid in user_channels:
            current = channel_settings.get(cid, {}).get("auto_delete", True)
            channel_settings.setdefault(cid, {})["auto_delete"] = not current
        save_channel_settings()
        await query.edit_message_text("تم تبديل حالة حذف الرسائل السابقة لجميع قنواتك.")
        return

    if data.startswith("autodel_"):
        cid = data[len("autodel_"):]
        current = channel_settings.get(cid, {}).get("auto_delete", True)
        channel_settings.setdefault(cid, {})["auto_delete"] = not current
        save_channel_settings()
        state = "تفعيل" if not current else "تعطيل"
        await query.edit_message_text(f"تم {state} حذف الرسائل السابقة في القناة المحددة.")
        return

    if data.startswith("select_all_"):
        action = data[len("select_all_"):]
        for cid in user_channels:
            if action == "سنن الجمعة": channel_settings.setdefault(cid, {})["friday"] = True
            elif action == "أذكار وادعية": channel_settings.setdefault(cid, {})["tasbih"] = True
            elif action == "sleep": channel_settings.setdefault(cid, {}).setdefault("sleep", {})["enabled"] = True
        save_channel_settings()
        await query.edit_message_text(f"تم تفعيل {action} لجميع قنواتك.")
        return

    parts = data.split("_", 2)
    if len(parts) == 3 and parts[0] == "select":
        cid, action = parts[1], parts[2]
        if action == "سنن الجمعة":
            current = channel_settings.get(cid, {}).get("friday", False)
            channel_settings.setdefault(cid, {})["friday"] = not current
            save_channel_settings()
            state = "تفعيل" if not current else "تعطيل"
            await query.edit_message_text(f"تم {state} سنن الجمعة في القناة المحددة.")
        elif action == "أذكار وادعية":
            current = channel_settings.get(cid, {}).get("tasbih", False)
            channel_settings.setdefault(cid, {})["tasbih"] = not current
            save_channel_settings()
            state = "تفعيل" if not current else "تعطيل"
            await query.edit_message_text(f"تم {state} الأذكار والأدعية في القناة المحددة.")
        elif action == "sleep":
            current = channel_settings.get(cid, {}).get("sleep", {}).get("enabled", False)
            if not current:
                channel_settings.setdefault(cid, {}).setdefault("sleep", {})["enabled"] = True
                save_channel_settings()
                await query.edit_message_text("✅ تم تفعيل أذكار النوم في القناة المحددة. الرجاء إرسال الوقت بصيغة HH:MM.")
                context.user_data["awaiting_sleep_time"] = cid
            else:
                channel_settings.setdefault(cid, {}).setdefault("sleep", {})["enabled"] = False
                save_channel_settings()
                await query.edit_message_text("❌ تم تعطيل أذكار النوم في القناة المحددة.")

async def on_chat_member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_member = update.my_chat_member
    new_member = chat_member.new_chat_member
    old_member = chat_member.old_chat_member
    adder = chat_member.from_user
    chat_id = str(chat_member.chat.id)
    chat_title = chat_member.chat.title or chat_member.chat.username or chat_id

    if old_member.status in ("administrator", "creator") and new_member.status not in ("administrator", "creator"):
        if chat_id in channels:
            channels.discard(chat_id)
            save_channels()
        if chat_id in channel_settings:
            del channel_settings[chat_id]
            save_channel_settings()
        adder_id = channel_adders.pop(chat_id, None)
        save_channel_adders()
        if adder_id:
            try:
                await context.bot.send_message(chat_id=int(adder_id), text=f"⚠️ تم إزالة البوت من قناة {chat_title}")
            except: pass
        return

    if new_member.status in ("administrator", "creator"):
        if adder:
            channel_adders[chat_id] = str(adder.id)
            save_channel_adders()
        if chat_member.chat.type == "channel":
            can_send = new_member.can_post_messages
        else:
            can_send = new_member.can_send_messages
        if can_send:
            if chat_id not in channels:
                channels.add(chat_id)
                save_channels()
                if adder:
                    try:
                        await context.bot.send_message(chat_id=adder.id, text=f"✅ تم إضافة البوت إلى {chat_title} بنجاح.")
                    except: pass
        else:
            if adder:
                try:
                    await context.bot.send_message(chat_id=adder.id, text=f"⚠️ يجب إعطاء البوت صلاحية إرسال الرسائل في {chat_title} ليعمل بشكل صحيح.")
                except: pass

async def setstart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global waiting_for_start_text
    if not await is_authorized(update): return
    waiting_for_start_text = True
    await update.message.reply_text(
        "📝 أرسل الآن النص الجديد لرسالة البداية.\n"
        "يمكنك استخدام HTML لإضافة روابط، مثال:\n"
        "<code>&lt;a href='الرابط'&gt;أضغط هنا&lt;/a&gt;</code>\n"
        "للاستعادة الافتراضي: /resetstart",
        parse_mode='HTML'
    )

async def resetstart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    save_start_text("")
    await update.message.reply_text("✅ تمت استعادة رسالة البداية الافتراضية.")

async def admin_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    help_text = (
        "🛠️ **أوامر المشرفين**\n\n"
        "📨 **الرسالة الأساسية**:\n"
        "/setmsg – تعيين رسالة أساسية (صورة، نص، أو الاثنين)\n"
        "/editmsg – تعديل الرسالة الأساسية\n"
        "/viewmsg – عرض الرسالة الأساسية\n"
        "/deletemsg – حذف الرسالة الأساسية\n"
        "/sendnow – إرسال الرسالة الأساسية الآن\n"
        "/checkdelete – تشخيص الحذف التلقائي\n"
        "/settime HH:MM HH:MM – تحديد وقتين للإرسال\n"
        "/onetime HH:MM – وقت واحد فقط\n"
        "/twotimes HH:MM HH:MM – الرجوع إلى وقتين\n"
        "/showtimes – عرض أوقات الإرسال\n"
        "/checktimes – تشخيص التوقيت\n\n"
        "📋 **المهام الإضافية**:\n"
        "/addtask HH:MM [days:0,1,2...] – إضافة مهمة جديدة\n"
        "/edittaskdays رقم days:0,1,2... – تعديل أيام مهمة أو الأساسية\n"
        "/listtasks – عرض جميع المهام\n"
        "/viewtask رقم – معاينة مهمة\n"
        "/edittask رقم HH:MM – تعديل وقت مهمة\n"
        "/edittaskmsg رقم – تعديل محتوى مهمة\n"
        "/removetask رقم – حذف مهمة\n"
        "/cleartasks – حذف جميع المهام\n\n"
        "👥 **المستخدمون والقنوات**:\n"
        "/sendusers – إرسال أي نوع رسالة لجميع المشتركين\n"
        "/countusers – معرفة عدد المستخدمين\n"
        "/addadmin @ أو ID – إضافة مشرف\n"
        "/removeadmin @ أو ID – إزالة مشرف\n"
        "/listadmins – عرض المشرفين\n"
        "/addchannel @ – إضافة قناة\n"
        "/listchannels – عرض جميع القنوات المضافة\n"
        "/removechannel @ أو ID – حذف قناة أو مجموعة\n"
        "/changeowner – تغيير مالك قناة (للحالات الطارئة)\n"
        "/setchannels – تعديل قنوات البوت في البداية\n"
        "/setstart – تعديل نص رسالة البداية\n"
        "/resetstart – استعادة النص الافتراضي\n\n"
        "🔧 **الميزات الخاصة (أذكار النوم، سنن الجمعة، أذكار وادعية)**:\n"
        "/setsleepmsg – تعيين رسالة أذكار النوم\n"
        "/setfridaymsg – تعيين رسالة سنن الجمعة\n"
        "/settasbihmsg – تعيين رسالة الأذكار والأدعية\n"
        "/setfridaytime HH:MM – ضبط وقت سنن الجمعة\n"
        "/sendfridaynow – إرسال سنن الجمعة فوراً للقنوات المفعلة\n"
        "/viewfridaymsg – معاينة رسالة سنن الجمعة\n"
        "/settasbihtime HH:MM – ضبط وقت الأذكار والأدعية\n"
        "/togglesleep – تشغيل/تعطيل أذكار النوم عالمياً\n"
        "/togglefriday – تشغيل/تعطيل سنن الجمعة عالمياً\n"
        "/toggletasbih – تشغيل/تعطيل الأذكار والأدعية عالمياً\n"
        "/featurestatus – عرض حالة الميزات\n\n"
        "📂 **النسخ الاحتياطي**:\n"
        "/download – تنزيل جميع ملفات البوت (كل ملف منفصل)\n"
        "/upload – بدء استقبال ملفات البوت لاستعادتها\n"
        "/done – إنهاء استقبال الملفات وتطبيقها\n"
        "/senderrors – إرسال ملف الأخطاء\n"
        "/admin – عرض هذه القائمة"
    )
    await update.message.reply_text(help_text)

async def send_errors(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update):
        return
    global error_log_file
    if os.path.exists(error_log_file) and os.path.getsize(error_log_file) > 0:
        with open(error_log_file, "rb") as f:
            await context.bot.send_document(
                chat_id=update.effective_chat.id,
                document=f,
                filename=os.path.basename(error_log_file)
            )
    else:
        await update.message.reply_text("⚠️ لا يوجد ملف أخطاء حالياً أو أنه فارغ.")

async def addchannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args: return await update.message.reply_text("❌ يرجى كتابة الأمر بالشكل:\n/addchannel @username")
    raw = context.args[0]
    if raw.startswith("@"): raw = raw[1:]
    full_username = "@" + raw
    try:
        chat = await context.bot.get_chat(full_username)
        chat_id = str(chat.id)
        if chat_id in channels: return await update.message.reply_text("ℹ️ هذه القناة مضافة بالفعل.")
        channels.add(chat_id); save_channels()
        await update.message.reply_text(f"✅ تمت إضافة القناة {full_username} بنجاح.")
    except: await update.message.reply_text("❌ لم يتم العثور على القناة.")

async def countusers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    await update.message.reply_text(f"👥 عدد المستخدمين المشتركين حالياً: {len(bot_users)}")

async def checktimes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    now_utc = datetime.now(timezone.utc)
    now_sa = (now_utc.hour + 3) % 24
    text = f"🕰️ الوقت الحالي (UTC): {now_utc.hour:02d}:{now_utc.minute:02d}\n"
    text += f"🕰️ الوقت التقريبي (السعودية): {now_sa:02d}:{now_utc.minute:02d}\n\n"
    text += f"📋 أوقات الإرسال المخزنة:\n☀️ الصباح: {schedule_times.get('morning', 'غير محدد')}\n🌙 المساء: {schedule_times.get('evening', 'غير محدد')}\n"
    if schedule_times.get("single_time"): text += f"🕒 وقت واحد مفعل: {schedule_times['single_time']}\n"
    await update.message.reply_text(text)

async def listchannels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not channels: return await update.message.reply_text("📭 لا توجد قنوات أو مجموعات مضافة حالياً.")
    text = "📢 **قائمة القنوات والمجموعات المضافة**:\n\n"
    for i, chat_id in enumerate(sorted(channels), 1):
        try:
            chat = await context.bot.get_chat(int(chat_id)); name = f"@{chat.username}" if chat.username else chat.title
            text += f"{i}. {name} (`{chat_id}`)\n"
        except: text += f"{i}. `{chat_id}`\n"
    await update.message.reply_text(text)

async def removechannel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /removechannel @username أو /removechannel -100123456")
    identifier = context.args[0]
    target_id = None
    if identifier.startswith("@"):
        try:
            chat = await context.bot.get_chat(identifier); target_id = str(chat.id)
        except: return await update.message.reply_text("❌ لم يتم العثور على القناة أو المجموعة.")
    else: target_id = identifier
    if target_id not in channels: return await update.message.reply_text("ℹ️ هذه القناة أو المجموعة غير موجودة في قائمة البوت.")
    channels.discard(target_id); save_channels()
    await update.message.reply_text(f"✅ تم حذف القناة/المجموعة (`{target_id}`) من قائمة البوت.")

async def changeowner(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update):
        return
    context.user_data["change_owner_step"] = "awaiting_chat_id"
    await update.message.reply_text(
        "🔄 **تغيير مالك قناة**\n\n"
        "الخطوة 1/2: أرسل معرف القناة (Chat ID) أو @username الخاص بها."
    )

async def process_changeowner_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = context.user_data
    step = user_data.get("change_owner_step")
    if not step:
        return False

    if step == "awaiting_chat_id":
        chat_identifier = update.message.text.strip()
        target_chat_id = None

        if chat_identifier.startswith("@"):
            try:
                chat = await context.bot.get_chat(chat_identifier)
                target_chat_id = str(chat.id)
            except:
                await update.message.reply_text("❌ لم يتم العثور على القناة/المجموعة بهذا المعرف، حاول مرة أخرى.")
                return True
        else:
            if not chat_identifier.lstrip('-').isdigit():
                await update.message.reply_text("❌ المعرف غير صالح. أرسل chat_id رقميًا أو @username.")
                return True
            target_chat_id = chat_identifier

        if target_chat_id not in channel_adders:
            await update.message.reply_text("❌ هذه القناة غير مسجلة في البوت (لم يضفها أحد بعد).")
            del user_data["change_owner_step"]
            return True

        user_data["change_owner_chat_id"] = target_chat_id
        old_owner_id = channel_adders[target_chat_id]

        old_owner_info = f"🆔 الآيدي: `{old_owner_id}`"
        try:
            old_user = await context.bot.get_chat(int(old_owner_id))
            if old_user.username:
                old_owner_info += f"\n👤 اليوزر: @{old_user.username}"
            else:
                old_owner_info += "\n👤 لا يوجد يوزر"
        except:
            old_owner_info += "\n⚠️ تعذر جلب معلومات الحساب (قد يكون محذوفاً)"

        user_data["change_owner_step"] = "awaiting_new_id"
        await update.message.reply_text(
            f"📌 **المالك الحالي للقناة** `{target_chat_id}`:\n"
            f"{old_owner_info}\n\n"
            "الخطوة 2/2: أرسل الآن الآيدي الرقمي للحساب الجديد الذي سيتولى التحكم."
        )
        return True

    elif step == "awaiting_new_id":
        new_id_str = update.message.text.strip()
        if not new_id_str.lstrip('-').isdigit():
            await update.message.reply_text("❌ الآيدي يجب أن يكون رقمًا. حاول مرة أخرى.")
            return True

        new_user_id = int(new_id_str)

        try:
            await context.bot.get_chat(new_user_id)
        except:
            await update.message.reply_text("❌ لا يوجد مستخدم بهذا الآيدي، تأكد من أنه صحيح وأن البوت يستطيع رؤيته.")
            return True

        chat_id = user_data["change_owner_chat_id"]
        old_owner_id = channel_adders[chat_id]
        channel_adders[chat_id] = str(new_user_id)
        save_channel_adders()

        del user_data["change_owner_step"]
        del user_data["change_owner_chat_id"]

        await update.message.reply_text(
            f"✅ تم تغيير مالك القناة بنجاح:\n"
            f"📌 القناة: `{chat_id}`\n"
            f"🔄 من: `{old_owner_id}`\n"
            f"🔄 إلى: `{new_user_id}`"
        )
        return True

    return False

async def setmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global awaiting_new_msg
    if not await is_authorized(update): return
    awaiting_new_msg = True
    await update.message.reply_text(
        "📢 أرسل الآن المحتوى الذي تريد جدولته كرسالة أساسية:\n"
        "- صورة فقط\n- نص فقط\n- صورة مع تعليق نصي\n\n"
        "سيتم إرسالها كل يوم. يمكنك تغيير الأيام لاحقاً بـ /edittaskdays 0 days:0,1,2..."
    )

async def editmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global awaiting_new_msg
    if not await is_authorized(update): return
    if scheduled_msg["type"] == "text" and not scheduled_msg.get("text"): return await update.message.reply_text("❌ لا توجد رسالة أساسية. استخدم /setmsg أولاً.")
    awaiting_new_msg = True
    await update.message.reply_text("📢 أرسل المحتوى الجديد (صورة، نص، أو صورة مع تعليق).")

async def deletemsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    scheduled_msg["type"] = "text"; scheduled_msg["text"] = ""; scheduled_msg["photo"] = None; scheduled_msg["caption"] = ""; scheduled_msg["days"] = [0,1,2,3,4,5,6]
    save_scheduled_msg()
    await update.message.reply_text("✅ تم حذف الرسالة الأساسية.")

async def viewmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if scheduled_msg["type"] == "photo" and scheduled_msg["photo"]:
        try: await context.bot.send_photo(chat_id=update.effective_chat.id, photo=scheduled_msg["photo"], caption=scheduled_msg["caption"] or "بدون نص")
        except: await update.message.reply_text("⚠️ تعذر عرض الصورة.")
    elif scheduled_msg.get("text"): await update.message.reply_text(scheduled_msg["text"], parse_mode='HTML')
    else: await update.message.reply_text("📭 لا توجد رسالة أساسية.")
    days_str = ", ".join([DAY_NAMES.get(d, str(d)) for d in scheduled_msg.get("days", [0,1,2,3,4,5,6])])
    await update.message.reply_text(f"📅 الأيام: {days_str}")

async def checkdelete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    now_ts = int(datetime.now(timezone.utc).timestamp())
    try: size = os.path.getsize(LAST_MESSAGES_FILE)
    except: size = -1
    main_map = last_messages.get("main", {})
    lines = [
        f"📁 ملف التتبع: {'موجود' if size >= 0 else 'مفقود'} ({size} بايت)",
        f"🗂 التصنيفات: {', '.join(last_messages.keys()) or 'لا شيء'}",
        f"📊 محادثات لديها رسالة أساسية مسجلة: {len(main_map)} من {len(channels)} قناة + {len(bot_users)} مستخدم",
        "",
    ]
    for cid in sorted(channels):
        on = await auto_delete_enabled(cid)
        entries = main_map.get(cid)
        if isinstance(entries, dict): entries = [entries]
        if entries:
            parts = []
            for en in entries:
                mid = en.get("message_id") if isinstance(en, dict) else en
                ts = en.get("timestamp") if isinstance(en, dict) else None
                parts.append(f"{mid} (قبل {(now_ts - ts) // 3600} ساعة)" if ts else str(mid))
            info = "مسجّلة: " + ", ".join(parts)
        else:
            info = "لا توجد رسالة مسجلة"
        lines.append(f"{cid}\nالحذف: {'✅ مفعّل' if on else '❌ معطّل'} | {info}")
    text = "\n".join(lines)
    for i in range(0, len(text), 3800):
        await update.message.reply_text(text[i:i+3800])

async def sendnow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if scheduled_msg["type"] == "text" and not scheduled_msg.get("text"): return await update.message.reply_text("❌ لا توجد رسالة أساسية.")
    if scheduled_msg["type"] == "photo" and not scheduled_msg.get("photo"): return await update.message.reply_text("❌ لا توجد رسالة أساسية.")
    await broadcast_message(scheduled_msg, "main")
    await update.message.reply_text("✅ تم إرسال الرسالة الأساسية الآن.")

async def onetime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /onetime HH:MM\nمثال: /onetime 06:30")
    time_str = context.args[0]
    try:
        h, m = map(int, time_str.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
    except: return await update.message.reply_text("❌ تنسيق خاطئ. استخدم HH:MM")
    schedule_times["single_time"] = f"{h:02d}:{m:02d}"; save_schedule_times()
    await update.message.reply_text(f"✅ تم تعيين وقت واحد للإرسال: {time_str}")

async def twotimes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if len(context.args) != 2: return await update.message.reply_text("❌ استخدم: /twotimes HH:MM HH:MM\nمثال: /twotimes 05:00 17:00")
    morning_str, evening_str = context.args[0], context.args[1]
    try:
        m_h, m_m = map(int, morning_str.split(":")); e_h, e_m = map(int, evening_str.split(":"))
        if not (0 <= m_h < 24 and 0 <= m_m < 60) or not (0 <= e_h < 24 and 0 <= e_m < 60): raise ValueError
    except: return await update.message.reply_text("❌ تنسيق خاطئ.")
    schedule_times["single_time"] = None; schedule_times["morning"] = f"{m_h:02d}:{m_m:02d}"; schedule_times["evening"] = f"{e_h:02d}:{e_m:02d}"; save_schedule_times()
    await update.message.reply_text(f"✅ تم تعيين وقتين:\nصباحاً: {schedule_times['morning']}\nمساءً: {schedule_times['evening']}")

async def settime(update: Update, context: ContextTypes.DEFAULT_TYPE): await twotimes(update, context)

async def showtimes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if schedule_times.get("single_time"): await update.message.reply_text(f"🕒 وقت الإرسال: {schedule_times['single_time']}")
    else: await update.message.reply_text(f"🕒 الأوقات:\n☀️ الصباح: {schedule_times['morning']}\n🌙 المساء: {schedule_times['evening']}")

async def sendusers(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global waiting_for_user_msg
    if not await is_authorized(update): return
    waiting_for_user_msg = True
    await update.message.reply_text("📢 أرسل الآن أي شيء (نص، صورة، فيديو، مستند...) وسيتم إرساله إلى جميع المستخدمين المشتركين.")

async def broadcast_to_users(message):
    global bot_users
    load_users()
    if not bot_users: return 0
    sent = 0
    for user_id in bot_users:
        try: await message.copy(chat_id=user_id); sent += 1
        except: pass
    return sent

async def edittaskdays(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if len(context.args) < 2: return await update.message.reply_text("❌ استخدم: /edittaskdays رقم days:0,1,2...")
    try:
        target = int(context.args[0])
        if target < 0: raise ValueError
    except: return await update.message.reply_text("❌ رقم غير صحيح.")
    days_arg = context.args[1]
    if not days_arg.startswith("days:"): return await update.message.reply_text("❌ استخدم الصيغة days:0,1,2...")
    days_str = days_arg[5:]
    try:
        days = [int(d.strip()) for d in days_str.split(",") if d.strip()]
        for d in days:
            if d not in range(7): raise ValueError
    except: return await update.message.reply_text("❌ قائمة أيام غير صحيحة.")
    if target == 0:
        scheduled_msg["days"] = days; save_scheduled_msg()
        days_names = ", ".join([DAY_NAMES[d] for d in days])
        await update.message.reply_text(f"✅ تم تحديث أيام الرسالة الأساسية إلى: {days_names}")
    else:
        index = target - 1
        if index >= len(tasks): return await update.message.reply_text("❌ رقم المهمة غير موجود.")
        tasks[index]["days"] = days; save_tasks()
        days_names = ", ".join([DAY_NAMES[d] for d in days])
        await update.message.reply_text(f"✅ تم تحديث أيام المهمة رقم {target} إلى: {days_names}")

async def addtask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global waiting_for_task
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /addtask HH:MM [days:0,1,2...]\nمثال: /addtask 08:00 days:4")
    time_str = context.args[0]
    try:
        h, m = map(int, time_str.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
    except: return await update.message.reply_text("❌ تنسيق خاطئ للوقت.")
    days = [0,1,2,3,4,5,6]
    if len(context.args) > 1 and context.args[1].startswith("days:"):
        days_arg = context.args[1]; days_str = days_arg[5:]
        try:
            days = [int(d.strip()) for d in days_str.split(",") if d.strip()]
            for d in days:
                if d not in range(7): raise ValueError
        except: return await update.message.reply_text("❌ قائمة أيام غير صحيحة.")
    context.user_data["new_task_time"] = f"{h:02d}:{m:02d}"; context.user_data["new_task_days"] = days
    waiting_for_task = True
    await update.message.reply_text(f"📢 أرسل الآن المحتوى الذي تريد جدولته (الوقت: {time_str}):\n- صورة فقط\n- نص فقط\n- صورة مع تعليق نصي")

async def listtasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not tasks: return await update.message.reply_text("📭 لا توجد مهام.")
    text = "📋 **قائمة المهام**:\n\n"
    for i, task in enumerate(tasks, 1):
        if task.get("type") == "photo": cap = task.get("caption", "")[:30] or "صورة"
        else: cap = task.get("text", "")[:30] or "نص"
        days = task.get("days", [0,1,2,3,4,5,6]); days_str = ", ".join([DAY_NAMES[d] for d in days])
        text += f"{i}. 🕒 {task['time']} | 📅 {days_str} | {cap}...\n"
    await update.message.reply_text(text)

async def viewtask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /viewtask رقم")
    try:
        index = int(context.args[0]) - 1
        if index < 0 or index >= len(tasks): raise ValueError
    except: return await update.message.reply_text("❌ رقم غير صحيح.")
    task = tasks[index]
    days = task.get("days", [0,1,2,3,4,5,6]); days_str = ", ".join([DAY_NAMES[d] for d in days]); extra = f"\n📅 الأيام: {days_str}"
    if task.get("type") == "photo":
        try: await context.bot.send_photo(chat_id=update.effective_chat.id, photo=task["photo"], caption=f"🕒 الوقت: {task['time']}{extra}\n📝 النص: {task.get('caption', 'بدون')}")
        except: await update.message.reply_text(f"🕒 {task['time']}{extra}\n📝 {task.get('caption', 'بدون')}")
    else:
        await update.message.reply_text(f"🕒 الوقت: {task['time']}{extra}\n📝 {task.get('text', '')}", parse_mode='HTML')

async def catch_new_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global awaiting_new_msg, waiting_for_task, waiting_for_edit, edit_task_index, waiting_for_user_msg, waiting_for_start_text

    if context.user_data is None:
        return

    if context.user_data and "change_owner_step" in context.user_data:
        handled = await process_changeowner_step(update, context)
        if handled:
            return

    if context.user_data.get("awaiting_sleep_time"):
        chat_id = context.user_data["awaiting_sleep_time"]
        time_text = update.message.text.strip()
        try:
            h, m = map(int, time_text.split(":"))
            if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
        except:
            await update.message.reply_text("❌ تنسيق خاطئ. أرسل الوقت بصيغة HH:MM (مثال: 22:30).")
            return
        channel_settings.setdefault(chat_id, {}).setdefault("sleep", {})["time"] = f"{h:02d}:{m:02d}"
        save_channel_settings()
        del context.user_data["awaiting_sleep_time"]
        await update.message.reply_text(f"✅ تم ضبط وقت أذكار النوم على {time_text} يومياً.")
        return

    if context.user_data.get("setting_global"):
        feature = context.user_data["setting_global"]
        msg = update.message
        current_time = None
        if feature == "friday" and "friday_msg" in global_features and isinstance(global_features["friday_msg"], dict):
            current_time = global_features["friday_msg"].get("time")
        new_data = None
        if msg.photo:
            new_data = {"type": "photo", "photo": msg.photo[-1].file_id, "caption": msg.caption or "", "text": ""}
        elif msg.text:
            new_data = {"type": "text", "text": msg.text, "photo": None, "caption": ""}
        if new_data is not None:
            if current_time:
                new_data["time"] = current_time
            global_features[feature + "_msg"] = new_data
            save_global_features()
        del context.user_data["setting_global"]
        await update.message.reply_text(f"✅ تم تحديث رسالة {feature} العالمية.")
        return

    if not await is_authorized(update): return

    msg = update.message

    if waiting_for_user_msg:
        sent = await broadcast_to_users(msg); waiting_for_user_msg = False
        await update.message.reply_text(f"✅ تم إرسال الرسالة إلى {sent} مستخدم مشترك.")
        return

    if waiting_for_start_text:
        if msg.text: save_start_text(msg.text); waiting_for_start_text = False; await update.message.reply_text("✅ تم تحديث رسالة البداية بنجاح.")
        else: await update.message.reply_text("❌ أرسل نصاً صالحاً.")
        return

    if waiting_for_edit:
        if msg.photo:
            tasks[edit_task_index].update({"type": "photo", "photo": msg.photo[-1].file_id, "caption": msg.caption or "", "text": ""})
        elif msg.text:
            tasks[edit_task_index].update({"type": "text", "text": msg.text, "photo": None, "caption": ""})
        else:
            await update.message.reply_text("❌ أرسل صورة أو نصاً.")
            return
        save_tasks()
        waiting_for_edit = False
        edit_task_index = None
        await update.message.reply_text("✅ تم تعديل المهمة.")
        return

    if waiting_for_task:
        time_str = context.user_data.get("new_task_time", "00:00")
        days = context.user_data.get("new_task_days", [0,1,2,3,4,5,6])
        if msg.photo:
            new_task = {"type": "photo", "photo": msg.photo[-1].file_id, "caption": msg.caption or "", "text": "", "time": time_str, "days": days, "id": uuid.uuid4().hex[:8]}
        elif msg.text:
            new_task = {"type": "text", "text": msg.text, "photo": None, "caption": "", "time": time_str, "days": days, "id": uuid.uuid4().hex[:8]}
        else:
            await update.message.reply_text("❌ أرسل صورة أو نصاً.")
            return
        tasks.append(new_task)
        save_tasks()
        waiting_for_task = False
        await update.message.reply_text(f"✅ تمت إضافة المهمة (الوقت: {time_str}).")
        return

    if awaiting_new_msg:
        if msg.photo:
            scheduled_msg.update({"type": "photo", "photo": msg.photo[-1].file_id, "caption": msg.caption or "", "text": ""})
        elif msg.text:
            scheduled_msg.update({"type": "text", "text": msg.text, "photo": None, "caption": ""})
        else:
            await update.message.reply_text("❌ أرسل صورة أو نصاً.")
            return
        save_scheduled_msg()
        awaiting_new_msg = False
        await update.message.reply_text("✅ تم حفظ الرسالة الأساسية بنجاح.")
        return

def is_today_allowed(days_list):
    now_sa = datetime.now(timezone.utc) + timedelta(hours=3)
    return now_sa.weekday() in days_list

_loop_err_seen = {}
def log_loop_error(tag, e):
    msg = repr(e)
    if _loop_err_seen.get(tag) != msg:      # لا نكرر نفس الخطأ كل 10 ثوانٍ
        _loop_err_seen[tag] = msg
        logging.error(f"schedule_loop[{tag}]: {msg}")

async def schedule_loop():
    while True:
        try:
            load_schedule_times(); load_tasks(); load_global_features(); load_channel_settings(); load_channels()
        except Exception as e:
            log_loop_error("load", e)
        if len(pre_deleted_keys) > 1000: pre_deleted_keys.clear()
        now = datetime.now(timezone.utc); now_sa = now + timedelta(hours=3)
        today = now_sa.weekday(); hour = now.hour; minute = now.minute

        def minutes_until(target_h_sa, target_m):
            now_sa_min = now_sa.hour * 60 + now_sa.minute
            target_min = target_h_sa * 60 + target_m
            diff = target_min - now_sa_min
            if diff < 0: diff += 24 * 60
            return diff

        if schedule_times.get("single_time"):
            try:
                h, m = map(int, schedule_times["single_time"].split(":"))
                diff = minutes_until(h, m)
                if diff == 2 or diff == 1:
                    key = f"pre_main_{now_sa.strftime('%Y%m%d%H%M')}"
                    if key not in pre_deleted_keys:
                        pre_deleted_keys.add(key)
                        await pre_delete_category("main")
                if hour == (h - 3) % 24 and minute == m:
                    if is_today_allowed(scheduled_msg.get("days", [0,1,2,3,4,5,6])): await broadcast_message(scheduled_msg, "main")
                    await asyncio.sleep(60)
            except Exception as e: log_loop_error("single", e)
        else:
            try:
                m_h, m_m = map(int, schedule_times["morning"].split(":")); e_h, e_m = map(int, schedule_times["evening"].split(":"))
                if minutes_until(m_h, m_m) in (1, 2):
                    key = f"pre_main_m_{now_sa.strftime('%Y%m%d%H%M')}"
                    if key not in pre_deleted_keys:
                        pre_deleted_keys.add(key)
                        await pre_delete_category("main")
                if minutes_until(e_h, e_m) in (1, 2):
                    key = f"pre_main_e_{now_sa.strftime('%Y%m%d%H%M')}"
                    if key not in pre_deleted_keys:
                        pre_deleted_keys.add(key)
                        await pre_delete_category("main")
                if hour == (m_h - 3) % 24 and minute == m_m:
                    if is_today_allowed(scheduled_msg.get("days", [0,1,2,3,4,5,6])): await broadcast_message(scheduled_msg, "main")
                    await asyncio.sleep(60)
                elif hour == (e_h - 3) % 24 and minute == e_m:
                    if is_today_allowed(scheduled_msg.get("days", [0,1,2,3,4,5,6])): await broadcast_message(scheduled_msg, "main")
                    await asyncio.sleep(60)
            except Exception as e: log_loop_error("two_times", e)

        if global_features.get("sleep_enabled", True):
            for cid, settings in list(channel_settings.items()):
                sleep_set = settings.get("sleep", {})
                if sleep_set.get("enabled") and sleep_set.get("time"):
                    try:
                        h, m = map(int, sleep_set["time"].split(":"))
                        if minutes_until(h, m) in (1, 2):
                            key = f"pre_sleep_{cid}_{now_sa.strftime('%Y%m%d%H%M')}"
                            if key not in pre_deleted_keys:
                                pre_deleted_keys.add(key)
                                if await auto_delete_enabled(cid):
                                    await delete_previous_message("sleep", cid)
                        if hour == (h - 3) % 24 and minute == m:
                            now_ts = datetime.now(timezone.utc)
                            last_ts = last_sent_times.get(cid, {}).get("sleep")
                            if last_ts is None or (now_ts - last_ts).total_seconds() > 60:
                                msg_data = global_features.get("sleep_msg")
                                if msg_data:
                                    await send_to_chat(int(cid), msg_data, "sleep")
                                    last_sent_times.setdefault(cid, {})["sleep"] = now_ts
                            await asyncio.sleep(1)
                    except Exception as e: log_loop_error("sleep", e)

        if today == 4 and global_features.get("friday_enabled", True):
            try:
                friday_time = global_features.get("friday_msg", {}).get("time", "15:00")
                h, m = map(int, friday_time.split(":"))
                if hour == (h - 3) % 24 and minute == m:
                    msg_data = global_features.get("friday_msg")
                    if msg_data:
                        for cid in list(channels):
                            if channel_settings.get(cid, {}).get("friday", False):
                                await send_to_chat(int(cid), msg_data)
                    await asyncio.sleep(60)
            except Exception as e: log_loop_error("friday", e)

        if global_features.get("tasbih_enabled", True):
            try:
                tasbih_time = global_features.get("tasbih_msg", {}).get("time", "08:00")
                h, m = map(int, tasbih_time.split(":"))
                if minutes_until(h, m) in (1, 2):
                    key = f"pre_tasbih_{now_sa.strftime('%Y%m%d%H%M')}"
                    if key not in pre_deleted_keys:
                        pre_deleted_keys.add(key)
                        await pre_delete_category("tasbih")
                if hour == (h - 3) % 24 and minute == m:
                    msg_data = global_features.get("tasbih_msg")
                    if msg_data:
                        for cid in list(channels):
                            if channel_settings.get(cid, {}).get("tasbih", False):
                                await send_to_chat(int(cid), msg_data, "tasbih")
                    await asyncio.sleep(60)
            except Exception as e: log_loop_error("tasbih", e)

        for task in tasks:
            try:
                t_h, t_m = map(int, task["time"].split(":"))
                task_id = task.get("id", "")
                if minutes_until(t_h, t_m) in (1, 2):
                    key = f"pre_task_{task_id}_{now_sa.strftime('%Y%m%d%H%M')}"
                    if key not in pre_deleted_keys:
                        pre_deleted_keys.add(key)
                        await pre_delete_category(f"task_{task_id}")
                if hour == (t_h - 3) % 24 and minute == t_m:
                    if is_today_allowed(task.get("days", [0,1,2,3,4,5,6])): await broadcast_message(task, f"task_{task_id}")
                    await asyncio.sleep(60)
            except Exception as e: log_loop_error("tasks", e)

        await asyncio.sleep(10)

async def send_to_chat(chat_id: int, msg_data: dict, category: str = None):
    try:
        if category and await auto_delete_enabled(chat_id):
            await delete_previous_message(category, chat_id)
        sent = None
        if msg_data.get("type") == "photo" and msg_data.get("photo"):
            sent = await app.bot.send_photo(chat_id=chat_id, photo=msg_data["photo"], caption=msg_data.get("caption") or "", parse_mode='HTML')
        elif msg_data.get("text"):
            sent = await app.bot.send_message(chat_id=chat_id, text=msg_data["text"], parse_mode='HTML')
        if sent is not None and category:
            await track_last_message(category, chat_id, sent.message_id)
    except Exception as e:
        logging.error(f"فشل الإرسال إلى {chat_id} ({category}): {e}")

async def edittask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if len(context.args) < 2: return await update.message.reply_text("❌ استخدم: /edittask رقم HH:MM")
    try:
        index = int(context.args[0]) - 1
        if index < 0 or index >= len(tasks): raise ValueError
        h, m = map(int, context.args[1].split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
        tasks[index]["time"] = f"{h:02d}:{m:02d}"; save_tasks()
        await update.message.reply_text(f"✅ تم تعديل وقت المهمة رقم {index+1} إلى {context.args[1]}")
    except: await update.message.reply_text("❌ رقم غير صحيح أو تنسيق خاطئ.")

async def edittaskmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global waiting_for_edit, edit_task_index
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /edittaskmsg رقم")
    try:
        index = int(context.args[0]) - 1
        if index < 0 or index >= len(tasks): raise ValueError
        edit_task_index = index; waiting_for_edit = True
        await update.message.reply_text(f"📢 أرسل المحتوى الجديد للمهمة رقم {index+1} (صورة، نص، أو صورة مع تعليق).")
    except: await update.message.reply_text("❌ رقم غير صحيح.")

async def removetask(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /removetask رقم")
    try:
        index = int(context.args[0]) - 1
        if index < 0 or index >= len(tasks): raise ValueError
        removed = tasks.pop(index); save_tasks()
        await update.message.reply_text(f"✅ تم حذف المهمة: {removed['time']}")
    except: await update.message.reply_text("❌ رقم غير صحيح.")

async def cleartasks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    tasks.clear(); save_tasks()
    await update.message.reply_text("✅ تم حذف جميع المهام.")

async def setchannels(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /setchannels الاسم|الرابط ...")
    new_links = []
    for arg in context.args:
        parts = arg.split("|")
        if len(parts) == 2: new_links.append({"name": parts[0].strip(), "url": parts[1].strip()})
        else: return await update.message.reply_text("❌ تنسيق خاطئ.")
    channel_links.clear(); channel_links.extend(new_links); save_channel_links()
    await update.message.reply_text("✅ تم تحديث قنوات البوت في رسالة البداية.")

async def addadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /addadmin @ أو ID")
    identifier = context.args[0]
    if identifier.startswith("@"): identifier = identifier[1:]
    try:
        user = await context.bot.get_chat("@" + identifier); admin_id = user.id
    except:
        try: admin_id = int(identifier)
        except: return await update.message.reply_text("❌ لم يتم العثور على المستخدم.")
    if admin_id in base_admins: return await update.message.reply_text("ℹ️ مشرف أساسي بالفعل.")
    if admin_id in extra_admins: return await update.message.reply_text("ℹ️ مشرف إضافي بالفعل.")
    extra_admins.add(admin_id); save_admins()
    await update.message.reply_text(f"✅ تمت إضافة المشرف (ID: {admin_id}).")

async def removeadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args: return await update.message.reply_text("❌ استخدم: /removeadmin @ أو ID")
    identifier = context.args[0]
    if identifier.startswith("@"): identifier = identifier[1:]
    try:
        user = await context.bot.get_chat("@" + identifier); admin_id = user.id
    except:
        try: admin_id = int(identifier)
        except: return await update.message.reply_text("❌ لم يتم العثور على المستخدم.")
    if admin_id in base_admins: return await update.message.reply_text("❌ لا يمكن إزالة المشرف الأساسي.")
    if admin_id not in extra_admins: return await update.message.reply_text("ℹ️ ليس مشرفاً إضافياً.")
    extra_admins.discard(admin_id); save_admins()
    await update.message.reply_text(f"✅ تمت إزالة المشرف (ID: {admin_id}).")

async def listadmins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    text = "👤 **المشرفون الأساسيون**:\n"
    text += f"- المالك: {OWNER_USERNAME} (ID: {OWNER_ID})\n- المشرف الأساسي: {OTHER_ADMIN_USERNAME} (ID: {OTHER_ADMIN_ID})\n"
    if extra_admins:
        text += "\n👥 **المشرفون الإضافيون**:\n"
        for aid in extra_admins:
            try:
                chat = await context.bot.get_chat(aid); name = f"@{chat.username}" if chat.username else chat.first_name
                text += f"- {name} (ID: {aid})\n"
            except: text += f"- ID: {aid}\n"
    else: text += "\n⚠️ لا يوجد مشرفون إضافيون."
    await update.message.reply_text(text)

async def broadcast_message(msg_dict, category="main"):
    global app
    if msg_dict.get("type") == "text":
        if not msg_dict.get("text"): return
    else:
        if not msg_dict.get("photo"): return
    targets = [(cid, True) for cid in list(channels)] + [(uid, False) for uid in list(bot_users)]
    for chat_id, is_channel in targets:
        if await auto_delete_enabled(chat_id):
            await delete_previous_message(category, chat_id)
        try:
            if msg_dict.get("type") == "text":
                sent = await app.bot.send_message(chat_id=int(chat_id), text=msg_dict["text"], parse_mode='HTML')
            else:
                sent = await app.bot.send_photo(chat_id=int(chat_id), photo=msg_dict["photo"], caption=msg_dict.get("caption") or "", parse_mode='HTML')
            await track_last_message(category, chat_id, sent.message_id)
        except Exception as e:
            if is_channel:
                logging.error(f"فشل إرسال [{category}] إلى {chat_id}: {e}")

async def setsleepmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    global awaiting_new_msg
    awaiting_new_msg = True; context.user_data["setting_global"] = "sleep"
    await update.message.reply_text("أرسل المحتوى الجديد لأذكار النوم (صورة/نص).")

async def setfridaymsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    global awaiting_new_msg
    awaiting_new_msg = True; context.user_data["setting_global"] = "friday"
    await update.message.reply_text("أرسل المحتوى الجديد لسنن الجمعة (صورة/نص).")

async def settasbihmsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    global awaiting_new_msg
    awaiting_new_msg = True; context.user_data["setting_global"] = "tasbih"
    await update.message.reply_text("أرسل المحتوى الجديد للأذكار والأدعية (صورة/نص).")

async def setfridaytime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args:
        await update.message.reply_text("❌ استخدم: /setfridaytime HH:MM\nمثال: /setfridaytime 14:30")
        return
    time_str = context.args[0]
    try:
        h, m = map(int, time_str.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
    except:
        await update.message.reply_text("❌ تنسيق خاطئ. استخدم HH:MM")
        return
    global_features["friday_msg"]["time"] = f"{h:02d}:{m:02d}"
    save_global_features()
    await update.message.reply_text(f"✅ تم ضبط وقت سنن الجمعة على {time_str} بتوقيت السعودية.")

async def sendfridaynow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update):
        return
    if not global_features.get("friday_enabled", True):
        await update.message.reply_text("❌ ميزة سنن الجمعة معطلة عالمياً.")
        return
    msg_data = global_features.get("friday_msg")
    if not msg_data:
        await update.message.reply_text("❌ لا توجد رسالة سنن جمعة محددة.")
        return
    sent = 0
    for cid in channels:
        if channel_settings.get(cid, {}).get("friday", False):
            try:
                await send_to_chat(int(cid), msg_data)
                sent += 1
            except:
                pass
    await update.message.reply_text(f"✅ تم إرسال رسالة سنن الجمعة إلى {sent} قناة مفعلة.")

async def viewfridaymsg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update):
        return
    msg_data = global_features.get("friday_msg")
    if not msg_data:
        await update.message.reply_text("❌ لا توجد رسالة سنن جمعة محددة.")
        return
    if msg_data.get("type") == "photo" and msg_data.get("photo"):
        try:
            await context.bot.send_photo(chat_id=update.effective_chat.id, photo=msg_data["photo"], caption=msg_data.get("caption") or "بدون نص")
        except:
            await update.message.reply_text("⚠️ تعذر عرض الصورة.")
    elif msg_data.get("text"):
        await update.message.reply_text(msg_data["text"], parse_mode='HTML')
    else:
        await update.message.reply_text("📭 لا توجد رسالة سنن جمعة.")

async def settasbihtime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    if not context.args:
        await update.message.reply_text("❌ استخدم: /settasbihtime HH:MM\nمثال: /settasbihtime 09:00")
        return
    time_str = context.args[0]
    try:
        h, m = map(int, time_str.split(":"))
        if not (0 <= h < 24 and 0 <= m < 60): raise ValueError
    except:
        await update.message.reply_text("❌ تنسيق خاطئ. استخدم HH:MM")
        return
    global_features["tasbih_msg"]["time"] = f"{h:02d}:{m:02d}"
    save_global_features()
    await update.message.reply_text(f"✅ تم ضبط وقت أذكار وأدعية على {time_str} بتوقيت السعودية.")

async def toggle_feature(update: Update, context: ContextTypes.DEFAULT_TYPE, feature: str):
    if not await is_authorized(update): return
    global_features[feature] = not global_features.get(feature, True)
    save_global_features()
    state = "مفعلة" if global_features[feature] else "معطلة"
    await update.message.reply_text(f"تم {state} الميزة عالميًا.")

async def togglesleep(update: Update, context: ContextTypes.DEFAULT_TYPE): await toggle_feature(update, context, "sleep_enabled")
async def togglefriday(update: Update, context: ContextTypes.DEFAULT_TYPE): await toggle_feature(update, context, "friday_enabled")
async def toggletasbih(update: Update, context: ContextTypes.DEFAULT_TYPE): await toggle_feature(update, context, "tasbih_enabled")

async def featurestatus(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    gf = global_features
    text = f"حالة الميزات:\nأذكار النوم: {'مفعلة' if gf.get('sleep_enabled', True) else 'معطلة'}\n"
    text += f"سنن الجمعة: {'مفعلة' if gf.get('friday_enabled', True) else 'معطلة'}\n"
    text += f"أذكار وادعية: {'مفعلة' if gf.get('tasbih_enabled', True) else 'معطلة'}"
    await update.message.reply_text(text)

async def download_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    await sendalldata(update, context)

async def upload_data(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    await request_updatedata(update, context)

async def sendalldata(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    file_map = {
        CHANNELS_FILE: os.path.basename(CHANNELS_FILE),
        SCHEDULE_FILE: os.path.basename(SCHEDULE_FILE),
        SCHEDULE_TIMES_FILE: os.path.basename(SCHEDULE_TIMES_FILE),
        ADMINS_FILE: os.path.basename(ADMINS_FILE),
        TASKS_FILE: os.path.basename(TASKS_FILE),
        USERS_FILE: os.path.basename(USERS_FILE),
        CHANNEL_LINKS_FILE: os.path.basename(CHANNEL_LINKS_FILE),
        START_MSG_FILE: os.path.basename(START_MSG_FILE),
        CHANNEL_ADDERS_FILE: os.path.basename(CHANNEL_ADDERS_FILE),
        CHANNEL_SETTINGS_FILE: os.path.basename(CHANNEL_SETTINGS_FILE),
        GLOBAL_FEATURES_FILE: os.path.basename(GLOBAL_FEATURES_FILE),
        LAST_MESSAGES_FILE: os.path.basename(LAST_MESSAGES_FILE),
    }
    sent_count = 0
    missing = []
    empty = []
    for file_path, display_name in file_map.items():
        if not os.path.exists(file_path):
            missing.append(display_name)
            continue
        if os.path.getsize(file_path) == 0:
            empty.append(display_name)
            continue
        try:
            with open(file_path, "rb") as f:
                await context.bot.send_document(
                    chat_id=update.effective_chat.id,
                    document=f,
                    filename=display_name
                )
            sent_count += 1
        except Exception as e:
            await update.message.reply_text(f"❌ فشل إرسال {display_name}: {e}")
    summary = f"✅ تم إرسال {sent_count} ملف."
    if missing:
        summary += f"\n⚠️ مفقودة ({len(missing)}): {', '.join(missing)}"
    if empty:
        summary += f"\n⚠️ فارغة ({len(empty)}): {', '.join(empty)}"
    await update.message.reply_text(summary)

async def request_updatedata(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_authorized(update): return
    global collecting_backup, backup_files_received
    collecting_backup = True
    backup_files_received = {}
    await update.message.reply_text(
        "📤 الرجاء إرسال ملفات البوت واحدًا تلو الآخر.\n"
        "عند الانتهاء، أرسل /done لتطبيق التحديث."
    )

async def handle_backup_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global collecting_backup, backup_files_received
    if not collecting_backup:
        return
    if not update.effective_user or not await is_authorized(update): return
    doc = update.message.document
    if not doc: return
    file_name = doc.file_name
    if not file_name:
        await update.message.reply_text("❌ اسم الملف غير معروف.")
        return
    new_file = await doc.get_file()
    temp_dir = "temp_backup_upload"
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, file_name)
    await new_file.download_to_drive(temp_path)
    backup_files_received[file_name] = temp_path
    await update.message.reply_text(f"✅ تم استلام {file_name}. أرسل الملف التالي أو /done للإنهاء.")

async def done_upload(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global collecting_backup, backup_files_received
    if not await is_authorized(update): return
    if not collecting_backup:
        await update.message.reply_text("❌ لا توجد عملية استقبال نشطة.")
        return
    required_files = {
        os.path.basename(CHANNELS_FILE): CHANNELS_FILE,
        os.path.basename(SCHEDULE_FILE): SCHEDULE_FILE,
        os.path.basename(SCHEDULE_TIMES_FILE): SCHEDULE_TIMES_FILE,
        os.path.basename(ADMINS_FILE): ADMINS_FILE,
        os.path.basename(TASKS_FILE): TASKS_FILE,
        os.path.basename(USERS_FILE): USERS_FILE,
        os.path.basename(CHANNEL_LINKS_FILE): CHANNEL_LINKS_FILE,
        os.path.basename(START_MSG_FILE): START_MSG_FILE,
        os.path.basename(CHANNEL_ADDERS_FILE): CHANNEL_ADDERS_FILE,
        os.path.basename(CHANNEL_SETTINGS_FILE): CHANNEL_SETTINGS_FILE,
        os.path.basename(GLOBAL_FEATURES_FILE): GLOBAL_FEATURES_FILE,
        os.path.basename(LAST_MESSAGES_FILE): LAST_MESSAGES_FILE,
    }
    restored = 0
    missing = []
    for fname, dest_path in required_files.items():
        if fname in backup_files_received:
            src = backup_files_received[fname]
            try:
                shutil.copy(src, dest_path)
                restored += 1
            except Exception as e:
                await update.message.reply_text(f"❌ فشل نسخ {fname}: {e}")
        else:
            missing.append(fname)
    for p in backup_files_received.values():
        if os.path.exists(p):
            os.remove(p)
    if os.path.exists("temp_backup_upload"):
        shutil.rmtree("temp_backup_upload")
    backup_files_received.clear()
    collecting_backup = False
    if missing:
        await update.message.reply_text(f"⚠️ الملفات التالية لم تُستلم: {', '.join(missing)}. تم استعادة {restored} ملف.")
    else:
        await update.message.reply_text(f"✅ تم استعادة جميع ملفات البوت ({restored} ملف).")
    load_channels(); load_scheduled_msg(); load_schedule_times(); load_admins(); load_tasks(); load_users()
    load_channel_links(); load_start_text(); load_channel_adders(); load_channel_settings(); load_global_features(); load_last_messages()

def main():
    global app
    load_channels(); load_scheduled_msg(); load_schedule_times(); load_admins(); load_tasks()
    load_users(); load_channel_links(); load_start_text()
    load_channel_adders(); load_channel_settings(); load_global_features(); load_last_messages()

    app = Application.builder().token(BOT_TOKEN).connect_timeout(30).read_timeout(30).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("addchannel", addchannel))
    app.add_handler(CommandHandler("listchannels", listchannels))
    app.add_handler(CommandHandler("removechannel", removechannel))
    app.add_handler(CommandHandler("changeowner", changeowner))
    app.add_handler(CommandHandler("admin", admin_help))
    app.add_handler(CommandHandler("setmsg", setmsg))
    app.add_handler(CommandHandler("editmsg", editmsg))
    app.add_handler(CommandHandler("viewmsg", viewmsg))
    app.add_handler(CommandHandler("deletemsg", deletemsg))
    app.add_handler(CommandHandler("sendnow", sendnow))
    app.add_handler(CommandHandler("checkdelete", checkdelete))
    app.add_handler(CommandHandler("settime", settime))
    app.add_handler(CommandHandler("onetime", onetime))
    app.add_handler(CommandHandler("twotimes", twotimes))
    app.add_handler(CommandHandler("showtimes", showtimes))
    app.add_handler(CommandHandler("checktimes", checktimes))
    app.add_handler(CommandHandler("sendusers", sendusers))
    app.add_handler(CommandHandler("countusers", countusers))
    app.add_handler(CommandHandler("addadmin", addadmin))
    app.add_handler(CommandHandler("removeadmin", removeadmin))
    app.add_handler(CommandHandler("listadmins", listadmins))
    app.add_handler(CommandHandler("addtask", addtask))
    app.add_handler(CommandHandler("edittaskdays", edittaskdays))
    app.add_handler(CommandHandler("listtasks", listtasks))
    app.add_handler(CommandHandler("viewtask", viewtask))
    app.add_handler(CommandHandler("edittask", edittask))
    app.add_handler(CommandHandler("edittaskmsg", edittaskmsg))
    app.add_handler(CommandHandler("removetask", removetask))
    app.add_handler(CommandHandler("cleartasks", cleartasks))
    app.add_handler(CommandHandler("setchannels", setchannels))
    app.add_handler(CommandHandler("setstart", setstart))
    app.add_handler(CommandHandler("resetstart", resetstart))
    app.add_handler(CommandHandler("download", download_data))
    app.add_handler(CommandHandler("upload", upload_data))
    app.add_handler(CommandHandler("done", done_upload))
    app.add_handler(CommandHandler("senderrors", send_errors))
    app.add_handler(CommandHandler("setsleepmsg", setsleepmsg))
    app.add_handler(CommandHandler("setfridaymsg", setfridaymsg))
    app.add_handler(CommandHandler("settasbihmsg", settasbihmsg))
    app.add_handler(CommandHandler("setfridaytime", setfridaytime))
    app.add_handler(CommandHandler("sendfridaynow", sendfridaynow))
    app.add_handler(CommandHandler("viewfridaymsg", viewfridaymsg))
    app.add_handler(CommandHandler("settasbihtime", settasbihtime))
    app.add_handler(CommandHandler("togglesleep", togglesleep))
    app.add_handler(CommandHandler("togglefriday", togglefriday))
    app.add_handler(CommandHandler("toggletasbih", toggletasbih))
    app.add_handler(CommandHandler("featurestatus", featurestatus))
    app.add_handler(MessageHandler(filters.Text(["أذكار النوم", "سنن الجمعة", "أذكار وادعية", "أذكار الصباح والمساء", "حذف الرسائل السابقة", "إضافة قناة أو مجموعة"]), handle_reply_buttons))
    app.add_handler(CallbackQueryHandler(inline_select_channel, pattern="^(select_|autodel)"))
    app.add_handler(ChatMemberHandler(on_chat_member_update, ChatMemberHandler.MY_CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.PHOTO & ~filters.COMMAND, catch_new_msg))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, catch_new_msg))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_backup_document))

    tracked = sum(len(v) for v in last_messages.values())
    dlog.info(f"=== بدء التشغيل === قنوات: {len(channels)} | مستخدمون: {len(bot_users)} | محادثات متتبَّعة: {tracked}")
    loop = asyncio.get_event_loop()
    loop.create_task(schedule_loop())
    print("🚀 البوت يعمل الآن...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
