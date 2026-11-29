# lang: Python 3.11+, file: app.py
# target: Vercel — Flask serverless, sync response
# routes: /api/discord_webhook + /api/telegram_webhook

import os, sys
sys.path.insert(0, os.path.dirname(__file__))

from concurrent.futures import ThreadPoolExecutor
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import requests as req
from flask import Flask, request, jsonify, abort
from nacl.signing import VerifyKey

from lib.scraper import (
    scrape_discord_user, scrape_telegram_user,
    scrape_hudson_rock, scrape_leakcheck, get_avatar_history
)
from lib.embeds import discord_embed, telegram_embed, osint_embed, history_embed

app = Flask(__name__)

DISCORD_PUBLIC_KEY = os.environ.get("DISCORD_PUBLIC_KEY", "")
DISCORD_APP_ID     = os.environ.get("DISCORD_APP_ID", "")
TELEGRAM_TOKEN     = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_SECRET    = os.environ.get("TELEGRAM_SECRET", "")

TG_MAX_MSG = 4096

def verify_signature(pub_key: str, signature: str, timestamp: str, body: bytes) -> bool:
    try:
        VerifyKey(bytes.fromhex(pub_key)).verify(
            timestamp.encode() + body,
            bytes.fromhex(signature)
        )
        return True
    except Exception:
        return False

def _parse_id(options: dict) -> tuple:
    raw = options.get("user_id", "")
    try:
        return int(str(raw).strip()), None
    except ValueError:
        return None, "❌ ID inválido — tiene que ser numérico."

def _run_discord_full(uid: int) -> list:
    dc_data = scrape_discord_user(uid)
    if "error" in dc_data:
        return [discord_embed(dc_data)]
    username = dc_data.get("username", "")
    with ThreadPoolExecutor(max_workers=3) as pool:
        hr_fut   = pool.submit(scrape_hudson_rock, username)
        lc_fut   = pool.submit(scrape_leakcheck, username)
        hist_fut = pool.submit(get_avatar_history, uid)
        hr_data   = hr_fut.result(timeout=10)
        lc_data   = lc_fut.result(timeout=10)
        hist_data = hist_fut.result(timeout=10)
    return [
        discord_embed(dc_data),
        osint_embed(username, hr_data, lc_data),
        history_embed(dc_data, hist_data),
    ]

def _send(chat_id: int, text: str):
    if len(text) > TG_MAX_MSG:
        text = text[:TG_MAX_MSG - 20] + "\n… *[truncado]*"
    try:
        req.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"},
            timeout=5
        )
    except Exception:
        pass

def _fmt_dc(d: dict) -> str:
    if "error" in d:
        return f"❌ *Discord Error:* `{d['error']}`"
    flags = ", ".join(d["flags"]) or "None"
    disc  = d.get("discriminator", "0")
    tag   = f"{d['username']}#{disc}" if disc and disc != "0" else d.get("username")
    return "\n".join(filter(None, [
        f"🔵 *Discord — {tag}*",
        f"ID: `{d['id']}`",
        f"Global Name: {d.get('global_name') or '—'}",
        f"Bot: {d['bot']}",
        f"Nitro: {d.get('nitro', '—')}",
        f"Created: {d['created_at']}",
        f"Flags: {flags}",
        f"Avatar: {d['avatar_url']}",
        f"Banner: {d['banner_url']}" if d.get("banner_url") else None,
    ]))

def _fmt_tg(d: dict) -> str:
    if "error" in d:
        return f"❌ *Telegram Error:* `{d['error']}`"
    name  = " ".join(x for x in [d.get("first_name"), d.get("last_name")] if x) or "—"
    uname = f"@{d['username']}" if d.get("username") else "No username"
    return "\n".join([
        f"✈️ *Telegram — {name}*",
        f"ID: `{d['id']}`",
        f"Username: {uname}",
        f"Type: {d.get('type') or '—'}",
        f"Is Bot: {d.get('is_bot', False)}",
        f"Bio: {d.get('bio') or '—'}",
    ])

# ─── Discord route ────────────────────────────────────────────────────────────

@app.route("/api/discord_webhook", methods=["POST"])
def discord_interactions():
    sig  = request.headers.get("X-Signature-Ed25519", "")
    ts   = request.headers.get("X-Signature-Timestamp", "")
    body = request.get_data()

    if not verify_signature(DISCORD_PUBLIC_KEY, sig, ts, body):
        abort(401)

    data             = request.get_json(force=True)
    interaction_type = data.get("type")

    if interaction_type == 1:
        return jsonify({"type": 1})

    if interaction_type == 2:
        cmd_data = data.get("data", {})
        cmd_name = cmd_data.get("name")
        options  = {opt["name"]: opt.get("value") for opt in cmd_data.get("options", [])}

        uid, err = _parse_id(options)
        if err:
            return jsonify({"type": 4, "data": {"content": err, "flags": 64}})

        embeds = []
        try:
            if cmd_name == "discord":
                embeds = _run_discord_full(uid)

            elif cmd_name == "telegram":
                embeds = [telegram_embed(scrape_telegram_user(uid))]

            elif cmd_name == "scan":
                with ThreadPoolExecutor(max_workers=2) as pool:
                    dc_fut = pool.submit(_run_discord_full, uid)
                    tg_fut = pool.submit(scrape_telegram_user, uid)
                    dc_embeds = dc_fut.result(timeout=20)
                    tg_data   = tg_fut.result(timeout=10)
                embeds = dc_embeds + [telegram_embed(tg_data)]

        except Exception as e:
            embeds = [{"title": "❌ Error interno", "description": f"`{e}`", "color": 0xFF4444}]

        return jsonify({"type": 4, "data": {"embeds": embeds[:10]}})

    return jsonify({"type": 1})

# ─── Telegram route ───────────────────────────────────────────────────────────

@app.route("/api/telegram_webhook", methods=["POST"])
def telegram_webhook():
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

    try:
        if cmd == "dc":
            dc_data = scrape_discord_user(uid)
            _send(chat_id, _fmt_dc(dc_data))
        elif cmd == "tg":
            _send(chat_id, _fmt_tg(scrape_telegram_user(uid)))
        elif cmd == "scan":
            with ThreadPoolExecutor(max_workers=2) as pool:
                dc_fut = pool.submit(scrape_discord_user, uid)
                tg_fut = pool.submit(scrape_telegram_user, uid)
                dc_data = dc_fut.result(timeout=12)
                tg_data = tg_fut.result(timeout=12)
            _send(chat_id, _fmt_dc(dc_data) + "\n\n" + _fmt_tg(tg_data))
    except Exception:
        pass

    return jsonify({"ok": True})

# ─── entrypoint local ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
