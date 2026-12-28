# BMO

BMO is a local-first home companion. An Android device, currently a Surface Duo, is the face and speaker. This computer is the brain: local chat, speech recognition, speech synthesis, memory, and live tools. The phone talks to the home service over the local network. There are no accounts, family profiles, or cloud sync in the current build.

The Android app draws a portrait BMO body: teal case, mint face screen, speaker, blue LED, yellow D-pad, blue triangle, two blue pills, and red and green buttons. The red button is press-to-ask. Conversation text and the typed input field stay hidden so the character fills the screen.

This repository is the source for that companion. Large models, the local database, logs, and secrets stay on the computer that runs BMO. They are not committed.

## How it fits together

```text
Surface Duo / Android app          This computer
-------------------------          -------------
BMO face and red ask button   ->   FastAPI home service on port 8788
Hey BMO wake word (Vosk)      ->   Whisper speech-to-text
Spoken replies                <-   GPT-6 Luna or llama.cpp chat + Piper BMO voice
Settings and server URL            SQLite memory and conversation history
                                   Weather, news, jokes, Wikipedia
Music play, pause, skip       ->   Music Assistant on this computer
Duo speaker                   <-   SendSpin Player on the Surface Duo
```

The Android client is a face. Shared companion events stay client-agnostic so another screen can drive the same character later. The server URL is configurable in the app.

## What lives where

| Path | Role |
| --- | --- |
| `backend/` | Local FastAPI service, model runtime, voice, memory, and live tools |
| `android/` | Native Compose companion app, package `com.bmo.companion` |
| `character/` | Rive artboard and state machine for a later signed `.riv` |
| `shared/companion-events.json` | Event and state contract for every client |
| `shared/bmo-quotes.json` | BMO quote templates. `{user}` is filled with the current user name |
| `launchers/` | Start the home service, Music Assistant, and fetch the Android wake-word model |
| `docker/music-assistant-compose.yml` | Local Music Assistant server for BMO music playback |
| `BMO/` | Local home created on this computer: config, database, models, logs |

The BMO Memory Manager is the only long-term memory store. Conversation history stays separate.

## Requirements

On the computer that runs the home service:

- macOS is the current development machine. Linux should work with the same Python service.
- Python 3.9 or newer
- `llama-server` from llama.cpp, either on `PATH`, in Homebrew, or in `BMO/runtime/`
- A GGUF chat model in `BMO/models/llm/`. The current local model is `qwen2.5-1.5b-instruct-q4_k_m.gguf`
- A faster-whisper model in `BMO/models/speech-to-text/`. The current local model is `faster-whisper-small.en`. If more than one Whisper model is present, BMO uses the best English model it finds.
- A Piper voice named `bmo.onnx` plus `bmo.onnx.json` in `BMO/models/text-to-speech/`

On the Android side:

- Android Studio or a local Android SDK
- JDK 17
- A device or emulator with minSdk 26. The current face device is a Surface Duo on Android 12
- Microphone permission for Hey BMO and press-to-ask

The computer and the phone need to reach each other on the same Wi-Fi, or the phone can use USB reverse to `127.0.0.1`.

## First-time setup

From the repository root:

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
backend/.venv/bin/python -m bmo init ./BMO
```

`init` creates the local home:

```text
BMO/
  bmo.home
  config/settings.json
  config/preferences.json
  config/providers.json
  config/secrets.json
  data/database/bmo.db
  data/quotes/bmo-quotes.json
  models/llm/
  models/speech-to-text/
  models/text-to-speech/
  logs/
```

Put the GGUF model, Whisper model, Piper voice, and `llama-server` in that home. If those folders are empty, BMO can reuse models from a local Shelby home when one is present.

Copy `BMO/config/secrets.example.json` to `BMO/config/secrets.json` if the secrets file is missing. Leave the values blank unless you want the optional keyed services.

Default settings created by `init`:

- assistant name: `BMO`
- user name: `Daniel`
- voice: `bmo`
- cloud chat: off
- memory: on

Change the user name in the Android Settings pane or with `PUT /api/settings`. Quotes and greetings use that name.

## Run the local service

```bash
./launchers/start-bmo.command
```

The launcher starts `python -m bmo serve` on `0.0.0.0:8788` and prints the addresses the phone can use.

| Client | Address |
| --- | --- |
| This computer | `http://127.0.0.1:8788` |
| Android emulator | `http://10.0.2.2:8788` |
| Phone on the same Wi-Fi | `http://<computer-lan-ip>:8788` |
| Phone on USB | `http://127.0.0.1:8788` after `adb reverse tcp:8788 tcp:8788` |

