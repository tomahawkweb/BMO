"""llama.cpp as a local process. BMO starts it and stops it."""

from __future__ import annotations

import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Iterator
from pathlib import Path
from urllib.parse import urlparse

import httpx

from bmo.home import BmoHome, read_json
from bmo.sse_parse import iter_content_deltas

LOAD_TIMEOUT_SECONDS = 180


@dataclass
class ModelSnapshot:
    status: str
    model: str
    detail: str


class LlamaCppRuntime:
    def __init__(self, home: BmoHome) -> None:
        self.home = home
        self.port = _port(home)
        self._process: subprocess.Popen | None = None
        self._owned = False
        self._lock = threading.Lock()
        self._status = "stopped"
        self._detail = "The model loads when you send a message."
        self._model_name = ""

    def snapshot(self) -> ModelSnapshot:
        model = _first_model(self.home)
        name = model.name if model else ""
        with self._lock:
            return ModelSnapshot(status=self._status, model=name or self._model_name, detail=self._detail)

    def ensure_started(self) -> None:
        with self._lock:
            if self._health_ok():
                self._status = "ready"
                self._detail = "Local model ready."
                return
            if self._process is not None and self._process.poll() is None:
                self._status = "loading"
            else:
                self._spawn()
        self._wait_until_ready()

    def stream(self, messages: list[dict]) -> Iterator[str]:
        model = _first_model(self.home)
        body = {
            "model": model.name if model else "bmo",
            "messages": messages,
            "stream": True,
            "temperature": 0.7,
            "max_tokens": 400,
        }
        url = "http://127.0.0.1:{}/v1/chat/completions".format(self.port)
        with httpx.Client(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
            with client.stream("POST", url, json=body) as response:
                if response.status_code >= 400:
                    detail = response.read().decode("utf-8", errors="replace")
                    raise RuntimeError(detail or "The local model returned an error.")
                yield from iter_content_deltas(response.iter_lines())

    def stop(self) -> None:
        with self._lock:
            process = self._process
            owned = self._owned
            self._process = None
            self._owned = False
            if owned and process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
            self._status = "stopped"
            self._detail = "The local model is stopped."

    def _spawn(self) -> None:
        binary = _llama_server(self.home)
        model = _first_model(self.home)
        if binary is None:
            self._status = "missing"
            self._detail = "llama.cpp is not available on this computer yet."
            raise RuntimeError(self._detail)
        if model is None:
            self._status = "missing"
            self._detail = "No GGUF model is stored for BMO yet."
            raise RuntimeError(self._detail)
        log_path = self.home.logs_dir / "llama-server.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_handle = log_path.open("w", encoding="utf-8")
        command = [
            str(binary),
            "-m",
            str(model),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "-c",
            "2048",
            "-ngl",
            "99",
            "-t",
            "4",
            "--load-mode",
            "none",
            "--lazy-mode",
            "off",
        ]
        self._model_name = model.name
        self._status = "loading"
        self._detail = "Loading {} into memory.".format(model.name)
        self._process = subprocess.Popen(
            command,
            cwd=str(binary.parent),
            stdout=log_handle,
            stderr=subprocess.STDOUT,
        )
        self._owned = True

    def _wait_until_ready(self) -> None:
        deadline = time.time() + LOAD_TIMEOUT_SECONDS
        while time.time() < deadline:
            if self._health_ok():
                with self._lock:
                    self._status = "ready"
                    self._detail = "Local model ready."
                return
            process = self._process
            if process is not None and process.poll() is not None:
                detail = _log_tail(self.home.logs_dir / "llama-server.log")
                with self._lock:
                    self._status = "error"
                    self._detail = detail or "llama.cpp stopped while loading the model."
                raise RuntimeError(self._detail)
            time.sleep(0.4)
        with self._lock:
            self._status = "error"
            self._detail = "The model was still loading after three minutes."
        raise RuntimeError(self._detail)

    def _health_ok(self) -> bool:
        try:
            response = httpx.get(
                "http://127.0.0.1:{}/health".format(self.port),
                timeout=0.4,
            )
        except httpx.HTTPError:
            return False
        return response.status_code == 200


def _port(home: BmoHome) -> int:
    try:
        data = read_json(home.config_dir / "providers.json")
    except (OSError, ValueError):
        return 8081
    for provider in data.get("providers", []):
        if provider.get("name") == "llama.cpp":
            parsed = urlparse(str(provider.get("endpoint", "")))
            if parsed.port:
                return parsed.port
    return 8081


def _first_model(home: BmoHome) -> Path | None:
    files = gguf_files(home.models_dir / "llm")
    if files:
        return files[0]
    from bmo.home import borrowed_model_roots

    for root in borrowed_model_roots():
        files = gguf_files(root / "models" / "llm")
        if files:
            return files[0]
    return None


def gguf_files(directory: Path) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(
        path
        for path in directory.glob("*.gguf")
        if path.is_file() and not path.name.startswith("._")
    )


def llama_available(home: BmoHome) -> bool:
    return _llama_server(home) is not None


def _llama_server(home: BmoHome) -> Path | None:
    import platform

    names = ("llama-server", "llama-server.exe")
    system = platform.system().lower()
    machine = platform.machine().lower()
    roots = [home.root]
    from bmo.home import borrowed_model_roots

    roots.extend(borrowed_model_roots())
    for root in roots:
        runtime = root / "runtime"
        candidates = [runtime / "{}-{}".format(system, machine) / name for name in names]
        candidates.extend(runtime / name for name in names)
        for candidate in candidates:
            if candidate.is_file():
                return candidate
    found = shutil.which("llama-server")
    if found:
        return Path(found)
    return None


def _log_tail(path: Path) -> str:
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    useful = [line.strip() for line in content if line.strip()]
    errors = [line for line in useful if "error" in line.lower()]
    chosen = errors[-3:] if errors else useful[-3:]
    return " ".join(chosen)[:500]
