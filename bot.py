import os
import json
import logging
import threading
import time
import random
from datetime import datetime, time as dtime
from zoneinfo import ZoneInfo
from flask import Flask
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatPermissions
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters
from telegram.constants import ParseMode

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

flask_app = Flask(__name__)

@flask_app.route('/')
@flask_app.route('/health')
def health():
    return "BOT RUNNING", 200

def run_flask():
    try:
        port = int(os.environ.get('PORT', 5000))
        flask_app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Flask error: {e}")

BOT_TOKEN = os.environ.get('BOT_TOKEN')
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is not set.")

OWNER_ID = 8471373583
CHANNEL_INVITE_LINK = "https://t.me/+5Z_XCSm-BzE4YTJl"

ADMINS_FILE = "admins.json"
GROUPS_FILE = "groups.json"
APPROVED_FILE = "approved.json"
MUTED_FILE = "muted.json"
BANNED_FILE = "banned.json"

MAX_ADMINS = 25
IST = ZoneInfo("Asia/Kolkata")

def load_json(fp, default):
    if os.path.exists(fp):
        try:
            with open(fp, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Failed to load {fp}: {e}")
    return default

def save_json(fp, data):
    try:
        with open(fp, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.warning(f"Failed to save {fp}: {e}")

admins = load_json(ADMINS_FILE, {})
groups = load_json(GROUPS_FILE, {})
approved_groups = load_json(APPROVED_FILE, {})
muted = load_json(MUTED_FILE, [])
banned = load_json(BANNED_FILE, [])

START_TIME = datetime.now()

# ============ STYLISH FONTS ============
STYLISH = {
    'A': '𝐀', 'B': '𝐁', 'C': '𝐂', 'D': '𝐃', 'E': '𝐄', 'F': '𝐅',
    'G': '𝐆', 'H': '𝐇', 'I': '𝐈', 'J': '𝐉', 'K': '𝐊', 'L': '𝐋',
    'M': '𝐌', 'N': '𝐍', 'O': '𝐎', 'P': '𝐏', 'Q': '𝐐', 'R': '𝐑',
    'S': '𝐒', 'T': '𝐓', 'U': '𝐔', 'V': '𝐕', 'W': '𝐖', 'X': '𝐗',
    'Y': '𝐘', 'Z': '𝐙',
    'a': '𝐚', 'b': '𝐛', 'c': '𝐜', 'd': '𝐝', 'e': '𝐞', 'f': '𝐟',
    'g': '𝐠', 'h': '𝐡', 'i': '𝐢', 'j': '𝐣', 'k': '𝐤', 'l': '𝐥',
    'm': '𝐦', 'n': '𝐧', 'o': '𝐨', 'p': '𝐩', 'q': '𝐪', 'r': '𝐫',
    's': '𝐬', 't': '𝐭', 'u': '𝐮', 'v': '𝐯', 'w': '𝐰', 'x': '𝐱',
    'y': '𝐲', 'z': '𝐳',
    '0': '𝟎', '1': '𝟏', '2': '𝟐', '3': '𝟑', '4': '𝟒',
    '5': '𝟓', '6': '𝟔', '7': '𝟕', '8': '𝟖', '9': '𝟗'
}

def stylish(text):
    result = ""
    for char in text:
        if char in STYLISH:
            result += STYLISH[char]
        else:
            result += char
    return result

def decorate(text):
    return text

# ============ HELPERS ============
def is_owner(uid):
    return uid == OWNER_ID

def is_bot_admin(uid):
    return is_owner(uid) or str(uid) in admins

def is_approved(chat_id):
    return str(chat_id) in approved_groups

def group_entry(chat_id):
    cid = str(chat_id)
    if cid not in groups:
        groups[cid] = {"locked": False, "lock_time": None, "unlock_time": None, "speeches": []}
        save_json(GROUPS_FILE, groups)
    return groups[cid]

def parse_hhmm(text):
    try:
        parts = text.strip().split(":")
        if len(parts) != 2:
            return None
        h, m = int(parts[0]), int(parts[1])
        if 0 <= h <= 23 and 0 <= m <= 59:
            return dtime(hour=h, minute=m)
    except ValueError:
        pass
    return None

async def user_is_group_admin(context, chat_id, uid):
    try:
        member = await context.bot.get_chat_member(chat_id, uid)
        return member.status in ["administrator", "creator"]
    except Exception:
        return False

LOCKED_PERMS = ChatPermissions(
    can_send_messages=False, can_send_audios=False, can_send_documents=False,
    can_send_photos=False, can_send_videos=False, can_send_video_notes=False,
    can_send_voice_notes=False, can_send_polls=False, can_send_other_messages=False,
    can_add_web_page_previews=False,
)
UNLOCKED_PERMS = ChatPermissions(
    can_send_messages=True, can_send_audios=True, can_send_documents=True,
    can_send_photos=True, can_send_videos=True, can_send_video_notes=True,
    can_send_voice_notes=True, can_send_polls=True, can_send_other_messages=True,
    can_add_web_page_previews=True,
)

async def do_lock(context, chat_id):
    if not is_approved(chat_id):
        return False, "not_approved"
    try:
        await context.bot.set_chat_permissions(chat_id, LOCKED_PERMS)
        group_entry(chat_id)["locked"] = True
        save_json(GROUPS_FILE, groups)
        return True, None
    except Exception as e:
        logger.warning(f"Lock failed for {chat_id}: {e}")
        return False, str(e)

async def do_unlock(context, chat_id):
    if not is_approved(chat_id):
        return False, "not_approved"
    try:
        await context.bot.set_chat_permissions(chat_id, UNLOCKED_PERMS)
        group_entry(chat_id)["locked"] = False
        save_json(GROUPS_FILE, groups)
        return True, None
    except Exception as e:
        logger.warning(f"Unlock failed for {chat_id}: {e}")
        return False, str(e)

# ============ APPROVE ============
async def approve_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].lstrip('-').isdigit():
        await update.message.reply_text(
            decorate("Usage: /approve <group_id>"), parse_mode=ParseMode.MARKDOWN
        )
        return
    gid = context.args[0]
    title = None
    try:
        chat = await context.bot.get_chat(int(gid))
        title = chat.title or gid
    except Exception:
        title = gid
    approved_groups[gid] = {"title": title, "approved_at": datetime.now(IST).isoformat()}
    save_json(APPROVED_FILE, approved_groups)
    group_entry(gid)
    await update.message.reply_text(
        decorate(f"Approved: {title} ({gid})"),
        parse_mode=ParseMode.MARKDOWN,
    )

async def unapprove_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        await update.message.reply_text(decorate("Usage: /unapprove <group_id>"), parse_mode=ParseMode.MARKDOWN)
        return
    gid = context.args[0]
    if gid in approved_groups:
        title = approved_groups[gid].get("title", gid)
        approved_groups.pop(gid)
        save_json(APPROVED_FILE, approved_groups)
        await update.message.reply_text(
            decorate(f"Unapproved: {title} ({gid})"),
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text(decorate("Group not in approved list."), parse_mode=ParseMode.MARKDOWN)

async def approvedlist_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if not approved_groups:
        await update.message.reply_text(decorate("No approved groups yet."), parse_mode=ParseMode.MARKDOWN)
        return
    lines = []
    for gid, info in approved_groups.items():
        st = group_entry(gid)
        state = "LOCKED" if st.get("locked") else "UNLOCKED"
        lines.append(f"{info.get('title', gid)} — {gid} — {state}")
    msg = f"{stylish('APPROVED GROUPS')}\n\n" + "\n".join(lines)
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.MARKDOWN)

# ============ LOCK / UNLOCK ============
async def lock_cmd(update, context):
    chat = update.effective_chat
    uid = update.effective_user.id

    if chat.type in ("group", "supergroup"):
        if not is_approved(chat.id):
            await update.message.reply_text(decorate("This group isn't approved yet."), parse_mode=ParseMode.MARKDOWN)
            return
        if not (is_bot_admin(uid) or await user_is_group_admin(context, chat.id, uid)):
            await update.message.reply_text(decorate("Admins only!"), parse_mode=ParseMode.MARKDOWN)
            return
        ok, err = await do_lock(context, chat.id)
        if ok:
            await update.message.reply_text(decorate(f"{stylish('LOCKED')}"), parse_mode=ParseMode.MARKDOWN)
        else:
            await update.message.reply_text(decorate(f"Failed to lock."), parse_mode=ParseMode.MARKDOWN)
        return

    if not is_bot_admin(uid):
        await update.message.reply_text(decorate("Not authorized."), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        await update.message.reply_text(decorate("Usage: /lock <group_id>\nUse /approvedlist to see your groups."), parse_mode=ParseMode.MARKDOWN)
        return
    gid = context.args[0]
    if not is_approved(gid):
        await update.message.reply_text(decorate("That group isn't approved. Use /approve first."), parse_mode=ParseMode.MARKDOWN)
        return
    ok, err = await do_lock(context, int(gid))
    title = approved_groups.get(gid, {}).get("title", gid)
    if ok:
        await update.message.reply_text(decorate(f"Locked {title}."), parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(decorate(f"Failed: {err}"), parse_mode=ParseMode.MARKDOWN)

async def unlock_cmd(update, context):
    chat = update.effective_chat
    uid = update.effective_user.id

    if chat.type in ("group", "supergroup"):
        if not is_approved(chat.id):
            await update.message.reply_text(decorate("This group isn't approved yet."), parse_mode=ParseMode.MARKDOWN)
            return
        if not (is_bot_admin(uid) or await user_is_group_admin(context, chat.id, uid)):
            await update.message.reply_text(decorate("Admins only!"), parse_mode=ParseMode.MARKDOWN)
            return
        ok, err = await do_unlock(context, chat.id)
        if ok:
            await update.message.reply_text(decorate(f"{stylish('UNLOCKED')}"), parse_mode=ParseMode.MARKDOWN)
        else:
            await update.message.reply_text(decorate(f"Failed to unlock."), parse_mode=ParseMode.MARKDOWN)
        return

    if not is_bot_admin(uid):
        await update.message.reply_text(decorate("Not authorized."), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        await update.message.reply_text(decorate("Usage: /unlock <group_id>\nUse /approvedlist to see your groups."), parse_mode=ParseMode.MARKDOWN)
        return
    gid = context.args[0]
    if not is_approved(gid):
        await update.message.reply_text(decorate("That group isn't approved. Use /approve first."), parse_mode=ParseMode.MARKDOWN)
        return
    ok, err = await do_unlock(context, int(gid))
    title = approved_groups.get(gid, {}).get("title", gid)
    if ok:
        await update.message.reply_text(decorate(f"Unlocked {title}."), parse_mode=ParseMode.MARKDOWN)
    else:
        await update.message.reply_text(decorate(f"Failed: {err}"), parse_mode=ParseMode.MARKDOWN)

# ============ SCHEDULED ============
async def setlock_cmd(update, context):
    chat, uid = update.effective_chat, update.effective_user.id
    target_gid = None

    if chat.type in ("group", "supergroup"):
        if not is_approved(chat.id):
            await update.message.reply_text(decorate("This group isn't approved yet."), parse_mode=ParseMode.MARKDOWN)
            return
        if not (is_bot_admin(uid) or await user_is_group_admin(context, chat.id, uid)):
            await update.message.reply_text(decorate("Admins only!"), parse_mode=ParseMode.MARKDOWN)
            return
        if not context.args:
            await update.message.reply_text(decorate("Usage: /setlock HH:MM"), parse_mode=ParseMode.MARKDOWN)
            return
        target_gid = str(chat.id)
        time_str = context.args[0]
    else:
        if not is_bot_admin(uid):
            return
        if len(context.args) < 2:
            await update.message.reply_text(decorate("Usage: /setlock <group_id> HH:MM"), parse_mode=ParseMode.MARKDOWN)
            return
        target_gid, time_str = context.args[0], context.args[1]
        if not is_approved(target_gid):
            await update.message.reply_text(decorate("That group isn't approved."), parse_mode=ParseMode.MARKDOWN)
            return

    if not parse_hhmm(time_str):
        await update.message.reply_text(decorate("Invalid time format. Use HH:MM (24h)."), parse_mode=ParseMode.MARKDOWN)
        return

    entry = group_entry(target_gid)
    entry["lock_time"] = time_str
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"Auto-lock set to {time_str} IST"), parse_mode=ParseMode.MARKDOWN)

async def setunlock_cmd(update, context):
    chat, uid = update.effective_chat, update.effective_user.id
    target_gid = None

    if chat.type in ("group", "supergroup"):
        if not is_approved(chat.id):
            await update.message.reply_text(decorate("This group isn't approved yet."), parse_mode=ParseMode.MARKDOWN)
            return
        if not (is_bot_admin(uid) or await user_is_group_admin(context, chat.id, uid)):
            await update.message.reply_text(decorate("Admins only!"), parse_mode=ParseMode.MARKDOWN)
            return
        if not context.args:
            await update.message.reply_text(decorate("Usage: /setunlock HH:MM"), parse_mode=ParseMode.MARKDOWN)
            return
        target_gid = str(chat.id)
        time_str = context.args[0]
    else:
        if not is_bot_admin(uid):
            return
        if len(context.args) < 2:
            await update.message.reply_text(decorate("Usage: /setunlock <group_id> HH:MM"), parse_mode=ParseMode.MARKDOWN)
            return
        target_gid, time_str = context.args[0], context.args[1]
        if not is_approved(target_gid):
            await update.message.reply_text(decorate("That group isn't approved."), parse_mode=ParseMode.MARKDOWN)
            return

    if not parse_hhmm(time_str):
        await update.message.reply_text(decorate("Invalid time format. Use HH:MM (24h)."), parse_mode=ParseMode.MARKDOWN)
        return

    entry = group_entry(target_gid)
    entry["unlock_time"] = time_str
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"Auto-unlock set to {time_str} IST"), parse_mode=ParseMode.MARKDOWN)

