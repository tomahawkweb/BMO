"""Hardware, storage, and runtime report for the computer running BMO."""

from __future__ import annotations

import importlib.util
import platform
import shutil
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import psutil
from pydantic import BaseModel

from bmo import __version__
from bmo.home import BmoHome, read_json

RUNTIME_PROBES = (
    ("llama.cpp", ("llama-server",)),
    ("Ollama", ("ollama",)),
    ("Whisper", ("whisper", "faster-whisper")),
    ("Piper", ("piper",)),
)


class HomeReport(BaseModel):
    path: str
    source: str
    volume_label: str
    writable: bool
    summary: str


class SystemReport(BaseModel):
    operating_system: str
    version: str
    architecture: str
    cpu: str
    cores: int


class MemoryReport(BaseModel):
    total_bytes: int
    available_bytes: int
    total_label: str
    available_label: str


class StorageReport(BaseModel):
    filesystem: str
    removable: bool
    total_bytes: int
    free_bytes: int
    total_label: str
    free_label: str


class GpuReport(BaseModel):
    name: str
    available: bool
    note: str


class InternetReport(BaseModel):
    reachable: bool
    summary: str


class RuntimeReport(BaseModel):
    name: str
    status: str
    location: str


class ModelFile(BaseModel):
    name: str
    bytes: int
    label: str


class DiagnosticsReport(BaseModel):
    assistant: str
    user_name: str
    version: str
    generated_at: str
    home: HomeReport
    system: SystemReport
    memory: MemoryReport
    storage: StorageReport
    gpu: GpuReport
    internet: InternetReport
    runtimes: list[RuntimeReport]
    models: list[ModelFile]
    recommendation: str
    warnings: list[str]


def collect_diagnostics(home: BmoHome) -> DiagnosticsReport:
    warnings: list[str] = []
    system = _system()
    memory = _memory()
    storage = _storage(home.root, warnings)
    gpu = _gpu()
    internet = _internet()
    runtimes = _runtimes(home)
    models = _models(home)
    settings = _safe_settings(home, warnings)
    assistant = str(settings.get("assistant_name", "BMO"))
    user_name = str(settings.get("user_name", "Daniel"))
    recommendation = recommend(
        memory_gb=memory.total_bytes / 1_000_000_000,
        model_count=len(models),
        removable=storage.removable,
        internet=internet.reachable,
        llama_present=any(item.name == "llama.cpp" and item.status == "present" for item in runtimes),
        available_gb=memory.available_bytes / 1_000_000_000,
    )
    if home.source == "fallback":
        warnings.append(
            "No marked USB home was found. BMO is using a folder on this computer."
        )
    if not _writable(home.root):
        warnings.append("The portable home is not writable.")
    return DiagnosticsReport(
        assistant=assistant,
        user_name=user_name,
        version=__version__,
        generated_at=datetime.now(timezone.utc).isoformat(),
        home=_home_report(home),
        system=system,
        memory=memory,
        storage=storage,
        gpu=gpu,
        internet=internet,
        runtimes=runtimes,
        models=models,
        recommendation=recommendation,
        warnings=warnings,
    )


def recommend(
    memory_gb: float,
    model_count: int,
    removable: bool,
    internet: bool,
    llama_present: bool,
    available_gb: float | None = None,
) -> str:
    parts = []
    if memory_gb < 6:
        parts.append(
            "This computer has {:.1f} GB of memory. A local model will struggle here. Keep BMO to very small models and short replies.".format(
                memory_gb
            )
        )
    elif memory_gb < 12:
        parts.append(
            "This computer has {:.1f} GB of memory. A quantized model in the 3B to 4B range is the right size, with a short context.".format(
                memory_gb
            )
        )
        parts.append("Load speech recognition only while the microphone is in use.")
        if available_gb is not None and available_gb < 2.5:
            parts.append(
                "About {:.1f} GB is free right now, so a model near 1.5B will load more reliably until other applications are closed.".format(
                    available_gb
                )
            )
    elif memory_gb < 24:
        parts.append(
            "This computer has {:.1f} GB of memory. A 7B or 8B quantized model can fit, with a moderate context.".format(
                memory_gb
            )
        )
    else:
        parts.append(
            "This computer has {:.1f} GB of memory. A larger quantized model can fit.".format(
                memory_gb
            )
        )
    if model_count == 0:
        parts.append("The portable home does not contain a GGUF model yet.")
    else:
        parts.append(
            "{} local model file{} {} ready to load.".format(
                model_count, "" if model_count == 1 else "s", "is" if model_count == 1 else "are"
            )
        )
    if removable:
        parts.append(
            "The home is on removable storage. BMO should read a model fully into memory before conversation."
        )
    if not llama_present:
        parts.append("llama.cpp is not installed yet. It will be the default local runtime.")
    if not internet:
        parts.append("The network is unreachable, so live news and research are unavailable.")
    return " ".join(parts)


