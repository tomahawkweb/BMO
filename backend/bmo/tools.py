"""Tools BMO can run. The model only speaks about results these tools actually return."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote, quote_plus
from xml.etree import ElementTree

import httpx

WEATHER_PATTERN = re.compile(
    r"(?:weather|temperature|forecast).{0,40}?\b(?:in|for|at)\s+(.+)$",
    re.IGNORECASE,
)
REMEMBER_PATTERN = re.compile(
    r"^(?:please\s+)?remember(?:\s+that)?\s*[:,]?\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
WEATHER_WORD = re.compile(
    r"\b(?:weather|temperature|forecast|raining|snowing)\b",
    re.IGNORECASE,
)
NEWS_WORD = re.compile(
    r"\b(?:news|headlines?|briefing|current events)\b",
    re.IGNORECASE,
)
PERSONAL_NEWS = re.compile(
    r"\b(?:good|great|bad|sad|happy|wonderful)\s+news\b",
    re.IGNORECASE,
)
JOKE_WORD = re.compile(
    r"\b(?:jokes?|make me laugh|something funny|tell me something funny)\b",
    re.IGNORECASE,
)
HERE_PLACE = re.compile(
    r"^(?:here|outside|around here|this area|near me|my location|my area|today|tonight|now)$",
    re.IGNORECASE,
)
RESEARCH_PATTERN = re.compile(
    r"^(?:please\s+)?(?:research|look\s+up|lookup|search(?:\s+for)?|find\s+out(?:\s+about)?|tell\s+me\s+about|define|who\s+(?:is|was|are|were))\s+(.+)$",
    re.IGNORECASE | re.DOTALL,
)
RESEARCH_SELF = {"you", "yourself", "me", "i", "bmo", "bemo", "u"}
HEADLINES_PER_CATEGORY = 2
RESEARCH_LIMIT = 700

STATES = {
    "al": "Alabama",
    "ak": "Alaska",
    "az": "Arizona",
    "ar": "Arkansas",
    "ca": "California",
    "co": "Colorado",
    "ct": "Connecticut",
    "de": "Delaware",
    "dc": "District of Columbia",
    "fl": "Florida",
    "ga": "Georgia",
    "hi": "Hawaii",
    "id": "Idaho",
    "il": "Illinois",
    "in": "Indiana",
    "ia": "Iowa",
    "ks": "Kansas",
    "ky": "Kentucky",
    "la": "Louisiana",
    "me": "Maine",
    "md": "Maryland",
    "ma": "Massachusetts",
    "mi": "Michigan",
    "mn": "Minnesota",
    "ms": "Mississippi",
    "mo": "Missouri",
    "mt": "Montana",
    "ne": "Nebraska",
    "nv": "Nevada",
    "nh": "New Hampshire",
    "nj": "New Jersey",
    "nm": "New Mexico",
    "ny": "New York",
    "nc": "North Carolina",
    "nd": "North Dakota",
    "oh": "Ohio",
    "ok": "Oklahoma",
    "or": "Oregon",
    "pa": "Pennsylvania",
    "ri": "Rhode Island",
    "sc": "South Carolina",
    "sd": "South Dakota",
    "tn": "Tennessee",
    "tx": "Texas",
    "ut": "Utah",
    "vt": "Vermont",
    "va": "Virginia",
    "wa": "Washington",
    "wv": "West Virginia",
    "wi": "Wisconsin",
    "wy": "Wyoming",
}

WEATHER_CODES = {
    0: "clear",
    1: "mainly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "foggy",
    48: "foggy",
    51: "light drizzle",
    53: "drizzle",
    55: "heavy drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    71: "light snow",
    73: "snow",
    75: "heavy snow",
    80: "light rain showers",
    81: "rain showers",
    82: "heavy rain showers",
    95: "a thunderstorm",
    96: "a thunderstorm",
    99: "a thunderstorm",
}


@dataclass(frozen=True)
class TurnPlan:
    remember: str | None = None
    weather_place: str | None = None
    asks_weather: bool = False
    asks_news: bool = False
    asks_joke: bool = False
    research_topic: str | None = None


@dataclass(frozen=True)
class ToolResult:
    name: str
    ok: bool
    summary: str

    def instruction(self) -> str:
        if self.ok and self.name == "joke":
            return (
                "A live joke tool just ran. Tell this joke in your own voice. "
                "Do not invent a different joke.\n" + self.summary
            )
        if self.ok:
            return (
                "A live tool just ran. Answer from this result for the current fact, and name the source. "
                "Do not invent numbers.\n" + self.summary
            )
        return (
            "A live tool failed. Say plainly that you cannot retrieve that live information. "
            "Do not invent it.\n" + self.summary
        )


def plan_turn(text: str) -> TurnPlan:
    remember = None
    match = REMEMBER_PATTERN.match(text.strip())
    if match:
        remembered = _clean_place(match.group(1))
        if remembered:
            remember = remembered
    stripped = text.strip()
    place = None
    asks = WEATHER_WORD.search(stripped) is not None
    found = WEATHER_PATTERN.search(stripped)
    if found:
        place = _clean_place(found.group(1))
        asks = True
    asks_news = NEWS_WORD.search(stripped) is not None and PERSONAL_NEWS.search(stripped) is None
    asks_joke = JOKE_WORD.search(stripped) is not None and "no joke" not in stripped.lower()
    topic = None
    researched = RESEARCH_PATTERN.match(stripped)
    if researched and not asks and not asks_news and not asks_joke:
        candidate = _clean_place(researched.group(1))
        if candidate and candidate.lower() not in RESEARCH_SELF:
            topic = candidate
    return TurnPlan(
        remember=remember,
        weather_place=place,
        asks_weather=asks,
        asks_news=asks_news,
        asks_joke=asks_joke,
        research_topic=topic,
    )


def mentioned_state(place: str) -> str | None:
    tokens = [token.strip(".,") for token in place.split() if token.strip(".,")]
    if not tokens:
        return None
    last = tokens[-1].lower()
    if last in STATES:
        return STATES[last]
    lowered = place.lower()
    for name in STATES.values():
        if name.lower() in lowered:
            return name
    return None


def search_query(place: str) -> str:
    state = mentioned_state(place)
    tokens = [token.strip(".,") for token in place.split() if token.strip(".,")]
    if state and len(tokens) >= 2:
        last = tokens[-1].lower()
        if last in STATES or last == state.lower():
            city = " ".join(tokens[:-1])
            return "{}, {}".format(city, state)
    return place.strip()


def choose_location(place: str, results: list[dict]) -> dict | None:
    state = mentioned_state(place)
    ranked = []
    for item in results:
        score = 0
        admin = str(item.get("admin1") or "")
        country = str(item.get("country_code") or "")
        if state and admin.lower() == state.lower():
            score += 5
        if state and country == "US":
            score += 1
        if not state and country == "US":
            score += 1
        ranked.append((score, item))
    if state:
        ranked = [pair for pair in ranked if str(pair[1].get("admin1") or "").lower() == state.lower()]
    if not ranked:
        return None
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return ranked[0][1]


def live_sources(home=None) -> dict:
    from bmo.secrets import secret

    weather = "OpenWeather" if secret(home, "openweather_key") else "Open-Meteo"
    news = "NewsAPI and RSS" if secret(home, "newsapi_key") else "RSS"
    return {"weather": weather, "news": news, "jokes": "JokeAPI"}


def read_preferences(home) -> dict:
    from bmo.defaults import PREFERENCES
    from bmo.home import read_json

    merged = dict(PREFERENCES)
    if home is None:
        return merged
    try:
        data = read_json(home.config_dir / "preferences.json")
    except (OSError, ValueError):
        return merged
    merged.update(data)
    return merged


def remember_weather_place(home, place: str) -> None:
    from bmo.home import read_json, write_json

    cleaned = place.strip()
    if home is None or not cleaned:
        return
    path = home.config_dir / "preferences.json"
    try:
        data = read_json(path)
    except (OSError, ValueError):
        data = {}
    if str(data.get("last_weather_place") or "") == cleaned:
        return
    data["last_weather_place"] = cleaned
    write_json(path, data)


def resolve_weather_place(text: str, planned: str | None, home=None) -> str:
    cleaned = (planned or "").strip()
    if cleaned and not HERE_PLACE.match(cleaned):
        return cleaned
    here = _here_place()
    if here:
        return here
    prefs = read_preferences(home)
    for key in ("home_place", "last_weather_place"):
        value = str(prefs.get(key) or "").strip()
        if value:
            return value
    return ""


def request_coordinates(request) -> tuple[float, float] | None:
    try:
        latitude = float(str(request.headers.get("x-bmo-latitude") or "").strip())
        longitude = float(str(request.headers.get("x-bmo-longitude") or "").strip())
    except (TypeError, ValueError):
        return None
    if -90 <= latitude <= 90 and -180 <= longitude <= 180:
        return latitude, longitude
    return None


def asked_for_local_weather(planned: str | None) -> bool:
    cleaned = (planned or "").strip()
    return not cleaned or HERE_PLACE.match(cleaned) is not None


def fetch_weather(place: str, home=None) -> ToolResult:
    cleaned = place.strip()
    if not cleaned:
        return ToolResult(
            name="weather",
            ok=False,
            summary="No place was given, so the weather was not checked.",
        )
    from bmo.secrets import secret

    keyed = secret(home, "openweather_key")
    if keyed:
        keyed_result = _openweather(cleaned, keyed)
        if keyed_result is not None:
            if keyed_result.ok:
                remember_weather_place(home, cleaned)
            return keyed_result
    state = mentioned_state(cleaned)
    try:
        results = _geocode(search_query(cleaned))
        if not results and state:
            city = " ".join(token.strip(".,") for token in cleaned.split() if token.strip(".,").lower() not in STATES)
            if city and city != search_query(cleaned):
                results = _geocode(city)
    except httpx.HTTPError:
        return ToolResult(
            name="weather",
            ok=False,
            summary="The weather service could not be reached, so the current conditions are unavailable.",
        )
    chosen = choose_location(cleaned, results)
    if chosen is None:
        where = state or cleaned
        return ToolResult(
            name="weather",
            ok=False,
            summary="No weather location matched {}.".format(where),
        )
    try:
        current = _forecast(float(chosen["latitude"]), float(chosen["longitude"]))
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return ToolResult(
            name="weather",
            ok=False,
            summary="The weather service could not be reached, so the current conditions are unavailable.",
        )
    remember_weather_place(home, cleaned)
    return ToolResult(name="weather", ok=True, summary=_describe(chosen, current))


def fetch_weather_at(latitude: float, longitude: float, home=None) -> ToolResult:
    place = _reverse_place(latitude, longitude)
    try:
        current = _forecast(latitude, longitude)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return ToolResult(
            name="weather",
            ok=False,
            summary="The weather service could not be reached, so the current conditions are unavailable.",
        )
    label = ""
    if place:
        name = str(place.get("name") or "").strip()
        admin = str(place.get("admin1") or "").strip()
        label = "{}, {}".format(name, admin) if name and admin else name
        if label:
            remember_weather_place(home, label)
    return ToolResult(
        name="weather",
        ok=True,
        summary=_describe(place or {"name": "Your location"}, current),
    )


def _geocode(name: str) -> list[dict]:
    response = httpx.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": name, "count": 5, "language": "en", "format": "json"},
        timeout=8,
    )
    response.raise_for_status()
    payload = response.json()
    results = payload.get("results") or []
    return results if isinstance(results, list) else []


def _forecast(latitude: float, longitude: float) -> dict:
    response = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "timezone": "auto",
        },
        timeout=8,
    )
    response.raise_for_status()
    current = response.json().get("current") or {}
    if "temperature_2m" not in current:
        raise KeyError("temperature_2m")
    return current


def _describe(place: dict, current: dict) -> str:
    name = place.get("name") or "That place"
    admin = place.get("admin1")
    label = "{}, {}".format(name, admin) if admin else str(name)
    code = int(current.get("weather_code") or 0)
    condition = WEATHER_CODES.get(code, "unspecified conditions")
    temperature = round(float(current["temperature_2m"]))
    wind = round(float(current.get("wind_speed_10m") or 0))
    observed = current.get("time") or "the latest observation"
    return (
        "{}: {} degrees and {}, wind {} mph. Source: Open-Meteo. Observed {}.".format(
            label, temperature, condition, wind, observed
        )
    )


def news_categories(home) -> list[str]:
    from bmo.defaults import PREFERENCES
    from bmo.home import read_json

    fallback = [str(item) for item in PREFERENCES["news_categories"]]
    try:
        raw = read_json(home.config_dir / "preferences.json").get("news_categories")
    except (OSError, ValueError):
        return fallback
    if not isinstance(raw, list):
        return fallback
    names = [str(item).strip() for item in raw if str(item).strip()]
    return names or fallback


def select_categories(text: str, available: list[str]) -> list[str]:
    lowered = text.lower()
    aliases = {"ai": "artificial intelligence", "tech": "technology", "world": "world"}
    chosen = []
    for name in available:
        key = name.lower()
        if key in lowered:
            chosen.append(name)
            continue
        for alias, target in aliases.items():
            if target == key and re.search(r"\b{}\b".format(alias), lowered):
                chosen.append(name)
    if not chosen and re.search(r"\b(?:world|international|around the world)\b", lowered):
        if "World" in available:
            return ["World"]
    return chosen or list(available)


def fetch_news(categories: list[str], home=None) -> ToolResult:
    names = [name.strip() for name in categories if name.strip()]
    if not names:
        return ToolResult(name="news", ok=False, summary="No news categories are set, so there is no briefing.")
    from bmo.secrets import secret

    keyed = secret(home, "newsapi_key")
    sections = []
    reached = 0
    for name in names:
        try:
            items = []
            if keyed and name.strip().lower() in {"top headlines", "world"}:
                items = _newsapi(name, keyed)[:HEADLINES_PER_CATEGORY]
            if not items:
                url, source = _feed_for(name)
                items = parse_feed(_get_feed(url), source)[:HEADLINES_PER_CATEGORY]
        except (httpx.HTTPError, ElementTree.ParseError, UnicodeError):
            sections.append((name, [], False))
            continue
        reached += 1
        sections.append((name, items, True))
    if reached == 0:
        return ToolResult(
            name="news",
            ok=False,
            summary="Live news could not be reached, so there is no briefing.",
        )
    return ToolResult(name="news", ok=True, summary=_briefing(sections))


def parse_feed(xml_text: str, default_source: str) -> list[dict]:
    root = ElementTree.fromstring(xml_text)
    headlines = []
    for item in root.iter("item"):
        title = _plain(item.findtext("title") or "")
        if not title:
            continue
        source = _plain(item.findtext("source") or "") or default_source or "the publisher"
        suffix = " - " + source
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()
        link = (item.findtext("link") or "").strip()
        headlines.append(
            {
                "title": title,
                "source": source,
                "when": _published(item.findtext("pubDate") or ""),
                "link": link,
            }
        )
    return headlines


def _feed_for(category: str) -> tuple[str, str]:
    known = {
        "world": ("https://feeds.bbci.co.uk/news/world/rss.xml", "BBC News"),
        "top headlines": ("https://feeds.npr.org/1001/rss.xml", "NPR"),
        "technology": ("https://feeds.bbci.co.uk/news/technology/rss.xml", "BBC News"),
        "artificial intelligence": (
            "https://news.google.com/rss/search?q=artificial+intelligence&hl=en-US&gl=US&ceid=US:en",
            "",
        ),
    }
    match = known.get(category.strip().lower())
    if match:
        return match
    query = quote_plus(category.strip())
    return (
        "https://news.google.com/rss/search?q={}&hl=en-US&gl=US&ceid=US:en".format(query),
        "",
    )


def _get_feed(url: str) -> str:
    response = httpx.get(
        url,
        timeout=8,
        follow_redirects=True,
        headers={"User-Agent": "BMO/0.1"},
    )
    response.raise_for_status()
    return response.text


def _briefing(sections: list[tuple]) -> str:
    lines = ["News briefing"]
    for name, items, ok in sections:
        lines.append("")
        lines.append(name)
        if not ok:
            lines.append("This category could not be reached.")
            continue
        if not items:
            lines.append("No headlines were in this feed.")
            continue
        for item in items:
            lines.append("- {}. Source: {}. {}.".format(item["title"], item["source"], item["when"]))
            if item["link"] and "news.google.com" not in item["link"]:
                lines.append("  " + item["link"])
    return "\n".join(lines)


def _published(value: str) -> str:
    text = value.strip()
    if not text:
        return "time not listed"
    try:
        moment = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return "time not listed"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return _format_moment(moment)


def fetch_joke() -> ToolResult:
    try:
        joke = _jokeapi()
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        joke = ""
    if not joke:
        try:
            joke = _official_joke()
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            joke = ""
    if not joke:
        return ToolResult(
            name="joke",
            ok=False,
            summary="A live joke could not be reached, so there is no joke to tell.",
        )
    return ToolResult(name="joke", ok=True, summary=joke)


def fetch_research(topic: str) -> ToolResult:
    query = topic.strip()
    if not query:
        return ToolResult(name="research", ok=False, summary="No research topic was given.")
    try:
        title = _wiki_search(query)
    except httpx.HTTPError:
        return ToolResult(
            name="research",
            ok=False,
            summary="The research source could not be reached, so there is no live answer.",
        )
    if not title:
        return ToolResult(
            name="research",
            ok=False,
            summary="No Wikipedia page matched {}.".format(query),
        )
    try:
        page = _wiki_summary(title)
    except httpx.HTTPError:
        return ToolResult(
            name="research",
            ok=False,
            summary="The research source could not be reached, so there is no live answer.",
        )
    extract = _clip(_plain(str(page.get("extract") or "")))
    if not extract and page.get("type") == "disambiguation":
        extract = "Several different pages share that name."
    if not extract and page.get("type") != "disambiguation":
        return ToolResult(
            name="research",
            ok=False,
            summary="Wikipedia has a page for {}, and the summary was empty.".format(title),
        )
    return ToolResult(name="research", ok=True, summary=_research_summary(page, extract))


def _wiki_search(query: str) -> str:
    response = httpx.get(
        "https://en.wikipedia.org/w/api.php",
        params={
            "action": "query",
            "list": "search",
            "srsearch": query,
            "utf8": 1,
            "format": "json",
            "srlimit": 1,
        },
        headers=_wiki_headers(),
        timeout=8,
    )
    response.raise_for_status()
    matches = ((response.json().get("query") or {}).get("search")) or []
    if not matches:
        return ""
    return str(matches[0].get("title") or "")


def _wiki_summary(title: str) -> dict:
    response = httpx.get(
        "https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(title.replace(" ", "_"), safe=""),
        headers=_wiki_headers(),
        timeout=8,
        follow_redirects=True,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise httpx.HTTPError("Wikipedia returned an unexpected summary.")
    return payload


def _wiki_headers() -> dict:
    return {
        "User-Agent": "BMO/0.1 (local personal assistant)",
        "Accept": "application/json",
    }


def _research_summary(page: dict, extract: str) -> str:
    title = _plain(str(page.get("title") or "That page"))
    description = _plain(str(page.get("description") or ""))
    if page.get("type") == "disambiguation":
        lead = "Wikipedia lists several pages for {}".format(title)
    elif description:
        lead = "{} ({})".format(title, description)
    else:
        lead = title
    updated = _iso_when(str(page.get("timestamp") or ""))
    url = str((((page.get("content_urls") or {}).get("desktop")) or {}).get("page") or "")
    lines = ["{}: {}".format(lead, extract), "", "Source: Wikipedia. Updated {}.".format(updated)]
    if url:
        lines.append(url)
    return "\n".join(lines)


def _iso_when(value: str) -> str:
    text = value.strip()
    if not text:
        return "an unknown time"
    try:
        moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return "an unknown time"
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return _format_moment(moment)


def _clip(text: str, limit: int = RESEARCH_LIMIT) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit].rsplit(" ", 1)[0].rstrip(".,;:")
    return cut + "…"


def _format_moment(moment: datetime) -> str:
    local = moment.astimezone()
    hour = local.strftime("%I").lstrip("0") or "12"
    return "{}, {} {}, {}:{} {}".format(
        local.strftime("%a"),
        local.strftime("%b"),
        local.day,
        hour,
        local.strftime("%M"),
        local.strftime("%p"),
    )


def _here_place() -> str:
    for url in (
        "https://ipapi.co/json/",
        "http://ip-api.com/json/?fields=status,city,regionName,country",
    ):
        try:
            response = httpx.get(url, timeout=6, headers={"User-Agent": "BMO/0.1"})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        if payload.get("status") == "fail" or payload.get("error"):
            continue
        city = str(payload.get("city") or "").strip()
        region = str(payload.get("region") or payload.get("regionName") or "").strip()
        if city and region:
            return "{}, {}".format(city, region)
        if city:
            return city
    return ""


def _reverse_place(latitude: float, longitude: float) -> dict | None:
    try:
        response = httpx.get(
            "https://api.bigdatacloud.net/data/reverse-geocode-client",
            params={
                "latitude": latitude,
                "longitude": longitude,
                "localityLanguage": "en",
            },
            timeout=8,
            headers={"User-Agent": "BMO/0.1"},
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return None
    if not isinstance(payload, dict):
        return None
    city = str(payload.get("city") or payload.get("locality") or "").strip()
    region = str(payload.get("principalSubdivision") or "").strip()
    if not city:
        return None
    return {"name": city, "admin1": region}


def _openweather(place: str, key: str) -> ToolResult | None:
    try:
        located = httpx.get(
            "https://api.openweathermap.org/geo/1.0/direct",
            params={"q": search_query(place), "limit": 5, "appid": key},
            timeout=8,
        )
        located.raise_for_status()
        results = located.json()
        if not isinstance(results, list) or not results:
            return None
        mapped = []
        for item in results:
            mapped.append(
                {
                    "name": item.get("name"),
                    "admin1": item.get("state"),
                    "country_code": item.get("country"),
                    "latitude": item.get("lat"),
                    "longitude": item.get("lon"),
                }
            )
        chosen = choose_location(place, mapped)
        if chosen is None:
            return None
        weather = httpx.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={
                "lat": chosen["latitude"],
                "lon": chosen["longitude"],
                "units": "imperial",
                "appid": key,
            },
            timeout=8,
        )
        weather.raise_for_status()
        payload = weather.json()
        current = {
            "temperature_2m": (payload.get("main") or {}).get("temp"),
            "weather_code": 0,
            "wind_speed_10m": ((payload.get("wind") or {}).get("speed") or 0),
            "time": "the latest observation",
        }
        description = ""
        weather_list = payload.get("weather") or []
        if weather_list:
            description = str(weather_list[0].get("description") or "")
        summary = _describe(chosen, current)
        if description:
            summary = summary.replace("unspecified conditions", description)
        summary = summary.replace("Source: Open-Meteo.", "Source: OpenWeather.")
        return ToolResult(name="weather", ok=True, summary=summary)
    except (httpx.HTTPError, KeyError, TypeError, ValueError):
        return None


def _newsapi(category: str, key: str) -> list[dict]:
    params = {"language": "en", "pageSize": 5, "apiKey": key}
    if category.strip().lower() == "world":
        url = "https://newsapi.org/v2/top-headlines"
        params["category"] = "general"
    else:
        url = "https://newsapi.org/v2/top-headlines"
        params["country"] = "us"
    response = httpx.get(url, params=params, timeout=8, headers={"User-Agent": "BMO/0.1"})
    response.raise_for_status()
    articles = response.json().get("articles") or []
    headlines = []
    for item in articles:
        title = _plain(str(item.get("title") or ""))
        if not title or title == "[Removed]":
            continue
        source = _plain(str(((item.get("source") or {}).get("name")) or "NewsAPI"))
        suffix = " - " + source
        if title.endswith(suffix):
            title = title[: -len(suffix)].strip()
        headlines.append(
            {
                "title": title,
                "source": source,
                "when": _iso_when(str(item.get("publishedAt") or "")),
                "link": str(item.get("url") or ""),
            }
        )
    return headlines


def _jokeapi() -> str:
    response = httpx.get(
        "https://v2.jokeapi.dev/joke/Pun,Misc,Spooky,Christmas?safe-mode&blacklistFlags=nsfw,religious,political,racist,sexist,explicit",
        timeout=8,
        headers={"User-Agent": "BMO/0.1"},
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("error"):
        raise ValueError("JokeAPI returned an error.")
    if payload.get("type") == "twopart":
        setup = _plain(str(payload.get("setup") or ""))
        delivery = _plain(str(payload.get("delivery") or ""))
        if setup and delivery:
            return "{}\n{}\nSource: JokeAPI.".format(setup, delivery)
    joke = _plain(str(payload.get("joke") or ""))
    if not joke:
        raise ValueError("JokeAPI returned an empty joke.")
    return "{}\nSource: JokeAPI.".format(joke)


def _official_joke() -> str:
    response = httpx.get(
        "https://official-joke-api.appspot.com/random_joke",
        timeout=8,
        headers={"User-Agent": "BMO/0.1"},
    )
    response.raise_for_status()
    payload = response.json()
    setup = _plain(str(payload.get("setup") or ""))
    punchline = _plain(str(payload.get("punchline") or ""))
    if not setup or not punchline:
        raise ValueError("The backup joke source returned an empty joke.")
    return "{}\n{}\nSource: Official Joke API.".format(setup, punchline)


def _plain(value: str) -> str:
    return unescape(re.sub(r"<[^>]+>", "", value)).strip()


def _clean_place(value: str) -> str:
    text = value.strip().rstrip("?.! ")
    text = re.sub(r"\s+(today|right now|currently|please)$", "", text, flags=re.IGNORECASE)
    return text.strip(" ,")
