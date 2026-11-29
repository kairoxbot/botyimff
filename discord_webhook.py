# lang: Python 3.11+, file: api/discord_webhook.py
# target: Vercel serverless — interactions endpoint de Discord
# Ed25519 verify + slash commands + deferred response (type 5) con PATCH followup
#
# NOTA ARQUITECTURAL — thread en Vercel:
# Vercel Python runtimes no garantizan ejecución de background threads una vez que
# el handler retorna HTTP. En la práctica el runtime mantiene el proceso vivo unos
# segundos, suficiente para el PATCH. Si falla intermitentemente, la alternativa
# es un queue externo (Redis/Upstash) o migrar el bot a un proceso persistente.

import sys, os, threading

_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _root not in sys.path:
    sys.path.insert(0, _root)

from concurrent.futures import ThreadPoolExecutor
import requests as req
from flask import Flask, request, jsonify, abort
from nacl.signing import VerifyKey
from nacl.exceptions import BadSignatureError

from lib.scraper import scrape_discord_user, scrape_telegram_user
from lib.embeds  import discord_embed, telegram_embed

app = Flask(__name__)

DISCORD_PUBLIC_KEY = os.environ.get("DISCORD_PUBLIC_KEY", "")
DISCORD_APP_ID     = os.environ.get("DISCORD_APP_ID", "")

# ─── Helpers ─────────────────────────────────────────────────────────────────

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
    """PATCH al followup de Discord después del deferred (type 5)."""
    try:
        req.patch(
            f"https://discord.com/api/v10/webhooks/{app_id}/{token}/messages/@original",
            json={"embeds": embeds},
            timeout=8
        )
    except Exception:
        pass

# ─── Endpoint ────────────────────────────────────────────────────────────────

@app.route("/api/discord_webhook", methods=["POST"])
@app.route("/", methods=["POST"])
def discord_interactions():
    sig  = request.headers.get("X-Signature-Ed25519", "")
    ts   = request.headers.get("X-Signature-Timestamp", "")
    body = request.get_data()

    if not verify_signature(DISCORD_PUBLIC_KEY, sig, ts, body):
        abort(401)

    data             = request.get_json(force=True)
    interaction_type = data.get("type")

    # Type 1 — PING health check de Discord
    if interaction_type == 1:
        return jsonify({"type": 1})

    # Type 2 — APPLICATION_COMMAND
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
                embeds = [{
                    "title":       "❌ Error interno",
                    "description": f"`{e}`",
                    "color":       0xFF4444
                }]

            _patch_original(app_id, token, embeds)

        t = threading.Thread(target=run_and_patch, daemon=False)
        t.start()

        # type 5 = DEFERRED_CHANNEL_MESSAGE_WITH_SOURCE
        return jsonify({"type": 5})

    return jsonify({"type": 1})
