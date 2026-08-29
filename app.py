import os
import re
import json
import asyncio
import logging
import time
import threading
from typing import Optional, Dict, List
from urllib.parse import quote, unquote, urlparse, parse_qs
from functools import lru_cache

import requests
from bs4 import BeautifulSoup
from flask import Flask  # Added Flask dependency
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
    ChatMemberHandler,
)


# ========== إصلاح حلقة الحدث (ضروري لبايثون 3.14) ==========
loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)
# ============================================================


# ========== CONFIG ========== 
BOT_TOKEN = "8805438377:AAGq8SzkRmbweSGbKqShFQrZriIpW1G5U0I"
OWNER_ID = 7517892177
PROTECTED_ADMIN_ID = 8518959681
BOT_USERNAME = "A_222h2bot"

DATA_FILE = "usyyebeisozndndhdid9e.json"
BINBAZ_BASE = "https://binbaz.org.sa"

MAX_FATWA_LENGTH = 35000

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

START_MESSAGE = "أهلاً بك في بوت فتاوى الشيخ ابن باز. أرسل سؤالك الشرعي وسأبحث لك عنه في الموقع الرسمي."

# ========== جلسة HTTP ==========
session = requests.Session()
session.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept-Language": "ar,en;q=0.9",
})

# ========== DATA HANDLING ==========
def default_channels() -> List[List[str]]:
    return [
    ["قناتنا لنشر الفوائد 🌱", "https://t.me/a_222h3"],
    ["قناتنا لنشر الكتب الإسلامية 📚", "https://t.me/Islamic_bookssss"],
    ["قناتنا لنشر شروحات الكتب 📚", "https://t.me/a_222v"],
]

def load_data() -> dict:
    if not os.path.exists(DATA_FILE):
        data = {
            "users": [],
            "admins": [OWNER_ID, PROTECTED_ADMIN_ID],
            "banned": [],
            "start_message": START_MESSAGE,
            "channels": default_channels(),
            "chats": [],
        }
        save_data(data)
        return data
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("users", [])
    data.setdefault("admins", [OWNER_ID, PROTECTED_ADMIN_ID])
    data.setdefault("banned", [])
    data.setdefault("start_message", START_MESSAGE)
    data.setdefault("channels", default_channels())
    data.setdefault("chats", [])
    return data

def save_data(data: dict):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def add_user(user_id: int):
    data = load_data()
    uid = int(user_id)
    if uid not in data["users"]:
        data["users"].append(uid)
        save_data(data)

def add_chat(chat_id: int, chat_type: str, title: Optional[str] = None, username: Optional[str] = None):
    data = load_data()
    chats = data["chats"]
    item = {"chat_id": int(chat_id), "type": chat_type, "title": title, "username": username}
    for c in chats:
        if int(c.get("chat_id")) == int(chat_id):
            c.update(item)
            data["chats"] = chats
            save_data(data)
            return
    chats.append(item)
    data["chats"] = chats
    save_data(data)

def is_admin(user_id: int) -> bool:
    data = load_data()
    admins = set(map(int, data.get("admins", [])))
    admins.add(OWNER_ID)
    admins.add(PROTECTED_ADMIN_ID)
    return int(user_id) in admins

def is_banned(user_id: int) -> bool:
    data = load_data()
    return int(user_id) in set(map(int, data.get("banned", [])))

# ========== HELPERS ==========
def start_keyboard():
    data = load_data()
    channels = data.get("channels", default_channels())
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(text=name, url=url)] for name, url in channels
    ])

def fetch_page(url: str, timeout=30) -> str:
    try:
        r = session.get(url, timeout=timeout)
        r.raise_for_status()
        return r.text
    except Exception as e:
        logger.warning(f"Failed to fetch {url}: {e}")
        raise

def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()

