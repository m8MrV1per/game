"""Manage only the model process launched by this game."""

import os
import subprocess
from pathlib import Path
from urllib.request import ProxyHandler, build_opener


def launch(app):
    if os.getenv("WORLD_AI") == "off":
        return None
    root = Path(app.root_path) / ".venv" / "ollama"
    exe = root / "ollama.exe"
    host = "127.0.0.1:11435" if exe.exists() else "127.0.0.1:11434"
    app.config["OLLAMA_URL"] = "http://" + host
    if not exe.exists():
        return None
    try:
        with build_opener(ProxyHandler({})).open(
            "http://" + host + "/api/version", timeout=1
        ):
            return None
    except OSError:
        pass
    env = dict(
        os.environ,
        OLLAMA_HOST=host,
        OLLAMA_MODELS=str(root / "models"),
        OLLAMA_NO_CLOUD="1",
        OLLAMA_KEEP_ALIVE="5m",
    )
    try:
        with (root / "game.log").open("ab") as log:
            return subprocess.Popen(
                [str(exe), "serve"],
                env=env,
                stdout=log,
                stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
    except OSError:
        app.logger.warning("Ollama недоступна, включена автономная стратегия")
        return None
