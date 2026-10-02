import os
import re
import json
import asyncio
import logging
import time
import threading
import gzip
import html as html_lib
from typing import Optional, Dict, List
from urllib.parse import quote, unquote, urlparse, parse_qs
from functools import lru_cache

import requests
from bs4 import BeautifulSoup
try:
    from openai import OpenAI
    HAS_OPENAI = True
except ImportError:
    HAS_OPENAI = False
try:
    from rapidfuzz import fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False
from flask import Flask  # Added Flask dependency
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators
from telegram.constants import ParseMode
from telegram.error import RetryAfter, Forbidden, BadRequest
from telegram.ext import (
    ApplicationBuilder,
    CallbackQueryHandler,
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
BOT_TOKEN = "8805438377:AAH2zS4gqMNcmUvzq8B3M328P57RF3ClE68"
DEEPSEEK_API_KEY = ""
# واجهة GPT بصيغة OpenAI (المسار: GPT_BASE_URL + /chat/completions). المفتاح اختياري: اتركه فارغًا إن لم يُطلب.
GPT_BASE_URL = "https://gpt-api-hoogai.vercel.app/v1"
GPT_API_KEY = ""
GPT_MODEL = "gpt-5"
OWNER_ID = 7517892177
PROTECTED_ADMIN_ID = 8518959681
BOT_USERNAME = "A_222h2bot"

DATA_FILE = "usyyebeisozndndhdid9e.json"
BINBAZ_BASE = "https://binbaz.org.sa"

# رابط سيرفر SearXNG الخاص بك (بدون / في النهاية) — احتياطي
# مثال: https://your-searxng.onrender.com
SEARXNG_URL = os.environ.get("SEARXNG_URL", "").rstrip("/")

# مفتاح Brave Search API — المصدر الأساسي للبحث
BRAVE_API_KEY = os.environ.get("BRAVE_API_KEY", "")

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

def fetch_page(url: str, timeout=30, params: Optional[dict] = None) -> str:
    try:
        r = session.get(url, timeout=timeout, params=params)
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
# ========== الفهرس المحلي (المصدر الأساسي — بلا حدود وبلا اعتماد على أي طرف خارجي) ==========
FATWAS_INDEX_FILE = "fatwas_index.json"  # الاسم الأصلي الموحّد (للتوافق الخلفي فقط — لا يُنشأ بعد الآن)
# الفهرس يُحفَظ دائمًا في ملفين مضغوطين (gzip): fatwas_index_1.json.gz و fatwas_index_2.json.gz
# السبب: الفهرس نحو 44 ميغا، وتيليغرام لا يسمح للبوت باستقبال ملف أكبر من 20 ميغا،
# والضغط يُنزل حجم كل ملف إلى بضع ميغابايتات. لو زاد الحجم مستقبلًا يزيد عدد الأجزاء تلقائيًا.
FATWAS_PARTS_DEFAULT = 2
MAX_PART_BYTES = 19 * 1024 * 1024  # حدّ أمان تحت 20 ميغا (حجم الملف المضغوط)
_local_index: List[Dict[str, str]] = []

# روابط قاعدة البيانات الجاهزة (تحتوي على السؤال والجواب الكامل لكل فتوى)
FATWAS_DB_SOURCES = {
    "نور على الدرب": "https://github.com/Alsarmad/binbaz_database/releases/download/v1.0/nur_ealaa_aldarb.json",
    "فتاوى الجامع الكبير": "https://github.com/Alsarmad/binbaz_database/releases/download/v1.0/fatawaa_aljamie_alkabir.json",
    "فتاوى الدروس": "https://github.com/Alsarmad/binbaz_database/releases/download/v1.0/fatawaa_aldurus.json",
}


def _fatwas_part_path(n: int) -> str:
    return f"fatwas_index_{n}.json.gz"

def _legacy_part_path(n: int) -> str:
    """الأجزاء القديمة غير المضغوطة (fatwas_index_1.json ...) — للتوافق فقط."""
    return f"fatwas_index_{n}.json"

def _discover_fatwas_parts() -> List[str]:
    """يعيد مسارات أجزاء الفهرس الموجودة فعليًا بالترتيب. المضغوطة أولًا، وإلا القديمة غير المضغوطة."""
    parts = []
    n = 1
    while os.path.exists(_fatwas_part_path(n)):
        parts.append(_fatwas_part_path(n))
        n += 1
    if parts:
        return parts
    n = 1
    while os.path.exists(_legacy_part_path(n)):
        parts.append(_legacy_part_path(n))
        n += 1
    return parts

def index_files_exist() -> bool:
    """هل توجد نسخة محفوظة من الفهرس على القرص (أجزاء، أو الملف القديم الموحّد)؟"""
    return len(_discover_fatwas_parts()) > 0 or os.path.exists(FATWAS_INDEX_FILE)

def _compact_dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

def _read_json_file(path: str):
    """يقرأ ملف JSON عاديًا أو مضغوطًا (gzip) — يكتشف النوع من محتوى الملف لا من اسمه."""
    with open(path, "rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def _split_items_by_size(items: List[dict], n_parts: int) -> List[list]:
    """يقسم القائمة إلى n_parts مجموعة متتالية متقاربة الحجم (بحسب الحجم الفعلي لا العدد)."""
    sizes = [len(_compact_dumps(it).encode("utf-8")) + 1 for it in items]
    total = sum(sizes) or 1
    target = total / n_parts
    parts: List[list] = [[] for _ in range(n_parts)]
    acc = 0
    idx = 0
    for it, sz in zip(items, sizes):
        if idx < n_parts - 1 and acc >= target * (idx + 1):
            idx += 1
        parts[idx].append(it)
        acc += sz
    return parts

def split_and_save_index():
    """
    يحفظ الفهرس (الموجود في الذاكرة) في ملفين مضغوطين: fatwas_index_1.json.gz و fatwas_index_2.json.gz.
    لو تجاوز أحد الملفين الحد (19 ميغا بعد الضغط) يزيد عدد الأجزاء تلقائيًا ويعيد المحاولة.
    لا يُنشأ ملف موحّد أبدًا.
    """
    global _local_index

    _local_index, removed_dups = _dedupe_index(_local_index)
    if removed_dups:
        logger.info(f"🧹 حُذفت {removed_dups} فتوى مكررة قبل حفظ الفهرس")

    # حذف الأجزاء السابقة بصيغتيها (مضغوطة وقديمة) — قد يختلف عددها عن العدد الجديد
    n = 1
    while os.path.exists(_fatwas_part_path(n)) or os.path.exists(_legacy_part_path(n)):
        for p in (_fatwas_part_path(n), _legacy_part_path(n)):
            try:
                os.remove(p)
            except OSError:
                pass
        n += 1

    n_parts = FATWAS_PARTS_DEFAULT
    while True:
        parts = _split_items_by_size(_local_index, n_parts)
        paths = []
        for i, part in enumerate(parts, start=1):
            path = _fatwas_part_path(i)
            with gzip.open(path, "wt", encoding="utf-8", compresslevel=6) as f:
                f.write(_compact_dumps(part))
            paths.append(path)
        biggest = max(os.path.getsize(p) for p in paths)
        if biggest <= MAX_PART_BYTES or n_parts >= 8:
            break
        for p in paths:
            os.remove(p)
        n_parts += 1

    sizes_mb = " + ".join(f"{os.path.getsize(p) / 1024 / 1024:.1f}MB" for p in paths)
    logger.info(
        f"💾 تم حفظ الفهرس في {len(parts)} ملف(ات) مضغوطة: "
        + " + ".join(str(len(p)) for p in parts) + f" فتوى ({sizes_mb})"
    )

def load_local_index() -> bool:
    """
    يحمّل الفهرس المحلي من القرص من كل الأجزاء (المضغوطة .json.gz أو القديمة .json).
    للتوافق مع النسخ السابقة: لو وُجدت أجزاء قديمة غير مضغوطة أو الملف الموحّد القديم،
    تُحمَّل ثم يُحفظ الفهرس فورًا في ملفين مضغوطين. إن لم يوجد شيء، ينشئ ملفين فارغين ويعيد False.
    """
    global _local_index

    parts = _discover_fatwas_parts()
    if parts:
        try:
            merged = []
            for p in parts:
                merged.extend(_read_json_file(p))
            _local_index, removed_dups = _dedupe_index(merged)
            logger.info(f"📂 تم تحميل الفهرس المحلي من {len(parts)} ملف(ات): {len(_local_index)} فتوى")
            if removed_dups:
                logger.info(f"🧹 حُذفت {removed_dups} فتوى مكررة كانت في الملفات — يُعاد حفظ الفهرس نظيفًا")
            if removed_dups or not parts[0].endswith(".gz") or len(parts) != FATWAS_PARTS_DEFAULT:
                split_and_save_index()
            return True
        except Exception as e:
            logger.warning(f"فشل تحميل الفهرس المحلي (أجزاء): {e}")
            _local_index = []
            return False

    if os.path.exists(FATWAS_INDEX_FILE):
        try:
            _local_index = _read_json_file(FATWAS_INDEX_FILE)
            logger.info(f"📂 تم تحميل الفهرس من الملف القديم الموحّد: {len(_local_index)} فتوى — يُحفظ في ملفين الآن")
            split_and_save_index()
            return True
        except Exception as e:
            logger.warning(f"فشل تحميل الفهرس المحلي: {e}")
            _local_index = []
            return False

    logger.warning("⚠️ لا يوجد أي فهرس فتاوى — سيتم إنشاء ملفين فارغين")
    _local_index = []
    try:
        split_and_save_index()
    except Exception as ex:
        logger.error(f"فشل إنشاء ملف الفهرس الفارغ: {ex}")
    return False

INDEX_BUILD_LOCK = threading.Lock()  # يمنع تشغيل أكثر من عملية بناء/زحف للفهرس في الوقت نفسه

def _canon_url(url) -> str:
    """مفتاح موحّد للرابط: رقم الفتوى إن وُجد (/fatwas/123/...) وإلا الرابط مطبَّعًا. يعيد '' لو فارغ."""
    u = (url or "").strip()
    if not u:
        return ""
    try:
        path = unquote(urlparse(u).path)
    except Exception:
        path = u
    m = re.search(r"/fatwas/(\d+)", path)
    if m:
        return f"fatwa:{m.group(1)}"
    return "url:" + u.lower().split("#")[0].split("?")[0].rstrip("/")

def _item_key(item: dict) -> str:
    """
    مفتاح فريد لمنع تكرار الفتاوى. نفس المفتاح يُستعمل للفتاوى الجديدة والمخزَّنة سابقًا،
    فلا يتكرر البند حتى لو كان رابطه فارغًا (يُعتمد حينها على العنوان + بداية السؤال).
    """
    k = _canon_url(item.get("url") or item.get("link"))
    if k:
        return k
    t = normalize_arabic(item.get("title") or "")
    q = normalize_arabic(item.get("question") or "")[:80]
    if t or q:
        return f"tq:{t}|{q}"
    return ""

def _dedup_key(item: dict, source_name: str = "") -> str:
    k = _item_key(item)
    if k:
        return k
    fid = item.get("id")
    return f"id:{source_name}:{fid}" if fid is not None else ""

def _dedupe_index(items: List[dict]):
    """يزيل الفتاوى المكررة (يُبقي أول ظهور، ويفضّل النسخة التي فيها جواب كامل). يعيد (القائمة, عدد المحذوف)."""
    seen: Dict[str, int] = {}
    out: List[dict] = []
    removed = 0
    for it in items:
        k = _item_key(it)
        if not k:
            out.append(it)
            continue
        if k in seen:
            removed += 1
            prev = out[seen[k]]
            if not (prev.get("answer") or "").strip() and (it.get("answer") or "").strip():
                out[seen[k]] = it
            continue
        seen[k] = len(out)
        out.append(it)
    return out, removed

def _download_and_build_impl() -> int:
    """
    يحمّل ملفات قاعدة البيانات الجاهزة من GitHub، يدمجها بصيغة موحدة،
    يحفظها في ملفي الفهرس المضغوطين، ويعيد تحميلها في الذاكرة فورًا.
    يعيد عدد الفتاوى الكلي بعد الدمج.
    """
    global _local_index
    merged = list(_local_index)  # الحفاظ على أي بيانات موجودة مسبقًا (مثلًا من زحف مجموع الفتاوى)
    existing_keys = {_dedup_key(item) for item in merged}
    existing_keys.discard("")

    for name, url in FATWAS_DB_SOURCES.items():
        logger.info(f"⬇️ تحميل: {name} من {url}")
        try:
            r = requests.get(url, timeout=120)
            r.raise_for_status()
            items = r.json()
        except Exception as e:
            logger.error(f"فشل تحميل {name}: {e}")
            raise RuntimeError(f"فشل تحميل '{name}': {e}")

        added = 0
        for item in items:
            key = _dedup_key(item, source_name=name)
            if key and key in existing_keys:
                continue
            merged.append({
                "title": item.get("title", ""),
                "question": item.get("question", ""),
                "answer": item.get("answer", ""),
                "url": item.get("link", ""),
                "audio": item.get("audio"),
            })
            if key:
                existing_keys.add(key)
            added += 1
        logger.info(f"✅ {name}: {added} فتوى جديدة (من أصل {len(items)} في الملف المصدر)")

    _local_index = merged
    split_and_save_index()
    logger.info(f"🎉 تم بناء الفهرس المحلي بالكامل: {len(merged)} فتوى")
    return len(merged)

def _crawl_majmou_impl(progress_cb=None) -> int:
    """
    يزحف مباشرة على قسم 'مجموع الفتاوى' (kind=1) من موقع binbaz.org.sa
    — القسم الوحيد غير المتوفر في قاعدة بيانات GitHub الجاهزة.
    يستخرج فقط العنوان/السؤال/الرابط (بدون الجواب الكامل، لأن جلب كل صفحة
    فتوى على حدة لآلاف الفتاوى بطيء جدًا) — الجواب يُجلب لاحقًا تلقائيًا
    عند الحاجة الفعلية (عند تطابق سؤال المستخدم مع هذه الفتوى تحديدًا).
    """
    global _local_index
    existing_urls = {_canon_url(item.get("url")) for item in _local_index}
    added_total = 0

    try:
        r = session.get(f"{BINBAZ_BASE}/fatwas/kind/1", timeout=30)
        r.raise_for_status()
    except Exception as e:
        raise RuntimeError(f"تعذر الوصول لقسم مجموع الفتاوى: {e}")

    soup = BeautifulSoup(r.text, "html.parser")
    max_page = 1
    for a in soup.find_all("a", href=True):
        m = re.search(r"[?&]page=(\d+)", a["href"])
        if m:
            max_page = max(max_page, int(m.group(1)))

    logger.info(f"📖 مجموع الفتاوى: {max_page} صفحة سيتم زحفها")

    for page in range(1, max_page + 1):
        url = f"{BINBAZ_BASE}/fatwas/kind/1?page={page}"
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
        except Exception as e:
            logger.warning(f"فشل جلب صفحة {page}: {e}")
            continue

        page_soup = BeautifulSoup(r.text, "html.parser")
        for heading in page_soup.find_all(["h1", "h2"]):
            link = heading.find("a", href=True)
            if not link or "/fatwas/" not in link["href"]:
                continue
            title = clean_text(link.get_text(" ", strip=True))
            href = link["href"]
            if href.startswith("/"):
                href = BINBAZ_BASE + href
            if _canon_url(href) in existing_urls:
                continue

            question = ""
            sibling = heading.find_next_sibling()
            hops = 0
            while sibling and hops < 4:
                if sibling.name == "p":
                    txt = clean_text(sibling.get_text(" ", strip=True))
                    if txt:
                        question = txt
                        break
                sibling = sibling.find_next_sibling()
                hops += 1

            _local_index.append({"title": title, "question": question, "answer": "", "url": href, "audio": None})
            existing_urls.add(_canon_url(href))
            added_total += 1

        if progress_cb and page % 20 == 0:
            progress_cb(page, max_page, added_total)
        time.sleep(0.5)

    split_and_save_index()

    logger.info(f"🎉 تم زحف مجموع الفتاوى: {added_total} فتوى جديدة")
    return added_total

def _with_index_lock(fn, *args, **kwargs):
    if not INDEX_BUILD_LOCK.acquire(blocking=False):
        raise RuntimeError("هناك عملية بناء أخرى للفهرس قيد التنفيذ الآن. انتظر حتى تنتهي ثم أعد المحاولة.")
    try:
        return fn(*args, **kwargs)
    finally:
        INDEX_BUILD_LOCK.release()

def download_and_build_local_index() -> int:
    return _with_index_lock(_download_and_build_impl)

def crawl_majmou_fatawa(progress_cb=None) -> int:
    return _with_index_lock(_crawl_majmou_impl, progress_cb)

def normalize_arabic(text: str) -> str:
    """تطبيع النص العربي لتحسين دقة المطابقة: إزالة التشكيل، توحيد الألف والهمزات والتاء المربوطة."""
    if not text:
        return ""
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)  # إزالة التشكيل
    text = re.sub(r"[إأآا]", "ا", text)
    text = re.sub(r"ى", "ي", text)
    text = re.sub(r"ة", "ه", text)
    text = re.sub(r"ؤ", "و", text)
    text = re.sub(r"ئ", "ي", text)
    text = re.sub(r"ـ+", "", text)  # التطويل
    text = re.sub(r"[^\w\s]", " ", text)  # إزالة علامات الترقيم
    text = re.sub(r"\s+", " ", text).strip()
    # إهمال "ال" التعريف من بداية كل كلمة (زنا/الزنا تصبحان نفس الشكل)
    words = text.split()
    words = [w[2:] if w.startswith("ال") and len(w) > 4 else w for w in words]
    text = " ".join(words)
    return text

def strip_ruling_prefix(text: str) -> str:
    """إزالة عبارة 'ما حكم' أو 'حكم' من بداية السؤال قبل البحث، ليتم البحث بالموضوع فقط."""
    t = text.strip()
    t = re.sub(r"^(ما\s+حكم|حكم)\s+", "", t)
    return t.strip() or text.strip()

def get_local_candidates(query: str, min_score: int = 75) -> List[Dict[str, str]]:
    """
    يعيد كل الفتاوى التي تتجاوز عتبة التشابه النصي الأدنى — بلا تحديد عدد ثابت،
    فقد تكون النتيجة أقل من ذلك أو أكثر حسب عدد الفتاوى القريبة فعليًا من السؤال.
    تُستخدم هذه القائمة لاحقًا كمُدخل لـ DeepSeek ليختار الأدق دلاليًا بينها.
    """
    if not _local_index:
        return []

    q_norm = normalize_arabic(strip_ruling_prefix(query))
    scored = []

    for item in _local_index:
        q_field = normalize_arabic(item.get("question", ""))
        t_field = normalize_arabic(item.get("title", ""))

        if HAS_RAPIDFUZZ:
            score_q = fuzz.token_set_ratio(q_norm, q_field) if q_field else 0
            score_t = fuzz.token_set_ratio(q_norm, t_field) if t_field else 0
            score = max(score_q, score_t)
        else:
            haystack = f"{t_field} {q_field}"
            q_words = set(q_norm.split())
            h_words = set(haystack.split())
            score = (len(q_words & h_words) / max(len(q_words), 1)) * 100

        if score >= min_score:
            scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for score, item in scored]


