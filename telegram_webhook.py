# lang: Python 3.11+, file: api/telegram_webhook.py
# target: Vercel serverless — webhook de Telegram
# FIX #12: validación de secret token (X-Telegram-Bot-Api-Secret-Token header)
# FIX #14: truncado de mensajes que superen el límite de 4096 chars de Telegram

import sys, os

_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _root not in sys.path:
    sys.path.insert(0, _root)

from concurrent.futures import ThreadPoolExecutor
import requests as req
from flask import Flask, request, jsonify
from lib.scraper import scrape_discord_user, scrape_telegram_user

app = Flask(__name__)

TELEGRAM_TOKEN  = os.environ.get("TELEGRAM_TOKEN", "")
# FIX #12: si TELEGRAM_SECRET está definido en .env, se valida en cada update
# Si está vacío el check se salta (compatible con setups sin secret)
TELEGRAM_SECRET = os.environ.get("TELEGRAM_SECRET", "")

TG_MAX_MSG = 4096  # Telegram hard limit en chars por mensaje

# ─── Helpers ─────────────────────────────────────────────────────────────────

def _send(chat_id: int, text: str):
    # FIX #14: truncar antes de enviar — Telegram rechaza mensajes > 4096 chars
    # con error 400 "message is too long"
    if len(text) > TG_MAX_MSG:
        text = text[: TG_MAX_MSG - 20] + "\n… *[truncado]*"
    req.post(
        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
        timeout=5
    )

def _fmt_dc(d: dict) -> str:
    if "error" in d:
        return f"❌ *Discord Error:* `{d['error']}`"
    flags = ", ".join(d["flags"]) or "None"
    disc  = d.get("discriminator", "0")
    tag   = f"{d['username']}#{disc}" if disc and disc != "0" else d.get("username")
    lines = [
        f"🔵 *Discord — {tag}*",
        f"ID: `{d['id']}`",
        f"Global Name: {d.get('global_name') or '—'}",
        f"Bot: {d['bot']}",
        f"Created: {d['created_at']}",
        f"Flags: {flags}",
        f"Avatar: {d['avatar_url']}",
    ]
    if d.get("banner_url"):
        lines.append(f"Banner: {d['banner_url']}")
    return "\n".join(lines)

def _fmt_tg(d: dict) -> str:
    if "error" in d:
        return f"❌ *Telegram Error:* `{d['error']}`"
    name  = " ".join(x for x in [d.get("first_name"), d.get("last_name")] if x) or "—"
    uname = f"@{d['username']}" if d.get("username") else "No username"
    lines = [
        f"✈️ *Telegram — {name}*",
        f"ID: `{d['id']}`",
        f"Username: {uname}",
        f"Type: {d.get('type') or '—'}",
        f"Is Bot: {d.get('is_bot', False)}",
        f"Bio: {d.get('bio') or '—'}",
    ]
    if d.get("photo_url"):
        lines.append(f"Photo: {d['photo_url']}")
    return "\n".join(lines)

# ─── Endpoint ────────────────────────────────────────────────────────────────

@app.route("/api/telegram_webhook", methods=["POST"])
@app.route("/", methods=["POST"])
def telegram_webhook():
    # FIX #12: validar secret token antes de procesar cualquier update
    # Telegram envía el token en el header X-Telegram-Bot-Api-Secret-Token
    # si se configuró con setWebhook?secret_token=...
    if TELEGRAM_SECRET:
        incoming = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if incoming != TELEGRAM_SECRET:
            return jsonify({"ok": False}), 403

    update  = request.get_json(silent=True) or {}
    message = update.get("message", {})
    chat_id = message.get("chat", {}).get("id")
    text    = message.get("text", "").strip()

    if not chat_id or not text.startswith("/"):
        return jsonify({"ok": True})

    parts = text.split(maxsplit=1)
    cmd   = parts[0].split("@")[0].lstrip("/").lower()
    arg   = parts[1].strip() if len(parts) > 1 else ""

    if cmd not in ("dc", "tg", "scan"):
        return jsonify({"ok": True})

    try:
        uid = int(arg)
    except ValueError:
        _send(chat_id, "❌ ID inválido. Uso: `/dc 123456789`")
        return jsonify({"ok": True})

    if cmd == "dc":
        _send(chat_id, _fmt_dc(scrape_discord_user(uid)))

    elif cmd == "tg":
        _send(chat_id, _fmt_tg(scrape_telegram_user(uid)))

    elif cmd == "scan":
        with ThreadPoolExecutor(max_workers=2) as pool:
            dc_fut = pool.submit(scrape_discord_user, uid)
            tg_fut = pool.submit(scrape_telegram_user, uid)
            try:
                dc_data = dc_fut.result(timeout=10)
            except Exception as e:
                dc_data = {"error": str(e)}
            try:
                tg_data = tg_fut.result(timeout=10)
            except Exception as e:
                tg_data = {"error": str(e)}
        _send(chat_id, _fmt_dc(dc_data) + "\n\n" + _fmt_tg(tg_data))

    return jsonify({"ok": True})
