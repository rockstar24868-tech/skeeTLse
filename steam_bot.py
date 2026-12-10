"""Local Steam presence bridge for the skeeTLse website."""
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
POLL_SECONDS = 15
API = "https://api.steampowered.com"
GITHUB = f"https://api.github.com/repos/{REPO}/contents/steam.json"
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)


def read_secret(filename, env_name):
    value = os.environ.get(env_name, "").strip()
    path = os.path.join(ROOT, filename)
    if not value and os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            value = f.read().strip()
    return value


def request_json(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def steam_profile(api_key):
    url = (f"{API}/ISteamUser/GetPlayerSummaries/v2/"
           f"?key={api_key}&steamids={STEAM_ID}")
    result = request_json(url)
    players = result.get("response", {}).get("players", [])
    if not players:
        raise RuntimeError("Steam API did not return the profile")
    p = players[0]
    game = p.get("gameextrainfo", "")
    appid = str(p.get("gameid", "")) if game else ""
    persona = {0: "offline", 1: "online", 2: "busy", 3: "away",
               4: "snooze", 5: "trade", 6: "play"}.get(p.get("personastate", 0), "online")
    return {
        "name": p.get("personaname", ""),
        "avatar": p.get("avatarfull", ""),
        "state": "in-game" if game else persona,
        "persona": "in-game" if game else persona,
        "privacy": "public" if p.get("communityvisibilitystate") == 3 else "private",
        "game": game,
        "gameId": appid,
        "gameIcon": f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/capsule_184x69.jpg" if appid else "",
        "lastOnline": p.get("lastlogoff"),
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


def github_get(token):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "skeeTLse-Steam-Bridge",
    }
    try:
        data = request_json(GITHUB + f"?ref={BRANCH}", headers)
        return headers, data.get("sha"), data.get("content", "")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return headers, None, ""
        raise


def publish(token, payload):
    headers, sha, _ = github_get(token)
    raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    body = {
        "message": "Update live Steam presence",
        "content": base64.b64encode(raw).decode("ascii"),
        "branch": BRANCH,
    }
    if sha:
        body["sha"] = sha
    headers["Content-Type"] = "application/json"
    request_json(GITHUB, headers, json.dumps(body).encode("utf-8"))


def main():
    steam_key = read_secret("steam_key.txt", "STEAM_API_KEY")
    github_token = read_secret("github_token.txt", "GITHUB_TOKEN")
    if not steam_key:
        raise SystemExit("Add Steam Web API key to steam_key.txt.")
    if not github_token:
        raise SystemExit("Add a GitHub token with Contents: Read and write to github_token.txt.")

    print("Steam bridge started; polling every 15 seconds.", flush=True)
    last_signature = None
    while True:
        try:
            data = steam_profile(steam_key)
            running = cs2_is_running()
            if running:
                data.update({
                    "game": "Counter-Strike 2",
                    "gameId": "730",
                    "gameIcon": "https://cdn.cloudflare.steamstatic.com/steam/apps/730/capsule_184x69.jpg",
                    "state": "in-game",
                    "persona": "in-game",
                })
            elif data.get("gameId") == "730":
                # Steam's public summary can lag after CS2 closes.
                # Trust the local process list for this specific game.
                data.update({"game": "", "gameId": "", "gameIcon": "",
                             "state": "online", "persona": "online"})
            data["updated"] = int(time.time())
            signature = (data.get("game", ""), data.get("gameId", ""),
                         data.get("state", ""), data.get("persona", ""))
            if signature != last_signature:
                publish(github_token, data)
                last_signature = signature
                print("Published:", data.get("game") or data.get("persona"), flush=True)
            else:
                print("No status change:", data.get("game") or data.get("persona"), flush=True)
        except KeyboardInterrupt:
            print("Steam bridge stopped.", flush=True)
            return
        except Exception as exc:
            print("Update failed:", type(exc).__name__, flush=True)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
