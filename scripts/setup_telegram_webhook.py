# lang: Python 3.11+, file: scripts/setup_telegram_webhook.py
# apunta el webhook de Telegram a Vercel — correr una sola vez después de deploy
# FIX #15: .get() con check + mensajes claros en vez de KeyError
# FIX #12 companion: pasa secret_token a Telegram si TELEGRAM_SECRET está definido

import os, sys, requests
from dotenv import load_dotenv
load_dotenv()

TOKEN  = os.environ.get("TELEGRAM_TOKEN")
URL    = os.environ.get("VERCEL_URL")
SECRET = os.environ.get("TELEGRAM_SECRET", "")

if not TOKEN:
    print("ERROR: TELEGRAM_TOKEN no está en .env"); sys.exit(1)
if not URL:
    print("ERROR: VERCEL_URL no está en .env  (ej: https://tu-app.vercel.app)"); sys.exit(1)

webhook_url = f"{URL.rstrip('/')}/api/telegram_webhook"

params: dict = {
    "url":             webhook_url,
    "allowed_updates": '["message"]',
}

# FIX #12 companion: si TELEGRAM_SECRET está definido, Telegram va a enviar
# X-Telegram-Bot-Api-Secret-Token en cada update — el webhook lo valida
if SECRET:
    params["secret_token"] = SECRET
    print(f"secret_token configurado → {SECRET[:8]}…")
else:
    print("AVISO: TELEGRAM_SECRET vacío — webhook sin autenticación de token")

r = requests.get(
    f"https://api.telegram.org/bot{TOKEN}/setWebhook",
    params=params
)
print(r.json())
