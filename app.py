# lang: Python 3.11+, file: app.py
# target: Back4App Containers — Flask + Gunicorn, persistent server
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
from nacl.exceptions import BadSignatureError

from lib.scraper import scrape_discord_user, scrape_telegram_user
from lib.embeds  import discord_embed, telegram_embed

app = Flask(__name__)

DISCORD_PUBLIC_KEY = os.environ.get("DISCORD_PUBLIC_KEY", "")
DISCORD_APP_ID     = os.environ.get("DISCORD_APP_ID", "")
TELEGRAM_TOKEN     = os.environ.get("TELEGRAM_TOKEN", "")
TELEGRAM_SECRET    = os.environ.get("TELEGRAM_SECRET", "")

TG_MAX_MSG = 4096

# módulo-level executor — Back4App corre un proceso persistente,
# no hay cold starts ni límite de 15s de Vercel.
# max_workers=10 cubre picos de /scan paralelo sin arrasar el servidor.
_executor = ThreadPoolExecutor(max_workers=10)

# ─── Discord helpers ──────────────────────────────────────────────────────────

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

def _patch_original(app_id: str, token: str, embeds: list):
    try:
        req.patch(
            f"https://discord.com/api/v10/webhooks/{app_id}/{token}/messages/@original",
            json={"embeds": embeds},
            timeout=8
        )
    except Exception:
        pass

# ─── Telegram helpers ─────────────────────────────────────────────────────────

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

        app_id = data.get("application_id") or DISCORD_APP_ID
        token  = data.get("token")

        uid, err = _parse_id(options)
        if err:
            return jsonify({"type": 4, "data": {"content": err, "flags": 64}})

        def run_and_patch():
            embeds = []
            try:
                if cmd_name == "discord":
                    embeds = [discord_embed(scrape_discord_user(uid))]
                elif cmd_name == "telegram":
                    embeds = [telegram_embed(scrape_telegram_user(uid))]
                elif cmd_name == "scan":
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        dc_fut = pool.submit(scrape_discord_user, uid)
                        tg_fut = pool.submit(scrape_telegram_user, uid)
                        try:
                            dc_data = dc_fut.result(timeout=10)
                        except Exception as e:
                            dc_data = {"error": f"timeout/error: {e}"}
                        try:
                            tg_data = tg_fut.result(timeout=10)
                        except Exception as e:
                            tg_data = {"error": f"timeout/error: {e}"}
                    embeds = [discord_embed(dc_data), telegram_embed(tg_data)]
                else:
                    return
            except Exception as e:
                embeds = [{"title": "❌ Error interno", "description": f"`{e}`", "color": 0xFF4444}]
            _patch_original(app_id, token, embeds)

        # Discord exige respuesta en < 3s — tipo 5 = deferred, el scrape
        # ocurre en background y parchea el mensaje original vía _patch_original
        _executor.submit(run_and_patch)
        return jsonify({"type": 5})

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

    # extrae los datos del request context ANTES de salir al thread —
    # Flask no garantiza que request esté disponible fuera del hilo de la ruta
    _cmd, _uid, _chat_id = cmd, uid, chat_id

    def handle_tg():
        try:
            if _cmd == "dc":
                _send(_chat_id, _fmt_dc(scrape_discord_user(_uid)))
            elif _cmd == "tg":
                _send(_chat_id, _fmt_tg(scrape_telegram_user(_uid)))
            elif _cmd == "scan":
                with ThreadPoolExecutor(max_workers=2) as pool:
                    dc_fut = pool.submit(scrape_discord_user, _uid)
                    tg_fut = pool.submit(scrape_telegram_user, _uid)
                    try:
                        dc_data = dc_fut.result(timeout=10)
                    except Exception as e:
                        dc_data = {"error": str(e)}
                    try:
                        tg_data = tg_fut.result(timeout=10)
                    except Exception as e:
                        tg_data = {"error": str(e)}
                _send(_chat_id, _fmt_dc(dc_data) + "\n\n" + _fmt_tg(tg_data))
        except Exception:
            pass

    # Back4App Containers — proceso persistente, threading limpio.
    # respondemos 200 de inmediato y el scrape corre en background.
    _executor.submit(handle_tg)
    return jsonify({"ok": True})

# ─── entrypoint local ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False)