def _build_kimi_prompt(query: str, candidates: List[Dict[str, str]], extra_chars: int) -> str:
    lines = []
    for i, c in enumerate(candidates):
        title = c.get("title", "")
        line = f"{i+1}. {title}"
        if extra_chars > 0:
            snippet = (c.get("question") or "")[:extra_chars]
            if snippet:
                line += f" — {snippet}"
        lines.append(line)
    block = "\n".join(lines)
    return (
        f"سؤال المستخدم: {query}\n\n"
        f"قائمة عناوين فتاوى مرشحة:\n{block}\n\n"
        "اختر العنوان الوحيد الأدق لسؤال المستخدم من القائمة أعلاه، وأرسل لي هذا العنوان "
        "كما هو مكتوب تمامًا بلا أي إضافة. إن لم يطابق أي عنوان السؤال فعليًا، أرسل فقط: لا يوجد"
    )

def ai_pick_fatwa_kimi(query: str, candidates: List[Dict[str, str]]) -> Optional[Dict[str, str]]:
    """
    يرسل السؤال + عناوين الفتاوى المرشحة (مع أكبر عدد ممكن من أحرف السؤال الإضافية
    طالما يبقى الطلب ضمن حد آمن لطول رابط GET) إلى Kimi، ليختار العنوان الأدق دلاليًا.
    """
    if not candidates:
        return None

    MAX_TOTAL = 6000  # حد آمن لطول رابط GET الكلي
    OVERHEAD = 350     # هامش لرابط الـ API + معامل model + ترميز URL التقريبي

    chosen_candidates = candidates
    chosen_prompt = None
    for extra_chars in (120, 80, 50, 25, 0):
        prompt = _build_kimi_prompt(query, chosen_candidates, extra_chars)
        if OVERHEAD + len(prompt) <= MAX_TOTAL:
            chosen_prompt = prompt
            break

    if chosen_prompt is None:
        # حتى العناوين وحدها (بلا أي أحرف إضافية) أطول من الحد المسموح
        # → نقتصر تدريجيًا على أقل عدد من العناوين يضمن نجاح الطلب دائمًا
        trimmed = list(candidates)
        while trimmed:
            prompt = _build_kimi_prompt(query, trimmed, 0)
            if OVERHEAD + len(prompt) <= MAX_TOTAL:
                chosen_prompt = prompt
                chosen_candidates = trimmed
                break
            trimmed = trimmed[:-1]
        if chosen_prompt is None:
            logger.warning("تعذر بناء طلب Kimi ضمن حد الطول المسموح حتى بعنوان واحد")
            return None

    endpoint = "https://kimi-api-hoogai.vercel.app/api"
    params = {"prompt": chosen_prompt, "model": "kimi"}

    try:
        r = requests.get(endpoint, params=params, timeout=30)
        r.raise_for_status()
        try:
            data = r.json()
            reply = data.get("answer") or data.get("response") or data.get("result") or data.get("message") or str(data)
        except ValueError:
            reply = r.text
        reply = clean_text(reply)
    except Exception as e:
        logger.warning(f"Kimi فشل: {e}")
        return None

    if not reply or "لا يوجد" in reply:
        logger.info(f"🤖 Kimi: لا يوجد تطابق فعلي بين المرشحين (رد: {reply[:100]})")
        return None

    # مطابقة العنوان الذي اختاره Kimi مع قائمة المرشحين المُرسَلة تحديدًا (وليس الفهرس كاملًا)
    reply_norm = normalize_arabic(reply)
    best_item = None
    best_score = 0
    for c in chosen_candidates:
        c_title_norm = normalize_arabic(c.get("title", ""))
        score = fuzz.token_set_ratio(reply_norm, c_title_norm) if HAS_RAPIDFUZZ else (
            100 if reply_norm == c_title_norm else 0
        )
        if score > best_score:
            best_score = score
            best_item = c

    if (not best_item or best_score < 80) and len(reply_norm) >= 10:
        # رد مقطوع (يحدث أحيانًا): نقبله إن كان بداية عنوان مرشح واحد فقط
        prefixed = [c for c in chosen_candidates if normalize_arabic(c.get("title", "")).startswith(reply_norm)]
        if len(prefixed) == 1:
            best_item, best_score = prefixed[0], 100

    if best_item and best_score >= 80:
        logger.info(f"🤖 Kimi اختار: {best_item.get('title')} (تطابق {best_score:.0f}%)")
        return best_item

    logger.info(f"رد Kimi ({reply[:60]}) لم يُطابَق أي عنوان من المرشحين المُرسَلين")
    return None