# ========== دالة تنظيف النص من العبارات غير المرغوبة ==========
def clean_fatwa_text(text: str) -> str:
    """إزالة عبارات غير مرغوب فيها من نص الفتوى"""
    text = re.sub(r"(play\s*max\s*volume\s*)?تحميل\s*المادة", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text

# ========== استخراج الفتوى ==========
def extract_fatwa_details(url: str) -> Optional[Dict[str, Optional[str]]]:
    html = fetch_page(url)
    soup = BeautifulSoup(html, "html.parser")

    title = None
    for tag in ("h1", "h2", "h3"):
        el = soup.find(tag)
        if el:
            title = clean_text(el.get_text(" ", strip=True))
            if title:
                break
    if not title:
        title = clean_text(soup.title.string) if soup.title else None

    main = soup.find("article") or soup.find("div", class_=re.compile(r"content|post|fatwa|entry"))
    if not main:
        main = soup

    paragraphs = []
    for p in main.find_all(["p", "div"]):
        txt = clean_text(p.get_text(" ", strip=True))
        if txt and len(txt) > 25:
            paragraphs.append(txt)

    if not paragraphs:
        for p in soup.find_all(["p", "div"]):
            txt = clean_text(p.get_text(" ", strip=True))
            if txt and len(txt) > 25:
                paragraphs.append(txt)

    full_text = "\n".join(paragraphs)

    start_match = re.search(r"(?:السؤال|سؤال|بسم الله)", full_text)
    if start_match:
        full_text = full_text[start_match.start():]

    stop_marker = re.search(r"الإبلاغ عن خطأ", full_text)
    if stop_marker:
        full_text = full_text[:stop_marker.start()].strip()

    full_text = re.sub(r"(السؤال|سؤال)\s*:?\s*", r"\1:\n", full_text, count=1)
    full_text = re.sub(r"(الجواب|جواب)\s*:?\s*", r"\n\1:\n", full_text, count=1)

    full_text = clean_fatwa_text(full_text)

    return {
        "title": title,
        "answer": full_text,
        "audio": None,
        "url": url,
    }

# ========== كاش يدوي ==========
fatwa_cache = {}

# ========== البحث (DuckDuckGo + Bing) ==========
def search_binbaz(query: str) -> Optional[str]:
    try:
        search_term = f"{query} ابن باز"
        ddg_url = f"https://html.duckduckgo.com/html/?q={quote(search_term)}"
        logger.info(f"🔍 DuckDuckGo: {ddg_url}")
        html = fetch_page(ddg_url, timeout=10)
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "uddg=" in href:
                parsed = urlparse(href)
                real = parse_qs(parsed.query).get("uddg", [None])[0]
                if real:
                    real = unquote(real)
                    if "binbaz.org.sa" in real:
                        logger.info(f"DuckDuckGo found: {real}")
                        return real
    except Exception as e:
        logger.warning(f"DuckDuckGo failed: {e}")

    try:
        search_term = f"{query} ابن باز"
        bing_url = f"https://www.bing.com/search?q={quote(search_term)}"
        logger.info(f"🔍 Bing: {bing_url}")
        html = fetch_page(bing_url, timeout=10)
        soup = BeautifulSoup(html, "html.parser")
        for a in soup.select("li.b_algo h2 a"):
            href = a.get("href")
            if href and "binbaz.org.sa" in href:
                logger.info(f"Bing found: {href}")
                return href
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if "binbaz.org.sa" in href and "bing.com" not in href:
                logger.info(f"Bing (alt) found: {href}")
                return href
    except Exception as e:
        logger.warning(f"Bing failed: {e}")

    return None

def find_fatwa(query: str) -> Optional[Dict[str, Optional[str]]]:
    # التحقق من الكاش أولاً
    if query in fatwa_cache:
        logger.info(f"✅ وجد في الكاش: {query}")
        return fatwa_cache[query]

    # 3 محاولات لنفس الصيغة
    for attempt_num in range(1, 4):
        logger.info(f"🔍 البحث عن: {query} (محاولة {attempt_num}/3)")
        url = search_binbaz(query)
        if not url:
            if attempt_num < 3:
                time.sleep(2)  # انتظار 2 ثانية قبل إعادة المحاولة
            continue
        logger.info(f"Extracting from: {url}")
        try:
            details = extract_fatwa_details(url)
            if details and (details.get("title") or details.get("answer")):
                fatwa_cache[query] = details  # تخزين النتيجة الناجحة فقط
                return details
        except Exception as e:
            logger.warning(f"Extraction error: {e}")
        if attempt_num < 3:
            time.sleep(2)

    return None

def get_cached_fatwa(query: str):
    return find_fatwa(query)

def admin_only(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if not user or not is_admin(user.id):
            await update.message.reply_text("هذا الأمر للمشرفين فقط.")
            return
        return await func(update, context)
    return wrapper

async def send_long_message(chat_id, text, bot, reply_to=None):
    max_len = 4000
    while len(text) > max_len:
        split_pos = text.rfind(" ", 0, max_len)
        if split_pos == -1:
            split_pos = max_len
        chunk = text[:split_pos].strip()
        try:
            await bot.send_message(chat_id=chat_id, text=chunk, reply_to_message_id=reply_to)
        except Exception:
            pass
        text = text[split_pos:].strip()
    if text:
        try:
            await bot.send_message(chat_id=chat_id, text=text, reply_to_message_id=reply_to)
        except Exception:
            pass

# ========== دالة إرسال الفتوى ==========
async def send_fatwa_flow(chat_id, context: ContextTypes.DEFAULT_TYPE, query: str, reply_to_id=None):
    bot = context.bot
    progress_msg = await bot.send_message(chat_id=chat_id, text="جارٍ البحث في فتاوى الشيخ ابن باز...",
                                          reply_to_message_id=reply_to_id)
    try:
        result = await asyncio.wait_for(asyncio.to_thread(get_cached_fatwa, query), timeout=120)
    except asyncio.TimeoutError:
        result = None
    except Exception:
        result = None

    if not result:
        await progress_msg.edit_text("لم أجد جوابًا مطابقًا. جرّب صياغة أخرى.")
        return

    title = result.get("title") or "السؤال"
    answer = result.get("answer") or "لم يتم العثور على نص الجواب الكامل."
    url = result.get("url") or ""

    if len(answer) > MAX_FATWA_LENGTH:
        await progress_msg.edit_text("هذا لا يبدو سؤالًا شرعيًا. جرّب صياغة أخرى، أو أرسل سؤالك الشرعي وسأبحث لك عن إجابة.")
        return

    await progress_msg.delete()

    header = f"*{title}*\n[رابط الفتوى]({url})"
    await bot.send_message(chat_id=chat_id, text=header, parse_mode="Markdown", disable_web_page_preview=False)
    await send_long_message(chat_id, answer, bot)

# ========== أوامر المستخدمين ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    msg = update.message or update.channel_post
    if user:
        add_user(user.id)
        if is_banned(user.id):
            return
    if chat:
        add_chat(chat.id, chat.type, getattr(chat, "title", None), getattr(chat, "username", None))

    if chat and chat.type != "private":
        if context.args:
            query = " ".join(context.args)
            if query.startswith(f"@{BOT_USERNAME}"):
                query = query[len(f"@{BOT_USERNAME}"):].strip()
            if query:
                reply_to_id = msg.message_id if msg else None
                await send_fatwa_flow(chat.id, context, query, reply_to_id)
        return

    data = load_data()
    await update.message.reply_text(
        data.get("start_message", START_MESSAGE),
        reply_markup=start_keyboard(),
        parse_mode="Markdown"
    )

# ========== معالج القنوات ==========
async def channel_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.channel_post or not update.channel_post.text:
        return
    text = update.channel_post.text.strip()
    if text.startswith(f"/start@{BOT_USERNAME}"):
        remaining = text[len(f"/start@{BOT_USERNAME}"):].strip()
        if remaining:
            await send_fatwa_flow(
                update.effective_chat.id,
                context,
                remaining,
                reply_to_id=update.channel_post.message_id
            )

async def handle_question(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    chat = update.effective_chat
    if not user or not chat:
        return
    add_user(user.id)
    if is_banned(user.id):
        return
    add_chat(chat.id, chat.type, getattr(chat, "title", None), getattr(chat, "username", None))
    if chat.type != "private":
        return
    text = (update.message.text or "").strip()
    if not text:
        return

    greetings = [
        "السلام عليكم", "وعليكم السلام", "السلام ورحمه الله وبركاته",
        "صباح الخير", "مساء الخير", "مرحبا", "اهلا", "هاي", "هلو"
    ]
    if text.lower() in [g.lower() for g in greetings]:
        await update.message.reply_text("أهلاً بك! أرسل سؤالك الشرعي وسأبحث لك عن إجابة من موقع الشيخ ابن باز.")
        return

    await send_fatwa_flow(chat.id, context, text, update.message.message_id)

# ========== حدث إضافة البوت كمشرف ==========
async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    new_status = update.my_chat_member.new_chat_member.status
    if new_status in ("administrator", "creator"):
        add_chat(chat.id, chat.type, chat.title, chat.username)
        logger.info(f"تم تسجيل {chat.type}: {chat.title} ({chat.id})")

# ========== أوامر المشرفين (بدون تغيير) ==========
@admin_only
async def add_users(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message
    if not msg or not msg.text:
        return await update.message.reply_text("أرسل القائمة بصيغة:\n- private | None | 123456789")
    lines = msg.text.split("\n")
    added = 0
    for line in lines:
        match = re.search(r"-?\d{6,}", line)
        if match:
            uid = int(match.group())
            add_user(uid)
            added += 1
    await update.message.reply_text(f"✅ تمت إضافة {added} مستخدم.")

@admin_only
async def admin_commands(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = """
قائمة أوامر المشرفين

👥 المستخدمون
/users_count - عدد المستخدمين
/ban_user <id> - حظر مستخدم
/unban_user <id> - فك الحظر
/broadcast <نص> - إرسال للجميع
/add_users <قائمة> - إضافة مستخدمين من قائمة

💬 الدردشات
/chats_list - عرض الدردشات المسجلة
/add_chat <id> <نوع> <اسم> - إضافة دردشة

🔧 المشرفون
/add_admin <id> - إضافة مشرف
/remove_admin <id> - إزالة مشرف

🔗 تخصيص الروابط
/edit_channel1 <اسم> | <رابط>
/edit_channel2 <اسم> | <رابط>

📝 تخصيص رسالة البداية
/set_start_msg <نص>

📂 بيانات البوت
/sendfile - تحميل ملف بيانات البوت
/updatefile - تحديث بيانات البوت من ملف

ℹ️ مساعدة
/admin - هذه القائمة
"""
    await update.message.reply_text(help_text)

@admin_only
async def send_file_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not os.path.exists(DATA_FILE):
        await update.message.reply_text("ملف البيانات غير موجود بعد.")
        return
    with open(DATA_FILE, "rb") as f:
        await update.message.reply_document(document=f, filename=DATA_FILE, caption="ملف بيانات البوت الحالي")

@admin_only
async def request_update_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("من فضلك أرسل ملف JSON الجديد الآن.")
    context.user_data["awaiting_json"] = True

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if not context.user_data.get("awaiting_json"):
        return

    doc = update.message.document
    if not doc or not doc.file_name.endswith(".json"):
        await update.message.reply_text("الملف غير صحيح. يجب أن يكون ملف JSON.")
        return

    try:
        new_file = await doc.get_file()
        await new_file.download_to_drive(DATA_FILE)
        context.user_data["awaiting_json"] = False
        await update.message.reply_text("✅ تم تحديث بيانات البوت بنجاح!")
    except Exception as e:
        await update.message.reply_text(f"فشل في تحديث الملف: {e}")

@admin_only
async def users_count(update, context): 
    data = load_data()
    await update.message.reply_text(f"عدد المستخدمين: {len(data['users'])}")

@admin_only
async def chats_list(update, context): 
    chats = load_data().get("chats", [])
    if not chats: return await update.message.reply_text("لا توجد محادثات.")
    await update.message.reply_text("\n".join(f"- {c['type']} | {c.get('title','')} | {c['chat_id']}" for c in chats))

@admin_only
async def set_start_msg(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /set_start_msg النص")
    data = load_data()
    data["start_message"] = " ".join(context.args)
    save_data(data)
    await update.message.reply_text("تم.")

@admin_only
async def edit_channel1(update, context):
    if not context.args or "|" not in " ".join(context.args): return await update.message.reply_text("استخدم: /edit_channel1 الاسم | الرابط")
    name, url = " ".join(context.args).split("|",1)
    data = load_data()
    data["channels"][0] = [name.strip(), url.strip()]
    save_data(data)
    await update.message.reply_text("تم تعديل القناة الأولى.")

@admin_only
async def edit_channel2(update, context):
    if not context.args or "|" not in " ".join(context.args): return await update.message.reply_text("استخدم: /edit_channel2 الاسم | الرابط")
    name, url = " ".join(context.args).split("|",1)
    data = load_data()
    if len(data["channels"]) < 2: data["channels"].append(["",""])
    data["channels"][1] = [name.strip(), url.strip()]
    save_data(data)
    await update.message.reply_text("تم تعديل القناة الثانية.")

@admin_only
async def add_admin(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /add_admin id")
    try: uid = int(context.args[0])
    except: return await update.message.reply_text("آيدي غير صحيح")
    data = load_data()
    if uid in data["admins"]: return await update.message.reply_text("هذا المستخدم مشرف بالفعل.")
    data["admins"].append(uid)
    save_data(data)
    await update.message.reply_text("تم إضافة المشرف.")

@admin_only
async def remove_admin(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /remove_admin id")
    try: uid = int(context.args[0])
    except: return await update.message.reply_text("آيدي غير صحيح")
    data = load_data()
    if uid in (OWNER_ID, PROTECTED_ADMIN_ID): return await update.message.reply_text("لا يمكن إزالة هذا المشرف.")
    if uid in data["admins"]:
        data["admins"].remove(uid)
        save_data(data)
        await update.message.reply_text("تم عزل المشرف.")
    else: await update.message.reply_text("هذا المستخدم ليس مشرفًا.")

@admin_only
async def add_chat_cmd(update, context):
    if len(context.args) < 1: return await update.message.reply_text("استخدم: /add_chat chat_id type title")
    try: chat_id = int(context.args[0])
    except: return await update.message.reply_text("chat_id غير صحيح")
    chat_type = context.args[1] if len(context.args) > 1 else "group"
    title = " ".join(context.args[2:]) or None
    add_chat(chat_id, chat_type, title)
    await update.message.reply_text("تمت إضافة الدردشة.")


@admin_only
async def ban_user(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /ban_user id")
    try: uid = int(context.args[0])
    except: return await update.message.reply_text("آيدي غير صحيح")
    if uid in (OWNER_ID, PROTECTED_ADMIN_ID): return await update.message.reply_text("لا يمكن حظر هذا الحساب.")
    data = load_data()
    if uid in data["banned"]: return await update.message.reply_text("المستخدم محظور بالفعل.")
    data["banned"].append(uid)
    save_data(data)
    await update.message.reply_text("تم حظر المستخدم.")

@admin_only
async def unban_user(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /unban_user id")
    try: uid = int(context.args[0])
    except: return await update.message.reply_text("آيدي غير صحيح")
    data = load_data()
    if uid in data["banned"]:
        data["banned"].remove(uid)
        save_data(data)
        await update.message.reply_text("تم فك الحظر.")
    else: await update.message.reply_text("المستخدم غير محظور.")

@admin_only
async def broadcast(update, context):
    if not context.args: return await update.message.reply_text("استخدم: /broadcast النص")
    text = " ".join(context.args)
    users = load_data().get("users", [])
    sent = 0
    for uid in users:
        try:
            await context.bot.send_message(
                chat_id=uid,
                text=text,
                parse_mode="Markdown"
            )
            sent += 1
            await asyncio.sleep(0.05)
        except Exception as e:
            logger.warning(f"فشل إرسال إلى {uid}: {e}")
    await update.message.reply_text(f"تم الإرسال إلى {sent} مستخدم.")

# ====================================================================
# 1. THREADED ASYNC INITIALIZATION ENGINE FOR THE TELEGRAM BOT
# ====================================================================
def run_telegram_bot():
    """Initializes and isolates the asynchronous event loop environment for your bot."""
    # Create and force a brand new event loop for this specific background thread
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # Pre-seed JSON system data structures before launching listeners
    load_data()
    
    # Initialize the complete telegram application bundle
    bot_app = ApplicationBuilder().token(BOT_TOKEN).connect_timeout(30).read_timeout(30).build()

    # Link your complete array of production interaction handlers
    bot_app.add_handler(CommandHandler("start", start))
    bot_app.add_handler(MessageHandler(filters.ChatType.CHANNEL & filters.TEXT, channel_message))
    bot_app.add_handler(CommandHandler("admin", admin_commands))
    bot_app.add_handler(CommandHandler("sendfile", send_file_cmd))
    bot_app.add_handler(CommandHandler("updatefile", request_update_file))
    bot_app.add_handler(CommandHandler("add_users", add_users))
    bot_app.add_handler(CommandHandler("users_count", users_count))
    bot_app.add_handler(CommandHandler("chats_list", chats_list))
    bot_app.add_handler(CommandHandler("set_start_msg", set_start_msg))
    bot_app.add_handler(CommandHandler("edit_channel1", edit_channel1))
    bot_app.add_handler(CommandHandler("edit_channel2", edit_channel2))
    bot_app.add_handler(CommandHandler("add_admin", add_admin))
    bot_app.add_handler(CommandHandler("remove_admin", remove_admin))
    bot_app.add_handler(CommandHandler("add_chat", add_chat_cmd))
    bot_app.add_handler(CommandHandler("ban_user", ban_user))
    bot_app.add_handler(CommandHandler("unban_user", unban_user))
    bot_app.add_handler(CommandHandler("broadcast", broadcast))
    bot_app.add_handler(ChatMemberHandler(on_my_chat_member, ChatMemberHandler.MY_CHAT_MEMBER))
    bot_app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    bot_app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & ~filters.ChatType.CHANNEL, handle_question))

    # Internal context method to automatically push global menu command overlays
    async def set_commands(app_instance):
        commands = [
            BotCommand("start", "البحث في فتاوى الشيخ ابن باز (أرسل سؤالك بعد الأمر)"),
        ]
        await app_instance.bot.set_my_commands(commands, scope=BotCommandScopeDefault())
        await app_instance.bot.set_my_commands(commands, scope=BotCommandScopeAllChatAdministrators())

    bot_app.post_init = set_commands

    print("🤖 Telegram engine starting active background polling context...", flush=True)
    # close_loop=False is mandatory so python-telegram-bot does not terminate subthread loops
    bot_app.run_polling(
        poll_interval=3.0, 
        drop_pending_updates=False, 
        close_loop=False, 
        stop_signals=None
    )


# ====================================================================
# 2. FLASK INSTANTIATION & MAIN ENTRY EXECUTOR
# ====================================================================
app = Flask(__name__)

BOT_THREAD = None
BOT_THREAD_LOCK = threading.Lock()


def start_bot_if_needed():
    """Start the Telegram bot in production WSGI environments as well as local runs."""
    global BOT_THREAD

    if BOT_THREAD and BOT_THREAD.is_alive():
        return

    with BOT_THREAD_LOCK:
        if BOT_THREAD and BOT_THREAD.is_alive():
            return
        BOT_THREAD = threading.Thread(target=run_telegram_bot, daemon=True, name="telegram-bot")
        BOT_THREAD.start()


@app.route("/")
def health_status():
    return "Application Running Securely", 200


start_bot_if_needed()

if __name__ == "__main__":
    # Second, immediately kick-off Flask to lock and declare Render's mapped port
    port_binding = int(os.environ.get("PORT", 5000))
    print(f"🚀 Flask health gateway server binding to port {port_binding}...", flush=True)
    app.run(host="0.0.0.0", port=port_binding)
