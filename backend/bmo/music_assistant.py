"""Talk to the local Music Assistant server. Tokens stay in secrets and are never logged."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import httpx

from bmo.home import BmoHome, read_json
from bmo.secrets import secret

DEFAULT_URL = "http://127.0.0.1:8095"
DEFAULT_PLAYER = "Surface Duo"
PLAY_PATTERN = re.compile(
    r"^(?:please\s+)?(?:play|put on|start playing)\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
PLAYLIST_WORD = re.compile(r"\bplaylists?\b", re.IGNORECASE)
RADIO_WORD = re.compile(r"\bradio\b", re.IGNORECASE)
PAUSE_PATTERN = re.compile(
    r"^(?:please\s+)?(?:pause|pause (?:the )?(?:music|song|track|playback)|hold the music)\b",
    re.IGNORECASE,
)
RESUME_PATTERN = re.compile(
    r"^(?:please\s+)?(?:resume|unpause|continue(?: playing)?|keep playing|start(?: the)? music|play(?: the music)?)\s*[.!]?\s*$",
    re.IGNORECASE,
)
ASK_PLAY_PATTERN = re.compile(
    r"\b(?:what would you like me to play|what should i play|which playlist|did you mean play)\b",
    re.IGNORECASE,
)
STOP_PATTERN = re.compile(
    r"^(?:please\s+)?(?:stop (?:the )?(?:music|song|track|playback|playing)|stop playing)\b",
    re.IGNORECASE,
)
NEXT_PATTERN = re.compile(
    r"^(?:please\s+)?(?:skip(?: this| the song| this song| this track)?|next(?: song| track)?)\s*[.!]?\s*$",
    re.IGNORECASE,
)
PREVIOUS_PATTERN = re.compile(
    r"^(?:please\s+)?(?:previous(?: song| track)?|go back(?: a song)?|last song)\s*[.!]?\s*$",
    re.IGNORECASE,
)
NOW_PATTERN = re.compile(
    r"\b(?:what(?:'s| is) playing|what song is (?:this|playing)|what(?:'s| is) this song|now playing)\b",
    re.IGNORECASE,
)
FILLER = re.compile(
    r"^(?:the |a |an |some |my |that |this )?(?:song |track |album |artist |playlist )?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MusicPlan:
    action: str
    query: str = ""


@dataclass(frozen=True)
class MusicResult:
    ok: bool
    spoken: str
    title: str = ""
    artist: str = ""


class MusicAssistantError(RuntimeError):
    pass


def plan_music(text: str, previous_assistant: str = "") -> Optional[MusicPlan]:
    stripped = " ".join(text.strip().split())
    stripped = re.sub(r"^(?:hey\s+)?(?:bmo|bemo)[,:]?\s+", "", stripped, flags=re.IGNORECASE)
    if not stripped:
        return None
    if NOW_PATTERN.search(stripped):
        return MusicPlan("now")
    if PAUSE_PATTERN.search(stripped):
        return MusicPlan("pause")
    if STOP_PATTERN.search(stripped):
        return MusicPlan("stop")
    if NEXT_PATTERN.search(stripped):
        return MusicPlan("next")
    if PREVIOUS_PATTERN.search(stripped):
        return MusicPlan("previous")
    if RESUME_PATTERN.search(stripped):
        return MusicPlan("resume")
    match = PLAY_PATTERN.match(stripped)
    if match:
        query = _clean_query(_dedupe_play_query(match.group(1)))
        if not query or query.lower() in {"music", "something", "a song", "songs"}:
            return MusicPlan("resume")
        if "joke" in query.lower():
            return None
        return MusicPlan("play", query)
    if ASK_PLAY_PATTERN.search(previous_assistant or ""):
        query = _clean_query(stripped)
        if query and "joke" not in query.lower():
            return MusicPlan("play", query)
    words = stripped.split()
    if RADIO_WORD.search(stripped) and 1 < len(words) <= 3 and "?" not in stripped:
        return MusicPlan("play", stripped)
    return None


def run_music(home: BmoHome, plan: MusicPlan) -> MusicResult:
    try:
        client = MusicAssistant(home)
        if plan.action == "play":
            return client.play(plan.query)
        if plan.action == "pause":
            return client.pause()
        if plan.action == "resume":
            return client.resume()
        if plan.action == "stop":
            return client.stop()
        if plan.action == "next":
            return client.next_track()
        if plan.action == "previous":
            return client.previous_track()
        if plan.action == "now":
            return client.now_playing()
        return MusicResult(False, "I do not know that music command.")
    except MusicAssistantError as exc:
        return MusicResult(False, str(exc))
    except httpx.HTTPError:
        return MusicResult(False, "Music Assistant is not running on this computer.")


def music_hold(home: BmoHome, state: dict) -> dict:
    status = music_status(home)
    if status.get("state") == "playing":
        try:
            MusicAssistant(home).pause()
            state["held"] = True
        except (MusicAssistantError, httpx.HTTPError):
            state["held"] = False
    return {"held": bool(state.get("held")), "state": music_status(home).get("state") or status.get("state")}


def music_duck(home: BmoHome, state: dict) -> dict:
    if state.get("held"):
        return {"ducked": False, "held": True}
    status = music_status(home)
    if status.get("state") != "playing" or state.get("ducked"):
        return {"ducked": bool(state.get("ducked")), "held": bool(state.get("held"))}
    try:
        client = MusicAssistant(home)
        player = client.player()
        volume = player.get("volume_level")
        if volume is None:
            return {"ducked": False, "held": False}
        state["duck_volume"] = volume
        client.set_volume(max(8, min(22, int(float(volume) * 0.25))))
        state["ducked"] = True
    except (MusicAssistantError, httpx.HTTPError, TypeError, ValueError):
        state["ducked"] = False
    return {"ducked": bool(state.get("ducked")), "held": bool(state.get("held"))}


def music_release(home: BmoHome, state: dict) -> dict:
    resumed = False
    try:
        client = MusicAssistant(home)
        if state.get("ducked") and state.get("duck_volume") is not None:
            client.set_volume(state.get("duck_volume"))
        if state.get("held") and state.get("allow_resume", True):
            status = music_status(home)
            if status.get("state") == "paused":
                client.resume()
                resumed = True
    except (MusicAssistantError, httpx.HTTPError):
        resumed = False
    state["held"] = False
    state["ducked"] = False
    state["duck_volume"] = None
    return {"resumed": resumed, "state": music_status(home).get("state")}


def music_status(home: BmoHome) -> dict:
    try:
        client = MusicAssistant(home)
        player = client.player()
        current = client.current_media(player)
        return {
            "available": True,
            "player": player.get("display_name") or player.get("name") or "",
            "state": player.get("playback_state") or "idle",
            "title": current.get("title") or "",
            "artist": current.get("artist") or "",
        }
    except (MusicAssistantError, httpx.HTTPError):
        return {"available": False, "player": "", "state": "", "title": "", "artist": ""}


class MusicAssistant:
    def __init__(self, home: BmoHome):
        self.home = home
        self.url = _server_url(home)
        self.token = secret(home, "music_assistant_token")
        if not self.token:
            raise MusicAssistantError("Music Assistant is not signed in on this computer.")

    def play(self, query: str) -> MusicResult:
        player = self.player()
        item = self.find(query)
        if item is None:
            if not self.has_youtube_music():
                return MusicResult(
                    False,
                    "I could not find {} because YouTube Music is not connected yet.".format(query),
                )
            return MusicResult(False, "I could not find {} in the music library.".format(query))
        self.command(
            "player_queues/play_media",
            {"queue_id": player["player_id"], "media": [item["uri"]]},
        )
        title = str(item.get("name") or query)
        artist = _artist_name(item)
        if item.get("media_type") == "playlist":
            spoken = "Playing your playlist {}.".format(title)
        elif item.get("media_type") == "artist":
            spoken = "Playing {}.".format(title)
        elif artist and artist.lower() not in {"[unknown]", "unknown"}:
            spoken = "Playing {} by {}.".format(title, artist)
        else:
            spoken = "Playing {}.".format(title)
        return MusicResult(True, spoken, title, artist)

    def pause(self) -> MusicResult:
        player = self.player()
        self.command("player_queues/pause", {"queue_id": player["player_id"]})
        return MusicResult(True, "Paused.")

    def resume(self) -> MusicResult:
        player = self.player()
        self.command("player_queues/play", {"queue_id": player["player_id"]})
        current = self.current_media(player)
        title = str(current.get("title") or "")
        if title:
            return MusicResult(True, "Playing {}.".format(title), title, str(current.get("artist") or ""))
        return MusicResult(True, "Playing.")

    def stop(self) -> MusicResult:
        player = self.player()
        self.command("player_queues/stop", {"queue_id": player["player_id"]})
        return MusicResult(True, "Stopped the music.")

    def next_track(self) -> MusicResult:
        player = self.player()
        self.command("player_queues/next", {"queue_id": player["player_id"]})
        return MusicResult(True, "Skipping.")

    def set_volume(self, level: object) -> None:
        player = self.player()
        self.command(
            "players/cmd/volume_set",
            {"player_id": player["player_id"], "volume_level": int(float(level))},
        )

    def previous_track(self) -> MusicResult:
        player = self.player()
        self.command("player_queues/previous", {"queue_id": player["player_id"]})
        return MusicResult(True, "Going back.")

    def now_playing(self) -> MusicResult:
        player = self.player()
        current = self.current_media(player)
        title = str(current.get("title") or "")
        artist = str(current.get("artist") or "")
        state = str(player.get("playback_state") or "")
        if not title:
            return MusicResult(True, "Nothing is playing right now.")
        if artist and artist.lower() not in {"[unknown]", "unknown"}:
            spoken = "{} by {}".format(title, artist)
        else:
            spoken = title
        if state == "paused":
            return MusicResult(True, "{} is paused.".format(spoken), title, artist)
        if state != "playing":
            return MusicResult(True, "The last song was {}.".format(spoken), title, artist)
        return MusicResult(True, "This is {}.".format(spoken), title, artist)

    def find(self, query: str) -> Optional[dict]:
        wants_playlist = PLAYLIST_WORD.search(query) is not None
        wants_radio = RADIO_WORD.search(query) is not None
        cleaned = PLAYLIST_WORD.sub(" ", query)
        cleaned = _clean_query(cleaned) or query
        library_hit = _best_match(cleaned, self.library_playlists(), allow_first=False)
        if library_hit:
            return library_hit
        result = self.command(
            "music/search",
            {
                "search_query": cleaned,
                "media_types": ["playlist", "radio", "artist", "album", "track"],
                "limit": 8,
            },
        )
        if not isinstance(result, dict):
            return library_hit
        if wants_radio:
            picked = _best_match(cleaned, (result.get("radio") or []) + (result.get("playlists") or []))
            if picked:
                return picked
        if wants_playlist:
            picked = _best_match(cleaned, result.get("playlists") or [])
            if picked:
                return picked
        artist = _best_match(cleaned, result.get("artists") or [], exact_only=True)
        if artist:
            return artist
        playlist = _best_match(cleaned, result.get("playlists") or [], exact_only=True)
        if playlist:
            return playlist
        radio = _best_match(cleaned, result.get("radio") or [])
        if radio:
            return radio
        track = _best_match(cleaned, result.get("tracks") or [])
        if track:
            return track
        album = _best_match(cleaned, result.get("albums") or [])
        if album:
            return album
        return _best_match(cleaned, result.get("artists") or []) or library_hit

    def library_playlists(self) -> list:
        try:
            items = self.command("music/playlists/library_items", {"limit": 100})
        except MusicAssistantError:
            return []
        return items if isinstance(items, list) else []

    def has_youtube_music(self) -> bool:
        try:
            providers = self.command("providers")
        except MusicAssistantError:
            return False
        if not isinstance(providers, list):
            return False
        return any(item.get("domain") == "ytmusic" and item.get("available") for item in providers if isinstance(item, dict))

    def player(self) -> dict:
        players = self.command("players/all")
        if not isinstance(players, list) or not players:
            raise MusicAssistantError("The Duo speaker is not connected to Music Assistant.")
        wanted = _player_name(self.home).lower()
        available = [item for item in players if item.get("available")]
        named = [
            item
            for item in available
            if wanted in str(item.get("display_name") or item.get("name") or "").lower()
        ]
        chosen = (named or available or players)[0]
        if not chosen.get("available"):
            raise MusicAssistantError("The Duo speaker is not connected to Music Assistant.")
        return chosen

    def current_media(self, player: dict) -> dict:
        media = player.get("current_media")
        if isinstance(media, dict) and media.get("title"):
            return media
        queue = self.command("player_queues/get", {"queue_id": player["player_id"]})
        item = (queue or {}).get("current_item") if isinstance(queue, dict) else None
        media_item = (item or {}).get("media_item") if isinstance(item, dict) else None
        if isinstance(media_item, dict):
            artists = media_item.get("artists") or []
            artist = ""
            if artists and isinstance(artists[0], dict):
                artist = str(artists[0].get("name") or "")
            return {
                "title": media_item.get("name") or item.get("name") or "",
                "artist": artist,
            }
        return {}

    def command(self, command: str, args: Optional[dict] = None):
        payload = {"message_id": "bmo", "command": command, "args": args or {}}
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer {}".format(self.token),
        }
        with httpx.Client(timeout=20.0) as client:
            response = client.post(self.url.rstrip("/") + "/api", json=payload, headers=headers)
        if response.status_code == 401:
            raise MusicAssistantError("Music Assistant rejected the saved sign-in.")
        if response.status_code >= 400:
            raise MusicAssistantError("Music Assistant could not run that music command.")
        body = response.json()
        if isinstance(body, dict) and "result" in body:
            return body["result"]
        return body


def _server_url(home: BmoHome) -> str:
    stored = secret(home, "music_assistant_url")
    if stored:
        return stored.rstrip("/")
    try:
        prefs = read_json(home.config_dir / "preferences.json")
    except (OSError, ValueError):
        prefs = {}
    return str(prefs.get("music_assistant_url") or DEFAULT_URL).rstrip("/")


def _player_name(home: BmoHome) -> str:
    try:
        prefs = read_json(home.config_dir / "preferences.json")
    except (OSError, ValueError):
        prefs = {}
    return str(prefs.get("music_player_name") or DEFAULT_PLAYER)


def _dedupe_play_query(value: str) -> str:
    text = " ".join(value.strip().split())
    repeated = re.match(r"^(.+?)(?:\s+play\s+\1)+$", text, re.IGNORECASE)
    if repeated:
        return repeated.group(1)
    return text


def _clean_query(value: str) -> str:
    text = value.strip().strip("\"'“”‘’").strip(" .?!")
    text = FILLER.sub("", text).strip()
    text = re.sub(r"\s+", " ", text)
    return text


def _best_match(query: str, items: list, exact_only: bool = False, allow_first: bool = True) -> Optional[dict]:
    wanted = query.lower().strip()
    ranked = []
    for item in items:
        if not isinstance(item, dict) or not item.get("uri"):
            continue
        name = str(item.get("name") or "").lower()
        score = 0
        if name == wanted:
            score = 5
        elif name.startswith(wanted) or wanted.startswith(name):
            score = 3
        elif wanted in name or name in wanted:
            score = 2
        if exact_only and score < 5:
            continue
        if score:
            ranked.append((score, item))
    if ranked:
        ranked.sort(key=lambda pair: pair[0], reverse=True)
        return ranked[0][1]
    if exact_only or not allow_first:
        return None
    for item in items:
        if isinstance(item, dict) and item.get("uri"):
            return item
    return None


def _artist_name(item: dict) -> str:
    artists = item.get("artists") or []
    if artists and isinstance(artists[0], dict):
        return str(artists[0].get("name") or "")
    artist = item.get("artist")
    if isinstance(artist, dict):
        return str(artist.get("name") or "")
    return str(artist or "")