_gpt_client = None

def _get_gpt_client():
    """يُنشئ عميل OpenAI مرة واحدة موجّهًا إلى خدمة gpt-api-hoogai (صيغة OpenAI API الرسمية)."""
    global _gpt_client
    if _gpt_client is None:
        _gpt_client = OpenAI(
            base_url=GPT_BASE_URL,
            api_key=GPT_API_KEY or "not-needed",  # المكتبة تشترط قيمة غير فارغة حتى لو الخدمة لا تتطلب مفتاحًا
            timeout=30,
            max_retries=1,
        )
    return _gpt_client

def ai_search_binbaz_title(query: str) -> Optional[str]:
    """
    يرسل السؤال إلى GPT عبر مكتبة openai (chat.completions) على خدمة gpt-api-hoogai.vercel.app
    ليبحث عن فتوى الشيخ ابن باز المناسبة ويعيد عنوانها فقط. يعيد العنوان النصي أو None.
    """
    if not HAS_OPENAI:
        logger.warning("GPT-search: مكتبة openai غير مثبتة (pip install openai) — تخطي GPT")
        return None

    prompt = (
        f"ابحث عن فتوى الشيخ ابن باز التي تجيب على هذا السؤال: {query}\n"
        "أرسل لي فقط عنوان الفتوى كما هو مكتوب، بلا أي شرح أو نص إضافي. "
        "إن لم تجد فتوى مطابقة فعليًا، أرسل فقط: لا يوجد"
    )
    try:
        resp = _get_gpt_client().chat.completions.create(
            model=GPT_MODEL,
            messages=[
                {"role": "system", "content": "أنت مساعد بحث دقيق عن فتاوى الشيخ ابن باز، تجيب بعنوان الفتوى فقط بلا أي إضافة."},
                {"role": "user", "content": prompt},
            ],
        )
        reply = clean_text(resp.choices[0].message.content)
    except Exception as e:
        logger.warning(f"GPT-search فشل ({type(e).__name__}): {e}")
        return None

    if not reply or "لا يوجد" in reply:
        logger.info(f"🔎 GPT-search: لم يجد فتوى مطابقة (رد: {(reply or '')[:100]})")
        return None

    logger.info(f"🔎 GPT-search أعاد العنوان: {reply}")
    return reply

