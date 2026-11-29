# lang: Python 3.11+, file: scripts/setup_commands.py
# registra los 3 slash commands globalmente — correr una sola vez
# FIX #15: .get() con check explícito + manejo de respuesta no-200

import os, sys, requests
from dotenv import load_dotenv
load_dotenv()

TOKEN  = os.environ.get("DISCORD_TOKEN")
APP_ID = os.environ.get("DISCORD_APP_ID")

if not TOKEN:
    print("ERROR: DISCORD_TOKEN no está en .env"); sys.exit(1)
if not APP_ID:
    print("ERROR: DISCORD_APP_ID no está en .env"); sys.exit(1)

COMMANDS = [
    {
        "name": "discord",
        "description": "Scrape usuario Discord por ID",
        "options": [{"name": "user_id", "description": "ID numérico", "type": 3, "required": True}],
    },
    {
        "name": "telegram",
        "description": "Scrape usuario/chat Telegram por ID",
        "options": [{"name": "user_id", "description": "ID numérico", "type": 3, "required": True}],
    },
    {
        "name": "scan",
        "description": "Scrape Discord + Telegram con el mismo ID en paralelo",
        "options": [{"name": "user_id", "description": "ID numérico compartido", "type": 3, "required": True}],
    },
]

r = requests.put(
    f"https://discord.com/api/v10/applications/{APP_ID}/commands",
    headers={"Authorization": f"Bot {TOKEN}", "Content-Type": "application/json"},
    json=COMMANDS,
)

if r.status_code not in (200, 201):
    print(f"ERROR {r.status_code}: {r.text}")
    sys.exit(1)

print(f"status: {r.status_code}")
for cmd in r.json():
    print(f"  /{cmd['name']} — id: {cmd['id']}")
