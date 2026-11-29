"""MarketMind AI - settings.

Loads config.json and lets environment variables override it (DATA_DIR,
LLM_PROVIDER, OLLAMA_URL, OLLAMA_MODEL, OPENROUTER_MODEL).
"""

from __future__ import annotations  # allow modern type hints

import json  # read and write JSON data
import os  # os reads environment variables
from pathlib import Path  # Path handles file and folder paths


ROOT = Path(__file__).resolve().parent  # project folder (where this file is)
OUTPUT_DIR = ROOT / os.getenv("DATA_DIR", "data_output")  # output folder; can be changed with the DATA_DIR environment variable
OUTPUT_DIR.mkdir(exist_ok=True)  # create the output folder if it does not exist
CONFIG_FILE = ROOT / "config.json"  # path of config.json


def load_config() -> dict:  # load config.json and apply environment-variable overrides
    config = json.loads(CONFIG_FILE.read_text(encoding="utf-8")) if CONFIG_FILE.exists() else {}  # read config.json if it exists, otherwise use an empty config
    llm = config.setdefault("llm", {})  # get the 'llm' section (create it if missing)
    llm["provider"] = os.getenv("LLM_PROVIDER", llm.get("provider", "ollama"))  # LLM provider: ollama or openrouter
    llm["ollama_url"] = os.getenv("OLLAMA_URL", llm.get("ollama_url", "http://localhost:11434/api/chat"))  # address of the local Ollama server
    llm["ollama_model"] = os.getenv("OLLAMA_MODEL", llm.get("ollama_model", "qwen3:4b"))  # name of the Ollama model, default qwen3:4b
    llm["openrouter_model"] = os.getenv("OPENROUTER_MODEL", llm.get("openrouter_model", ""))  # OpenRouter model name (optional)
    config["output_dir"] = str(OUTPUT_DIR)  # store the output folder path in the config
    return config  # return the final settings
