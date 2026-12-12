                                                                        
import base64
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

STEAM_ID = "76561198777050284"
REPO = "rockstar24868-tech/skeeTLse"
BRANCH = "main"
POLL_SECONDS = 60
API = "https://api.steampowered.com"
GITHUB_FILE = f"https://api.github.com/repos/{REPO}/contents/steam.json"
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

def read_secret(filename, env_name):
    value = os.environ.get(env_name, "").strip()
    path = os.path.join(ROOT, filename)
    if not value and os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            value = f.read().strip()
    return value

def get_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "skeeTLse-Steam"})
    with urllib.request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))

def steam_data(api_key):
    base = API + "/"
    player_url = f"{base}ISteamUser/GetPlayerSummaries/v2/?key={api_key}&steamids={STEAM_ID}"
    players = get_json(player_url).get("response", {}).get("players", [])
    if not players:
        raise RuntimeError("Steam не вернул профиль")
    p = players[0]

    recent_url = f"{base}IPlayerService/GetRecentlyPlayedGames/v1/?key={api_key}&steamid={STEAM_ID}&count=5"
    recent_games = get_json(recent_url).get("response", {}).get("games", []) or []

    owned_url = f"{base}IPlayerService/GetOwnedGames/v1/?key={api_key}&steamid={STEAM_ID}&include_appinfo=1"
    try:
        owned_games = get_json(owned_url).get("response", {}).get("games", []) or []
    except Exception:
        owned_games = []

    game = p.get("gameextrainfo", "")
    appid = str(p.get("gameid", "")) if game else ""
    persona = {0: "offline", 1: "online", 2: "busy", 3: "away",
               4: "snooze", 5: "trade", 6: "play"}.get(p.get("personastate", 0), "online")

    return {
        "name": p.get("personaname", ""),
        "avatar": p.get("avatarfull", ""),
        "state": "in-game" if game else persona,
        "persona": persona,
        "privacy": "public" if p.get("communityvisibilitystate") == 3 else "private",
        "game": game,
        "gameId": appid,
        "gameIcon": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/capsule_184x69.jpg" if appid else "",
        "lastOnline": p.get("lastlogoff"),
        "playtime": {str(g["appid"]): round(g.get("playtime_forever", 0) / 60, 1) for g in owned_games},
        "hours2w": round(sum(g.get("playtime_2weeks", 0) for g in recent_games) / 60, 1),
        "_recentApi": recent_games,
        "recent": [],
        "updated": int(time.time()),
    }

def cs2_is_running():
    try:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq cs2.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        return any(line.strip().lower().startswith('"cs2.exe"') for line in result.stdout.splitlines())
    except Exception:
        return False

def github_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "skeeTLse-Steam-Bridge",
    }