async def scheduler_job(context: ContextTypes.DEFAULT_TYPE):
    now = datetime.now(IST)
    now_str = now.strftime("%H:%M")

    for gid in list(approved_groups.keys()):
        entry = group_entry(gid)
        try:
            chat_id = int(gid)
        except ValueError:
            continue

        if entry.get("lock_time") == now_str and not entry.get("_locked_this_min"):
            ok, _ = await do_lock(context, chat_id)
            if ok:
                try:
                    await context.bot.send_message(
                        chat_id,
                        decorate(f"{stylish('GOOD NIGHT')}\n\nTHANKS FOR SUPPORTING KALYUG ESCROW\n\nREG-@Errorlive"),
                        parse_mode=ParseMode.MARKDOWN,
                    )
                except Exception as e:
                    logger.warning(f"Good night message failed for {gid}: {e}")

        if entry.get("unlock_time") == now_str and not entry.get("_unlocked_this_min"):
            ok, _ = await do_unlock(context, chat_id)
            if ok:
                try:
                    await context.bot.send_message(
                        chat_id,
                        decorate(f"{stylish('GOOD MORNING')}\n\nLET'S START A NEW DAY TOGETHER"),
                        parse_mode=ParseMode.MARKDOWN,
                    )
                except Exception as e:
                    logger.warning(f"Good morning message failed for {gid}: {e}")

    for gid, entry in groups.items():
        for sp in entry.get("speeches", []):
            if sp.get("time") == now_str and not sp.get("_sent_today"):
                try:
                    await context.bot.send_message(
                        int(gid),
                        decorate(f"{sp['text']}"),
                        parse_mode=ParseMode.MARKDOWN,
                    )
                except Exception as e:
                    logger.warning(f"Speech send failed for {gid}: {e}")

    save_json(GROUPS_FILE, groups)

