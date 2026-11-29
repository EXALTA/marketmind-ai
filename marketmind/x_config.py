"""Loads the single versioned config (marketmind/x_config.yaml) and builds six-slot prompts."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

import yaml

PACKAGE_DIR = Path(__file__).resolve().parent  # marketmind/ folder
PROJECT_DIR = PACKAGE_DIR.parent  # project root

try:  # secrets and settings from .env (never committed); real environment variables win
    from dotenv import load_dotenv
    load_dotenv(PROJECT_DIR / ".env", override=False)
except ImportError:
    pass
DATA_DIR = Path(os.getenv("DATA_DIR", PROJECT_DIR / "data_output"))  # outputs, databases, traces
CONFIG_PATH = Path(os.getenv("MARKETMIND_CONFIG", PACKAGE_DIR / "x_config.yaml"))  # can point to an experiment config

SLOTS = ("role", "context", "task", "constraints", "format", "examples")  # the six prompt slots from class


@lru_cache(maxsize=4)
def _load(path: str) -> dict:  # cache so the file is read once per path
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def load_config() -> dict:  # current config; env MARKETMIND_PROVIDER can override the provider (e.g. "fake" in CI)
    config = dict(_load(str(CONFIG_PATH)))
    provider = os.getenv("MARKETMIND_PROVIDER")
    if provider:
        config["models"] = {**config["models"], "provider": provider}
    return config


def build_prompt(agent: str, **values: str) -> str:  # fill the six slots of one agent's prompt
    template = load_config()["prompts"][agent]
    parts = []
    for slot in SLOTS:
        raw = str(template.get(slot) or "")
        text = re.sub(r"\{(\w+)\}", lambda m: str(values.get(m.group(1), m.group(0))), raw)  # only {name} placeholders
        if text:
            parts.append(f"## {slot.upper()}\n{text}")
    return "\n\n".join(parts)
