"""UnderCover's files: the business data in data/ and the agents' instructions."""

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).parent.parent / "data"
INSTRUCTIONS_DIR = Path(__file__).parent / "instructions"


def load_json(name: str) -> Any:
    """Read a data file, keeping amounts as Decimal."""
    text = (DATA_DIR / name).read_text(encoding="utf-8")
    return json.loads(text, parse_float=Decimal)


def instructions(name: str) -> str:
    """Read one of the files an agent is instructed by."""
    return (INSTRUCTIONS_DIR / name).read_text(encoding="utf-8")
