import json
import os
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID = os.getenv("GUILD_ID", "").strip()
DEV_USER_ID = os.getenv("DEV_USER_ID", "").strip()
BRAND_NAME = os.getenv("BRAND_NAME", "YOUR BRAND").strip()

BASE_DIR = Path(__file__).parent
DATA_FILE = BASE_DIR / "rto_data.json"
START_TIME = time.time()
HEALTH_BODY = b"RTO Bot is running"

STATE_NAMES = {
    "AN": "Andaman & Nicobar Islands",
    "AP": "Andhra Pradesh",
    "AR": "Arunachal Pradesh",
    "AS": "Assam",
    "BR": "Bihar",
    "CG": "Chhattisgarh",
    "CH": "Chandigarh",
    "DD": "Dadra & Nagar Haveli and Daman & Diu",
    "DL": "Delhi",
    "DN": "Dadra & Nagar Haveli and Daman & Diu",
    "GA": "Goa",
    "GJ": "Gujarat",
    "HP": "Himachal Pradesh",
    "HR": "Haryana",
    "JH": "Jharkhand",
    "JK": "Jammu & Kashmir",
    "KA": "Karnataka",
    "KL": "Kerala",
    "LA": "Ladakh",
    "LD": "Lakshadweep",
    "MH": "Maharashtra",
    "ML": "Meghalaya",
    "MN": "Manipur",
    "MP": "Madhya Pradesh",
    "MZ": "Mizoram",
    "NL": "Nagaland",
    "OD": "Odisha",
    "OR": "Odisha",
    "PB": "Punjab",
    "PY": "Puducherry",
    "RJ": "Rajasthan",
    "SK": "Sikkim",
    "TN": "Tamil Nadu",
    "TR": "Tripura",
    "TS": "Telangana",
    "TG": "Telangana",
    "UK": "Uttarakhand",
    "UA": "Uttarakhand",
    "UP": "Uttar Pradesh",
    "WB": "West Bengal",
}

LEGACY_TO_MODERN = {"OR": "OD", "UA": "UK", "TS": "TG"}
STATE_ALIASES = {
    "OD": ["OD", "OR"],
    "OR": ["OR", "OD"],
    "UK": ["UK", "UA"],
    "UA": ["UA", "UK"],
    "TG": ["TG", "TS"],
    "TS": ["TS", "TG"],
}


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(HEALTH_BODY)))
        self.end_headers()
        self.wfile.write(HEALTH_BODY)

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(HEALTH_BODY)))
        self.end_headers()

    def log_message(self, format, *args):
        return


def start_health_server():
    port = int(os.getenv("PORT") or "10000")
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    print(f"Health-check server listening on 0.0.0.0:{port}")


def load_rto_data() -> dict:
    if not DATA_FILE.exists():
        print(f"Warning: {DATA_FILE.name} nahi mili! Empty directory use ho rahi hai.")
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError as e:
        print(f"Warning: {DATA_FILE.name} me JSON syntax error hai ({e}).")
        return {}


RTO_DATA: dict = load_rto_data()


def find_rto_entry(state_code: str, rto_num: str) -> tuple[str, Optional[dict]]:
    rto_num = rto_num.zfill(2)
    candidates = STATE_ALIASES.get(state_code, [state_code])
    for st in candidates:
        key = f"{st}-{rto_num}"
        if key in RTO_DATA:
            return key, RTO_DATA[key]
    modern = LEGACY_TO_MODERN.get(state_code, state_code)
    return f"{modern}-{rto_num}", None


def parse_plate(raw_input: str) -> Optional[dict]:
    cleaned = re.sub(r"[^A-Z0-9]", "", raw_input.upper())

    # Bharat Series (BH) e.g. 22BH1234AA
    bh_match = re.fullmatch(r"(\d{2})BH(\d{4})([A-Z]{1,2})", cleaned)
    if bh_match:
        yr, digits, suffix = bh_match.groups()
        if int(digits) == 0:
            return None
        return {
            "normalized": cleaned,
            "formatted": f"{yr} BH {digits} {suffix}",
            "plate_type": "Bharat Series (BH)",
            "state_label": "All-India (BH)",
            "state_code": None,
            "rto_num": None,
            "is_bh": True,
        }

    # Standard State Registration e.g. OD02AR6777 / DL1CAB1234 / MH121234
    std_match = re.fullmatch(r"([A-Z]{2})(\d{1,2})([A-Z]{0,3})(\d{1,4})", cleaned)
    if not std_match:
        return None

    state, num, series, digits = std_match.groups()
    if state not in STATE_NAMES or int(digits) == 0:
        return None

    rto_num = num.zfill(2)
    digits_fmt = digits.zfill(4)
    parts = [state, rto_num]
    if series:
        parts.append(series)
    parts.append(digits_fmt)

    modern_state = LEGACY_TO_MODERN.get(state, state)
    return {
        "normalized": cleaned,
        "formatted": " ".join(parts),
        "plate_type": "Standard State Registration",
        "state_label": f"{STATE_NAMES[state]} ({modern_state})",
        "state_code": state,
        "rto_num": rto_num,
        "is_bh": False,
    }


