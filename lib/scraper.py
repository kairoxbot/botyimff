# lang: Python 3.11+, file: lib/scraper.py
# target: Vercel serverless
# deps: requests

import os
import requests
from datetime import datetime, timezone

DISCORD_TOKEN  = os.environ.get("DISCORD_TOKEN", "")
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
LEAKCHECK_KEY  = os.environ.get("LEAKCHECK_KEY", "")

FLAGS_MAP = {
    1 << 0:  "Discord Staff",
    1 << 1:  "Partner",
    1 << 2:  "HypeSquad Events",
    1 << 3:  "Bug Hunter Lvl 1",
    1 << 6:  "HypeSquad Bravery",
    1 << 7:  "HypeSquad Brilliance",
    1 << 8:  "HypeSquad Balance",
    1 << 9:  "Early Supporter",
    1 << 14: "Bug Hunter Lvl 2",
    1 << 16: "Verified Bot",
    1 << 17: "Early Verified Bot Dev",
    1 << 18: "Moderator Programs Alumni",
    1 << 19: "Certified Moderator",
    1 << 22: "Active Developer",
}

NITRO_MAP = {
    0: "❌ None",
    1: "Nitro Classic",
    2: "✅ Nitro",
    3: "Nitro Basic",
}

def _snowflake_to_dt(snowflake: int) -> datetime:
    ms = (snowflake >> 22) + 1420070400000
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc)

def scrape_discord_user(user_id) -> dict:
    user_id = int(user_id)
    headers = {"Authorization": f"Bot {DISCORD_TOKEN}"}
    try:
        resp = requests.get(
            f"https://discord.com/api/v10/users/{user_id}",
            headers=headers,
            timeout=5
        )
    except requests.RequestException as e:
        return {"error": str(e)}

    if resp.status_code == 404: return {"error": "user_not_found"}
    if resp.status_code == 401: return {"error": "bad_token"}
    if resp.status_code != 200: return {"error": f"http_{resp.status_code}"}

    d = resp.json()

    avatar_hash = d.get("avatar")
    avatar_ext  = "gif" if avatar_hash and avatar_hash.startswith("a_") else "png"

    if not avatar_hash:
        discriminator = d.get("discriminator", "0")
        default_idx   = int(discriminator) % 5 if (discriminator and discriminator != "0") else (int(d["id"]) >> 22) % 6
        avatar_url    = f"https://cdn.discordapp.com/embed/avatars/{default_idx}.png"
    else:
        avatar_url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.{avatar_ext}?size=4096"

    banner_hash = d.get("banner")
    banner_ext  = "gif" if banner_hash and banner_hash.startswith("a_") else "png"
    banner_url  = (
        f"https://cdn.discordapp.com/banners/{user_id}/{banner_hash}.{banner_ext}?size=4096"
        if banner_hash else None
    )

    public_flags = d.get("public_flags", 0)
    premium_type = d.get("premium_type", 0)
    created_at   = _snowflake_to_dt(user_id)

    return {
        "id":            str(user_id),
        "username":      d.get("username"),
        "global_name":   d.get("global_name"),
        "discriminator": d.get("discriminator", "0"),
        "bot":           d.get("bot", False),
        "system":        d.get("system", False),
        "accent_color":  d.get("accent_color"),
        "avatar_url":    avatar_url,
        "avatar_hash":   avatar_hash,
        "banner_url":    banner_url,
        "flags":         [v for k, v in FLAGS_MAP.items() if public_flags & k],
        "public_flags":  public_flags,
        "nitro":         NITRO_MAP.get(premium_type, "Unknown"),
        "created_at":    created_at.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "snowflake_ms":  (user_id >> 22) + 1420070400000,
    }

def scrape_hudson_rock(username: str) -> dict:
    if not username:
        return {"error": "no_username"}
    try:
        resp = requests.get(
            "https://cavalier.hudsonrock.com/api/json/v2/osint-tools/search-by-username",
            params={"username": username},
            timeout=7
        )
        if resp.status_code != 200:
            return {"error": f"http_{resp.status_code}"}
        data     = resp.json()
        stealers = data.get("stealers", [])
        return {
            "total":    data.get("total", len(stealers)),
            "stealers": stealers[:4],
            "message":  data.get("message", ""),
        }
    except Exception as e:
        return {"error": str(e)}

def scrape_leakcheck(username: str) -> dict:
    if not LEAKCHECK_KEY:
        return {"error": "no_key"}
    if not username:
        return {"error": "no_username"}
    try:
        resp = requests.get(
            f"https://leakcheck.io/api/v2/query/{username}",
            params={"type": "username"},
            headers={"X-API-Key": LEAKCHECK_KEY},
            timeout=7
        )
        if resp.status_code == 404:
            return {"found": False, "total": 0, "sources": []}
        if resp.status_code != 200:
            return {"error": f"http_{resp.status_code}"}
        data = resp.json()
        return {
            "found":   data.get("found", False),
            "total":   data.get("total", 0),
            "sources": data.get("sources", [])[:12],
        }
    except Exception as e:
        return {"error": str(e)}

def get_avatar_history(user_id) -> dict:
    try:
        resp = requests.get(
            "https://discord.id/api/lookup",
            params={"snowflake": int(user_id)},
            timeout=5
        )
        if resp.status_code == 200:
            data = resp.json()
            return {
                "avatars":   data.get("avatars", [])[:8],
                "usernames": data.get("usernames", [])[:8],
            }
        return {"error": f"http_{resp.status_code}"}
    except Exception as e:
        return {"error": str(e)}

def scrape_telegram_user(user_id) -> dict:
    user_id = int(user_id)
    base    = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

    try:
        resp = requests.get(f"{base}/getChat", params={"chat_id": user_id}, timeout=4)
        data = resp.json()
    except requests.RequestException as e:
        return {"error": str(e)}

    if not data.get("ok"):
        return {"error": data.get("description", "unknown_tg_error")}

    chat = data["result"]

    photo_url = None
    try:
        if user_id > 0:
            pr = requests.get(
                f"{base}/getUserProfilePhotos",
                params={"user_id": user_id, "limit": 1},
                timeout=3
            ).json()
            if pr.get("ok") and pr["result"]["total_count"] > 0:
                file_id = pr["result"]["photos"][0][-1]["file_id"]
                fr      = requests.get(f"{base}/getFile", params={"file_id": file_id}, timeout=3).json()
                if fr.get("ok"):
                    photo_url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{fr['result']['file_path']}"
        else:
            chat_photo = chat.get("photo")
            if chat_photo and chat_photo.get("big_file_id"):
                fr = requests.get(
                    f"{base}/getFile",
                    params={"file_id": chat_photo["big_file_id"]},
                    timeout=3
                ).json()
                if fr.get("ok"):
                    photo_url = f"https://api.telegram.org/file/bot{TELEGRAM_TOKEN}/{fr['result']['file_path']}"
    except Exception:
        pass

    return {
        "id":          str(user_id),
        "type":        chat.get("type"),
        "first_name":  chat.get("first_name"),
        "last_name":   chat.get("last_name"),
        "username":    chat.get("username"),
        "bio":         chat.get("bio"),
        "is_bot":      chat.get("is_bot", False),
        "photo_url":   photo_url,
        "linked_chat": chat.get("linked_chat_id"),
    }