def publish(token, payload):
    headers = github_headers(token)
    current = get_json(GITHUB_FILE + f"?ref={BRANCH}", headers)
    sha = current["sha"]

    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    body = {
        "message": "Update live Steam status",
        "content": base64.b64encode(raw).decode("ascii"),
        "sha": sha,
        "branch": BRANCH,
    }
    request = urllib.request.Request(
        GITHUB_FILE,
        data=json.dumps(body).encode("utf-8"),
        headers={**headers, "Content-Type": "application/json"},
        method="PUT",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()

def signature(data):
    stable = {key: value for key, value in data.items() if key != "updated"}
    return json.dumps(stable, ensure_ascii=False, sort_keys=True)

def update_launch_history(data):
    """Move a game into recent activity only after it stops being the current game."""
    history_path = os.path.join(ROOT, "steam_history.json")
    active_path = os.path.join(ROOT, "steam_active_game.json")

    try:
        with open(history_path, encoding="utf-8") as f:
            history = json.load(f)
        if not isinstance(history, list):
            history = []
    except (OSError, ValueError):
        history = []

    try:
        with open(active_path, encoding="utf-8") as f:
            active = json.load(f)
        if not isinstance(active, dict):
            active = {}
    except (OSError, ValueError):
        active = {}

    game = str(data.get("game") or "").strip()
    appid = str(data.get("gameId") or "").strip()
    now = int(time.time())

    def finish_active(item):
        old_id = str(item.get("id") or "").strip()
        if not old_id:
            return
        finished = {
            "id": old_id,
            "n": str(item.get("n") or "Игра"),
            "seen": int(item.get("seen") or now),
            "ended": now,
        }
        nonlocal history
        history = [entry for entry in history if str(entry.get("id")) != old_id]
        history.insert(0, finished)

    # A new current game means the previous one has ended.
    if appid:
        if str(active.get("id") or "") != appid:
            finish_active(active)
            active = {"id": appid, "n": game or "Игра", "started": now, "seen": now}
        else:
            active["n"] = game or active.get("n") or "Игра"
            active["seen"] = now
    elif active.get("id"):
        # No game is currently reported: move the last active title to history.
        finish_active(active)
        active = {}

    # Remove the currently running game from old history left by the previous
    # version, so it only appears in the main profile status until it ends.
    if appid:
        history = [entry for entry in history if str(entry.get("id")) != appid]

    history = history[:10]
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    with open(active_path, "w", encoding="utf-8") as f:
        json.dump(active, f, ensure_ascii=False, indent=2)

    recent_api = {str(g.get("appid")): g for g in data.get("_recentApi", [])}
    ordered_ids = []
    for item in history:
        saved_id = str(item.get("id", ""))
        if saved_id and saved_id not in ordered_ids:
            ordered_ids.append(saved_id)

    # Fill remaining slots from Steam's two-week list, excluding the current game.
    for recent_id in sorted(
        recent_api,
        key=lambda key: recent_api[key].get("playtime_2weeks", 0),
        reverse=True,
    ):
        if recent_id != appid and recent_id not in ordered_ids:
            ordered_ids.append(recent_id)

    history_by_id = {str(item.get("id", "")): item for item in history}
    owned_by_id = {str(item.get("appid", "")): item for item in data.get("playtime", {})}
    recent = []
    for recent_id in ordered_ids[:5]:
        api_game = recent_api.get(recent_id, {})
        saved = history_by_id.get(recent_id, {})
        # RecentlyPlayedGames may omit or return zero for playtime_forever.
        # Use the owned-games playtime map as the authoritative total.
        total_hours = data.get("playtime", {}).get(recent_id)
        if total_hours is None:
            total_hours = api_game.get("playtime_forever", 0) / 60
        recent.append({
            "id": recent_id,
            "n": saved.get("n") or api_game.get("name") or "Игра",
            "h": round(api_game.get("playtime_2weeks", 0) / 60, 1),
            "total": round(float(total_hours or 0), 1),
        })
    data["recent"] = recent
    data.pop("_recentApi", None)

def main():
    steam_key = read_secret("steam_key.txt", "STEAM_API_KEY")
    github_token = read_secret("github_token.txt", "GITHUB_TOKEN")
    if not steam_key:
        raise SystemExit("Не найден steam_key.txt")
    if not github_token:
        raise SystemExit("Не найден github_token.txt")

    print(f"Steam -> GitHub started. Polling every {POLL_SECONDS} seconds.", flush=True)
    last_published = None
    try:
        remote = get_json(GITHUB_FILE + f"?ref={BRANCH}", github_headers(github_token))
        encoded = remote.get("content", "").replace("\n", "")
        existing = json.loads(base64.b64decode(encoded).decode("utf-8"))
        last_published = signature(existing)
        print("Текущий опубликованный статус загружен — повторный коммит не нужен.", flush=True)
    except Exception as error:
        print("Не удалось прочитать опубликованный статус:", type(error).__name__, flush=True)

    while True:
        try:
            data = steam_data(steam_key)
            update_launch_history(data)

            with open("steam.json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

            current_signature = signature(data)
            if current_signature != last_published:
                publish(github_token, data)
                last_published = current_signature
                print("Опубликовано:", data.get("game") or data.get("persona"), flush=True)
            else:
                print("Без изменений:", data.get("game") or data.get("persona"), flush=True)

        except urllib.error.HTTPError as error:
            details = error.read().decode("utf-8", "replace")
            print(f"GitHub/Steam HTTP {error.code}: {details[:500]}", flush=True)
        except Exception as error:
            print("Ошибка обновления:", type(error).__name__, str(error)[:300], flush=True)

        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()