"""Speech recognition and synthesis. Whisper stays loaded. The BMO voice loads for one turn."""

from __future__ import annotations

import gc
import io
import re
import tempfile
import wave
from pathlib import Path

from bmo.home import BmoHome, borrowed_model_roots
from bmo.settings_store import read_settings

WHISPER_RANK = (
    "small.en",
    "small",
    "base.en",
    "base",
    "tiny.en",
    "tiny",
)
WHISPER_PROMPT = (
    "Hey BMO. Daniel is talking to BMO, a home companion."
)
_WHISPER_CACHE: dict[str, object] = {"path": "", "model": None}

VISEME_REST = 0
VISEME_CLOSED = 1
VISEME_OPEN = 2
VISEME_WIDE = 3
VISEME_ROUND = 4
VISEME_TEETH = 5
VISEME_SMILE = 6

PHONEME_VISEMES = {
    "m": VISEME_CLOSED,
    "b": VISEME_CLOSED,
    "p": VISEME_CLOSED,
    "f": VISEME_TEETH,
    "v": VISEME_TEETH,
    "θ": VISEME_TEETH,
    "ð": VISEME_TEETH,
    "s": VISEME_TEETH,
    "z": VISEME_TEETH,
    "ʃ": VISEME_TEETH,
    "ʒ": VISEME_TEETH,
    "t": VISEME_TEETH,
    "d": VISEME_TEETH,
    "w": VISEME_ROUND,
    "u": VISEME_ROUND,
    "ʊ": VISEME_ROUND,
    "o": VISEME_ROUND,
    "ɔ": VISEME_ROUND,
    "r": VISEME_ROUND,
    "ɹ": VISEME_ROUND,
    "i": VISEME_WIDE,
    "ɪ": VISEME_WIDE,
    "e": VISEME_WIDE,
    "ɛ": VISEME_WIDE,
    "æ": VISEME_WIDE,
    "j": VISEME_WIDE,
    "a": VISEME_OPEN,
    "ɑ": VISEME_OPEN,
    "ʌ": VISEME_OPEN,
    "ə": VISEME_OPEN,
    "ɜ": VISEME_OPEN,
    "ɒ": VISEME_OPEN,
    "h": VISEME_OPEN,
    "k": VISEME_OPEN,
    "g": VISEME_OPEN,
    "ɡ": VISEME_OPEN,
    "l": VISEME_SMILE,
    "n": VISEME_SMILE,
    "ŋ": VISEME_SMILE,
}


class VoiceError(Exception):
    """The microphone turn cannot be completed with what is installed."""


def whisper_dir(home: BmoHome) -> Path | None:
    found = _first_model_bin(home.models_dir / "speech-to-text")
    if found is not None:
        return found
    for root in borrowed_model_roots():
        found = _first_model_bin(root / "models" / "speech-to-text")
        if found is not None:
            return found
    return None


def piper_voices(home: BmoHome) -> list[Path]:
    voices = _onnx_voices(home.models_dir / "text-to-speech")
    if not voices:
        for root in borrowed_model_roots():
            voices = _onnx_voices(root / "models" / "text-to-speech")
            if voices:
                break
    bmo = [path for path in voices if path.stem == "bmo"]
    return bmo or voices


def piper_voice(home: BmoHome) -> Path | None:
    voices = piper_voices(home)
    if not voices:
        return None
    for path in voices:
        if path.stem == "bmo" or path.name == "bmo.onnx":
            return path
    wanted = read_settings(home).get("voice_name") or ""
    if wanted:
        for path in voices:
            if path.stem == wanted or path.name == wanted:
                return path
    return voices[0]


def transcribe(home: BmoHome, wav_bytes: bytes) -> str:
    model_dir = whisper_dir(home)
    if model_dir is None:
        raise VoiceError("No speech recognition model is available on this computer.")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise VoiceError("Speech recognition is not installed.") from exc
    model = _loaded_whisper(WhisperModel, model_dir)
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    path = Path(handle.name)
    try:
        handle.write(_normalize_wav(wav_bytes))
        handle.close()
        return _transcribe_file(model, path, vad_filter=True)
    finally:
        path.unlink(missing_ok=True)


