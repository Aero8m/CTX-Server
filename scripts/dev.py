"""Run the Flask API and Vite together for local development."""

import os
import shutil
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
FRONTEND = ROOT / "frontend"
VENV = ROOT / ".venv"
WINDOWS = os.name == "nt"
PYTHON = VENV / ("Scripts/python.exe" if WINDOWS else "bin/python")
FLASK = [str(PYTHON), "-m", "flask", "--app", "ctx_server:create_app"]
API_URL = "http://127.0.0.1:5000"
WEB_URL = "http://127.0.0.1:5173"


def prepare_dependencies(npm):
    if not PYTHON.is_file():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)

    installed = subprocess.run(
        [str(PYTHON), "-c", "from importlib.metadata import version; version('ctx-server'); import flask"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if installed.returncode:
        print("Installing backend dependencies...", flush=True)
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "-r", str(BACKEND / "requirements-dev.lock")],
            check=True,
        )
        subprocess.run(
            [str(PYTHON), "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", str(BACKEND)],
            check=True,
        )

    if not (FRONTEND / "node_modules" / "vite" / "bin" / "vite.js").is_file():
        print("Installing frontend dependencies...", flush=True)
        subprocess.run([npm, "ci"], cwd=FRONTEND, check=True)


def interrupt(_signum, _frame):
    raise KeyboardInterrupt


def stop(processes):
    for process in processes:
        if WINDOWS:
            if process.poll() is None:
                with suppress(OSError):
                    process.send_signal(signal.CTRL_BREAK_EVENT)
        else:
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGTERM)

    for process in processes:
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            if WINDOWS:
                subprocess.run(
                    ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                if process.poll() is None:
                    process.kill()
            else:
                with suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
            process.wait()


def main():
    if sys.version_info < (3, 13):
        raise RuntimeError("Python 3.13 or newer is required.")
    npm = shutil.which("npm.cmd" if WINDOWS else "npm")
    if not npm or not shutil.which("node"):
        raise RuntimeError("Install Node.js 24 with npm before starting development.")

    env = os.environ.copy()
    if env.get("CTX_ENV") == "production":
        raise RuntimeError("Set CTX_ENV to development before using this script.")
    env.setdefault("CTX_ENV", "development")
    env.setdefault("DATABASE_URL", "sqlite:///ctx-development.db")
    env["VITE_API_PROXY"] = API_URL
    env["FLASK_SKIP_DOTENV"] = "1"

    prepare_dependencies(npm)
    print("Applying database migrations...", flush=True)
    subprocess.run([*FLASK, "db", "upgrade"], cwd=BACKEND, env=env, check=True)
    if env.get("PLUGIN_MARKET_ADMIN_ID", "").strip():
        subprocess.run([*FLASK, "plugin-market", "bootstrap-admin"], cwd=BACKEND, env=env, check=True)

    signal.signal(signal.SIGTERM, interrupt)
    if WINDOWS:
        signal.signal(signal.SIGBREAK, interrupt)
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
    services = []
    try:
        services.append(("Flask", subprocess.Popen(
            [*FLASK, "--debug", "run", "--host", "127.0.0.1", "--port", "5000"],
            cwd=BACKEND, env=env, **group,
        )))
        services.append(("Vite", subprocess.Popen([npm, "run", "dev"], cwd=FRONTEND, env=env, **group)))
        print(f"Web: {WEB_URL}   API: {API_URL}   Stop: Ctrl+C", flush=True)
        while True:
            for name, process in services:
                code = process.poll()
                if code is not None:
                    print(f"{name} exited (code {code}). Stopping development servers.", file=sys.stderr)
                    return code if code > 0 else 1
            time.sleep(0.25)
    finally:
        stop([process for _, process in services])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Development startup failed: {error}", file=sys.stderr)
        sys.exit(1)