def ai_search_binbaz_title_deepseek(query: str) -> Optional[str]:
    """
    الاحتياطي الأول (بين GPT-search والفلتر النصي): يرسل السؤال لواجهة DeepSeek
    (عبر POST، بتفعيل التفكير والبحث) ليبحث عن فتوى الشيخ ابن باز المناسبة
    ويعيد عنوانها فقط. يعيد العنوان النصي أو None.
    """
    prompt = (
        f"ابحث عن فتوى الشيخ ابن باز التي تجيب على هذا السؤال: {query}\n"
        "أرسل لي فقط عنوان الفتوى كما هو مكتوب، بلا أي شرح أو نص إضافي. "
        "إن لم تجد فتوى مطابقة فعليًا، أرسل فقط: لا يوجد"
    )
    endpoint = "https://deepseek-api-hoogai.vercel.app/api"
    payload = {
        "model": "expert",
        "system_prompt": "أنت مساعد بحث دقيق عن فتاوى الشيخ ابن باز، تجيب بعنوان الفتوى فقط بلا أي إضافة.",
        "prompt": prompt,
        "thinking_enabled": True,
        "search_enabled": True,
    }

    try:
        r = requests.post(endpoint, json=payload, timeout=45)
        r.raise_for_status()
        try:
            data = r.json()
            reply = data.get("answer") or data.get("response") or data.get("result") or data.get("message") or str(data)
        except ValueError:
            reply = r.text
        reply = clean_text(reply)
    except Exception as e:
        logger.warning(f"DeepSeek-search فشل: {e}")
        return None

    if not reply or "لا يوجد" in reply:
        logger.info(f"🔎 DeepSeek-search: لم يجد فتوى مطابقة (رد: {reply[:100]})")
        return None

    logger.info(f"🔎 DeepSeek-search أعاد العنوان: {reply}")
    return reply

def match_title_in_index(ai_title: str, min_score: int = 80) -> Optional[Dict[str, str]]:
    """يبحث عن العنوان الذي أعاده الذكاء الاصطناعي داخل الفهرس المحلي بمطابقة تقريبية."""
    if not _local_index or not ai_title:
        return None

    t_norm = normalize_arabic(ai_title)
    best_item = None
    best_score = 0

    for item in _local_index:
        item_title = normalize_arabic(item.get("title", ""))
        if not item_title:
            continue
        score = fuzz.token_set_ratio(t_norm, item_title) if HAS_RAPIDFUZZ else (
            100 if t_norm == item_title else 0
        )
        if score > best_score:
            best_score = score
            best_item = item

    if best_item and best_score >= min_score:
        logger.info(f"✅ تطابق العنوان في الفهرس بنسبة {best_score:.0f}% — {best_item.get('url')}")
        return best_item

    logger.info(f"لم يُطابَق العنوان المُرجَع ({ai_title[:60]}) بأي فتوى في الفهرس (أفضل نسبة {best_score:.0f}%)")
    return None

def search_local_index_via_candidates(query: str) -> Optional[Dict[str, str]]:
    """
    الطريقة الاحتياطية الثانية (الأخيرة محليًا): تصفية نصية لكل الفتاوى القريبة
    من السؤال (بلا عدد ثابت)، ثم Kimi العادي يختار الأدق دلاليًا من بين عناوين هذه القائمة.
    """
    candidates = get_local_candidates(query, min_score=75)
    if not candidates:
        logger.info("الفهرس المحلي (احتياطي): لا يوجد أي مرشح قريب")
        return None

    chosen = ai_pick_fatwa_kimi(query, candidates)
    if chosen:
        return chosen

    logger.info("لم يُحسم تطابق واضح عبر Kimi (احتياطي) بين المرشحين المحليين")
    return None

def search_local_index(query: str) -> Optional[Dict[str, str]]:
    """
    ترتيب المحاولة:
    1) GPT-search يبحث بنفسه عن الفتوى ويعيد عنوانها.
    2) DeepSeek-search (احتياطي أول) — نفس الفكرة، مصدر مختلف.
    3) تصفية نصية + اختيار Kimi العادي من قائمة مرشحين (احتياطي ثانٍ وأخير محليًا).
    """
    ai_title = ai_search_binbaz_title(query)
    if ai_title:
        matched = match_title_in_index(ai_title)
        if matched:
            return matched
        logger.info("عنوان GPT-search لم يُطابَق أي فتوى في الفهرس — الانتقال لـ DeepSeek-search")
    else:
        logger.info("GPT-search لم يُرجع عنوانًا — الانتقال لـ DeepSeek-search")

    ai_title_ds = ai_search_binbaz_title_deepseek(query)
    if ai_title_ds:
        matched_ds = match_title_in_index(ai_title_ds)
        if matched_ds:
            return matched_ds
        logger.info("عنوان DeepSeek-search لم يُطابَق أي فتوى في الفهرس — الانتقال للطريقة الاحتياطية")
    else:
        logger.info("DeepSeek-search لم يُرجع عنوانًا — الانتقال للطريقة الاحتياطية")

    fallback_result = search_local_index_via_candidates(query)
    if fallback_result:
        return fallback_result

    logger.info("فشلت الطرق المحلية الثلاث (GPT-search وDeepSeek-search والاحتياطية) — سيتم البحث عبر الإنترنت")
    return None