def _transcribe_file(model, path: Path, vad_filter: bool) -> str:
    segments, _info = model.transcribe(
        str(path),
        language="en",
        beam_size=5,
        vad_filter=vad_filter,
        vad_parameters={"min_silence_duration_ms": 400} if vad_filter else None,
        initial_prompt=WHISPER_PROMPT,
        condition_on_previous_text=False,
        temperature=0.0,
        hotwords="BMO Hey BMO",
    )
    return " ".join(segment.text.strip() for segment in segments).strip()


def speak(home: BmoHome, text: str) -> bytes:
    wav, _visemes = speak_with_timing(home, text)
    return wav


def speak_with_timing(home: BmoHome, text: str) -> tuple[bytes, list[dict]]:
    voice_path = piper_voice(home)
    if voice_path is None:
        raise VoiceError("No voice is available on this computer.")
    spoken = pronounce_for_voice(spoken_text(text))
    if not spoken:
        return b"", []
    try:
        from piper import PiperVoice
    except ImportError as exc:
        raise VoiceError("The voice library is not installed.") from exc
    settings = read_settings(home)
    length_scale = 1.0 / float(settings["speaking_speed"] or 1.0)
    volume = float(settings["volume"] or 1.0)
    voice = _load_voice(PiperVoice, voice_path)
    visemes: list[dict] = []
    buffer = io.BytesIO()
    try:
        chunks = list(_synthesize_chunks(voice, spoken, length_scale))
        sample_rate = 22050
        frames = bytearray()
        elapsed = 0
        for chunk in chunks:
            sample_rate = int(getattr(chunk, "sample_rate", sample_rate) or sample_rate)
            audio = getattr(chunk, "audio_int16_bytes", None)
            if audio is None:
                audio = getattr(chunk, "audio_bytes", b"")
            frames.extend(audio or b"")
            visemes.extend(_chunk_visemes(chunk, sample_rate, elapsed))
            elapsed += int(getattr(chunk, "sample_count", 0) or (len(audio or b"") // 2))
        if not frames:
            with wave.open(buffer, "wb") as handle:
                _synthesize_wav(voice, spoken, handle, length_scale)
            wav = buffer.getvalue()
            return _apply_volume(wav, volume), energy_visemes(wav)
        wav = _pcm_wav(bytes(frames), sample_rate)
        wav = _apply_volume(wav, volume)
        if visemes:
            visemes = apply_viseme_energy(wav, visemes)
        else:
            visemes = energy_visemes(wav)
        return wav, visemes
    finally:
        del voice
        gc.collect()


def spoken_text(text: str, limit: int = 2500) -> str:
    lines = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("http://") or stripped.startswith("https://"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            continue
        stripped = re.sub(r"^(?:[-*+]|\d+\.)\s+", "", stripped)
        if stripped:
            lines.append(stripped)
    cleaned = call_herself_bmo(speakable_text(" ".join(lines)))
    if len(cleaned) <= limit:
        return cleaned
    cut = cleaned[:limit].rsplit(". ", 1)[0].strip()
    if not cut:
        cut = cleaned[:limit].rstrip()
    return cut if cut.endswith(".") else cut + "."


def speakable_text(text: str) -> str:
    cleaned = text.replace("\u00a0", " ")
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"(\*\*|__)(.*?)\1", r"\2", cleaned)
    cleaned = re.sub(r"(?<!\w)(\*|_)([^*_\n]+)\1(?!\w)", r"\2", cleaned)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*(?:[-*+]|\d+\.)\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = cleaned.replace("°F", " degrees Fahrenheit")
    cleaned = cleaned.replace("°C", " degrees Celsius")
    cleaned = cleaned.replace("°", " degrees")
    cleaned = cleaned.replace("&", " and ")
    cleaned = cleaned.replace("%", " percent")
    cleaned = cleaned.replace("*", "")
    cleaned = cleaned.replace("_", " ")
    cleaned = cleaned.replace("`", "")
    cleaned = cleaned.replace("#", "")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


SELF_NAME = re.compile(
    r"\b(?:B\.?\s*M\.?\s*O\.?|BEMO|Beemo|Bee-mo|Bmo)\b",
    re.IGNORECASE,
)


def call_herself_bmo(text: str) -> str:
    """Keep the written name BMO, even if a reply spelled it another way."""
    return SELF_NAME.sub("BMO", text)


def pronounce_for_voice(text: str) -> str:
    """Piper reads BMO as letters. Beemo is the spoken name."""
    return re.sub(r"\bBMO\b", "Beemo", text)


def energy_visemes(wav_bytes: bytes, window_ms: int = 80) -> list[dict]:
    if len(wav_bytes) < 44:
        return [{"time_ms": 0, "viseme": VISEME_REST, "energy": 0.0}]
    with wave.open(io.BytesIO(wav_bytes), "rb") as handle:
        rate = handle.getframerate() or 22050
        width = handle.getsampwidth()
        channels = handle.getnchannels()
        frames = handle.readframes(handle.getnframes())
    if width != 2 or not frames:
        return [{"time_ms": 0, "viseme": VISEME_REST, "energy": 0.0}]
    step = max(1, int(rate * window_ms / 1000) * channels)
    samples = memoryview(frames).cast("h")
    events = []
    peak = max((abs(int(sample)) for sample in samples), default=1) or 1
    for index in range(0, len(samples), step):
        window = samples[index : index + step]
        if not window:
            continue
        energy = sum(abs(int(sample)) for sample in window) / (len(window) * peak)
        viseme = VISEME_REST if energy < 0.08 else (VISEME_OPEN if energy < 0.28 else VISEME_WIDE)
        events.append(
            {
                "time_ms": int(index / channels * 1000 / rate),
                "viseme": viseme,
                "energy": round(float(energy), 3),
            }
        )
    events.append({"time_ms": int(len(samples) / channels * 1000 / rate), "viseme": VISEME_REST, "energy": 0.0})
    return events


def _load_voice(piper_voice_cls, voice_path: Path):
    try:
        return piper_voice_cls.load(voice_path, use_cuda=False, include_alignments=True)
    except TypeError:
        return piper_voice_cls.load(voice_path, use_cuda=False)


def _synthesize_chunks(voice, spoken: str, length_scale: float):
    try:
        from piper_tts.config import SynthesisConfig

        return voice.synthesize(
            spoken,
            syn_config=SynthesisConfig(length_scale=length_scale),
            include_alignments=True,
        )
    except TypeError:
        try:
            return voice.synthesize(spoken, length_scale=length_scale)
        except TypeError:
            return voice.synthesize(spoken)


def _synthesize_wav(voice, spoken: str, handle, length_scale: float) -> None:
    try:
        voice.synthesize_wav(spoken, handle, length_scale=length_scale)
    except TypeError:
        voice.synthesize_wav(spoken, handle)


def _chunk_visemes(chunk, sample_rate: int, elapsed_samples: int) -> list[dict]:
    alignments = getattr(chunk, "phoneme_alignments", None) or []
    events = []
    cursor = elapsed_samples
    skip = {"ˈ", "ˌ", "ː", "ʲ"}
    for item in alignments:
        phoneme = str(getattr(item, "phoneme", "") or "")
        samples = int(getattr(item, "num_samples", 0) or 0)
        if phoneme.strip() not in skip:
            events.append(
                {
                    "time_ms": int(cursor * 1000 / max(sample_rate, 1)),
                    "viseme": viseme_for_phoneme(phoneme),
                    "energy": 0.6,
                }
            )
        cursor += samples
    return events


def viseme_for_phoneme(phoneme: str) -> int:
    token = (phoneme or "").strip().lower()
    if not token or token in {"_", "#", "^", "$", " ", "|", "ˈ", "ˌ", "ː", "ʲ", "?", ".", ",", "!", ";", ":"}:
        return VISEME_REST
    for char in token:
        if char in PHONEME_VISEMES:
            return PHONEME_VISEMES[char]
    return VISEME_OPEN


def apply_viseme_energy(wav_bytes: bytes, visemes: list[dict], window_ms: int = 40) -> list[dict]:
    windows = energy_visemes(wav_bytes, window_ms=window_ms)
    if not visemes:
        return windows
    timed = []
    for event in visemes:
        time_ms = int(event.get("time_ms") or 0)
        energy = 0.0
        for window in windows:
            if int(window["time_ms"]) <= time_ms:
                energy = float(window["energy"])
            else:
                break
        viseme = int(event.get("viseme") or 0)
        timed.append({"time_ms": time_ms, "viseme": viseme, "energy": round(max(energy, 0.18 if viseme else 0.0), 3)})
    if not timed or timed[-1]["viseme"] != VISEME_REST:
        end_ms = int(windows[-1]["time_ms"]) if windows else (timed[-1]["time_ms"] if timed else 0)
        timed.append({"time_ms": end_ms, "viseme": VISEME_REST, "energy": 0.0})
    return timed


def _pcm_wav(pcm: bytes, sample_rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm)
    return buffer.getvalue()


def _apply_volume(wav_bytes: bytes, volume: float) -> bytes:
    if volume >= 0.999 or len(wav_bytes) < 44:
        return wav_bytes
    with wave.open(io.BytesIO(wav_bytes), "rb") as handle:
        params = handle.getparams()
        frames = handle.readframes(handle.getnframes())
    samples = memoryview(bytearray(frames)).cast("h")
    for index, sample in enumerate(samples):
        samples[index] = int(max(-32768, min(32767, int(sample) * volume)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setparams(params)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


def _loaded_whisper(whisper_cls, model_dir: Path):
    cached_path = str(_WHISPER_CACHE.get("path") or "")
    cached_model = _WHISPER_CACHE.get("model")
    if cached_model is not None and cached_path == str(model_dir):
        return cached_model
    model = whisper_cls(str(model_dir), device="cpu", compute_type="int8")
    _WHISPER_CACHE["path"] = str(model_dir)
    _WHISPER_CACHE["model"] = model
    return model


def _normalize_wav(wav_bytes: bytes) -> bytes:
    if len(wav_bytes) < 44:
        return wav_bytes
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as handle:
            params = handle.getparams()
            frames = handle.readframes(handle.getnframes())
    except wave.Error:
        return wav_bytes
    if params.sampwidth != 2 or not frames:
        return wav_bytes
    samples = memoryview(bytearray(frames)).cast("h")
    peak = max((abs(int(sample)) for sample in samples), default=0)
    if peak < 400 or peak >= 22000:
        return wav_bytes
    gain = min(8.0, 22000 / peak)
    if gain <= 1.05:
        return wav_bytes
    for index, sample in enumerate(samples):
        samples[index] = int(max(-32768, min(32767, int(sample) * gain)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setparams(params)
        handle.writeframes(samples.tobytes())
    return buffer.getvalue()


def _first_model_bin(root: Path) -> Path | None:
    if not root.is_dir():
        return None
    matches = [
        path.parent
        for path in root.rglob("model.bin")
        if path.is_file() and not path.name.startswith("._")
    ]
    if not matches:
        return None
    matches.sort(key=_whisper_rank)
    return matches[0]


def _whisper_rank(path: Path) -> tuple[int, str]:
    name = path.name.lower()
    for index, label in enumerate(WHISPER_RANK):
        if label in name:
            return index, name
    return len(WHISPER_RANK), name


def _onnx_voices(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    return sorted(
        path
        for path in root.rglob("*.onnx")
        if path.is_file() and not path.name.startswith("._")
    )
