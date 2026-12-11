                                           

import os
import re
import sys
import json
import time
import threading
import webbrowser
import urllib.request
import xml.etree.ElementTree as ET
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

STEAM_ID = "76561198777050284"
UPDATE_EVERY = 30           

os.chdir(os.path.dirname(os.path.abspath(__file__)))

KEY = os.environ.get("STEAM_API_KEY", "")
if not KEY and os.path.exists("steam_key.txt"):
    KEY = open("steam_key.txt", encoding="utf-8").read().strip()

PERSONA = {0: "offline", 1: "online", 2: "busy", 3: "away", 4: "snooze", 5: "trade", 6: "play"}

def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(request, timeout=20).read()

def last_segment(url):
    return (url or "").rstrip("/").split("/")[-1]

def minutes_from_message(message):
                                                                                         
    if not re.search(r"last online", message, re.I):
        return None
    units = {"day": 1440, "hr": 60, "min": 1}
    return sum(int(n) * units[u.lower()] for n, u in re.findall(r"(\d+)\s*(day|hr|min)", message, re.I))

def parse_xml(xml_text):
                                                                                  
    root = ET.fromstring(xml_text)
    text = lambda path: (root.findtext(path) or "").strip()

    if not text("steamID"):
        raise ValueError("профиль не найден")

    now = int(time.time())
    game = text("inGameInfo/gameName")
    online_state = text("onlineState")
    minutes_ago = minutes_from_message(text("stateMessage"))

    played = root.findall("mostPlayedGames/mostPlayedGame")
    number = lambda value: float((value or "0").replace(",", "") or 0)

    return {
        "name": text("steamID"),
        "avatar": text("avatarFull"),
        "state": "in-game" if game else online_state,
        "persona": "in-game" if game else online_state,
        "privacy": text("privacyState") or "public",
        "game": game,
        "gameId": last_segment(text("inGameInfo/gameLink")) if game else "",
        "gameIcon": text("inGameInfo/gameIcon"),
        "lastOnline": now - minutes_ago * 60 if minutes_ago is not None else None,
        "playtime": {last_segment(m.findtext("gameLink")): number(m.findtext("hoursOnRecord")) for m in played},
        "hours2w": round(sum(number(m.findtext("hoursPlayed")) for m in played), 1),
        "recent": [
            {"id": last_segment(m.findtext("gameLink")), "n": (m.findtext("gameName") or "").strip(),
             "h": number(m.findtext("hoursOnRecord"))}
            for m in played[:3]
        ],
        "updated": now,
    }

def from_api():
                                                                                                 
    base = "https://api.steampowered.com/"
    player = json.loads(get(f"{base}ISteamUser/GetPlayerSummaries/v2/?key={KEY}&steamids={STEAM_ID}"))["response"]["players"][0]
    owned = json.loads(get(f"{base}IPlayerService/GetOwnedGames/v1/?key={KEY}&steamid={STEAM_ID}")).get("response", {}).get("games", [])
    recent = json.loads(get(f"{base}IPlayerService/GetRecentlyPlayedGames/v1/?key={KEY}&steamid={STEAM_ID}")).get("response", {}).get("games", [])

    game = player.get("gameextrainfo", "")
    game_id = str(player.get("gameid", "")) if game else ""
    persona = PERSONA.get(player.get("personastate", 0), "online")

    return {
        "name": player["personaname"],
        "avatar": player["avatarfull"],
        "state": "in-game" if game else persona,
        "persona": "in-game" if game else persona,
        "privacy": "public" if player.get("communityvisibilitystate") == 3 else "private",
        "game": game,
        "gameId": game_id,
        "gameIcon": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{game_id}/capsule_184x69.jpg" if game_id else "",
        "lastOnline": player.get("lastlogoff"),
        "playtime": {str(g["appid"]): round(g.get("playtime_forever", 0) / 60, 1) for g in owned},
        "hours2w": round(sum(g.get("playtime_2weeks", 0) for g in recent) / 60, 1),
        "recent": [{"id": str(g["appid"]), "n": g.get("name", ""), "h": round(g.get("playtime_forever", 0) / 60, 1)} for g in recent[:3]],
        "updated": int(time.time()),
    }

def fetch_steam():
                                                                
    if KEY:
        try:
            return from_api()
        except Exception as error:
            print("API не сработал, беру публичный профиль:", error)
    return parse_xml(get(f"https://steamcommunity.com/profiles/{STEAM_ID}/?xml=1"))

def update():
    try:
        data = fetch_steam()
        with open("steam.json", "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False)
        print("Steam:", data["name"], "|", data["game"] or data["persona"])
    except Exception as error:
        print("Не удалось обновить Steam:", error)

def update_forever():
    while True:
        time.sleep(UPDATE_EVERY)
        update()

class Handler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    # Steam data is refreshed by steam_bot.py; this server only serves the cached steam.json.
    for port in (8000, 8001, 8765):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit("Не нашёл свободный порт")

    url = f"http://localhost:{port}"
    print("Сайт:", url, "(закрой окно, чтобы остановить)")
    webbrowser.open(url)
    server.serve_forever()