Health check:

```bash
curl http://127.0.0.1:8788/api/health
```

A healthy reply looks like:

```json
{"status":"ok","assistant":"BMO","database":"ok","home":"/path/to/BMO"}
```

When cloud chat is off, the local chat model loads when the first message arrives. The first local turn can take longer while `llama-server` starts. When cloud chat is on, GPT-6 Luna answers without loading the local model unless the cloud call fails.

Useful environment variables:

- `BMO_HOME` — use a home folder other than `./BMO`
- `BMO_HOST` / `BMO_PORT` — override the launcher bind address
- `PORT` — host-injected listen port. Railway sets this. The service binds to `0.0.0.0`.
- `BMO_CLOUD_ENABLED` — `true` or `false`. If this is unset and a cloud key is present with no local llama.cpp, cloud chat turns on.
- `NEWSAPI_KEY`, `OPENWEATHER_API_KEY`, `GROQ_API_KEY`, `OPENAI_API_KEY` — optional keys if they are not stored in `secrets.json`. Never commit those values.

## Android app

Fetch the offline wake-word model if `android/app/src/main/assets/model-en-us/` is missing:

```bash
./launchers/fetch-vosk-model.command
```

That downloads Vosk `vosk-model-small-en-us-0.15`. The model is not stored in git.

Build and install:

```bash
cd android
./gradlew assembleDebug
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Or open `android/` in Android Studio and run the `app` configuration.

On first launch, allow the microphone. Open Settings and set **Local service** to the address printed by the launcher. The app remembers the address that works. If the phone cannot reach the LAN address, keep USB connected and run:

```bash
adb reverse tcp:8788 tcp:8788
```

Then set the local service to `http://127.0.0.1:8788`.

### Using BMO on the Duo

- The conversation transcript and typed text field are hidden. BMO fills the screen.
- Allow location if the Duo asks. Weather questions such as “Weather today” then use the phone’s location.
- Press the **red button** once to ask a question. Speak, then press the red button again to send.
- Press the red button while BMO is speaking to interrupt, or while quotes are playing to stop.
- **Say quotes** in the top-right reads the stored quote list aloud.
- **Settings** holds the server URL, user name, Hey BMO toggle, speaking speed, volume, and memory switch.
- With **Listen for Hey BMO** on, say “Hey BMO” or “BMO” once to start. After that, keep talking. BMO stays in the conversation and waits through a longer pause.
- While music is playing, BMO turns the music down to hear Hey BMO, then pauses it while you speak or while BMO talks so commands stay clear. After BMO finishes a reply, the music comes back unless you asked BMO to pause or stop.
- If a reply takes a moment, the status line shows “One moment.”
- Say “goodbye” or “that's all” to end the open conversation. That does not put BMO to sleep.
- Say “go to sleep” or “good night” to sleep. Say “wake up” or “Hey BMO” to wake.
- On Surface Duo, drag the white bar at the bottom across the hinge to span both screens. The face stays on one screen.

The current Duo layout is portrait BMO on one screen. The typed conversation pane from earlier builds is no longer shown.

## Conversation behavior

A spoken turn works like this:

1. The phone records until you send, or until silence after Hey BMO.
2. The home service raises quiet recordings, then transcribes the WAV with faster-whisper `small.en`.
3. The wake phrase is stripped if it is present.
4. Local tools may run for weather, news, jokes, memory, research, or music.
5. GPT-6 Luna writes a short spoken reply when cloud chat is on and an OpenAI key is stored. If the cloud call fails, llama.cpp writes the reply. Jokes and music commands are spoken directly from those tools.
6. Piper renders the BMO voice. The written name stays BMO. The voice says that name as Beemo, because the letters B M O would otherwise be spelled out. The phone plays the WAV and moves the mouth from viseme timing.

When cloud chat is on, conversation history sent to Luna keeps the last 24 turns and about 8000 characters. The local llama.cpp fallback still trims to the last 8 turns and about 1800 characters, because that local context is 2048 tokens.

BMO's system prompt asks for a friendly, short, spoken style and allows an optional ending tag: `[happy]`, `[confused]`, `[sad]`, `[surprised]`, `[love]`, `[playful]`, `[angry]`, `[smug]`, or `[dizzy]`. Those tags are removed before speech and used as face cues. If the latest message names a clear feeling, that feeling sets the face even when earlier turns were mixed.

## Face and character

Until a signed Rive file is published, the Android app draws BMO in Compose and still uses the shared character controller. The face screen draws the exported SVG expressions from `android/app/src/main/assets/faces/`.

Current face mapping:

