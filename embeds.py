# lang: Python 3.11+, file: lib/embeds.py
# builders de embed JSON para Discord interactions response
# FIX #13: accent_color comparado con None explícito (0 es color válido, no "—")
# FIX #17: campo "Avatar" removido de la lista inicial — solo se agrega en el bloque
#          condicional para evitar duplicado (antes aparecía dos veces cuando avatar existe,
#          que es siempre porque scraper siempre devuelve avatar_url)

from datetime import datetime, timezone

def discord_embed(data: dict) -> dict:
    if "error" in data:
        return {
            "title":       "❌ Discord Lookup",
            "description": f"`{data['error']}`",
            "color":       0xFF4444,
        }

    flags_str = "\n".join(f"• {f}" for f in data["flags"]) or "None"
    tag = (
        f"{data['username']}#{data['discriminator']}"
        if data.get("discriminator") and data["discriminator"] != "0"
        else data.get("username", "unknown")
    )
    # FIX #13: accent_color puede ser 0 (negro puro) — es falsy pero es un color válido
    # antes: if data.get("accent_color")  →  0 se mostraba como "—"
    # ahora: comparar con None explícito
    accent = (
        f"#{data['accent_color']:06x}" if data.get("accent_color") is not None else "—"
    )

    embed: dict = {
        "title":     f"Discord — {tag}",
        "color":     0x5865F2,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer":    {"text": f"Noob Scraper • snowflake epoch ms: {data['snowflake_ms']}"},
        "fields": [
            {"name": "User ID",      "value": f"`{data['id']}`",              "inline": True},
            {"name": "Global Name",  "value": data.get("global_name") or "—", "inline": True},
            {"name": "Bot",          "value": str(data.get("bot", False)),     "inline": True},
            {"name": "Created At",   "value": data["created_at"],             "inline": False},
            {"name": "Flags",        "value": flags_str,                      "inline": False},
            {"name": "Accent Color", "value": accent,                         "inline": True},
            # FIX #17: "Avatar" se agrega abajo dentro del if data.get("avatar_url")
            # Antes estaba aquí Y en el bloque condicional → embed mostraba Avatar dos veces
        ],
    }

    if data.get("avatar_url"):
        embed["thumbnail"] = {"url": data["avatar_url"]}
        embed["fields"].append({
            "name": "Avatar", "value": f"[Link]({data['avatar_url']})", "inline": True
        })
    if data.get("banner_url"):
        embed["image"] = {"url": data["banner_url"]}
        embed["fields"].append({
            "name": "Banner", "value": f"[Link]({data['banner_url']})", "inline": True
        })

    return embed


def telegram_embed(data: dict) -> dict:
    if "error" in data:
        return {
            "title":       "❌ Telegram Lookup",
            "description": f"`{data['error']}`",
            "color":       0xFF4444,
        }

    name_parts = [x for x in [data.get("first_name"), data.get("last_name")] if x]
    full_name  = " ".join(name_parts) or "—"
    uname      = f"@{data['username']}" if data.get("username") else "No username"

    embed: dict = {
        "title":     f"Telegram — {full_name}",
        "color":     0x229ED9,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer":    {"text": "Noob Scraper • Telegram"},
        "fields": [
            {"name": "User ID",  "value": f"`{data['id']}`",              "inline": True},
            {"name": "Username", "value": uname,                          "inline": True},
            {"name": "Type",     "value": data.get("type") or "—",        "inline": True},
            {"name": "Is Bot",   "value": str(data.get("is_bot", False)), "inline": True},
            {"name": "Bio",      "value": data.get("bio") or "—",         "inline": False},
        ],
    }

    if data.get("linked_chat"):
        embed["fields"].append({
            "name": "Linked Chat", "value": str(data["linked_chat"]), "inline": True
        })
    if data.get("photo_url"):
        embed["thumbnail"] = {"url": data["photo_url"]}
        embed["fields"].append({
            "name": "Photo", "value": f"[Link]({data['photo_url']})", "inline": True
        })

    return embed