def add_profile_footer(embed: discord.Embed, bot_user: Optional[discord.ClientUser]) -> None:
    dev_mention = f"<@{DEV_USER_ID}>" if DEV_USER_ID.isdigit() else f"@{BRAND_NAME}"
    bot_mention = f"<@{bot_user.id}>" if bot_user else "Bot"
    embed.add_field(
        name="👑 Developer",
        value=f"➡️ {dev_mention}\n`</>` Tap to open profile",
        inline=True,
    )
    embed.add_field(
        name="🤖 Bot",
        value=f"➡️ {bot_mention}\n✅ Tap to open profile",
        inline=True,
    )
    embed.set_footer(text=f"📋 Tap the code block to copy • ⚡ Powered by {BRAND_NAME}")


def format_rto_embed(title: str, subtitle: str, lines: list[str], note: str = "") -> discord.Embed:
    body_lines = [
        "╔═════════════════════════════════════╗",
        "║      VEHICLE / RTO INFO LOOKUP      ║",
        "╚═════════════════════════════════════╝",
        "",
        *lines,
        "",
        "───────────────────────────────────────",
        "Source: Local RTO Directory (MoRTH/NIC)",
        f"⚡ Powered by {BRAND_NAME}",
    ]
    code_block = "```\n" + "\n".join(body_lines) + "\n```"
    extra = f"\n{note}" if note else ""
    return discord.Embed(
        title=title,
        description=f"{subtitle}\n{code_block}{extra}",
        color=0x5865F2,
    )


class RTOBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        if GUILD_ID.isdigit():
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            print(f"Slash commands synced to guild: {GUILD_ID}")
        else:
            await self.tree.sync()
            print("Slash commands synced globally (can take up to 1 hour).")


bot = RTOBot()


@bot.event
async def on_ready():
    print(f"Logged in as {bot.user} | Loaded RTO entries: {len(RTO_DATA)}")


@bot.tree.command(name="vehicle", description="Offline vehicle plate / RTO directory lookup")
@app_commands.describe(plate="Vehicle number, e.g. OD02AR6777 ya 22BH1234AA")
async def vehicle(interaction: discord.Interaction, plate: str):
    parsed = parse_plate(plate)
    if not parsed:
        await interaction.response.send_message(
            f"❌ Invalid plate format: `{plate}`. Example: `OD02AR6777`, `DL1CAB1234`, ya `22BH1234AA`.",
            ephemeral=True,
        )
        return

    if parsed["is_bh"]:
        rto_code = "BH (All-India)"
        office_name = "All-India BH Series"
        raw_name = "N/A"
        category = "bharat_series"
        vahan_id = "N/A"
    else:
        matched_key, info = find_rto_entry(parsed["state_code"], parsed["rto_num"])
        if info:
            rto_code = info.get("legacy_code", matched_key)
            office_name = info.get("office_name", "N/A")
            raw_name = info.get("raw_name", "N/A")
            category = info.get("category", "registration_office")
            vahan_id = info.get("vahan_office_id", "N/A")
        else:
            rto_code = matched_key
            office_name = "Not in local directory"
            raw_name = "N/A"
            category = "N/A"
            vahan_id = "N/A"

    lines = [
        f"Formatted Plate : {parsed['formatted']}",
        f"Normalized RC   : {parsed['normalized']}",
        f"Plate Type      : {parsed['plate_type']}",
        f"State           : {parsed['state_label']}",
        "",
        "───────── RTO OFFICE DETAILS ──────────",
        f"RTO Code        : {rto_code}",
        f"Office Name     : {office_name}",
        f"Raw Name        : {raw_name}",
        f"Category        : {category}",
        f"Vahan Office ID : {vahan_id}",
    ]

    note = "📁 *Mode: Offline RTO Directory (owner-level RC details included nahi hain)*"
    embed = format_rto_embed(
        title=f"Vehicle Info — {parsed['normalized']} 💎",
        subtitle="⭐ **Official RTO Directory Result** ✅",
        lines=lines,
        note=note,
    )
    add_profile_footer(embed, bot.user)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="rto", description="Search RTO office by code or city name")