- Idle: Rosto-01 smile
- Music playing, while BMO is idle: holds, then slowly crossfades Rosto-01, Rosto-04, Rosto-05, and Rosto-02
- Listening: Rosto-15
- Thinking / processing: Rosto-16
- Happy or sleeping: Rosto-04 closed U-shaped eyes
- Sad: Rosto-11
- Confused: Rosto-06
- Error: Rosto-07
- Surprised: Rosto-13
- Love: Rosto-21 heart eyes
- Playful: Rosto-14 tongue
- Angry: Rosto-10
- Smug: Rosto-18
- Dizzy: Rosto-24 spiral eyes
- Speaking: mood eyes stay on, and the mouth follows visemes with Rosto-02, Rosto-20, or Rosto-22. Happy speech uses Rosto-23 sparkle eyes. Sad speech uses Rosto-12. Smug and dizzy keep those faces while talking.
- Joke: Rosto-16 while the joke is prepared, talking mouth while it is spoken, then Rosto-05
- Spare unused faces: Rosto-03, Rosto-08, Rosto-09, Rosto-17, Rosto-19, Rosto-25

Eyes blink. They do not glance back and forth. The mouth moves while speaking. While music is playing and BMO is idle, the face holds each happy listening expression, then slowly crossfades to the next one, and the body sways a little more. Listening, speaking, sleeping, and feeling faces still take over when those states are active.

Shared events live in `shared/companion-events.json`:

- `conversation.started`
- `voice.listening`
- `voice.processing`
- `voice.speaking`
- `voice.interrupted`
- `conversation.finished`
- `emotion.happy`
- `emotion.confused`
- `emotion.sad`
- `emotion.surprised`
- `emotion.love`
- `emotion.playful`
- `emotion.angry`
- `emotion.smug`
- `emotion.dizzy`
- `system.error`
- `system.sleep`
- `system.wake`

The Rive project is in `character/`. Drive `state`, `viseme`, and `speechEnergy` on the `Bmo` view model. A signed `.riv` needs `rive login` and `rive character --publish`.

## Live tools

BMO can answer with live sources. The model is told to speak from those results and not invent a forecast or headline.

| Request | Default source | Optional keyed source |
| --- | --- | --- |
| Weather | Open-Meteo geocoding and forecast | OpenWeather if `openweather_key` is stored |
| News | RSS: BBC World, NPR headlines, BBC Technology, Google News for AI and other categories | NewsAPI if `newsapi_key` is stored |
| Jokes | JokeAPI safe categories, then Official Joke API | none |
| Research | Wikipedia search and summary | none |
| Memory | Local SQLite memories | none |
| Music | Music Assistant search and queue on this computer | YouTube Music after that provider is signed in |

Weather without a place uses the phone location when the app has permission, then the current network location, then `home_place`, then `last_weather_place`. Ask “What is the current weather?” or “Weather today” and BMO looks up that local forecast. JokeAPI needs no account or key. The current joke request uses safe mode and blacklists nsfw, religious, political, racist, sexist, and explicit flags.

Music Assistant runs in Docker on this computer. Start it with `./launchers/start-music-assistant.command`. The Surface Duo plays through SendSpin Player, which stays connected as the speaker named Surface Duo. Ask BMO to play a song, artist, or playlist, then pause, skip, stop, or ask what is playing. Local files live in `BMO/data/music`. YouTube Music needs a Premium account, a login cookie, and the PO Token server on port 4416. That source is not connected yet.

`GET /api/settings` returns key **status** booleans only. It never returns secret values.

Cloud chat stays off until `cloud_enabled` is true and a Groq or OpenAI key is stored. The default OpenAI model is `gpt-6-luna`. The local llama.cpp runtime remains the default when cloud chat is off, and it is the fallback if a cloud reply fails.

## Railway

The Python service lives in `backend/`, and it reads `shared/`. Railway looks at the repository root, so this repo includes a root `Dockerfile`. Railway uses that file automatically. The container start command reads `PORT` and listens on `0.0.0.0`.

In the Railway service variables, set:

- `OPENAI_API_KEY` — required for hosted chat
- `BMO_HOME=/data/BMO`
- `BMO_CLOUD_ENABLED=true`

Attach a volume at `/data` if conversations and memory should survive a redeploy. The Duo or another phone then uses the Railway public URL as the local service address.

The image does not contain the GGUF, Whisper, or Piper model files. Hosted chat can run through GPT-6 Luna. Speech recognition and the BMO voice still need those model files on the volume under `/data/BMO/models/`.

Railway hosting is on hold. The service can stay up, and day-to-day BMO work continues on this Mac and the Duo.

## Away from home

