"""Manage local vLLM Docker container (Gemma-4) for CV evaluation."""

from __future__ import annotations

import logging
import subprocess
import threading
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)

_load_lock = threading.Lock()
_load_in_progress = False


class VllmRuntimeState(str, Enum):
    stopped = "stopped"
    starting = "starting"
    running = "running"
    unhealthy = "unhealthy"


@dataclass
class VllmStatus:
    state: VllmRuntimeState
    container_running: bool
    api_reachable: bool
    model_id: str | None
    container_name: str
    health_url: str
    message: str | None = None
    load_in_progress: bool = False


def _repo_root() -> Path:
    """Repo root (dev) or backend root in Docker when scripts are mounted at /app/scripts."""
    backend_root = Path(__file__).resolve().parents[2]
    if (backend_root / "scripts").is_dir():
        return backend_root
    repo = backend_root.parent
    if (repo / "scripts").is_dir():
        return repo
    return repo


def _health_url(settings: Settings) -> str:
    base = settings.vllm_base_url.rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    return f"{base}/health"


def _docker_cmd(settings: Settings, *args: str) -> list[str]:
    """Build docker command; prefix with sudo -S when password is configured."""
    inner = ["docker", *args]
    if settings.sudo_password:
        return ["sudo", "-S", *inner]
    return inner


def _run_cmd(
    settings: Settings,
    args: list[str],
    *,
    timeout: int = 120,
) -> subprocess.CompletedProcess[str]:
    stdin_input = f"{settings.sudo_password}\n" if settings.sudo_password and args[0] == "sudo" else None
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        input=stdin_input,
        cwd=str(_repo_root()),
    )


