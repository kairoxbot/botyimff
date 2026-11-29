# lang: Python 3.11+, file: scripts/setup_telegram_webhook.py
# apunta el webhook de Telegram al contenedor de Back4App — correr una sola vez después de deploy

import os, sys, requests
from dotenv import load_dotenv
load_dotenv()

TOKEN  = os.environ.get("TELEGRAM_TOKEN")
URL    = os.environ.get("APP_URL")
SECRET = os.environ.get("TELEGRAM_SECRET", "")

if not TOKEN:
    print("ERROR: TELEGRAM_TOKEN no está en .env"); sys.exit(1)
if not URL:
    print("ERROR: APP_URL no está en .env  (ej: https://tu-app.b4a.run)"); sys.exit(1)

webhook_url = f"{URL.rstrip('/')}/api/telegram_webhook"

params: dict = {
    "url":             webhook_url,
    "allowed_updates": '["message"]',
}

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