BMO can travel with the Duo on home Wi-Fi, other Wi-Fi, and mobile service. The face can leave the house. The brain still has to be reachable.

While Railway is on hold, keep this Mac as the brain:

1. Leave the BMO service running, and keep the Mac awake and online.
2. Put Tailscale on the Mac, the Duo, and later any family phones.
3. In the BMO app, set the server URL to the Mac Tailscale address, such as `http://100.x.x.x:8788`.

Home Wi-Fi can keep using the LAN address. Tailscale is the private path for anywhere else. If the Mac is asleep or offline, BMO is unavailable. When BMO should work even with this Mac off, return to Railway or another always-on host, lock the public URL, and put the voice models on a volume.

## Quotes

Quote templates live in `shared/bmo-quotes.json`. They were collected from the Adventure Time Wiki BMO quotes page and then edited for this companion:

- `Finn` and `Jake` are stored as `{user}` and filled with the current user name
- “Yes, Finn. It goes in my butt.” is omitted
- The bath alarm line is replaced with “My alarm says it's time for bed.”

`GET /api/quotes` returns the personalized list. On the Duo, tap **Say quotes** to hear every line. BMO does not insert these quotes into ordinary conversation yet.

## Home service API

The service listens on port 8788.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Service and database health |
| `GET` | `/api/diagnostics` | Local runtime, disk, and model diagnostics |
| `GET` | `/api/companion` | Shared character events and states |
| `GET` | `/api/model` | Local model status |
| `GET` | `/api/settings` | Settings, voice list, key status, live sources |
| `PUT` | `/api/settings` | Update user name, memory, cloud, voice, speed, volume |
| `POST` | `/api/conversations/open` | Open the latest conversation |
| `POST` | `/api/conversations` | Start a new conversation |
| `POST` | `/api/conversations/{id}/messages` | Stream a chat reply |
| `POST` | `/api/conversations/{id}/voice` | Transcribe, answer, and speak |
| `POST` | `/api/transcribe` | Speech to text only |
| `POST` | `/api/speak` | Text to BMO speech with visemes |
| `GET` | `/api/quotes` | Personalized quote list |
| `GET` | `/api/memories` | List memories |
| `POST` | `/api/memories` | Add a memory |
| `PUT` | `/api/memories/{id}` | Update a memory |
| `DELETE` | `/api/memories/{id}` | Delete a memory |
| `PUT` | `/api/memories/enabled` | Turn memory on or off |
| `GET` | `/api/music` | List local music tracks |
| `GET` | `/api/music/status` | Current Music Assistant player and track |
| `POST` | `/api/music/hold` | Pause playing music so BMO can hear a command |
| `POST` | `/api/music/duck` | Lower music while BMO waits for Hey BMO |
| `POST` | `/api/music/release` | Restore music after BMO finishes listening or speaking |
| `GET` | `/api/music/{id}` | Stream a track |

Cleartext HTTP is enabled in the Android app because the home service is local LAN HTTP.

## Configuration files

These files are created in the local home and are gitignored, except the secrets example:

- `BMO/config/settings.json` — assistant name, user name, voice, speed, volume, memory, cloud
- `BMO/config/preferences.json` — news categories, home place, last weather place, Music Assistant URL, Duo player name
- `BMO/config/providers.json` — llama.cpp, optional Ollama, optional Groq and OpenAI
- `BMO/config/secrets.json` — optional API keys. Never commit this file
- `BMO/config/secrets.example.json` — blank key template

`backend/bmo/defaults.py` is the source for first-run defaults. Secrets never belong in those defaults.

## Tests

```bash
backend/.venv/bin/python -m pytest
```

The tests cover home discovery, chat prompting, live tools, news parsing, research, voice error handling, memory, diagnostics, quote personalization, and music commands.

## What is not in this repository

These stay on the machine that runs BMO:

- Python virtualenv
- GGUF, Whisper, and Piper model files
- `llama-server`
- SQLite database, conversation history, and logs
- `secrets.json`
- machine-specific settings and preferences
- the Vosk Android model
- Android and Gradle build output

A fresh clone needs the setup steps above, the models, and the wake-word fetch before the Duo can talk to BMO.

## Current limits and later work

This build is local-first on purpose. Railway hosting is on hold. Away-from-home use can go through Tailscale to this Mac. Speech recognition uses faster-whisper `small.en` and still depends on a clear recording from the Duo. There is no movie or showtimes tool yet. More face cues and quote use in ordinary conversation can be added later.

## License and character note

BMO is a character from Adventure Time. This project is a personal local companion that uses that character's look, voice target, and edited quotes. It is not an official Adventure Time product.