# ============ TIME ============
async def time_cmd(update, context):
    now = datetime.now(IST)
    uptime = datetime.now() - START_TIME
    hours, rem = divmod(int(uptime.total_seconds()), 3600)
    minutes, seconds = divmod(rem, 60)
    msg = f"{stylish('TIME')}\n\n{now.strftime('%H:%M:%S IST')}\nUptime: {hours}h {minutes}m"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.MARKDOWN)

# ============ SPEECH ============
async def setspeech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private":
        await update.message.reply_text(decorate("Usage: /setspeech HH:MM <text>"), parse_mode=ParseMode.MARKDOWN)
        return
    if not is_approved(chat.id):
        await update.message.reply_text(decorate("This group isn't approved yet."), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(decorate("Usage: /setspeech HH:MM <speech>"), parse_mode=ParseMode.MARKDOWN)
        return
    if not parse_hhmm(context.args[0]):
        await update.message.reply_text(decorate("Invalid time."), parse_mode=ParseMode.MARKDOWN)
        return
    text = " ".join(context.args[1:])
    entry = group_entry(chat.id)
    entry.setdefault("speeches", []).append({"time": context.args[0], "text": text})
    save_json(GROUPS_FILE, groups)
    await update.message.reply_text(decorate(f"Speech set for {context.args[0]} IST"), parse_mode=ParseMode.MARKDOWN)

async def viewspeech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private":
        await update.message.reply_text(decorate("Group only."), parse_mode=ParseMode.MARKDOWN)
        return
    entry = group_entry(chat.id)
    speeches = entry.get("speeches", [])
    if not speeches:
        await update.message.reply_text(decorate("No speeches."), parse_mode=ParseMode.MARKDOWN)
        return
    body = "\n".join([f"{s['time']} — {s['text'][:40]}" for s in speeches])
    msg = f"{stylish('SPEECHES')}\n\n{body}"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.MARKDOWN)