def container_is_running(settings: Settings) -> bool:
    name = settings.vllm_container_name
    try:
        proc = _run_cmd(
            settings,
            _docker_cmd(settings, "ps", "--format", "{{.Names}}"),
            timeout=30,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        logger.warning("docker ps failed: %s", exc)
        return False
    if proc.returncode != 0:
        return False
    names = {line.strip() for line in proc.stdout.splitlines() if line.strip()}
    return name in names


def api_is_reachable(settings: Settings, *, timeout: float = 3.0) -> bool:
    url = _health_url(settings)
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.get(url)
            return resp.status_code == 200
    except httpx.HTTPError:
        return False


def fetch_served_model_id(settings: Settings) -> str | None:
    url = f"{settings.vllm_base_url.rstrip('/')}/models"
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(url)
            if resp.status_code != 200:
                return None
            data = resp.json()
            models = data.get("data") or []
            if models:
                return models[0].get("id")
    except httpx.HTTPError:
        pass
    return None


def get_status(settings: Settings) -> VllmStatus:
    global _load_in_progress
    name = settings.vllm_container_name
    health_url = _health_url(settings)
    running = container_is_running(settings)
    api_ok = api_is_reachable(settings)
    model_id = fetch_served_model_id(settings) if api_ok else None

    if _load_in_progress:
        state = VllmRuntimeState.starting
        msg = "Model container is starting (may take several minutes)."
    elif api_ok:
        state = VllmRuntimeState.running
        msg = None
    elif running:
        state = VllmRuntimeState.starting
        msg = "Container is up; waiting for vLLM API to become ready."
    else:
        state = VllmRuntimeState.stopped
        msg = "Model is not loaded. Click Load model to start vLLM."

    return VllmStatus(
        state=state,
        container_running=running,
        api_reachable=api_ok,
        model_id=model_id,
        container_name=name,
        health_url=health_url,
        message=msg,
        load_in_progress=_load_in_progress,
    )


def _start_script_path(settings: Settings) -> Path:
    raw = settings.vllm_start_script
    path = Path(raw)
    if not path.is_absolute():
        path = _repo_root() / path
    return path.resolve()


def load_model(settings: Settings) -> tuple[bool, str]:
    """Start vLLM container in background via shell script."""
    global _load_in_progress

    script = _start_script_path(settings)
    if not script.is_file():
        return False, f"Start script not found: {script}"
    if not settings.hf_token:
        return (
            False,
            "HF_TOKEN is not set. Add HF_TOKEN=... in .env, restart backend, then click Load model.",
        )

    with _load_lock:
        if _load_in_progress:
            return True, "Load already in progress."
        if container_is_running(settings) and api_is_reachable(settings):
            return True, "Model is already running."
        if container_is_running(settings):
            return True, "Container exists; waiting for API to become ready."

        _load_in_progress = True

    log_path = _repo_root() / "backend" / "data" / "vllm_start.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    def _run() -> None:
        global _load_in_progress
        try:
            with open(log_path, "a", encoding="utf-8") as logf:
                logf.write(f"\n--- load_model invoked ---\n")
                proc = subprocess.Popen(
                    ["/bin/bash", str(script)],
                    cwd=str(_repo_root()),
                    stdout=logf,
                    stderr=subprocess.STDOUT,
                    env=None,
                )
                proc.wait()
                logf.write(f"\n--- script exited {proc.returncode} ---\n")
        except Exception as exc:
            logger.exception("vLLM load failed: %s", exc)
        finally:
            with _load_lock:
                _load_in_progress = False

    threading.Thread(target=_run, daemon=True).start()
    return True, "Starting vLLM container in background. This may take 5–15 minutes."


def _stop_requires_sudo_hint() -> str:
    return (
        "Could not stop vLLM (permission denied). "
        "Set SUDO_PASSWORD in .env, then restart the backend: "
        "pkill -f 'uvicorn app.main:app' && ./deploy/dgx-start.sh"
    )


def stop_model(settings: Settings) -> tuple[bool, str]:
    """Stop vLLM container using kill-PID + docker rm (per DGX ops runbook)."""
    global _load_in_progress

    name = settings.vllm_container_name
    lines: list[str] = []

    if not container_is_running(settings):
        with _load_lock:
            _load_in_progress = False
        return True, "Model is already stopped."

    # Fast path: docker rm without sudo (works when container was started by same user).
    rm_plain = ["docker", "rm", "-f", name]
    try:
        rm_proc = _run_cmd(settings, rm_plain, timeout=90)
        if rm_proc.stdout.strip():
            lines.append(rm_proc.stdout.strip())
    except subprocess.TimeoutExpired:
        lines.append("Timed out removing container (plain docker).")

    if not container_is_running(settings):
        with _load_lock:
            _load_in_progress = False
        return True, "Model stopped."

    if not settings.sudo_password:
        logger.warning("stop_model failed: SUDO_PASSWORD not configured")
        return False, _stop_requires_sudo_hint()

    inspect_cmd = _docker_cmd(settings, "inspect", "-f", "{{.State.Pid}}", name)
    try:
        proc = _run_cmd(settings, inspect_cmd, timeout=30)
        pid = (proc.stdout or "").strip()
        lines.append(f"PID={pid}")
        if proc.returncode == 0 and pid and pid != "0":
            kill_proc = _run_cmd(settings, ["sudo", "-S", "kill", "-9", pid], timeout=15)
            if kill_proc.returncode != 0 and kill_proc.stderr.strip():
                lines.append(kill_proc.stderr.strip())
    except subprocess.TimeoutExpired:
        lines.append("Timed out inspecting/killing container PID.")

    rm_cmd = _docker_cmd(settings, "rm", "-f", name)
    try:
        rm_proc = _run_cmd(settings, rm_cmd, timeout=90)
        if rm_proc.stdout.strip():
            lines.append(rm_proc.stdout.strip())
        if rm_proc.stderr.strip() and "No such container" not in rm_proc.stderr:
            lines.append(rm_proc.stderr.strip())
    except subprocess.TimeoutExpired:
        lines.append("Timed out removing container (sudo docker).")

    with _load_lock:
        _load_in_progress = False

    if container_is_running(settings):
        detail = "; ".join(lines) if lines else "Failed to stop container."
        return False, f"{detail} {_stop_requires_sudo_hint()}"

    return True, "Model stopped." + (f" ({'; '.join(lines)})" if lines else "")