@app_commands.describe(query="RTO code (e.g. OD-02, OR02) ya city name (e.g. Bhubaneswar)")
async def rto(interaction: discord.Interaction, query: str):
    q = query.strip()
    code_match = re.fullmatch(r"([A-Za-z]{2})[\s\-_]*(\d{1,2})", q)

    if code_match:
        st, num = code_match.group(1).upper(), code_match.group(2).zfill(2)
        if st not in STATE_NAMES:
            await interaction.response.send_message(
                f"❌ Unknown state code: `{st}`", ephemeral=True
            )
            return

        matched_key, info = find_rto_entry(st, num)
        if not info:
            await interaction.response.send_message(
                f"⚠️ `{matched_key}` local `rto_data.json` me nahi mila.", ephemeral=True
            )
            return

        modern_st = LEGACY_TO_MODERN.get(st, st)
        lines = [
            f"Query           : {q.upper()}",
            f"State           : {STATE_NAMES[st]} ({modern_st})",
            "",
            "───────── RTO OFFICE DETAILS ──────────",
            f"RTO Code        : {info.get('legacy_code', matched_key)}",
            f"Office Name     : {info.get('office_name', 'N/A')}",
            f"Raw Name        : {info.get('raw_name', 'N/A')}",
            f"Category        : {info.get('category', 'registration_office')}",
            f"Vahan Office ID : {info.get('vahan_office_id', 'N/A')}",
        ]
        embed = format_rto_embed(
            title=f"RTO Info — {matched_key} 💎",
            subtitle="⭐ **Official RTO Directory Result** ✅",
            lines=lines,
        )
        add_profile_footer(embed, bot.user)
        await interaction.response.send_message(embed=embed)
        return

    q_low = q.lower()
    matches = []
    for key, info in RTO_DATA.items():
        haystack = " ".join([
            key,
            str(info.get("legacy_code", "")),
            str(info.get("office_name", "")),
            str(info.get("raw_name", "")),
        ]).lower()
        if q_low in haystack:
            matches.append((key, info.get("office_name", "N/A")))

    if not matches:
        await interaction.response.send_message(
            f"⚠️ `{q}` ke liye koi RTO entry nahi mili.", ephemeral=True
        )
        return

    lines = [
        f"Search Query    : {q}",
        f"Matches Shown   : {min(len(matches), 10)} / {len(matches)}",
        "",
    ]
    for key, name in matches[:10]:
        lines.append(f"{key:<7} : {name}")

    embed = format_rto_embed(
        title=f"RTO Search — {q} 💎",
        subtitle="⭐ **Matching Local Directory Entries** ✅",
        lines=lines,
    )
    add_profile_footer(embed, bot.user)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="stats", description="Show offline RTO database stats and bot uptime")
async def stats(interaction: discord.Interaction):
    uptime_sec = int(time.time() - START_TIME)
    hrs, rem = divmod(uptime_sec, 3600)
    mins, secs = divmod(rem, 60)
    unique_states = len({k.split("-")[0] for k in RTO_DATA.keys() if "-" in k})
    ping_ms = round(bot.latency * 1000)

    lines = [
        f"Loaded RTOs     : {len(RTO_DATA)}",
        f"States / UTs    : {unique_states}",
        f"Gateway Ping    : {ping_ms} ms",
        f"Uptime          : {hrs}h {mins}m {secs}s",
        "Mode            : Offline (No API)",
    ]
    embed = format_rto_embed(
        title="Bot Status & Directory Stats",
        subtitle="✅ **Online (Offline Lookup Mode)**",
        lines=lines,
    )
    add_profile_footer(embed, bot.user)
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="reload", description="Reload rto_data.json without restarting (Dev only)")
async def reload_data(interaction: discord.Interaction):
    if not DEV_USER_ID.isdigit() or str(interaction.user.id) != DEV_USER_ID:
        await interaction.response.send_message(
            "❌ Ye command sirf bot developer ke liye hai.", ephemeral=True
        )
        return

    global RTO_DATA
    RTO_DATA = load_rto_data()
    await interaction.response.send_message(
        f"✅ `rto_data.json` reload ho gayi. Total entries: **{len(RTO_DATA)}**",
        ephemeral=True,
    )


if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("DISCORD_TOKEN environment variable set nahi hai!")
    start_health_server()
    bot.run(TOKEN)