async def speech_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private" or not is_approved(chat.id):
        await update.message.reply_text(decorate("Usage (in an approved group): /speech <text>"), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        return
    text = " ".join(context.args)
    msg = f"{stylish('MESSAGE')}\n\n{text}"
    await context.bot.send_message(chat.id, decorate(msg), parse_mode=ParseMode.MARKDOWN)

# ============ MEDIA ============
async def sendphoto_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private" or not is_approved(chat.id):
        await update.message.reply_text(decorate("Usage (in an approved group): /sendphoto <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        return
    for link in context.args[:4]:
        try:
            await context.bot.send_photo(chat.id, photo=link)
        except Exception as e:
            logger.warning(f"Photo send failed: {e}")
    await update.message.reply_text(decorate(f"Photos sent."), parse_mode=ParseMode.MARKDOWN)

async def sendgif_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private" or not is_approved(chat.id):
        await update.message.reply_text(decorate("Usage (in an approved group): /sendgif <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        return
    for link in context.args[:4]:
        try:
            await context.bot.send_animation(chat.id, animation=link)
        except Exception as e:
            logger.warning(f"GIF send failed: {e}")
    await update.message.reply_text(decorate(f"GIFs sent."), parse_mode=ParseMode.MARKDOWN)

async def sendaudio_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    chat = update.effective_chat
    if chat.type == "private" or not is_approved(chat.id):
        await update.message.reply_text(decorate("Usage (in an approved group): /sendaudio <link1> [link2] [link3] [link4]"), parse_mode=ParseMode.MARKDOWN)
        return
    if not context.args:
        return
    for link in context.args[:4]:
        try:
            await context.bot.send_audio(chat.id, audio=link)
        except Exception as e:
            logger.warning(f"Audio send failed: {e}")
    await update.message.reply_text(decorate(f"Audio sent."), parse_mode=ParseMode.MARKDOWN)

# ============ ADMIN MANAGEMENT ============
async def addadmin_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text(decorate("Usage: /addadmin USER_ID"), parse_mode=ParseMode.MARKDOWN)
        return
    if len(admins) >= MAX_ADMINS:
        return
    target = context.args[0]
    try:
        chat = await context.bot.get_chat(int(target))
        name = chat.first_name or chat.username or target
    except Exception:
        name = target
    admins[target] = name
    save_json(ADMINS_FILE, admins)
    await update.message.reply_text(decorate(f"{name} added."), parse_mode=ParseMode.MARKDOWN)

async def removeadmin_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    target = context.args[0]
    if target in admins:
        admins.pop(target)
        save_json(ADMINS_FILE, admins)
        await update.message.reply_text(decorate(f"Removed."), parse_mode=ParseMode.MARKDOWN)

async def adminlist_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    body = "\n".join([f"{name} ({uid})" for uid, name in admins.items()]) or "No admins."
    msg = f"{stylish('ADMINS')} ({len(admins)}/{MAX_ADMINS})\n\n{body}"
    await update.message.reply_text(decorate(msg), parse_mode=ParseMode.MARKDOWN)

async def broadcast_cmd(update, context):
    if not is_bot_admin(update.effective_user.id):
        return
    if not context.args:
        return
    text = " ".join(context.args)
    sent = 0
    for gid in list(approved_groups.keys()):
        try:
            await context.bot.send_message(int(gid), decorate(text), parse_mode=ParseMode.MARKDOWN)
            sent += 1
        except Exception:
            pass
    await update.message.reply_text(decorate(f"Sent to {sent} approved groups."), parse_mode=ParseMode.MARKDOWN)

# ============ MUTE / BAN ============
async def mute_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        return
    uid = context.args[0]
    if uid not in muted:
        muted.append(uid)
        save_json(MUTED_FILE, muted)
        await update.message.reply_text(decorate(f"Muted."), parse_mode=ParseMode.MARKDOWN)

async def unmute_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    uid = context.args[0]
    if uid in muted:
        muted.remove(uid)
        save_json(MUTED_FILE, muted)
        await update.message.reply_text(decorate(f"Unmuted."), parse_mode=ParseMode.MARKDOWN)

async def ban_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args or not context.args[0].isdigit():
        return
    uid = context.args[0]
    if uid not in banned:
        banned.append(uid)
        save_json(BANNED_FILE, banned)
        await update.message.reply_text(decorate(f"Banned."), parse_mode=ParseMode.MARKDOWN)

async def unban_cmd(update, context):
    if not is_owner(update.effective_user.id):
        return
    if not context.args:
        return
    uid = context.args[0]
    if uid in banned:
        banned.remove(uid)
        save_json(BANNED_FILE, banned)
        await update.message.reply_text(decorate(f"Unbanned."), parse_mode=ParseMode.MARKDOWN)

# ============ MESSAGE HANDLER ============
async def message_handler(update, context):
    if not update.message or not update.message.text:
        return
    uid = str(update.effective_user.id)
    if uid in banned:
        return
    text = update.message.text.lower()
    bad_words = ["gali", "gaali", "abuse", "badword", "madarchod", "bhosdi", "chut", "gand", "lauda", "lund", "randi", "harami", "kamine", "sale", "bkl", "bsdk", "mc", "bc"]
    if any(word in text for word in bad_words):
        await update.message.reply_text(decorate(f"Please avoid bad words."), parse_mode=ParseMode.MARKDOWN)

# ============ START ============
async def start_cmd(update, context):
    uid = update.effective_user.id
    chat = update.effective_chat
    if chat.type == "private":
        if is_owner(uid):
            msg = (
                f"{stylish('OWNER PANEL')}\n\n"
                f"/approve <group_id>, /unapprove <group_id>, /approvedlist\n"
                f"/lock <group_id>, /unlock <group_id> (DM)\n"
                f"/setlock <group_id> HH:MM, /setunlock <group_id> HH:MM (DM)\n"
                f"/setspeech, /viewspeech (in-group)\n"
                f"/sendphoto, /sendgif, /sendaudio, /speech (in-group)\n"
                f"/addadmin, /removeadmin, /adminlist\n"
                f"/broadcast, /mute, /unmute, /ban, /unban\n"
                f"/time"
            )
        elif is_bot_admin(uid):
            msg = (
                f"{stylish('ADMIN PANEL')}\n\n"
                f"/approvedlist\n"
                f"/lock <group_id>, /unlock <group_id>\n"
                f"/setlock <group_id> HH:MM, /setunlock <group_id> HH:MM\n"
                f"/time"
            )
        else:
            keyboard = [[InlineKeyboardButton("Join Channel", url=CHANNEL_INVITE_LINK)]]
            msg = f"{stylish('WELCOME')}\n\nWelcome to KALYUG ESCROW SERVICE\nJoin channel for updates"
            await update.message.reply_text(decorate(msg), reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)
            return
        await update.message.reply_text(decorate(msg), parse_mode=ParseMode.MARKDOWN)
    else:
        if not is_approved(chat.id):
            await update.message.reply_text(
                decorate(f"This group is not yet approved by the owner."),
                parse_mode=ParseMode.MARKDOWN,
            )
            return
        group_entry(chat.id)
        await update.message.reply_text(decorate(f"Bot active."), parse_mode=ParseMode.MARKDOWN)

async def error_handler(update, context):
    logger.error(f"Error: {context.error}", exc_info=context.error)

def main():
    logger.info("Starting bot...")
    threading.Thread(target=run_flask, daemon=True).start()
    logger.info(f"Flask started on port {os.environ.get('PORT', '5000')}")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("time", time_cmd))

    app.add_handler(CommandHandler("approve", approve_cmd))
    app.add_handler(CommandHandler("unapprove", unapprove_cmd))
    app.add_handler(CommandHandler("approvedlist", approvedlist_cmd))

    app.add_handler(CommandHandler("lock", lock_cmd))
    app.add_handler(CommandHandler("unlock", unlock_cmd))
    app.add_handler(CommandHandler("setlock", setlock_cmd))
    app.add_handler(CommandHandler("setunlock", setunlock_cmd))

    app.add_handler(CommandHandler("setspeech", setspeech_cmd))
    app.add_handler(CommandHandler("viewspeech", viewspeech_cmd))
    app.add_handler(CommandHandler("sendphoto", sendphoto_cmd))
    app.add_handler(CommandHandler("sendgif", sendgif_cmd))
    app.add_handler(CommandHandler("sendaudio", sendaudio_cmd))
    app.add_handler(CommandHandler("speech", speech_cmd))

    app.add_handler(CommandHandler("addadmin", addadmin_cmd))
    app.add_handler(CommandHandler("removeadmin", removeadmin_cmd))
    app.add_handler(CommandHandler("adminlist", adminlist_cmd))
    app.add_handler(CommandHandler("broadcast", broadcast_cmd))
    app.add_handler(CommandHandler("mute", mute_cmd))
    app.add_handler(CommandHandler("unmute", unmute_cmd))
    app.add_handler(CommandHandler("ban", ban_cmd))
    app.add_handler(CommandHandler("unban", unban_cmd))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_handler))
    app.add_error_handler(error_handler)

    app.job_queue.run_repeating(scheduler_job, interval=60, first=5)

    logger.info(f"Owner: {OWNER_ID}")
    logger.info(f"Channel: {CHANNEL_INVITE_LINK}")

    while True:
        try:
            app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)
        except Exception as e:
            logger.error(f"Crash: {e}")
            time.sleep(5)

if __name__ == "__main__":
    main()