def format_bytes(size: int) -> str:
    if size < 0:
        size = 0
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1000 or unit == "TB":
            if unit == "B":
                return "{} B".format(int(value))
            return "{:.1f} {}".format(value, unit)
        value /= 1000
    return "{:.1f} TB".format(value)


def _home_report(home: BmoHome) -> HomeReport:
    if home.source == "volume":
        summary = "Portable home on {}.".format(home.volume_label or "a removable volume")
    elif home.source == "env":
        summary = "Portable home set by BMO_HOME."
    else:
        summary = "No marked USB home was found. Using a folder on this computer."
    return HomeReport(
        path=str(home.root),
        source=home.source,
        volume_label=home.volume_label or "",
        writable=_writable(home.root),
        summary=summary,
    )


def _system() -> SystemReport:
    cpu = platform.processor() or platform.machine()
    if platform.system() == "Darwin":
        model = _sysctl("hw.model")
        brand = _sysctl("machdep.cpu.brand_string")
        if brand:
            cpu = brand
        elif platform.machine() == "arm64":
            cpu = "Apple Silicon ({})".format(model or "arm64")
        elif model:
            cpu = model
    cores = os_cpu_count()
    return SystemReport(
        operating_system=platform.system(),
        version=platform.mac_ver()[0] or platform.release(),
        architecture=platform.machine(),
        cpu=cpu,
        cores=cores,
    )


def os_cpu_count() -> int:
    import os

    return os.cpu_count() or 1


def _memory() -> MemoryReport:
    memory = psutil.virtual_memory()
    return MemoryReport(
        total_bytes=int(memory.total),
        available_bytes=int(memory.available),
        total_label=format_bytes(int(memory.total)),
        available_label=format_bytes(int(memory.available)),
    )


def _storage(root: Path, warnings: list[str]) -> StorageReport:
    try:
        usage = shutil.disk_usage(root)
        total = int(usage.total)
        free = int(usage.free)
    except OSError as exc:
        warnings.append("Storage could not be measured: {}".format(exc))
        total = 0
        free = 0
    filesystem, removable = _volume_facts(root)
    return StorageReport(
        filesystem=filesystem,
        removable=removable,
        total_bytes=total,
        free_bytes=free,
        total_label=format_bytes(total),
        free_label=format_bytes(free),
    )


def _gpu() -> GpuReport:
    if platform.system() == "Darwin" and platform.machine() == "arm64":
        return GpuReport(
            name="Apple GPU",
            available=True,
            note="Metal is available to a Metal-enabled llama.cpp build.",
        )
    return GpuReport(
        name="Not detected",
        available=False,
        note="BMO will use the CPU until a supported GPU runtime is present.",
    )


def _internet() -> InternetReport:
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=1.5):
            return InternetReport(reachable=True, summary="Network reachable.")
    except OSError:
        return InternetReport(
            reachable=False,
            summary="Offline. Live news and research are unavailable.",
        )


def _runtimes(home: BmoHome) -> list[RuntimeReport]:
    reports = []
    for name, executables in RUNTIME_PROBES:
        location = ""
        for executable in executables:
            found = shutil.which(executable)
            if found:
                location = found
                break
        if not location and name == "llama.cpp":
            bundled = _bundled_llama(home)
            if bundled is not None:
                location = str(bundled)
        if not location and name == "Whisper":
            location = _python_speech("faster_whisper", _whisper_model(home))
        if not location and name == "Piper":
            location = _python_speech("piper", _piper_model(home))
        reports.append(
            RuntimeReport(
                name=name,
                status="present" if location else "missing",
                location=location,
            )
        )
    return reports


def _python_speech(module: str, model: Path | None) -> str:
    if importlib.util.find_spec(module) is None:
        return ""
    if model is not None:
        return str(model)
    return "Library installed. The model is not on the portable home."


