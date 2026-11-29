# lang: Python 3.11+, file: lib/embeds.py
# embed builders para Discord interactions

from datetime import datetime, timezone

def discord_embed(data: dict) -> dict:
    if "error" in data:
        return {
            "title":       "❌ Discord Lookup",
            "description": f"`{data['error']}`",
            "color":       0xFF4444,
        }

    flags_str = "\n".join(f"• {f}" for f in data["flags"]) or "None"
    disc = data.get("discriminator", "0")
    tag  = (
        f"{data['username']}#{disc}"
        if disc and disc != "0"
        else data.get("username", "unknown")
    )
    accent = f"#{data['accent_color']:06x}" if data.get("accent_color") is not None else "—"

    embed: dict = {
        "title":     f"Discord — {tag}",
        "color":     0x5865F2,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer":    {"text": f"Noob Scraper • snowflake ms: {data['snowflake_ms']}"},
        "fields": [
            {"name": "User ID",      "value": f"`{data['id']}`",              "inline": True},
            {"name": "Global Name",  "value": data.get("global_name") or "—", "inline": True},
            {"name": "Bot",          "value": str(data.get("bot", False)),     "inline": True},
            {"name": "Created At",   "value": data["created_at"],             "inline": False},
            {"name": "Nitro",        "value": data.get("nitro", "—"),         "inline": True},
            {"name": "Accent Color", "value": accent,                         "inline": True},
            {"name": "Flags",        "value": flags_str,                      "inline": False},
        ],
    }

    if data.get("avatar_url"):
        embed["thumbnail"] = {"url": data["avatar_url"]}
        embed["fields"].append({"name": "Avatar", "value": f"[Link]({data['avatar_url']})", "inline": True})
    if data.get("banner_url"):
        embed["image"] = {"url": data["banner_url"]}
        embed["fields"].append({"name": "Banner", "value": f"[Link]({data['banner_url']})", "inline": True})

    return embed


def osint_embed(username: str, hr_data: dict, lc_data: dict) -> dict:
    fields = []

    # ── Hudson Rock ──
    if "error" in hr_data:
        fields.append({
            "name":   "🔴 Stealer Logs (Hudson Rock)",
            "value":  f"`{hr_data['error']}`",
            "inline": False,
        })
    else:
        total    = hr_data.get("total", 0)
        stealers = hr_data.get("stealers", [])
        if total == 0:
            fields.append({
                "name":   "🟢 Stealer Logs (Hudson Rock)",
                "value":  "No logs found — clean",
                "inline": False,
            })
        else:
            fields.append({
                "name":   f"🔴 Stealer Logs (Hudson Rock) — {total} found",
                "value":  f"Showing {min(len(stealers), 4)} of {total}",
                "inline": False,
            })
            for i, s in enumerate(stealers[:4], 1):
                logins  = s.get("top_logins", [])
                login   = logins[0] if logins else "—"
                os_name = s.get("operating_system", "—")
                ip      = s.get("ip", "—")
                date    = s.get("date_uploaded", "—")
                av      = ", ".join(s.get("antiviruses", [])) or "None"
                val = (
                    f"**Date:** {date}\n"
                    f"**OS:** {os_name}\n"
                    f"**IP:** `{ip}`\n"
                    f"**Login:** `{login}`\n"
                    f"**AV:** {av}"
                )
                fields.append({
                    "name":   f"Log #{i}",
                    "value":  val[:1024],
                    "inline": True,
                })

    # ── LeakCheck ──
    if "error" in lc_data:
        err = lc_data["error"]
        if err == "no_key":
            fields.append({
                "name":   "⚠️ Breach Data (LeakCheck)",
                "value":  "No API key — set `LEAKCHECK_KEY` in Vercel env",
                "inline": False,
            })
        else:
            fields.append({
                "name":   "🔴 Breach Data (LeakCheck)",
                "value":  f"`{err}`",
                "inline": False,
            })
    else:
        total   = lc_data.get("total", 0)
        sources = lc_data.get("sources", [])
        if not lc_data.get("found") or total == 0:
            fields.append({
                "name":   "🟢 Breach Data (LeakCheck)",
                "value":  "Not found in any breach database",
                "inline": False,
            })
        else:
            src_list = "\n".join(f"• {s}" for s in sources[:12]) or "—"
            fields.append({
                "name":   f"🔴 Breach Data (LeakCheck) — {total} breaches",
                "value":  src_list[:1024],
                "inline": False,
            })

    return {
        "title":     f"OSINT — {username}",
        "color":     0xFF8C00,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer":    {"text": "Noob Scraper • Hudson Rock + LeakCheck"},
        "fields":    fields,
    }


def history_embed(dc_data: dict, hist_data: dict) -> dict:
    fields = []
    user_id = dc_data.get("id", "")

    if "error" in hist_data or (not hist_data.get("avatars") and not hist_data.get("usernames")):
        # history API unavailable — show current avatar + cdn link
        avatar_hash = dc_data.get("avatar_hash")
        if avatar_hash:
            cdn_history = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.png?size=4096"
            fields.append({
                "name":   "Current Avatar",
                "value":  f"[Link]({cdn_history})",
                "inline": True,
            })
        fields.append({
            "name":   "History Tracking",
            "value":  "Not indexed yet — history builds over time as the user is looked up",
            "inline": False,
        })
    else:
        # avatar history
        avatars = hist_data.get("avatars", [])
        if avatars:
            links = "\n".join(
                f"• [{a.get('hash', 'avatar')[:8]}…]({a.get('url', '#')}) — {a.get('date', '—')}"
                if isinstance(a, dict) else f"• `{str(a)[:40]}`"
                for a in avatars[:8]
            )
            fields.append({
                "name":   f"Avatar History ({len(avatars)} entries)",
                "value":  links[:1024],
                "inline": False,
            })

        # username history
        usernames = hist_data.get("usernames", [])
        if usernames:
            unames = "\n".join(
                f"• {u.get('username', u) if isinstance(u, dict) else u} — {u.get('date', '—') if isinstance(u, dict) else ''}"
                for u in usernames[:8]
            )
            fields.append({
                "name":   f"Username History ({len(usernames)} entries)",
                "value":  unames[:1024],
                "inline": False,
            })

    return {
        "title":     f"History — {dc_data.get('username', user_id)}",
        "color":     0x57F287,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "footer":    {"text": "Noob Scraper • discord.id"},
        "fields":    fields,
    }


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
        embed["fields"].append({"name": "Linked Chat", "value": str(data["linked_chat"]), "inline": True})
    if data.get("photo_url"):
        embed["thumbnail"] = {"url": data["photo_url"]}
        embed["fields"].append({"name": "Photo", "value": f"[Link]({data['photo_url']})", "inline": True})

    return embed