# ========== البحث عبر Brave Search API (المصدر الأساسي — رسمي ومضمون) ==========
def search_binbaz_brave(query: str) -> Optional[str]:
    """
    يبحث عبر Brave Search API الرسمي.
    يجب ضبط متغير البيئة BRAVE_API_KEY.
    الخطة المجانية: ~2000 استعلام شهريًا.
    """
    if not BRAVE_API_KEY:
        logger.warning("BRAVE_API_KEY غير مضبوط — تخطي البحث عبر Brave")
        return None

    search_term = f"{query} site:binbaz.org.sa"
    endpoint = "https://api.search.brave.com/res/v1/web/search"
    headers = {
        "Accept": "application/json",
        "X-Subscription-Token": BRAVE_API_KEY,
    }
    params = {"q": search_term, "count": 5}

    try:
        logger.info(f"🔍 Brave: {search_term}")
        r = requests.get(endpoint, headers=headers, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        logger.warning(f"Brave search failed: {e}")
        return None

    results = (data.get("web", {}) or {}).get("results", [])
    for item in results:
        url = item.get("url", "")
        if "binbaz.org.sa" in url:
            logger.info(f"Brave found: {url}")
            return url

    logger.info("Brave: لا توجد نتائج من binbaz.org.sa لهذا الاستعلام")
    return None

# ========== البحث عبر SearXNG (احتياطي إذا فشل Brave أو انتهت حصته) ==========
def search_binbaz_searxng(query: str) -> Optional[str]:
    """
    يبحث عبر سيرفر SearXNG ذاتي الاستضافة (JSON API).
    يجب ضبط متغير البيئة SEARXNG_URL على رابط السيرفر، مثال:
    SEARXNG_URL=https://your-searxng-instance.onrender.com
    """
    if not SEARXNG_URL:
        logger.warning("SEARXNG_URL غير مضبوط — تخطي البحث عبر SearXNG")
        return None

    search_term = f"{query} site:binbaz.org.sa"
    endpoint = f"{SEARXNG_URL}/search"
    params = {
        "q": search_term,
        "format": "json",
        "language": "ar",
        "categories": "general",
    }

    try:
        logger.info(f"🔍 SearXNG: {search_term}")
        r = session.get(endpoint, params=params, timeout=15)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        logger.warning(f"SearXNG failed: {e}")
        return None

    results = data.get("results", [])
    for item in results:
        url = item.get("url", "")
        if "binbaz.org.sa" in url:
            logger.info(f"SearXNG found: {url}")
            return url

    logger.info("SearXNG: لا توجد نتائج من binbaz.org.sa لهذا الاستعلام")
    return None

# ========== البحث الاحتياطي (DuckDuckGo + Bing) — يُستخدم فقط إذا فشل SearXNG ==========
def search_binbaz_fallback(query: str) -> Optional[str]:
    try:
        search_term = f"{query} ابن باز"
        ddg_url = f"https://html.duckduckgo.com/html/?q={quote(search_term)}"
        logger.info(f"🔍 DuckDuckGo (احتياطي): {ddg_url}")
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
        logger.info(f"🔍 Bing (احتياطي): {bing_url}")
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

def search_binbaz_online(query: str) -> Optional[str]:
    """
    يُستخدم فقط عند عدم وجود تطابق في الفهرس المحلي (فتوى جديدة لم تُفهرَس بعد).
    ترتيب المحاولة: Brave → SearXNG → كشط احتياطي أخير.
    """
    url = search_binbaz_brave(query)
    if url:
        return url
    url = search_binbaz_searxng(query)
    if url:
        return url
    return search_binbaz_fallback(query)

def find_fatwa(query: str) -> Optional[Dict[str, Optional[str]]]:
    # 1) البحث المحلي أولًا (GPT-search ← DeepSeek-search ← فلتر+Kimi) — الجواب جاهز غالبًا
    local_hit = search_local_index(query)
    if local_hit:
        if (local_hit.get("answer") or "").strip():
            details = {
                "title": local_hit.get("title"),
                "answer": local_hit.get("answer"),
                "audio": local_hit.get("audio"),
                "url": local_hit.get("url"),
            }
            return details
        # تطابق محلي بلا جواب مُخزَّن (فتاوى مجموع الفتاوى المزحوفة حديثًا) → نجلب صفحته مباشرة
        elif local_hit.get("url"):
            try:
                details = extract_fatwa_details(local_hit["url"])
                if details and (details.get("title") or details.get("answer")):
                    return details
            except Exception as e:
                logger.warning(f"فشل جلب صفحة التطابق المحلي: {e}")

    # 2) لم يوجد تطابق محلي كافٍ → نبحث عبر الإنترنت (Brave/SearXNG/كشط احتياطي)
    for attempt_num in range(1, 4):
        logger.info(f"🔍 البحث عن: {query} (محاولة {attempt_num}/3)")
        url = search_binbaz_online(query)
        if not url:
            if attempt_num < 3:
                time.sleep(2)  # انتظار 2 ثانية قبل إعادة المحاولة
            continue
        logger.info(f"Extracting from: {url}")
        try:
            details = extract_fatwa_details(url)
            if details and (details.get("title") or details.get("answer")):
                return details
        except Exception as e:
            logger.warning(f"Extraction error: {e}")
        if attempt_num < 3:
            time.sleep(2)

    return None

def get_cached_fatwa(query: str):
    return find_fatwa(query)

async def notify_admins(bot, text: str):
    """يرسل رسالة لكل المشرفين المسجّلين في ملف البيانات."""
    data = load_data()
    admins = set(map(int, data.get("admins", [])))
    admins.add(OWNER_ID)
    admins.add(PROTECTED_ADMIN_ID)
    for admin_id in admins:
        try:
            await bot.send_message(chat_id=admin_id, text=text)
        except Exception as e:
            logger.warning(f"تعذر إشعار المشرف {admin_id}: {e}")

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

    too_vague = ["حكم", "ما حكم", "ماحكم", "ما الحكم"]
    if normalize_arabic(text) in [normalize_arabic(v) for v in too_vague]:
        await update.message.reply_text("سؤالك غير مكتمل. اكتب حكم ماذا بالتحديد؟")
        return

    await send_fatwa_flow(chat.id, context, text, update.message.message_id)

# ========== حدث إضافة البوت كمشرف ==========
async def on_my_chat_member(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    new_status = update.my_chat_member.new_chat_member.status
    if new_status in ("administrator", "creator"):
        add_chat(chat.id, chat.type, chat.title, chat.username)
        logger.info(f"تم تسجيل {chat.type}: {chat.title} ({chat.id})")

# ========== أوامر المشرفين ==========
@admin_only
async def upload_fatwas_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global _awaiting_upload_signal, _last_upload_activity
    context.user_data["awaiting_json"] = False  # منع التداخل مع /updatefile
    context.user_data["awaiting_fatwas_json"] = True
    context.user_data["fatwas_upload_buffer"] = []
    _awaiting_upload_signal = True
    _last_upload_activity = time.time()
    await update.message.reply_text(
        "📤 أرسل الآن ملفي الفهرس واحدًا تلو الآخر (fatwas_index_1.json.gz ثم fatwas_index_2.json.gz كما أرسلهما لك البوت).\n"
        "يُقبل أيضًا ملف .json عادي بشرط ألا يتجاوز 20 ميغا (حد تيليغرام لاستقبال الملفات في البوتات).\n"
        "بعد إرسال الملفين اكتب /finish_upload_fatwas لاعتمادهما."
    )

@admin_only
async def finish_upload_fatwas(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global _local_index, _awaiting_upload_signal
    if not context.user_data.get("awaiting_fatwas_json"):
        await update.message.reply_text("لا يوجد رفع قيد الانتظار. ابدأ بـ /upload_fatwas_db أولًا.")
        return
    buffer = context.user_data.get("fatwas_upload_buffer") or []
    if not buffer:
        await update.message.reply_text("لم يصلني أي ملف بعد. أرسل ملفات الفهرس أولًا ثم أعد هذا الأمر.")
        return
    if INDEX_BUILD_LOCK.locked():
        await update.message.reply_text("⚠️ هناك عملية بناء للفهرس قيد التنفيذ الآن. انتظر حتى تنتهي ثم أعد /finish_upload_fatwas.")
        return

    # استبعاد التكرار (لو أُرسل جزء مرتين مثلًا)
    seen = set()
    merged = []
    for item in buffer:
        key = _dedup_key(item)
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)

    _local_index = merged
    await asyncio.to_thread(split_and_save_index)
    context.user_data["awaiting_fatwas_json"] = False
    context.user_data["fatwas_upload_buffer"] = []
    _awaiting_upload_signal = False
    await update.message.reply_text(
        f"✅ اكتمل رفع الفهرس. عدد الفتاوى: {len(_local_index)} — محفوظة في {len(_discover_fatwas_parts())} ملفين مضغوطين."
    )

@admin_only
async def export_fatwas_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not _local_index:
        await update.message.reply_text("⚠️ لا يوجد فهرس محلي حاليًا لتصديره.")
        return
    await asyncio.to_thread(split_and_save_index)  # ضمان أن الملفات على القرص مطابقة لما في الذاكرة
    parts = _discover_fatwas_parts()
    await update.message.reply_text(f"⏳ جارٍ إرسال ملفات الفهرس ({len(parts)} ملف، {len(_local_index)} فتوى إجمالًا)...")
    try:
        for part_path in parts:
            size_mb = os.path.getsize(part_path) / 1024 / 1024
            with open(part_path, "rb") as f:
                await update.message.reply_document(
                    document=f, filename=os.path.basename(part_path), caption=f"{size_mb:.1f} ميغا"
                )
        await update.message.reply_text(
            "هذان ملفا الفهرس الحالي (مضغوطان، وكل منهما أقل من 20 ميغا). لجعلهما دائمين (لا يُفقدان عند إعادة النشر):\n"
            "١) نزّل الملفين\n"
            "٢) ضعهما في نفس مجلد bot.py داخل مستودعك على GitHub\n"
            "٣) ادفعهما وأعد النشر\n"
            "ولإعادتهما للبوت لاحقًا: /upload_fatwas_db ثم أرسل الملفين ثم /finish_upload_fatwas."
        )
    except Exception as e:
        await update.message.reply_text(f"❌ فشل إرسال الملفات: {e}")

@admin_only
async def update_fatwas_db(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # تأكيد وجود ملفات الفهرس قبل البدء (ينشئ ملفين فارغين إن لم يكونا موجودين)
    if not index_files_exist():
        load_local_index()

    starter_id = update.effective_user.id
    msg = await update.message.reply_text("⏳ جارٍ تحميل قاعدة بيانات الفتاوى من المصدر... قد يستغرق دقيقة أو أكثر.")
    try:
        count = await asyncio.to_thread(download_and_build_local_index)
        success_text = f"✅ نجح سحب قاعدة بيانات الفتاوى.\nعدد الفتاوى الكلي في الفهرس الآن: {count}"
        await msg.edit_text(success_text)
        # إشعار بقية المشرفين أيضًا (بخلاف من أرسل الأمر، فهو يرى الرسالة مباشرة أعلاه)
        data = load_data()
        admins = set(map(int, data.get("admins", []))) | {OWNER_ID, PROTECTED_ADMIN_ID}
        admins.discard(starter_id)
        for admin_id in admins:
            try:
                await context.bot.send_message(chat_id=admin_id, text=f"ℹ️ {success_text}")
            except Exception as e:
                logger.warning(f"تعذر إشعار المشرف {admin_id}: {e}")
    except Exception as e:
        fail_text = f"❌ فشل سحب قاعدة بيانات الفتاوى.\nالسبب: {e}"
        await msg.edit_text(fail_text)
        await notify_admins(context.bot, f"⚠️ {fail_text}\n(حاول /update_fatwas_db مرة أخرى)")

@admin_only
async def update_majmou_fatawa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # تأكيد وجود ملفات الفهرس قبل البدء (ينشئ ملفين فارغين إن لم يكونا موجودين)
    if not index_files_exist():
        load_local_index()

    starter_id = update.effective_user.id
    msg = await update.message.reply_text(
        "⏳ جارٍ زحف قسم 'مجموع الفتاوى' مباشرة من الموقع...\n"
        "هذا يأخذ وقتًا أطول (قد يصل لعدة دقائق) لأنه يزحف صفحة تلو الأخرى من binbaz.org.sa."
    )
    try:
        added = await asyncio.to_thread(crawl_majmou_fatawa)
        success_text = f"✅ نجح زحف قسم مجموع الفتاوى.\nفتاوى جديدة أُضيفت: {added}\nإجمالي الفهرس الآن: {len(_local_index)}"
        await msg.edit_text(success_text)
        data = load_data()
        admins = set(map(int, data.get("admins", []))) | {OWNER_ID, PROTECTED_ADMIN_ID}
        admins.discard(starter_id)
        for admin_id in admins:
            try:
                await context.bot.send_message(chat_id=admin_id, text=f"ℹ️ {success_text}")
            except Exception as e:
                logger.warning(f"تعذر إشعار المشرف {admin_id}: {e}")
    except Exception as e:
        fail_text = f"❌ فشل زحف قسم مجموع الفتاوى.\nالسبب: {e}"
        await msg.edit_text(fail_text)
        await notify_admins(context.bot, f"⚠️ {fail_text}\n(حاول /update_majmou_fatawa مرة أخرى)")

@admin_only
async def fatwas_db_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    count = len(_local_index)
    if count:
        with_answer = sum(1 for it in _local_index if (it.get("answer") or "").strip())
        text = (
            f"📂 الفهرس المحلي محمّل حاليًا: {count} فتوى.\n"
            f"• بجواب كامل: {with_answer}\n"
            f"• بعنوان وسؤال فقط (يُجلب جوابها من الموقع عند الحاجة): {count - with_answer}"
        )
        if INDEX_BUILD_LOCK.locked():
            text += "\n⏳ عملية بناء للفهرس جارية الآن، وقد يتغير العدد."
        await update.message.reply_text(text)
    else:
        await update.message.reply_text("⚠️ لا يوجد فهرس محلي محمّل. استخدم /update_fatwas_db لبنائه.")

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
/broadcast <نص> - إرسال للجميع بعد معاينة (يدعم الروابط والاقتباس)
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

📚 قاعدة بيانات الفتاوى
/update_fatwas_db - تحميل/تحديث الفهرس من GitHub (نور على الدرب + الدروس + الجامع الكبير)
/update_majmou_fatawa - زحف قسم "مجموع الفتاوى" مباشرة من الموقع (أبطأ، لكنه يكمّل الفهرس)
/fatwas_db_status - عرض حالة الفهرس المحلي الحالي
/export_fatwas_db - تصدير الفهرس الحالي كملفات (لرفعها للمستودع فيصبح دائمًا)
/upload_fatwas_db - بدء رفع ملفات فهرس الفتاوى (أرسل الملفات واحدًا تلو الآخر)
/finish_upload_fatwas - اعتماد الملفات التي أُرسلت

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
    context.user_data["awaiting_fatwas_json"] = False  # منع التداخل مع /upload_fatwas_db
    context.user_data["awaiting_json"] = True

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global _last_upload_activity
    if not update.effective_user or not is_admin(update.effective_user.id):
        return

    # حالة: استقبال جزء من ملفات فهرس الفتاوى (يُجمَّع حتى يرسل المشرف /finish_upload_fatwas)
    if context.user_data.get("awaiting_fatwas_json"):
        doc = update.message.document
        fname = (doc.file_name or "").lower() if doc else ""
        if not doc or not (fname.endswith(".json") or fname.endswith(".json.gz") or fname.endswith(".gz")):
            await update.message.reply_text("الملف غير صحيح. أرسل ملف الفهرس بصيغة .json.gz (أو .json).")
            return
        temp_path = f"uploaded_fatwas_part_{doc.file_unique_id}.tmp"
        try:
            new_file = await doc.get_file()
            await new_file.download_to_drive(temp_path)
            part_data = _read_json_file(temp_path)  # يدعم المضغوط والعادي تلقائيًا
            if not isinstance(part_data, list) or any(not isinstance(x, dict) for x in part_data):
                raise ValueError("هذا ليس ملف فهرس فتاوى (يجب أن يكون قائمة فتاوى).")
            buffer = context.user_data.setdefault("fatwas_upload_buffer", [])
            buffer.extend(part_data)
            _last_upload_activity = time.time()
            await update.message.reply_text(
                f"✅ استُلم هذا الملف ({len(part_data)} فتوى). المجموع حتى الآن: {len(buffer)}.\n"
                "أرسل الملف الثاني، أو اكتب /finish_upload_fatwas لاعتماد كل ما وصل."
            )
        except Exception as e:
            await update.message.reply_text(f"فشل في معالجة هذا الملف: {e}")
        finally:
            try:
                os.remove(temp_path)
            except OSError:
                pass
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

_BROADCAST_CMD_RE = re.compile(r"^/broadcast(?:@\w+)?\s*", re.IGNORECASE)
_MD_LINK_RE = re.compile(r'\[([^\]\n]+)\]\((https?://[^\s)"<>]+)\)')

def _broadcast_payload(message):
    """
    يجهّز رسالة الإرسال للجميع. يعيد (html_text, plain_text).
    يدعم:
    • التنسيق الذي يضعه المشرف بنفسه في تيليغرام (رابط مخفي خلف نص، اقتباس، عريض، مائل ...) لأنه يُقرأ من كيانات الرسالة.
    • الكتابة السريعة: [النص](الرابط) لرابط خلف نص، وسطر يبدأ بعلامة > لاقتباس (الأسطر المتتالية تُدمج في اقتباس واحد).
    • الروابط الصريحة https://... تتحول إلى روابط تلقائيًا من تيليغرام.
    """
    raw = message.text or ""
    plain_text = _BROADCAST_CMD_RE.sub("", raw, count=1).strip()
    try:
        html_text = message.text_html  # يحوّل كيانات الرسالة إلى HTML مع تهريب الرموز الخاصة
    except Exception:
        html_text = html_lib.escape(raw)
    html_text = _BROADCAST_CMD_RE.sub("", html_text, count=1).strip()

    # [نص](رابط) → <a href="رابط">نص</a>
    html_text = _MD_LINK_RE.sub(lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>', html_text)

    # أسطر الاقتباس: "> نص" (بعد التهريب تصبح &gt;)
    out_lines = []
    quote_buf = []
    def flush_quote():
        if quote_buf:
            out_lines.append("<blockquote>" + "\n".join(quote_buf) + "</blockquote>")
            quote_buf.clear()
    for line in html_text.split("\n"):
        m = re.match(r"^\s*&gt;\s?(.*)$", line)
        if m:
            quote_buf.append(m.group(1))
        else:
            flush_quote()
            out_lines.append(line)
    flush_quote()
    html_text = "\n".join(out_lines)
    return html_text, plain_text

async def _broadcast_send_one(bot, uid, html_text, plain_text, state):
    """يرسل بتنسيق HTML؛ لو رفضه تيليغرام (وسوم غير صالحة) يتحول لنص عادي لكل الباقين."""
    if state["html"]:
        try:
            await bot.send_message(chat_id=uid, text=html_text, parse_mode=ParseMode.HTML)
            return
        except BadRequest as e:
            if "parse entities" not in str(e).lower() and "can't parse" not in str(e).lower():
                raise
            state["html"] = False
            state["fell_back"] = True
            logger.warning(f"تنسيق HTML مرفوض، التحويل إلى نص عادي: {e}")
    await bot.send_message(chat_id=uid, text=plain_text)

BROADCAST_PENDING_TTL = 15 * 60  # صلاحية المعاينة: 15 دقيقة

def _broadcast_markup(token: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ إرسال", callback_data=f"bc_send:{token}"),
        InlineKeyboardButton("❌ إلغاء", callback_data=f"bc_cancel:{token}"),
    ]])

@admin_only
async def broadcast(update, context):
    """الخطوة 1: يعرض معاينة الرسالة كما سيراها المستخدمون، مع زرَّي إرسال وإلغاء. لا يُرسَل شيء قبل الضغط على إرسال."""
    html_text, plain_text = _broadcast_payload(update.message)
    if not plain_text:
        return await update.message.reply_text(
            "استخدم: /broadcast النص\n\n"
            "• رابط خلف كلمة: [اضغط هنا](https://example.com)\n"
            "• اقتباس: ابدأ السطر بعلامة >\n"
            "• أو نسّق الرسالة بنفسك في تيليغرام (رابط، اقتباس، عريض) وسيُرسَل كما هو.\n\n"
            "ستظهر لك معاينة قبل الإرسال."
        )

    visible_len = len(html_lib.unescape(re.sub(r"<[^>]+>", "", html_text)))
    if visible_len > 4096:
        return await update.message.reply_text(
            f"⚠️ الرسالة طويلة ({visible_len} حرفًا) والحد الأقصى في تيليغرام 4096. اختصرها وأعد المحاولة."
        )

    users = load_data().get("users", [])
    if not users:
        return await update.message.reply_text("لا يوجد مستخدمون مسجلون بعد.")

    # المعاينة نفسها: بنفس طريقة الإرسال الفعلية (HTML، وإن رُفض فنص عادي)
    use_html = True
    try:
        await update.message.reply_text(html_text, parse_mode=ParseMode.HTML)
    except BadRequest as e:
        if "parse entities" not in str(e).lower() and "can't parse" not in str(e).lower():
            return await update.message.reply_text(f"❌ تعذّر عرض المعاينة: {e}")
        use_html = False
        await update.message.reply_text(plain_text)

    token = str(update.message.message_id)
    context.user_data["pending_broadcast"] = {
        "token": token, "html": html_text, "plain": plain_text, "use_html": use_html, "ts": time.time(),
    }
    note = f"👆 هذه معاينة الرسالة. ستُرسل إلى {len(users)} مستخدم."
    if not use_html:
        note += "\n⚠️ التنسيق غير صالح (وسوم خاطئة)، لذلك ستُرسل كنص عادي بلا روابط مخفية أو اقتباس."
    note += "\nاضغط إرسال للتأكيد أو إلغاء."
    await update.message.reply_text(note, reply_markup=_broadcast_markup(token))

async def _run_broadcast(bot, pending: dict, progress_cb=None) -> str:
    """الخطوة 2: الإرسال الفعلي لكل المستخدمين. يعيد نص التقرير النهائي."""
    users = list(load_data().get("users", []))
    state = {"html": bool(pending["use_html"]), "fell_back": False}
    html_text, plain_text = pending["html"], pending["plain"]
    sent = blocked = failed = 0
    for i, uid in enumerate(users, start=1):
        try:
            await _broadcast_send_one(bot, uid, html_text, plain_text, state)
            sent += 1
        except RetryAfter as e:
            # حدّ السرعة من تيليغرام: ننتظر ثم نعيد المحاولة مرة واحدة
            await asyncio.sleep(float(e.retry_after) + 1)
            try:
                await _broadcast_send_one(bot, uid, html_text, plain_text, state)
                sent += 1
            except Exception as e2:
                failed += 1
                logger.warning(f"فشل إرسال إلى {uid} بعد إعادة المحاولة: {e2}")
        except Forbidden:
            blocked += 1  # المستخدم أوقف البوت أو حظره
        except Exception as e:
            failed += 1
            logger.warning(f"فشل إرسال إلى {uid}: {e}")
        await asyncio.sleep(0.05)
        if progress_cb and i % 100 == 0:
            try:
                await progress_cb(f"⏳ تم التعامل مع {i} من {len(users)}...")
            except Exception:
                pass

    msg = f"✅ تم الإرسال إلى {sent} مستخدم."
    if blocked:
        msg += f"\n🚫 أوقفوا البوت أو حظروه: {blocked}"
    if failed:
        msg += f"\n⚠️ فشل لأسباب أخرى: {failed} (التفاصيل في السجل)"
    if state["fell_back"]:
        msg += "\nℹ️ تعذّر قراءة التنسيق (وسوم غير صالحة)، فأُرسلت الرسالة كنص عادي بلا روابط مخفية أو اقتباس."
    return msg

async def broadcast_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """أزرار المعاينة: إرسال / إلغاء."""
    q = update.callback_query
    if not q:
        return
    if not q.from_user or not is_admin(q.from_user.id):
        await q.answer("هذا الزر للمشرفين فقط.", show_alert=True)
        return

    action, _, token = (q.data or "").partition(":")
    pending = context.user_data.get("pending_broadcast")
    if (not pending or pending.get("token") != token
            or time.time() - pending.get("ts", 0) > BROADCAST_PENDING_TTL):
        await q.answer("انتهت صلاحية هذه المعاينة. أعد كتابة /broadcast.", show_alert=True)
        try:
            await q.edit_message_text("⌛ انتهت صلاحية هذه المعاينة.")
        except Exception:
            pass
        return

    if action == "bc_cancel":
        context.user_data.pop("pending_broadcast", None)
        await q.answer("تم الإلغاء")
        await q.edit_message_text("❌ تم إلغاء الإرسال، ولم تُرسل أي رسالة.")
        return

    # إرسال: نحذف الطلب المعلّق أولًا حتى لا يُرسَل مرتين لو ضُغط الزر أكثر من مرة
    context.user_data.pop("pending_broadcast", None)
    await q.answer("بدأ الإرسال...")
    await q.edit_message_text("⏳ جارٍ الإرسال...")

    async def progress(text):
        await q.edit_message_text(text)

    result = await _run_broadcast(context.bot, pending, progress_cb=progress)
    try:
        await q.edit_message_text(result)
    except Exception:
        await context.bot.send_message(chat_id=q.message.chat_id, text=result)

# ====================================================================
# 1. THREADED ASYNC INITIALIZATION ENGINE FOR THE TELEGRAM BOT
# ====================================================================

# علامة عامة: هل استُلم رفع يدوي لفهرس الفتاوى أثناء فترة الانتظار عند الإقلاع؟
_awaiting_upload_signal = False
# وقت آخر نشاط رفع يدوي للفهرس (يُمدِّد مهلة الانتظار طالما المشرف يرسل ملفات)
_last_upload_activity = 0.0

def run_telegram_bot():
    """Initializes and isolates the asynchronous event loop environment for your bot."""
    # Create and force a brand new event loop for this specific background thread
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    # Pre-seed JSON system data structures before launching listeners
    load_data()
    load_local_index()
    
    # Initialize the complete telegram application bundle
    bot_app = ApplicationBuilder().token(BOT_TOKEN).connect_timeout(30).read_timeout(30).build()

    # Link your complete array of production interaction handlers
    bot_app.add_handler(CommandHandler("start", start))
    bot_app.add_handler(MessageHandler(filters.ChatType.CHANNEL & filters.TEXT, channel_message))
    bot_app.add_handler(CommandHandler("admin", admin_commands))
    bot_app.add_handler(CommandHandler("update_fatwas_db", update_fatwas_db))
    bot_app.add_handler(CommandHandler("update_majmou_fatawa", update_majmou_fatawa))
    bot_app.add_handler(CommandHandler("fatwas_db_status", fatwas_db_status))
    bot_app.add_handler(CommandHandler("export_fatwas_db", export_fatwas_db))
    bot_app.add_handler(CommandHandler("upload_fatwas_db", upload_fatwas_db))
    bot_app.add_handler(CommandHandler("finish_upload_fatwas", finish_upload_fatwas))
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
    bot_app.add_handler(CallbackQueryHandler(broadcast_callback, pattern=r"^bc_(send|cancel):"))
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

        # إن لم يكن هناك فهرس فتاوى، ننشئ ملفًا فارغًا وننتظر 10 دقائق:
        # لو رفع أحد المشرفين ملفًا يدويًا (عبر /upload_fatwas_db) خلال هذه المدة،
        # نُلغي التحميل التلقائي. وإلا (بعد 10 دقائق بلا رفع)، نحمّله تلقائيًا كالمعتاد.
        if not _local_index:
            global _awaiting_upload_signal, _last_upload_activity
            _awaiting_upload_signal = True
            _last_upload_activity = time.time()
            await notify_admins(
                app_instance.bot,
                "⚠️ لم يتم العثور على ملفي فهرس الفتاوى (fatwas_index_1.json.gz و fatwas_index_2.json.gz).\n"
                "هل تريد رفعهما جاهزين؟ أرسل /upload_fatwas_db ثم أرسل الملفين واحدًا تلو الآخر ثم /finish_upload_fatwas.\n"
                "إن لم يصل أي نشاط خلال 10 دقائق، سيتم تحميل الفهرس تلقائيًا من المصادر المعتادة."
            )

            async def _wait_then_maybe_auto_rebuild():
                global _awaiting_upload_signal
                check_interval = 15
                max_idle = 600  # 10 دقائق بلا أي نشاط رفع
                while True:
                    await asyncio.sleep(check_interval)
                    if _local_index or not _awaiting_upload_signal:
                        logger.info("تم رفع ملفات الفتاوى يدويًا — إلغاء التحميل التلقائي")
                        return
                    if time.time() - _last_upload_activity >= max_idle:
                        break

                # انتهت المهلة بلا رفع يدوي → التحميل التلقائي كالمعتاد
                _awaiting_upload_signal = False
                if _local_index or INDEX_BUILD_LOCK.locked():
                    logger.info("الفهرس موجود أو هناك بناء يدوي جارٍ — إلغاء التحميل التلقائي لتفادي التكرار")
                    return
                try:
                    count = await asyncio.to_thread(download_and_build_local_index)
                    await notify_admins(app_instance.bot, f"✅ إعادة البناء التلقائي (الجزء السريع): {count} فتوى.")
                except Exception as e:
                    await notify_admins(app_instance.bot, f"❌ فشل إعادة البناء التلقائي (الجزء السريع): {e}")
                    return
                try:
                    added = await asyncio.to_thread(crawl_majmou_fatawa)
                    await notify_admins(
                        app_instance.bot,
                        f"✅ إعادة البناء التلقائي (مجموع الفتاوى): {added} فتوى جديدة.\n"
                        f"إجمالي الفهرس الآن: {len(_local_index)}"
                    )
                except Exception as e:
                    await notify_admins(app_instance.bot, f"❌ فشل زحف مجموع الفتاوى تلقائيًا: {e}")

            asyncio.create_task(_wait_then_maybe_auto_rebuild())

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