def _whisper_model(home: BmoHome) -> Path | None:
    from bmo.voice import whisper_dir

    return whisper_dir(home)


def _piper_model(home: BmoHome) -> Path | None:
    from bmo.voice import piper_voice

    return piper_voice(home)


def _bundled_llama(home: BmoHome) -> Path | None:
    from bmo.home import borrowed_model_roots

    names = (
        "llama-server",
        "llama-server.exe",
    )
    system = platform.system().lower()
    machine = platform.machine().lower()
    roots = [home.root]
    roots.extend(borrowed_model_roots())
    for root in roots:
        runtime = root / "runtime"
        candidates = [
            runtime / "{}-{}".format(system, machine) / name for name in names
        ]
        candidates.extend(runtime / name for name in names)
        for candidate in candidates:
            if candidate.is_file():
                return candidate
    return None


def _models(home: BmoHome) -> list[ModelFile]:
    from bmo.runtime import gguf_files

    files = []
    directories = [home.models_dir / "llm"]
    from bmo.home import borrowed_model_roots

    directories.extend(root / "models" / "llm" for root in borrowed_model_roots())
    seen = set()
    for directory in directories:
        for path in gguf_files(directory):
            if path.name in seen:
                continue
            seen.add(path.name)
            try:
                size = path.stat().st_size
            except OSError:
                continue
            files.append(ModelFile(name=path.name, bytes=size, label=format_bytes(size)))
    return files


def _safe_settings(home: BmoHome, warnings: list[str]) -> dict:
    path = home.config_dir / "settings.json"
    try:
        return read_json(path)
    except (OSError, ValueError) as exc:
        warnings.append("Settings could not be read: {}".format(exc))
        return {}


def _volume_facts(root: Path) -> tuple[str, bool]:
    mount_path, filesystem = _filesystem_from_mounts(_read_mounts(), root)
    removable = _looks_removable(root)
    if platform.system() != "Darwin":
        return filesystem, removable
    target = mount_path or root
    try:
        output = subprocess.check_output(
            ["diskutil", "info", str(target)],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=8,
        )
    except (OSError, subprocess.SubprocessError):
        return filesystem, removable
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if key == "File System Personality" and value:
            filesystem = value
        elif key == "Removable Media":
            removable = value == "Removable"
    return filesystem, removable


def _read_mounts() -> str:
    try:
        return subprocess.check_output(["mount"], text=True, stderr=subprocess.DEVNULL, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""


def _filesystem_from_mounts(mount_table: str, root: Path) -> tuple[Path | None, str]:
    best_path: Path | None = None
    best_fs = "unknown"
    resolved = root.resolve()
    for line in mount_table.splitlines():
        parsed = _parse_mount_line(line)
        if parsed is None:
            continue
        mount_path, filesystem = parsed
        try:
            resolved.relative_to(mount_path)
        except ValueError:
            continue
        if best_path is None or len(mount_path.parts) > len(best_path.parts):
            best_path = mount_path
            best_fs = filesystem
    return best_path, best_fs


def _parse_mount_line(line: str) -> tuple[Path, str] | None:
    marker = " on "
    if marker not in line or " (" not in line:
        return None
    _device, remainder = line.split(marker, 1)
    mount_text, _, options = remainder.partition(" (")
    filesystem = options.split(",", 1)[0].strip().rstrip(")")
    if not mount_text or not filesystem:
        return None
    return Path(mount_text), _pretty_filesystem(filesystem)


def _pretty_filesystem(name: str) -> str:
    labels = {
        "exfat": "ExFAT",
        "msdos": "MS-DOS FAT32",
        "apfs": "APFS",
        "ntfs": "NTFS",
        "hfs": "HFS+",
    }
    return labels.get(name.lower(), name)


def _looks_removable(root: Path) -> bool:
    text = str(root)
    return text.startswith("/Volumes/") or text.startswith("/media/") or text.startswith("/mnt/") or text.startswith("/run/media/")


def _writable(root: Path) -> bool:
    try:
        root.mkdir(parents=True, exist_ok=True)
        probe = root / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _sysctl(name: str) -> str:
    try:
        return subprocess.check_output(
            ["sysctl", "-n", name], text=True, stderr=subprocess.DEVNULL, timeout=2
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""
